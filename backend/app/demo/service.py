from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.academico.models import ContextoAcademico, Inscripcion, VerificacionAcademica
from app.alternativas.models import Alternativa, AlternativaSeccion
from app.auth.models import Estudiante
from app.core.config import settings
from app.demo.models import DemoRun, ahora_utc
from app.demo.schemas import DemoResetOut, DemoRunOut, ScenarioAdvanceOut
from app.delegaciones.models import PlanAsignacionUnidad
from app.integrations.banner.provider import get_scenario_simulation_port
from app.integrations.banner.sync import persist_section_snapshots
from app.notificaciones.models import Notificacion
from app.solicitudes.models import EventoSolicitud, Solicitud


def _out(run: DemoRun) -> DemoRunOut:
    return DemoRunOut(
        id=run.id,
        usuario_id=run.usuario_id,
        estudiante_id=run.estudiante_id,
        banner_student_id=run.estudiante.banner_student_id,
        estado=run.estado,
        iniciado_en=run.iniciado_en,
    )


def _delete_requests(db: Session, request_ids: list[int]) -> int:
    if not request_ids:
        return 0
    alternative_ids = list(
        db.scalars(
            select(Alternativa.id).where(Alternativa.solicitud_id.in_(request_ids))
        )
    )
    db.execute(
        update(Solicitud)
        .where(Solicitud.id.in_(request_ids))
        .values(
            evento_accion_pendiente_id=None,
            alternativa_inscripcion_id=None,
        )
    )
    db.flush()
    db.execute(delete(Notificacion).where(Notificacion.solicitud_id.in_(request_ids)))
    db.execute(
        delete(VerificacionAcademica).where(
            VerificacionAcademica.solicitud_id.in_(request_ids)
        )
    )
    if alternative_ids:
        db.execute(
            delete(AlternativaSeccion).where(
                AlternativaSeccion.alternativa_id.in_(alternative_ids)
            )
        )
        db.execute(delete(Alternativa).where(Alternativa.id.in_(alternative_ids)))
    db.execute(
        delete(EventoSolicitud).where(EventoSolicitud.solicitud_id.in_(request_ids))
    )
    result = db.execute(delete(Solicitud).where(Solicitud.id.in_(request_ids)))
    return int(result.rowcount or 0)


def _delete_student_requests(db: Session, student_ids: list[int]) -> int:
    if not student_ids:
        return 0
    request_ids = list(
        db.scalars(
            select(Solicitud.id).where(
                Solicitud.estudiante_id.in_(student_ids)
            )
        )
    )
    return _delete_requests(db, request_ids)


def reset_students(
    db: Session,
    students: list[Estudiante],
    *,
    scope: str,
    simulator_already_reset: bool = False,
) -> DemoResetOut:
    student_ids = [item.id for item in students]
    active = list(
        db.scalars(
            select(DemoRun).where(
                DemoRun.estudiante_id.in_(student_ids),
                DemoRun.estado == "ACTIVE",
            )
        ).unique()
    ) if student_ids else []
    old_run_ids = [item.id for item in active]
    if old_run_ids and not simulator_already_reset:
        reset_result = get_scenario_simulation_port().reset_demo_runs(old_run_ids)
        if reset_result.dataset.id != settings.simulation_id:
            raise RuntimeError(
                "El reset respondió desde un dataset distinto al configurado"
            )
        persist_section_snapshots(
            db,
            reset_result.affected_sections,
            verified_at=reset_result.dataset.meta.lastVerifiedAt,
        )

    # Las cuentas interactivas pueden conservar solicitudes anteriores a la
    # introducción de demo_run_id. También deben desaparecer para que una
    # sesión reiniciada comience realmente con el tablero vacío. Los casos de
    # volumen pertenecen a estudiantes no interactivos y quedan fuera.
    removed = _delete_student_requests(db, student_ids)
    if student_ids:
        # El reset invalida toda fotografía académica de la cuenta. Limpiar por
        # estudiante también retira cortes heredados que aún no tenían
        # demo_run_id y evita que coordinación reconstruya un horario antiguo.
        db.execute(
            delete(Inscripcion).where(Inscripcion.estudiante_id.in_(student_ids))
        )
        db.execute(
            delete(ContextoAcademico).where(
                ContextoAcademico.estudiante_id.in_(student_ids)
            )
        )
    if old_run_ids:
        db.execute(
            update(DemoRun)
            .where(DemoRun.id.in_(old_run_ids))
            .values(estado="RESET", finalizado_en=ahora_utc())
        )
        db.flush()

    new_runs: list[DemoRun] = []
    for student in students:
        if student.usuario_id is None:
            continue
        run = DemoRun(
            id=str(uuid.uuid4()),
            usuario_id=student.usuario_id,
            estudiante_id=student.id,
            estado="ACTIVE",
        )
        db.add(run)
        new_runs.append(run)
    db.commit()
    for run in new_runs:
        db.refresh(run)
    return DemoResetOut(
        scope=scope,
        reset_run_ids=old_run_ids,
        active_runs=[_out(item) for item in new_runs],
        removed_requests=removed,
    )


def reset_account(db: Session, usuario_id: int) -> DemoResetOut:
    student = db.scalar(
        select(Estudiante).where(
            Estudiante.usuario_id == usuario_id,
            Estudiante.es_interactivo.is_(True),
        )
    )
    if student is None:
        raise HTTPException(status_code=404, detail="Cuenta interactiva no encontrada")
    return reset_students(db, [student], scope="ACCOUNT")


def reset_interactive(db: Session) -> DemoResetOut:
    students = list(
        db.scalars(
            select(Estudiante)
            .where(Estudiante.es_interactivo.is_(True))
            .order_by(Estudiante.id)
        ).unique()
    )
    return reset_students(db, students, scope="INTERACTIVE")


def reset_full(db: Session) -> DemoResetOut:
    get_scenario_simulation_port().reset_all()
    from app.seed import seed_database

    db.execute(
        update(PlanAsignacionUnidad)
        .where(PlanAsignacionUnidad.activo.is_(True))
        .values(
            activo=False,
            reemplazado_en=ahora_utc(),
        )
    )

    baseline_ids = list(
        db.scalars(
            select(Solicitud.id).where(
                Solicitud.codigo_publico.like("SIM-REQ-%"),
                Solicitud.demo_run_id.is_(None),
            )
        )
    )
    removed_baseline = _delete_requests(db, baseline_ids)
    seed_database(db)
    students = list(
        db.scalars(
            select(Estudiante)
            .where(Estudiante.es_interactivo.is_(True))
            .order_by(Estudiante.id)
        ).unique()
    )
    result = reset_students(
        db,
        students,
        scope="FULL",
        simulator_already_reset=True,
    )
    result.removed_requests += removed_baseline
    return result


def advance_scenario(
    db: Session,
    demo_run_id: str,
    transition: str,
) -> ScenarioAdvanceOut:
    run = db.scalar(
        select(DemoRun).where(
            DemoRun.id == demo_run_id,
            DemoRun.estado == "ACTIVE",
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Ejecución demo activa no encontrada")
    response = get_scenario_simulation_port().advance_scenario(
        simulation_id=settings.simulation_id,
        student_id=run.estudiante.banner_student_id,
        demo_run_id=run.id,
        transition=transition,
        idempotency_key=f"{run.id}:{transition}",
    )
    return ScenarioAdvanceOut(
        demo_run_id=response.demo_run_id,
        transition=response.transition,
        applied=response.applied,
        result=response.result,
    )
