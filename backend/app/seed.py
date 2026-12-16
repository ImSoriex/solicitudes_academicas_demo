from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.analitica.models import PermisoGlobal, PermisoGlobalUsuario
from app.auth.models import Estudiante, Usuario
from app.catalogo.models import (
    Colegio,
    CoordinadorUnidad,
    Curso,
    Periodo,
    Seccion,
    UnidadAcademica,
)
from app.core import model_registry as _model_registry  # noqa: F401
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.core.simulation_manifest import load_simulation_manifest
from app.delegaciones.models import DelegacionUnidad
from app.delegaciones.schemas import Potestad
from app.demo.models import DemoRun
from app.integrations.banner.sync import SOURCE_SYSTEM, sync_catalog
from app.solicitudes.models import (
    AccionPendiente,
    EstadoSolicitud,
    EventoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
    Solicitud,
    VisibilidadEvento,
)


INITIAL_RUN_NAMESPACE = uuid.UUID("94e44bad-3db2-40c5-bb4a-ac89f75d2fce")


def _manifest() -> dict[str, Any]:
    return load_simulation_manifest()


def _college(db: Session, code: str, name: str) -> Colegio:
    item = db.scalar(select(Colegio).where(Colegio.codigo == code))
    if item is None:
        item = Colegio(codigo=code, nombre=name, activo=True)
        db.add(item)
        db.flush()
    item.nombre = name
    item.activo = True
    return item


def _unit(
    db: Session,
    code: str,
    name: str,
    college: Colegio,
) -> UnidadAcademica:
    item = db.scalar(select(UnidadAcademica).where(UnidadAcademica.codigo == code))
    if item is None:
        item = UnidadAcademica(
            codigo=code,
            nombre=name,
            colegio_id=college.id,
            activa=True,
        )
        db.add(item)
        db.flush()
    item.nombre = name
    item.colegio_id = college.id
    item.activa = True
    return item


def _user(db: Session, email: str, name: str, password: str) -> Usuario:
    item = db.scalar(select(Usuario).where(Usuario.email == email))
    if item is None:
        item = Usuario(
            email=email,
            nombre=name,
            password_hash=hash_password(password),
            activo=True,
        )
        db.add(item)
        db.flush()
    else:
        # El seed es la fuente de verdad de las cuentas sintéticas. Reaplicar el
        # secreto permite rotarlo entre campañas sin recrear PostgreSQL.
        item.password_hash = hash_password(password)
    item.nombre = name
    item.activo = True
    return item


def _student_reference(
    db: Session,
    *,
    banner_student_id: str,
    display_name: str,
    user: Usuario | None,
    interactive: bool,
) -> Estudiante:
    item = db.scalar(
        select(Estudiante).where(
            Estudiante.banner_student_id == banner_student_id
        )
    )
    if item is None and user is not None:
        item = db.scalar(
            select(Estudiante).where(Estudiante.usuario_id == user.id)
        )
    if item is None:
        item = Estudiante(
            usuario_id=user.id if user else None,
            codigo_demo=banner_student_id,
            banner_student_id=banner_student_id,
            nombre_demo=display_name,
            es_interactivo=interactive,
        )
        db.add(item)
        db.flush()
    item.usuario_id = user.id if user else None
    item.codigo_demo = banner_student_id
    item.banner_student_id = banner_student_id
    item.nombre_demo = display_name
    item.es_interactivo = interactive
    return item


def _coordinator_link(db: Session, user: Usuario, unit: UnidadAcademica) -> None:
    item = db.get(CoordinadorUnidad, (user.id, unit.id))
    if item is None:
        db.add(
            CoordinadorUnidad(
                usuario_id=user.id,
                unidad_id=unit.id,
                activo=True,
            )
        )
    else:
        item.activo = True


