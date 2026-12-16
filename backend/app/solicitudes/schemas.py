import enum
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.auth.schemas import EstudianteResumen, UsuarioResumen
from app.catalogo.schemas import (
    CursoResumen,
    HorarioSeccionResumen,
    PeriodoResumen,
    SeccionResumen,
)
from app.solicitudes.models import (
    AccionPendiente,
    EstadoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
    VisibilidadEvento,
)


class CursoSeccionUnitario(BaseModel):
    curso_id: int
    seccion_preferida_id: int | None = None
    seccion_preferida_ids: list[int] = Field(default_factory=list, max_length=4)
    explicacion: str = Field(min_length=10, max_length=3000)

    @model_validator(mode="after")
    def normalizar_secciones_preferidas(self):
        ids = list(self.seccion_preferida_ids)
        if self.seccion_preferida_id is not None:
            if ids and self.seccion_preferida_id != ids[0]:
                raise ValueError(
                    "La sección preferida singular debe ser la primera de la combinación"
                )
            if not ids:
                ids = [self.seccion_preferida_id]
        if len(ids) != len(set(ids)):
            raise ValueError("No se puede repetir una sección preferida")
        self.seccion_preferida_ids = ids
        self.seccion_preferida_id = ids[0] if ids else None
        return self


class SolicitudCreate(BaseModel):
    periodo_id: int
    cursos: list[CursoSeccionUnitario] = Field(min_length=1)


class VersionIn(BaseModel):
    version: int = Field(ge=1)


class AsignacionIn(VersionIn):
    responsable_id: int | None = Field(default=None, ge=1)


class AccionConDetalleIn(VersionIn):
    detalle: str = Field(min_length=3, max_length=2000)


class ResultadoIntentoInscripcion(str, enum.Enum):
    LOGRADA = "LOGRADA"
    PROBLEMA_PERSISTE = "PROBLEMA_PERSISTE"


class ReporteIntentoInscripcionIn(VersionIn):
    resultado: ResultadoIntentoInscripcion
    detalle: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def exigir_detalle_si_persiste(self):
        self.detalle = self.detalle.strip()
        if (
            self.resultado == ResultadoIntentoInscripcion.PROBLEMA_PERSISTE
            and len(self.detalle) < 3
        ):
            raise ValueError(
                "Explica brevemente por qué el problema de inscripción continúa"
            )
        return self


class CierreIn(AccionConDetalleIn):
    resultado: ResultadoSolicitud
    fuente_resultado: FuenteResultado


class EventoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    solicitud_id: int
    autor_id: int
    autor: UsuarioResumen
    tipo: str
    estado_anterior: EstadoSolicitud | None
    estado_nuevo: EstadoSolicitud
    detalle: str
    visibilidad: VisibilidadEvento
    creado_en: datetime


class SeccionSolicitudPublicaResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nrc: str
    componente: str
    cupo_publicado: int | None
    inscritos: int | None
    cupos_disponibles: int | None
    consultado_en: datetime | None
    horarios: list[HorarioSeccionResumen] = Field(default_factory=list)


class SolicitudOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo_publico: str
    estudiante_id: int
    periodo_id: int
    curso_id: int
    unidad_id: int
    seccion_preferida_id: int | None
    responsable_id: int | None
    asignado_por_id: int | None
    asignado_en: datetime | None
    regla_asignacion_id: int | None
    regla_asignacion_origen_id: int | None
    asignacion_manual_protegida: bool
    explicacion: str
    estado: EstadoSolicitud
    accion_pendiente: AccionPendiente | None
    evento_accion_pendiente_id: int | None
    alternativa_inscripcion_id: int | None
    contexto_accion_pendiente: EventoOut | None = Field(
        default=None,
        validation_alias="evento_accion_pendiente",
    )
    resultado: ResultadoSolicitud | None
    fuente_resultado: FuenteResultado | None
    detalle_resultado: str | None
    resultado_en: datetime | None
    cerrado_en: datetime | None
    version: int
    creado_en: datetime
    actualizado_en: datetime
    curso: CursoResumen
    periodo: PeriodoResumen
    seccion_preferida: SeccionSolicitudPublicaResumen | None
    secciones_preferidas: list[SeccionSolicitudPublicaResumen] = Field(
        default_factory=list
    )
    responsable: UsuarioResumen | None
    asignado_por: UsuarioResumen | None
    acciones_disponibles: list[str] = Field(default_factory=list)


class NovedadSolicitudOut(BaseModel):
    categoria: str
    etiqueta: str
    evento_tipo: str
    notificacion_id: int
    creado_en: datetime


class SolicitudCoordinacionOut(SolicitudOut):
    seccion_preferida: SeccionResumen | None
    secciones_preferidas: list[SeccionResumen] = Field(default_factory=list)
    estudiante: EstudianteResumen
    novedad: NovedadSolicitudOut | None = None
