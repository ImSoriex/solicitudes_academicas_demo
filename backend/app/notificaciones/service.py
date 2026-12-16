from __future__ import annotations

import logging
from collections.abc import Iterable

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.core.config import settings
from app.delegaciones.schemas import Potestad
from app.delegaciones.service import usuarios_con_potestad
from app.notificaciones.email import (
    destinatario_permitido,
    dominio_message_id,
    enviar_correo,
)
from app.notificaciones.models import (
    EstadoEntregaCorreo,
    Notificacion,
    ahora_utc,
)
from app.solicitudes.models import EventoSolicitud, Solicitud, VisibilidadEvento


logger = logging.getLogger(__name__)


EVENTOS_PARA_ESTUDIANTE = {
    "ALTERNATIVA_PROPUESTA": (
        "Coordinación propuso una alternativa",
        "Revisa las secciones propuestas y responde si la alternativa te sirve.",
    ),
    "ALTERNATIVA_RETIRADA": (
        "La alternativa fue retirada",
        "Coordinación retiró la propuesta y continuará revisando tu caso.",
    ),
    "ACLARACION_SOLICITADA": (
        "Necesitamos una aclaración",
        "Coordinación solicitó información adicional para continuar con tu caso.",
    ),
    "ESPERA_INSCRIPCION": (
        "Ya puedes intentar la inscripción",
        "Coordinación indicó que intentes inscribirte y reportes el resultado.",
    ),
    "CASO_CERRADO": (
        "Tu caso fue cerrado",
        "Coordinación registró un resultado y cerró tu caso.",
    ),
    "CASO_REABIERTO": (
        "Tu caso fue reabierto",
        "Coordinación reabrió tu caso para continuar la revisión.",
    ),
}

EVENTOS_PARA_COORDINACION = {
    "CASO_DEVUELTO_COORDINACION": (
        "Caso devuelto a coordinación",
        "La persona colaboradora responsable devolvió el caso e indicó el motivo.",
    ),
    "ALTERNATIVA_ACEPTADA": (
        "Alternativa aceptada",
        "El estudiante aceptó la alternativa propuesta.",
    ),
    "ALTERNATIVA_RECHAZADA": (
        "Alternativa rechazada",
        "El estudiante rechazó la alternativa y explicó por qué no le sirve.",
    ),
    "CREACION": (
        "Nueva solicitud recibida",
        "Hay una nueva solicitud pendiente de revisión en tu unidad.",
    ),
    "ACLARACION_RESPONDIDA": (
        "Aclaración respondida",
        "El estudiante respondió la aclaración solicitada.",
    ),
    "PROBLEMA_INSCRIPCION_REPORTADO": (
        "El problema de inscripción continúa",
        "El estudiante indicó que no logró completar la inscripción.",
    ),
    "INSCRIPCION_LOGRADA_REPORTADA": (
        "Inscripción reportada por el estudiante",
        "El estudiante informó que logró inscribirse; revisa el evento para conocer la evidencia disponible.",
    ),
    "SOLICITUD_CANCELADA": (
        "Solicitud cancelada",
        "El estudiante canceló una solicitud de tu unidad.",
    ),
}


def _estado_inicial_correo() -> EstadoEntregaCorreo:
    if settings.email_mode == "disabled":
        return EstadoEntregaCorreo.NO_SOLICITADO
    return EstadoEntregaCorreo.PENDIENTE


def _destinatarios_coordinacion(
    db: Session,
    solicitud: Solicitud,
) -> list[int]:
    if solicitud.responsable_id is not None:
        responsable_activo = db.scalar(
            select(Usuario.id).where(
                Usuario.id == solicitud.responsable_id,
                Usuario.activo.is_(True),
            )
        )
        if responsable_activo is not None:
            return [responsable_activo]

    return [
        usuario.id
        for usuario in usuarios_con_potestad(
            db,
            solicitud.unidad_id,
            Potestad.VER_CASOS,
        )
    ]


def crear_notificaciones_para_evento(
    db: Session,
    solicitud: Solicitud,
    evento: EventoSolicitud,
) -> list[Notificacion]:
    plantilla: tuple[str, str] | None = None
    destinatarios: list[int] = []

    if evento.tipo in EVENTOS_PARA_ESTUDIANTE:
        if evento.visibilidad == VisibilidadEvento.INTERNA:
            return []
        plantilla = EVENTOS_PARA_ESTUDIANTE[evento.tipo]
        if solicitud.estudiante.usuario_id is None:
            return []
        destinatarios = [solicitud.estudiante.usuario_id]
    elif evento.tipo in EVENTOS_PARA_COORDINACION:
        plantilla = EVENTOS_PARA_COORDINACION[evento.tipo]
        destinatarios = _destinatarios_coordinacion(db, solicitud)

    if plantilla is None:
        return []

    titulo, mensaje_base = plantilla
    mensaje = f"{mensaje_base} Caso {solicitud.codigo_publico}."
    notificaciones: list[Notificacion] = []
    for usuario_id in dict.fromkeys(destinatarios):
        if usuario_id == evento.autor_id:
            continue
        notificacion = Notificacion(
            usuario_id=usuario_id,
            solicitud_id=solicitud.id,
            evento_id=evento.id,
            titulo=titulo,
            mensaje=mensaje,
            email_estado=_estado_inicial_correo(),
        )
        db.add(notificacion)
        notificaciones.append(notificacion)

    if notificaciones:
        db.flush()
    return notificaciones


