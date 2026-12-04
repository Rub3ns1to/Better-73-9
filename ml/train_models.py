"""Entrenamiento de los modelos ML de Fase 2 (estilos de jugador y encaje de equipos).

Ejecutar con:
    python -m ml.train_models

Genera:
- ``ml/models/style_gmm.joblib``
- ``ml/models/team_fit_model.joblib``
- ``data/processed/archetypes.json``
- ``ml/reports/ml_report.json``
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.decomposition import PCA
from sklearn.ensemble import GradientBoostingRegressor, VotingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import KFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import (
    ALL_TEAM_FEATURES,
    ARCHETYPE_CATALOG,
    ARCHETYPE_ORDER,
    BASE_FEATURE_COLS,
    FIT_FEATURE_COLS,
    STYLE_Z_COLS,
    build_starter_plus_bench_df,
    compute_neutral_bench_row,
    featurize_rotation,
    prepare_player_seasons,
)

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PROCESSED_DIR = BASE_DIR / "data" / "processed"
DEFAULT_MODELS_DIR = BASE_DIR / "ml" / "models"
DEFAULT_REPORTS_DIR = BASE_DIR / "ml" / "reports"


def _make_regressor() -> VotingRegressor:
    """Crea el ensamble Ridge + Gradient Boosting para comparar baseline vs experto."""
    ridge = make_pipeline(
        StandardScaler(),
        RidgeCV(alphas=np.logspace(-2, 3, 25)),
    )
    gbr = GradientBoostingRegressor(
        n_estimators=250,
        max_depth=3,
        learning_rate=0.04,
        subsample=0.8,
        min_samples_leaf=12,
        random_state=42,
    )
    return VotingRegressor([("ridge", ridge), ("gbr", gbr)], weights=[0.55, 0.45])


def _regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred))
    return {
        "r2": round(r2, 4),
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
    }


def _train_style_gmm(
    ps_enriched: pd.DataFrame,
    season_ref: dict[str, Any],
) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any]]:
    """Entrena el GaussianMixture de 8 arquetipos sobre jugadores de rotación (mp >= 300)."""
    rot_mask = ps_enriched["mp"] >= 300
    x_rot_raw = ps_enriched.loc[rot_mask, STYLE_Z_COLS].to_numpy(dtype=float)

    scaler = StandardScaler()
    x_rot_scaled = scaler.fit_transform(x_rot_raw)

    gmm = GaussianMixture(
        n_components=len(ARCHETYPE_ORDER),
        covariance_type="diag",
        n_init=5,
        reg_covar=0.05,
        random_state=42,
    )
    gmm.fit(x_rot_scaled)

    # Asignación estable de clústeres a los 8 arquetipos mediante algoritmo húngaro
    proto_matrix = np.array(
        [ARCHETYPE_CATALOG[name]["prototype"] for name in ARCHETYPE_ORDER],
        dtype=float,
    )
    cost = np.linalg.norm(gmm.means_[:, None, :] - proto_matrix[None, :, :], axis=2)
    row_ind, col_ind = linear_sum_assignment(cost)
    cluster_to_name = {int(r): ARCHETYPE_ORDER[int(c)] for r, c in zip(row_ind, col_ind)}

    # Métricas de clustering (muestra determinista de hasta 4.000 filas para rapidez)
    rot_labels = np.array([cluster_to_name[int(idx)] for idx in gmm.predict(x_rot_scaled)])
    rng = np.random.default_rng(42)
    if len(x_rot_scaled) > 4000:
        sample_idx = rng.choice(len(x_rot_scaled), size=4000, replace=False)
        sil = float(silhouette_score(x_rot_scaled[sample_idx], rot_labels[sample_idx]))
    else:
        sil = float(silhouette_score(x_rot_scaled, rot_labels))

    pca = PCA(n_components=2, random_state=42)
    pca.fit(x_rot_scaled)

    # Probabilidades para todas las 23.513 filas de player_seasons
    x_all_scaled = scaler.transform(ps_enriched[STYLE_Z_COLS].to_numpy(dtype=float))
    probs_raw = gmm.predict_proba(x_all_scaled)

    probs_by_arch = np.zeros_like(probs_raw)
    for cluster_idx, arch_name in cluster_to_name.items():
        arch_pos = ARCHETYPE_ORDER.index(arch_name)
        probs_by_arch[:, arch_pos] = probs_raw[:, cluster_idx]

    out_df = ps_enriched.copy()
    for idx, arch_name in enumerate(ARCHETYPE_ORDER):
        out_df[f"arch_{arch_name}"] = probs_by_arch[:, idx]

    centroids_report: dict[str, dict[str, float]] = {}
    for cluster_idx, arch_name in cluster_to_name.items():
        centroids_report[arch_name] = {
            col.removeprefix("z_"): round(float(val), 3)
            for col, val in zip(STYLE_Z_COLS, gmm.means_[cluster_idx])
        }

    bundle = {
        "scaler": scaler,
        "gmm": gmm,
        "pca": pca,
        "cluster_to_name": cluster_to_name,
        "style_z_cols": STYLE_Z_COLS,
        "season_ref": season_ref,
        "archetype_order": ARCHETYPE_ORDER,
    }
    stats_report = {
        "rotation_rows_used": int(rot_mask.sum()),
        "total_player_season_rows": int(len(ps_enriched)),
        "silhouette_sample_4000": round(sil, 4),
        "bic": round(float(gmm.bic(x_rot_scaled)), 1),
        "aic": round(float(gmm.aic(x_rot_scaled)), 1),
        "pca_explained_variance_ratio": [round(float(v), 4) for v in pca.explained_variance_ratio_],
        "centroids": centroids_report,
    }
    return bundle, out_df, stats_report


def _score_stints_archetypes(
    ps_enriched: pd.DataFrame,
    stints: list[dict[str, Any]],
    gmm_bundle: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, int], list[dict[str, Any]]]:
    """Asigna arquetipo, confianza, probabilidades y coordenadas PCA 2D a los 6.976 stints."""
    scaler: StandardScaler = gmm_bundle["scaler"]
    gmm: GaussianMixture = gmm_bundle["gmm"]
    pca: PCA = gmm_bundle["pca"]
    cluster_to_name: dict[int, str] = gmm_bundle["cluster_to_name"]

    # Media ponderada por minutos del vector STYLE_Z_COLS para cada (player_id, franchise, decade)
    grouped = ps_enriched.groupby(["player_id", "franchise", "decade"], sort=False)
    combo_vectors: dict[str, np.ndarray] = {}
    for (pid, franchise, decade), grp in grouped:
        mp = grp["mp"].to_numpy(dtype=float)
        mp_sum = float(mp.sum()) or 1.0
        vec = np.average(grp[STYLE_Z_COLS].to_numpy(dtype=float), axis=0, weights=mp)
        combo_vectors[f"{pid}_{franchise}_{int(decade)}s"] = vec

    stint_ids = [s["id"] for s in stints]
    missing = [sid for sid in stint_ids if sid not in combo_vectors]
    if missing:
        raise ValueError(f"Stints sin vector en player_seasons: {missing[:5]}")

    x_stints = np.vstack([combo_vectors[sid] for sid in stint_ids])
    x_stints_scaled = scaler.transform(x_stints)

    probs_raw = gmm.predict_proba(x_stints_scaled)
    pca_coords = pca.transform(x_stints_scaled)

    probs_ordered = np.zeros_like(probs_raw)
    for cluster_idx, arch_name in cluster_to_name.items():
        arch_pos = ARCHETYPE_ORDER.index(arch_name)
        probs_ordered[:, arch_pos] = probs_raw[:, cluster_idx]

    archetypes_map: dict[str, dict[str, Any]] = {}
    counts: dict[str, int] = {name: 0 for name in ARCHETYPE_ORDER}

    for i, sid in enumerate(stint_ids):
        row_probs = probs_ordered[i]
        row_probs = row_probs / float(row_probs.sum())
        best_idx = int(np.argmax(row_probs))
        best_arch = ARCHETYPE_ORDER[best_idx]
        confidence = round(float(row_probs[best_idx]), 4)
        counts[best_arch] += 1
        archetypes_map[sid] = {
            "archetype": best_arch,
            "confidence": confidence,
            "probs": {name: round(float(row_probs[j]), 4) for j, name in enumerate(ARCHETYPE_ORDER)},
            "pca": [round(float(pca_coords[i, 0]), 3), round(float(pca_coords[i, 1]), 3)],
        }

    spot_ids = [
        ("curryst01_GSW_2010s", "Stephen Curry (GSW 2010s)"),
        ("jordami01_CHI_1990s", "Michael Jordan (CHI 1990s)"),
        ("johnsma02_LAL_1980s", "Magic Johnson (LAL 1980s)"),
        ("greendr01_GSW_2010s", "Draymond Green (GSW 2010s)"),
        ("jokicni01_DEN_2020s", "Nikola Jokić (DEN 2020s)"),
        ("thompkl01_GSW_2010s", "Klay Thompson (GSW 2010s)"),
        ("goberru01_UTA_2010s", "Rudy Gobert (UTA 2010s)"),
        ("leonaka01_TOR_2010s", "Kawhi Leonard (TOR 2010s)"),
        ("gilgesh01_OKC_2020s", "Shai Gilgeous-Alexander (OKC 2020s)"),
    ]
    spot_checks: list[dict[str, Any]] = []
    for sid, label in spot_ids:
        if sid in archetypes_map:
            info = archetypes_map[sid]
            top2 = sorted(info["probs"].items(), key=lambda x: -x[1])[:2]
            spot_checks.append(
                {
                    "stint_id": sid,
                    "label": label,
                    "archetype": info["archetype"],
                    "confidence": info["confidence"],
                    "top2": [{"archetype": k, "prob": v} for k, v in top2],
                }
            )

    return archetypes_map, counts, spot_checks


def _build_team_feature_table(
    ps_enriched: pd.DataFrame,
    team_seasons: pd.DataFrame,
) -> pd.DataFrame:
    """Construye la matriz de las 1.314 temporadas de equipo usando toda la rotación."""
    ps_by_team = ps_enriched.groupby(["season", "team"])
    rows: list[dict[str, Any]] = []
    for _, trow in team_seasons.iterrows():
        key = (int(trow["season"]), str(trow["abbreviation"]))
        if key not in ps_by_team.groups:
            continue
        grp = ps_by_team.get_group(key)
        feats = featurize_rotation(grp)
        feats["season"] = int(trow["season"])
        feats["team"] = str(trow["abbreviation"])
        feats["n_rtg"] = float(trow["n_rtg"])
        rows.append(feats)
    return pd.DataFrame(rows)


def _train_team_fit_model(
    ps_enriched: pd.DataFrame,
    team_seasons: pd.DataFrame,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Entrena el modelo experto de encaje frente al baseline de solo talento."""
    team_df = _build_team_feature_table(ps_enriched, team_seasons)
    y = team_df["n_rtg"].to_numpy(dtype=float)

    kf = KFold(n_splits=5, shuffle=True, random_state=42)
    base_cv_pred = cross_val_predict(_make_regressor(), team_df[BASE_FEATURE_COLS], y, cv=kf)
    expert_cv_pred = cross_val_predict(_make_regressor(), team_df[ALL_TEAM_FEATURES], y, cv=kf)

    cv_base_metrics = _regression_metrics(y, base_cv_pred)
    cv_expert_metrics = _regression_metrics(y, expert_cv_pred)

    # Split temporal estricto: entrenar 1980..2018, evaluar 2019..2026
    train_df = team_df[team_df["season"] <= 2018]
    test_df = team_df[team_df["season"] > 2018]
    y_train = train_df["n_rtg"].to_numpy(dtype=float)
    y_test = test_df["n_rtg"].to_numpy(dtype=float)

    temp_base = _make_regressor().fit(train_df[BASE_FEATURE_COLS], y_train)
    temp_expert = _make_regressor().fit(train_df[ALL_TEAM_FEATURES], y_train)

    temp_base_metrics = _regression_metrics(y_test, temp_base.predict(test_df[BASE_FEATURE_COLS]))
    temp_expert_metrics = _regression_metrics(y_test, temp_expert.predict(test_df[ALL_TEAM_FEATURES]))

    # Equipos emblemáticos out-of-sample (2019-2026)
    held_out_targets = [
        (2025, "OKC", "Oklahoma City Thunder 2024-25"),
        (2024, "BOS", "Boston Celtics 2023-24"),
        (2025, "CLE", "Cleveland Cavaliers 2024-25"),
        (2023, "DEN", "Denver Nuggets 2022-23"),
        (2022, "GSW", "Golden State Warriors 2021-22"),
    ]
    held_out_examples: list[dict[str, Any]] = []
    for season_yr, abbrev, label in held_out_targets:
        sub = test_df[(test_df["season"] == season_yr) & (test_df["team"] == abbrev)]
        if not sub.empty:
            actual_nr = float(sub["n_rtg"].iloc[0])
            pred_nr = float(temp_expert.predict(sub[ALL_TEAM_FEATURES])[0])
            base_nr = float(temp_base.predict(sub[BASE_FEATURE_COLS])[0])
            held_out_examples.append(
                {
                    "label": label,
                    "actual_n_rtg": round(actual_nr, 2),
                    "predicted_expert_n_rtg": round(pred_nr, 2),
                    "predicted_talent_n_rtg": round(base_nr, 2),
                }
            )

    # Entrenamiento final sobre las 1.314 temporadas completas
    final_base = _make_regressor().fit(team_df[BASE_FEATURE_COLS], y)
    final_expert = _make_regressor().fit(team_df[ALL_TEAM_FEATURES], y)

    gbr_estimator = final_expert.named_estimators_["gbr"]
    top_importances = sorted(
        [
            {"feature": feat, "importance": round(float(imp), 4)}
            for feat, imp in zip(ALL_TEAM_FEATURES, gbr_estimator.feature_importances_)
        ],
        key=lambda item: -item["importance"],
    )[:15]

    rot_df = ps_enriched[ps_enriched["mp"] >= 300]
    neutral_bench_row = compute_neutral_bench_row(rot_df)
    league_mean_features = {
        col: float(team_df[col].mean()) for col in ALL_TEAM_FEATURES
    }

    # Demostración en quintetos de 5 titulares + banquillo neutro (70% titulares / 30% banquillo)
    demo_specs = [
        ("GSW 2015-16 (73-9 titulares)", [("curryst01", 2016), ("thompkl01", 2016), ("barneha02", 2016), ("greendr01", 2016), ("bogutan01", 2016)]),
        ("OKC 2024-25 (68-14 titulares)", [("gilgesh01", 2025), ("willija06", 2025), ("dortlu01", 2025), ("holmgch01", 2025), ("harteis01", 2025)]),
        ("Quinteto equilibrado All-Time", [("curryst01", 2016), ("jordami01", 1996), ("leonaka01", 2019), ("greendr01", 2016), ("olajuha01", 1994)]),
        ("5 estrellas alto uso (sin rol)", [("westbru01", 2017), ("iversal01", 2001), ("bryanko01", 2006), ("anthoca01", 2013), ("onealsh01", 2000)]),
    ]
    lineup_demos: list[dict[str, Any]] = []
    for title, picks in demo_specs:
        picked_rows = []
        for pid, yr in picks:
            m = ps_enriched[(ps_enriched["player_id"] == pid) & (ps_enriched["season"] == yr)]
            if not m.empty:
                picked_rows.append(m.iloc[:1])
        if len(picked_rows) == 5:
            starters_df = pd.concat(picked_rows, ignore_index=True)
            comb_df, weights = build_starter_plus_bench_df(starters_df, neutral_bench_row, starter_share=0.70)
            feats = featurize_rotation(comb_df, weights=weights)
            x_row = pd.DataFrame([feats])
            nr_exp = float(final_expert.predict(x_row[ALL_TEAM_FEATURES])[0])
            nr_base = float(final_base.predict(x_row[BASE_FEATURE_COLS])[0])
            lineup_demos.append(
                {
                    "label": title,
                    "expert_n_rtg": round(nr_exp, 2),
                    "talent_only_n_rtg": round(nr_base, 2),
                    "fit_delta": round(nr_exp - nr_base, 2),
                    "shooters": round(feats["shooters"], 2),
                    "non_shooters": round(feats["non_shooters"], 2),
                    "high_usg": round(feats["high_usg"], 2),
                }
            )

    bundle = {
        "expert_model": final_expert,
        "talent_baseline": final_base,
        "base_cols": BASE_FEATURE_COLS,
        "fit_cols": FIT_FEATURE_COLS,
        "all_cols": ALL_TEAM_FEATURES,
        "neutral_bench_row": neutral_bench_row,
        "league_mean_features": league_mean_features,
    }
    report = {
        "team_seasons_total": int(len(team_df)),
        "temporal_split": {
            "train_seasons": "1980-2018",
            "train_count": int(len(train_df)),
            "test_seasons": "2019-2026",
            "test_count": int(len(test_df)),
        },
        "cv_5fold": {
            "talent_baseline": cv_base_metrics,
            "expert_fit": cv_expert_metrics,
            "r2_gain": round(cv_expert_metrics["r2"] - cv_base_metrics["r2"], 4),
            "mae_reduction": round(cv_base_metrics["mae"] - cv_expert_metrics["mae"], 3),
        },
        "temporal_holdout": {
            "talent_baseline": temp_base_metrics,
            "expert_fit": temp_expert_metrics,
            "r2_gain": round(temp_expert_metrics["r2"] - temp_base_metrics["r2"], 4),
            "mae_reduction": round(temp_base_metrics["mae"] - temp_expert_metrics["mae"], 3),
        },
        "held_out_teams": held_out_examples,
        "top_gbr_importances": top_importances,
        "lineup_demos": lineup_demos,
        "feature_counts": {
            "base_talent": len(BASE_FEATURE_COLS),
            "tactical_fit": len(FIT_FEATURE_COLS),
            "total": len(ALL_TEAM_FEATURES),
        },
    }
    return bundle, report


