from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import Select, distinct, func, select, tuple_
from sqlalchemy.orm import Session

from app.analitica.schemas import (
    AgrupacionOut,
    CursoProblemaOut,
    DashboardOut,
    DimensionesOut,
    FiltrosAnalitica,
    IndicadoresOut,
    ItemDimension,
)
from app.catalogo.models import Colegio, Curso, Periodo, UnidadAcademica
from app.solicitudes.models import (
    EstadoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
    Solicitud,
)


ESTADOS_ABIERTOS = tuple(
    estado
    for estado in EstadoSolicitud
    if estado not in {EstadoSolicitud.CERRADA, EstadoSolicitud.CANCELADA}
)
RESULTADOS_EXITOSOS = (
    ResultadoSolicitud.MATERIA_SOLICITADA,
    ResultadoSolicitud.OTRA_MATERIA,
)


DEFINICIONES = {
    "solicitudes": "Filas de solicitud; una alternativa no crea otra solicitud.",
    "estudiantes_distintos": "Estudiantes únicos con al menos una solicitud filtrada.",
    "demandas_distintas": (
        "Combinaciones únicas estudiante–curso–periodo; separa reiteraciones "
        "históricas de la demanda académica."
    ),
    "exitos_reportados": (
        "Casos cuyo resultado registrado es materia solicitada u otra materia; "
        "no implica verificación en Banner."
    ),
    "promedio_horas_resolucion": (
        "Promedio entre creación y cierre para filas con fecha de cierre."
    ),
}


def predicados_solicitud(filtros: FiltrosAnalitica) -> list:
    condiciones = []
    if filtros.periodo_id is not None:
        condiciones.append(Solicitud.periodo_id == filtros.periodo_id)
    if filtros.colegio_id is not None:
        condiciones.append(
            Solicitud.unidad_id.in_(
                select(UnidadAcademica.id).where(
                    UnidadAcademica.colegio_id == filtros.colegio_id
                )
            )
        )
    if filtros.unidad_id is not None:
        condiciones.append(Solicitud.unidad_id == filtros.unidad_id)
    if filtros.curso_id is not None:
        condiciones.append(Solicitud.curso_id == filtros.curso_id)
    if filtros.estado is not None:
        condiciones.append(Solicitud.estado == filtros.estado)
    if filtros.resultado is not None:
        condiciones.append(Solicitud.resultado == filtros.resultado)
    if filtros.fuente is not None:
        condiciones.append(Solicitud.fuente_resultado == filtros.fuente)
    if filtros.creado_desde is not None:
        desde = datetime.combine(
            filtros.creado_desde,
            time.min,
            tzinfo=timezone.utc,
        )
        condiciones.append(Solicitud.creado_en >= desde)
    if filtros.creado_hasta is not None:
        hasta_exclusivo = datetime.combine(
            filtros.creado_hasta + timedelta(days=1),
            time.min,
            tzinfo=timezone.utc,
        )
        condiciones.append(Solicitud.creado_en < hasta_exclusivo)
    return condiciones


def consulta_solicitudes_filtradas(
    filtros: FiltrosAnalitica,
) -> Select:
    return select(Solicitud).where(*predicados_solicitud(filtros))


def listar_dimensiones(db: Session) -> DimensionesOut:
    periodos = list(db.scalars(select(Periodo).order_by(Periodo.fecha_inicio.desc())))
    colegios = list(db.scalars(select(Colegio).order_by(Colegio.codigo)))
    unidades = list(db.scalars(select(UnidadAcademica).order_by(UnidadAcademica.codigo)))
    cursos = list(db.scalars(select(Curso).order_by(Curso.codigo)))
    return DimensionesOut(
        periodos=[
            ItemDimension(id=item.id, codigo=item.codigo, nombre=item.nombre)
            for item in periodos
        ],
        colegios=[
            ItemDimension(id=item.id, codigo=item.codigo, nombre=item.nombre)
            for item in colegios
        ],
        unidades=[
            ItemDimension(
                id=item.id,
                codigo=item.codigo,
                nombre=item.nombre,
                padre_id=item.colegio_id,
            )
            for item in unidades
        ],
        cursos=[
            ItemDimension(
                id=item.id,
                codigo=item.codigo,
                nombre=item.nombre,
                padre_id=item.unidad_id,
            )
            for item in cursos
        ],
        estados=[item.value for item in EstadoSolicitud],
        resultados=[item.value for item in ResultadoSolicitud],
        fuentes=[item.value for item in FuenteResultado],
    )