def _delegation(
    db: Session,
    *,
    coordinator: Usuario,
    assistant: Usuario,
    unit: UnidadAcademica,
) -> None:
    current = db.scalar(
        select(DelegacionUnidad).where(
            DelegacionUnidad.unidad_id == unit.id,
            DelegacionUnidad.asistente_id == assistant.id,
            DelegacionUnidad.activa.is_(True),
        )
    )
    permissions = [
        Potestad.VER_CASOS.value,
        Potestad.TOMAR_CASO.value,
        Potestad.PEDIR_ACLARACION.value,
        Potestad.REGISTRAR_GESTION.value,
        Potestad.SOLICITAR_INSCRIPCION.value,
        Potestad.PROPONER_ALTERNATIVA.value,
        Potestad.CERRAR.value,
        Potestad.VER_CONTEXTO_ACADEMICO.value,
    ]
    if current is None:
        db.add(
            DelegacionUnidad(
                unidad_id=unit.id,
                coordinador_id=coordinator.id,
                asistente_id=assistant.id,
                permisos=permissions,
            )
        )
    else:
        current.coordinador_id = coordinator.id
        current.permisos = permissions


def _global_permissions(db: Session, user: Usuario) -> None:
    for permission in PermisoGlobal:
        item = db.scalar(
            select(PermisoGlobalUsuario).where(
                PermisoGlobalUsuario.usuario_id == user.id,
                PermisoGlobalUsuario.permiso == permission,
            )
        )
        if item is None:
            db.add(
                PermisoGlobalUsuario(
                    usuario_id=user.id,
                    permiso=permission,
                    concedido_por_id=None,
                    activo=True,
                )
            )
        else:
            item.activo = True


def _initial_run(db: Session, student: Estudiante) -> None:
    if student.usuario_id is None:
        return
    active = db.scalar(
        select(DemoRun).where(
            DemoRun.estudiante_id == student.id,
            DemoRun.estado == "ACTIVE",
        )
    )
    if active is None:
        db.add(
            DemoRun(
                id=str(
                    uuid.uuid5(
                        INITIAL_RUN_NAMESPACE,
                        f"{settings.simulation_id}:{student.banner_student_id}:initial",
                    )
                ),
                usuario_id=student.usuario_id,
                estudiante_id=student.id,
                estado="ACTIVE",
            )
        )


def _state_values(
    status_name: str,
    coordinator_id: int,
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "responsable_id": coordinator_id,
        "resultado": None,
        "fuente_resultado": None,
        "detalle_resultado": None,
        "cerrado_en": None,
        "resultado_en": None,
        "registrado_resultado_por": None,
    }
    if status_name == "SUBMITTED":
        return {
            **base,
            "estado": EstadoSolicitud.RECIBIDA,
            "accion_pendiente": AccionPendiente.COORDINACION_REVISAR,
            "responsable_id": None,
        }
    if status_name == "UNDER_REVIEW":
        return {
            **base,
            "estado": EstadoSolicitud.EN_REVISION,
            "accion_pendiente": AccionPendiente.COORDINACION_REVISAR,
        }
    if status_name == "INFORMATION_REQUIRED":
        return {
            **base,
            "estado": EstadoSolicitud.ESPERA_ESTUDIANTE,
            "accion_pendiente": AccionPendiente.ESTUDIANTE_ACLARAR,
        }
    if status_name == "PERMIT_GRANTED_NOT_ENROLLED":
        return {
            **base,
            "estado": EstadoSolicitud.ESPERA_INSCRIPCION,
            "accion_pendiente": AccionPendiente.ESTUDIANTE_INSCRIBIR,
        }
    if status_name == "ENROLLED":
        return {
            **base,
            "estado": EstadoSolicitud.CERRADA,
            "accion_pendiente": None,
            "resultado": ResultadoSolicitud.MATERIA_SOLICITADA,
            "fuente_resultado": FuenteResultado.BANNER,
            "detalle_resultado": "Resultado sintético precargado desde el simulador.",
        }
    if status_name == "REJECTED":
        return {
            **base,
            "estado": EstadoSolicitud.CERRADA,
            "accion_pendiente": None,
            "resultado": ResultadoSolicitud.NO_RESUELTA,
            "fuente_resultado": FuenteResultado.COORDINADOR_MANUAL,
            "detalle_resultado": "Caso sintético precargado sin resolución académica.",
        }
    if status_name == "WITHDRAWN":
        return {
            **base,
            "estado": EstadoSolicitud.CANCELADA,
            "accion_pendiente": None,
            "resultado": ResultadoSolicitud.DESISTIMIENTO,
            "fuente_resultado": FuenteResultado.ESTUDIANTE,
            "detalle_resultado": "Desistimiento sintético precargado.",
        }
    raise RuntimeError(f"Estado de seed no soportado: {status_name}")


