"""Punto de entrada FastAPI: sirve la API y los archivos estáticos del frontend."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router as api_router
from backend.config import FRONTEND_DIR, get_settings


def create_app() -> FastAPI:
    """Crea y configura la aplicación FastAPI."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="Draft histórico NBA por franquicia y década para superar el 73-9.",
        version=settings.app_version,
    )

    @app.middleware("http")
    async def no_cache_frontend(request: Request, call_next):
        response = await call_next(request)
        if request.method == "GET":
            path = request.url.path
            if path == "/" or path.startswith(("/css/", "/js/", "/i18n/")):
                response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    app.include_router(api_router)

    if FRONTEND_DIR.exists():
        app.mount(
            "/",
            StaticFiles(directory=str(FRONTEND_DIR), html=True),
            name="frontend",
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run(
        "backend.main:app",
        host=cfg.app_host,
        port=cfg.app_port,
        reload=False,
    )
