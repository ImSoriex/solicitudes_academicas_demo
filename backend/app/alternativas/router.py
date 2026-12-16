from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.alternativas.schemas import (
    AlternativaBaseIn,
    AlternativaOut,
    AlternativaPreviewOut,
    AlternativaRespuestaIn,
)
from app.alternativas.service import (
    listar_alternativas,
    previsualizar_alternativa,
    publicar_alternativa,
    responder_alternativa,
    retirar_alternativa,
    serializar_alternativa,
    serializar_alternativas,
)
from app.auth.models import Usuario
from app.auth.service import current_user
from app.core.db import get_db
from app.solicitudes.schemas import AccionConDetalleIn


router = APIRouter(prefix="/api", tags=["alternativas"])


@router.post(
    "/solicitudes/{solicitud_id}/alternativas/previsualizacion",
    response_model=AlternativaPreviewOut,
)
def preview_alternative(
    solicitud_id: int,
    data: AlternativaBaseIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> AlternativaPreviewOut:
    return previsualizar_alternativa(db, solicitud_id, user, data)


@router.post(
    "/solicitudes/{solicitud_id}/alternativas",
    response_model=AlternativaOut,
    status_code=status.HTTP_201_CREATED,
)
def publish_alternative(
    solicitud_id: int,
    data: AlternativaBaseIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> AlternativaOut:
    return serializar_alternativa(
        db,
        publicar_alternativa(db, solicitud_id, user, data),
    )


@router.get(
    "/solicitudes/{solicitud_id}/alternativas",
    response_model=list[AlternativaOut],
)
def list_alternatives(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[AlternativaOut]:
    return serializar_alternativas(
        db,
        listar_alternativas(db, solicitud_id, user),
    )


@router.post(
    "/alternativas/{alternativa_id}/respuesta",
    response_model=AlternativaOut,
)
def answer_alternative(
    alternativa_id: int,
    data: AlternativaRespuestaIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> AlternativaOut:
    return serializar_alternativa(
        db,
        responder_alternativa(db, alternativa_id, user, data),
    )


@router.post(
    "/alternativas/{alternativa_id}/retiro",
    response_model=AlternativaOut,
)
def withdraw_alternative(
    alternativa_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> AlternativaOut:
    return serializar_alternativa(
        db,
        retirar_alternativa(
            db,
            alternativa_id,
            user,
            version=data.version,
            detalle=data.detalle,
        ),
    )
