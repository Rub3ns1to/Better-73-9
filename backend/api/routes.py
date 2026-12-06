"""Rutas REST de sistema y catálogo histórico NBA."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.config import get_settings
from backend.schemas import (
    ArchetypeMeta,
    BossInfo,
    ChronicleRequest,
    ChronicleResponse,
    DatasetSummary,
    DraftAutocompleteRequest,
    DraftAutocompleteResponse,
    DraftSpinCandidate,
    DraftSpinRequest,
    DraftSpinResponse,
    FinalsSimulateRequest,
    FinalsSimulateResponse,
    FranchiseInfo,
    LineupEvaluation,
    LineupRequest,
    PlayerListResponse,
    PlayerStint,
    Position,
    SeasonSimulateRequest,
    SeasonSimulateResponse,
)
from backend.services.chemistry import evaluate_lineup
from backend.services.chronicler import generate_chronicle
from backend.services.data_repository import REQUIRED_DATA_FILES, get_repository
from backend.services.draft_service import ALL_POSITIONS, autocomplete_lineup, spin_wheel
from backend.services.matchup import evaluate_matchup
from backend.services.montecarlo import simulate_finals_series, simulate_regular_season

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


def _resolve_lineup(
    repo,
    lineup_ids: dict[Position, str],
    require_full: bool = False,
) -> dict[Position, PlayerStint]:
    """Valida y resuelve un quinteto parcial o completo desde el repositorio."""
    if not lineup_ids:
        raise HTTPException(status_code=422, detail="El quinteto no puede estar vacío.")
    if require_full and set(lineup_ids.keys()) != set(ALL_POSITIONS):
        missing = [p for p in ALL_POSITIONS if p not in lineup_ids]
        raise HTTPException(
            status_code=422,
            detail=f"Quinteto incompleto. Faltan posiciones: {missing}",
        )

    resolved: dict[Position, PlayerStint] = {}
    seen_players: set[str] = set()
    for pos, stint_id in lineup_ids.items():
        stint = repo.get_stint(stint_id)
        if stint is None:
            raise HTTPException(status_code=404, detail=f"Jugador no encontrado: {stint_id}")
        if pos not in stint.positions:
            raise HTTPException(
                status_code=422,
                detail=f"{stint.name} ({stint.id}) no es elegible en {pos}.",
            )
        if stint.player_id in seen_players:
            raise HTTPException(
                status_code=422,
                detail=f"No puedes repetir al mismo jugador en el quinteto: {stint.name}",
            )
        seen_players.add(stint.player_id)
        resolved[pos] = stint

    return resolved


@router.post("/draft/spin", response_model=DraftSpinResponse, tags=["game"])
async def draft_spin(req: DraftSpinRequest) -> DraftSpinResponse:
    """Gira la ruleta de franquicia y década sin comodines."""
    repo = _require_repo()
    if not req.open_positions:
        raise HTTPException(status_code=422, detail="open_positions no puede estar vacío.")
    try:
        outcome = spin_wheel(
            repo=repo,
            taken_stint_ids=req.taken_stint_ids,
            taken_player_ids=req.taken_player_ids,
            open_positions=req.open_positions,
            used_combos=req.used_combos,
            seed=req.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return DraftSpinResponse(
        franchise=outcome.franchise,
        decade=outcome.decade,
        candidates=[
            DraftSpinCandidate(stint=c.stint, eligible_positions=c.eligible_positions)
            for c in outcome.candidates
        ],
        auto_respins=outcome.auto_respins,
        seed=outcome.seed,
    )


@router.post("/draft/autocomplete", response_model=DraftAutocompleteResponse, tags=["game"])
async def draft_autocomplete(req: DraftAutocompleteRequest) -> DraftAutocompleteResponse:
    """Autocompleta los huecos libres del quinteto usando la ruleta."""
    repo = _require_repo()
    try:
        lineup, picks_meta, resolved_seed = autocomplete_lineup(
            repo=repo,
            current_slots=req.current_slots,
            seed=req.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return DraftAutocompleteResponse(
        lineup=lineup,
        picks_meta=picks_meta,
        seed=resolved_seed,
    )


@router.post("/chemistry", response_model=LineupEvaluation, tags=["game"])
async def evaluate_chemistry(req: LineupRequest) -> LineupEvaluation:
    """Evalúa química ML y desglose explicable para quintetos parciales o completos."""
    repo = _require_repo()
    lineup = _resolve_lineup(repo, req.lineup, require_full=False)
    evaluation = evaluate_lineup(lineup)

    if req.boss_id and len(lineup) == 5:
        boss = repo.get_boss(req.boss_id)
        if boss is None:
            raise HTTPException(status_code=404, detail=f"Equipo jefe no encontrado: {req.boss_id}")
        evaluation.matchup = evaluate_matchup(evaluation, lineup, boss)

    return evaluation


@router.post("/season/simulate", response_model=SeasonSimulateResponse, tags=["game"])
async def simulate_season(req: SeasonSimulateRequest) -> SeasonSimulateResponse:
    """Proyecta y simula los 82 partidos de temporada regular + Montecarlo."""
    repo = _require_repo()
    settings = get_settings()
    lineup = _resolve_lineup(repo, req.lineup, require_full=True)
    boss = repo.get_boss(req.boss_id)
    if boss is None:
        raise HTTPException(status_code=404, detail=f"Equipo jefe no encontrado: {req.boss_id}")

    evaluation = evaluate_lineup(lineup)
    return simulate_regular_season(
        evaluation=evaluation,
        boss=boss,
        n_sims=settings.sim_seasons,
        seed=req.seed,
    )


@router.post("/finals/simulate", response_model=FinalsSimulateResponse, tags=["game"])
async def simulate_finals(req: FinalsSimulateRequest) -> FinalsSimulateResponse:
    """Simula las Finales al mejor de 7 (formato 2-2-1-1-1) contra el jefe."""
    repo = _require_repo()
    settings = get_settings()
    lineup = _resolve_lineup(repo, req.lineup, require_full=True)
    boss = repo.get_boss(req.boss_id)
    if boss is None:
        raise HTTPException(status_code=404, detail=f"Equipo jefe no encontrado: {req.boss_id}")

    evaluation = evaluate_lineup(lineup)
    matchup = evaluate_matchup(evaluation, lineup, boss)
    return simulate_finals_series(
        lineup=lineup,
        evaluation=evaluation,
        matchup=matchup,
        boss=boss,
        user_has_home_court=req.user_has_home_court,
        n_sims=settings.sim_series,
        seed=req.seed,
    )


@router.post("/chronicle/generate", response_model=ChronicleResponse, tags=["game"])
async def create_chronicle(req: ChronicleRequest) -> ChronicleResponse:
    """Genera la portada retro de The Courtside Chronicle (OpenRouter + fallback)."""
    repo = _require_repo()
    lineup = _resolve_lineup(repo, req.lineup, require_full=True)
    boss = repo.get_boss(req.boss_id)
    if boss is None:
        raise HTTPException(status_code=404, detail=f"Equipo jefe no encontrado: {req.boss_id}")

    evaluation = evaluate_lineup(lineup)
    matchup = evaluate_matchup(evaluation, lineup, boss)
    return await generate_chronicle(
        req=req,
        lineup=lineup,
        evaluation=evaluation,
        matchup=matchup,
        boss=boss,
    )
