"""Esquemas Pydantic v2 para el catálogo NBA, jefes y resumen del dataset."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Position = Literal["PG", "SG", "SF", "PF", "C"]


class FranchiseColors(BaseModel):
    primary: str
    secondary: str


class FranchiseInfo(BaseModel):
    id: str
    name: str
    conference: Literal["East", "West"]
    colors: FranchiseColors
    lineage: list[str]
    abbrevs: list[str]
    decades: list[int]
    pool_counts: dict[str, int]


class PlayerStintStats(BaseModel):
    avg_age: float
    mpg: float
    pts: float
    reb: float
    orb: float
    drb: float
    ast: float
    stl: float
    blk: float
    tov: float
    fg3m: float
    fg3a: float
    fga: float
    fta: float
    fg_pct: float
    fg3_pct: float
    ft_pct: float
    efg_pct: float
    ts_pct: float
    usg_pct: float
    x3p_ar: float
    f_tr: float
    orb_pct: float
    drb_pct: float
    trb_pct: float
    ast_pct: float
    stl_pct: float
    blk_pct: float
    tov_pct: float
    per: float
    obpm: float
    dbpm: float
    bpm: float
    ws_48: float
    r_ts_pct: float
    r_3par: float
    ws: float
    vorp: float
    pts_100: float
    ast_100: float
    trb_100: float
    stl_100: float
    blk_100: float
    tov_100: float
    fg3a_100: float
    o_rtg: float
    d_rtg: float


class PlayerStint(BaseModel):
    id: str
    player_id: str
    name: str
    franchise: str
    decade: int
    seasons: list[int]
    seasons_count: int
    season_span: str
    team_names_then: list[str]
    positions: list[Position]
    primary_position: Position
    games: int
    games_started: int
    total_mp: int
    impact_score: float
    stats: PlayerStintStats
    archetype: str | None = None
    archetype_confidence: float | None = None
    archetype_probs: dict[str, float] | None = None
    pca: list[float] | None = None


class PlayerListResponse(BaseModel):
    total: int = Field(..., ge=0)
    items: list[PlayerStint]


class BossRecord(BaseModel):
    wins: int
    losses: int


class BossTeamStats(BaseModel):
    o_rtg: float
    d_rtg: float
    n_rtg: float
    pace: float
    ts_pct: float
    x3p_ar: float
    srs: float


class BossPlayer(BaseModel):
    player_id: str
    name: str
    slot_position: str
    listed_position: str
    games: int
    mpg: float
    pts: float
    reb: float
    ast: float
    stl: float
    blk: float
    fg3a: float
    fg3_pct: float
    ts_pct: float
    usg_pct: float
    obpm: float
    dbpm: float
    bpm: float
    pts_100: float
    ast_100: float
    trb_100: float
    stl_100: float
    blk_100: float
    o_rtg: float
    d_rtg: float
    scoring_share: float


class BossNarrativeLocale(BaseModel):
    nickname: str
    playoff_note: str
    style: str
    weakness_hint: str


class BossInfo(BaseModel):
    id: str
    name: str
    season: int
    season_label: str
    team_abbrev: str
    franchise: str
    tier: str
    unlock: str | None = None
    home_court_rule: str
    record: BossRecord
    team_stats: BossTeamStats
    starters: list[BossPlayer]
    sixth_man: BossPlayer | None = None
    threats: dict[str, float]
    narrative: dict[str, BossNarrativeLocale]


class DatasetSummary(BaseModel):
    generated_at: str
    min_games: int
    season_min: int
    season_max: int
    total_stints: int
    unique_players: int
    franchises_count: int
    valid_franchise_decade_combos: int
    player_seasons_rows: int
    team_seasons_rows: int
    bosses_count: int
    all_combos_cover_all_positions: bool


class ArchetypeMeta(BaseModel):
    id: str
    name_es: str
    name_en: str
    desc_es: str
    desc_en: str
    color: str
    stints_count: int = 0
