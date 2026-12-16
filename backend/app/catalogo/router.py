from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.auth.service import current_user
from app.catalogo.models import Curso, Periodo, Seccion
from app.catalogo.schemas import CursoOut, PeriodoOut, SeccionOut
from app.catalogo.serialization import serializar_secciones_con_horarios
from app.catalogo.service import listar_cursos, listar_periodos, listar_secciones
from app.core.db import get_db


router = APIRouter(prefix="/api", tags=["catálogo"])


@router.get("/periodos", response_model=list[PeriodoOut])
def periodos(
    _: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Periodo]:
    return listar_periodos(db)


@router.get("/cursos", response_model=list[CursoOut])
def cursos(
    _: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Curso]:
    return listar_cursos(db)


@router.get("/secciones", response_model=list[SeccionOut])
def secciones(
    periodo_id: int | None = Query(default=None),
    curso_id: int | None = Query(default=None),
    _: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[SeccionOut]:
    return serializar_secciones_con_horarios(
        db,
        listar_secciones(db, periodo_id, curso_id),
        SeccionOut,
    )
