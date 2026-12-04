"""Tests de fase 2: modelos ML de arquetipos, encaje de equipos y endpoints."""

from __future__ import annotations

import json
import math

from fastapi.testclient import TestClient

from backend.config import BASE_DIR, get_settings
from backend.main import app
from backend.services.data_repository import clear_repository_cache
from ml.features import ALL_TEAM_FEATURES, ARCHETYPE_ORDER, LEAKAGE_FORBIDDEN_COLS

client = TestClient(app)
SETTINGS = get_settings()
PROCESSED_DIR = SETTINGS.resolved_processed_data_dir
MODELS_DIR = SETTINGS.resolved_models_dir
REPORTS_DIR = BASE_DIR / "ml" / "reports"


def _assert_finite(obj: object, ctx: str = "root") -> None:
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Valor no finito en {ctx}: {obj}"
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _assert_finite(v, f"{ctx}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_finite(item, f"{ctx}[{idx}]")


def test_ml_artifacts_exist_and_cover_all_stints() -> None:
    assert (MODELS_DIR / "style_gmm.joblib").is_file()
    assert (MODELS_DIR / "team_fit_model.joblib").is_file()
    assert (PROCESSED_DIR / "archetypes.json").is_file()
    assert (REPORTS_DIR / "ml_report.json").is_file()

    stints = json.loads((PROCESSED_DIR / "players_decades.json").read_text(encoding="utf-8"))
    archetypes = json.loads((PROCESSED_DIR / "archetypes.json").read_text(encoding="utf-8"))
    _assert_finite(archetypes, "archetypes")

    assert len(archetypes) == len(stints)
    counts = {name: 0 for name in ARCHETYPE_ORDER}
    for stint in stints:
        info = archetypes[stint["id"]]
        assert info["archetype"] in ARCHETYPE_ORDER
        counts[info["archetype"]] += 1
        assert 0.0 < info["confidence"] <= 1.0
        assert abs(sum(info["probs"].values()) - 1.0) < 0.01
        assert len(info["pca"]) == 2

    for arch_name, cnt in counts.items():
        assert cnt >= 100, f"Población demasiado baja en arquetipo {arch_name}: {cnt}"


def test_archetype_spot_checks() -> None:
    archetypes = json.loads((PROCESSED_DIR / "archetypes.json").read_text(encoding="utf-8"))
    expected = {
        "johnsma02_LAL_1980s": "floor_general",
        "curryst01_GSW_2010s": "shooting_creator",
        "jordami01_CHI_1990s": "volume_scorer",
        "thompkl01_GSW_2010s": "three_and_d",
        "jokicni01_DEN_2020s": "versatile_hub",
        "greendr01_GSW_2010s": "versatile_hub",
        "goberru01_UTA_2010s": "rim_protector",
    }
    for stint_id, expected_arch in expected.items():
        assert archetypes[stint_id]["archetype"] == expected_arch


def test_team_fit_metrics_and_no_leakage() -> None:
    for col in ALL_TEAM_FEATURES:
        assert col not in LEAKAGE_FORBIDDEN_COLS
        assert not any(bad in col for bad in ("bpm", "vorp", "ws_", "o_rtg", "d_rtg"))

    report = json.loads((REPORTS_DIR / "ml_report.json").read_text(encoding="utf-8"))
    _assert_finite(report, "ml_report")

    team_fit = report["team_fit"]
    cv = team_fit["cv_5fold"]
    assert cv["expert_fit"]["r2"] > cv["talent_baseline"]["r2"]
    assert cv["expert_fit"]["mae"] < cv["talent_baseline"]["mae"]
    assert cv["expert_fit"]["r2"] >= 0.82
    assert cv["expert_fit"]["mae"] <= 1.65

    holdout = team_fit["temporal_holdout"]
    assert holdout["expert_fit"]["r2"] >= 0.82
    assert holdout["expert_fit"]["mae"] <= 1.65


def test_ml_api_endpoints() -> None:
    clear_repository_cache()

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["models_ready"] is True

    archetypes_resp = client.get("/api/ml/archetypes")
    assert archetypes_resp.status_code == 200
    items = archetypes_resp.json()
    assert len(items) == 8
    assert all(item["name_es"] and item["name_en"] and item["stints_count"] > 0 for item in items)

    report_resp = client.get("/api/ml/report")
    assert report_resp.status_code == 200
    assert "cv_5fold" in report_resp.json()["team_fit"]
    assert "temporal_holdout" in report_resp.json()["team_fit"]

    mj = client.get("/api/players/jordami01_CHI_1990s")
    assert mj.status_code == 200
    mj_data = mj.json()
    assert mj_data["archetype"] == "volume_scorer"
    assert len(mj_data["pca"]) == 2
    assert sum(mj_data["archetype_probs"].values()) > 0.99

    rim = client.get("/api/players", params={"archetype": "rim_protector", "limit": 10})
    assert rim.status_code == 200
    rim_items = rim.json()["items"]
    assert len(rim_items) > 0
    assert all(item["archetype"] == "rim_protector" for item in rim_items)
