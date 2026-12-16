from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.auth.router import router as auth_router
from app.analitica.router import router as analitica_router
from app.alternativas.router import router as alternativas_router
from app.catalogo.router import router as catalogo_router
from app.coordinacion.router import router as coordinacion_router
from app.core.config import settings
from app.delegaciones.router import router as delegaciones_router
from app.demo.harness_router import router as demo_harness_router
from app.demo.router import router as demo_router
from app.notificaciones.router import router as notificaciones_router
from app.solicitudes.router import router as solicitudes_router


app = FastAPI(title="Solicitudes académicas", version="0.3.0")
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    session_cookie="solicitudes_session",
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=settings.session_cookie_secure,
)

app.include_router(auth_router)
app.include_router(analitica_router)
app.include_router(catalogo_router)
app.include_router(solicitudes_router)
app.include_router(alternativas_router)
app.include_router(coordinacion_router)
app.include_router(delegaciones_router)
app.include_router(notificaciones_router)
app.include_router(demo_router)
if settings.demo_mode and settings.banner_provider == "simulator":
    app.include_router(demo_harness_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
