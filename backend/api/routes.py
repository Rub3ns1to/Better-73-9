"""Rutas REST de sistema y catálogo histórico NBA."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.config import get_settings
from backend.schemas import (
    ArchetypeMeta,
    BossInfo,
    DatasetSummary,
    FranchiseInfo,
    PlayerListResponse,
    PlayerStint,
    Position,
)
from backend.services.data_repository import REQUIRED_DATA_FILES, get_repository

router = APIRouter(prefix="/api", tags=["system"])


def _is_data_ready() -> bool:
    """Comprueba que existan los archivos procesados principales."""
    processed_dir = get_settings().resolved_processed_data_dir
    if not processed_dir.exists():
        return False
    return all((processed_dir / name).is_file() for name in REQUIRED_DATA_FILES)


def _are_models_ready() -> bool:
    """Comprueba que existan los modelos ML entrenados y los arquetipos."""
    settings = get_settings()
    models_dir = settings.resolved_models_dir
    processed_dir = settings.resolved_processed_data_dir
    return (
        (models_dir / "style_gmm.joblib").is_file()
        and (models_dir / "team_fit_model.joblib").is_file()
        and (processed_dir / "archetypes.json").is_file()
    )


def _require_repo():
    repo = get_repository()
    if not repo.is_ready:
        raise HTTPException(
            status_code=503,
            detail="Dataset procesado no disponible. Ejecuta: python -m ml.build_dataset",
        )
    return repo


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
        "models_ready": _are_models_ready(),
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


@router.get("/franchises", response_model=list[FranchiseInfo], tags=["catalog"])
async def list_franchises() -> list[FranchiseInfo]:
    """Devuelve las 30 franquicias NBA con sus décadas disponibles."""
    repo = _require_repo()
    return repo.list_franchises()


@router.get("/bosses", response_model=list[BossInfo], tags=["catalog"])
async def list_bosses() -> list[BossInfo]:
    """Devuelve los equipos jefe configurados (GSW 2015-16 y GSW 2016-17)."""
    repo = _require_repo()
    return repo.list_bosses()


@router.get("/players", response_model=PlayerListResponse, tags=["catalog"])
async def search_players(
    franchise: str | None = None,
    decade: int | None = None,
    position: Position | None = None,
    archetype: str | None = None,
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
) -> PlayerListResponse:
    """Consulta stints jugador × franquicia × década filtrables y ordenados por impacto."""
    repo = _require_repo()
    total, items = repo.query_stints(
        franchise=franchise,
        decade=decade,
        position=position,
        archetype=archetype,
        q=q,
        limit=limit,
    )
    return PlayerListResponse(total=total, items=items)


@router.get("/players/{stint_id}", response_model=PlayerStint, tags=["catalog"])
async def get_player_stint(stint_id: str) -> PlayerStint:
    """Devuelve el detalle estadístico de un stint concreto."""
    repo = _require_repo()
    stint = repo.get_stint(stint_id)
    if stint is None:
        raise HTTPException(status_code=404, detail=f"Jugador no encontrado: {stint_id}")
    return stint


@router.get("/dataset/summary", response_model=DatasetSummary, tags=["catalog"])
async def get_dataset_summary() -> DatasetSummary:
    """Devuelve el resumen de auditoría del dataset procesado."""
    repo = _require_repo()
    summary = repo.get_summary()
    if summary is None:
        raise HTTPException(status_code=404, detail="Resumen del dataset no disponible.")
    return summary


@router.get("/ml/archetypes", response_model=list[ArchetypeMeta], tags=["ml"])
async def list_ml_archetypes() -> list[ArchetypeMeta]:
    """Devuelve los 8 arquetipos tácticos descubiertos por el modelo de estilos."""
    repo = _require_repo()
    return repo.list_archetypes()


@router.get("/ml/report", tags=["ml"])
async def get_ml_report() -> dict[str, Any]:
    """Devuelve métricas y diagnóstico de los modelos ML entrenados."""
    repo = _require_repo()
    report = repo.get_ml_report()
    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Reporte ML no disponible. Ejecuta: python -m ml.train_models",
        )
    return report
