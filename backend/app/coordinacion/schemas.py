import enum

from pydantic import BaseModel

from app.solicitudes.schemas import SolicitudCoordinacionOut


class FiltroAsignacion(str, enum.Enum):
    MIOS = "MIOS"
    SIN_ASIGNAR = "SIN_ASIGNAR"
    TODOS = "TODOS"


class OrdenBandeja(str, enum.Enum):
    ACTUALIZACION = "ACTUALIZACION"
    NOVEDAD_RECIENTE = "NOVEDAD_RECIENTE"


class PaginaSolicitudesCoordinacion(BaseModel):
    items: list[SolicitudCoordinacionOut]
    page: int
    page_size: int
    total: int
    pages: int


__all__ = [
    "FiltroAsignacion",
    "PaginaSolicitudesCoordinacion",
    "OrdenBandeja",
    "SolicitudCoordinacionOut",
]
