from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, contains_eager

from app.auth.models import Estudiante, Usuario
from app.catalogo.models import CoordinadorUnidad, Seccion
from app.coordinacion.schemas import FiltroAsignacion, OrdenBandeja
from app.delegaciones.schemas import Potestad
from app.delegaciones.service import (
    coordina_unidad as coordina_unidad_directamente,
    unidades_con_potestad,
    unidades_coordinadas as unidades_coordinadas_directamente,
)
from app.notificaciones.models import Notificacion
from app.solicitudes.models import EstadoSolicitud, EventoSolicitud, Solicitud
from app.solicitudes.schemas import NovedadSolicitudOut


NOVEDADES = {
    "ACLARACION_RESPONDIDA": ("ACLARACION_RESPONDIDA", "Aclaración respondida"),
    "ALTERNATIVA_ACEPTADA": ("ALTERNATIVA_ACEPTADA", "Alternativa aceptada"),
    "ALTERNATIVA_RECHAZADA": ("ALTERNATIVA_RECHAZADA", "Alternativa rechazada"),
    "PROBLEMA_INSCRIPCION_REPORTADO": (
        "PROBLEMA_REPORTADO",
        "Problema reportado",
    ),
}


def _ultima_novedad_subquery(user_id: int):
    return (
        select(func.max(Notificacion.creado_en))
        .join(EventoSolicitud, EventoSolicitud.id == Notificacion.evento_id)
        .where(
            Notificacion.usuario_id == user_id,
            Notificacion.solicitud_id == Solicitud.id,
            Notificacion.leida_en.is_(None),
            EventoSolicitud.tipo.in_(tuple(NOVEDADES)),
        )
        .correlate(Solicitud)
        .scalar_subquery()
    )


def obtener_novedad_solicitud(
    db: Session,
    *,
    solicitud_id: int,
    user_id: int,
) -> NovedadSolicitudOut | None:
    notification = db.scalar(
        select(Notificacion)
        .join(EventoSolicitud, EventoSolicitud.id == Notificacion.evento_id)
        .where(
            Notificacion.usuario_id == user_id,
            Notificacion.solicitud_id == solicitud_id,
            Notificacion.leida_en.is_(None),
            EventoSolicitud.tipo.in_(tuple(NOVEDADES)),
        )
        .order_by(Notificacion.creado_en.desc(), Notificacion.id.desc())
        .limit(1)
    )
    if notification is None:
        return None
    category, label = NOVEDADES[notification.evento.tipo]
    return NovedadSolicitudOut(
        categoria=category,
        etiqueta=label,
        evento_tipo=notification.evento.tipo,
        notificacion_id=notification.id,
        creado_en=notification.creado_en,
    )


def unidades_coordinadas(db: Session, user_id: int) -> set[int]:
    return unidades_coordinadas_directamente(db, user_id)


def coordina_unidad(db: Session, user_id: int, unidad_id: int) -> bool:
    return coordina_unidad_directamente(db, user_id, unidad_id)


def listar_solicitudes_coordinacion(
    db: Session,
    user_id: int,
    *,
    page: int,
    page_size: int,
    estado: EstadoSolicitud | None = None,
    curso_id: int | None = None,
    q: str | None = None,
    asignacion: FiltroAsignacion = FiltroAsignacion.TODOS,
    con_novedades: bool = False,
    orden: OrdenBandeja = OrdenBandeja.ACTUALIZACION,
) -> tuple[list[Solicitud], int]:
    unidades = unidades_con_potestad(db, user_id, Potestad.VER_CASOS)
    if not unidades:
        return [], 0

    filtros = [Solicitud.unidad_id.in_(unidades)]
    if estado is not None:
        filtros.append(Solicitud.estado == estado)
    if curso_id is not None:
        filtros.append(Solicitud.curso_id == curso_id)
    if asignacion == FiltroAsignacion.MIOS:
        filtros.append(Solicitud.responsable_id == user_id)
    elif asignacion == FiltroAsignacion.SIN_ASIGNAR:
        filtros.append(Solicitud.responsable_id.is_(None))

    ultima_novedad = _ultima_novedad_subquery(user_id)
    if con_novedades:
        filtros.append(ultima_novedad.is_not(None))

    termino = q.strip() if q else ""
    if termino:
        termino_escapado = (
            termino.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        patron = f"%{termino_escapado}%"
        filtros.append(
            or_(
                Usuario.nombre.ilike(patron, escape="\\"),
                Usuario.email.ilike(patron, escape="\\"),
                Estudiante.codigo_demo.ilike(patron, escape="\\"),
                Estudiante.banner_student_id.ilike(patron, escape="\\"),
                Estudiante.nombre_demo.ilike(patron, escape="\\"),
                Solicitud.codigo_publico.ilike(patron, escape="\\"),
                Solicitud.seccion_preferida.has(
                    Seccion.nrc.ilike(patron, escape="\\")
                ),
                Solicitud.secciones_preferidas.any(
                    Seccion.nrc.ilike(patron, escape="\\")
                ),
            )
        )

    count_query = (
        select(func.count(Solicitud.id))
        .select_from(Solicitud)
        .join(
            Estudiante,
            Solicitud.estudiante_id == Estudiante.id,
        )
        .outerjoin(Usuario, Estudiante.usuario_id == Usuario.id)
        .where(*filtros)
    )
    total = db.scalar(count_query) or 0

    query = (
        select(Solicitud)
        .join(
            Estudiante,
            Solicitud.estudiante_id == Estudiante.id,
        )
        .outerjoin(Usuario, Estudiante.usuario_id == Usuario.id)
        .where(*filtros)
        .options(
            contains_eager(Solicitud.estudiante).contains_eager(
                Estudiante.usuario
            )
        )
        .order_by(
            *(
                (
                    ultima_novedad.desc().nullslast(),
                    Solicitud.actualizado_en.desc(),
                    Solicitud.id.desc(),
                )
                if orden == OrdenBandeja.NOVEDAD_RECIENTE
                else (Solicitud.actualizado_en.desc(), Solicitud.id.desc())
            )
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(db.scalars(query).unique()), total


def obtener_solicitud_coordinacion(
    db: Session,
    solicitud_id: int,
    user_id: int,
) -> Solicitud | None:
    solicitud = db.get(Solicitud, solicitud_id)
    if not solicitud or solicitud.unidad_id not in unidades_con_potestad(
        db,
        user_id,
        Potestad.VER_CASOS,
    ):
        return None
    return solicitud
