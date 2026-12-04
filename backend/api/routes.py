"""Rutas REST base (Fase 0: salud y metadatos)."""

from __future__ import annotations

from fastapi import APIRouter

from backend.config import get_settings

router = APIRouter(prefix="/api", tags=["system"])


def _is_data_ready() -> bool:
    """Comprueba si existe algún archivo procesado distinto de .gitkeep."""
    processed_dir = get_settings().resolved_processed_data_dir
    if not processed_dir.exists():
        return False
    return any(
        item.is_file() and item.name != ".gitkeep"
        for item in processed_dir.iterdir()
    )


@router.get("/health")
async def health_check() -> dict[str, object]:
    """Comprobación de salud del servidor para Docker y monitorización."""
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "port": settings.app_port,
        "data_ready": _is_data_ready(),
        "chronicler": "openrouter" if settings.has_openrouter_api_key else "fallback",
    }


@router.get("/meta")
async def get_meta() -> dict[str, object]:
    """Metadatos generales del juego (idiomas, décadas desde los 80 y posiciones)."""
    settings = get_settings()
    return {
        "languages": ["es", "en"],
        "default_lang": settings.default_lang,
        "decades": [1980, 1990, 2000, 2010, 2020],
        "positions": ["PG", "SG", "SF", "PF", "C"],
    }