def _request_assignments(students: list[Estudiante]) -> list[Estudiante]:
    # 24 referencias con un caso y seis referencias con dos casos.
    return [*students[:24], *students[24:30], *students[24:30]]


def _baseline_requests(
    db: Session,
    *,
    manifest: dict[str, Any],
    students: list[Estudiante],
    coordinator: Usuario,
    period: Periodo,
    courses: list[Curso],
) -> None:
    distribution = manifest["application_seed"]["status_distribution"]
    statuses = [
        name
        for name, count in distribution.items()
        for _ in range(int(count))
    ]
    assigned_students = _request_assignments(students)
    expected = int(manifest["application_seed"]["baseline_request_count"])
    if len(statuses) != expected or len(assigned_students) != expected:
        raise RuntimeError("La distribución de solicitudes no suma 36")

    generated_at = datetime.fromisoformat(
        manifest["generated_at"].replace("Z", "+00:00")
    )
    ordered_courses = sorted(courses, key=lambda item: item.codigo)
    for index, (student, status_name) in enumerate(
        zip(assigned_students, statuses, strict=True),
        start=1,
    ):
        code = f"SIM-REQ-{index:03d}"
        course = ordered_courses[(index - 1) % len(ordered_courses)]
        if index > 30:
            course = ordered_courses[(index + 7) % len(ordered_courses)]
        values = _state_values(status_name, coordinator.id)
        moment = generated_at + timedelta(minutes=index)
        request = db.scalar(
            select(Solicitud).where(Solicitud.codigo_publico == code)
        )
        if request is None:
            request = Solicitud(
                codigo_publico=code,
                estudiante_id=student.id,
                periodo_id=period.id,
                curso_id=course.id,
                unidad_id=course.unidad_id,
                explicacion=(
                    "Solicitud sintética precargada para dar volumen a la "
                    "bandeja de coordinación."
                ),
                creado_en=moment,
                actualizado_en=moment,
                version=1,
            )
            db.add(request)
            db.flush()
        request.estudiante_id = student.id
        request.periodo_id = period.id
        request.curso_id = course.id
        request.unidad_id = course.unidad_id
        request.demo_run_id = None
        request.seccion_preferida_id = None
        request.responsable_id = values.pop("responsable_id")
        request.asignado_por_id = (
            coordinator.id if request.responsable_id is not None else None
        )
        request.asignado_en = moment if request.responsable_id is not None else None
        for field, value in values.items():
            setattr(request, field, value)
        if request.estado in {EstadoSolicitud.CERRADA, EstadoSolicitud.CANCELADA}:
            request.resultado_en = moment
            request.cerrado_en = moment
            request.registrado_resultado_por = coordinator.id
        request.actualizado_en = moment

        event = db.scalar(
            select(EventoSolicitud).where(
                EventoSolicitud.solicitud_id == request.id,
                EventoSolicitud.tipo == f"SEED_{status_name}",
            )
        )
        if event is None:
            event = EventoSolicitud(
                solicitud_id=request.id,
                autor_id=coordinator.id,
                tipo=f"SEED_{status_name}",
                estado_anterior=None,
                estado_nuevo=request.estado,
                detalle=(
                    f"Caso sintético precargado con estado de manifiesto {status_name}."
                ),
                visibilidad=VisibilidadEvento.ESTUDIANTE,
                creado_en=moment,
            )
            db.add(event)
            db.flush()
        if request.accion_pendiente in {
            AccionPendiente.ESTUDIANTE_ACLARAR,
            AccionPendiente.ESTUDIANTE_INSCRIBIR,
        }:
            request.evento_accion_pendiente_id = event.id


