from datetime import datetime, timezone
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.academico.models import ContextoAcademico, Inscripcion
from app.auth.models import Estudiante, Usuario
from app.catalogo.models import Curso, Periodo, Seccion, UnidadAcademica
from app.core.config import settings
from app.demo.models import DemoRun
from app.demo.service import reset_account, reset_full
from app.delegaciones.models import PlanAsignacionUnidad, ReglaAsignacionUnidad
from app.solicitudes.models import Solicitud


class FakeScenarioPort:
    def __init__(self) -> None:
        self.reset_run_calls: list[list[str]] = []
        self.reset_all_calls = 0
        self.affected_sections: list[SimpleNamespace] = []
        self.last_verified_at = datetime(2026, 11, 25, tzinfo=timezone.utc)

    def reset_demo_runs(self, run_ids: list[str]):
        self.reset_run_calls.append(run_ids)
        return SimpleNamespace(
            affected_sections=self.affected_sections,
            dataset=SimpleNamespace(
                id=settings.simulation_id,
                meta=SimpleNamespace(lastVerifiedAt=self.last_verified_at),
            ),
        )

    def reset_all(self):
        self.reset_all_calls += 1
        return SimpleNamespace()


def _student(db: Session, email: str) -> Estudiante:
    user_id = db.scalar(select(Usuario.id).where(Usuario.email == email))
    student = db.scalar(
        select(Estudiante).where(Estudiante.usuario_id == user_id)
    )
    student.es_interactivo = True
    return student


def _request(
    db: Session,
    *,
    code: str,
    student: Estudiante,
    course_code: str,
    run_id: str | None,
) -> Solicitud:
    course = db.scalar(select(Curso).where(Curso.codigo == course_code))
    period = db.scalar(select(Periodo).order_by(Periodo.id))
    request = Solicitud(
        codigo_publico=code,
        estudiante_id=student.id,
        demo_run_id=run_id,
        periodo_id=period.id,
        curso_id=course.id,
        unidad_id=course.unidad_id,
        explicacion=f"Solicitud sintética {code}",
    )
    db.add(request)
    db.flush()
    return request


def test_account_reset_removes_all_its_requests_and_creates_a_new_run(
    db: Session,
    monkeypatch,
) -> None:
    student = _student(db, "estudiante1@example.com")
    old_run = DemoRun(
        id="ACCOUNT-RUN-OLD",
        usuario_id=student.usuario_id,
        estudiante_id=student.id,
        estado="ACTIVE",
    )
    db.add(old_run)
    db.flush()
    _request(
        db,
        code="RUN-REQUEST",
        student=student,
        course_code="CMP-1",
        run_id=old_run.id,
    )
    legacy = _request(
        db,
        code="LEGACY-NO-RUN",
        student=student,
        course_code="EXT-1",
        run_id=None,
    )
    other_student = _student(db, "estudiante2@example.com")
    other_request = _request(
        db,
        code="OTHER-STU-REQUEST",
        student=other_student,
        course_code="CMP-1",
        run_id=None,
    )
    period = db.scalar(select(Periodo).order_by(Periodo.id))
    section = db.scalar(select(Seccion).where(Seccion.periodo_id == period.id))
    cutoff = datetime(2026, 11, 24, tzinfo=timezone.utc)
    student_context = ContextoAcademico(
        estudiante_id=student.id,
        periodo_id=period.id,
        programas=["Programa demo"],
        fuente="BANNER_SIMULATOR",
        consultado_en=cutoff,
        inscripciones_completas=True,
    )
    student_enrollment = Inscripcion(
        estudiante_id=student.id,
        seccion_id=section.id,
        estado_banner="REGISTERED",
        es_activa=True,
        fuente="BANNER_SIMULATOR",
        consultado_en=cutoff,
    )
    other_context = ContextoAcademico(
        estudiante_id=other_student.id,
        periodo_id=period.id,
        programas=["Programa demo"],
        fuente="BANNER_SIMULATOR",
        consultado_en=cutoff,
        inscripciones_completas=True,
    )
    other_enrollment = Inscripcion(
        estudiante_id=other_student.id,
        seccion_id=section.id,
        estado_banner="REGISTERED",
        es_activa=True,
        fuente="BANNER_SIMULATOR",
        consultado_en=cutoff,
    )
    db.add_all([
        student_context,
        student_enrollment,
        other_context,
        other_enrollment,
    ])
    db.commit()

    port = FakeScenarioPort()
    restored_section = SimpleNamespace(nrc=section.nrc)
    port.affected_sections = [restored_section]
    persisted: dict[str, object] = {}
    monkeypatch.setattr(
        "app.demo.service.get_scenario_simulation_port",
        lambda: port,
    )
    monkeypatch.setattr(
        "app.demo.service.persist_section_snapshots",
        lambda _db, sections, *, verified_at: persisted.update(
            sections=sections,
            verified_at=verified_at,
        ),
    )

    result = reset_account(db, student.usuario_id)

    assert port.reset_run_calls == [[old_run.id]]
    assert persisted == {
        "sections": [restored_section],
        "verified_at": port.last_verified_at,
    }
    assert result.scope == "ACCOUNT"
    assert result.reset_run_ids == [old_run.id]
    assert result.removed_requests == 2
    assert len(result.active_runs) == 1
    assert result.active_runs[0].id != old_run.id
    assert db.get(Solicitud, legacy.id) is None
    assert db.get(Solicitud, other_request.id) is not None
    assert db.get(ContextoAcademico, student_context.id) is None
    assert db.get(Inscripcion, student_enrollment.id) is None
    assert db.get(ContextoAcademico, other_context.id) is not None
    assert db.get(Inscripcion, other_enrollment.id) is not None
    assert db.scalar(
        select(func.count(Solicitud.id)).where(
            Solicitud.demo_run_id == old_run.id
        )
    ) == 0
    db.refresh(old_run)
    assert old_run.estado == "RESET"


