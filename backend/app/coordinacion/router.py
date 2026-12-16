from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.academico.schemas import HorarioEstudianteOut
from app.academico.service import obtener_horario_estudiante
from app.auth.models import Usuario
from app.auth.service import current_user
from app.coordinacion.schemas import (
    FiltroAsignacion,
    OrdenBandeja,
    PaginaSolicitudesCoordinacion,
    SolicitudCoordinacionOut,
)
from app.coordinacion.service import (
    listar_solicitudes_coordinacion,
    obtener_solicitud_coordinacion,
)
from app.core.db import get_db
from app.delegaciones.schemas import Potestad, ResponsableElegibleOut
from app.delegaciones.service import (
    coordina_unidad,
    exigir_potestad,
    usuarios_con_potestad,
)
from app.solicitudes.models import EstadoSolicitud
from app.solicitudes.service import serializar_solicitud


router = APIRouter(prefix="/api/coordinacion", tags=["coordinación"])


@router.get("/solicitudes", response_model=PaginaSolicitudesCoordinacion)
def list_coordinator_requests(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    estado: EstadoSolicitud | None = None,
    curso_id: Annotated[int | None, Query(ge=1)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    asignacion: FiltroAsignacion = FiltroAsignacion.TODOS,
    con_novedades: bool = False,
    orden: OrdenBandeja = OrdenBandeja.ACTUALIZACION,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> PaginaSolicitudesCoordinacion:
    solicitudes, total = listar_solicitudes_coordinacion(
        db,
        user.id,
        page=page,
        page_size=page_size,
        estado=estado,
        curso_id=curso_id,
        q=q,
        asignacion=asignacion,
        con_novedades=con_novedades,
        orden=orden,
    )
    items = [
        serializar_solicitud(
            db,
            solicitud,
            user,
            coordinacion=True,
            incluir_horarios=False,
        )
        for solicitud in solicitudes
    ]
    return PaginaSolicitudesCoordinacion(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        pages=(total + page_size - 1) // page_size,
    )


@router.get("/solicitudes/{solicitud_id}", response_model=SolicitudCoordinacionOut)
def get_coordinator_request(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudCoordinacionOut:
    solicitud = obtener_solicitud_coordinacion(db, solicitud_id, user.id)
    if not solicitud:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    return serializar_solicitud(db, solicitud, user, coordinacion=True)


@router.get(
    "/solicitudes/{solicitud_id}/contexto-academico",
    response_model=HorarioEstudianteOut,
)
def get_student_academic_context(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> HorarioEstudianteOut:
    solicitud = obtener_solicitud_coordinacion(db, solicitud_id, user.id)
    if not solicitud:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    exigir_potestad(
        db,
        user.id,
        solicitud.unidad_id,
        Potestad.VER_CONTEXTO_ACADEMICO,
    )
    return obtener_horario_estudiante(db, solicitud)


@router.get(
    "/solicitudes/{solicitud_id}/responsables-elegibles",
    response_model=list[ResponsableElegibleOut],
)
def get_eligible_assignees(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ResponsableElegibleOut]:
    solicitud = obtener_solicitud_coordinacion(db, solicitud_id, user.id)
    if not solicitud:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    exigir_potestad(
        db,
        user.id,
        solicitud.unidad_id,
        Potestad.ASIGNAR_CASOS,
    )
    return [
        ResponsableElegibleOut(
            id=candidato.id,
            nombre=candidato.nombre,
            email=candidato.email,
            es_coordinador_titular=coordina_unidad(
                db,
                candidato.id,
                solicitud.unidad_id,
            ),
        )
        for candidato in usuarios_con_potestad(
            db,
            solicitud.unidad_id,
            Potestad.VER_CASOS,
        )
    ]