def _base_subquery(filtros: FiltrosAnalitica):
    return (
        select(
            Solicitud.id,
            Solicitud.estudiante_id,
            Solicitud.periodo_id,
            Solicitud.curso_id,
            Solicitud.unidad_id,
            Solicitud.estado,
            Solicitud.resultado,
            Solicitud.fuente_resultado,
            Solicitud.creado_en,
            Solicitud.cerrado_en,
        )
        .where(*predicados_solicitud(filtros))
        .subquery()
    )


def _indicadores(db: Session, base) -> IndicadoresOut:
    duracion_horas = func.extract(
        "epoch",
        base.c.cerrado_en - base.c.creado_en,
    ) / 3600.0
    row = db.execute(
        select(
            func.count(base.c.id).label("solicitudes"),
            func.count(base.c.id)
            .filter(base.c.estado.in_(ESTADOS_ABIERTOS))
            .label("abiertas"),
            func.count(base.c.id)
            .filter(base.c.estado == EstadoSolicitud.CERRADA)
            .label("cerradas"),
            func.count(base.c.id)
            .filter(base.c.estado == EstadoSolicitud.CANCELADA)
            .label("canceladas"),
            func.count(distinct(base.c.estudiante_id)).label(
                "estudiantes_distintos"
            ),
            func.count(
                distinct(
                    tuple_(
                        base.c.estudiante_id,
                        base.c.curso_id,
                        base.c.periodo_id,
                    )
                )
            ).label("demandas_distintas"),
            func.count(distinct(base.c.curso_id)).label("cursos_distintos"),
            func.count(base.c.id)
            .filter(base.c.resultado.in_(RESULTADOS_EXITOSOS))
            .label("exitos_reportados"),
            func.count(base.c.id)
            .filter(base.c.resultado == ResultadoSolicitud.NO_RESUELTA)
            .label("no_resueltas"),
            func.count(base.c.id)
            .filter(base.c.resultado == ResultadoSolicitud.DESCONOCIDO)
            .label("resultados_desconocidos"),
            func.count(base.c.id)
            .filter(base.c.resultado == ResultadoSolicitud.DESISTIMIENTO)
            .label("desistimientos"),
            func.avg(duracion_horas)
            .filter(base.c.cerrado_en.is_not(None))
            .label("promedio_horas_resolucion"),
        ).select_from(base)
    ).one()
    promedio = (
        round(float(row.promedio_horas_resolucion), 2)
        if row.promedio_horas_resolucion is not None
        else None
    )
    return IndicadoresOut(
        solicitudes=row.solicitudes,
        abiertas=row.abiertas,
        cerradas=row.cerradas,
        canceladas=row.canceladas,
        estudiantes_distintos=row.estudiantes_distintos,
        demandas_distintas=row.demandas_distintas,
        cursos_distintos=row.cursos_distintos,
        exitos_reportados=row.exitos_reportados,
        no_resueltas=row.no_resueltas,
        resultados_desconocidos=row.resultados_desconocidos,
        desistimientos=row.desistimientos,
        promedio_horas_resolucion=promedio,
    )


def _agrupar_catalogo(db: Session, base, modelo, id_columna) -> list[AgrupacionOut]:
    rows = db.execute(
        select(
            modelo.id,
            modelo.codigo,
            modelo.nombre,
            func.count(base.c.id).label("solicitudes"),
            func.count(distinct(base.c.estudiante_id)).label("estudiantes"),
        )
        .select_from(base)
        .join(modelo, modelo.id == id_columna)
        .group_by(modelo.id, modelo.codigo, modelo.nombre)
        .order_by(func.count(base.c.id).desc(), modelo.codigo)
    )
    return [
        AgrupacionOut(
            clave=str(row.id),
            etiqueta=f"{row.codigo} · {row.nombre}",
            solicitudes=row.solicitudes,
            estudiantes_distintos=row.estudiantes,
        )
        for row in rows
    ]


