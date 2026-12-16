from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Estudiante, Usuario
from app.auth.schemas import LoginIn, UserOut
from app.analitica.models import PermisoGlobal, PermisoGlobalUsuario
from app.catalogo.models import CoordinadorUnidad
from app.core.db import get_db
from app.core.security import verify_password
from app.delegaciones.service import es_colaborador


def autenticar(db: Session, data: LoginIn) -> Usuario:
    user = db.scalar(select(Usuario).where(Usuario.email == data.email.lower()))
    if not user or not user.activo or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
        )
    return user


def current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> Usuario:
    user_id = request.session.get("user_id")
    user = db.get(Usuario, user_id) if user_id else None
    if not user or not user.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión requerida",
        )
    return user


def user_roles(db: Session, user_id: int) -> tuple[bool, bool, bool]:
    is_student = db.scalar(
        select(Estudiante.id).where(Estudiante.usuario_id == user_id)
    ) is not None
    is_coordinator = db.scalar(
        select(CoordinadorUnidad).where(
            CoordinadorUnidad.usuario_id == user_id,
            CoordinadorUnidad.activo.is_(True),
        )
    ) is not None
    is_collaborator = es_colaborador(db, user_id)
    return is_student, is_coordinator, is_collaborator


def as_user_out(db: Session, user: Usuario) -> UserOut:
    student, coordinator, collaborator = user_roles(db, user.id)
    permisos = set(
        db.scalars(
            select(PermisoGlobalUsuario.permiso).where(
                PermisoGlobalUsuario.usuario_id == user.id,
                PermisoGlobalUsuario.activo.is_(True),
            )
        )
    )
    return UserOut(
        id=user.id,
        nombre=user.nombre,
        email=user.email,
        es_estudiante=student,
        es_coordinador=coordinator,
        es_colaborador=collaborator,
        puede_acceder_coordinacion=coordinator or collaborator,
        permisos_globales=sorted(permiso.value for permiso in permisos),
        puede_ver_dashboard_global=(
            PermisoGlobal.VER_DASHBOARD_GLOBAL in permisos
        ),
        puede_exportar_analitica=(
            PermisoGlobal.EXPORTAR_ANALITICA in permisos
        ),
        puede_exportar_auditoria=(
            PermisoGlobal.EXPORTAR_AUDITORIA in permisos
        ),
        puede_ver_identidades=PermisoGlobal.VER_IDENTIDADES in permisos,
    )
