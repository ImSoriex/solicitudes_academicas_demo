from fastapi import Header, HTTPException, status

from app.core.config import settings


def require_demo_environment() -> None:
    if not settings.demo_mode or settings.banner_provider != "simulator":
        raise HTTPException(status_code=404, detail="Capacidad no disponible")


def require_internal_demo_key(
    key: str | None = Header(default=None, alias="X-Internal-Demo-Key"),
) -> None:
    require_demo_environment()
    if not key or key != settings.internal_demo_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial interna inválida",
        )
