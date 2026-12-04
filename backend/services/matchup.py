"""Motor modular de matchup táctico frente a cualquier equipo jefe de bosses.json."""

from __future__ import annotations

import numpy as np

from backend.schemas import (
    BossInfo,
    LineupEvaluation,
    MatchupAnalysis,
    MatchupFactor,
    PlayerStint,
    Position,
)

THREAT_LABELS: dict[str, tuple[str, str]] = {
    "perimeter_shooting": ("Contención del triple rival", "Three-Point Containment"),
    "switching_defense": ("Ataque ante defensa de cambios", "Attacking Switch Defense"),
    "transition": ("Balance defensivo y pérdidas", "Transition & Ball Security"),
    "iso_gravity": ("Duelos 1 contra 1 élite", "Star Isolation Matchups"),
    "small_ball_size": ("Castigo interior y rebote", "Size & Paint Advantage"),
}


def _pillar_delta(evaluation: LineupEvaluation, key: str) -> float:
    for pillar in evaluation.pillars:
        if pillar.key == key:
            return pillar.delta_nr
    return 0.0


def evaluate_matchup(
    evaluation: LineupEvaluation,
    lineup: dict[Position, PlayerStint],
    boss: BossInfo,
) -> MatchupAnalysis:
    """Cruza las fortalezas y carencias del quinteto con las amenazas del jefe."""
    perim = [lineup[p] for p in ("PG", "SG", "SF") if p in lineup]
    bigs = [lineup[p] for p in ("PF", "C") if p in lineup]
    all_starters = list(lineup.values())

    avg_perim_stl = float(np.mean([s.stats.stl_pct for s in perim])) if perim else 1.5
    avg_perim_dbpm = float(np.mean([s.stats.dbpm for s in perim])) if perim else 0.0
    perim_def_z = float(
        np.clip((avg_perim_stl - 2.05) / 0.55 + (avg_perim_dbpm - 0.35) / 1.15, -2.2, 2.2)
    )

    ball_move_z = float(
        np.clip(
            (_pillar_delta(evaluation, "playmaking") + 0.8 * _pillar_delta(evaluation, "spacing")) / 2.2,
            -2.2,
            2.2,
        )
    )

    avg_tov_pct = float(np.mean([s.stats.tov_pct for s in all_starters])) if all_starters else 13.0
    avg_drb_pct = float(np.mean([s.stats.drb_pct for s in all_starters])) if all_starters else 15.0
    transition_ctrl_z = float(
        np.clip((12.4 - avg_tov_pct) / 2.2 + (avg_drb_pct - 16.5) / 4.5, -2.2, 2.2)
    )

    max_blk_pct = max((s.stats.blk_pct for s in all_starters), default=2.0)
    rim_z = float(np.clip((max_blk_pct - 3.0) / 1.5, -2.2, 2.2))
    two_way_stop_z = float(np.clip(0.55 * perim_def_z + 0.45 * rim_z, -2.2, 2.2))

    avg_big_trb100 = float(np.mean([s.stats.trb_100 for s in bigs])) if bigs else 12.0
    avg_big_orb = float(np.mean([s.stats.orb_pct for s in bigs])) if bigs else 8.0
    avg_big_blk = float(np.mean([s.stats.blk_pct for s in bigs])) if bigs else 2.5
    size_glass_z = float(
        np.clip(
            (avg_big_trb100 - 15.5) / 3.2 + (avg_big_orb - 9.0) / 3.2 + (avg_big_blk - 3.0) / 1.8,
            -2.2,
            2.2,
        )
    )

    counter_map = {
        "perimeter_shooting": perim_def_z,
        "switching_defense": ball_move_z,
        "transition": transition_ctrl_z,
        "iso_gravity": two_way_stop_z,
        "small_ball_size": size_glass_z,
    }

    factors: list[MatchupFactor] = []
    raw_total_delta = 0.0
    for threat_key, weight in boss.threats.items():
        counter_z = counter_map.get(threat_key, 0.0)
        # Peso positivo = amenaza del jefe (nos perjudica si counter_z < 0, nos ayuda si > 0).
        # Peso negativo (ej. small_ball_size: -0.10) = debilidad explotable del jefe por tamaño.
        if weight < 0:
            delta_nr = abs(weight) * 3.0 * counter_z
        else:
            delta_nr = weight * 1.35 * counter_z

        delta_nr = float(np.clip(delta_nr, -1.8, 1.8))
        raw_total_delta += delta_nr

        if delta_nr >= 0.25:
            status = "advantage"
        elif delta_nr <= -0.25:
            status = "danger"
        else:
            status = "neutral"

        lbl_es, lbl_en = THREAT_LABELS.get(
            threat_key,
            (threat_key.replace("_", " ").title(), threat_key.replace("_", " ").title()),
        )
        factors.append(
            MatchupFactor(
                threat_key=threat_key,
                delta_nr=round(delta_nr, 2),
                label_es=lbl_es,
                label_en=lbl_en,
                status=status,
            )
        )

    matchup_nr_delta = round(float(np.clip(raw_total_delta, -3.0, 3.0)), 2)
    effective_nr = round(evaluation.projected_nr + matchup_nr_delta, 2)

    boss_nick_es = boss.narrative["es"].nickname if "es" in boss.narrative else boss.name
    boss_nick_en = boss.narrative["en"].nickname if "en" in boss.narrative else boss.name

    if matchup_nr_delta >= 0.6:
        summary_es = f"Encaje táctico favorable (+{matchup_nr_delta:.2f} NR) para incomodar a {boss_nick_es}."
        summary_en = f"Favorable tactical matchup (+{matchup_nr_delta:.2f} NR) against {boss_nick_en}."
    elif matchup_nr_delta <= -0.6:
        summary_es = f"El estilo de {boss_nick_es} castiga nuestras grietas ({matchup_nr_delta:.2f} NR)."
        summary_en = f"{boss_nick_en}'s style exploits lineup vulnerabilities ({matchup_nr_delta:.2f} NR)."
    else:
        summary_es = f"Pulso táctico equilibrado ({matchup_nr_delta:+.2f} NR) frente a {boss_nick_es}."
        summary_en = f"Even tactical chess match ({matchup_nr_delta:+.2f} NR) against {boss_nick_en}."

    return MatchupAnalysis(
        boss_id=boss.id,
        boss_name=f"{boss.name} {boss.season_label}",
        matchup_nr_delta=matchup_nr_delta,
        effective_nr=effective_nr,
        factors=factors,
        summary_es=summary_es,
        summary_en=summary_en,
    )