def _error_seguro(error: Exception) -> str:
    texto = " ".join(str(error).split()) or error.__class__.__name__
    return texto[:500]


def despachar_notificaciones(
    db: Session,
    notificacion_ids: Iterable[int],
) -> None:
    if settings.email_mode == "disabled":
        return

    for notificacion_id in dict.fromkeys(notificacion_ids):
        try:
            notificacion = db.get(Notificacion, notificacion_id)
            if not notificacion:
                continue
            if notificacion.email_estado not in {
                EstadoEntregaCorreo.PENDIENTE,
                EstadoEntregaCorreo.ERROR,
            }:
                continue
            if notificacion.email_intentos >= settings.email_max_attempts:
                continue

            destinatario = notificacion.usuario.email
            if not destinatario_permitido(destinatario):
                notificacion.email_estado = EstadoEntregaCorreo.BLOQUEADO
                notificacion.email_ultimo_error = (
                    "Destinatario fuera de EMAIL_RECIPIENT_ALLOWLIST"
                )
                db.commit()
                continue

            notificacion.email_intentos += 1
            enlace = (
                f"{settings.app_public_url.rstrip('/')}"
                f"/solicitudes/{notificacion.solicitud_id}"
            )
            enviar_correo(
                destinatario=destinatario,
                asunto=notificacion.titulo,
                mensaje=notificacion.mensaje,
                enlace=enlace,
                message_id=(
                    f"<notificacion-{notificacion.id}@{dominio_message_id()}>"
                ),
            )
            notificacion.email_estado = EstadoEntregaCorreo.ENVIADO
            notificacion.email_enviado_en = ahora_utc()
            notificacion.email_ultimo_error = None
            db.commit()
        except Exception as error:  # La acción de dominio ya fue confirmada.
            db.rollback()
            try:
                notificacion = db.get(Notificacion, notificacion_id)
                if notificacion:
                    notificacion.email_intentos += 1
                    notificacion.email_estado = EstadoEntregaCorreo.ERROR
                    notificacion.email_ultimo_error = _error_seguro(error)
                    db.commit()
            except Exception:
                db.rollback()
                logger.exception(
                    "No se pudo registrar el fallo de correo de la notificación %s",
                    notificacion_id,
                )
            else:
                logger.warning(
                    "Falló la entrega de correo de la notificación %s: %s",
                    notificacion_id,
                    _error_seguro(error),
                )


def reintentar_entregas_pendientes(db: Session, limite: int = 100) -> int:
    ids = list(
        db.scalars(
            select(Notificacion.id)
            .where(
                Notificacion.email_estado.in_(
                    [EstadoEntregaCorreo.PENDIENTE, EstadoEntregaCorreo.ERROR]
                ),
                Notificacion.email_intentos < settings.email_max_attempts,
            )
            .order_by(Notificacion.creado_en, Notificacion.id)
            .limit(limite)
        )
    )
    despachar_notificaciones(db, ids)
    return len(ids)


def listar_propias(
    db: Session,
    usuario_id: int,
    *,
    solo_no_leidas: bool,
    limite: int,
) -> tuple[list[Notificacion], int]:
    filtros = [Notificacion.usuario_id == usuario_id]
    if solo_no_leidas:
        filtros.append(Notificacion.leida_en.is_(None))
    items = list(
        db.scalars(
            select(Notificacion)
            .where(*filtros)
            .order_by(Notificacion.creado_en.desc(), Notificacion.id.desc())
            .limit(limite)
        ).unique()
    )
    no_leidas = db.scalar(
        select(func.count(Notificacion.id)).where(
            Notificacion.usuario_id == usuario_id,
            Notificacion.leida_en.is_(None),
        )
    ) or 0
    return items, no_leidas


def marcar_leida(
    db: Session,
    notificacion_id: int,
    usuario_id: int,
) -> Notificacion | None:
    notificacion = db.scalar(
        select(Notificacion).where(
            Notificacion.id == notificacion_id,
            Notificacion.usuario_id == usuario_id,
        )
    )
    if not notificacion:
        return None
    if notificacion.leida_en is None:
        notificacion.leida_en = ahora_utc()
        db.commit()
        db.refresh(notificacion)
    return notificacion


def marcar_solicitud_leida(
    db: Session,
    solicitud_id: int,
    usuario_id: int,
) -> int:
    result = db.execute(
        update(Notificacion)
        .where(
            Notificacion.solicitud_id == solicitud_id,
            Notificacion.usuario_id == usuario_id,
            Notificacion.leida_en.is_(None),
        )
        .values(leida_en=ahora_utc())
    )
    db.commit()
    return int(result.rowcount or 0)
