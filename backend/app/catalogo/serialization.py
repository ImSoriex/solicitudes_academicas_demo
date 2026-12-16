from datetime import datetime, timezone
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.academico.service import horarios_secciones_al_corte
from app.catalogo.models import Seccion
from app.catalogo.schemas import HorarioSeccionResumen


SectionSchema = TypeVar("SectionSchema", bound=BaseModel)


def serializar_secciones_con_horarios(
    db: Session,
    secciones: list[Seccion],
    schema: type[SectionSchema],
) -> list[SectionSchema]:
    if not secciones:
        return []

    horarios = horarios_secciones_al_corte(
        db,
        list(dict.fromkeys(seccion.id for seccion in secciones)),
        datetime.now(timezone.utc),
    )
    return [
        schema.model_validate(seccion).model_copy(
            update={
                "horarios": [
                    HorarioSeccionResumen.model_validate(bloque)
                    for bloque in horarios.get(seccion.id, [])
                ]
            }
        )
        for seccion in secciones
    ]