def _agrupar_colegio(db: Session, base) -> list[AgrupacionOut]:
    rows = db.execute(
        select(
            Colegio.id,
            Colegio.codigo,
            Colegio.nombre,
            func.count(base.c.id).label("solicitudes"),
            func.count(distinct(base.c.estudiante_id)).label("estudiantes"),
        )
        .select_from(base)
        .join(UnidadAcademica, UnidadAcademica.id == base.c.unidad_id)
        .join(Colegio, Colegio.id == UnidadAcademica.colegio_id)
        .group_by(Colegio.id, Colegio.codigo, Colegio.nombre)
        .order_by(func.count(base.c.id).desc(), Colegio.codigo)
    )
    return [
        AgrupacionOut(
            clave=str(row.id),
            etiqueta=f"{row.codigo} · {row.nombre}",
            solicitudes=row.solicitudes,
            estudiantes_distintos=row.estudiantes,
        )
        for row in rows
    ]


def _agrupar_enum(db: Session, base, columna) -> list[AgrupacionOut]:
    rows = db.execute(
        select(
            columna.label("clave"),
            func.count(base.c.id).label("solicitudes"),
            func.count(distinct(base.c.estudiante_id)).label("estudiantes"),
        )
        .select_from(base)
        .group_by(columna)
        .order_by(func.count(base.c.id).desc(), columna)
    )
    resultado = []
    for row in rows:
        clave = row.clave.value if hasattr(row.clave, "value") else row.clave
        texto = clave or "SIN_REGISTRAR"
        resultado.append(
            AgrupacionOut(
                clave=texto,
                etiqueta=texto.replace("_", " ").title(),
                solicitudes=row.solicitudes,
                estudiantes_distintos=row.estudiantes,
            )
        )
    return resultado


def _cursos_problema(db: Session, base) -> list[CursoProblemaOut]:
    rows = db.execute(
        select(
            Curso.id,
            Curso.codigo,
            Curso.nombre,
            func.count(base.c.id).label("solicitudes"),
            func.count(distinct(base.c.estudiante_id)).label("estudiantes"),
            func.count(base.c.id)
            .filter(base.c.estado.in_(ESTADOS_ABIERTOS))
            .label("abiertas"),
            func.count(base.c.id)
            .filter(base.c.resultado.in_(RESULTADOS_EXITOSOS))
            .label("exitos"),
        )
        .select_from(base)
        .join(Curso, Curso.id == base.c.curso_id)
        .group_by(Curso.id, Curso.codigo, Curso.nombre)
        .order_by(func.count(base.c.id).desc(), Curso.codigo)
        .limit(15)
    )
    return [
        CursoProblemaOut(
            curso_id=row.id,
            codigo=row.codigo,
            nombre=row.nombre,
            solicitudes=row.solicitudes,
            estudiantes_distintos=row.estudiantes,
            abiertas=row.abiertas,
            exitos_reportados=row.exitos,
        )
        for row in rows
    ]


def obtener_dashboard(
    db: Session,
    filtros: FiltrosAnalitica,
) -> DashboardOut:
    base = _base_subquery(filtros)
    return DashboardOut(
        generado_en=datetime.now(timezone.utc),
        definiciones=DEFINICIONES,
        indicadores=_indicadores(db, base),
        por_periodo=_agrupar_catalogo(db, base, Periodo, base.c.periodo_id),
        por_colegio=_agrupar_colegio(db, base),
        por_unidad=_agrupar_catalogo(
            db,
            base,
            UnidadAcademica,
            base.c.unidad_id,
        ),
        por_estado=_agrupar_enum(db, base, base.c.estado),
        por_resultado=_agrupar_enum(db, base, base.c.resultado),
        por_fuente=_agrupar_enum(db, base, base.c.fuente_resultado),
        cursos_con_mas_solicitudes=_cursos_problema(db, base),
    )
