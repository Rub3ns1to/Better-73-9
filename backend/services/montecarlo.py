"""Simulador Montecarlo para temporada regular (82 partidos) y Finales (BO7)."""

from __future__ import annotations

import secrets
from typing import Literal

import numpy as np

from backend.schemas import (
    BossInfo,
    BossPlayer,
    FinalsBoxscoreLine,
    FinalsGameResult,
    FinalsMvp,
    FinalsSimulateResponse,
    HistogramBin,
    LineupEvaluation,
    MatchupAnalysis,
    PlayerStint,
    Position,
    SeasonSimulateResponse,
)

ALL_POSITIONS: tuple[Position, ...] = ("PG", "SG", "SF", "PF", "C")


def _resolve_seed(seed: int | None) -> int:
    return int(seed) if seed is not None else secrets.randbelow(2_147_483_647) + 1


def simulate_regular_season(
    evaluation: LineupEvaluation,
    boss: BossInfo,
    n_sims: int = 5000,
    seed: int | None = None,
) -> SeasonSimulateResponse:
    """Simula 1 temporada oficial de 82 partidos + distribución Montecarlo de N temporadas."""
    resolved_seed = _resolve_seed(seed)
    rng = np.random.default_rng(resolved_seed)

    user_nr = evaluation.projected_nr
    hca_vec = np.concatenate([np.full(41, 2.5), np.full(41, -2.5)])

    # 1. Temporada oficial jugada
    opp_nr = rng.normal(0.0, 4.8, size=82)
    raw_margins = rng.normal(user_nr - opp_nr + hca_vec, 11.8)
    int_margins = np.rint(raw_margins).astype(int)
    # Desempate de prórroga si cae exactamente en 0
    zero_mask = int_margins == 0
    if zero_mask.any():
        tie_break = np.where(raw_margins[zero_mask] >= 0, 1, -1)
        int_margins[zero_mask] = tie_break

    home_wins = int((int_margins[:41] > 0).sum())
    home_losses = 41 - home_wins
    away_wins = int((int_margins[41:] > 0).sum())
    away_losses = 41 - away_wins
    wins = home_wins + away_wins
    losses = 82 - wins

    base_pts = 109.0 + 0.45 * user_nr
    avg_pts_for = round(float(base_pts + 0.5 * np.mean(int_margins)), 1)
    avg_pts_against = round(float(base_pts - 0.5 * np.mean(int_margins)), 1)

    target_wins_for_hca = boss.record.wins + 1
    home_court_advantage = wins >= target_wins_for_hca

    # 2. Simulación Montecarlo vectorizada (n_sims × 82)
    mc_opps = rng.normal(0.0, 4.8, size=(n_sims, 82))
    mc_margins = rng.normal(user_nr - mc_opps + hca_vec, 11.8)
    mc_wins = (mc_margins > 0).sum(axis=1)

    unique_w, counts = np.unique(mc_wins, return_counts=True)
    histogram = [HistogramBin(wins=int(w), count=int(c)) for w, c in zip(unique_w, counts)]

    return SeasonSimulateResponse(
        seed=resolved_seed,
        boss_id=boss.id,
        boss_record_wins=boss.record.wins,
        target_wins_for_hca=target_wins_for_hca,
        projected_nr=evaluation.projected_nr,
        wins=wins,
        losses=losses,
        win_pct=round(wins / 82.0, 3),
        home_wins=home_wins,
        home_losses=home_losses,
        away_wins=away_wins,
        away_losses=away_losses,
        avg_pts_for=avg_pts_for,
        avg_pts_against=avg_pts_against,
        home_court_advantage=home_court_advantage,
        beat_73_9=(wins >= 74),
        n_simulations=n_sims,
        expected_wins=round(float(np.mean(mc_wins)), 1),
        wins_std=round(float(np.std(mc_wins)), 2),
        p_beat_boss_record=round(float(np.mean(mc_wins >= target_wins_for_hca)), 4),
        p_70_plus=round(float(np.mean(mc_wins >= 70)), 4),
        p10=int(np.percentile(mc_wins, 10)),
        p50=int(np.percentile(mc_wins, 50)),
        p90=int(np.percentile(mc_wins, 90)),
        histogram=histogram,
    )