def test_full_reset_recreates_baseline_and_all_interactive_runs(
    db: Session,
    monkeypatch,
) -> None:
    students = [
        _student(db, "estudiante1@example.com"),
        _student(db, "estudiante2@example.com"),
    ]
    old_runs: list[DemoRun] = []
    for index, student in enumerate(students, start=1):
        run = DemoRun(
            id=f"FULL-RUN-OLD-{index}",
            usuario_id=student.usuario_id,
            estudiante_id=student.id,
            estado="ACTIVE",
        )
        db.add(run)
        old_runs.append(run)
    db.flush()
    for index, (student, run) in enumerate(zip(students, old_runs), start=1):
        _request(
            db,
            code=f"FULL-RUN-REQUEST-{index}",
            student=student,
            course_code="CMP-1" if index == 1 else "EXT-1",
            run_id=run.id,
        )
    _request(
        db,
        code="SIM-REQ-OLD",
        student=students[0],
        course_code="EXT-1",
        run_id=None,
    )
    volume_student = Estudiante(
        usuario_id=None,
        codigo_demo="VOLUME-RESET-TEST",
        banner_student_id="VOLUME-RESET-TEST",
        nombre_demo="Estudiante de volumen para reset",
        es_interactivo=False,
    )
    db.add(volume_student)
    db.flush()

    coordinator = db.scalar(
        select(Usuario).where(Usuario.email == "coord1@example.com")
    )
    unit = db.scalar(select(UnidadAcademica).order_by(UnidadAcademica.id))
    course = db.scalar(
        select(Curso)
        .where(Curso.unidad_id == unit.id)
        .order_by(Curso.id)
    )
    active_plan = PlanAsignacionUnidad(
        unidad_id=unit.id,
        creado_por_id=coordinator.id,
        activo=True,
        alcance_aplicacion="SOLO_NUEVAS",
    )
    db.add(active_plan)
    db.flush()
    db.add(
        ReglaAsignacionUnidad(
            plan_id=active_plan.id,
            responsable_id=coordinator.id,
            curso_id=course.id,
            porcentaje=100,
        )
    )
    db.commit()

    port = FakeScenarioPort()
    monkeypatch.setattr(
        "app.demo.service.get_scenario_simulation_port",
        lambda: port,
    )

    def seed_replacement(session: Session) -> None:
        _request(
            session,
            code="SIM-REQ-RECREATED",
            student=volume_student,
            course_code="CMP-1",
            run_id=None,
        )

    monkeypatch.setattr("app.seed.seed_database", seed_replacement)

    result = reset_full(db)

    assert port.reset_all_calls == 1
    assert port.reset_run_calls == []
    assert result.scope == "FULL"
    assert result.removed_requests == 3
    assert len(result.active_runs) == 2
    assert db.scalar(
        select(func.count(Solicitud.id)).where(
            Solicitud.codigo_publico == "SIM-REQ-OLD"
        )
    ) == 0
    assert db.scalar(
        select(func.count(Solicitud.id)).where(
            Solicitud.codigo_publico == "SIM-REQ-RECREATED"
        )
    ) == 1
    assert db.scalar(
        select(func.count(DemoRun.id)).where(DemoRun.estado == "ACTIVE")
    ) == 2
    assert db.scalar(
        select(func.count(PlanAsignacionUnidad.id)).where(
            PlanAsignacionUnidad.activo.is_(True)
        )
    ) == 0
    db.refresh(active_plan)
    assert active_plan.reemplazado_en is not None
