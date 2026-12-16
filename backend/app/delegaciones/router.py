from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.auth.service import current_user
from app.core.db import get_db
from app.delegaciones.schemas import (
    CandidatoDelegacionOut,
    DelegacionCreate,
    DelegacionOut,
    DelegacionRevocacionIn,
    DelegacionUpdate,
    DistribucionUnidadOut,
    PlanAsignacionOut,
    PlanAsignacionUpdate,
    PrevisualizacionDistribucionOut,
    PotestadOut,
    ResponsableElegibleOut,
    UnidadDelegacionOut,
)
from app.delegaciones.service import (
    ETIQUETAS_POTESTADES,
    crear_delegacion,
    actualizar_delegacion,
    guardar_plan_asignacion,
    listar_candidatos,
    listar_delegaciones,
    listar_unidades_coordinadas,
    obtener_contexto_distribucion,
    previsualizar_plan_asignacion,
    coordina_unidad,
    revocar_delegacion,
)


router = APIRouter(prefix="/api/coordinacion", tags=["delegaciones"])


@router.get("/unidades", response_model=list[UnidadDelegacionOut])
def list_coordinated_units(
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[UnidadDelegacionOut]:
    return listar_unidades_coordinadas(db, user.id)


@router.get("/delegaciones/potestades", response_model=list[PotestadOut])
def list_permissions(
    user: Usuario = Depends(current_user),
) -> list[PotestadOut]:
    del user
    return [
        PotestadOut(codigo=codigo, nombre=nombre, descripcion=descripcion)
        for codigo, (nombre, descripcion) in ETIQUETAS_POTESTADES.items()
    ]


def _serializar_distribucion(
    db: Session,
    coordinador_id: int,
    unidad_id: int,
) -> DistribucionUnidadOut:
    unidad, participantes, cursos, plan = obtener_contexto_distribucion(
        db,
        coordinador_id,
        unidad_id,
    )
    return DistribucionUnidadOut(
        unidad=UnidadDelegacionOut.model_validate(unidad),
        participantes=[
            ResponsableElegibleOut(
                id=item.id,
                nombre=item.nombre,
                email=item.email,
                es_coordinador_titular=coordina_unidad(
                    db,
                    item.id,
                    unidad_id,
                ),
            )
            for item in participantes
        ],
        cursos=cursos,
        plan=PlanAsignacionOut.model_validate(plan) if plan else None,
    )


@router.get(
    "/unidades/{unidad_id}/distribucion",
    response_model=DistribucionUnidadOut,
)
def get_assignment_distribution(
    unidad_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> DistribucionUnidadOut:
    return _serializar_distribucion(db, user.id, unidad_id)


@router.put(
    "/unidades/{unidad_id}/distribucion",
    response_model=DistribucionUnidadOut,
)
def update_assignment_distribution(
    unidad_id: int,
    data: PlanAsignacionUpdate,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> DistribucionUnidadOut:
    guardar_plan_asignacion(db, user.id, unidad_id, data)
    return _serializar_distribucion(db, user.id, unidad_id)


@router.post(
    "/unidades/{unidad_id}/distribucion/previsualizacion",
    response_model=PrevisualizacionDistribucionOut,
)
def preview_assignment_distribution(
    unidad_id: int,
    data: PlanAsignacionUpdate,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> PrevisualizacionDistribucionOut:
    return previsualizar_plan_asignacion(db, user.id, unidad_id, data)


@router.get("/delegaciones", response_model=list[DelegacionOut])
def list_delegations(
    unidad_id: Annotated[int | None, Query(ge=1)] = None,
    incluir_inactivas: bool = False,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[DelegacionOut]:
    return listar_delegaciones(
        db,
        user.id,
        unidad_id=unidad_id,
        incluir_inactivas=incluir_inactivas,
    )


@router.get(
    "/delegaciones/candidatos",
    response_model=list[CandidatoDelegacionOut],
)
def list_delegation_candidates(
    unidad_id: Annotated[int, Query(ge=1)],
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[CandidatoDelegacionOut]:
    return [
        CandidatoDelegacionOut(
            id=candidato.id,
            nombre=candidato.nombre,
            email=candidato.email,
            tiene_delegacion_activa=activa,
        )
        for candidato, activa in listar_candidatos(db, user.id, unidad_id)
    ]


@router.post(
    "/delegaciones",
    response_model=DelegacionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_delegation(
    data: DelegacionCreate,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> DelegacionOut:
    return crear_delegacion(
        db,
        user.id,
        unidad_id=data.unidad_id,
        asistente_id=data.asistente_id,
        permisos=data.permisos,
    )


@router.put("/delegaciones/{delegacion_id}", response_model=DelegacionOut)
def update_delegation(
    delegacion_id: int,
    data: DelegacionUpdate,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> DelegacionOut:
    return actualizar_delegacion(db, user.id, delegacion_id, data.permisos)


@router.post("/delegaciones/{delegacion_id}/revocacion")
def revoke_delegation(
    delegacion_id: int,
    data: DelegacionRevocacionIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    delegacion, desasignados, plan_desactivado = revocar_delegacion(
        db,
        user.id,
        delegacion_id,
        data.motivo,
    )
    return {
        "delegacion": DelegacionOut.model_validate(delegacion),
        "casos_desasignados": desasignados,
        "plan_distribucion_desactivado": plan_desactivado,
    }
