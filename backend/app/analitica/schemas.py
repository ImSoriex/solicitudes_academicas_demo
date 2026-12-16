from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.analitica.models import EstadoExportacion, TipoExportacion
from app.solicitudes.models import (
    EstadoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
)


class FiltrosAnalitica(BaseModel):
    periodo_id: int | None = None
    colegio_id: int | None = None
    unidad_id: int | None = None
    curso_id: int | None = None
    estado: EstadoSolicitud | None = None
    resultado: ResultadoSolicitud | None = None
    fuente: FuenteResultado | None = None
    creado_desde: date | None = None
    creado_hasta: date | None = None

    @model_validator(mode="after")
    def validar_fechas(self):
        if (
            self.creado_desde is not None
            and self.creado_hasta is not None
            and self.creado_desde > self.creado_hasta
        ):
            raise ValueError("La fecha inicial no puede ser posterior a la final")
        return self


class ItemDimension(BaseModel):
    id: int
    codigo: str
    nombre: str
    padre_id: int | None = None


class DimensionesOut(BaseModel):
    periodos: list[ItemDimension]
    colegios: list[ItemDimension]
    unidades: list[ItemDimension]
    cursos: list[ItemDimension]
    estados: list[str]
    resultados: list[str]
    fuentes: list[str]


class IndicadoresOut(BaseModel):
    solicitudes: int
    abiertas: int
    cerradas: int
    canceladas: int
    estudiantes_distintos: int
    demandas_distintas: int
    cursos_distintos: int
    exitos_reportados: int
    no_resueltas: int
    resultados_desconocidos: int
    desistimientos: int
    promedio_horas_resolucion: float | None


class AgrupacionOut(BaseModel):
    clave: str
    etiqueta: str
    solicitudes: int
    estudiantes_distintos: int


class CursoProblemaOut(BaseModel):
    curso_id: int
    codigo: str
    nombre: str
    solicitudes: int
    estudiantes_distintos: int
    abiertas: int
    exitos_reportados: int


class DashboardOut(BaseModel):
    generado_en: datetime
    definiciones: dict[str, str]
    indicadores: IndicadoresOut
    por_periodo: list[AgrupacionOut]
    por_colegio: list[AgrupacionOut]
    por_unidad: list[AgrupacionOut]
    por_estado: list[AgrupacionOut]
    por_resultado: list[AgrupacionOut]
    por_fuente: list[AgrupacionOut]
    cursos_con_mas_solicitudes: list[CursoProblemaOut]


class ExportacionIn(BaseModel):
    tipo: TipoExportacion = TipoExportacion.ANALITICA
    incluir_identidades: bool = False
    filtros: FiltrosAnalitica = Field(default_factory=FiltrosAnalitica)

    @model_validator(mode="after")
    def identidad_solo_en_auditoria(self):
        if self.incluir_identidades and self.tipo != TipoExportacion.AUDITORIA:
            raise ValueError(
                "Las identidades solo pueden solicitarse en una exportación de auditoría"
            )
        return self


class ExportacionHistorialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tipo: TipoExportacion
    filtros: dict
    incluye_identidades: bool
    estado: EstadoExportacion
    nombre_archivo: str | None
    filas: dict
    sha256: str | None
    creado_en: datetime
    completado_en: datetime | None

