from fastapi import Header, HTTPException, status

from app.config import settings


def require_service_key(
    api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    if not api_key or api_key != settings.api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial de servicio inválida",
        )


def require_admin_key(
    admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> None:
    if not settings.demo_mode or settings.provider != "simulator":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Capacidad no disponible",
        )
    if not admin_key or admin_key != settings.admin_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial administrativa inválida",
        )

