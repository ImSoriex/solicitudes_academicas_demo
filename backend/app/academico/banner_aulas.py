from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import unicodedata

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academico.models import ObservacionSeccion
from app.catalogo.models import Curso, Seccion


COLUMNAS_REQUERIDAS = {
    "Crs.",
    "Num.",
    "NRC",
    "Tip. Hora.",
    "Capac.",
    "Cupo",
    "Reg.",
    "Disp.",
    "Liga NRC",
    "Liga Rel",
}


@dataclass(frozen=True)
class CapacidadBanner:
    curso_codigo: str
    nrc: str
    componente: str
    capacidad_fisica: int | None
    cupo_publicado: int | None
    inscritos: int | None
    cupos_disponibles: int | None
    liga_nrc: str | None
    liga_rel: str | None


@dataclass(frozen=True)
class ResultadoImportacionAulas:
    filas_leidas: int
    secciones_actualizadas: int
    filas_sin_coincidencia: int


def _texto(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _entero(value: object) -> int | None:
    if value is None or value == "":
        return None
    number = int(value)
    return number


def _componente(value: object) -> str:
    text = _texto(value) or "TEORIA"
    normalized = "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    ).upper()
    if "EJERC" in normalized:
        return "EJERCICIO"
    if "LAB" in normalized:
        return "LABORATORIO"
    return "TEORIA"


def leer_capacidades_aulas(path: str | Path) -> list[CapacidadBanner]:
    """Normaliza las columnas relevantes de la descarga de Aulas de Banner."""

    workbook = load_workbook(Path(path), read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    try:
        headers = next(rows)
    except StopIteration as exc:
        raise ValueError("El archivo de Aulas está vacío") from exc
    indexes = {str(value).strip(): index for index, value in enumerate(headers)}
    missing = sorted(COLUMNAS_REQUERIDAS - indexes.keys())
    if missing:
        raise ValueError(
            "El archivo de Aulas no contiene las columnas requeridas: "
            + ", ".join(missing)
        )

    records: list[CapacidadBanner] = []
    for row in rows:
        prefix = _texto(row[indexes["Crs."]])
        number = _texto(row[indexes["Num."]])
        nrc = _texto(row[indexes["NRC"]])
        if not prefix or not number or not nrc:
            continue
        records.append(
            CapacidadBanner(
                curso_codigo=f"{prefix}-{number}",
                nrc=nrc,
                componente=_componente(row[indexes["Tip. Hora."]]),
                capacidad_fisica=_entero(row[indexes["Capac."]]),
                cupo_publicado=_entero(row[indexes["Cupo"]]),
                inscritos=_entero(row[indexes["Reg."]]),
                cupos_disponibles=_entero(row[indexes["Disp."]]),
                liga_nrc=_texto(row[indexes["Liga NRC"]]),
                liga_rel=_texto(row[indexes["Liga Rel"]]),
            )
        )
    return records


def importar_capacidades_aulas(
    db: Session,
    *,
    path: str | Path,
    periodo_id: int,
    unidad_id: int,
    fuente: str = "BANNER_AULAS_XLSX",
    consultado_en: datetime | None = None,
) -> ResultadoImportacionAulas:
    """Actualiza únicamente secciones ya catalogadas y crea su observación.

    El archivo institucional permanece fuera del repositorio. No se crean
    cursos, NRC ni identidades desde una descarga real: el catálogo de destino
    debe existir y la coincidencia exige código de curso y NRC.
    """

    cutoff = consultado_en or datetime.now(timezone.utc)
    records = leer_capacidades_aulas(path)
    courses = {
        item.codigo: item
        for item in db.scalars(
            select(Curso).where(Curso.unidad_id == unidad_id)
        )
    }
    sections = {
        (item.curso_id, item.nrc): item
        for item in db.scalars(
            select(Seccion)
            .join(Curso, Curso.id == Seccion.curso_id)
            .where(
                Seccion.periodo_id == periodo_id,
                Curso.unidad_id == unidad_id,
            )
        )
    }

    updated: set[int] = set()
    unmatched = 0
    for record in records:
        course = courses.get(record.curso_codigo)
        section = sections.get((course.id, record.nrc)) if course else None
        if section is None:
            unmatched += 1
            continue
        section.componente = record.componente
        section.capacidad_fisica = record.capacidad_fisica
        section.cupo_publicado = record.cupo_publicado
        section.inscritos = record.inscritos
        section.cupos_disponibles = record.cupos_disponibles
        section.liga_nrc = record.liga_nrc
        section.liga_rel = record.liga_rel
        section.fuente = fuente
        section.consultado_en = cutoff
        observation = db.scalar(
            select(ObservacionSeccion).where(
                ObservacionSeccion.seccion_id == section.id,
                ObservacionSeccion.consultado_en == cutoff,
            )
        )
        if observation is None:
            observation = ObservacionSeccion(
                seccion_id=section.id,
                fuente=fuente,
                consultado_en=cutoff,
            )
            db.add(observation)
        observation.capacidad_fisica = record.capacidad_fisica
        observation.cupo_publicado = record.cupo_publicado
        observation.inscritos = record.inscritos
        observation.cupos_disponibles = record.cupos_disponibles
        observation.disponible = (
            record.cupos_disponibles > 0
            if record.cupos_disponibles is not None
            else None
        )
        observation.fuente = fuente
        updated.add(section.id)

    db.flush()
    return ResultadoImportacionAulas(
        filas_leidas=len(records),
        secciones_actualizadas=len(updated),
        filas_sin_coincidencia=unmatched,
    )
