from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from sqlalchemy import select

from app.auth.models import Estudiante, Usuario
from app.auth.service import current_user
from app.core.db import get_db
from app.demo.models import DemoRun
from app.solicitudes.schemas import (
    AccionConDetalleIn,
    AsignacionIn,
    CierreIn,
    EventoOut,
    ReporteIntentoInscripcionIn,
    SolicitudCreate,
    SolicitudOut,
    VersionIn,
)
from app.solicitudes.models import EventoSolicitud
from app.solicitudes.service import (
    asignar_responsable,
    cancelar,
    cerrar,
    crear_solicitudes,
    devolver_a_coordinacion,
    indicar_espera_inscripcion,
    listar_eventos_visibles,
    listar_propias,
    obtener_visible,
    pedir_aclaracion,
    reabrir,
    registrar_gestion,
    reportar_intento_inscripcion,
    responder_aclaracion,
    serializar_solicitud,
    tomar,
)


router = APIRouter(prefix="/api/solicitudes", tags=["solicitudes"])


@router.post("", response_model=list[SolicitudOut], status_code=status.HTTP_201_CREATED)
def create_request(
    data: SolicitudCreate,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[SolicitudOut]:
    estudiante = db.scalar(
        select(Estudiante).where(Estudiante.usuario_id == user.id)
    )
    if not estudiante:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un estudiante puede crear solicitudes",
        )
    demo_run_id = None
    if estudiante.es_interactivo:
        demo_run_id = db.scalar(
            select(DemoRun.id).where(
                DemoRun.estudiante_id == estudiante.id,
                DemoRun.estado == "ACTIVE",
            )
        )
        if demo_run_id is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "La cuenta demo no tiene una ejecución activa. "
                    "Solicita al investigador que reinicie la cuenta."
                ),
            )
    solicitudes = crear_solicitudes(
        db,
        estudiante_id=estudiante.id,
        autor_id=user.id,
        periodo_id=data.periodo_id,
        cursos=data.cursos,
        demo_run_id=demo_run_id,
    )
    return [serializar_solicitud(db, solicitud, user) for solicitud in solicitudes]


@router.get("", response_model=list[SolicitudOut])
def list_requests(
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[SolicitudOut]:
    return [
        serializar_solicitud(
            db,
            solicitud,
            user,
            incluir_horarios=False,
        )
        for solicitud in listar_propias(db, user.id)
    ]


@router.get("/{solicitud_id}", response_model=SolicitudOut)
def get_request(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = obtener_visible(db, solicitud_id, user)
    return serializar_solicitud(db, solicitud, user)


@router.get("/{solicitud_id}/eventos", response_model=list[EventoOut])
def history(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[EventoSolicitud]:
    solicitud = obtener_visible(db, solicitud_id, user)
    return listar_eventos_visibles(db, solicitud, user)


@router.post("/{solicitud_id}/tomar", response_model=SolicitudOut)
def take_request(
    solicitud_id: int,
    data: VersionIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = tomar(db, solicitud_id, user, data.version)
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/asignacion", response_model=SolicitudOut)
def assign_request(
    solicitud_id: int,
    data: AsignacionIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = asignar_responsable(
        db,
        solicitud_id,
        user,
        data.version,
        data.responsable_id,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/devolucion-coordinacion", response_model=SolicitudOut)
def return_request_to_coordinator(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = devolver_a_coordinacion(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/aclaraciones", response_model=SolicitudOut)
def request_clarification(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = pedir_aclaracion(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/respuestas", response_model=SolicitudOut)
def answer_clarification(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = responder_aclaracion(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/gestiones", response_model=SolicitudOut)
def record_management(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = registrar_gestion(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/espera-inscripcion", response_model=SolicitudOut)
def wait_for_enrollment(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = indicar_espera_inscripcion(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/resultado-inscripcion", response_model=SolicitudOut)
def report_enrollment_attempt(
    solicitud_id: int,
    data: ReporteIntentoInscripcionIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = reportar_intento_inscripcion(
        db,
        solicitud_id,
        user,
        data.version,
        data.resultado,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/cierre", response_model=SolicitudOut)
def close_request(
    solicitud_id: int,
    data: CierreIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = cerrar(
        db,
        solicitud_id,
        user,
        data.version,
        data.resultado,
        data.fuente_resultado,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/reapertura", response_model=SolicitudOut)
def reopen_request(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = reabrir(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)


@router.post("/{solicitud_id}/cancelacion", response_model=SolicitudOut)
def cancel_request(
    solicitud_id: int,
    data: AccionConDetalleIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> SolicitudOut:
    solicitud = cancelar(
        db,
        solicitud_id,
        user,
        data.version,
        data.detalle,
    )
    return serializar_solicitud(db, solicitud, user)
