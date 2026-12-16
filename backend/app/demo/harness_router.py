import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academico.schemas import HorarioEstudianteOut
from app.academico.service import obtener_horario_estudiante
from app.alternativas.models import Alternativa
from app.auth.models import Estudiante, Usuario
from app.auth.service import current_user
from app.catalogo.models import Seccion
from app.core.config import settings
from app.core.db import get_db
from app.demo.models import DemoRun
from app.demo.security import require_demo_environment
from app.integrations.banner.errors import BannerError
from app.integrations.banner.provider import get_registration_simulation_port
from app.solicitudes.models import AccionPendiente, EstadoSolicitud, Solicitud


router = APIRouter(
    prefix="/api/demo-harness",
    tags=["arnés externo de pruebas"],
    dependencies=[Depends(require_demo_environment)],
)

HARNESS_WEB_DIR = Path(__file__).with_name("harness_web")


def _own_active_demo_request(
    db: Session,
    solicitud_id: int,
    user: Usuario,
) -> tuple[Estudiante, Solicitud, DemoRun]:
    student = db.scalar(
        select(Estudiante).where(Estudiante.usuario_id == user.id)
    )
    request_case = db.get(Solicitud, solicitud_id)
    if (
        student is None
        or not student.es_interactivo
        or request_case is None
        or request_case.estudiante_id != student.id
        or request_case.demo_run_id is None
    ):
        raise HTTPException(status_code=404, detail="Solicitud demo no encontrada")

    run = db.get(DemoRun, request_case.demo_run_id)
    if (
        run is None
        or run.estado != "ACTIVE"
        or run.usuario_id != user.id
        or run.estudiante_id != student.id
    ):
        raise HTTPException(status_code=404, detail="Ejecución demo no encontrada")
    return student, request_case, run


def _registration_sections(
    db: Session,
    request_case: Solicitud,
) -> list[Seccion]:
    if request_case.alternativa_inscripcion_id is not None:
        alternative = db.get(Alternativa, request_case.alternativa_inscripcion_id)
        return (
            [component.seccion for component in alternative.componentes]
            if alternative is not None
            else []
        )

    sections = {section.id: section for section in request_case.secciones_preferidas}
    if request_case.seccion_preferida is not None:
        sections[request_case.seccion_preferida.id] = request_case.seccion_preferida
    return list(sections.values())


@router.get("/overlay.js", include_in_schema=False)
def get_test_harness_overlay() -> FileResponse:
    return FileResponse(
        HARNESS_WEB_DIR / "overlay.js",
        media_type="text/javascript; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/solicitudes/{solicitud_id}/horario",
    response_model=HorarioEstudianteOut,
)
def get_own_demo_schedule(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> HorarioEstudianteOut:
    """Expose only the signed-in interactive student's schedule for a demo run."""
    _, request_case, _ = _own_active_demo_request(db, solicitud_id, user)
    return obtener_horario_estudiante(db, request_case)


@router.post(
    "/solicitudes/{solicitud_id}/intento-inscripcion",
    response_model=HorarioEstudianteOut,
)
def attempt_demo_registration(
    solicitud_id: int,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> HorarioEstudianteOut:
    """Execute the external demo action without resolving the audited request."""
    student, request_case, run = _own_active_demo_request(db, solicitud_id, user)
    if (
        request_case.estado != EstadoSolicitud.ESPERA_INSCRIPCION
        or request_case.accion_pendiente != AccionPendiente.ESTUDIANTE_INSCRIBIR
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "La solicitud no está esperando un intento de inscripción del "
                "estudiante."
            ),
        )

    sections = _registration_sections(db, request_case)
    if not sections:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "La solicitud no identifica las secciones que deben inscribirse. "
                "Coordinación debe registrar una alternativa concreta."
            ),
        )

    nrcs = list(dict.fromkeys(section.nrc for section in sections))
    target = request_case.alternativa_inscripcion_id or "solicitada"
    attempt_fingerprint = hashlib.sha256(
        (
            f"{run.id}|{request_case.id}|{request_case.version}|"
            f"{target}|{','.join(nrcs)}"
        ).encode("utf-8")
    ).hexdigest()[:24]
    try:
        attempt = get_registration_simulation_port().simulate_registration(
            simulation_id=settings.simulation_id,
            student_id=student.banner_student_id,
            term_id=request_case.periodo.source_id or request_case.periodo.codigo,
            nrcs=nrcs,
            demo_run_id=run.id,
            idempotency_key=(
                f"harness:{run.id[:36]}:{request_case.id}:"
                f"{request_case.version}:{attempt_fingerprint}"
            ),
        )
    except BannerError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "No se pudo ejecutar el intento en el simulador. La solicitud "
                "permanece abierta."
            ),
        ) from error

    if attempt.status != "SUCCEEDED":
        reasons = [item.message for item in attempt.reasons]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "mensaje": "El simulador rechazó el intento de inscripción",
                "razones": reasons or ["No se informó una causa específica."],
            },
        )

    # Refrescar el horario sólo actualiza la fotografía académica. La solicitud
    # sigue abierta hasta que el estudiante declare el resultado en el prototipo.
    return obtener_horario_estudiante(db, request_case)
