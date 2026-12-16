from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academico.models import (
    ContextoAcademico,
    HorarioSeccion,
    Inscripcion,
    ObservacionSeccion,
    VerificacionAcademica,
)
from app.auth.models import Estudiante
from app.catalogo.models import Curso, Periodo, Seccion, UnidadAcademica
from app.core.config import settings
from app.core.simulation_manifest import load_simulation_manifest
from app.integrations.banner.dto import AcademicContext, Course, Section, Term
from app.integrations.banner.errors import BannerError
from app.integrations.banner.gateway import BannerGateway, GatewayResult
from app.integrations.banner.provider import get_banner_gateway
from app.solicitudes.models import Solicitud


SOURCE_SYSTEM = "BANNER_SIMULATOR"
COMPONENTS = {"T": "TEORIA", "J": "EJERCICIO", "L": "LABORATORIO"}


def _validate_simulation(simulation_id: str) -> None:
    if simulation_id != settings.simulation_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El simulador respondió con un dataset distinto al configurado",
        )


def _unit_for(db: Session, course_code: str) -> UnidadAcademica:
    prefix = course_code.split("-", 1)[0]
    unit = db.scalar(select(UnidadAcademica).where(UnidadAcademica.codigo == prefix))
    if unit is None:
        raise RuntimeError(
            f"La unidad {prefix} debe existir antes de sincronizar el catálogo"
        )
    return unit


def _upsert_term(
    db: Session,
    item: Term,
    *,
    verified_at: datetime,
) -> Periodo:
    period = db.scalar(select(Periodo).where(Periodo.source_id == item.id))
    if period is None:
        period = db.scalar(select(Periodo).where(Periodo.codigo == item.code))
    if period is None:
        period = Periodo(
            codigo=item.code,
            nombre=item.name,
            fecha_inicio=item.starts_on,
            fecha_fin=item.ends_on,
            activo=item.active,
        )
        db.add(period)
        db.flush()
    period.nombre = item.name
    period.fecha_inicio = item.starts_on
    period.fecha_fin = item.ends_on
    period.activo = item.active
    period.source_system = SOURCE_SYSTEM
    period.simulation_id = settings.simulation_id
    period.source_id = item.id
    period.source_last_verified_at = verified_at
    period.data_context = {"part_of_term": item.part_of_term}
    return period


def _upsert_course(
    db: Session,
    item: Course,
    *,
    verified_at: datetime,
) -> Curso:
    course = db.scalar(select(Curso).where(Curso.codigo == item.code))
    unit = _unit_for(db, item.code)
    if course is None:
        course = Curso(
            codigo=item.code,
            nombre=item.title,
            unidad_id=unit.id,
            activo=True,
        )
        db.add(course)
        db.flush()
    course.nombre = item.title
    course.unidad_id = unit.id
    course.activo = True
    course.creditos = float(item.credits)
    course.procedencia_catalogo = item.provenance
    course.prerrequisitos = list(item.prerequisites)
    course.correquisitos = list(item.corequisites)
    course.source_system = SOURCE_SYSTEM
    course.simulation_id = settings.simulation_id
    course.source_id = item.id
    course.source_last_verified_at = verified_at
    course.data_context = {"prefix": item.prefix, "number": item.number}
    return course


