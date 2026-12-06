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


# --- Fase 3: Draft, Química ML, Matchup y Montecarlo ---


class DraftSpinRequest(BaseModel):
    taken_stint_ids: list[str] = Field(default_factory=list)
    taken_player_ids: list[str] = Field(default_factory=list)
    open_positions: list[Position] = Field(
        default_factory=lambda: ["PG", "SG", "SF", "PF", "C"]
    )
    used_combos: list[tuple[str, int]] = Field(default_factory=list)
    seed: int | None = None


class DraftSpinCandidate(BaseModel):
    stint: PlayerStint
    eligible_positions: list[Position]


class DraftSpinResponse(BaseModel):
    franchise: FranchiseInfo
    decade: int
    candidates: list[DraftSpinCandidate]
    auto_respins: int
    seed: int


class DraftAutocompleteRequest(BaseModel):
    current_slots: dict[Position, str] = Field(default_factory=dict)
    seed: int | None = None


class DraftAutocompleteResponse(BaseModel):
    lineup: dict[Position, PlayerStint]
    picks_meta: dict[str, dict[str, object]]
    seed: int


class LineupRequest(BaseModel):
    lineup: dict[Position, str]
    boss_id: str | None = None


class PillarBreakdown(BaseModel):
    key: str
    label_es: str
    label_en: str
    delta_nr: float
    score: float


class TraitNote(BaseModel):
    key: str
    title_es: str
    title_en: str
    detail_es: str
    detail_en: str


class MatchupFactor(BaseModel):
    threat_key: str
    delta_nr: float
    label_es: str
    label_en: str
    status: Literal["advantage", "neutral", "danger"]


class MatchupAnalysis(BaseModel):
    boss_id: str
    boss_name: str
    matchup_nr_delta: float
    effective_nr: float
    factors: list[MatchupFactor]
    summary_es: str
    summary_en: str


class LineupEvaluation(BaseModel):
    filled_slots: int
    is_complete: bool
    chemistry_score: float
    chemistry_grade: str
    projected_nr: float
    ml_expert_nr: float
    ml_talent_nr: float
    ml_fit_delta: float
    structural_adjustment: float
    total_usage: float
    effective_shooters: float
    pillars: list[PillarBreakdown]
    virtues: list[TraitNote]
    weaknesses: list[TraitNote]
    matchup: MatchupAnalysis | None = None


class SeasonSimulateRequest(BaseModel):
    lineup: dict[Position, str]
    boss_id: str = "gsw-2016"
    seed: int | None = None


class HistogramBin(BaseModel):
    wins: int
    count: int


class SeasonSimulateResponse(BaseModel):
    seed: int
    boss_id: str
    boss_record_wins: int
    target_wins_for_hca: int
    projected_nr: float
    wins: int
    losses: int
    win_pct: float
    home_wins: int
    home_losses: int
    away_wins: int
    away_losses: int
    avg_pts_for: float
    avg_pts_against: float
    home_court_advantage: bool
    beat_73_9: bool
    n_simulations: int
    expected_wins: float
    wins_std: float
    p_beat_boss_record: float
    p_70_plus: float
    p10: int
    p50: int
    p90: int
    histogram: list[HistogramBin]


class FinalsSimulateRequest(BaseModel):
    lineup: dict[Position, str]
    boss_id: str = "gsw-2016"
    user_has_home_court: bool = False
    seed: int | None = None


class FinalsBoxscoreLine(BaseModel):
    player_id: str
    name: str
    position: str
    pts: float | int
    reb: float | int
    ast: float | int


class FinalsGameResult(BaseModel):
    game_number: int
    home_team: Literal["user", "boss"]
    user_score: int
    boss_score: int
    winner: Literal["user", "boss"]
    ot_periods: int
    series_user_wins: int
    series_boss_wins: int
    top_user_player: str
    top_boss_player: str
    user_boxscore: list[FinalsBoxscoreLine]
    boss_boxscore: list[FinalsBoxscoreLine]
    summary_es: str
    summary_en: str


class FinalsMvp(BaseModel):
    player_id: str
    name: str
    team: Literal["user", "boss"]
    ppg: float
    rpg: float
    apg: float


class FinalsSimulateResponse(BaseModel):
    seed: int
    boss_id: str
    boss_name: str
    user_has_home_court: bool
    user_effective_nr: float
    boss_nr: float
    user_series_win_prob: float
    expected_series_length: float
    outcome_probs: dict[str, float]
    winner: Literal["user", "boss"]
    user_wins: int
    boss_wins: int
    mvp: FinalsMvp
    unlocked_boss_id: str | None = None
    games: list[FinalsGameResult]
    series_user_boxscore: list[FinalsBoxscoreLine]
    series_boss_boxscore: list[FinalsBoxscoreLine]


# --- Fase 6: The Courtside Chronicle (OpenRouter estricto + fallback local) ---


class ChronicleRequest(BaseModel):
    lineup: dict[Position, str]
    boss_id: str = "gsw-2016"
    lang: Literal["es", "en"] = "es"
    season_wins: int = Field(..., ge=0, le=82)
    season_losses: int = Field(..., ge=0, le=82)
    beat_73_9: bool
    home_court_advantage: bool
    expected_wins: float
    finals_winner: Literal["user", "boss"]
    finals_user_wins: int = Field(..., ge=0, le=4)
    finals_boss_wins: int = Field(..., ge=0, le=4)
    mvp: FinalsMvp
    games: list[FinalsGameResult]
    series_user_boxscore: list[FinalsBoxscoreLine]
    series_boss_boxscore: list[FinalsBoxscoreLine]
    seed: int | None = None


class ChronicleArticle(BaseModel):
    kicker: str = Field(..., min_length=3, max_length=120)
    headline: str = Field(..., min_length=8, max_length=160)
    subheadline: str = Field(..., min_length=10, max_length=280)
    byline: str = Field(..., min_length=3, max_length=120)
    lead_paragraph: str = Field(..., min_length=30, max_length=900)
    tactical_paragraph: str = Field(..., min_length=30, max_length=900)
    mvp_paragraph: str = Field(..., min_length=25, max_length=900)
    pull_quote: str = Field(..., min_length=10, max_length=280)
    sidebar_title: str = Field(..., min_length=3, max_length=90)
    sidebar_bullets: list[str] = Field(..., min_length=2, max_length=5)


class ChronicleStarterLine(BaseModel):
    position: Position
    name: str
    franchise: str
    decade: int
    series_ppg: float
    series_rpg: float
    series_apg: float


class ChronicleGameRecap(BaseModel):
    game_number: int
    home_team: Literal["user", "boss"]
    user_score: int
    boss_score: int
    winner: Literal["user", "boss"]
    ot_periods: int
    top_scorer: str


class ChronicleResponse(BaseModel):
    source: Literal["openrouter", "fallback"]
    model: str | None = None
    fallback_reason: str | None = None
    lang: Literal["es", "en"]
    edition_number: int
    edition_date_label: str
    price_label: str
    boss_id: str
    boss_name: str
    season_record: str
    beat_73_9: bool
    finals_winner: Literal["user", "boss"]
    series_score: str
    chemistry_score: float
    chemistry_grade: str
    mvp: FinalsMvp
    article: ChronicleArticle
    starters: list[ChronicleStarterLine]
    games_recap: list[ChronicleGameRecap]
