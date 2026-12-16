from datetime import datetime, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.academico.models import ContextoAcademico, HorarioSeccion, Inscripcion
from app.academico.schemas import (
    ContextoAcademicoResumenOut,
    EstadoCobertura,
    HorarioEstudianteOut,
    HorarioSeccionOut,
    InscripcionHorarioOut,
    SeccionHorarioOut,
)
from app.catalogo.models import Seccion
from app.core.config import settings
from app.integrations.banner.errors import BannerError
from app.integrations.banner.provider import is_provider_backed_period
from app.integrations.banner.sync import refresh_academic_context
from app.solicitudes.models import Solicitud


def _edad_horas(consultado_en: datetime) -> float:
    corte = consultado_en
    if corte.tzinfo is None:
        corte = corte.replace(tzinfo=timezone.utc)
    return max(0.0, (datetime.now(timezone.utc) - corte).total_seconds() / 3600)


def _inscripciones_al_corte(
    db: Session,
    *,
    estudiante_id: int,
    periodo_id: int,
    consultado_en: datetime,
) -> list[Inscripcion]:
    ultimos_cortes = (
        select(
            Inscripcion.seccion_id.label("seccion_id"),
            func.max(Inscripcion.consultado_en).label("consultado_en"),
        )
        .join(Seccion, Seccion.id == Inscripcion.seccion_id)
        .where(
            Inscripcion.estudiante_id == estudiante_id,
            Seccion.periodo_id == periodo_id,
            Inscripcion.consultado_en <= consultado_en,
        )
        .group_by(Inscripcion.seccion_id)
        .subquery()
    )
    query = (
        select(Inscripcion)
        .join(
            ultimos_cortes,
            and_(
                ultimos_cortes.c.seccion_id == Inscripcion.seccion_id,
                ultimos_cortes.c.consultado_en == Inscripcion.consultado_en,
            ),
        )
        .where(
            Inscripcion.estudiante_id == estudiante_id,
            Inscripcion.es_activa.is_(True),
        )
        .order_by(Inscripcion.seccion_id)
    )
    return list(db.scalars(query).unique())


def horarios_secciones_al_corte(
    db: Session,
    seccion_ids: list[int],
    consultado_en: datetime,
) -> dict[int, list[HorarioSeccion]]:
    horarios_por_seccion: dict[int, list[HorarioSeccion]] = {
        seccion_id: [] for seccion_id in seccion_ids
    }
    if not seccion_ids:
        return horarios_por_seccion
    ultimos_horarios = (
        select(
            HorarioSeccion.seccion_id.label("seccion_id"),
            func.max(HorarioSeccion.consultado_en).label("consultado_en"),
        )
        .where(
            HorarioSeccion.seccion_id.in_(seccion_ids),
            HorarioSeccion.consultado_en <= consultado_en,
        )
        .group_by(HorarioSeccion.seccion_id)
        .subquery()
    )
    horarios = db.scalars(
        select(HorarioSeccion)
        .join(
            ultimos_horarios,
            and_(
                ultimos_horarios.c.seccion_id == HorarioSeccion.seccion_id,
                ultimos_horarios.c.consultado_en
                == HorarioSeccion.consultado_en,
            ),
        )
        .order_by(
            HorarioSeccion.seccion_id,
            HorarioSeccion.dia_semana,
            HorarioSeccion.hora_inicio,
        )
    )
    for horario in horarios:
        horarios_por_seccion[horario.seccion_id].append(horario)
    return horarios_por_seccion


