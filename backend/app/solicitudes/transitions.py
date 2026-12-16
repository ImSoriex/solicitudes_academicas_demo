from fastapi import HTTPException, status

from app.solicitudes.models import EstadoSolicitud


ESTADOS_TERMINALES = {
    EstadoSolicitud.CERRADA,
    EstadoSolicitud.CANCELADA,
}

ESTADOS_PARA_ACLARACION = {
    EstadoSolicitud.EN_REVISION,
    EstadoSolicitud.ESPERA_GESTION,
    EstadoSolicitud.ESPERA_INSCRIPCION,
}

ESTADOS_PARA_GESTION = {
    EstadoSolicitud.EN_REVISION,
    EstadoSolicitud.ESPERA_GESTION,
}

ESTADOS_PARA_ESPERA_INSCRIPCION = {
    EstadoSolicitud.EN_REVISION,
    EstadoSolicitud.ESPERA_GESTION,
}

ESTADOS_PARA_CIERRE = {
    EstadoSolicitud.EN_REVISION,
    EstadoSolicitud.ESPERA_ESTUDIANTE,
    EstadoSolicitud.ESPERA_GESTION,
    EstadoSolicitud.ESPERA_INSCRIPCION,
}


def exigir_no_terminal(estado: EstadoSolicitud) -> None:
    if estado == EstadoSolicitud.CERRADA:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El caso está cerrado y es de solo lectura",
        )
    if estado == EstadoSolicitud.CANCELADA:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La solicitud está cancelada y es de solo lectura",
        )


def exigir_estado(
    estado: EstadoSolicitud,
    permitidos: set[EstadoSolicitud],
    accion: str,
) -> None:
    if estado not in permitidos:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"No se puede {accion} mientras el caso está en {estado.value}",
        )