def _simulate_game_boxscore(
    rng: np.random.Generator,
    team_score: int,
    players_meta: list[dict[str, object]],
) -> list[FinalsBoxscoreLine]:
    """Reparte puntos, rebotes y asistencias individuales coherentes con el marcador."""
    raw_pts = np.array([float(p["base_pts"]) for p in players_meta], dtype=float)
    noisy_pts = raw_pts * rng.normal(1.0, 0.18, size=len(players_meta)).clip(0.55, 1.55)
    starter_pts_target = max(62.0, team_score * 0.75)
    scaled_pts = np.rint(noisy_pts * (starter_pts_target / max(float(noisy_pts.sum()), 1.0))).astype(int)
    scaled_pts = np.clip(scaled_pts, 4, max(45, team_score - 20))

    lines: list[FinalsBoxscoreLine] = []
    for idx, meta in enumerate(players_meta):
        reb = int(max(0, round(float(meta["base_reb"]) * float(rng.normal(1.0, 0.25)))))
        ast = int(max(0, round(float(meta["base_ast"]) * float(rng.normal(1.0, 0.25)))))
        lines.append(
            FinalsBoxscoreLine(
                player_id=str(meta["player_id"]),
                name=str(meta["name"]),
                position=str(meta["position"]),
                pts=int(scaled_pts[idx]),
                reb=reb,
                ast=ast,
            )
        )
    return lines


def _build_series_averages(
    games: list[FinalsGameResult],
    side: Literal["user", "boss"],
) -> list[FinalsBoxscoreLine]:
    acc: dict[str, dict[str, object]] = {}
    n_games = len(games) or 1
    for g in games:
        rows = g.user_boxscore if side == "user" else g.boss_boxscore
        for row in rows:
            entry = acc.setdefault(
                row.player_id,
                {"player_id": row.player_id, "name": row.name, "position": row.position, "pts": 0, "reb": 0, "ast": 0},
            )
            entry["pts"] = int(entry["pts"]) + row.pts
            entry["reb"] = int(entry["reb"]) + row.reb
            entry["ast"] = int(entry["ast"]) + row.ast

    out: list[FinalsBoxscoreLine] = []
    for data in acc.values():
        out.append(
            FinalsBoxscoreLine(
                player_id=str(data["player_id"]),
                name=str(data["name"]),
                position=str(data["position"]),
                pts=round(int(data["pts"]) / n_games, 1),
                reb=round(int(data["reb"]) / n_games, 1),
                ast=round(int(data["ast"]) / n_games, 1),
            )
        )
    return out


def _game_summary(
    game_num: int,
    winner: Literal["user", "boss"],
    user_score: int,
    boss_score: int,
    ot_periods: int,
    ser_u: int,
    ser_b: int,
    top_user: FinalsBoxscoreLine,
    top_boss: FinalsBoxscoreLine,
    boss: BossInfo,
) -> tuple[str, str]:
    ot_es = f" tras {ot_periods} prórroga{'s' if ot_periods > 1 else ''}" if ot_periods > 0 else ""
    ot_en = f" in {ot_periods}OT" if ot_periods > 0 else ""

    if ser_u == 4:
        es = (
            f"¡Campeones en el Partido {game_num}{ot_es}! {top_user.name} ({top_user.pts} pts) "
            f"sella el {user_score}-{boss_score} y tumba a {boss.name}."
        )
        en = (
            f"Champions in Game {game_num}{ot_en}! {top_user.name} ({top_user.pts} pts) "
            f"seals the {user_score}-{boss_score} upset over {boss.name}."
        )
    elif ser_b == 4:
        es = (
            f"Dinastía intacta en el Partido {game_num}{ot_es}: {top_boss.name} ({top_boss.pts} pts) "
            f"lidera el {boss_score}-{user_score} definitivo para {boss.name}."
        )
        en = (
            f"Dynasty preserved in Game {game_num}{ot_en}: {top_boss.name} ({top_boss.pts} pts) "
            f"powers {boss.name} to a clinching {boss_score}-{user_score} win."
        )
    elif winner == "user":
        es = (
            f"Partido {game_num} para tu quinteto ({user_score}-{boss_score}{ot_es}) "
            f"con {top_user.name} brillando con {top_user.pts} pts (serie {ser_u}-{ser_b})."
        )
        en = (
            f"Game {game_num} goes to your squad ({user_score}-{boss_score}{ot_en}) "
            f"behind {top_user.name}'s {top_user.pts} pts (series {ser_u}-{ser_b})."
        )
    else:
        es = (
            f"{boss.name} golpea en el Partido {game_num} ({boss_score}-{user_score}{ot_es}) "
            f"con {top_boss.pts} pts de {top_boss.name} (serie {ser_u}-{ser_b})."
        )
        en = (
            f"{boss.name} takes Game {game_num} ({boss_score}-{user_score}{ot_en}) "
            f"behind {top_boss.name}'s {top_boss.pts} pts (series {ser_u}-{ser_b})."
        )
    return es, en


