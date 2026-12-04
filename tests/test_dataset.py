"""Tests de fase 1: integridad del dataset procesado y endpoints de catálogo."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.main import app

client = TestClient(app)
PROCESSED_DIR = get_settings().resolved_processed_data_dir
VALID_POSITIONS = {"PG", "SG", "SF", "PF", "C"}


def _assert_no_nan_inf(obj: object, context: str = "root") -> None:
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Valor no finito en {context}: {obj}"
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _assert_no_nan_inf(v, f"{context}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_no_nan_inf(item, f"{context}[{idx}]")


def test_processed_files_exist_and_summary_valid() -> None:
    for filename in (
        "league_averages.json",
        "team_seasons.csv.gz",
        "player_seasons.csv.gz",
        "players_decades.json",
        "franchises.json",
        "bosses.json",
        "dataset_summary.json",
    ):
        assert (PROCESSED_DIR / filename).is_file(), f"Falta {filename}"

    summary = json.loads((PROCESSED_DIR / "dataset_summary.json").read_text(encoding="utf-8"))
    assert summary["franchises_count"] == 30
    assert summary["valid_franchise_decade_combos"] == 144
    assert summary["all_combos_cover_all_positions"] is True
    assert summary["season_min"] == 1980
    assert summary["total_stints"] > 6000


def test_every_combo_covers_all_five_positions() -> None:
    stints = json.loads((PROCESSED_DIR / "players_decades.json").read_text(encoding="utf-8"))
    _assert_no_nan_inf(stints, "players_decades")

    combos: dict[tuple[str, int], set[str]] = {}
    for stint in stints:
        key = (stint["franchise"], stint["decade"])
        combos.setdefault(key, set()).update(stint["positions"])

    assert len(combos) == 144
    for combo, positions in combos.items():
        missing = VALID_POSITIONS - positions
        assert not missing, f"Combo {combo} sin cobertura en {missing}"


def test_historical_spot_checks() -> None:
    stints = json.loads((PROCESSED_DIR / "players_decades.json").read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in stints}

    mj = by_id["jordami01_CHI_1990s"]
    assert 28.0 <= mj["stats"]["pts"] <= 33.0
    assert "SG" in mj["positions"]

    curry = by_id["curryst01_GSW_2010s"]
    assert curry["stats"]["fg3_pct"] > 0.42
    assert "PG" in curry["positions"]

    lebron = by_id["jamesle01_MIA_2010s"]
    assert "SF" in lebron["positions"] and "PF" in lebron["positions"]

    kawhi = by_id["leonaka01_TOR_2010s"]
    assert kawhi["games"] == 60

    payton = by_id["paytoga01_OKC_1990s"]
    assert "Seattle SuperSonics" in payton["team_names_then"]


def test_ml_base_tables_integrity() -> None:
    player_df = pd.read_csv(PROCESSED_DIR / "player_seasons.csv.gz")
    assert player_df["season"].min() >= 1980
    assert not player_df["team"].astype(str).str.match(r"^\d+TM$|^TOT$").any()
    assert (player_df["mp"] > 0).all()

    team_df = pd.read_csv(PROCESSED_DIR / "team_seasons.csv.gz")
    assert len(team_df) >= 1300
    assert team_df["n_rtg"].isna().sum() == 0
    assert ((team_df["w"] + team_df["l"]) >= 45).all()


def test_bosses_integrity() -> None:
    bosses = json.loads((PROCESSED_DIR / "bosses.json").read_text(encoding="utf-8"))
    _assert_no_nan_inf(bosses, "bosses")
    by_id = {b["id"]: b for b in bosses}

    g16 = by_id["gsw-2016"]
    assert g16["record"] == {"wins": 73, "losses": 9}
    assert g16["team_stats"]["n_rtg"] == 10.7
    assert [p["slot_position"] for p in g16["starters"]] == ["PG", "SG", "SF", "PF", "C"]

    g17 = by_id["gsw-2017"]
    assert g17["record"] == {"wins": 67, "losses": 15}
    assert g17["team_stats"]["n_rtg"] == 11.6
    assert g17["unlock"] == "defeat:gsw-2016"
    assert [p["slot_position"] for p in g17["starters"]] == ["PG", "SG", "SF", "PF", "C"]


def test_catalog_api_endpoints() -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["data_ready"] is True

    franchises = client.get("/api/franchises")
    assert franchises.status_code == 200
    assert len(franchises.json()) == 30

    bosses = client.get("/api/bosses")
    assert bosses.status_code == 200
    assert len(bosses.json()) == 2

    chi90 = client.get("/api/players", params={"franchise": "chi", "decade": 1990})
    assert chi90.status_code == 200
    chi_items = chi90.json()["items"]
    assert len(chi_items) > 0
    assert "jordami01_CHI_1990s" in [item["id"] for item in chi_items[:2]]

    jokic = client.get("/api/players", params={"q": "jokic"})
    assert jokic.status_code == 200
    assert "jokicni01_DEN_2020s" in [item["id"] for item in jokic.json()["items"]]

    detail_ok = client.get("/api/players/jordami01_CHI_1990s")
    assert detail_ok.status_code == 200
    assert detail_ok.json()["name"] == "Michael Jordan"

    detail_missing = client.get("/api/players/no_existe")
    assert detail_missing.status_code == 404

    summary = client.get("/api/dataset/summary")
    assert summary.status_code == 200
    assert summary.json()["all_combos_cover_all_positions"] is True
    assert summary.json()["min_games"] == 1
    assert summary.json()["total_stints"] > 12000

    mia90 = client.get("/api/players", params={"franchise": "MIA", "decade": 1990, "limit": 100})
    assert mia90.status_code == 200
    mia_data = mia90.json()
    assert mia_data["total"] >= 80
    top3_mia = [item["id"] for item in mia_data["items"][:3]]
    assert "hardati01_MIA_1990s" in top3_mia
    assert "mournal01_MIA_1990s" in top3_mia

    uta10 = client.get("/api/players", params={"franchise": "UTA", "decade": 2010, "limit": 5})
    assert uta10.status_code == 200
    assert "mitrona01_UTA_2010s" not in [item["id"] for item in uta10.json()["items"]]
