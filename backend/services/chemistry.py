"""Motor de química explicable basado en el modelo ML experto y ablación."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import joblib
import numpy as np
import pandas as pd

from backend.config import get_settings
from backend.schemas import (
    LineupEvaluation,
    PillarBreakdown,
    PlayerStint,
    Position,
    TraitNote,
)
from ml.features import (
    ALL_Z_RAW_COLS,
    ARCHETYPE_ORDER,
    build_starter_plus_bench_df,
    featurize_rotation,
)

ALL_POSITIONS: tuple[Position, ...] = ("PG", "SG", "SF", "PF", "C")
STARTER_SHARE = 0.65

PILLAR_CONFIG: list[dict[str, Any]] = [
    {
        "key": "spacing",
        "label_es": "Espaciado y triple",
        "label_en": "Floor Spacing & 3PT",
        "cols": ["shooters", "non_shooters", "spacing_x_ast", "ts_x_spacing", "w_r_3par", "w_x3pm_z"],
    },
    {
        "key": "ball_sharing",
        "label_es": "Reparto del balón",
        "label_en": "Ball & Usage Balance",
        "cols": ["usg_std", "high_usg", "high_usg_excess", "low_usg_eff", "w_tov_pct"],
    },
    {
        "key": "playmaking",
        "label_es": "Creación de juego",
        "label_en": "Playmaking & Tempo",
        "cols": ["w_ast100_z", "ast_to_tov", "arch_floor_general", "arch_shooting_creator"],
    },
    {
        "key": "perimeter_defense",
        "label_es": "Defensa exterior",
        "label_en": "Perimeter Defense",
        "cols": ["perim_stl", "w_stl100_z", "two_way_def", "arch_three_and_d", "arch_two_way_wing"],
    },
    {
        "key": "rim_protection",
        "label_es": "Protección del aro",
        "label_en": "Rim Protection",
        "cols": ["big_blk", "w_blk100_z", "arch_rim_protector", "arch_interior_big"],
    },
    {
        "key": "rebounding",
        "label_es": "Control del rebote",
        "label_en": "Rebounding",
        "cols": ["orb_pct", "drb_pct", "w_trb100_z"],
    },
    {
        "key": "role_balance",
        "label_es": "Equilibrio de roles",
        "label_en": "Archetype Balance",
        "cols": ["arch_entropy", "arch_volume_scorer", "arch_versatile_hub"],
    },
]


@lru_cache(maxsize=1)
def load_ml_bundles() -> tuple[dict[str, Any], dict[str, Any]]:
    """Carga en caché los modelos entrenados en Fase 2."""
    models_dir = get_settings().resolved_models_dir
    gmm_path = models_dir / "style_gmm.joblib"
    fit_path = models_dir / "team_fit_model.joblib"
    if not gmm_path.is_file() or not fit_path.is_file():
        raise FileNotFoundError(
            "Modelos ML no encontrados. Ejecuta primero: python -m ml.train_models"
        )
    return joblib.load(gmm_path), joblib.load(fit_path)


def clear_ml_bundle_cache() -> None:
    load_ml_bundles.cache_clear()


def stint_to_feature_row(
    stint: PlayerStint,
    slot_position: Position,
    gmm_bundle: dict[str, Any],
    fit_bundle: dict[str, Any],
) -> dict[str, Any]:
    """Convierte un stint del catálogo al formato de fila usado por ``featurize_rotation``."""
    st = stint.stats
    neutral = fit_bundle["neutral_bench_row"]
    by_decade = gmm_bundle["season_ref"]["by_decade"]
    dec_key = str(stint.decade)
    ref = by_decade.get(dec_key) or next(iter(by_decade.values()))

    x3pm_100 = st.fg3a_100 * st.fg3_pct
    usg_c = float(np.clip(st.usg_pct, 5.0, 45.0))
    ast_pct_c = float(np.clip(st.ast_pct, 0.0, 65.0))
    stl_pct_c = float(np.clip(st.stl_pct, 0.0, 8.0))
    blk_pct_c = float(np.clip(st.blk_pct, 0.0, 15.0))
    r_ts_c = float(np.clip(st.r_ts_pct, -0.25, 0.25))
    per_c = float(np.clip(st.per, 0.0, 36.0))
    ast_to_usg = ast_pct_c / max(usg_c, 5.0)
    raw_map = {
        "usg_percent": usg_c,
        "ast_percent": ast_pct_c,
        "ast_to_usg": ast_to_usg,
        "r_3par": st.r_3par,
        "x3p_per_100_poss": x3pm_100,
        "f_tr": st.f_tr,
        "orb_percent": st.orb_pct,
        "drb_percent": st.drb_pct,
        "stl_percent": stl_pct_c,
        "blk_percent": blk_pct_c,
        "tov_percent": st.tov_pct,
        "r_ts_pct": r_ts_c,
        "pts_per_100_poss": st.pts_100,
        "ast_per_100_poss": st.ast_100,
        "trb_per_100_poss": st.trb_100,
        "stl_per_100_poss": st.stl_100,
        "blk_per_100_poss": st.blk_100,
        "per": per_c,
    }

    row: dict[str, Any] = {
        "pos": slot_position,
        "mp": 1.0,
        "r_ts_pct": r_ts_c,
        "r_3par": st.r_3par,
        "x3p_percent": st.fg3_pct,
        "usg_percent": usg_c,
        "tov_percent": st.tov_pct,
        "f_tr": st.f_tr,
        "pf_per_100_poss": float(neutral["pf_per_100_poss"]),
        "ast_per_100_poss": st.ast_100,
        "tov_per_100_poss": st.tov_100,
        "stl_percent": stl_pct_c,
        "blk_percent": blk_pct_c,
        "orb_percent": st.orb_pct,
        "drb_percent": st.drb_pct,
    }

    for col in ALL_Z_RAW_COLS:
        mean_v = float(ref[col]["mean"])
        std_v = float(ref[col]["std"]) or 1.0
        row[f"z_{col}"] = float(np.clip((raw_map[col] - mean_v) / std_v, -3.5, 3.5))

    probs = stint.archetype_probs or {}
    uniform = 1.0 / len(ARCHETYPE_ORDER)
    for name in ARCHETYPE_ORDER:
        row[f"arch_{name}"] = float(probs.get(name, uniform))

    # Suavizado bayesiano para muestras muy pequeñas (< 600 min totales)
    if stint.total_mp < 600:
        rel = min(1.0, max(0.0, float(stint.total_mp) / 600.0))
        for key, val in list(row.items()):
            if isinstance(val, (int, float)) and key != "mp" and key in neutral:
                target_neutral = float(neutral[key])
                if key in ("z_per", "z_pts_per_100_poss"):
                    target_neutral -= 0.5
                row[key] = rel * float(val) + (1.0 - rel) * target_neutral

    return row


def _spacing_adjustment(starters: list[PlayerStint], empty_slots: int) -> tuple[float, float]:
    """Cuenta tiradores reales (con margen para huecos vacíos en draft parcial)."""
    shooters_eq = 0.0
    for stint in starters:
        st = stint.stats
        if st.r_3par >= 0.75 and st.fg3_pct >= 0.340:
            shooters_eq += 1.0
        elif st.r_3par >= 0.55 and st.fg3_pct >= 0.325:
            shooters_eq += 0.5

    effective_shooters = shooters_eq + 0.5 * empty_slots
    if effective_shooters < 0.75:
        adj = -10.5
    elif effective_shooters < 1.75:
        adj = -4.5
    elif effective_shooters < 2.5:
        adj = -0.5
    elif effective_shooters < 3.5:
        adj = 0.8
    else:
        adj = 1.5
    return adj, round(shooters_eq, 1)


def _grade_from_score(score: float) -> str:
    if score >= 85:
        return "S"
    if score >= 72:
        return "A"
    if score >= 58:
        return "B"
    if score >= 42:
        return "C"
    return "D"


def _build_traits(
    starters: list[PlayerStint],
    is_full: bool,
    shooters_eq: float,
    eff_usg: float,
    max_ast_pct: float,
    max_blk_pct: float,
    perim_stl_avg: float,
    total_reb: float,
    arch_entropy: float,
) -> tuple[list[TraitNote], list[TraitNote]]:
    virtues: list[TraitNote] = []
    weaknesses: list[TraitNote] = []

    if shooters_eq >= 3.0:
        virtues.append(
            TraitNote(
                key="elite_spacing",
                title_es="Espaciado de élite",
                title_en="Elite Floor Spacing",
                detail_es=f"{shooters_eq:.1f} amenazas exteriores reales abren la pista.",
                detail_en=f"{shooters_eq:.1f} reliable perimeter shooters stretch the floor.",
            )
        )
    elif (is_full and shooters_eq < 1.75) or (not is_full and len(starters) >= 3 and shooters_eq < 1.0):
        weaknesses.append(
            TraitNote(
                key="clogged_paint",
                title_es="Falta de tiro exterior",
                title_en="Clogged Paint & Low Spacing",
                detail_es="Pocas amenazas triples permiten que las defensas se cierren.",
                detail_en="Too few outside shooters let defenses pack the paint.",
            )
        )

    if eff_usg > 136.0:
        weaknesses.append(
            TraitNote(
                key="usage_overload",
                title_es="Demasiados balones",
                title_en="Ball-Dominant Overload",
                detail_es=f"El uso proyectado ({eff_usg:.0f}%) genera fricción entre estrellas.",
                detail_en=f"Projected usage ({eff_usg:.0f}%) creates touches friction.",
            )
        )
    elif is_full and 92.0 <= eff_usg <= 128.0:
        virtues.append(
            TraitNote(
                key="balanced_ball_sharing",
                title_es="Jerarquía natural",
                title_en="Natural Usage Hierarchy",
                detail_es="El reparto de posesiones evita choques de protagonismo.",
                detail_en="Clean usage distribution lets stars and role players thrive.",
            )
        )

    if max_ast_pct >= 28.0:
        virtues.append(
            TraitNote(
                key="elite_playmaking",
                title_es="Dirección de élite",
                title_en="Elite Playmaking Engine",
                detail_es="Cuenta con un generador capaz de organizar todo el ataque.",
                detail_en="Features a primary creator to orchestrate half-court offense.",
            )
        )
    elif is_full and max_ast_pct < 16.0:
        weaknesses.append(
            TraitNote(
                key="no_primary_creator",
                title_es="Sin generador principal",
                title_en="No Primary Playmaker",
                detail_es="Ningún titular supera el 16% de asistencias en cancha.",
                detail_en="No starter exceeds a 16% assist rate to organize the offense.",
            )
        )

    if perim_stl_avg >= 2.0:
        virtues.append(
            TraitNote(
                key="lockdown_perimeter",
                title_es="Presión en el perímetro",
                title_en="Lockdown Perimeter",
                detail_es="Alta capacidad de robo e interrupción en las líneas de pase.",
                detail_en="High steal rate disrupts passing lanes and ball handlers.",
            )
        )
    elif is_full and perim_stl_avg < 1.35:
        weaknesses.append(
            TraitNote(
                key="perimeter_vulnerability",
                title_es="Perímetro vulnerable",
                title_en="Soft Perimeter Defense",
                detail_es="Poca presión al balón frente a ataques exteriores rápidos.",
                detail_en="Limited point-of-attack pressure against elite shooting guards.",
            )
        )

    if max_blk_pct >= 3.8:
        virtues.append(
            TraitNote(
                key="rim_fortress",
                title_es="Muralla en la pintura",
                title_en="Paint Fortress",
                detail_es="Intimidación constante cerca del aro para frenar penetraciones.",
                detail_en="Anchor rim protection deters drives and cleans up mistakes.",
            )
        )
    elif is_full and max_blk_pct < 2.2:
        weaknesses.append(
            TraitNote(
                key="no_rim_protector",
                title_es="Sin protector del aro",
                title_en="Missing Rim Protector",
                detail_es="Falta intimidación interior cuando superan la primera línea.",
                detail_en="Little interior shot-blocking when perimeter defenders get beat.",
            )
        )

    if is_full and total_reb >= 36.0:
        virtues.append(
            TraitNote(
                key="glass_dominance",
                title_es="Dominio del rebote",
                title_en="Glass Dominance",
                detail_es="Control físico de ambos tableros para limitar segundas opciones.",
                detail_en="Physical board control limits second-chance opportunities.",
            )
        )

    if is_full and arch_entropy >= 1.48 and not weaknesses:
        virtues.append(
            TraitNote(
                key="archetype_synergy",
                title_es="Sinergia de arquetipos",
                title_en="Complementary Roles",
                detail_es="Mezcla variada de perfiles complementarios en ambos lados.",
                detail_en="Diverse blend of complementary styles across all five spots.",
            )
        )

    return virtues, weaknesses


def evaluate_lineup(lineup: dict[Position, PlayerStint]) -> LineupEvaluation:
    """Evalúa química, Net Rating proyectado y desglose ML para quintetos parciales o completos."""
    if not lineup:
        raise ValueError("El quinteto no puede estar vacío.")

    gmm_bundle, fit_bundle = load_ml_bundles()
    expert_model = fit_bundle["expert_model"]
    talent_model = fit_bundle["talent_baseline"]
    base_cols: list[str] = fit_bundle["base_cols"]
    all_cols: list[str] = fit_bundle["all_cols"]
    neutral = fit_bundle["neutral_bench_row"]
    league_mean: dict[str, float] = fit_bundle["league_mean_features"]

    starter_rows: list[dict[str, Any]] = []
    chosen_stints: list[PlayerStint] = []
    for pos in ALL_POSITIONS:
        if pos in lineup:
            stint = lineup[pos]
            chosen_stints.append(stint)
            starter_rows.append(stint_to_feature_row(stint, pos, gmm_bundle, fit_bundle))
        else:
            bench_fill = dict(neutral)
            bench_fill["pos"] = pos
            starter_rows.append(bench_fill)

    starters_df = pd.DataFrame(starter_rows)
    comb_df, weights = build_starter_plus_bench_df(starters_df, neutral, starter_share=STARTER_SHARE)
    feats = featurize_rotation(comb_df, weights=weights)
    x_full = pd.DataFrame([feats])

    ml_expert_nr = float(expert_model.predict(x_full[all_cols])[0])
    ml_talent_nr = float(talent_model.predict(x_full[base_cols])[0])

    k = len(chosen_stints)
    empty_slots = 5 - k
    is_full = k == 5

    # Guardrails estructurales fuera de distribución
    eff_usg = sum(s.stats.usg_pct for s in chosen_stints) + empty_slots * 18.0
    usage_penalty = 0.0
    if eff_usg > 128.0:
        usage_penalty = -min(7.5, 0.030 * ((eff_usg - 128.0) ** 1.45))

    spacing_adj, shooters_eq = _spacing_adjustment(chosen_stints, empty_slots)

    max_ast_pct = max((s.stats.ast_pct for s in chosen_stints), default=0.0)
    playmaking_penalty = -2.2 if (is_full and max_ast_pct < 16.0) else 0.0

    max_blk_pct = max((s.stats.blk_pct for s in chosen_stints), default=0.0)
    rim_penalty = -2.0 if (is_full and max_blk_pct < 2.2) else 0.0

    structural_adj = usage_penalty + spacing_adj + playmaking_penalty + rim_penalty
    raw_nr = ml_expert_nr + structural_adj
    if raw_nr > 14.0:
        projected_nr = 14.0 + 0.55 * (raw_nr - 14.0)
    else:
        projected_nr = max(-12.0, raw_nr)

    # Desglose explicable por ablación sobre el modelo ML experto
    structural_by_pillar = {
        "spacing": spacing_adj,
        "ball_sharing": usage_penalty,
        "playmaking": playmaking_penalty,
        "perimeter_defense": 0.0,
        "rim_protection": rim_penalty,
        "rebounding": 0.0,
        "role_balance": 0.0,
    }
    pillars: list[PillarBreakdown] = []
    for cfg in PILLAR_CONFIG:
        x_abl = x_full.copy()
        for col in cfg["cols"]:
            x_abl[col] = float(league_mean[col])
        abl_pred = float(expert_model.predict(x_abl[all_cols])[0])
        delta_nr = (ml_expert_nr - abl_pred) + structural_by_pillar[cfg["key"]]
        score = float(np.clip(58.0 + 13.0 * delta_nr, 8.0, 99.0))
        pillars.append(
            PillarBreakdown(
                key=cfg["key"],
                label_es=cfg["label_es"],
                label_en=cfg["label_en"],
                delta_nr=round(delta_nr, 2),
                score=round(score, 1),
            )
        )

    ml_fit_delta = ml_expert_nr - ml_talent_nr
    raw_chem = (
        64.0
        + 4.5 * ml_fit_delta
        + 5.0 * structural_adj
        + 6.0 * (feats["arch_entropy"] - 1.35)
    )
    chemistry_score = round(float(np.clip(raw_chem, 5.0, 99.0)), 1)

    perim_stints = [lineup[p] for p in ("PG", "SG", "SF") if p in lineup]
    perim_stl_avg = (
        sum(s.stats.stl_pct for s in perim_stints) / len(perim_stints)
        if perim_stints
        else 1.5
    )
    total_reb = sum(s.stats.reb for s in chosen_stints)

    virtues, weaknesses = _build_traits(
        starters=chosen_stints,
        is_full=is_full,
        shooters_eq=shooters_eq,
        eff_usg=eff_usg,
        max_ast_pct=max_ast_pct,
        max_blk_pct=max_blk_pct,
        perim_stl_avg=perim_stl_avg,
        total_reb=total_reb,
        arch_entropy=feats["arch_entropy"],
    )

    return LineupEvaluation(
        filled_slots=k,
        is_complete=is_full,
        chemistry_score=chemistry_score,
        chemistry_grade=_grade_from_score(chemistry_score),
        projected_nr=round(projected_nr, 2),
        ml_expert_nr=round(ml_expert_nr, 2),
        ml_talent_nr=round(ml_talent_nr, 2),
        ml_fit_delta=round(ml_fit_delta, 2),
        structural_adjustment=round(structural_adj, 2),
        total_usage=round(eff_usg, 1),
        effective_shooters=shooters_eq,
        pillars=pillars,
        virtues=virtues,
        weaknesses=weaknesses,
    )
