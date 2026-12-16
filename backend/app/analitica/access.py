from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analitica.models import PermisoGlobal, PermisoGlobalUsuario


def permisos_globales_usuario(
    db: Session,
    usuario_id: int,
) -> set[PermisoGlobal]:
    return set(
        db.scalars(
            select(PermisoGlobalUsuario.permiso).where(
                PermisoGlobalUsuario.usuario_id == usuario_id,
                PermisoGlobalUsuario.activo.is_(True),
            )
        )
    )


def tiene_permiso_global(
    db: Session,
    usuario_id: int,
    permiso: PermisoGlobal,
) -> bool:
    return permiso in permisos_globales_usuario(db, usuario_id)


def exigir_permiso_global(
    db: Session,
    usuario_id: int,
    permiso: PermisoGlobal,
) -> None:
    if not tiene_permiso_global(db, usuario_id, permiso):
        # El mismo contrato de ocultamiento usado por coordinación evita
        # revelar que existe una superficie institucional restringida.
        raise HTTPException(status_code=404, detail="Recurso no encontrado")

