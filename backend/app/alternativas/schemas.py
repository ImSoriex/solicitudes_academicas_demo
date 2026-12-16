from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.academico.schemas import EstadoCobertura
from app.alternativas.models import EstadoAlternativa, TipoAlternativa
from app.auth.schemas import UsuarioResumen
from app.catalogo.schemas import CursoResumen, HorarioSeccionResumen


class AlternativaBaseIn(BaseModel):
    version: int = Field(ge=1)
    tipo: TipoAlternativa
    seccion_ids: list[int] = Field(min_length=1, max_length=10)
    explicacion: str = Field(min_length=10, max_length=3000)
    requiere_gestion_previa: bool = False
    confirmo_datos_obsoletos: bool = False


class DecisionAlternativa(str, enum.Enum):
    ACEPTAR = "ACEPTAR"
    RECHAZAR = "RECHAZAR"


class AlternativaRespuestaIn(BaseModel):
    version: int = Field(ge=1)
    decision: DecisionAlternativa
    explicacion: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def exigir_motivo_rechazo(self):
        self.explicacion = self.explicacion.strip()
        if self.decision == DecisionAlternativa.RECHAZAR and len(self.explicacion) < 3:
            raise ValueError("Explica brevemente por qué la alternativa no te sirve")
        return self


class SeccionAlternativaOut(BaseModel):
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
    horarios: list[HorarioSeccionResumen] = Field(default_factory=list)


class AlternativaComponenteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alternativa_id: int
    seccion_id: int
    orden: int
    seccion: SeccionAlternativaOut


class AlternativaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    solicitud_id: int
    propuesta_por: int
    tipo: TipoAlternativa
    explicacion: str
    estado: EstadoAlternativa
    requiere_gestion_previa: bool
    datos_obsoletos_confirmados: bool
    datos_obsoletos_confirmados_por_id: int | None
    datos_obsoletos_confirmados_en: datetime | None
    advertencias: list[str]
    fuente_contexto: str | None
    corte_contexto_en: datetime | None
    cobertura_contexto: EstadoCobertura | None
    respuesta_estudiante: str | None
    creado_en: datetime
    respondido_en: datetime | None
    retirado_en: datetime | None
    superado_en: datetime | None
    proponente: UsuarioResumen
    componentes: list[AlternativaComponenteOut]


class AlternativaPreviewOut(BaseModel):
    valida: bool
    errores: list[str]
    advertencias: list[str]
    fuente_contexto: str | None
    corte_contexto_en: datetime | None
    cobertura_contexto: EstadoCobertura | None
    requiere_confirmacion_datos: bool
    secciones: list[SeccionAlternativaOut]
