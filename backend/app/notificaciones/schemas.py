from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    solicitud_id: int
    evento_id: int
    codigo_solicitud: str
    titulo: str
    mensaje: str
    leida_en: datetime | None
    creado_en: datetime


class BandejaNotificacionesOut(BaseModel):
    items: list[NotificacionOut]
    no_leidas: int


class LecturaCasoOut(BaseModel):
    solicitud_id: int
    marcadas: int