def _upsert_section(
    db: Session,
    item: Section,
    *,
    verified_at: datetime,
) -> Seccion:
    period = db.scalar(select(Periodo).where(Periodo.source_id == item.term_id))
    if period is None:
        raise RuntimeError(f"No existe el periodo local {item.term_id}")
    course = _upsert_course(db, item.course, verified_at=verified_at)
    section = db.scalar(
        select(Seccion).where(
            Seccion.periodo_id == period.id,
            Seccion.nrc == item.nrc,
        )
    )
    if section is None:
        section = Seccion(
            periodo_id=period.id,
            curso_id=course.id,
            nrc=item.nrc,
        )
        db.add(section)
        db.flush()
    section.curso_id = course.id
    section.componente = COMPONENTS[item.component]
    section.capacidad_fisica = item.physical_capacity
    section.cupo_publicado = item.operational_capacity
    section.inscritos = item.enrolled
    section.cupos_disponibles = item.available
    section.liga_nrc = item.link_group
    section.liga_rel = item.required_link_group
    section.fuente = SOURCE_SYSTEM
    section.consultado_en = verified_at
    section.activa = True
    section.source_system = SOURCE_SYSTEM
    section.simulation_id = settings.simulation_id
    section.source_id = item.id
    section.source_last_verified_at = verified_at
    section.numero_seccion = item.section_number
    section.aula = item.room
    section.lista_espera = item.waitlist
    section.calificable = item.gradable
    section.data_context = {
        "component": item.component,
        "component_index": item.component_index,
        "own_credits": str(item.own_credits),
    }

    observation = db.scalar(
        select(ObservacionSeccion).where(
            ObservacionSeccion.seccion_id == section.id,
            ObservacionSeccion.consultado_en == verified_at,
        )
    )
    if observation is None:
        observation = ObservacionSeccion(
            seccion_id=section.id,
            consultado_en=verified_at,
            fuente=SOURCE_SYSTEM,
        )
        db.add(observation)
    observation.capacidad_fisica = item.physical_capacity
    observation.cupo_publicado = item.operational_capacity
    observation.inscritos = item.enrolled
    observation.cupos_disponibles = item.available
    observation.disponible = item.available > 0
    observation.source_system = SOURCE_SYSTEM
    observation.simulation_id = settings.simulation_id
    observation.source_last_verified_at = verified_at
    observation.data_context = {"waitlist": item.waitlist}

    existing_meetings = {
        (row.dia_semana, row.hora_inicio, row.hora_fin): row
        for row in db.scalars(
            select(HorarioSeccion).where(
                HorarioSeccion.seccion_id == section.id,
                HorarioSeccion.consultado_en == verified_at,
            )
        )
    }
    for meeting in item.meetings:
        key = (meeting.day_of_week, meeting.starts_at, meeting.ends_at)
        if key in existing_meetings:
            continue
        db.add(
            HorarioSeccion(
                seccion_id=section.id,
                dia_semana=meeting.day_of_week,
                hora_inicio=meeting.starts_at,
                hora_fin=meeting.ends_at,
                fecha_desde=item.starts_on,
                fecha_hasta=item.ends_on,
                fuente=SOURCE_SYSTEM,
                consultado_en=verified_at,
            )
        )
    return section


def sync_catalog(
    db: Session,
    *,
    gateway: BannerGateway | None = None,
    force_refresh: bool = False,
) -> tuple[list[Periodo], list[Curso], list[Seccion]]:
    gateway = gateway or get_banner_gateway()
    dataset = gateway.current_dataset(force_refresh=force_refresh).value
    _validate_simulation(dataset.id)
    manifest = load_simulation_manifest()
    expected_version = str(manifest["manifest_version"])
    if dataset.manifest_version != expected_version:
        raise RuntimeError(
            "La versión activa del simulador no coincide con el manifiesto: "
            f"responde {dataset.manifest_version} y se espera {expected_version}. "
            "Reconstruya y vuelva a iniciar banner-simulator antes de sincronizar "
            "el catálogo."
        )
    if dataset.seed != settings.synthetic_data_seed:
        raise RuntimeError("El simulador respondió con una semilla distinta")
    if dataset.student_count != settings.synthetic_student_count:
        raise RuntimeError("El simulador no contiene los 300 expedientes configurados")
    terms_result = gateway.list_terms(force_refresh=force_refresh)
    periods = [
        _upsert_term(db, item, verified_at=terms_result.verified_at)
        for item in terms_result.value
    ]
    db.flush()
    courses_by_code: dict[str, Curso] = {}
    sections: list[Seccion] = []
    for term in terms_result.value:
        courses_result = gateway.list_courses(
            term.id,
            force_refresh=force_refresh,
        )
        for item in courses_result.value:
            courses_by_code[item.code] = _upsert_course(
                db,
                item,
                verified_at=courses_result.verified_at,
            )
        db.flush()
        sections_result = gateway.list_sections(
            term.id,
            force_refresh=force_refresh,
            allow_stale=False,
        )
        sections.extend(
            _upsert_section(db, item, verified_at=sections_result.verified_at)
            for item in sections_result.value
        )
    db.flush()
    if len(sections) != 70:
        raise RuntimeError(f"Se esperaban 70 secciones y se recibieron {len(sections)}")
    return periods, list(courses_by_code.values()), sections


