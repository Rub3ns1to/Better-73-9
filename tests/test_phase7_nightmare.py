"""Tests de fase 7: Modo Pesadilla (GSW 2016-17), favicon y flujo completo."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

ELITE_LINEUP = {
    "PG": "curryst01_GSW_2010s",
    "SG": "jordami01_CHI_1990s",
    "SF": "leonaka01_SAS_2010s",
    "PF": "duncati01_SAS_2000s",
    "C": "olajuha01_HOU_1990s",
}


def test_phase7_favicon_and_nightmare_assets() -> None:
    fav = client.get("/favicon.svg")
    assert fav.status_code == 200
    assert "image/svg+xml" in fav.headers.get("content-type", "")
    assert "<svg" in fav.text

    root = client.get("/")
    assert root.status_code == 200
    assert 'href="/favicon.svg"' in root.text
    assert 'id="boss-selector-landing"' in root.text
    assert 'id="nav-boss-pill"' in root.text
    assert "?v=11" in root.text

    state_js = client.get("/js/state.js")
    assert state_js.status_code == 200
    assert "selectBoss" in state_js.text
    assert "isBossUnlocked" in state_js.text
    assert "markBossDefeated" in state_js.text

    draft_js = client.get("/js/draft.js")
    assert draft_js.status_code == 200
    assert "refreshDraftForBossChange" in draft_js.text
    assert "(73-9)" not in draft_js.text

    finals_js = client.get("/js/finals.js")
    assert finals_js.status_code == 200
    assert "btn-challenge-nightmare" in finals_js.text


def test_nightmare_boss_full_four_act_flow() -> None:
    bosses = client.get("/api/bosses")
    assert bosses.status_code == 200
    nightmare = next((b for b in bosses.json() if b["id"] == "gsw-2017"), None)
    assert nightmare is not None
    assert nightmare["tier"] == "nightmare"
    assert nightmare["record"]["wins"] == 67

    chem = client.post(
        "/api/chemistry",
        json={"lineup": ELITE_LINEUP, "boss_id": "gsw-2017"},
    )
    assert chem.status_code == 200
    c_data = chem.json()
    assert c_data["matchup"] is not None
    assert "iso_gravity" in {f["threat_key"] for f in c_data["matchup"]["factors"]}

    season = client.post(
        "/api/season/simulate",
        json={"lineup": ELITE_LINEUP, "boss_id": "gsw-2017", "seed": 505},
    )
    assert season.status_code == 200
    s_data = season.json()
    assert s_data["boss_id"] == "gsw-2017"
    assert s_data["boss_record_wins"] == 67
    assert s_data["target_wins_for_hca"] == 68

    finals = client.post(
        "/api/finals/simulate",
        json={
            "lineup": ELITE_LINEUP,
            "boss_id": "gsw-2017",
            "user_has_home_court": s_data["home_court_advantage"],
            "seed": 606,
        },
    )
    assert finals.status_code == 200
    f_data = finals.json()
    assert f_data["boss_id"] == "gsw-2017"
    assert f_data["boss_nr"] == 11.6
    assert any(p["name"] == "Kevin Durant" for p in f_data["series_boss_boxscore"])

    for lang in ("es", "en"):
        chron = client.post(
            "/api/chronicle/generate",
            json={
                "lineup": ELITE_LINEUP,
                "boss_id": "gsw-2017",
                "lang": lang,
                "season_wins": s_data["wins"],
                "season_losses": s_data["losses"],
                "beat_73_9": s_data["beat_73_9"],
                "home_court_advantage": s_data["home_court_advantage"],
                "expected_wins": s_data["expected_wins"],
                "finals_winner": f_data["winner"],
                "finals_user_wins": f_data["user_wins"],
                "finals_boss_wins": f_data["boss_wins"],
                "mvp": f_data["mvp"],
                "games": f_data["games"],
                "series_user_boxscore": f_data["series_user_boxscore"],
                "series_boss_boxscore": f_data["series_boss_boxscore"],
                "seed": 707,
            },
        )
        assert chron.status_code == 200
        ch = chron.json()
        assert ch["boss_id"] == "gsw-2017"
        assert "HAMPTONS FIVE" in ch["article"]["headline"].upper() or "DURANT" in ch["article"]["headline"].upper() or "HAMPTONS" in ch["article"]["lead_paragraph"].upper()
