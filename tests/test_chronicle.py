"""Tests de fase 6: The Courtside Chronicle (fallback, OpenRouter estricto y frontend)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import app
from backend.schemas import ChronicleRequest
from backend.services.chemistry import evaluate_lineup
from backend.services.chronicler import generate_chronicle
from backend.services.data_repository import get_repository
from backend.services.matchup import evaluate_matchup
from backend.services.montecarlo import simulate_finals_series, simulate_regular_season

client = TestClient(app)

SAMPLE_LINEUP = {
    "PG": "curryst01_GSW_2010s",
    "SG": "jordami01_CHI_1990s",
    "SF": "leonaka01_SAS_2010s",
    "PF": "duncati01_SAS_2000s",
    "C": "olajuha01_HOU_1990s",
}


def _build_chronicle_payload(
    *,
    lang: str = "es",
    season_wins: int = 76,
    beat_73_9: bool = True,
    finals_winner: str = "user",
) -> dict[str, object]:
    repo = get_repository()
    boss = repo.get_boss("gsw-2016")
    assert boss is not None
    lineup = {pos: repo.get_stint(sid) for pos, sid in SAMPLE_LINEUP.items()}
    assert all(lineup.values())

    ev = evaluate_lineup(lineup)
    mu = evaluate_matchup(ev, lineup, boss)
    season = simulate_regular_season(ev, boss, n_sims=300, seed=42)
    finals = simulate_finals_series(
        lineup=lineup,
        evaluation=ev,
        matchup=mu,
        boss=boss,
        user_has_home_court=beat_73_9,
        n_sims=300,
        seed=99,
    )

    games = [g.model_dump() for g in finals.games]
    u_wins = 4 if finals_winner == "user" else 2
    b_wins = 2 if finals_winner == "user" else 4

    return {
        "lineup": SAMPLE_LINEUP,
        "boss_id": "gsw-2016",
        "lang": lang,
        "season_wins": season_wins,
        "season_losses": 82 - season_wins,
        "beat_73_9": beat_73_9,
        "home_court_advantage": beat_73_9,
        "expected_wins": season.expected_wins,
        "finals_winner": finals_winner,
        "finals_user_wins": u_wins,
        "finals_boss_wins": b_wins,
        "mvp": finals.mvp.model_dump(),
        "games": games,
        "series_user_boxscore": [r.model_dump() for r in finals.series_user_boxscore],
        "series_boss_boxscore": [r.model_dump() for r in finals.series_boss_boxscore],
        "seed": 1234,
    }


def test_chronicle_api_fallback_four_scenarios() -> None:
    scenarios = [
        ("es", 76, True, "user", "76-6", "4-2"),
        ("en", 69, False, "user", "69-13", "4-2"),
        ("es", 75, True, "boss", "75-7", "2-4"),
        ("en", 67, False, "boss", "67-15", "2-4"),
    ]
    for lang, wins, beat, winner, exp_record, exp_series in scenarios:
        payload = _build_chronicle_payload(
            lang=lang,
            season_wins=wins,
            beat_73_9=beat,
            finals_winner=winner,
        )
        resp = client.post("/api/chronicle/generate", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["source"] in {"fallback", "openrouter"}
        assert data["lang"] == lang
        assert data["season_record"] == exp_record
        assert data["series_score"] == exp_series
        assert len(data["starters"]) == 5
        assert len(data["games_recap"]) == len(payload["games"])
        art = data["article"]
        assert len(art["headline"]) >= 8
        assert len(art["lead_paragraph"]) >= 30
        assert len(art["sidebar_bullets"]) == 3


async def _run_chronicle_with_mock(mock_post_fn, api_key: str = "sk-or-v1-testkey12345"):
    repo = get_repository()
    boss = repo.get_boss("gsw-2016")
    lineup = {pos: repo.get_stint(sid) for pos, sid in SAMPLE_LINEUP.items()}
    ev = evaluate_lineup(lineup)
    mu = evaluate_matchup(ev, lineup, boss)
    req = ChronicleRequest.model_validate(_build_chronicle_payload(lang="es"))
    cfg = Settings(openrouter_api_key=api_key, openrouter_model="openrouter/test-model")

    with patch("backend.services.chronicler.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = mock_post_fn
        mock_cls.return_value.__aenter__.return_value = mock_client
        return await generate_chronicle(req, lineup, ev, mu, boss, settings=cfg)


def test_openrouter_valid_fenced_and_invalid_fallback() -> None:
    import asyncio

    valid_json = {
        "kicker": "EDICIÓN ESPECIAL",
        "headline": "LEYENDAS DE ORO EN OAKLAND",
        "subheadline": "El quinteto histórico firma una serie memorable ante Golden State.",
        "byline": "Por The Courtside Chronicle",
        "lead_paragraph": "El equipo visitante silenció la bahía con una exhibición coral inolvidable.",
        "tactical_paragraph": "La defensa exterior cerró el perímetro y dominó los tableros en momentos clave.",
        "mvp_paragraph": "Michael Jordan lideró cada cuarto decisivo hasta levantar el trofeo de MVP.",
        "pull_quote": "Vinimos a competir contra la historia y cumplimos.",
        "sidebar_title": "Claves",
        "sidebar_bullets": ["Ritmo controlado", "Rebote dominante", "Química S"],
    }

    async def ok_post(*args, **kwargs):
        fenced = f"```json\n{json.dumps(valid_json, ensure_ascii=False)}\n```"
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"message": {"content": fenced}}]},
        )

    res_ok = asyncio.run(_run_chronicle_with_mock(ok_post))
    assert res_ok.source == "openrouter"
    assert res_ok.model == "openrouter/test-model"
    assert res_ok.fallback_reason is None
    assert res_ok.article.headline == "LEYENDAS DE ORO EN OAKLAND"

    async def bad_json_post(*args, **kwargs):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"message": {"content": "no es json valido"}}]},
        )

    res_bad = asyncio.run(_run_chronicle_with_mock(bad_json_post))
    assert res_bad.source == "fallback"
    assert res_bad.fallback_reason == "invalid_json"
    assert len(res_bad.article.headline) >= 8


def test_phase6_frontend_chronicle_assets() -> None:
    root = client.get("/")
    assert root.status_code == 200
    assert 'id="view-chronicle"' in root.text
    assert 'data-nav-act="chronicle"' in root.text
    assert "html2canvas" in root.text
    assert "?v=11" in root.text

    chronicle_js = client.get("/js/chronicle.js")
    assert chronicle_js.status_code == 200
    assert chronicle_js.headers.get("cache-control") == "no-cache, must-revalidate"
    assert "html2canvas" in chronicle_js.text

    api_js = client.get("/js/api.js")
    assert api_js.status_code == 200
    assert "/api/chronicle/generate" in api_js.text

    finals_js = client.get("/js/finals.js")
    assert finals_js.status_code == 200
    assert "onOpenChronicle" in finals_js.text
    assert "phase6-notice" not in finals_js.text