def simulate_finals_series(
    lineup: dict[Position, PlayerStint],
    evaluation: LineupEvaluation,
    matchup: MatchupAnalysis,
    boss: BossInfo,
    user_has_home_court: bool,
    n_sims: int = 10000,
    seed: int | None = None,
) -> FinalsSimulateResponse:
    """Simula las Finales al mejor de 7 (2-2-1-1-1) más probabilidades previas de Las Vegas."""
    resolved_seed = _resolve_seed(seed)
    rng = np.random.default_rng(resolved_seed)

    effective_edge = matchup.effective_nr - boss.team_stats.n_rtg
    home_is_user = (
        [True, True, False, False, True, False, True]
        if user_has_home_court
        else [False, False, True, True, False, True, False]
    )
    hca_schedule = np.array([2.8 if u_home else -2.8 for u_home in home_is_user], dtype=float)

    # 1. Previa Las Vegas (n_sims series vectorizadas de hasta 7 partidos)
    mc_margins = rng.normal(effective_edge + hca_schedule, 11.5, size=(n_sims, 7))
    mc_user_wins_game = mc_margins > 0

    user_series_wins = 0
    total_games_played = 0
    outcome_counts: dict[str, int] = {
        "4-0": 0,
        "4-1": 0,
        "4-2": 0,
        "4-3": 0,
        "3-4": 0,
        "2-4": 0,
        "1-4": 0,
        "0-4": 0,
    }
    for row in mc_user_wins_game:
        u_w = 0
        b_w = 0
        for g_win in row:
            if g_win:
                u_w += 1
            else:
                b_w += 1
            if u_w == 4 or b_w == 4:
                break
        total_games_played += u_w + b_w
        if u_w == 4:
            user_series_wins += 1
        outcome_counts[f"{u_w}-{b_w}"] += 1

    outcome_probs = {k: round(v / n_sims, 4) for k, v in outcome_counts.items()}

    # 2. Serie oficial partido a partido
    user_meta = [
        {
            "player_id": lineup[pos].id,
            "name": lineup[pos].name,
            "position": pos,
            "base_pts": lineup[pos].stats.pts,
            "base_reb": lineup[pos].stats.reb,
            "base_ast": lineup[pos].stats.ast,
        }
        for pos in ALL_POSITIONS
    ]
    boss_meta = [
        {
            "player_id": bp.player_id,
            "name": bp.name,
            "position": bp.slot_position,
            "base_pts": bp.pts,
            "base_reb": bp.reb,
            "base_ast": bp.ast,
        }
        for bp in boss.starters
    ]

    pace_base = (boss.team_stats.pace + 98.5) / 2.0
    user_avg_base = 110.0 + 0.35 * (matchup.effective_nr - 5.0) + 0.25 * (pace_base - 98.0)
    boss_avg_base = 110.0 + 0.35 * (boss.team_stats.n_rtg - 5.0) + 0.25 * (pace_base - 98.0)
    mid_base = (user_avg_base + boss_avg_base) / 2.0

    games: list[FinalsGameResult] = []
    ser_u = 0
    ser_b = 0

    for g_idx in range(7):
        if ser_u == 4 or ser_b == 4:
            break
        game_num = g_idx + 1
        u_home = home_is_user[g_idx]
        game_hca = 2.8 if u_home else -2.8

        margin = float(rng.normal(effective_edge + game_hca, 11.5))
        total_pts = float(rng.normal(2.0 * mid_base, 11.0))
        reg_u = int(round((total_pts + margin) / 2.0))
        reg_b = int(round((total_pts - margin) / 2.0))

        ot_periods = 0
        while reg_u == reg_b:
            ot_periods += 1
            ot_margin = float(rng.normal((effective_edge + game_hca) * 0.12, 3.8))
            ot_tot = float(rng.normal(20.0, 3.5))
            d_u = max(4, int(round((ot_tot + ot_margin) / 2.0)))
            d_b = max(4, int(round((ot_tot - ot_margin) / 2.0)))
            if d_u == d_b:
                if ot_margin >= 0:
                    d_u += 1
                else:
                    d_b += 1
            reg_u += d_u
            reg_b += d_b

        winner: Literal["user", "boss"] = "user" if reg_u > reg_b else "boss"
        if winner == "user":
            ser_u += 1
        else:
            ser_b += 1

        u_box = _simulate_game_boxscore(rng, reg_u, user_meta)
        b_box = _simulate_game_boxscore(rng, reg_b, boss_meta)
        top_u = max(u_box, key=lambda x: (x.pts, x.ast, x.reb))
        top_b = max(b_box, key=lambda x: (x.pts, x.ast, x.reb))

        sum_es, sum_en = _game_summary(
            game_num=game_num,
            winner=winner,
            user_score=reg_u,
            boss_score=reg_b,
            ot_periods=ot_periods,
            ser_u=ser_u,
            ser_b=ser_b,
            top_user=top_u,
            top_boss=top_b,
            boss=boss,
        )

        games.append(
            FinalsGameResult(
                game_number=game_num,
                home_team="user" if u_home else "boss",
                user_score=reg_u,
                boss_score=reg_b,
                winner=winner,
                ot_periods=ot_periods,
                series_user_wins=ser_u,
                series_boss_wins=ser_b,
                top_user_player=f"{top_u.name} ({top_u.pts} PTS)",
                top_boss_player=f"{top_b.name} ({top_b.pts} PTS)",
                user_boxscore=u_box,
                boss_boxscore=b_box,
                summary_es=sum_es,
                summary_en=sum_en,
            )
        )

    series_winner: Literal["user", "boss"] = "user" if ser_u == 4 else "boss"
    series_user_box = _build_series_averages(games, "user")
    series_boss_box = _build_series_averages(games, "boss")

    winning_pool = series_user_box if series_winner == "user" else series_boss_box
    mvp_row = max(
        winning_pool,
        key=lambda r: float(r.pts) + 0.7 * float(r.reb) + 1.0 * float(r.ast),
    )
    mvp = FinalsMvp(
        player_id=mvp_row.player_id,
        name=mvp_row.name,
        team="user" if series_winner == "user" else "boss",
        ppg=float(mvp_row.pts),
        rpg=float(mvp_row.reb),
        apg=float(mvp_row.ast),
    )

    unlocked_boss_id: str | None = None
    if boss.id == "gsw-2016" and series_winner == "user":
        unlocked_boss_id = "gsw-2017"

    return FinalsSimulateResponse(
        seed=resolved_seed,
        boss_id=boss.id,
        boss_name=f"{boss.name} {boss.season_label}",
        user_has_home_court=user_has_home_court,
        user_effective_nr=matchup.effective_nr,
        boss_nr=boss.team_stats.n_rtg,
        user_series_win_prob=round(user_series_wins / n_sims, 4),
        expected_series_length=round(total_games_played / n_sims, 2),
        outcome_probs=outcome_probs,
        winner=series_winner,
        user_wins=ser_u,
        boss_wins=ser_b,
        mvp=mvp,
        unlocked_boss_id=unlocked_boss_id,
        games=games,
        series_user_boxscore=series_user_box,
        series_boss_boxscore=series_boss_box,
    )
