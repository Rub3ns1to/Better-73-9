"""Pipeline de datos históricos NBA (1980–hoy) a partir de los CSV de Kaggle.

Genera en ``data/processed/``:
- ``league_averages.json``: promedios de liga por temporada (1980..2027).
- ``team_seasons.csv.gz``: temporadas completas de equipo (1980..2026) para entrenar el modelo de encaje en Fase 2.
- ``player_seasons.csv.gz``: registros limpios jugador-temporada-equipo (1980..2027) para Fase 2.
- ``players_decades.json``: stints agregados ``jugador × franquicia × década`` listos para el draft.
- ``franchises.json``: las 30 franquicias enriquecidas con décadas disponibles y conteo por pool.
- ``bosses.json``: equipos jefe con sus estadísticas reales de equipo y titulares.
- ``dataset_summary.json``: resumen de auditoría y cobertura del dataset.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RAW_DIR = BASE_DIR / "data" / "raw"
DEFAULT_PROCESSED_DIR = BASE_DIR / "data" / "processed"
FRANCHISES_CONFIG_PATH = BASE_DIR / "backend" / "data" / "franchises_config.json"
BOSSES_CONFIG_PATH = BASE_DIR / "backend" / "data" / "bosses_config.json"

VALID_POSITIONS = ("PG", "SG", "SF", "PF", "C")
MIN_SEASON = 1980
MIN_TEAM_COMPLETED_GAMES = 45

PPG_COLS = [
    "player_id",
    "season",
    "team",
    "mp_per_game",
    "fg_per_game",
    "fga_per_game",
    "fg_percent",
    "x3p_per_game",
    "x3pa_per_game",
    "x3p_percent",
    "x2p_per_game",
    "x2pa_per_game",
    "x2p_percent",
    "e_fg_percent",
    "ft_per_game",
    "fta_per_game",
    "ft_percent",
    "orb_per_game",
    "drb_per_game",
    "trb_per_game",
    "ast_per_game",
    "stl_per_game",
    "blk_per_game",
    "tov_per_game",
    "pf_per_game",
    "pts_per_game",
]

P100_COLS = [
    "player_id",
    "season",
    "team",
    "fg_per_100_poss",
    "fga_per_100_poss",
    "x3p_per_100_poss",
    "x3pa_per_100_poss",
    "orb_per_100_poss",
    "drb_per_100_poss",
    "trb_per_100_poss",
    "ast_per_100_poss",
    "stl_per_100_poss",
    "blk_per_100_poss",
    "tov_per_100_poss",
    "pf_per_100_poss",
    "pts_per_100_poss",
    "o_rtg",
    "d_rtg",
]


def _safe_float(value: Any, default: float = 0.0, decimals: int | None = None) -> float:
    """Convierte a float finito evitando NaN/Inf."""
    if value is None:
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return round(num, decimals) if decimals is not None else num


def _weighted_avg(
    values: pd.Series,
    weights: pd.Series,
    decimals: int | None = None,
    default: float = 0.0,
) -> float:
    """Media ponderada segura que ignora NaNs."""
    v = pd.to_numeric(values, errors="coerce")
    w = pd.to_numeric(weights, errors="coerce")
    mask = v.notna() & w.notna() & (w > 0)
    if not mask.any():
        return default
    total_w = float(w[mask].sum())
    if total_w <= 0 or not math.isfinite(total_w):
        return default
    res = float((v[mask] * w[mask]).sum() / total_w)
    if not math.isfinite(res):
        return default
    return round(res, decimals) if decimals is not None else res


def _weighted_sum(values: pd.Series, decimals: int = 1) -> float:
    """Suma segura ignorando NaNs."""
    v = pd.to_numeric(values, errors="coerce").dropna()
    if v.empty:
        return 0.0
    total = float(v.sum())
    return round(total, decimals) if math.isfinite(total) else 0.0


def _ratio_pct(
    makes_pg: pd.Series,
    att_pg: pd.Series,
    games: pd.Series,
    decimals: int = 3,
    clamp_unit: bool = True,
) -> float:
    """Calcula un porcentaje de acierto ponderado por intentos totales."""
    m = pd.to_numeric(makes_pg, errors="coerce")
    a = pd.to_numeric(att_pg, errors="coerce")
    g = pd.to_numeric(games, errors="coerce")
    mask = m.notna() & a.notna() & g.notna() & (g > 0) & (a >= 0)
    if not mask.any():
        return 0.0
    total_att = float((a[mask] * g[mask]).sum())
    if total_att <= 0:
        return 0.0
    total_makes = float((m[mask] * g[mask]).sum())
    pct = total_makes / total_att
    if not math.isfinite(pct):
        return 0.0
    if clamp_unit:
        pct = max(0.0, min(1.0, pct))
    return round(pct, decimals)


def _format_season_span(seasons: list[int]) -> str:
    """Formatea rango de temporadas, ej. 1995-96 o 1989-98."""
    first_start = seasons[0] - 1
    last_end_short = str(seasons[-1])[-2:]
    return f"{first_start}-{last_end_short}"


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el CSV requerido: {path}")
    return pd.read_csv(path, na_values=["NA", ""], low_memory=False)


def _load_franchises_config() -> tuple[list[dict[str, Any]], dict[str, str]]:
    configs = json.loads(FRANCHISES_CONFIG_PATH.read_text(encoding="utf-8"))
    abbrev_map: dict[str, str] = {}
    for item in configs:
        fid = item["id"]
        for ab in item["abbrevs"]:
            if ab in abbrev_map:
                raise ValueError(f"Abreviatura duplicada en franchises_config: {ab}")
            abbrev_map[ab] = fid
    return configs, abbrev_map


def _build_league_and_teams(
    tsum_raw: pd.DataFrame,
    abbrev_map: dict[str, str],
) -> tuple[dict[str, dict[str, float]], pd.DataFrame, pd.DataFrame]:
    """Extrae promedios de liga y temporadas de equipo (>=1980 NBA)."""
    tsum = tsum_raw[(tsum_raw["lg"] == "NBA") & (tsum_raw["season"] >= MIN_SEASON)].copy()

    # League Average rows
    la_rows = tsum[tsum["abbreviation"].isna()].sort_values("season")
    league_averages: dict[str, dict[str, float]] = {}
    for _, row in la_rows.iterrows():
        s = int(row["season"])
        league_averages[str(s)] = {
            "lg_pace": _safe_float(row.get("pace"), 95.0, 2),
            "lg_ts_pct": _safe_float(row.get("ts_percent"), 0.54, 4),
            "lg_x3p_ar": _safe_float(row.get("x3p_ar"), 0.20, 4),
            "lg_o_rtg": _safe_float(row.get("o_rtg"), 108.0, 2),
            "lg_efg_pct": _safe_float(row.get("e_fg_percent"), 0.50, 4),
            "lg_tov_pct": _safe_float(row.get("tov_percent"), 13.5, 2),
            "lg_orb_pct": _safe_float(row.get("orb_percent"), 26.0, 2),
            "lg_f_tr": _safe_float(row.get("f_tr"), 0.28, 4),
        }

    # Team rows
    all_teams = tsum[tsum["abbreviation"].notna()].copy()
    all_teams["franchise"] = all_teams["abbreviation"].map(abbrev_map)
    unmapped = all_teams[all_teams["franchise"].isna()]["abbreviation"].unique().tolist()
    if unmapped:
        raise ValueError(f"Abreviaturas sin mapear en Team Summaries.csv: {unmapped}")

    all_teams["decade"] = (all_teams["season"].astype(int) // 10) * 10
    all_teams["games_played"] = pd.to_numeric(all_teams["w"], errors="coerce").fillna(0) + pd.to_numeric(
        all_teams["l"], errors="coerce"
    ).fillna(0)

    completed_teams = all_teams[all_teams["games_played"] >= MIN_TEAM_COMPLETED_GAMES].copy()
    completed_teams = completed_teams.sort_values(["season", "franchise"]).reset_index(drop=True)
    return league_averages, completed_teams, all_teams


def _build_player_seasons(
    raw_dir: Path,
    abbrev_map: dict[str, str],
    league_averages: dict[str, dict[str, float]],
) -> pd.DataFrame:
    """Combina Advanced + Per Game + Per 100 + Season Info + Team Abbrev (>=1980 NBA)."""
    adv = _read_csv(raw_dir / "Advanced.csv")
    ppg = _read_csv(raw_dir / "Player Per Game.csv")
    p100 = _read_csv(raw_dir / "Per 100 Poss.csv")
    tabb = _read_csv(raw_dir / "Team Abbrev.csv")

    def _clean_player_df(df: pd.DataFrame) -> pd.DataFrame:
        out = df[(df["lg"] == "NBA") & (df["season"] >= MIN_SEASON)].copy()
        multi_mask = out["team"].astype(str).str.match(r"^\d+TM$|^TOT$", na=False)
        out = out[~multi_mask].copy()
        out["g"] = pd.to_numeric(out["g"], errors="coerce")
        if "mp" in out.columns:
            out["mp"] = pd.to_numeric(out["mp"], errors="coerce")
            return out[(out["mp"] > 0) & (out["g"] > 0)].copy()
        mp_pg = pd.to_numeric(out["mp_per_game"], errors="coerce")
        return out[(mp_pg > 0) & (out["g"] > 0)].copy()

    adv_c = _clean_player_df(adv)
    ppg_c = _clean_player_df(ppg)[PPG_COLS]
    p100_c = _clean_player_df(p100)[P100_COLS]

    merged = adv_c.merge(
        ppg_c,
        on=["player_id", "season", "team"],
        how="inner",
        validate="one_to_one",
    ).merge(
        p100_c,
        on=["player_id", "season", "team"],
        how="inner",
        validate="one_to_one",
    )

    psi_path = raw_dir / "Player Season Info.csv"
    if psi_path.exists():
        psi = _read_csv(psi_path)
        psi_c = psi[(psi["lg"] == "NBA") & (psi["season"] >= MIN_SEASON)][
            ["player_id", "season", "team", "experience"]
        ].drop_duplicates(["player_id", "season", "team"])
        merged = merged.merge(
            psi_c,
            on=["player_id", "season", "team"],
            how="left",
            validate="one_to_one",
        )
    else:
        merged["experience"] = np.nan

    tabb_c = tabb[(tabb["lg"] == "NBA") & (tabb["season"] >= MIN_SEASON)][
        ["season", "abbreviation", "team"]
    ].rename(columns={"abbreviation": "team", "team": "team_name"}).drop_duplicates(["season", "team"])

    merged = merged.merge(tabb_c, on=["season", "team"], how="left", validate="many_to_one")

    merged["franchise"] = merged["team"].map(abbrev_map)
    unmapped = merged[merged["franchise"].isna()]["team"].unique().tolist()
    if unmapped:
        raise ValueError(f"Abreviaturas de jugador sin mapear: {unmapped}")

    merged["season"] = merged["season"].astype(int)
    merged["decade"] = (merged["season"] // 10) * 10

    la_df = pd.DataFrame.from_dict(league_averages, orient="index")
    la_df.index = la_df.index.astype(int)
    la_df = la_df.reset_index().rename(columns={"index": "season"})[
        ["season", "lg_ts_pct", "lg_x3p_ar", "lg_pace", "lg_o_rtg"]
    ]

    merged = merged.merge(la_df, on="season", how="left", validate="many_to_one")
    merged["r_ts_pct"] = pd.to_numeric(merged["ts_percent"], errors="coerce") - merged["lg_ts_pct"]
    merged["r_3par"] = pd.to_numeric(merged["x3p_ar"], errors="coerce") / merged["lg_x3p_ar"].clip(lower=0.01)

    merged = merged.sort_values(["season", "franchise", "player_id"]).reset_index(drop=True)
    return merged


def _compute_positions(grp: pd.DataFrame) -> list[str]:
    """Devuelve posiciones ordenadas por minutos (>=15% de minutos válidos; siempre >=1)."""
    valid = grp[grp["pos"].isin(VALID_POSITIONS)].copy()
    if valid.empty:
        return ["SF"]
    pos_mp = valid.groupby("pos")["mp"].sum().sort_values(ascending=False)
    total_valid_mp = float(pos_mp.sum())
    if total_valid_mp <= 0:
        return [str(pos_mp.index[0])]
    selected = [str(pos) for pos, mp_val in pos_mp.items() if (float(mp_val) / total_valid_mp) >= 0.15]
    if not selected:
        selected = [str(pos_mp.index[0])]
    return selected


def _aggregate_stints(player_seasons: pd.DataFrame, min_games: int) -> list[dict[str, Any]]:
    """Agrupa temporadas limpias en stints jugador × franquicia × década."""
    stints: list[dict[str, Any]] = []

    grouped = player_seasons.sort_values("season").groupby(["player_id", "franchise", "decade"], sort=False)
    for (player_id, franchise, decade), grp in grouped:
        total_games = int(grp["g"].sum())
        if total_games < min_games:
            continue

        total_mp = float(grp["mp"].sum())
        if total_mp <= 0:
            continue

        seasons_list = sorted({int(s) for s in grp["season"].tolist()})
        name = str(grp["player"].iloc[-1])

        raw_team_names = [str(t) for t in grp["team_name"].dropna().tolist()]
        team_names_then = list(dict.fromkeys(raw_team_names))

        positions = _compute_positions(grp)
        primary_pos = positions[0]

        g_w = grp["g"]
        mp_w = grp["mp"]

        mpg = round(total_mp / total_games, 1)
        pts = _weighted_avg(grp["pts_per_game"], g_w, 1)
        reb = _weighted_avg(grp["trb_per_game"], g_w, 1)
        orb = _weighted_avg(grp["orb_per_game"], g_w, 1)
        drb = _weighted_avg(grp["drb_per_game"], g_w, 1)
        ast = _weighted_avg(grp["ast_per_game"], g_w, 1)
        stl = _weighted_avg(grp["stl_per_game"], g_w, 1)
        blk = _weighted_avg(grp["blk_per_game"], g_w, 1)
        tov = _weighted_avg(grp["tov_per_game"], g_w, 1)
        fg3m = _weighted_avg(grp["x3p_per_game"], g_w, 1)
        fg3a = _weighted_avg(grp["x3pa_per_game"], g_w, 1)
        fga = _weighted_avg(grp["fga_per_game"], g_w, 1)
        fta = _weighted_avg(grp["fta_per_game"], g_w, 1)

        fg_pct = _ratio_pct(grp["fg_per_game"], grp["fga_per_game"], g_w, 3)
        fg3_pct = _ratio_pct(grp["x3p_per_game"], grp["x3pa_per_game"], g_w, 3)
        ft_pct = _ratio_pct(grp["ft_per_game"], grp["fta_per_game"], g_w, 3)

        # eFG% = (FGM + 0.5 * 3PM) / FGA ponderado por intentos
        fg_tot = float((pd.to_numeric(grp["fg_per_game"], errors="coerce").fillna(0) * g_w).sum())
        fg3_tot = float((pd.to_numeric(grp["x3p_per_game"], errors="coerce").fillna(0) * g_w).sum())
        fga_tot = float((pd.to_numeric(grp["fga_per_game"], errors="coerce").fillna(0) * g_w).sum())
        efg_pct = round(max(0.0, min(1.0, (fg_tot + 0.5 * fg3_tot) / fga_tot)), 3) if fga_tot > 0 else 0.0

        bpm = _weighted_avg(grp["bpm"], mp_w, 2)
        reliability = min(1.0, total_mp / 600.0)
        clamped_bpm = max(-12.0, min(14.0, bpm))
        shrunk_bpm = reliability * clamped_bpm + (1.0 - reliability) * (-2.0)
        impact_score = round(
            shrunk_bpm * min(mpg / 28.0, 1.0) + 0.15 * mpg * (0.35 + 0.65 * reliability),
            2,
        )

        stats = {
            "avg_age": _weighted_avg(grp["age"], mp_w, 1),
            "mpg": mpg,
            "pts": pts,
            "reb": reb,
            "orb": orb,
            "drb": drb,
            "ast": ast,
            "stl": stl,
            "blk": blk,
            "tov": tov,
            "fg3m": fg3m,
            "fg3a": fg3a,
            "fga": fga,
            "fta": fta,
            "fg_pct": fg_pct,
            "fg3_pct": fg3_pct,
            "ft_pct": ft_pct,
            "efg_pct": efg_pct,
            "ts_pct": _weighted_avg(grp["ts_percent"], mp_w, 3),
            "usg_pct": _weighted_avg(grp["usg_percent"], mp_w, 1),
            "x3p_ar": _weighted_avg(grp["x3p_ar"], mp_w, 3),
            "f_tr": _weighted_avg(grp["f_tr"], mp_w, 3),
            "orb_pct": _weighted_avg(grp["orb_percent"], mp_w, 1),
            "drb_pct": _weighted_avg(grp["drb_percent"], mp_w, 1),
            "trb_pct": _weighted_avg(grp["trb_percent"], mp_w, 1),
            "ast_pct": _weighted_avg(grp["ast_percent"], mp_w, 1),
            "stl_pct": _weighted_avg(grp["stl_percent"], mp_w, 1),
            "blk_pct": _weighted_avg(grp["blk_percent"], mp_w, 1),
            "tov_pct": _weighted_avg(grp["tov_percent"], mp_w, 1),
            "per": _weighted_avg(grp["per"], mp_w, 1),
            "obpm": _weighted_avg(grp["obpm"], mp_w, 2),
            "dbpm": _weighted_avg(grp["dbpm"], mp_w, 2),
            "bpm": bpm,
            "ws_48": _weighted_avg(grp["ws_48"], mp_w, 3),
            "r_ts_pct": _weighted_avg(grp["r_ts_pct"], mp_w, 3),
            "r_3par": _weighted_avg(grp["r_3par"], mp_w, 2),
            "ws": _weighted_sum(grp["ws"], 1),
            "vorp": _weighted_sum(grp["vorp"], 1),
            "pts_100": _weighted_avg(grp["pts_per_100_poss"], mp_w, 1),
            "ast_100": _weighted_avg(grp["ast_per_100_poss"], mp_w, 1),
            "trb_100": _weighted_avg(grp["trb_per_100_poss"], mp_w, 1),
            "stl_100": _weighted_avg(grp["stl_per_100_poss"], mp_w, 1),
            "blk_100": _weighted_avg(grp["blk_per_100_poss"], mp_w, 1),
            "tov_100": _weighted_avg(grp["tov_per_100_poss"], mp_w, 1),
            "fg3a_100": _weighted_avg(grp["x3pa_per_100_poss"], mp_w, 1),
            "o_rtg": _weighted_avg(grp["o_rtg"], mp_w, 1),
            "d_rtg": _weighted_avg(grp["d_rtg"], mp_w, 1),
        }

        stints.append(
            {
                "id": f"{player_id}_{franchise}_{int(decade)}s",
                "player_id": str(player_id),
                "name": name,
                "franchise": str(franchise),
                "decade": int(decade),
                "seasons": seasons_list,
                "seasons_count": len(seasons_list),
                "season_span": _format_season_span(seasons_list),
                "team_names_then": team_names_then,
                "positions": positions,
                "primary_position": primary_pos,
                "games": total_games,
                "games_started": int(pd.to_numeric(grp["gs"], errors="coerce").fillna(0).sum()),
                "total_mp": int(round(total_mp)),
                "impact_score": impact_score,
                "stats": stats,
            }
        )

    stints.sort(key=lambda item: (-item["impact_score"], -item["games"], item["name"]))
    return stints


def _build_franchises_output(
    franchise_configs: list[dict[str, Any]],
    stints: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    """Enriquece franquicias con décadas disponibles, conteos y auditoría de cobertura."""
    counts_by_franchise: dict[str, dict[int, int]] = {}
    positions_by_combo: dict[tuple[str, int], set[str]] = {}

    for s in stints:
        fid = s["franchise"]
        dec = s["decade"]
        counts_by_franchise.setdefault(fid, {})
        counts_by_franchise[fid][dec] = counts_by_franchise[fid].get(dec, 0) + 1
        positions_by_combo.setdefault((fid, dec), set()).update(s["positions"])

    all_cover = all(
        set(VALID_POSITIONS).issubset(pos_set)
        for pos_set in positions_by_combo.values()
    )

    enriched: list[dict[str, Any]] = []
    for cfg in franchise_configs:
        fid = cfg["id"]
        dec_map = counts_by_franchise.get(fid, {})
        decades = sorted(dec_map.keys())
        enriched.append(
            {
                "id": fid,
                "name": cfg["name"],
                "conference": cfg["conference"],
                "colors": cfg["colors"],
                "lineage": cfg["lineage"],
                "abbrevs": cfg["abbrevs"],
                "decades": decades,
                "pool_counts": {str(d): dec_map[d] for d in decades},
            }
        )
    return enriched, all_cover


def _extract_boss_player(
    row: pd.Series,
    slot_position: str,
    scoring_share: float,
) -> dict[str, Any]:
    games = int(row["g"])
    total_mp = float(row["mp"])
    return {
        "player_id": str(row["player_id"]),
        "name": str(row["player"]),
        "slot_position": slot_position,
        "listed_position": str(row["pos"]),
        "games": games,
        "mpg": round(total_mp / games, 1) if games > 0 else 0.0,
        "pts": _safe_float(row["pts_per_game"], 0.0, 1),
        "reb": _safe_float(row["trb_per_game"], 0.0, 1),
        "ast": _safe_float(row["ast_per_game"], 0.0, 1),
        "stl": _safe_float(row["stl_per_game"], 0.0, 1),
        "blk": _safe_float(row["blk_per_game"], 0.0, 1),
        "fg3a": _safe_float(row["x3pa_per_game"], 0.0, 1),
        "fg3_pct": _safe_float(row["x3p_percent"], 0.0, 3),
        "ts_pct": _safe_float(row["ts_percent"], 0.0, 3),
        "usg_pct": _safe_float(row["usg_percent"], 0.0, 1),
        "obpm": _safe_float(row["obpm"], 0.0, 2),
        "dbpm": _safe_float(row["dbpm"], 0.0, 2),
        "bpm": _safe_float(row["bpm"], 0.0, 2),
        "pts_100": _safe_float(row["pts_per_100_poss"], 0.0, 1),
        "ast_100": _safe_float(row["ast_per_100_poss"], 0.0, 1),
        "trb_100": _safe_float(row["trb_per_100_poss"], 0.0, 1),
        "stl_100": _safe_float(row["stl_per_100_poss"], 0.0, 1),
        "blk_100": _safe_float(row["blk_per_100_poss"], 0.0, 1),
        "o_rtg": _safe_float(row["o_rtg"], 0.0, 1),
        "d_rtg": _safe_float(row["d_rtg"], 0.0, 1),
        "scoring_share": scoring_share,
    }


def _build_bosses_output(
    all_teams: pd.DataFrame,
    player_seasons: pd.DataFrame,
) -> list[dict[str, Any]]:
    boss_configs = json.loads(BOSSES_CONFIG_PATH.read_text(encoding="utf-8"))
    bosses: list[dict[str, Any]] = []

    for cfg in boss_configs:
        season = int(cfg["season"])
        abbrev = str(cfg["team_abbrev"])

        team_matches = all_teams[(all_teams["season"] == season) & (all_teams["abbreviation"] == abbrev)]
        if team_matches.empty:
            raise ValueError(f"No se encontró Team Summaries para jefe {cfg['id']} ({abbrev} {season})")
        trow = team_matches.iloc[0]

        starter_rows: list[tuple[str, pd.Series]] = []
        for slot in VALID_POSITIONS:
            pid = cfg["starter_slots"][slot]
            p_matches = player_seasons[
                (player_seasons["player_id"] == pid)
                & (player_seasons["season"] == season)
                & (player_seasons["team"] == abbrev)
            ]
            if p_matches.empty:
                raise ValueError(f"No se encontró titular {pid} ({slot}) para jefe {cfg['id']}")
            starter_rows.append((slot, p_matches.iloc[0]))

        total_starter_pts = sum(_safe_float(r["pts_per_game"]) for _, r in starter_rows) or 1.0
        starters = [
            _extract_boss_player(
                row=r,
                slot_position=slot,
                scoring_share=round(_safe_float(r["pts_per_game"]) / total_starter_pts, 4),
            )
            for slot, r in starter_rows
        ]

        sixth_man = None
        sixth_id = cfg.get("sixth_man_id")
        if sixth_id:
            s_matches = player_seasons[
                (player_seasons["player_id"] == sixth_id)
                & (player_seasons["season"] == season)
                & (player_seasons["team"] == abbrev)
            ]
            if s_matches.empty:
                raise ValueError(f"No se encontró sexto hombre {sixth_id} para jefe {cfg['id']}")
            s_row = s_matches.iloc[0]
            sixth_man = _extract_boss_player(
                row=s_row,
                slot_position=str(s_row["pos"]),
                scoring_share=round(_safe_float(s_row["pts_per_game"]) / total_starter_pts, 4),
            )

        bosses.append(
            {
                "id": cfg["id"],
                "name": cfg["name"],
                "season": season,
                "season_label": cfg["season_label"],
                "team_abbrev": abbrev,
                "franchise": cfg["franchise"],
                "tier": cfg["tier"],
                "unlock": cfg["unlock"],
                "home_court_rule": cfg["home_court_rule"],
                "record": {
                    "wins": int(trow["w"]),
                    "losses": int(trow["l"]),
                },
                "team_stats": {
                    "o_rtg": _safe_float(trow["o_rtg"], 0.0, 1),
                    "d_rtg": _safe_float(trow["d_rtg"], 0.0, 1),
                    "n_rtg": _safe_float(trow["n_rtg"], 0.0, 1),
                    "pace": _safe_float(trow["pace"], 0.0, 1),
                    "ts_pct": _safe_float(trow["ts_percent"], 0.0, 3),
                    "x3p_ar": _safe_float(trow["x3p_ar"], 0.0, 3),
                    "srs": _safe_float(trow["srs"], 0.0, 2),
                },
                "starters": starters,
                "sixth_man": sixth_man,
                "threats": cfg["threats"],
                "narrative": cfg["narrative"],
            }
        )

    return bosses


def _write_json(path: Path, payload: Any, compact: bool = False) -> None:
    if compact:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text, encoding="utf-8")


def build_dataset(
    raw_dir: Path = DEFAULT_RAW_DIR,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    min_games: int = 1,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo y escribe los artefactos en ``processed_dir``."""
    processed_dir.mkdir(parents=True, exist_ok=True)

    franchise_configs, abbrev_map = _load_franchises_config()
    tsum_raw = _read_csv(raw_dir / "Team Summaries.csv")

    league_averages, completed_teams, all_teams = _build_league_and_teams(tsum_raw, abbrev_map)
    player_seasons = _build_player_seasons(raw_dir, abbrev_map, league_averages)
    stints = _aggregate_stints(player_seasons, min_games=min_games)
    franchises, all_cover = _build_franchises_output(franchise_configs, stints)
    bosses = _build_bosses_output(all_teams, player_seasons)

    valid_combos_count = sum(len(f["decades"]) for f in franchises)
    unique_players = len({s["player_id"] for s in stints})

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "min_games": min_games,
        "season_min": int(player_seasons["season"].min()),
        "season_max": int(player_seasons["season"].max()),
        "total_stints": len(stints),
        "unique_players": unique_players,
        "franchises_count": len(franchises),
        "valid_franchise_decade_combos": valid_combos_count,
        "player_seasons_rows": int(len(player_seasons)),
        "team_seasons_rows": int(len(completed_teams)),
        "bosses_count": len(bosses),
        "all_combos_cover_all_positions": all_cover,
    }

    _write_json(processed_dir / "league_averages.json", league_averages, compact=False)
    completed_teams.to_csv(processed_dir / "team_seasons.csv.gz", index=False, compression="gzip")
    player_seasons.to_csv(processed_dir / "player_seasons.csv.gz", index=False, compression="gzip")
    _write_json(processed_dir / "players_decades.json", stints, compact=True)
    _write_json(processed_dir / "franchises.json", franchises, compact=False)
    _write_json(processed_dir / "bosses.json", bosses, compact=False)
    _write_json(processed_dir / "dataset_summary.json", summary, compact=False)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Construye el dataset procesado de Better than 73-9.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--min-games", type=int, default=1)
    args = parser.parse_args()

    summary = build_dataset(
        raw_dir=args.raw_dir,
        processed_dir=args.processed_dir,
        min_games=args.min_games,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
