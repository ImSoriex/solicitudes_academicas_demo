from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalogo.models import Curso, Periodo, Seccion


def listar_periodos(db: Session) -> list[Periodo]:
    query = (
        select(Periodo)
        .where(Periodo.activo.is_(True))
        .order_by(Periodo.fecha_inicio.desc())
    )
    return list(db.scalars(query))


def listar_cursos(db: Session) -> list[Curso]:
    query = select(Curso).where(Curso.activo.is_(True)).order_by(Curso.codigo)
    return list(db.scalars(query))


def listar_secciones(
    db: Session,
    periodo_id: int | None,
    curso_id: int | None,
) -> list[Seccion]:
    query = select(Seccion).where(Seccion.activa.is_(True))
    if periodo_id is not None:
        query = query.where(Seccion.periodo_id == periodo_id)
    if curso_id is not None:
        query = query.where(Seccion.curso_id == curso_id)
    return list(db.scalars(query.order_by(Seccion.nrc)))
