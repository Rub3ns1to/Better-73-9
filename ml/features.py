"""Ingeniería de variables compartida entre entrenamiento (Fase 2) e inferencia (Fase 3)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

ARCHETYPE_CATALOG: dict[str, dict[str, Any]] = {
    "floor_general": {
        "id": "floor_general",
        "name_es": "Director de juego",
        "name_en": "Floor General",
        "desc_es": "Organizador puro con alto porcentaje de asistencias, control del ritmo y robo exterior.",
        "desc_en": "Pure playmaker with high assist share, tempo control, and perimeter steals.",
        "color": "#38bdf8",
        "prototype": [-0.1, 1.6, 1.8, -0.1, -0.2, -0.1, -0.8, -0.8, 0.9, -0.7, 1.0],
    },
    "shooting_creator": {
        "id": "shooting_creator",
        "name_es": "Generador triplista",
        "name_en": "Stretch Creator",
        "desc_es": "Amenaza exterior de altísimo volumen capaz de generar juego desde el perímetro.",
        "desc_en": "High-volume perimeter shooter who bends defenses and creates off the dribble.",
        "color": "#a855f7",
        "prototype": [0.0, 1.1, 1.2, 1.4, 1.3, -0.6, -1.0, -0.9, 0.4, -0.8, 0.3],
    },
    "volume_scorer": {
        "id": "volume_scorer",
        "name_es": "Anotador estrella",
        "name_en": "Shot Creator",
        "desc_es": "Referencia ofensiva de alto uso que asume lanzamientos difíciles y atrae ayudas.",
        "desc_en": "High-usage offensive focal point creating shots across all three levels.",
        "color": "#f59e0b",
        "prototype": [1.0, 0.6, 0.2, 0.3, 0.6, 0.0, -0.7, -0.6, 0.3, -0.6, -0.2],
    },
    "three_and_d": {
        "id": "three_and_d",
        "name_es": "Especialista 3&D",
        "name_en": "3&D Wing",
        "desc_es": "Tirador abierto de bajo consumo de balón que da spacing sin restar posesiones.",
        "desc_en": "Low-usage floor spacer providing catch-and-shoot threes and wing defense.",
        "color": "#10b981",
        "prototype": [-0.2, -0.5, -0.5, 1.2, 1.1, -0.7, -0.6, -0.4, -0.1, -0.4, -0.8],
    },
    "two_way_wing": {
        "id": "two_way_wing",
        "name_es": "Alero todoterreno",
        "name_en": "Two-Way Wing",
        "desc_es": "Perfil equilibrado en ataque y defensa capaz de adaptarse a cualquier quinteto.",
        "desc_en": "Balanced perimeter contributor who defends, cuts, and connects lineups.",
        "color": "#6366f1",
        "prototype": [0.0, -0.4, -0.4, -0.2, -0.3, -0.1, 0.0, -0.1, 0.1, -0.2, -0.3],
    },
    "versatile_hub": {
        "id": "versatile_hub",
        "name_es": "Jugador total",
        "name_en": "Versatile Hub",
        "desc_es": "Interior o alero polivalente que rebotea, reparte juego y produce en todas las facetas.",
        "desc_en": "Multi-positional hub combining playmaking, rebounding, and interior impact.",
        "color": "#ec4899",
        "prototype": [0.7, 0.8, 0.5, -0.4, -0.3, 0.6, 0.4, 1.1, 0.4, 0.6, 0.4],
    },
    "interior_big": {
        "id": "interior_big",
        "name_es": "Interior clásico",
        "name_en": "Traditional Big",
        "desc_es": "Presencia en la pintura centrada en el rebote, las finalizaciones y el juego interior.",
        "desc_en": "Paint-oriented frontcourt player anchored by rebounding and interior finishing.",
        "color": "#f97316",
        "prototype": [-0.2, -0.8, -0.7, -0.8, -0.8, 0.5, 1.0, 0.9, -0.6, 0.9, 0.0],
    },
    "rim_protector": {
        "id": "rim_protector",
        "name_es": "Protector del aro",
        "name_en": "Rim Protector",
        "desc_es": "Ancla defensiva cerca del aro con altísima tasa de tapones, rebote ofensivo y faltas provocadas.",
        "desc_en": "Defensive paint anchor with elite block rate, offensive glass presence, and rim pressure.",
        "color": "#ef4444",
        "prototype": [-0.8, -0.7, -0.5, -1.4, -1.3, 1.4, 1.8, 1.4, -0.3, 1.5, 0.9],
    },
}

ARCHETYPE_ORDER: list[str] = list(ARCHETYPE_CATALOG.keys())

# 11 variables puras de estilo (sin r_ts_pct ni PER/BPM para separar estilo de calidad)
STYLE_RAW_COLS: list[str] = [
    "usg_percent",
    "ast_percent",
    "ast_to_usg",
    "r_3par",
    "x3p_per_100_poss",
    "f_tr",
    "orb_percent",
    "drb_percent",
    "stl_percent",
    "blk_percent",
    "tov_percent",
]

TEAM_Z_EXTRA_COLS: list[str] = [
    "r_ts_pct",
    "pts_per_100_poss",
    "ast_per_100_poss",
    "trb_per_100_poss",
    "stl_per_100_poss",
    "blk_per_100_poss",
    "per",
]

ALL_Z_RAW_COLS: list[str] = STYLE_RAW_COLS + TEAM_Z_EXTRA_COLS
STYLE_Z_COLS: list[str] = [f"z_{col}" for col in STYLE_RAW_COLS]

# 10 variables individuales de talento (PROHIBIDO usar bpm/ws/vorp/o_rtg/d_rtg por fuga)
BASE_FEATURE_COLS: list[str] = [
    "w_r_ts",
    "w_per_z",
    "w_pts100_z",
    "w_ast100_z",
    "w_trb100_z",
    "w_stl100_z",
    "w_blk100_z",
    "w_tov_pct",
    "w_f_tr",
    "w_pf100",
]

# 25 variables tácticas de encaje + distribución de arquetipos
FIT_FEATURE_COLS: list[str] = [
    "shooters",
    "non_shooters",
    "spacing_x_ast",
    "ts_x_spacing",
    "usg_std",
    "high_usg",
    "high_usg_excess",
    "low_usg_eff",
    "ast_to_tov",
    "perim_stl",
    "big_blk",
    "two_way_def",
    "orb_pct",
    "drb_pct",
    "arch_entropy",
    "w_r_3par",
    "w_x3pm_z",
    *[f"arch_{name}" for name in ARCHETYPE_ORDER],
]

ALL_TEAM_FEATURES: list[str] = BASE_FEATURE_COLS + FIT_FEATURE_COLS

LEAKAGE_FORBIDDEN_COLS: set[str] = {
    "bpm",
    "obpm",
    "dbpm",
    "ws",
    "ows",
    "dws",
    "ws_48",
    "vorp",
    "o_rtg",
    "d_rtg",
}

NUMERIC_FILL_DEFAULTS: dict[str, float] = {
    "x3p_percent": 0.0,
    "x3p_per_100_poss": 0.0,
    "x3pa_per_100_poss": 0.0,
    "r_3par": 0.0,
    "r_ts_pct": 0.0,
    "ts_percent": 0.53,
    "f_tr": 0.25,
    "tov_percent": 13.0,
    "pts_per_100_poss": 15.0,
    "ast_per_100_poss": 3.0,
    "trb_per_100_poss": 6.0,
    "stl_per_100_poss": 1.0,
    "blk_per_100_poss": 0.5,
    "tov_per_100_poss": 2.0,
    "pf_per_100_poss": 3.0,
    "per": 13.0,
    "orb_percent": 4.0,
    "drb_percent": 14.0,
    "stl_percent": 1.4,
    "blk_percent": 1.2,
    "ast_percent": 12.0,
    "usg_percent": 18.0,
}


def prepare_player_seasons(
    ps_df: pd.DataFrame,
    min_rot_mp: float = 300.0,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Limpia nulos y calcula z-scores intra-temporada para estilo y métricas de equipo."""
    df = ps_df.copy()

    for col, fill_val in NUMERIC_FILL_DEFAULTS.items():
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(fill_val)

    df["pos"] = df["pos"].fillna("SF")
    df["ast_to_usg"] = df["ast_percent"] / df["usg_percent"].clip(lower=5.0)
    if "decade" not in df.columns:
        df["decade"] = (df["season"].astype(int) // 10) * 10

    rot = df[df["mp"] >= min_rot_mp]
    season_stats = rot.groupby("season")[ALL_Z_RAW_COLS].agg(["mean", "std"])
    decade_stats = rot.groupby("decade")[ALL_Z_RAW_COLS].agg(["mean", "std"])

    for col in ALL_Z_RAW_COLS:
        means = df["season"].map(season_stats[(col, "mean")])
        stds = df["season"].map(season_stats[(col, "std")]).replace(0.0, 1.0).fillna(1.0)
        df[f"z_{col}"] = ((df[col] - means) / stds).clip(-3.5, 3.5).fillna(0.0)

    by_season: dict[str, dict[str, dict[str, float]]] = {}
    for season_val, row in season_stats.iterrows():
        s_key = str(int(season_val))
        by_season[s_key] = {
            col: {
                "mean": float(row[(col, "mean")]),
                "std": float(row[(col, "std")]) if float(row[(col, "std")]) > 0 else 1.0,
            }
            for col in ALL_Z_RAW_COLS
        }

    by_decade: dict[str, dict[str, dict[str, float]]] = {}
    for dec_val, row in decade_stats.iterrows():
        d_key = str(int(dec_val))
        by_decade[d_key] = {
            col: {
                "mean": float(row[(col, "mean")]),
                "std": float(row[(col, "std")]) if float(row[(col, "std")]) > 0 else 1.0,
            }
            for col in ALL_Z_RAW_COLS
        }

    season_ref = {
        "min_rot_mp": min_rot_mp,
        "by_season": by_season,
        "by_decade": by_decade,
    }
    return df, season_ref


def featurize_rotation(
    group_df: pd.DataFrame,
    weights: np.ndarray | None = None,
) -> dict[str, float]:
    """Convierte una rotación (equipo completo o 5+banquillo) en las 35 variables de encaje."""
    raw_w = (
        group_df["mp"].to_numpy(dtype=float)
        if weights is None
        else np.asarray(weights, dtype=float)
    )
    total_w = float(raw_w.sum())
    if total_w <= 0:
        raw_w = np.ones(len(group_df), dtype=float)
        total_w = float(raw_w.sum())

    # Escala común a 5 jugadores simultáneos en pista (sum(w) = 5.0, sum(p) = 1.0)
    w = 5.0 * raw_w / total_w
    p = w / 5.0

    r_ts = group_df["r_ts_pct"].to_numpy(dtype=float)
    z_per = group_df["z_per"].to_numpy(dtype=float)
    z_pts100 = group_df["z_pts_per_100_poss"].to_numpy(dtype=float)
    z_ast100 = group_df["z_ast_per_100_poss"].to_numpy(dtype=float)
    z_trb100 = group_df["z_trb_per_100_poss"].to_numpy(dtype=float)
    z_stl100 = group_df["z_stl_per_100_poss"].to_numpy(dtype=float)
    z_blk100 = group_df["z_blk_per_100_poss"].to_numpy(dtype=float)
    tov_pct = group_df["tov_percent"].to_numpy(dtype=float)
    f_tr = group_df["f_tr"].to_numpy(dtype=float)
    pf100 = group_df["pf_per_100_poss"].to_numpy(dtype=float)

    w_r_ts = float(np.sum(p * r_ts))
    w_ast100_z = float(np.sum(p * z_ast100))

    base: dict[str, float] = {
        "w_r_ts": w_r_ts,
        "w_per_z": float(np.sum(p * z_per)),
        "w_pts100_z": float(np.sum(p * z_pts100)),
        "w_ast100_z": w_ast100_z,
        "w_trb100_z": float(np.sum(p * z_trb100)),
        "w_stl100_z": float(np.sum(p * z_stl100)),
        "w_blk100_z": float(np.sum(p * z_blk100)),
        "w_tov_pct": float(np.sum(p * tov_pct)),
        "w_f_tr": float(np.sum(p * f_tr)),
        "w_pf100": float(np.sum(p * pf100)),
    }

    r_3par = group_df["r_3par"].to_numpy(dtype=float)
    x3p_pct = group_df["x3p_percent"].to_numpy(dtype=float)
    z_x3pm = group_df["z_x3p_per_100_poss"].to_numpy(dtype=float)

    is_shooter = ((r_3par >= 0.85) & (x3p_pct >= 0.345) & (z_x3pm >= 0.25)).astype(float)
    is_non_shooter = ((r_3par < 0.45) | (x3p_pct < 0.310)).astype(float)
    shooters = float(np.sum(w * is_shooter))
    non_shooters = float(np.sum(w * is_non_shooter))

    usg = group_df["usg_percent"].to_numpy(dtype=float)
    usg_mean = float(np.sum(p * usg))
    usg_std = float(np.sqrt(np.sum(p * (usg - usg_mean) ** 2)))
    high_usg = float(np.sum(w * (usg >= 25.0)))
    high_usg_excess = max(0.0, high_usg - 2.0)
    low_usg_eff = float(np.sum(w * ((usg <= 18.0) & (r_ts > 0.0))))

    ast100_raw = group_df["ast_per_100_poss"].to_numpy(dtype=float)
    tov100_raw = group_df["tov_per_100_poss"].to_numpy(dtype=float)
    ast_to_tov = float(np.sum(p * ast100_raw)) / max(float(np.sum(p * tov100_raw)), 1.0)

    pos_vals = group_df["pos"].fillna("SF").astype(str).to_numpy()
    is_perim = np.isin(pos_vals, ["PG", "SG", "SF"]).astype(float)
    is_big = np.isin(pos_vals, ["PF", "C"]).astype(float)
    perim_w = w * is_perim
    big_w = w * is_big

    stl_pct = group_df["stl_percent"].to_numpy(dtype=float)
    blk_pct = group_df["blk_percent"].to_numpy(dtype=float)
    perim_stl = float(np.sum(perim_w * stl_pct)) / max(float(np.sum(perim_w)), 0.5)
    big_blk = float(np.sum(big_w * blk_pct)) / max(float(np.sum(big_w)), 0.5)

    orb_pct = float(np.sum(p * group_df["orb_percent"].to_numpy(dtype=float)))
    drb_pct = float(np.sum(p * group_df["drb_percent"].to_numpy(dtype=float)))

    arch_vec = np.array(
        [float(np.sum(p * group_df[f"arch_{name}"].to_numpy(dtype=float))) for name in ARCHETYPE_ORDER],
        dtype=float,
    )
    arch_sum = float(arch_vec.sum())
    if arch_sum > 0:
        arch_vec = arch_vec / arch_sum
    arch_entropy = float(-np.sum(arch_vec * np.log(np.clip(arch_vec, 1e-9, 1.0))))

    fit: dict[str, float] = {
        "shooters": shooters,
        "non_shooters": non_shooters,
        "spacing_x_ast": shooters * w_ast100_z,
        "ts_x_spacing": w_r_ts * shooters,
        "usg_std": usg_std,
        "high_usg": high_usg,
        "high_usg_excess": high_usg_excess,
        "low_usg_eff": low_usg_eff,
        "ast_to_tov": ast_to_tov,
        "perim_stl": perim_stl,
        "big_blk": big_blk,
        "two_way_def": perim_stl * big_blk,
        "orb_pct": orb_pct,
        "drb_pct": drb_pct,
        "arch_entropy": arch_entropy,
        "w_r_3par": float(np.sum(p * r_3par)),
        "w_x3pm_z": float(np.sum(p * z_x3pm)),
    }
    for idx, name in enumerate(ARCHETYPE_ORDER):
        fit[f"arch_{name}"] = float(arch_vec[idx])

    return {**base, **fit}


def compute_neutral_bench_row(ps_rot_df: pd.DataFrame) -> dict[str, Any]:
    """Calcula un perfil de banquillo neutro (media de liga ponderada por minutos)."""
    mp = ps_rot_df["mp"].to_numpy(dtype=float)
    mp_sum = float(mp.sum()) or 1.0

    numeric_cols = [
        "r_ts_pct",
        "r_3par",
        "x3p_percent",
        "usg_percent",
        "tov_percent",
        "f_tr",
        "pf_per_100_poss",
        "ast_per_100_poss",
        "tov_per_100_poss",
        "stl_percent",
        "blk_percent",
        "orb_percent",
        "drb_percent",
        *[f"z_{c}" for c in ALL_Z_RAW_COLS],
        *[f"arch_{name}" for name in ARCHETYPE_ORDER],
    ]
    row: dict[str, Any] = {"pos": "SF", "mp": 1.0}
    for col in numeric_cols:
        if col in ps_rot_df.columns:
            vals = ps_rot_df[col].to_numpy(dtype=float)
            row[col] = float(np.sum(mp * vals) / mp_sum)
    return row


def build_starter_plus_bench_df(
    starter_rows_df: pd.DataFrame,
    neutral_bench_row: dict[str, Any],
    starter_share: float = 0.70,
) -> tuple[pd.DataFrame, np.ndarray]:
    """Combina 5 titulares con banquillo neutro para evaluar en la escala real de equipo."""
    bench_df = pd.DataFrame([neutral_bench_row])
    combined = pd.concat([starter_rows_df.reset_index(drop=True), bench_df], ignore_index=True)
    n_starters = len(starter_rows_df)
    w_starter = starter_share / max(n_starters, 1)
    weights = np.array([w_starter] * n_starters + [1.0 - starter_share], dtype=float)
    return combined, weights
