"""Tests de fase 5: recursos frontend de los Actos 2 y 3 y flujo E2E Draft -> Temporada -> Finales."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_act2_and_act3_frontend_assets_served() -> None:
    root = client.get("/")
    assert root.status_code == 200
    assert root.headers.get("cache-control") == "no-cache, must-revalidate"
    assert 'id="game-nav-bar"' in root.text
    assert 'id="view-season"' in root.text
    assert 'id="view-finals"' in root.text
    assert "?v=11" in root.text

    for path in (
        "/js/season.js",
        "/js/finals.js",
        "/js/api.js",
        "/js/draft.js",
        "/js/main.js",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Fallo al cargar {path}"
        assert resp.headers.get("cache-control") == "no-cache, must-revalidate"
        if path == "/js/api.js":
            assert "/api/season/simulate" in resp.text
            assert "/api/finals/simulate" in resp.text
        if path == "/js/draft.js":
            assert "onStartSeason" in resp.text
            assert "phase5-notice" not in resp.text
            assert "archetype-pill" not in resp.text


def test_full_three_act_simulation_flow() -> None:
    auto = client.post("/api/draft/autocomplete", json={"current_slots": {}, "seed": 101})
    assert auto.status_code == 200
    lineup_obj = auto.json()["lineup"]
    assert len(lineup_obj) == 5

    lineup_ids = {pos: stint["id"] for pos, stint in lineup_obj.items()}

    chem = client.post(
        "/api/chemistry",
        json={"lineup": lineup_ids, "boss_id": "gsw-2016"},
    )
    assert chem.status_code == 200
    assert chem.json()["is_complete"] is True

    season = client.post(
        "/api/season/simulate",
        json={"lineup": lineup_ids, "boss_id": "gsw-2016", "seed": 202},
    )
    assert season.status_code == 200
    s_data = season.json()
    assert s_data["wins"] + s_data["losses"] == 82
    assert len(s_data["histogram"]) > 0
    assert 0.0 <= s_data["p_beat_boss_record"] <= 1.0

    finals = client.post(
        "/api/finals/simulate",
        json={
            "lineup": lineup_ids,
            "boss_id": "gsw-2016",
            "user_has_home_court": s_data["home_court_advantage"],
            "seed": 303,
        },
    )
    assert finals.status_code == 200
    f_data = finals.json()
    assert f_data["winner"] in {"user", "boss"}
    assert 4 <= len(f_data["games"]) <= 7
    assert f_data["mvp"]["name"]
    assert len(f_data["series_user_boxscore"]) == 5
    assert len(f_data["series_boss_boxscore"]) == 5
    for game in f_data["games"]:
        assert len(game["user_boxscore"]) == 5
        assert len(game["boss_boxscore"]) == 5
        assert game["summary_es"]
        assert game["summary_en"]