def obtener_horario_estudiante(
    db: Session,
    solicitud: Solicitud,
    *,
    refrescar: bool = True,
) -> HorarioEstudianteOut:
    error_actualizacion: str | None = None
    if (
        refrescar
        and is_provider_backed_period(solicitud.periodo)
    ):
        try:
            refresh_academic_context(db, solicitud, critical=False)
            db.commit()
        except BannerError:
            db.rollback()
            error_actualizacion = (
                "No fue posible actualizar el simulador; se muestra la última "
                "fotografía local disponible, si aún es utilizable."
            )

    contexto = db.scalar(
        select(ContextoAcademico)
        .where(
            ContextoAcademico.estudiante_id == solicitud.estudiante_id,
            ContextoAcademico.periodo_id == solicitud.periodo_id,
        )
        .order_by(
            ContextoAcademico.consultado_en.desc(),
            ContextoAcademico.id.desc(),
        )
        .limit(1)
    )
    if contexto is None:
        return HorarioEstudianteOut(
            estado_cobertura=EstadoCobertura.SIN_DATOS,
            contexto=None,
            inscripciones=[],
            antiguedad_horas=None,
            datos_obsoletos=False,
            advertencias=[
                *([error_actualizacion] if error_actualizacion else []),
                "No existen datos académicos importados para este estudiante y periodo. "
                "No se puede concluir que su horario esté libre."
            ],
        )

    max_age_hours = min(
        settings.academic_data_max_age_hours,
        settings.banner_stale_fallback_seconds / 3600,
    )
    initial_age = _edad_horas(contexto.consultado_en)
    if error_actualizacion and initial_age > max_age_hours:
        return HorarioEstudianteOut(
            estado_cobertura=EstadoCobertura.SIN_DATOS,
            contexto=None,
            inscripciones=[],
            antiguedad_horas=round(initial_age, 1),
            datos_obsoletos=True,
            advertencias=[
                error_actualizacion,
                "La última fotografía local superó el límite visual de "
                f"{max_age_hours:g} horas y no se muestra como contexto vigente.",
            ],
        )

    inscripciones = _inscripciones_al_corte(
        db,
        estudiante_id=solicitud.estudiante_id,
        periodo_id=solicitud.periodo_id,
        consultado_en=contexto.consultado_en,
    )
    section_ids = [item.seccion_id for item in inscripciones]
    horarios_por_seccion = horarios_secciones_al_corte(
        db,
        section_ids,
        contexto.consultado_en,
    )

    inscripciones_out: list[InscripcionHorarioOut] = []
    advertencias: list[str] = []
    if error_actualizacion:
        advertencias.append(error_actualizacion)
    for inscripcion in inscripciones:
        bloques = horarios_por_seccion.get(inscripcion.seccion_id, [])
        if not bloques:
            advertencias.append(
                f"La sección NRC {inscripcion.seccion.nrc} no tiene bloques "
                "de horario utilizables; su compatibilidad es desconocida."
            )
        seccion_out = SeccionHorarioOut.model_validate(
            inscripcion.seccion
        ).model_copy(
            update={
                "horarios": [
                    HorarioSeccionOut.model_validate(bloque) for bloque in bloques
                ]
            }
        )
        inscripciones_out.append(
            InscripcionHorarioOut(
                id=inscripcion.id,
                estado_banner=inscripcion.estado_banner,
                es_activa=inscripcion.es_activa,
                fuente=inscripcion.fuente,
                consultado_en=inscripcion.consultado_en,
                seccion=seccion_out,
            )
        )

    estado = (
        EstadoCobertura.COMPLETA
        if contexto.inscripciones_completas
        else EstadoCobertura.INCOMPLETA
    )
    if not contexto.inscripciones_completas:
        advertencias.insert(
            0,
            "Los datos importados indican que la lista de inscripciones es parcial. "
            "La ausencia de una clase no significa que el horario esté libre.",
        )
    antiguedad = _edad_horas(contexto.consultado_en)
    obsoleto = antiguedad > max_age_hours
    if obsoleto:
        advertencias.insert(
            0,
            "La antigüedad de los datos académicos supera "
            f"{max_age_hours:g} horas. Actualiza el simulador antes de "
            "confirmar una acción académica.",
        )

    return HorarioEstudianteOut(
        estado_cobertura=estado,
        contexto=ContextoAcademicoResumenOut.model_validate(contexto),
        inscripciones=inscripciones_out,
        antiguedad_horas=round(antiguedad, 1),
        datos_obsoletos=obsoleto,
        advertencias=advertencias,
    )
