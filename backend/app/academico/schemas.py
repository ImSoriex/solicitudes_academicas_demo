import enum
from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.catalogo.schemas import CursoResumen


class EstadoCobertura(str, enum.Enum):
    SIN_DATOS = "SIN_DATOS"
    INCOMPLETA = "INCOMPLETA"
    COMPLETA = "COMPLETA"


class HorarioSeccionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    seccion_id: int
    dia_semana: int
    hora_inicio: time
    hora_fin: time
    fecha_desde: date
    fecha_hasta: date
    fuente: str
    consultado_en: datetime


class SeccionHorarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    periodo_id: int
    curso_id: int
    nrc: str
    componente: str
    capacidad_fisica: int | None
    cupo_publicado: int | None
    inscritos: int | None
    cupos_disponibles: int | None
    liga_nrc: str | None
    liga_rel: str | None
    fuente: str | None
    consultado_en: datetime | None
    curso: CursoResumen
    horarios: list[HorarioSeccionOut] = Field(default_factory=list)


class InscripcionHorarioOut(BaseModel):
    id: int
    estado_banner: str
    es_activa: bool
    fuente: str
    consultado_en: datetime
    seccion: SeccionHorarioOut


class ContextoAcademicoResumenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    programas: list[str] | None
    creditos_aprobados: Decimal | None
    creditos_inscritos: Decimal | None
    resumen_avance: str | None
    fuente: str
    consultado_en: datetime
    inscripciones_completas: bool


class HorarioEstudianteOut(BaseModel):
    estado_cobertura: EstadoCobertura
    contexto: ContextoAcademicoResumenOut | None
    inscripciones: list[InscripcionHorarioOut]
    antiguedad_horas: float | None
    datos_obsoletos: bool
    advertencias: list[str]
