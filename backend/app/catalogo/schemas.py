from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field


class HorarioSeccionResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dia_semana: int
    hora_inicio: time
    hora_fin: time
    fecha_desde: date
    fecha_hasta: date


class PeriodoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    nombre: str
    fecha_inicio: date
    fecha_fin: date


class CursoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    nombre: str
    unidad_id: int


class SeccionOut(BaseModel):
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
    horarios: list[HorarioSeccionResumen] = Field(default_factory=list)


class CursoResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    nombre: str


class PeriodoResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    nombre: str


class SeccionResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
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
    horarios: list[HorarioSeccionResumen] = Field(default_factory=list)