def train_all(
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    models_dir: Path = DEFAULT_MODELS_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
) -> dict[str, Any]:
    """Entrena ambos modelos ML y guarda artefactos, arquetipos y reporte."""
    models_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    ps_df = pd.read_csv(processed_dir / "player_seasons.csv.gz")
    ts_df = pd.read_csv(processed_dir / "team_seasons.csv.gz")
    stints = json.loads((processed_dir / "players_decades.json").read_text(encoding="utf-8"))

    ps_prepared, season_ref = prepare_player_seasons(ps_df)
    gmm_bundle, ps_with_arch, gmm_report = _train_style_gmm(ps_prepared, season_ref)
    archetypes_map, stint_counts, spot_checks = _score_stints_archetypes(ps_with_arch, stints, gmm_bundle)

    fit_bundle, fit_report = _train_team_fit_model(ps_with_arch, ts_df)

    joblib.dump(gmm_bundle, models_dir / "style_gmm.joblib", compress=3)
    joblib.dump(fit_bundle, models_dir / "team_fit_model.joblib", compress=3)

    (processed_dir / "archetypes.json").write_text(
        json.dumps(archetypes_map, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )

    full_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "style_gmm": {
            **gmm_report,
            "stint_counts": stint_counts,
            "spot_checks": spot_checks,
        },
        "team_fit": fit_report,
    }
    (reports_dir / "ml_report.json").write_text(
        json.dumps(full_report, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    return full_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Entrena modelos ML de estilos y encaje NBA.")
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    args = parser.parse_args()

    report = train_all(
        processed_dir=args.processed_dir,
        models_dir=args.models_dir,
        reports_dir=args.reports_dir,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
