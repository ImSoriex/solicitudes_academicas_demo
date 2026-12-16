from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.academico.models import (
    ContextoAcademico,
    HorarioSeccion,
    Inscripcion,
    ObservacionSeccion,
    VerificacionAcademica,
)
from app.alternativas.models import Alternativa, AlternativaSeccion
from app.analitica.models import (
    ExportacionReporte,
    PermisoGlobalUsuario,
    TipoExportacion,
)
from app.analitica.schemas import FiltrosAnalitica
from app.analitica.service import consulta_solicitudes_filtradas
from app.auth.models import Estudiante, Usuario
from app.catalogo.models import (
    Colegio,
    CoordinadorUnidad,
    Curso,
    Periodo,
    Seccion,
    UnidadAcademica,
)
from app.core.config import settings
from app.delegaciones.models import (
    DelegacionUnidad,
    PlanAsignacionUnidad,
    ReglaAsignacionUnidad,
)
from app.demo.models import DemoRun
from app.notificaciones.models import Notificacion
from app.solicitudes.models import EventoSolicitud, VisibilidadEvento
from app.solicitudes.models import Solicitud


@dataclass(frozen=True)
class PaqueteExportacion:
    contenido: bytes
    nombre_archivo: str
    filas: dict[str, int]
    sha256: str


@dataclass(frozen=True)
class Dataset:
    nombre: str
    descripcion: str
    campos: list[str]
    filas: list[dict[str, Any]]


def _valor(valor: Any) -> Any:
    if valor is None:
        return ""
    if hasattr(valor, "value"):
        return valor.value
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (dict, list, tuple)):
        return json.dumps(valor, ensure_ascii=False, sort_keys=True)
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return valor


def _celda_segura(valor: Any) -> Any:
    normalizado = _valor(valor)
    if isinstance(normalizado, str) and normalizado.startswith(("=", "+", "-", "@")):
        return f"'{normalizado}"
    return normalizado


def _csv_bytes(campos: list[str], filas: list[dict[str, Any]]) -> bytes:
    salida = io.StringIO(newline="")
    writer = csv.DictWriter(salida, fieldnames=campos, extrasaction="ignore")
    writer.writeheader()
    for fila in filas:
        writer.writerow({campo: _celda_segura(fila.get(campo)) for campo in campos})
    return salida.getvalue().encode("utf-8-sig")