def seed_database(db: Session) -> None:
    manifest = _manifest()
    if int(manifest["population"]["student_count"]) != 300:
        raise RuntimeError("El manifiesto debe contener exactamente 300 expedientes")

    technology = _college(db, "COL-TEC-DEMO", "Colegio Tecnológico Sintético")
    science = _college(db, "COL-CIE-DEMO", "Colegio de Ciencias Sintético")
    unit_cmp = _unit(
        db,
        "CMP",
        "Ingeniería en Ciencias de la Computación",
        technology,
    )
    unit_mac = _unit(
        db,
        "MAC",
        "Ingeniería en Matemáticas Aplicadas y Computación",
        science,
    )

    coordinator = _user(
        db,
        "coordinador1@example.com",
        "Coordinación Demo",
        settings.demo_coordinator_password,
    )
    assistant = _user(
        db,
        "colaborador1@example.com",
        "Asistencia Demo",
        settings.demo_assistant_password,
    )
    for unit in (unit_cmp, unit_mac):
        _coordinator_link(db, coordinator, unit)
        _delegation(
            db,
            coordinator=coordinator,
            assistant=assistant,
            unit=unit,
        )
    _global_permissions(db, coordinator)

    baseline_students = [
        _student_reference(
            db,
            banner_student_id=f"SYN-STU-{index:04d}",
            display_name=f"Estudiante Sintético {index:04d}",
            user=None,
            interactive=False,
        )
        for index in range(1, 31)
    ]
    interactive_students: list[Estudiante] = []
    if settings.demo_account_seed_enabled:
        for account_index, student_index in enumerate(range(31, 39), start=1):
            user = _user(
                db,
                f"estudiante{account_index}@example.com",
                f"Estudiante Demo {account_index:02d}",
                settings.demo_student_password,
            )
            student = _student_reference(
                db,
                banner_student_id=f"SYN-STU-{student_index:04d}",
                display_name=f"Estudiante Sintético {student_index:04d}",
                user=user,
                interactive=True,
            )
            interactive_students.append(student)
            _initial_run(db, student)
    db.flush()

    periods, courses, sections = sync_catalog(db, force_refresh=True)
    if len(courses) != len(manifest["courses"]) or len(sections) != 70:
        raise RuntimeError("El catálogo sincronizado no coincide con el manifiesto")
    period = next(
        item for item in periods if item.source_id == manifest["term"]["id"]
    )

    # Los fixtures demostrativos anteriores permanecen solo como historial si
    # ya estaban referenciados, pero dejan de aparecer como oferta vigente.
    for course in db.scalars(
        select(Curso).where(
            or_(Curso.source_system.is_(None), Curso.source_system != SOURCE_SYSTEM)
        )
    ):
        course.activo = False
    for section in db.scalars(
        select(Seccion).where(
            or_(Seccion.source_system.is_(None), Seccion.source_system != SOURCE_SYSTEM)
        )
    ):
        section.activa = False
    for old_period in db.scalars(
        select(Periodo).where(
            or_(Periodo.source_system.is_(None), Periodo.source_system != SOURCE_SYSTEM)
        )
    ):
        old_period.activo = False

    _baseline_requests(
        db,
        manifest=manifest,
        students=baseline_students,
        coordinator=coordinator,
        period=period,
        courses=courses,
    )
    db.flush()

    baseline_count = len(
        list(
            db.scalars(
                select(Solicitud.id).where(
                    Solicitud.codigo_publico.like("SIM-REQ-%"),
                    Solicitud.demo_run_id.is_(None),
                )
            )
        )
    )
    if baseline_count != settings.seeded_request_count:
        raise RuntimeError(
            f"Se esperaban {settings.seeded_request_count} solicitudes base y hay {baseline_count}"
        )
    if len(interactive_students) != int(
        manifest["population"]["interactive_student_accounts"]
    ):
        raise RuntimeError("No se sembraron las ocho cuentas interactivas")


def run() -> None:
    with SessionLocal() as db:
        try:
            seed_database(db)
            db.commit()
        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    run()