def refresh_sections(
    db: Session,
    sections: list[Seccion],
    *,
    gateway: BannerGateway | None = None,
    critical: bool,
) -> list[Seccion]:
    gateway = gateway or get_banner_gateway()
    refreshed: list[Seccion] = []
    for section in sections:
        result = gateway.get_section(
            section.nrc,
            force_refresh=True,
            allow_stale=not critical,
        )
        if critical and result.stale:
            raise BannerError("No se permiten datos obsoletos para esta acción")
        refreshed.append(
            _upsert_section(db, result.value, verified_at=result.verified_at)
        )
    db.flush()
    return refreshed


def persist_section_snapshots(
    db: Session,
    sections: list[Section],
    *,
    verified_at: datetime,
) -> list[Seccion]:
    """Persiste el estado autoritativo devuelto por una mutación del simulador."""

    persisted = [
        _upsert_section(db, item, verified_at=verified_at)
        for item in sections
    ]
    db.flush()
    return persisted


def refresh_academic_context(
    db: Session,
    solicitud: Solicitud,
    *,
    gateway: BannerGateway | None = None,
    critical: bool,
) -> GatewayResult[AcademicContext]:
    gateway = gateway or get_banner_gateway()
    student = db.get(Estudiante, solicitud.estudiante_id)
    if student is None:
        raise RuntimeError("La solicitud no tiene referencia estudiantil")
    term_id = solicitud.periodo.source_id or solicitud.periodo.codigo
    result = gateway.academic_context(
        student.banner_student_id,
        term_id,
        force_refresh=True,
        allow_stale=not critical,
    )
    _validate_simulation(result.value.meta.simulationId)
    if critical and result.stale:
        raise BannerError("No se permiten datos obsoletos para esta acción")

    cut = result.value.meta.lastVerifiedAt
    context = db.scalar(
        select(ContextoAcademico).where(
            ContextoAcademico.estudiante_id == student.id,
            ContextoAcademico.periodo_id == solicitud.periodo_id,
            ContextoAcademico.consultado_en == cut,
        )
    )
    if context is None:
        context = ContextoAcademico(
            estudiante_id=student.id,
            periodo_id=solicitud.periodo_id,
            consultado_en=cut,
            fuente=SOURCE_SYSTEM,
            inscripciones_completas=result.value.academic_summary.complete,
        )
        db.add(context)
    context.programas = [result.value.student.program]
    context.creditos_aprobados = result.value.student.approved_credits
    context.creditos_inscritos = result.value.academic_summary.enrolled_credits
    context.resumen_avance = "Contexto académico sintético consultado al simulador."
    context.demo_run_id = solicitud.demo_run_id
    context.source_system = SOURCE_SYSTEM
    context.simulation_id = result.value.meta.simulationId
    context.source_last_verified_at = cut
    context.data_context = {
        "synthetic_data": result.value.meta.syntheticData,
        "cache_stale": result.stale,
        "restrictions": [item.model_dump(mode="json") for item in result.value.restrictions],
        "permits": [item.model_dump(mode="json") for item in result.value.permits],
    }

    for item in result.value.enrollments:
        local_section = _upsert_section(db, item.section, verified_at=cut)
        enrollment = db.scalar(
            select(Inscripcion).where(
                Inscripcion.estudiante_id == student.id,
                Inscripcion.seccion_id == local_section.id,
                Inscripcion.consultado_en == cut,
            )
        )
        if enrollment is None:
            enrollment = Inscripcion(
                estudiante_id=student.id,
                seccion_id=local_section.id,
                consultado_en=cut,
                estado_banner=item.status,
                es_activa=item.active,
                fuente=SOURCE_SYSTEM,
            )
            db.add(enrollment)
        enrollment.estado_banner = item.status
        enrollment.es_activa = item.active
        enrollment.demo_run_id = item.demo_run_id or solicitud.demo_run_id
        enrollment.source_system = SOURCE_SYSTEM
        enrollment.simulation_id = result.value.meta.simulationId
        enrollment.source_last_verified_at = cut
        enrollment.data_context = {"origin": item.origin, "source_enrollment_id": item.id}
    db.flush()
    return result


def save_verification(
    db: Session,
    solicitud: Solicitud,
    *,
    purpose: str,
    context: AcademicContext,
) -> VerificacionAcademica:
    snapshot = VerificacionAcademica(
        solicitud_id=solicitud.id,
        demo_run_id=solicitud.demo_run_id,
        purpose=purpose,
        source_system=SOURCE_SYSTEM,
        simulation_id=context.meta.simulationId,
        source_last_verified_at=context.meta.lastVerifiedAt,
        data_context=context.model_dump(mode="json"),
    )
    db.add(snapshot)
    db.flush()
    return snapshot
