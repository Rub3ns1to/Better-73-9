"""Tests de fase 4: recursos frontend del Acto 1 y flujo end-to-end del Draft."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_act1_landing_and_js_modules_served() -> None:
    root = client.get("/")
    assert root.status_code == 200
    assert root.headers.get("cache-control") == "no-cache, must-revalidate"
    assert "hardwood-court" in root.text
    assert "/css/newspaper.css" in root.text
    assert 'id="view-draft"' in root.text
    assert 'id="draft-active-stage"' in root.text
    assert "lg:grid-cols-5" in root.text
    assert 'id="draft-wheel"' in root.text

    btn_match = re.search(r'<button[^>]*id="btn-start-draft"[^>]*>', root.text)
    assert btn_match is not None
    assert "disabled" not in btn_match.group(0)

    for path in (
        "/js/api.js",
        "/js/state.js",
        "/js/team_plates.js",
        "/js/wheel.js",
        "/js/draft.js",
        "/js/main.js",
        "/js/i18n.js",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Fallo al cargar {path}"
        assert resp.headers.get("cache-control") == "no-cache, must-revalidate"
        if path == "/js/draft.js":
            assert "archetype-pill" not in resp.text
            assert "handleSpinClick()" in resp.text


def test_act1_end_to_end_draft_flow() -> None:
    franchises = client.get("/api/franchises")
    assert franchises.status_code == 200
    assert len(franchises.json()) == 30

    archetypes = client.get("/api/ml/archetypes")
    assert archetypes.status_code == 200
    assert len(archetypes.json()) == 8

    spin = client.post(
        "/api/draft/spin",
        json={
            "taken_stint_ids": [],
            "taken_player_ids": [],
            "open_positions": ["PG", "SG", "SF", "PF", "C"],
            "used_combos": [],
            "seed": 77,
        },
    )
    assert spin.status_code == 200
    spin_data = spin.json()
    assert len(spin_data["candidates"]) > 0

    first_cand = spin_data["candidates"][0]
    first_pos = first_cand["eligible_positions"][0]
    first_stint_id = first_cand["stint"]["id"]

    partial_chem = client.post(
        "/api/chemistry",
        json={"lineup": {first_pos: first_stint_id}, "boss_id": "gsw-2016"},
    )
    assert partial_chem.status_code == 200
    p_data = partial_chem.json()
    assert p_data["filled_slots"] == 1
    assert p_data["is_complete"] is False
    assert len(p_data["pillars"]) == 7

    auto = client.post(
        "/api/draft/autocomplete",
        json={"current_slots": {first_pos: first_stint_id}, "seed": 88},
    )
    assert auto.status_code == 200
    lineup_obj = auto.json()["lineup"]
    assert lineup_obj[first_pos]["id"] == first_stint_id
    assert len(lineup_obj) == 5

    full_ids = {pos: stint["id"] for pos, stint in lineup_obj.items()}
    final_chem = client.post(
        "/api/chemistry",
        json={"lineup": full_ids, "boss_id": "gsw-2016"},
    )
    assert final_chem.status_code == 200
    f_data = final_chem.json()
    assert f_data["is_complete"] is True
    assert len(f_data["pillars"]) == 7
    assert f_data["matchup"] is not None
    assert f_data["matchup"]["boss_id"] == "gsw-2016"