def _pseudo(tipo: str, identificador: int | None) -> str:
    if identificador is None:
        return ""
    digest = hmac.new(
        settings.export_pseudonym_secret.encode("utf-8"),
        f"{tipo}:{identificador}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]
    return f"{tipo.upper()}-{digest}"


def _hash_json(payload: dict[str, Any]) -> str:
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _lista(db: Session, modelo, ids: set[int]):
    if not ids:
        return []
    return list(db.scalars(select(modelo).where(modelo.id.in_(ids)).order_by(modelo.id)))


def _dataset(
    nombre: str,
    descripcion: str,
    campos: list[str],
    filas: list[dict[str, Any]],
) -> Dataset:
    return Dataset(nombre, descripcion, campos, filas)


def _recolectar(
    db: Session,
    filtros: FiltrosAnalitica,
    tipo: TipoExportacion,
    incluir_identidades: bool,
    exportacion_actual_id: int,
) -> list[Dataset]:
    solicitudes = list(
        db.scalars(
            consulta_solicitudes_filtradas(filtros).order_by(Solicitud.id)
        ).unique()
    )
    solicitud_ids = {item.id for item in solicitudes}
    estudiante_ids = {item.estudiante_id for item in solicitudes}
    periodo_ids = {item.periodo_id for item in solicitudes}
    curso_ids = {item.curso_id for item in solicitudes}
    unidad_ids = {item.unidad_id for item in solicitudes}

    eventos = (
        list(
            db.scalars(
                select(EventoSolicitud)
                .where(EventoSolicitud.solicitud_id.in_(solicitud_ids))
                .order_by(EventoSolicitud.id)
            )
        )
        if solicitud_ids
        else []
    )
    if tipo == TipoExportacion.ANALITICA:
        eventos = [
            item
            for item in eventos
            if item.visibilidad == VisibilidadEvento.ESTUDIANTE
        ]

    alternativas = (
        list(
            db.scalars(
                select(Alternativa)
                .where(Alternativa.solicitud_id.in_(solicitud_ids))
                .order_by(Alternativa.id)
            ).unique()
        )
        if solicitud_ids
        else []
    )
    alternativa_ids = {item.id for item in alternativas}
    componentes = (
        list(
            db.scalars(
                select(AlternativaSeccion)
                .where(AlternativaSeccion.alternativa_id.in_(alternativa_ids))
                .order_by(
                    AlternativaSeccion.alternativa_id,
                    AlternativaSeccion.orden,
                )
            )
        )
        if alternativa_ids
        else []
    )
    verificaciones = (
        list(
            db.scalars(
                select(VerificacionAcademica)
                .where(VerificacionAcademica.solicitud_id.in_(solicitud_ids))
                .order_by(VerificacionAcademica.id)
            )
        )
        if solicitud_ids
        else []
    )

    sin_filtros = not filtros.model_dump(exclude_none=True)
    if sin_filtros:
        # "Todo" incluye también oferta con cero solicitudes: esos registros
        # son necesarios como denominador y para análisis posteriores.
        contextos = list(
            db.scalars(select(ContextoAcademico).order_by(ContextoAcademico.id))
        )
        inscripciones = list(
            db.scalars(select(Inscripcion).order_by(Inscripcion.id)).unique()
        )
        secciones = list(
            db.scalars(select(Seccion).order_by(Seccion.id)).unique()
        )
        cursos = list(db.scalars(select(Curso).order_by(Curso.id)).unique())
        unidades = list(
            db.scalars(select(UnidadAcademica).order_by(UnidadAcademica.id)).unique()
        )
        colegios = list(db.scalars(select(Colegio).order_by(Colegio.id)).unique())
        periodos = list(db.scalars(select(Periodo).order_by(Periodo.id)).unique())
        seccion_ids = {item.id for item in secciones}
        curso_ids.update(item.id for item in cursos)
        unidad_ids.update(item.id for item in unidades)
        periodo_ids.update(item.id for item in periodos)
    else:
        contextos = (
            list(
                db.scalars(
                    select(ContextoAcademico)
                    .where(
                        ContextoAcademico.estudiante_id.in_(estudiante_ids),
                        ContextoAcademico.periodo_id.in_(periodo_ids),
                    )
                    .order_by(ContextoAcademico.id)
                )
            )
            if estudiante_ids and periodo_ids
            else []
        )
        inscripciones = (
            list(
                db.scalars(
                    select(Inscripcion)
                    .join(Seccion, Seccion.id == Inscripcion.seccion_id)
                    .where(
                        Inscripcion.estudiante_id.in_(estudiante_ids),
                        Seccion.periodo_id.in_(periodo_ids),
                    )
                    .order_by(Inscripcion.id)
                ).unique()
            )
            if estudiante_ids and periodo_ids
            else []
        )
        seccion_ids = {
            item.seccion_preferida_id
            for item in solicitudes
            if item.seccion_preferida_id is not None
        }
        seccion_ids.update(
            seccion.id
            for item in solicitudes
            for seccion in item.secciones_preferidas
        )
        seccion_ids.update(item.seccion_id for item in componentes)
        seccion_ids.update(item.seccion_id for item in inscripciones)
        condiciones_seccion = []
        if periodo_ids and curso_ids:
            condiciones_seccion.append(
                (Seccion.periodo_id.in_(periodo_ids))
                & (Seccion.curso_id.in_(curso_ids))
            )
        if seccion_ids:
            condiciones_seccion.append(Seccion.id.in_(seccion_ids))
        secciones = (
            list(
                db.scalars(
                    select(Seccion)
                    .where(or_(*condiciones_seccion))
                    .order_by(Seccion.id)
                ).unique()
            )
            if condiciones_seccion
            else []
        )
        seccion_ids = {item.id for item in secciones}
        curso_ids.update(item.curso_id for item in secciones)
        periodo_ids.update(item.periodo_id for item in secciones)
        cursos = _lista(db, Curso, curso_ids)
        unidad_ids.update(item.unidad_id for item in cursos)
        unidades = _lista(db, UnidadAcademica, unidad_ids)
        colegio_ids = {item.colegio_id for item in unidades}
        colegios = _lista(db, Colegio, colegio_ids)
        periodos = _lista(db, Periodo, periodo_ids)

    estudiante_ids.update(item.estudiante_id for item in contextos)
    estudiante_ids.update(item.estudiante_id for item in inscripciones)

    demo_run_ids = {
        run_id
        for run_id in (
            *(item.demo_run_id for item in solicitudes),
            *(item.demo_run_id for item in contextos),
            *(item.demo_run_id for item in inscripciones),
            *(item.demo_run_id for item in verificaciones),
        )
        if run_id is not None
    }
    demo_run_query = select(DemoRun).order_by(DemoRun.iniciado_en, DemoRun.id)
    if not sin_filtros:
        demo_run_query = demo_run_query.where(DemoRun.id.in_(demo_run_ids))
    demo_runs = (
        list(db.scalars(demo_run_query).unique())
        if sin_filtros or demo_run_ids
        else []
    )
    estudiante_ids.update(item.estudiante_id for item in demo_runs)

    horarios = (
        list(
            db.scalars(
                select(HorarioSeccion)
                .where(HorarioSeccion.seccion_id.in_(seccion_ids))
                .order_by(HorarioSeccion.id)
            )
        )
        if seccion_ids
        else []
    )
    observaciones = (
        list(
            db.scalars(
                select(ObservacionSeccion)
                .where(ObservacionSeccion.seccion_id.in_(seccion_ids))
                .order_by(ObservacionSeccion.id)
            )
        )
        if seccion_ids
        else []
    )
    notificaciones = (
        list(
            db.scalars(
                select(Notificacion)
                .where(Notificacion.solicitud_id.in_(solicitud_ids))
                .order_by(Notificacion.id)
            )
        )
        if solicitud_ids
        else []
    )
    delegaciones = (
        list(
            db.scalars(
                select(DelegacionUnidad)
                .where(DelegacionUnidad.unidad_id.in_(unidad_ids))
                .order_by(DelegacionUnidad.id)
            ).unique()
        )
        if unidad_ids
        else []
    )
    planes_asignacion = (
        list(
            db.scalars(
                select(PlanAsignacionUnidad)
                .where(PlanAsignacionUnidad.unidad_id.in_(unidad_ids))
                .order_by(PlanAsignacionUnidad.id)
            ).unique()
        )
        if unidad_ids
        else []
    )
    plan_ids = [item.id for item in planes_asignacion]
    reglas_asignacion = (
        list(
            db.scalars(
                select(ReglaAsignacionUnidad)
                .where(ReglaAsignacionUnidad.plan_id.in_(plan_ids))
                .order_by(ReglaAsignacionUnidad.id)
            ).unique()
        )
        if plan_ids
        else []
    )
    coordinadores = (
        list(
            db.scalars(
                select(CoordinadorUnidad)
                .where(CoordinadorUnidad.unidad_id.in_(unidad_ids))
                .order_by(
                    CoordinadorUnidad.unidad_id,
                    CoordinadorUnidad.usuario_id,
                )
            ).unique()
        )
        if unidad_ids
        else []
    )

    permisos = []
    exportaciones_previas = []
    if tipo == TipoExportacion.AUDITORIA:
        permisos = list(
            db.scalars(
                select(PermisoGlobalUsuario).order_by(PermisoGlobalUsuario.id)
            ).unique()
        )
        exportaciones_previas = list(
            db.scalars(
                select(ExportacionReporte)
                .where(ExportacionReporte.id != exportacion_actual_id)
                .order_by(ExportacionReporte.id)
            ).unique()
        )

    student_query = select(Estudiante).order_by(Estudiante.id)
    if not sin_filtros:
        student_query = student_query.where(Estudiante.id.in_(estudiante_ids))
    referencias_estudiantiles = {
        item.id: item
        for item in (
            list(db.scalars(student_query))
            if sin_filtros or estudiante_ids
            else []
        )
    }
    usuario_ids = {
        item.usuario_id
        for item in referencias_estudiantiles.values()
        if item.usuario_id is not None
    }
    if sin_filtros:
        usuario_ids.update(db.scalars(select(Usuario.id)))
    for item in solicitudes:
        usuario_ids.update(
            value
            for value in (
                item.responsable_id,
                item.asignado_por_id,
                item.registrado_resultado_por,
            )
            if value is not None
        )
    usuario_ids.update(item.autor_id for item in eventos)
    usuario_ids.update(item.propuesta_por for item in alternativas)
    usuario_ids.update(
        item.datos_obsoletos_confirmados_por_id
        for item in alternativas
        if item.datos_obsoletos_confirmados_por_id is not None
    )
    usuario_ids.update(item.usuario_id for item in notificaciones)
    for item in delegaciones:
        usuario_ids.update((item.coordinador_id, item.asistente_id))
    usuario_ids.update(item.usuario_id for item in coordinadores)
    for item in permisos:
        usuario_ids.add(item.usuario_id)
        if item.concedido_por_id is not None:
            usuario_ids.add(item.concedido_por_id)
    usuario_ids.update(item.solicitado_por for item in exportaciones_previas)
    usuario_ids.update(item.usuario_id for item in demo_runs)
    usuarios = _lista(db, Usuario, usuario_ids)
    estudiantes = {
        item.usuario_id: item
        for item in (
            list(
                db.scalars(
                    select(Estudiante).where(Estudiante.usuario_id.in_(usuario_ids))
                )
            )
            if usuario_ids
            else []
        )
    }

    datasets: list[Dataset] = []
    solicitud_campos = [
        "solicitud_id",
        "demo_run_id",
        "estudiante_pseudonimo",
        "periodo_id",
        "curso_id",
        "unidad_id",
        "seccion_preferida_id",
        "responsable_pseudonimo",
        "asignado_por_pseudonimo",
        "asignado_en",
        "regla_asignacion_id",
        "regla_asignacion_origen_id",
        "asignacion_manual_protegida",
        "estado",
        "accion_pendiente",
        "evento_accion_pendiente_id",
        "alternativa_inscripcion_id",
        "resultado",
        "fuente_resultado",
        "registrado_resultado_por_pseudonimo",
        "resultado_en",
        "cerrado_en",
        "version",
        "creado_en",
        "actualizado_en",
        "explicacion_longitud",
        "detalle_resultado_longitud",
    ]
    if tipo == TipoExportacion.AUDITORIA:
        solicitud_campos.extend(
            ["codigo_publico", "explicacion", "detalle_resultado"]
        )
    datasets.append(
        _dataset(
            "solicitudes.csv",
            "Casos fuente; no contiene filas creadas por cada alternativa.",
            solicitud_campos,
            [
                {
                    "solicitud_id": item.id,
                    "demo_run_id": item.demo_run_id,
                    "estudiante_pseudonimo": _pseudo("est", item.estudiante_id),
                    "periodo_id": item.periodo_id,
                    "curso_id": item.curso_id,
                    "unidad_id": item.unidad_id,
                    "seccion_preferida_id": item.seccion_preferida_id,
                    "responsable_pseudonimo": _pseudo("usr", item.responsable_id),
                    "asignado_por_pseudonimo": _pseudo("usr", item.asignado_por_id),
                    "asignado_en": item.asignado_en,
                    "regla_asignacion_id": item.regla_asignacion_id,
                    "regla_asignacion_origen_id": (
                        item.regla_asignacion_origen_id
                    ),
                    "asignacion_manual_protegida": (
                        item.asignacion_manual_protegida
                    ),
                    "estado": item.estado,
                    "accion_pendiente": item.accion_pendiente,
                    "evento_accion_pendiente_id": item.evento_accion_pendiente_id,
                    "alternativa_inscripcion_id": item.alternativa_inscripcion_id,
                    "resultado": item.resultado,
                    "fuente_resultado": item.fuente_resultado,
                    "registrado_resultado_por_pseudonimo": _pseudo(
                        "usr", item.registrado_resultado_por
                    ),
                    "resultado_en": item.resultado_en,
                    "cerrado_en": item.cerrado_en,
                    "version": item.version,
                    "creado_en": item.creado_en,
                    "actualizado_en": item.actualizado_en,
                    "explicacion_longitud": len(item.explicacion or ""),
                    "detalle_resultado_longitud": len(item.detalle_resultado or ""),
                    "codigo_publico": item.codigo_publico,
                    "explicacion": item.explicacion,
                    "detalle_resultado": item.detalle_resultado,
                }
                for item in solicitudes
            ],
        )
    )
    datasets.append(
        _dataset(
            "solicitud_secciones_preferidas.csv",
            "Combinaciones de secciones indicadas por el estudiante al crear cada caso.",
            ["solicitud_id", "seccion_id", "orden"],
            [
                {
                    "solicitud_id": item.id,
                    "seccion_id": seccion.id,
                    "orden": orden,
                }
                for item in solicitudes
                for orden, seccion in enumerate(item.secciones_preferidas, start=1)
            ],
        )
    )

    evento_campos = [
        "evento_id",
        "solicitud_id",
        "autor_pseudonimo",
        "tipo",
        "estado_anterior",
        "estado_nuevo",
        "visibilidad",
        "creado_en",
        "detalle_longitud",
    ]
    if tipo == TipoExportacion.AUDITORIA:
        evento_campos.append("detalle")
    datasets.append(
        _dataset(
            "eventos.csv",
            (
                "Historial visible al estudiante."
                if tipo == TipoExportacion.ANALITICA
                else "Historial completo, incluidos eventos internos."
            ),
            evento_campos,
            [
                {
                    "evento_id": item.id,
                    "solicitud_id": item.solicitud_id,
                    "autor_pseudonimo": _pseudo("usr", item.autor_id),
                    "tipo": item.tipo,
                    "estado_anterior": item.estado_anterior,
                    "estado_nuevo": item.estado_nuevo,
                    "visibilidad": item.visibilidad,
                    "creado_en": item.creado_en,
                    "detalle_longitud": len(item.detalle or ""),
                    "detalle": item.detalle,
                }
                for item in eventos
            ],
        )
    )

    alternativa_campos = [
        "alternativa_id",
        "solicitud_id",
        "propuesta_por_pseudonimo",
        "tipo",
        "estado",
        "requiere_gestion_previa",
        "datos_obsoletos_confirmados",
        "datos_obsoletos_confirmados_por_pseudonimo",
        "datos_obsoletos_confirmados_en",
        "advertencias_cantidad",
        "fuente_contexto",
        "corte_contexto_en",
        "cobertura_contexto",
        "creado_en",
        "respondido_en",
        "retirado_en",
        "superado_en",
        "explicacion_longitud",
        "respuesta_estudiante_longitud",
    ]
    if tipo == TipoExportacion.AUDITORIA:
        alternativa_campos.extend(
            ["advertencias", "explicacion", "respuesta_estudiante"]
        )
    datasets.append(
        _dataset(
            "alternativas.csv",
            "Propuestas asociadas a las solicitudes, sin contarlas como nueva demanda.",
            alternativa_campos,
            [
                {
                    "alternativa_id": item.id,
                    "solicitud_id": item.solicitud_id,
                    "propuesta_por_pseudonimo": _pseudo("usr", item.propuesta_por),
                    "tipo": item.tipo,
                    "estado": item.estado,
                    "requiere_gestion_previa": item.requiere_gestion_previa,
                    "datos_obsoletos_confirmados": (
                        item.datos_obsoletos_confirmados
                    ),
                    "datos_obsoletos_confirmados_por_pseudonimo": _pseudo(
                        "usr",
                        item.datos_obsoletos_confirmados_por_id,
                    ),
                    "datos_obsoletos_confirmados_en": (
                        item.datos_obsoletos_confirmados_en
                    ),
                    "advertencias_cantidad": len(item.advertencias or []),
                    "fuente_contexto": item.fuente_contexto,
                    "corte_contexto_en": item.corte_contexto_en,
                    "cobertura_contexto": item.cobertura_contexto,
                    "creado_en": item.creado_en,
                    "respondido_en": item.respondido_en,
                    "retirado_en": item.retirado_en,
                    "superado_en": item.superado_en,
                    "explicacion_longitud": len(item.explicacion or ""),
                    "respuesta_estudiante_longitud": len(
                        item.respuesta_estudiante or ""
                    ),
                    "advertencias": item.advertencias,
                    "explicacion": item.explicacion,
                    "respuesta_estudiante": item.respuesta_estudiante,
                }
                for item in alternativas
            ],
        )
    )
    datasets.append(
        _dataset(
            "alternativa_secciones.csv",
            "Componentes de cada propuesta en orden de presentación.",
            ["alternativa_id", "seccion_id", "orden"],
            [
                {
                    "alternativa_id": item.alternativa_id,
                    "seccion_id": item.seccion_id,
                    "orden": item.orden,
                }
                for item in componentes
            ],
        )
    )

    datasets.extend(
        [
            _dataset(
                "colegios.csv",
                "Nivel superior de la jerarquía institucional.",
                ["colegio_id", "codigo", "nombre", "activo"],
                [
                    {
                        "colegio_id": item.id,
                        "codigo": item.codigo,
                        "nombre": item.nombre,
                        "activo": item.activo,
                    }
                    for item in colegios
                ],
            ),
            _dataset(
                "unidades_academicas.csv",
                "Unidades responsables de cursos y solicitudes.",
                ["unidad_id", "colegio_id", "codigo", "nombre", "activa"],
                [
                    {
                        "unidad_id": item.id,
                        "colegio_id": item.colegio_id,
                        "codigo": item.codigo,
                        "nombre": item.nombre,
                        "activa": item.activa,
                    }
                    for item in unidades
                ],
            ),
            _dataset(
                "periodos.csv",
                "Periodos académicos referenciados por el universo exportado.",
                [
                    "periodo_id",
                    "codigo",
                    "nombre",
                    "fecha_inicio",
                    "fecha_fin",
                    "activo",
                    "source_system",
                    "simulation_id",
                    "source_id",
                    "source_last_verified_at",
                ],
                [
                    {
                        "periodo_id": item.id,
                        "codigo": item.codigo,
                        "nombre": item.nombre,
                        "fecha_inicio": item.fecha_inicio,
                        "fecha_fin": item.fecha_fin,
                        "activo": item.activo,
                        "source_system": item.source_system,
                        "simulation_id": item.simulation_id,
                        "source_id": item.source_id,
                        "source_last_verified_at": item.source_last_verified_at,
                    }
                    for item in periodos
                ],
            ),
            _dataset(
                "cursos.csv",
                "Cursos referenciados por solicitudes o secciones incluidas.",
                [
                    "curso_id",
                    "unidad_id",
                    "codigo",
                    "nombre",
                    "creditos",
                    "procedencia_catalogo",
                    "prerrequisitos",
                    "correquisitos",
                    "activo",
                    "source_system",
                    "simulation_id",
                    "source_id",
                    "source_last_verified_at",
                ],
                [
                    {
                        "curso_id": item.id,
                        "unidad_id": item.unidad_id,
                        "codigo": item.codigo,
                        "nombre": item.nombre,
                        "creditos": item.creditos,
                        "procedencia_catalogo": item.procedencia_catalogo,
                        "prerrequisitos": item.prerrequisitos,
                        "correquisitos": item.correquisitos,
                        "activo": item.activo,
                        "source_system": item.source_system,
                        "simulation_id": item.simulation_id,
                        "source_id": item.source_id,
                        "source_last_verified_at": item.source_last_verified_at,
                    }
                    for item in cursos
                ],
            ),
            _dataset(
                "secciones.csv",
                "Oferta académica relacionada, con fuente y corte de capacidad.",
                [
                    "seccion_id",
                    "periodo_id",
                    "curso_id",
                    "nrc",
                    "componente",
                    "capacidad_fisica",
                    "cupo_publicado",
                    "inscritos",
                    "cupos_disponibles",
                    "liga_nrc",
                    "liga_rel",
                    "fuente",
                    "consultado_en",
                    "activa",
                    "source_system",
                    "simulation_id",
                    "source_id",
                    "source_last_verified_at",
                    "numero_seccion",
                    "aula",
                    "lista_espera",
                    "calificable",
                ],
                [
                    {
                        "seccion_id": item.id,
                        "periodo_id": item.periodo_id,
                        "curso_id": item.curso_id,
                        "nrc": item.nrc,
                        "componente": item.componente,
                        "capacidad_fisica": item.capacidad_fisica,
                        "cupo_publicado": item.cupo_publicado,
                        "inscritos": item.inscritos,
                        "cupos_disponibles": item.cupos_disponibles,
                        "liga_nrc": item.liga_nrc,
                        "liga_rel": item.liga_rel,
                        "fuente": item.fuente,
                        "consultado_en": item.consultado_en,
                        "activa": item.activa,
                        "source_system": item.source_system,
                        "simulation_id": item.simulation_id,
                        "source_id": item.source_id,
                        "source_last_verified_at": item.source_last_verified_at,
                        "numero_seccion": item.numero_seccion,
                        "aula": item.aula,
                        "lista_espera": item.lista_espera,
                        "calificable": item.calificable,
                    }
                    for item in secciones
                ],
            ),
            _dataset(
                "horarios_seccion.csv",
                "Bloques normalizados por día, vigencia, fuente y corte.",
                [
                    "horario_id",
                    "seccion_id",
                    "dia_semana",
                    "hora_inicio",
                    "hora_fin",
                    "fecha_desde",
                    "fecha_hasta",
                    "fuente",
                    "consultado_en",
                ],
                [
                    {
                        "horario_id": item.id,
                        "seccion_id": item.seccion_id,
                        "dia_semana": item.dia_semana,
                        "hora_inicio": item.hora_inicio,
                        "hora_fin": item.hora_fin,
                        "fecha_desde": item.fecha_desde,
                        "fecha_hasta": item.fecha_hasta,
                        "fuente": item.fuente,
                        "consultado_en": item.consultado_en,
                    }
                    for item in horarios
                ],
            ),
            _dataset(
                "inscripciones.csv",
                "Fotografías de inscripción sintéticas; no son escritura en Banner.",
                [
                    "inscripcion_id",
                    "demo_run_id",
                    "estudiante_pseudonimo",
                    "seccion_id",
                    "estado_banner",
                    "es_activa",
                    "fuente",
                    "consultado_en",
                    "source_system",
                    "simulation_id",
                    "source_last_verified_at",
                ],
                [
                    {
                        "inscripcion_id": item.id,
                        "demo_run_id": item.demo_run_id,
                        "estudiante_pseudonimo": _pseudo(
                            "est", item.estudiante_id
                        ),
                        "seccion_id": item.seccion_id,
                        "estado_banner": item.estado_banner,
                        "es_activa": item.es_activa,
                        "fuente": item.fuente,
                        "consultado_en": item.consultado_en,
                        "source_system": item.source_system,
                        "simulation_id": item.simulation_id,
                        "source_last_verified_at": item.source_last_verified_at,
                    }
                    for item in inscripciones
                ],
            ),
        ]
    )

    contexto_campos = [
        "contexto_id",
        "demo_run_id",
        "estudiante_pseudonimo",
        "periodo_id",
        "programas",
        "creditos_aprobados",
        "creditos_inscritos",
        "fuente",
        "consultado_en",
        "inscripciones_completas",
        "source_system",
        "simulation_id",
        "source_last_verified_at",
        "resumen_avance_longitud",
    ]
    if tipo == TipoExportacion.AUDITORIA:
        contexto_campos.append("resumen_avance")
    datasets.append(
        _dataset(
            "contextos_academicos.csv",
            "Contexto mínimo y cobertura de extracción para el periodo.",
            contexto_campos,
            [
                {
                    "contexto_id": item.id,
                    "demo_run_id": item.demo_run_id,
                    "estudiante_pseudonimo": _pseudo("est", item.estudiante_id),
                    "periodo_id": item.periodo_id,
                    "programas": item.programas,
                    "creditos_aprobados": item.creditos_aprobados,
                    "creditos_inscritos": item.creditos_inscritos,
                    "fuente": item.fuente,
                    "consultado_en": item.consultado_en,
                    "inscripciones_completas": item.inscripciones_completas,
                    "source_system": item.source_system,
                    "simulation_id": item.simulation_id,
                    "source_last_verified_at": item.source_last_verified_at,
                    "resumen_avance_longitud": len(item.resumen_avance or ""),
                    "resumen_avance": item.resumen_avance,
                }
                for item in contextos
            ],
        )
    )
    datasets.append(
        _dataset(
            "observaciones_seccion.csv",
            "Observaciones históricas de capacidad sin sobrescribir cortes anteriores.",
            [
                "observacion_id",
                "seccion_id",
                "capacidad_fisica",
                "cupo_publicado",
                "inscritos",
                "cupos_disponibles",
                "disponible",
                "fuente",
                "consultado_en",
                "source_system",
                "simulation_id",
                "source_last_verified_at",
            ],
            [
                {
                    "observacion_id": item.id,
                    "seccion_id": item.seccion_id,
                    "capacidad_fisica": item.capacidad_fisica,
                    "cupo_publicado": item.cupo_publicado,
                    "inscritos": item.inscritos,
                    "cupos_disponibles": item.cupos_disponibles,
                    "disponible": item.disponible,
                    "fuente": item.fuente,
                    "consultado_en": item.consultado_en,
                    "source_system": item.source_system,
                    "simulation_id": item.simulation_id,
                    "source_last_verified_at": item.source_last_verified_at,
                }
                for item in observaciones
            ],
        )
    )

    datasets.append(
        _dataset(
            "demo_runs.csv",
            (
                "Ejecuciones reiniciables que agrupan solicitudes y mutaciones "
                "sintéticas de una sesión de prueba."
            ),
            [
                "demo_run_id",
                "usuario_pseudonimo",
                "estudiante_pseudonimo",
                "estado",
                "iniciado_en",
                "finalizado_en",
            ],
            [
                {
                    "demo_run_id": item.id,
                    "usuario_pseudonimo": _pseudo("usr", item.usuario_id),
                    "estudiante_pseudonimo": _pseudo("est", item.estudiante_id),
                    "estado": item.estado,
                    "iniciado_en": item.iniciado_en,
                    "finalizado_en": item.finalizado_en,
                }
                for item in demo_runs
            ],
        )
    )

    verificacion_campos = [
        "verificacion_id",
        "solicitud_id",
        "evento_id",
        "demo_run_id",
        "purpose",
        "source_system",
        "simulation_id",
        "source_last_verified_at",
        "snapshot_sha256",
        "creado_en",
    ]
    if tipo == TipoExportacion.AUDITORIA and incluir_identidades:
        verificacion_campos.append("data_context")
    datasets.append(
        _dataset(
            "verificaciones_academicas.csv",
            (
                "Snapshots utilizados por acciones críticas; la exportación "
                "conserva su hash y solo auditoría con permiso de identidades "
                "incluye el payload."
            ),
            verificacion_campos,
            [
                {
                    "verificacion_id": item.id,
                    "solicitud_id": item.solicitud_id,
                    "evento_id": item.evento_id,
                    "demo_run_id": item.demo_run_id,
                    "purpose": item.purpose,
                    "source_system": item.source_system,
                    "simulation_id": item.simulation_id,
                    "source_last_verified_at": item.source_last_verified_at,
                    "snapshot_sha256": _hash_json(item.data_context),
                    "creado_en": item.creado_en,
                    "data_context": item.data_context,
                }
                for item in verificaciones
            ],
        )
    )

    notificacion_campos = [
        "notificacion_id",
        "usuario_pseudonimo",
        "solicitud_id",
        "evento_id",
        "leida_en",
        "email_estado",
        "email_intentos",
        "email_enviado_en",
        "creado_en",
        "titulo_longitud",
        "mensaje_longitud",
    ]
    if tipo == TipoExportacion.AUDITORIA:
        notificacion_campos.extend(
            ["titulo", "mensaje", "email_ultimo_error"]
        )
    datasets.append(
        _dataset(
            "notificaciones.csv",
            "Entregas internas y estado del canal correo; nunca contiene credenciales SMTP.",
            notificacion_campos,
            [
                {
                    "notificacion_id": item.id,
                    "usuario_pseudonimo": _pseudo("usr", item.usuario_id),
                    "solicitud_id": item.solicitud_id,
                    "evento_id": item.evento_id,
                    "leida_en": item.leida_en,
                    "email_estado": item.email_estado,
                    "email_intentos": item.email_intentos,
                    "email_enviado_en": item.email_enviado_en,
                    "creado_en": item.creado_en,
                    "titulo_longitud": len(item.titulo or ""),
                    "mensaje_longitud": len(item.mensaje or ""),
                    "titulo": item.titulo,
                    "mensaje": item.mensaje,
                    "email_ultimo_error": item.email_ultimo_error,
                }
                for item in notificaciones
            ],
        )
    )

    delegacion_campos = [
        "delegacion_id",
        "unidad_id",
        "coordinador_pseudonimo",
        "asistente_pseudonimo",
        "permisos",
        "activa",
        "otorgada_en",
        "revocada_en",
        "motivo_revocacion_longitud",
    ]
    if tipo == TipoExportacion.AUDITORIA:
        delegacion_campos.append("motivo_revocacion")
    datasets.append(
        _dataset(
            "delegaciones_unidad.csv",
            "Historial de potestades operativas por unidad.",
            delegacion_campos,
            [
                {
                    "delegacion_id": item.id,
                    "unidad_id": item.unidad_id,
                    "coordinador_pseudonimo": _pseudo(
                        "usr", item.coordinador_id
                    ),
                    "asistente_pseudonimo": _pseudo("usr", item.asistente_id),
                    "permisos": item.permisos,
                    "activa": item.activa,
                    "otorgada_en": item.otorgada_en,
                    "revocada_en": item.revocada_en,
                    "motivo_revocacion_longitud": len(
                        item.motivo_revocacion or ""
                    ),
                    "motivo_revocacion": item.motivo_revocacion,
                }
                for item in delegaciones
            ],
        )
    )
    datasets.append(
        _dataset(
            "planes_asignacion_unidad.csv",
            "Versiones auditables de la distribución automática por unidad.",
            [
                "plan_id",
                "unidad_id",
                "creado_por_pseudonimo",
                "activo",
                "creado_en",
                "reemplazado_en",
                "alcance_aplicacion",
                "incluir_protegidas",
                "excluir_solicitud_ids",
                "casos_considerados",
                "casos_reasignados",
            ],
            [
                {
                    "plan_id": item.id,
                    "unidad_id": item.unidad_id,
                    "creado_por_pseudonimo": _pseudo(
                        "usr", item.creado_por_id
                    ),
                    "activo": item.activo,
                    "creado_en": item.creado_en,
                    "reemplazado_en": item.reemplazado_en,
                    "alcance_aplicacion": item.alcance_aplicacion,
                    "incluir_protegidas": item.incluir_protegidas,
                    "excluir_solicitud_ids": item.excluir_solicitud_ids,
                    "casos_considerados": item.casos_considerados,
                    "casos_reasignados": item.casos_reasignados,
                }
                for item in planes_asignacion
            ],
        )
    )
    datasets.append(
        _dataset(
            "reglas_asignacion_unidad.csv",
            "Pesos generales y por materia de cada plan de distribución.",
            [
                "regla_id",
                "plan_id",
                "responsable_pseudonimo",
                "curso_id",
                "porcentaje",
            ],
            [
                {
                    "regla_id": item.id,
                    "plan_id": item.plan_id,
                    "responsable_pseudonimo": _pseudo(
                        "usr", item.responsable_id
                    ),
                    "curso_id": item.curso_id,
                    "porcentaje": item.porcentaje,
                }
                for item in reglas_asignacion
            ],
        )
    )
    datasets.append(
        _dataset(
            "coordinadores_unidad.csv",
            "Vinculación titular de coordinación con unidades.",
            ["unidad_id", "usuario_pseudonimo", "activo"],
            [
                {
                    "unidad_id": item.unidad_id,
                    "usuario_pseudonimo": _pseudo("usr", item.usuario_id),
                    "activo": item.activo,
                }
                for item in coordinadores
            ],
        )
    )

    estudiante_campos = [
        "estudiante_pseudonimo",
        "usuario_pseudonimo",
        "es_interactivo",
    ]
    if incluir_identidades:
        estudiante_campos.extend(
            [
                "estudiante_id",
                "codigo_demo",
                "banner_student_id",
                "nombre_demo",
            ]
        )
    datasets.append(
        _dataset(
            "estudiantes.csv",
            (
                "Referencias estudiantiles y su vínculo opcional con cuentas; "
                "los identificadores directos requieren permiso de identidades."
            ),
            estudiante_campos,
            [
                {
                    "estudiante_pseudonimo": _pseudo("est", item.id),
                    "usuario_pseudonimo": _pseudo("usr", item.usuario_id),
                    "es_interactivo": item.es_interactivo,
                    "estudiante_id": item.id,
                    "codigo_demo": item.codigo_demo,
                    "banner_student_id": item.banner_student_id,
                    "nombre_demo": item.nombre_demo,
                }
                for item in referencias_estudiantiles.values()
            ],
        )
    )

    usuario_campos = ["usuario_pseudonimo", "activo", "es_estudiante"]
    if incluir_identidades:
        usuario_campos.extend(
            ["usuario_id", "nombre", "email", "codigo_estudiante_demo"]
        )
    datasets.append(
        _dataset(
            "usuarios.csv",
            (
                "Tabla de correspondencia identificada autorizada."
                if incluir_identidades
                else "Sujetos pseudonimizados estables dentro y entre exportaciones."
            ),
            usuario_campos,
            [
                {
                    "usuario_pseudonimo": _pseudo("usr", item.id),
                    "activo": item.activo,
                    "es_estudiante": item.id in estudiantes,
                    "usuario_id": item.id,
                    "nombre": item.nombre,
                    "email": item.email,
                    "codigo_estudiante_demo": (
                        estudiantes[item.id].codigo_demo
                        if item.id in estudiantes
                        else None
                    ),
                }
                for item in usuarios
            ],
        )
    )

    if tipo == TipoExportacion.AUDITORIA:
        datasets.extend(
            [
                _dataset(
                    "permisos_globales.csv",
                    "Historial de autorizaciones institucionales globales.",
                    [
                        "permiso_global_id",
                        "usuario_pseudonimo",
                        "permiso",
                        "concedido_por_pseudonimo",
                        "activo",
                        "concedido_en",
                        "revocado_en",
                        "motivo_revocacion",
                    ],
                    [
                        {
                            "permiso_global_id": item.id,
                            "usuario_pseudonimo": _pseudo("usr", item.usuario_id),
                            "permiso": item.permiso,
                            "concedido_por_pseudonimo": _pseudo(
                                "usr", item.concedido_por_id
                            ),
                            "activo": item.activo,
                            "concedido_en": item.concedido_en,
                            "revocado_en": item.revocado_en,
                            "motivo_revocacion": item.motivo_revocacion,
                        }
                        for item in permisos
                    ],
                ),
                _dataset(
                    "exportaciones_previas.csv",
                    "Bitácora previa; el paquete actual se registra después de calcular su hash.",
                    [
                        "exportacion_id",
                        "solicitante_pseudonimo",
                        "tipo",
                        "filtros",
                        "incluye_identidades",
                        "estado",
                        "nombre_archivo",
                        "filas",
                        "sha256",
                        "creado_en",
                        "completado_en",
                        "error",
                    ],
                    [
                        {
                            "exportacion_id": item.id,
                            "solicitante_pseudonimo": _pseudo(
                                "usr", item.solicitado_por
                            ),
                            "tipo": item.tipo,
                            "filtros": item.filtros,
                            "incluye_identidades": item.incluye_identidades,
                            "estado": item.estado,
                            "nombre_archivo": item.nombre_archivo,
                            "filas": item.filas,
                            "sha256": item.sha256,
                            "creado_en": item.creado_en,
                            "completado_en": item.completado_en,
                            "error": item.error,
                        }
                        for item in exportaciones_previas
                    ],
                ),
            ]
        )
    return datasets


def _sensibilidad(campo: str) -> str:
    if campo in {
        "nombre",
        "email",
        "codigo_estudiante_demo",
        "estudiante_id",
        "codigo_demo",
        "banner_student_id",
        "nombre_demo",
    }:
        return "IDENTIDAD"
    if campo == "data_context":
        return "IDENTIDAD_AUDITORIA"
    if campo in {
        "explicacion",
        "detalle_resultado",
        "detalle",
        "respuesta_estudiante",
        "resumen_avance",
        "mensaje",
        "titulo",
        "motivo_revocacion",
        "error",
    }:
        return "TEXTO_AUDITORIA"
    if "pseudonimo" in campo:
        return "PSEUDONIMO"
    return "ESTRUCTURADO"


def crear_paquete(
    db: Session,
    *,
    filtros: FiltrosAnalitica,
    tipo: TipoExportacion,
    incluir_identidades: bool,
    solicitante_id: int,
    exportacion_id: int,
) -> PaqueteExportacion:
    datasets = _recolectar(
        db,
        filtros,
        tipo,
        incluir_identidades,
        exportacion_id,
    )
    archivos: dict[str, bytes] = {}
    filas = {}
    manifiesto = {}
    diccionario = []
    for dataset in datasets:
        contenido = _csv_bytes(dataset.campos, dataset.filas)
        archivos[dataset.nombre] = contenido
        filas[dataset.nombre] = len(dataset.filas)
        manifiesto[dataset.nombre] = {
            "filas": len(dataset.filas),
            "sha256": hashlib.sha256(contenido).hexdigest(),
            "descripcion": dataset.descripcion,
        }
        for campo in dataset.campos:
            diccionario.append(
                {
                    "archivo": dataset.nombre,
                    "campo": campo,
                    "sensibilidad": _sensibilidad(campo),
                    "descripcion": f"Campo fuente «{campo}» de {dataset.descripcion}",
                }
            )

    diccionario_bytes = _csv_bytes(
        ["archivo", "campo", "sensibilidad", "descripcion"],
        diccionario,
    )
    archivos["diccionario_datos.csv"] = diccionario_bytes
    manifiesto["diccionario_datos.csv"] = {
        "filas": len(diccionario),
        "sha256": hashlib.sha256(diccionario_bytes).hexdigest(),
        "descripcion": "Diccionario de campos y sensibilidad.",
    }
    momento = datetime.now(timezone.utc)
    metadata = {
        "version_contrato": "1.0",
        "generado_en": momento.isoformat(),
        "tipo": tipo.value,
        "incluye_identidades": incluir_identidades,
        "solicitante_pseudonimo": _pseudo("usr", solicitante_id),
        "filtros": filtros.model_dump(mode="json", exclude_none=True),
        "unidad_analisis": (
            "solicitud; las alternativas se enlazan y nunca cuentan como casos nuevos"
        ),
        "advertencias": [
            "Los resultados exitosos son reportados y no prueban verificación Banner.",
            "Los datos académicos son fotografías con fuente y fecha de corte.",
            "La pseudonimización no equivale a anonimización irreversible.",
        ],
        "archivos": manifiesto,
    }
    archivos["metadata.json"] = json.dumps(
        metadata,
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")
    archivos["README.txt"] = (
        "PAQUETE GRANULAR DE SOLICITUDES ACADÉMICAS\n\n"
        "Cada CSV representa una tabla fuente enlazable. El paquete no contiene "
        "agregados prefabricados por curso, periodo o colegio. Use metadata.json "
        "para filtros, advertencias y hashes por archivo; use "
        "diccionario_datos.csv para interpretar campos y sensibilidad.\n\n"
        "Una alternativa no es una solicitud adicional. Una aceptación no prueba "
        "inscripción. Los resultados registrados pueden provenir de declaración "
        "manual y deben analizarse junto con fuente_resultado.\n"
    ).encode("utf-8")

    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", compression=zipfile.ZIP_DEFLATED) as paquete:
        for nombre in sorted(archivos):
            paquete.writestr(nombre, archivos[nombre])
    contenido = salida.getvalue()
    marca = momento.strftime("%Y%m%dT%H%M%SZ")
    nombre = f"datos_{tipo.value.lower()}_{marca}_{exportacion_id}.zip"
    return PaqueteExportacion(
        contenido=contenido,
        nombre_archivo=nombre,
        filas=filas,
        sha256=hashlib.sha256(contenido).hexdigest(),
    )
