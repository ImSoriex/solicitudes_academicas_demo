from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analitica.access import exigir_permiso_global
from app.analitica.export import crear_paquete
from app.analitica.models import (
    EstadoExportacion,
    ExportacionReporte,
    PermisoGlobal,
    TipoExportacion,
)
from app.analitica.schemas import (
    DashboardOut,
    DimensionesOut,
    ExportacionHistorialOut,
    ExportacionIn,
    FiltrosAnalitica,
)
from app.analitica.service import listar_dimensiones, obtener_dashboard
from app.auth.models import Usuario
from app.auth.service import current_user
from app.core.db import get_db
from app.solicitudes.models import (
    EstadoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
)


router = APIRouter(prefix="/api/analitica", tags=["analítica institucional"])


def filtros_dashboard(
    periodo_id: int | None = Query(default=None),
    colegio_id: int | None = Query(default=None),
    unidad_id: int | None = Query(default=None),
    curso_id: int | None = Query(default=None),
    estado: EstadoSolicitud | None = Query(default=None),
    resultado: ResultadoSolicitud | None = Query(default=None),
    fuente: FuenteResultado | None = Query(default=None),
    creado_desde: date | None = Query(default=None),
    creado_hasta: date | None = Query(default=None),
) -> FiltrosAnalitica:
    if (
        creado_desde is not None
        and creado_hasta is not None
        and creado_desde > creado_hasta
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La fecha inicial no puede ser posterior a la final",
        )
    return FiltrosAnalitica(
        periodo_id=periodo_id,
        colegio_id=colegio_id,
        unidad_id=unidad_id,
        curso_id=curso_id,
        estado=estado,
        resultado=resultado,
        fuente=fuente,
        creado_desde=creado_desde,
        creado_hasta=creado_hasta,
    )


@router.get("/dimensiones", response_model=DimensionesOut)
def dimensiones(
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> DimensionesOut:
    exigir_permiso_global(
        db,
        user.id,
        PermisoGlobal.VER_DASHBOARD_GLOBAL,
    )
    return listar_dimensiones(db)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    filtros: FiltrosAnalitica = Depends(filtros_dashboard),
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> DashboardOut:
    exigir_permiso_global(
        db,
        user.id,
        PermisoGlobal.VER_DASHBOARD_GLOBAL,
    )
    return obtener_dashboard(db, filtros)


@router.post("/exportaciones")
def exportar(
    data: ExportacionIn,
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    exigir_permiso_global(db, user.id, PermisoGlobal.EXPORTAR_ANALITICA)
    if data.tipo == TipoExportacion.AUDITORIA:
        exigir_permiso_global(db, user.id, PermisoGlobal.EXPORTAR_AUDITORIA)
    if data.incluir_identidades:
        exigir_permiso_global(db, user.id, PermisoGlobal.VER_IDENTIDADES)

    registro = ExportacionReporte(
        solicitado_por=user.id,
        tipo=data.tipo,
        filtros=data.filtros.model_dump(mode="json", exclude_none=True),
        incluye_identidades=data.incluir_identidades,
        estado=EstadoExportacion.EN_PROCESO,
        filas={},
    )
    db.add(registro)
    db.commit()
    db.refresh(registro)
    try:
        paquete = crear_paquete(
            db,
            filtros=data.filtros,
            tipo=data.tipo,
            incluir_identidades=data.incluir_identidades,
            solicitante_id=user.id,
            exportacion_id=registro.id,
        )
        registro.estado = EstadoExportacion.COMPLETADA
        registro.nombre_archivo = paquete.nombre_archivo
        registro.filas = paquete.filas
        registro.sha256 = paquete.sha256
        registro.completado_en = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        registro = db.get(ExportacionReporte, registro.id)
        if registro is not None:
            registro.estado = EstadoExportacion.ERROR
            registro.error = "No fue posible generar el paquete solicitado"
            registro.completado_en = datetime.now(timezone.utc)
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No fue posible generar la exportación",
        )

    return Response(
        content=paquete.contenido,
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{paquete.nombre_archivo}"'
            ),
            "X-Export-Id": str(registro.id),
            "X-Content-SHA256": paquete.sha256,
        },
    )


@router.get(
    "/exportaciones",
    response_model=list[ExportacionHistorialOut],
)
def historial_exportaciones(
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ExportacionReporte]:
    exigir_permiso_global(db, user.id, PermisoGlobal.EXPORTAR_ANALITICA)
    return list(
        db.scalars(
            select(ExportacionReporte)
            .where(ExportacionReporte.solicitado_por == user.id)
            .order_by(
                ExportacionReporte.creado_en.desc(),
                ExportacionReporte.id.desc(),
            )
            .limit(25)
        )
    )
