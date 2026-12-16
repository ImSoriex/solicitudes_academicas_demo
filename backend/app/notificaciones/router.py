from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.auth.service import current_user
from app.core.db import get_db
from app.notificaciones.schemas import (
    BandejaNotificacionesOut,
    LecturaCasoOut,
    NotificacionOut,
)
from app.notificaciones.service import (
    listar_propias,
    marcar_leida,
    marcar_solicitud_leida,
)


router = APIRouter(prefix="/api/notificaciones", tags=["notificaciones"])


@router.get("", response_model=BandejaNotificacionesOut)
def listar_notificaciones(
    solo_no_leidas: bool = False,
    limite: Annotated[int, Query(ge=1, le=100)] = 30,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> BandejaNotificacionesOut:
    items, no_leidas = listar_propias(
        db,
        user.id,
        solo_no_leidas=solo_no_leidas,
        limite=limite,
    )
    return BandejaNotificacionesOut(items=items, no_leidas=no_leidas)


@router.post("/{notificacion_id}/lectura", response_model=NotificacionOut)
def leer_notificacion(
    notificacion_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> NotificacionOut:
    notificacion = marcar_leida(db, notificacion_id, user.id)
    if not notificacion:
        raise HTTPException(status_code=404, detail="Notificación no encontrada")
    return NotificacionOut.model_validate(notificacion)


@router.post(
    "/solicitudes/{solicitud_id}/lectura",
    response_model=LecturaCasoOut,
)
def leer_notificaciones_del_caso(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> LecturaCasoOut:
    return LecturaCasoOut(
        solicitud_id=solicitud_id,
        marcadas=marcar_solicitud_leida(db, solicitud_id, user.id),
    )
