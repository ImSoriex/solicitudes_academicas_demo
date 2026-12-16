from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.auth.schemas import UsuarioResumen
from app.catalogo.schemas import CursoResumen


class Potestad(str, enum.Enum):
    VER_CASOS = "VER_CASOS"
    TOMAR_CASO = "TOMAR_CASO"
    PEDIR_ACLARACION = "PEDIR_ACLARACION"
    REGISTRAR_GESTION = "REGISTRAR_GESTION"
    SOLICITAR_INSCRIPCION = "SOLICITAR_INSCRIPCION"
    PROPONER_ALTERNATIVA = "PROPONER_ALTERNATIVA"
    CERRAR = "CERRAR"
    REABRIR = "REABRIR"
    ASIGNAR_CASOS = "ASIGNAR_CASOS"
    VER_CONTEXTO_ACADEMICO = "VER_CONTEXTO_ACADEMICO"


class UnidadDelegacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    nombre: str


class DelegacionCreate(BaseModel):
    unidad_id: int = Field(ge=1)
    asistente_id: int = Field(ge=1)
    permisos: list[Potestad] = Field(min_length=1)

    @field_validator("permisos")
    @classmethod
    def normalizar_permisos(cls, value: list[Potestad]) -> list[Potestad]:
        return list(dict.fromkeys(value))


class DelegacionUpdate(BaseModel):
    permisos: list[Potestad] = Field(min_length=1)

    @field_validator("permisos")
    @classmethod
    def normalizar_permisos(cls, value: list[Potestad]) -> list[Potestad]:
        return list(dict.fromkeys(value))


class DelegacionRevocacionIn(BaseModel):
    motivo: str = Field(min_length=3, max_length=500)


class DelegacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    unidad_id: int
    coordinador_id: int
    asistente_id: int
    permisos: list[Potestad]
    activa: bool
    otorgada_en: datetime
    revocada_en: datetime | None
    motivo_revocacion: str | None
    unidad: UnidadDelegacionOut
    coordinador: UsuarioResumen
    asistente: UsuarioResumen


class CandidatoDelegacionOut(BaseModel):
    id: int
    nombre: str
    email: EmailStr
    tiene_delegacion_activa: bool


class ResponsableElegibleOut(BaseModel):
    id: int
    nombre: str
    email: EmailStr
    es_coordinador_titular: bool


class PotestadOut(BaseModel):
    codigo: Potestad
    nombre: str
    descripcion: str


class ReglaAsignacionIn(BaseModel):
    responsable_id: int = Field(ge=1)
    curso_id: int | None = Field(default=None, ge=1)
    porcentaje: int = Field(ge=1, le=100)


class AlcanceAplicacionPlan(str, enum.Enum):
    SOLO_NUEVAS = "SOLO_NUEVAS"
    SIN_ASIGNAR = "SIN_ASIGNAR"
    REBALANCEAR_ABIERTAS = "REBALANCEAR_ABIERTAS"


class PlanAsignacionUpdate(BaseModel):
    reglas: list[ReglaAsignacionIn] = Field(min_length=1)
    alcance_aplicacion: AlcanceAplicacionPlan = AlcanceAplicacionPlan.SOLO_NUEVAS
    incluir_protegidas: bool = False
    excluir_solicitud_ids: list[int] = Field(default_factory=list)

    @field_validator("excluir_solicitud_ids")
    @classmethod
    def normalizar_exclusiones(cls, value: list[int]) -> list[int]:
        if any(item < 1 for item in value):
            raise ValueError("Las solicitudes excluidas deben tener identificadores válidos")
        return list(dict.fromkeys(value))


class ReglaAsignacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    responsable_id: int
    curso_id: int | None
    porcentaje: int
    responsable: UsuarioResumen
    curso: CursoResumen | None


class PlanAsignacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    unidad_id: int
    creado_por_id: int
    activo: bool
    creado_en: datetime
    reemplazado_en: datetime | None
    alcance_aplicacion: AlcanceAplicacionPlan
    incluir_protegidas: bool
    excluir_solicitud_ids: list[int]
    casos_considerados: int
    casos_reasignados: int
    creado_por: UsuarioResumen
    reglas: list[ReglaAsignacionOut]


class MovimientoAsignacionOut(BaseModel):
    solicitud_id: int
    codigo_publico: str
    curso_id: int
    curso_codigo: str
    estado: str
    responsable_actual_id: int | None
    responsable_actual_nombre: str | None
    responsable_propuesto_id: int
    responsable_propuesto_nombre: str
    protegida: bool


class PrevisualizacionDistribucionOut(BaseModel):
    alcance_aplicacion: AlcanceAplicacionPlan
    casos_abiertos: int
    casos_considerados: int
    casos_sin_cambio: int
    casos_excluidos: int
    casos_protegidos_omitidos: int
    movimientos: list[MovimientoAsignacionOut]


class DistribucionUnidadOut(BaseModel):
    unidad: UnidadDelegacionOut
    participantes: list[ResponsableElegibleOut]
    cursos: list[CursoResumen]
    plan: PlanAsignacionOut | None

