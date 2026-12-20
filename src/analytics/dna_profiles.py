"""Phase D.2 structured Batting DNA & Bowling DNA analytical profiles built over D.1 single-scan context."""

from collections import OrderedDict
import math
from threading import Lock
from typing import Any, Iterable, Literal, Optional, Union

import numpy as np
import pandas as pd
from pydantic import BaseModel

from src.analytics.batting import _aggregate_batting
from src.analytics.bowling import _aggregate_bowling, _format_overs_mixed
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    NON_DISMISSAL_WICKET_KINDS,
    get_format_thresholds,
)
from src.analytics.player_dna import PlayerDNAContext, load_player_dna_context
from src.api.schemas import AppHTTPException
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

MetricKind = Literal["measured", "derived"]
DataStatus = Literal["available", "low_sample", "insufficient_data", "not_applicable"]

_PROFILE_CACHE_MAX_SIZE = 64
_PROFILE_CACHE_LOCK = Lock()
_BATTING_DNA_CACHE: OrderedDict[tuple[Any, ...], "BattingDNAProfile"] = OrderedDict()
_BOWLING_DNA_CACHE: OrderedDict[tuple[Any, ...], "BowlingDNAProfile"] = OrderedDict()

WHITE_BALL_BASE_PHASES: tuple[str, ...] = ("powerplay", "middle", "death")
RED_BALL_BASE_PHASES: tuple[str, ...] = ("new_ball", "middle_overs", "late_innings")
OPTIONAL_LIMITED_PHASES: tuple[str, ...] = ("shortened_post_powerplay", "super_over")

PACING_BUCKETS: dict[str, tuple[tuple[str, int, Optional[int], str], ...]] = {
    "T20": (
        ("balls_1_10", 1, 10, "1-10 balls (Start)"),
        ("balls_11_20", 11, 20, "11-20 balls (Consolidate)"),
        ("balls_21_35", 21, 35, "21-35 balls (Accelerate)"),
        ("balls_36_plus", 36, None, "36+ balls (Finish)"),
    ),
    "ODI_LA": (
        ("balls_1_15", 1, 15, "1-15 balls (Start)"),
        ("balls_16_40", 16, 40, "16-40 balls (Build)"),
        ("balls_41_75", 41, 75, "41-75 balls (Set)"),
        ("balls_76_plus", 76, None, "76+ balls (Finish)"),
    ),
    "Test_FC": (
        ("balls_1_25", 1, 25, "1-25 balls (New Arrival)"),
        ("balls_26_60", 26, 60, "26-60 balls (Settling)"),
        ("balls_61_120", 61, 120, "61-120 balls (Set)"),
        ("balls_121_plus", 121, None, "121+ balls (Marathon)"),
    ),
}


class DNAMetricValue(BaseModel):
    """Single transparent analytical metric carrying value, denominator, provenance kind, and availability."""

    value: Optional[Union[float, int, str]] = None
    unit: str
    denominator: Optional[Union[int, float]] = None
    denominator_label: str
    metric_kind: MetricKind
    data_status: DataStatus
    definition: str


class UnsupportedMetricNotice(BaseModel):
    """Explicit disclosure of an unavailable cricket attribute that is never fabricated."""

    metric_key: str
    label: str
    status: Literal["unsupported"] = "unsupported"
    reason: str


class ScoringOutcomeBucket(BaseModel):
    """Delivery outcome share across batting scoring shots (0s, 1s, 2s, 3s, 4s, 6s, other)."""

    outcome: str
    count: int
    runs_contributed: int
    pct_of_balls_faced: Optional[float] = None
    pct_of_runs: Optional[float] = None


class BattingScoringProfile(BaseModel):
    """Structured batting scoring profile separating boundaries and running between wickets."""

    total_runs: DNAMetricValue
    balls_faced: DNAMetricValue
    innings_batted: DNAMetricValue
    dismissals: DNAMetricValue
    not_outs: DNAMetricValue
    highest_score: DNAMetricValue
    batting_average: DNAMetricValue
    strike_rate: DNAMetricValue
    boundary_pct: DNAMetricValue
    dot_ball_pct: DNAMetricValue
    boundary_runs: DNAMetricValue
    boundary_runs_pct: DNAMetricValue
    running_runs: DNAMetricValue
    running_runs_pct: DNAMetricValue
    strike_rotation_pct: DNAMetricValue
    run_distribution: list[ScoringOutcomeBucket]


class BattingPhaseDNAItem(BaseModel):
    """Format-appropriate phase-wise batting effectiveness."""

    phase: str
    innings_batted: int
    runs: int
    balls_faced: int
    dismissals: int
    fours: int
    sixes: int
    dot_balls: int
    average: Optional[float] = None
    strike_rate: Optional[float] = None
    boundary_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    run_share_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class InningsProgressionBucket(BaseModel):
    """Within-innings batting acceleration bucket (start to finish by balls faced)."""

    bucket_key: str
    label: str
    innings_reached: int
    balls_faced: int
    runs: int
    dismissals: int
    strike_rate: Optional[float] = None
    boundary_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    data_status: DataStatus


class MultiInningsSplitItem(BaseModel):
    """Match-innings breakdown (1st/2nd/3rd/4th innings) for Test & First-Class cricket."""

    innings_number: int
    label: str
    innings_count: int
    runs: int
    balls_or_legal_balls: int
    wickets_or_dismissals: int
    average: Optional[float] = None
    strike_rate_or_economy: Optional[float] = None
    overs: Optional[str] = None


class BattingProgressionProfile(BaseModel):
    """Format-aware phase performance and start-to-finish innings pacing."""

    phase_framework: Literal["white_ball_overs", "red_ball_overs"]
    phases: list[BattingPhaseDNAItem]
    innings_entry_progression: list[InningsProgressionBucket]
    innings_number_splits: Optional[list[MultiInningsSplitItem]] = None


class ConsecutiveScoringTrends(BaseModel):
    """Recent chronological batting trajectory and consecutive milestone streaks."""

    innings_analyzed: int
    max_consecutive_30_plus: int
    max_consecutive_50_plus: int
    current_30_plus_streak: int
    last_5_innings_runs: Optional[int] = None
    last_5_innings_avg: Optional[float] = None
    last_5_innings_sr: Optional[float] = None
    last_10_innings_runs: Optional[int] = None
    last_10_innings_avg: Optional[float] = None
    last_10_innings_sr: Optional[float] = None
    recent_form_status: Literal["above_baseline", "near_baseline", "below_baseline", "insufficient_data"]
    data_status: DataStatus


class BattingConsistencyProfile(BaseModel):
    """Innings-level dispersion, milestone frequency, and dismissal consistency."""

    innings_denominator: int
    active_batted_innings: int
    zero_ball_non_striker_innings: int
    median_runs_per_innings: DNAMetricValue
    std_dev_runs_per_innings: DNAMetricValue
    iqr_runs_per_innings: DNAMetricValue
    thirty_plus_count: int
    thirty_plus_frequency_pct: DNAMetricValue
    fifty_plus_count: int
    fifties_50_to_99_count: int
    fifty_plus_frequency_pct: DNAMetricValue
    hundred_plus_count: int
    hundred_plus_frequency_pct: DNAMetricValue
    duck_count: int
    duck_frequency_pct: DNAMetricValue
    not_out_count: int
    not_out_frequency_pct: DNAMetricValue
    consecutive_scoring_trends: ConsecutiveScoringTrends


class BattingDNAProfile(BaseModel):
    """Complete Phase D.2 Batting DNA profile with data-quality metadata and exclusions."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    formats_included: list[str]
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    scheduled_overs_limit: Optional[int] = None
    is_multi_innings_format: bool = False
    data_status: DataStatus
    status_reason: Optional[str] = None
    sample_warning: Optional[str] = None
    scoring_profile: BattingScoringProfile
    scoring_progression: BattingProgressionProfile
    consistency_profile: BattingConsistencyProfile
    unsupported_metrics: list[UnsupportedMetricNotice]


class BowlingExtrasBreakdown(BaseModel):
    """Explicit separation of extras charged vs excluded from bowler's runs conceded."""

    wides: int
    wide_runs: int
    noballs: int
    noball_runs: int
    byes_in_overs: int
    legbyes_in_overs: int
    penalty_in_overs: int
    fours_conceded: int
    sixes_conceded: int


class BowlingCoreProfile(BaseModel):
    """Format-aware bowling effectiveness handling extras, legal balls, and 5-ball Hundred overs."""

    overs: DNAMetricValue
    legal_balls: DNAMetricValue
    deliveries_bowled: DNAMetricValue
    runs_conceded: DNAMetricValue
    wickets: DNAMetricValue
    bowling_average: DNAMetricValue
    economy_rate: DNAMetricValue
    bowling_strike_rate: DNAMetricValue
    dot_ball_pct: DNAMetricValue
    boundary_conceded_pct: DNAMetricValue
    boundary_runs_conceded_pct: DNAMetricValue
    wicket_frequency_pct: DNAMetricValue
    wickets_per_innings: DNAMetricValue
    extras_breakdown: BowlingExtrasBreakdown


class BowlingPhaseDNAItem(BaseModel):
    """Format-appropriate phase-wise bowling effectiveness."""

    phase: str
    innings_bowled: int
    legal_balls: int
    overs: str
    runs_conceded: int
    wickets: int
    dot_balls: int
    fours_conceded: int
    sixes_conceded: int
    economy: Optional[float] = None
    bowling_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    dot_pct: Optional[float] = None
    boundary_conceded_pct: Optional[float] = None
    wicket_share_pct: Optional[float] = None
    ball_share_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class BowlingConsistencyProfile(BaseModel):
    """Spell-to-spell economy dispersion, wicket-taking consistency, and haul frequencies."""

    innings_bowled: int
    full_over_spells: int
    excluded_partial_spells: int
    economy_std_dev: DNAMetricValue
    median_economy: DNAMetricValue
    wicket_taking_innings_count: int
    wicket_taking_innings_pct: DNAMetricValue
    wicketless_innings_count: int
    maiden_overs_count: int
    maiden_overs_pct: DNAMetricValue
    best_bowling_figures: DNAMetricValue
    best_bowling_wickets: Optional[int] = None
    best_bowling_runs: Optional[int] = None
    two_plus_wickets_count: int
    three_plus_wickets_count: int
    three_wicket_innings_pct: DNAMetricValue
    four_plus_wickets_count: int
    four_wicket_innings_pct: DNAMetricValue
    five_plus_wickets_count: int
    five_wicket_innings_pct: DNAMetricValue
    last_5_innings_wickets: Optional[int] = None
    last_5_innings_economy: Optional[float] = None
    last_10_innings_wickets: Optional[int] = None
    last_10_innings_economy: Optional[float] = None


class BowlingDNAProfile(BaseModel):
    """Complete Phase D.2 Bowling DNA profile with format-aware phases and data quality flags."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    formats_included: list[str]
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    scheduled_overs_limit: Optional[int] = None
    is_multi_innings_format: bool = False
    phase_framework: Literal["white_ball_overs", "red_ball_overs"]
    data_status: DataStatus
    status_reason: Optional[str] = None
    sample_warning: Optional[str] = None
    bowling_profile: BowlingCoreProfile
    phase_analysis: list[BowlingPhaseDNAItem]
    consistency_profile: BowlingConsistencyProfile
    innings_number_splits: Optional[list[MultiInningsSplitItem]] = None
    unsupported_metrics: list[UnsupportedMetricNotice]


BATTING_UNSUPPORTED_METRICS: list[UnsupportedMetricNotice] = [
    UnsupportedMetricNotice(
        metric_key="wagon_wheel_scoring_zones",
        label="Wagon-Wheel / Spatial Scoring Zones",
        reason="Shot angles, field coordinates, and boundary distances are absent from Cricsheet delivery feeds.",
    ),
    UnsupportedMetricNotice(
        metric_key="pitch_map_and_shot_type",
        label="Pitch Map & Shot Selection",
        reason="Delivery pitch bounce coordinates and shot types (sweep, pull, drive) are not recorded.",
    ),
    UnsupportedMetricNotice(
        metric_key="batting_handedness_and_vs_pace_spin",
        label="LHB/RHB & Pace vs. Spin Splits",
        reason="Batter handedness and bowler style metadata are absent from `players.parquet`.",
    ),
]

BOWLING_UNSUPPORTED_METRICS: list[UnsupportedMetricNotice] = [
    UnsupportedMetricNotice(
        metric_key="bowling_style_and_release_speed",
        label="Bowling Pace/Spin Style & Release Speed",
        reason="Ball speed, swing/seam/spin degrees, and bowler arm classifications are unavailable.",
    ),
    UnsupportedMetricNotice(
        metric_key="pitch_map_line_length",
        label="Pitch Map (Line & Length)",
        reason="Delivery pitch coordinates (x/y) and bounce heights are absent from source feeds.",
    ),
    UnsupportedMetricNotice(
        metric_key="fielding_drops_and_saves",
        label="Chances Created & Dropped Catches",
        reason="Non-wicket fielding events and drop/misfield logs do not exist in Cricsheet datasets.",
    ),
]


def clear_dna_profile_cache() -> None:
    """Clear bounded Batting DNA and Bowling DNA result caches."""
    with _PROFILE_CACHE_LOCK:
        _BATTING_DNA_CACHE.clear()
        _BOWLING_DNA_CACHE.clear()


def _normalize_arg(val: Optional[str | Iterable[str]]) -> Optional[tuple[str, ...] | str]:
    if val is None or isinstance(val, str):
        return val
    return tuple(sorted(str(x) for x in val))


def _round_opt(num: float, den: float, scale: float = 1.0) -> Optional[float]:
    if den <= 0 or math.isnan(num) or math.isnan(den):
        return None
    return round((num / den) * scale, 2)


def _metric(
    value: Optional[Union[float, int, str]],
    unit: str,
    denominator: Optional[Union[int, float]],
    denominator_label: str,
    metric_kind: MetricKind,
    data_status: DataStatus,
    definition: str,
) -> DNAMetricValue:
    return DNAMetricValue(
        value=value,
        unit=unit,
        denominator=denominator,
        denominator_label=denominator_label,
        metric_kind=metric_kind,
        data_status=data_status,
        definition=definition,
    )


def _max_streak(flags: list[bool]) -> int:
    best = 0
    curr = 0
    for f in flags:
        if f:
            curr += 1
            if curr > best:
                best = curr
        else:
            curr = 0
    return best


def _current_trailing_streak(flags: list[bool]) -> int:
    curr = 0
    for f in reversed(flags):
        if f:
            curr += 1
        else:
            break
    return curr


def _resolve_cohort_or_raise(
    role_df: pd.DataFrame,
    canonical_format: Optional[str],
    format_group: Optional[str],
    gender: Optional[str],
) -> tuple[Optional[str], str, list[str], Optional[str], Optional[int], Optional[int]]:
    """Enforce format & gender compatibility and return resolved cohort metadata."""
    if role_df.empty:
        fg = format_group or (
            "Test_FC" if canonical_format in ("Test", "First-Class")
            else ("ODI_LA" if canonical_format in ("ODI", "List-A") else "T20")
        )
        bpo = 5 if canonical_format == "Hundred" else (6 if canonical_format is not None else None)
        overs_lim = 20 if fg == "T20" else (50 if fg == "ODI_LA" else None)
        return canonical_format, fg, ([canonical_format] if canonical_format else []), gender, bpo, overs_lim

    formats_included = sorted(role_df["canonical_format"].dropna().astype(str).unique())
    format_groups_present = sorted(role_df["format_group"].dropna().astype(str).unique())
    genders_present = sorted(role_df["gender"].dropna().astype(str).unique())

    if canonical_format is None and format_group is None and len(format_groups_present) > 1:
        raise AppHTTPException(
            status_code=400,
            code="MIXED_INCOMPATIBLE_FORMATS",
            message=(
                f"Filtered records span incompatible format groups {format_groups_present}. "
                "Specify 'canonical_format' or 'format_group' to avoid mixing red-ball and white-ball metrics."
            ),
            details={
                "available_formats": formats_included,
                "available_format_groups": format_groups_present,
            },
        )

    if gender is None and len(genders_present) > 1:
        raise AppHTTPException(
            status_code=400,
            code="MIXED_GENDERS",
            message=(
                f"Player has records in multiple genders ({genders_present}) for this filter. "
                "Specify 'gender' to keep men's and women's cricket cohorts separated."
            ),
            details={"available_genders": genders_present},
        )

    eff_fg = format_group or format_groups_present[0]
    eff_fmt = canonical_format or (formats_included[0] if len(formats_included) == 1 else None)
    eff_gender = gender or (genders_present[0] if len(genders_present) == 1 else None)

    bpo_vals = sorted(int(x) for x in role_df["balls_per_over"].dropna().unique())
    eff_bpo = bpo_vals[0] if len(bpo_vals) == 1 else None
    overs_lim = 20 if eff_fg == "T20" else (50 if eff_fg == "ODI_LA" else None)

    return eff_fmt, eff_fg, formats_included, eff_gender, eff_bpo, overs_lim


def _build_batting_empty_profile(
    player_id: str,
    name: str,
    unique_name: str,
    prov_scope: str,
    canonical_format: Optional[str],
    eff_fg: str,
    gender: Optional[str],
    eff_bpo: Optional[int],
    overs_lim: Optional[int],
    scans_executed: int,
) -> BattingDNAProfile:
    phase_fw: Literal["white_ball_overs", "red_ball_overs"] = (
        "red_ball_overs" if eff_fg == "Test_FC" else "white_ball_overs"
    )
    ins = "insufficient_data"

    def m_empty(unit: str, den_label: str, kind: MetricKind, defn: str) -> DNAMetricValue:
        return _metric(None if kind == "derived" else 0, unit, 0, den_label, kind, ins, defn)

    scoring = BattingScoringProfile(
        total_runs=m_empty("runs", "innings batted", "measured", "Total runs scored off the bat across filtered innings."),
        balls_faced=m_empty("balls", "innings batted", "measured", "Legal and no-ball deliveries faced (excludes wides)."),
        innings_batted=m_empty("innings", "eligible innings", "measured", "Distinct innings participated as batter, non-striker, or dismissed player."),
        dismissals=m_empty("dismissals", "innings batted", "measured", "Dismissals excluding retired hurt and retired not out."),
        not_outs=m_empty("innings", "innings batted", "measured", "Innings batted without dismissal."),
        highest_score=DNAMetricValue(value=None, unit="runs", denominator=0, denominator_label="innings batted", metric_kind="measured", data_status=ins, definition="Highest single-innings score."),
        batting_average=m_empty("runs/dismissal", "dismissals", "derived", "Total runs divided by dismissals."),
        strike_rate=m_empty("runs/100 balls", "balls faced", "derived", "Runs per 100 balls faced."),
        boundary_pct=m_empty("pct", "balls faced", "derived", "Percentage of balls faced hit for fours or sixes."),
        dot_ball_pct=m_empty("pct", "balls faced", "derived", "Percentage of balls faced yielding 0 batter runs."),
        boundary_runs=m_empty("runs", "total runs", "measured", "Runs scored strictly from 4s and 6s."),
        boundary_runs_pct=m_empty("pct", "total runs", "derived", "Share of total runs coming from boundaries."),
        running_runs=m_empty("runs", "total runs", "measured", "Runs accumulated through running (1s, 2s, 3s, overthrows)."),
        running_runs_pct=m_empty("pct", "total runs", "derived", "Share of total runs accumulated via running between wickets."),
        strike_rotation_pct=m_empty("pct", "non-boundary balls faced", "derived", "Percentage of non-boundary balls rotated for 1, 2, or 3 runs."),
        run_distribution=[],
    )
    progression = BattingProgressionProfile(
        phase_framework=phase_fw,
        phases=[],
        innings_entry_progression=[],
        innings_number_splits=[] if eff_fg == "Test_FC" else None,
    )
    consistency = BattingConsistencyProfile(
        innings_denominator=0,
        active_batted_innings=0,
        zero_ball_non_striker_innings=0,
        median_runs_per_innings=m_empty("runs", "innings batted", "derived", "Median innings score."),
        std_dev_runs_per_innings=m_empty("runs", "innings batted", "derived", "Sample standard deviation (ddof=1) of innings scores."),
        iqr_runs_per_innings=m_empty("runs", "innings batted", "derived", "Interquartile range (P75 - P25) of innings scores."),
        thirty_plus_count=0,
        thirty_plus_frequency_pct=m_empty("pct", "innings batted", "derived", "Percentage of innings with score >= 30 runs."),
        fifty_plus_count=0,
        fifties_50_to_99_count=0,
        fifty_plus_frequency_pct=m_empty("pct", "innings batted", "derived", "Percentage of innings with score >= 50 runs."),
        hundred_plus_count=0,
        hundred_plus_frequency_pct=m_empty("pct", "innings batted", "derived", "Percentage of innings with score >= 100 runs."),
        duck_count=0,
        duck_frequency_pct=m_empty("pct", "innings batted", "derived", "Percentage of innings ending in dismissal for 0 runs."),
        not_out_count=0,
        not_out_frequency_pct=m_empty("pct", "innings batted", "derived", "Percentage of innings finishing not out."),
        consecutive_scoring_trends=ConsecutiveScoringTrends(
            innings_analyzed=0,
            max_consecutive_30_plus=0,
            max_consecutive_50_plus=0,
            current_30_plus_streak=0,
            recent_form_status="insufficient_data",
            data_status=ins,
        ),
    )
    return BattingDNAProfile(
        player_id=player_id,
        name=name,
        unique_name=unique_name,
        scope=prov_scope,
        canonical_format=canonical_format,
        format_group=eff_fg,
        formats_included=[],
        gender=gender,
        balls_per_over=eff_bpo,
        scheduled_overs_limit=overs_lim,
        is_multi_innings_format=(eff_fg == "Test_FC"),
        data_status=ins,
        status_reason="No recorded batting deliveries match the requested filters.",
        sample_warning="Insufficient data: 0 innings batted for the selected filters.",
        scoring_profile=scoring,
        scoring_progression=progression,
        consistency_profile=consistency,
        unsupported_metrics=BATTING_UNSUPPORTED_METRICS,
    )


def build_batting_dna_profile(
    player_id: str,
    p_row: Optional[pd.Series] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str] = None,
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    use_cache: bool = True,
) -> tuple[BattingDNAProfile, int, bool]:
    """Compute structured Batting DNA profile reusing D.1 single-scan context."""
    from src.analytics.data_loader import is_universal_scope

    use_uni_hint = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    prov_scope_hint = "universal" if use_uni_hint else "ipl"
    tables_hint = UNIVERSAL_TABLES if use_uni_hint else PROCESSED_TABLES
    cache_key = (
        str(tables_hint["deliveries"]),
        str(tables_hint["matches"]),
        player_id,
        prov_scope_hint,
        canonical_format,
        format_group,
        gender,
        competition,
        competition_tier,
        team_type,
        include_domestic,
        season,
        venue_id,
        opponent_team_id,
        include_super_over,
    )
    if use_cache:
        with _PROFILE_CACHE_LOCK:
            cached = _BATTING_DNA_CACHE.get(cache_key)
            if cached is not None:
                _BATTING_DNA_CACHE.move_to_end(cache_key)
                return cached, 0, True

    ctx: PlayerDNAContext = load_player_dna_context(
        player_id=player_id,
        p_row=p_row,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    eff_fmt, eff_fg, formats_included, eff_gender, eff_bpo, overs_lim = _resolve_cohort_or_raise(
        ctx.bat_df, canonical_format, format_group, gender
    )

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id

    bat_df = ctx.bat_df
    if bat_df.empty:
        profile = _build_batting_empty_profile(
            player_id=player_id,
            name=player_name,
            unique_name=player_uniq,
            prov_scope=ctx.prov_scope,
            canonical_format=eff_fmt,
            eff_fg=eff_fg,
            gender=eff_gender,
            eff_bpo=eff_bpo,
            overs_lim=overs_lim,
            scans_executed=ctx.scans_executed,
        )
        if use_cache:
            with _PROFILE_CACHE_LOCK:
                _BATTING_DNA_CACHE[cache_key] = profile
                _BATTING_DNA_CACHE.move_to_end(cache_key)
                while len(_BATTING_DNA_CACHE) > _PROFILE_CACHE_MAX_SIZE:
                    _BATTING_DNA_CACHE.popitem(last=False)
        return profile, ctx.scans_executed, ctx.cache_hit

    # 1. Core career and phase aggregations via existing Phase 3 batting calculators
    bat_agg = _aggregate_batting(
        bat_df,
        group_by_phase=False,
        universal=ctx.use_uni,
        threshold_group=eff_fg,
        players_df=ctx.players_lookup,
    )
    bat_ph_agg = _aggregate_batting(
        bat_df,
        group_by_phase=True,
        universal=ctx.use_uni,
        threshold_group=eff_fg,
        players_df=ctx.players_lookup,
    )
    row = bat_agg[bat_agg["player_id"] == player_id].iloc[0]

    innings_batted = int(row["innings_batted"])
    total_runs = int(row["runs"])
    balls_faced = int(row["balls_faced"])
    dismissals = int(row["dismissals"])
    not_outs = int(row["not_outs"])
    highest_score = int(row["highest_score"])
    fours = int(row["fours"])
    sixes = int(row["sixes"])
    dot_balls = int(row["dot_balls"])
    boundary_runs = int(row["boundary_runs"])
    running_runs = total_runs - boundary_runs
    is_low_sample = bool(row["is_low_sample"])
    sample_warning = None if pd.isna(row["sample_warning"]) else str(row["sample_warning"])
    overall_status: DataStatus = "low_sample" if is_low_sample else "available"

    # 2. Exact ball-by-ball outcome breakdown (0s, 1s, 2s, 3s, 4s, 6s, other)
    striker_balls = bat_df[(bat_df["batter_id"] == player_id) & (bat_df["extras_wides"] == 0)]
    counts_by_runs = striker_balls["runs_batter"].value_counts().to_dict()
    singles = int(counts_by_runs.get(1, 0))
    twos = int(counts_by_runs.get(2, 0))
    threes = int(counts_by_runs.get(3, 0))
    other_cnt = int(sum(cnt for r_val, cnt in counts_by_runs.items() if int(r_val) not in (0, 1, 2, 3, 4, 6)))
    other_runs = int(
        sum(int(r_val) * int(cnt) for r_val, cnt in counts_by_runs.items() if int(r_val) not in (0, 1, 2, 3, 4, 6))
    )
    non_boundary_balls = max(0, balls_faced - fours - sixes)

    run_dist: list[ScoringOutcomeBucket] = []
    for label, cnt, runs_c in (
        ("0s (Dots)", dot_balls, 0),
        ("1s (Singles)", singles, singles),
        ("2s (Twos)", twos, 2 * twos),
        ("3s (Threes)", threes, 3 * threes),
        ("4s (Fours)", fours, 4 * fours),
        ("6s (Sixes)", sixes, 6 * sixes),
        ("Other (5s/7s)", other_cnt, other_runs),
    ):
        if label == "Other (5s/7s)" and cnt == 0:
            continue
        run_dist.append(
            ScoringOutcomeBucket(
                outcome=label,
                count=cnt,
                runs_contributed=runs_c,
                pct_of_balls_faced=_round_opt(cnt, balls_faced, 100.0),
                pct_of_runs=_round_opt(runs_c, total_runs, 100.0),
            )
        )

    scoring_profile = BattingScoringProfile(
        total_runs=_metric(total_runs, "runs", innings_batted, "innings batted", "measured", overall_status, "Total runs scored off the bat across filtered innings."),
        balls_faced=_metric(balls_faced, "balls", innings_batted, "innings batted", "measured", overall_status, "Deliveries faced as striker excluding wides."),
        innings_batted=_metric(innings_batted, "innings", innings_batted, "innings batted", "measured", overall_status, "Distinct innings appeared as batter, non-striker, or dismissed."),
        dismissals=_metric(dismissals, "dismissals", innings_batted, "innings batted", "measured", overall_status, "Official dismissals excluding retired hurt / retired not out."),
        not_outs=_metric(not_outs, "innings", innings_batted, "innings batted", "measured", overall_status, "Innings batted without dismissal."),
        highest_score=_metric(highest_score, "runs", innings_batted, "innings batted", "measured", overall_status, "Highest individual score recorded in an innings."),
        batting_average=_metric(
            _round_opt(total_runs, dismissals),
            "runs/dismissal",
            dismissals,
            "dismissals",
            "derived",
            "insufficient_data" if dismissals == 0 else overall_status,
            "Total runs divided by dismissals.",
        ),
        strike_rate=_metric(
            _round_opt(total_runs, balls_faced, 100.0),
            "runs/100 balls",
            balls_faced,
            "balls faced",
            "derived",
            "insufficient_data" if balls_faced == 0 else overall_status,
            "Runs per 100 balls faced.",
        ),
        boundary_pct=_metric(
            _round_opt(fours + sixes, balls_faced, 100.0),
            "pct",
            balls_faced,
            "balls faced",
            "derived",
            "insufficient_data" if balls_faced == 0 else overall_status,
            "Percentage of balls faced resulting in a 4 or 6.",
        ),
        dot_ball_pct=_metric(
            _round_opt(dot_balls, balls_faced, 100.0),
            "pct",
            balls_faced,
            "balls faced",
            "derived",
            "insufficient_data" if balls_faced == 0 else overall_status,
            "Percentage of balls faced with 0 batter runs.",
        ),
        boundary_runs=_metric(boundary_runs, "runs", total_runs, "total runs", "measured", overall_status, "Runs scored via 4s and 6s."),
        boundary_runs_pct=_metric(
            _round_opt(boundary_runs, total_runs, 100.0),
            "pct",
            total_runs,
            "total runs",
            "derived",
            "insufficient_data" if total_runs == 0 else overall_status,
            "Percentage of total runs scored from boundaries.",
        ),
        running_runs=_metric(running_runs, "runs", total_runs, "total runs", "measured", overall_status, "Runs scored by running between wickets (non-boundary batter runs)."),
        running_runs_pct=_metric(
            _round_opt(running_runs, total_runs, 100.0),
            "pct",
            total_runs,
            "total runs",
            "derived",
            "insufficient_data" if total_runs == 0 else overall_status,
            "Percentage of total runs scored via running between wickets.",
        ),
        strike_rotation_pct=_metric(
            _round_opt(singles + twos + threes, non_boundary_balls, 100.0),
            "pct",
            non_boundary_balls,
            "non-boundary balls faced",
            "derived",
            "insufficient_data" if non_boundary_balls == 0 else overall_status,
            "Percentage of non-boundary balls rotated for 1, 2, or 3 runs.",
        ),
        run_distribution=run_dist,
    )

    # 3. Format-aware phase breakdown
    phase_fw: Literal["white_ball_overs", "red_ball_overs"] = (
        "red_ball_overs" if eff_fg == "Test_FC" else "white_ball_overs"
    )
    base_phases = list(RED_BALL_BASE_PHASES if eff_fg == "Test_FC" else WHITE_BALL_BASE_PHASES)
    ph_lookup: dict[str, pd.Series] = {}
    if not bat_ph_agg.empty:
        ph_sub = bat_ph_agg[bat_ph_agg["player_id"] == player_id]
        for _, pr in ph_sub.iterrows():
            ph_name = str(pr["phase"])
            ph_lookup[ph_name] = pr
            if eff_fg != "Test_FC" and ph_name in OPTIONAL_LIMITED_PHASES and ph_name not in base_phases:
                base_phases.append(ph_name)

    phase_items: list[BattingPhaseDNAItem] = []
    for ph in base_phases:
        pr = ph_lookup.get(ph)
        if pr is None:
            phase_items.append(
                BattingPhaseDNAItem(
                    phase=ph,
                    innings_batted=0,
                    runs=0,
                    balls_faced=0,
                    dismissals=0,
                    fours=0,
                    sixes=0,
                    dot_balls=0,
                    is_low_sample=True,
                    sample_warning="No deliveries recorded in this phase.",
                    data_status="insufficient_data",
                )
            )
            continue
        ph_runs = int(pr["runs"])
        ph_low = bool(pr["is_low_sample"])
        phase_items.append(
            BattingPhaseDNAItem(
                phase=ph,
                innings_batted=int(pr["innings_batted"]),
                runs=ph_runs,
                balls_faced=int(pr["balls_faced"]),
                dismissals=int(pr["dismissals"]),
                fours=int(pr["fours"]),
                sixes=int(pr["sixes"]),
                dot_balls=int(pr["dot_balls"]),
                average=None if pd.isna(pr["average"]) else float(pr["average"]),
                strike_rate=None if pd.isna(pr["strike_rate"]) else float(pr["strike_rate"]),
                boundary_pct=None if pd.isna(pr["boundary_ball_pct"]) else float(pr["boundary_ball_pct"]),
                dot_pct=None if pd.isna(pr["dot_pct"]) else float(pr["dot_pct"]),
                run_share_pct=_round_opt(ph_runs, total_runs, 100.0),
                is_low_sample=ph_low,
                sample_warning=None if pd.isna(pr["sample_warning"]) else str(pr["sample_warning"]),
                data_status="low_sample" if ph_low else "available",
            )
        )

    # 4. Start-to-finish within-innings progression buckets (balls faced 1..N)
    progression_buckets: list[InningsProgressionBucket] = []
    if not striker_balls.empty:
        sb = striker_balls.sort_values(["innings_id", "delivery_seq"], kind="mergesort")
        sb = sb.assign(_ball_idx=sb.groupby("innings_id", sort=False).cumcount() + 1)

        # Map dismissals that happened while player was batter vs non-striker cleanly via cumulative balls faced in innings
        dismissed_events = bat_df[
            bat_df["is_wicket"]
            & (bat_df["player_out_id"] == player_id)
            & (~bat_df["wicket_kind"].isin(NON_DISMISSAL_WICKET_KINDS))
        ]
        inn_final_ball = sb.groupby("innings_id", sort=False)["_ball_idx"].max().to_dict()
        inn_dismissed = set(dismissed_events["innings_id"].tolist())

        bucket_specs = PACING_BUCKETS.get(eff_fg, PACING_BUCKETS["T20"])
        thresholds = get_format_thresholds(eff_fg)
        min_ph_balls = thresholds["phase_batting_balls"]

        for b_key, lo, hi, b_label in bucket_specs:
            mask = sb["_ball_idx"] >= lo if hi is None else ((sb["_ball_idx"] >= lo) & (sb["_ball_idx"] <= hi))
            b_slice = sb.loc[mask]
            if b_slice.empty:
                progression_buckets.append(
                    InningsProgressionBucket(
                        bucket_key=b_key,
                        label=b_label,
                        innings_reached=0,
                        balls_faced=0,
                        runs=0,
                        dismissals=0,
                        data_status="insufficient_data",
                    )
                )
                continue
            b_balls = len(b_slice)
            b_runs = int(b_slice["runs_batter"].sum())
            b_bounds = int(b_slice["runs_batter"].isin([4, 6]).sum())
            b_dots = int((b_slice["runs_batter"] == 0).sum())
            b_inns = int(b_slice["innings_id"].nunique())
            b_dis = sum(
                1
                for iid in inn_dismissed
                if iid in inn_final_ball
                and inn_final_ball[iid] >= lo
                and (hi is None or inn_final_ball[iid] <= hi)
            )
            progression_buckets.append(
                InningsProgressionBucket(
                    bucket_key=b_key,
                    label=b_label,
                    innings_reached=b_inns,
                    balls_faced=b_balls,
                    runs=b_runs,
                    dismissals=b_dis,
                    strike_rate=_round_opt(b_runs, b_balls, 100.0),
                    boundary_pct=_round_opt(b_bounds, b_balls, 100.0),
                    dot_pct=_round_opt(b_dots, b_balls, 100.0),
                    data_status="low_sample" if b_balls < min_ph_balls else "available",
                )
            )

    # 5. Multi-innings breakdown for Test / First-Class cricket
    innings_num_splits: Optional[list[MultiInningsSplitItem]] = None
    if eff_fg == "Test_FC":
        innings_num_splits = []
        for inn_no in sorted(int(n) for n in bat_df["innings_number"].dropna().unique()):
            sub_df = bat_df[bat_df["innings_number"] == inn_no]
            sub_agg = _aggregate_batting(
                sub_df,
                group_by_phase=False,
                universal=ctx.use_uni,
                threshold_group=eff_fg,
                players_df=ctx.players_lookup,
            )
            if sub_agg.empty:
                continue
            sr_row = sub_agg.iloc[0]
            innings_num_splits.append(
                MultiInningsSplitItem(
                    innings_number=inn_no,
                    label=f"Match Innings {inn_no}",
                    innings_count=int(sr_row["innings_batted"]),
                    runs=int(sr_row["runs"]),
                    balls_or_legal_balls=int(sr_row["balls_faced"]),
                    wickets_or_dismissals=int(sr_row["dismissals"]),
                    average=None if pd.isna(sr_row["average"]) else float(sr_row["average"]),
                    strike_rate_or_economy=None if pd.isna(sr_row["strike_rate"]) else float(sr_row["strike_rate"]),
                )
            )

    # 6. Chronological per-innings table for Consistency & Trends
    inn_meta = (
        bat_df[["innings_id", "match_id", "match_date", "innings_number"]]
        .drop_duplicates(subset=["innings_id"])
    )
    striker_inn = (
        bat_df.assign(
            _s_runs=np.where(bat_df["batter_id"] == player_id, bat_df["runs_batter"], 0),
            _s_balls=np.where((bat_df["batter_id"] == player_id) & (bat_df["extras_wides"] == 0), 1, 0),
            _s_dis=np.where(
                bat_df["is_wicket"]
                & (bat_df["player_out_id"] == player_id)
                & (~bat_df["wicket_kind"].isin(NON_DISMISSAL_WICKET_KINDS)),
                1,
                0,
            ),
        )
        .groupby("innings_id", sort=False)
        .agg(inn_runs=("_s_runs", "sum"), inn_balls=("_s_balls", "sum"), inn_dis=("_s_dis", "sum"))
        .reset_index()
    )
    inn_chron = inn_meta.merge(striker_inn, on="innings_id", how="inner").sort_values(
        ["match_date", "match_id", "innings_number", "innings_id"],
        kind="mergesort",
    )

    scores = inn_chron["inn_runs"].astype("int64")
    active_batted = int(((inn_chron["inn_balls"] > 0) | (inn_chron["inn_dis"] > 0)).sum())
    zero_ball_ns = innings_batted - active_batted

    median_val = round(float(scores.median()), 2) if innings_batted >= 1 else None
    std_val = round(float(scores.std(ddof=1)), 2) if innings_batted >= 2 else None
    iqr_val = round(float(scores.quantile(0.75) - scores.quantile(0.25)), 2) if innings_batted >= 2 else None

    cnt_30 = int((scores >= 30).sum())
    cnt_50_plus = int((scores >= 50).sum())
    cnt_100 = int((scores >= 100).sum())
    cnt_50_99 = cnt_50_plus - cnt_100
    ducks = int(((scores == 0) & (inn_chron["inn_dis"] > 0)).sum())

    # Consecutive scoring trends & trailing windows
    flags_30 = [bool(x >= 30) for x in scores.tolist()]
    flags_50 = [bool(x >= 50) for x in scores.tolist()]

    l5_runs: Optional[int] = None
    l5_avg: Optional[float] = None
    l5_sr: Optional[float] = None
    if len(inn_chron) >= 5:
        l5 = inn_chron.tail(5)
        l5_runs = int(l5["inn_runs"].sum())
        l5_dis = int(l5["inn_dis"].sum())
        l5_balls = int(l5["inn_balls"].sum())
        l5_avg = _round_opt(l5_runs, l5_dis)
        l5_sr = _round_opt(l5_runs, l5_balls, 100.0)

    l10_runs: Optional[int] = None
    l10_avg: Optional[float] = None
    l10_sr: Optional[float] = None
    if len(inn_chron) >= 10:
        l10 = inn_chron.tail(10)
        l10_runs = int(l10["inn_runs"].sum())
        l10_dis = int(l10["inn_dis"].sum())
        l10_balls = int(l10["inn_balls"].sum())
        l10_avg = _round_opt(l10_runs, l10_dis)
        l10_sr = _round_opt(l10_runs, l10_balls, 100.0)

    career_avg_val = _round_opt(total_runs, dismissals)
    form_status: Literal["above_baseline", "near_baseline", "below_baseline", "insufficient_data"] = "insufficient_data"
    if len(inn_chron) >= 10 and l5_avg is not None and career_avg_val is not None and career_avg_val > 0:
        rel_diff = (l5_avg - career_avg_val) / career_avg_val
        if rel_diff >= 0.15:
            form_status = "above_baseline"
        elif rel_diff <= -0.15:
            form_status = "below_baseline"
        else:
            form_status = "near_baseline"

    trends = ConsecutiveScoringTrends(
        innings_analyzed=innings_batted,
        max_consecutive_30_plus=_max_streak(flags_30),
        max_consecutive_50_plus=_max_streak(flags_50),
        current_30_plus_streak=_current_trailing_streak(flags_30),
        last_5_innings_runs=l5_runs,
        last_5_innings_avg=l5_avg,
        last_5_innings_sr=l5_sr,
        last_10_innings_runs=l10_runs,
        last_10_innings_avg=l10_avg,
        last_10_innings_sr=l10_sr,
        recent_form_status=form_status,
        data_status="insufficient_data" if innings_batted < 5 else overall_status,
    )

    disp_status: DataStatus = "insufficient_data" if innings_batted < 2 else overall_status
    consistency = BattingConsistencyProfile(
        innings_denominator=innings_batted,
        active_batted_innings=active_batted,
        zero_ball_non_striker_innings=zero_ball_ns,
        median_runs_per_innings=_metric(median_val, "runs", innings_batted, "innings batted", "derived", overall_status, "Median runs scored per batting innings."),
        std_dev_runs_per_innings=_metric(std_val, "runs", innings_batted, "innings batted (requires >= 2)", "derived", disp_status, "Sample standard deviation (ddof=1) of innings scores."),
        iqr_runs_per_innings=_metric(iqr_val, "runs", innings_batted, "innings batted (requires >= 2)", "derived", disp_status, "Interquartile range (75th minus 25th percentile) of innings scores."),
        thirty_plus_count=cnt_30,
        thirty_plus_frequency_pct=_metric(_round_opt(cnt_30, innings_batted, 100.0), "pct", innings_batted, "innings batted", "derived", overall_status, "Percentage of innings with 30+ runs scored."),
        fifty_plus_count=cnt_50_plus,
        fifties_50_to_99_count=cnt_50_99,
        fifty_plus_frequency_pct=_metric(_round_opt(cnt_50_plus, innings_batted, 100.0), "pct", innings_batted, "innings batted", "derived", overall_status, "Percentage of innings with 50+ runs scored (including centuries)."),
        hundred_plus_count=cnt_100,
        hundred_plus_frequency_pct=_metric(_round_opt(cnt_100, innings_batted, 100.0), "pct", innings_batted, "innings batted", "derived", overall_status, "Percentage of innings with 100+ runs scored."),
        duck_count=ducks,
        duck_frequency_pct=_metric(_round_opt(ducks, innings_batted, 100.0), "pct", innings_batted, "innings batted", "derived", overall_status, "Percentage of innings dismissed for 0 runs (excludes 0* not out)."),
        not_out_count=not_outs,
        not_out_frequency_pct=_metric(_round_opt(not_outs, innings_batted, 100.0), "pct", innings_batted, "innings batted", "derived", overall_status, "Percentage of innings finished not out."),
        consecutive_scoring_trends=trends,
    )

    profile = BattingDNAProfile(
        player_id=player_id,
        name=player_name,
        unique_name=player_uniq,
        scope=ctx.prov_scope,
        canonical_format=eff_fmt,
        format_group=eff_fg,
        formats_included=formats_included,
        gender=eff_gender,
        balls_per_over=eff_bpo,
        scheduled_overs_limit=overs_lim,
        is_multi_innings_format=(eff_fg == "Test_FC"),
        data_status=overall_status,
        status_reason=sample_warning,
        sample_warning=sample_warning,
        scoring_profile=scoring_profile,
        scoring_progression=BattingProgressionProfile(
            phase_framework=phase_fw,
            phases=phase_items,
            innings_entry_progression=progression_buckets,
            innings_number_splits=innings_num_splits,
        ),
        consistency_profile=consistency,
        unsupported_metrics=BATTING_UNSUPPORTED_METRICS,
    )

    if use_cache:
        with _PROFILE_CACHE_LOCK:
            _BATTING_DNA_CACHE[cache_key] = profile
            _BATTING_DNA_CACHE.move_to_end(cache_key)
            while len(_BATTING_DNA_CACHE) > _PROFILE_CACHE_MAX_SIZE:
                _BATTING_DNA_CACHE.popitem(last=False)

    return profile, ctx.scans_executed, ctx.cache_hit


def _build_bowling_empty_profile(
    player_id: str,
    name: str,
    unique_name: str,
    prov_scope: str,
    canonical_format: Optional[str],
    eff_fg: str,
    gender: Optional[str],
    eff_bpo: Optional[int],
    overs_lim: Optional[int],
) -> BowlingDNAProfile:
    phase_fw: Literal["white_ball_overs", "red_ball_overs"] = (
        "red_ball_overs" if eff_fg == "Test_FC" else "white_ball_overs"
    )
    ins: DataStatus = "insufficient_data"

    def m_empty(val: Optional[Union[float, int, str]], unit: str, den_label: str, kind: MetricKind, defn: str) -> DNAMetricValue:
        return _metric(val, unit, 0, den_label, kind, ins, defn)

    core = BowlingCoreProfile(
        overs=m_empty("0.0", "overs", "legal balls", "derived", "Overs bowled using format balls_per_over (5 for Hundred, 6 otherwise)."),
        legal_balls=m_empty(0, "balls", "innings bowled", "measured", "Legal deliveries bowled excluding wides and no-balls."),
        deliveries_bowled=m_empty(0, "deliveries", "innings bowled", "measured", "Total deliveries bowled including wides and no-balls."),
        runs_conceded=m_empty(0, "runs", "innings bowled", "measured", "Runs charged to bowler (batter runs + wides + no-balls; excludes byes, leg-byes, penalty)."),
        wickets=m_empty(0, "wickets", "innings bowled", "measured", "Bowler-credited wickets (bowled, caught, caught & bowled, lbw, stumped, hit wicket)."),
        bowling_average=m_empty(None, "runs/wicket", "wickets", "derived", "Runs conceded per bowler-credited wicket."),
        economy_rate=m_empty(None, "runs/over", "decimal overs", "derived", "Runs conceded per over (5-ball aware in Hundred)."),
        bowling_strike_rate=m_empty(None, "balls/wicket", "wickets", "derived", "Legal balls bowled per bowler-credited wicket."),
        dot_ball_pct=m_empty(None, "pct", "legal balls", "derived", "Percentage of legal deliveries conceding 0 total runs."),
        boundary_conceded_pct=m_empty(None, "pct", "legal balls", "derived", "Percentage of legal balls struck for bat fours or sixes."),
        boundary_runs_conceded_pct=m_empty(None, "pct", "runs conceded", "derived", "Share of bowler runs conceded coming from bat boundaries."),
        wicket_frequency_pct=m_empty(None, "pct", "legal balls", "derived", "Percentage of legal deliveries resulting in a bowler wicket."),
        wickets_per_innings=m_empty(None, "wickets/innings", "innings bowled", "derived", "Average wickets taken per bowling innings."),
        extras_breakdown=BowlingExtrasBreakdown(
            wides=0,
            wide_runs=0,
            noballs=0,
            noball_runs=0,
            byes_in_overs=0,
            legbyes_in_overs=0,
            penalty_in_overs=0,
            fours_conceded=0,
            sixes_conceded=0,
        ),
    )
    consistency = BowlingConsistencyProfile(
        innings_bowled=0,
        full_over_spells=0,
        excluded_partial_spells=0,
        economy_std_dev=m_empty(None, "runs/over", "full-over spells", "derived", "Sample standard deviation of spell economy rates across spells >= 1 full over."),
        median_economy=m_empty(None, "runs/over", "full-over spells", "derived", "Median spell economy rate across spells >= 1 full over."),
        wicket_taking_innings_count=0,
        wicket_taking_innings_pct=m_empty(None, "pct", "innings bowled", "derived", "Percentage of bowling innings with >= 1 bowler wicket."),
        wicketless_innings_count=0,
        maiden_overs_count=0,
        maiden_overs_pct=m_empty(None, "pct", "decimal overs", "derived", "Percentage of bowled overs conceded with 0 bowler runs."),
        best_bowling_figures=m_empty(None, "W/R", "innings bowled", "measured", "Best single-innings bowling figures (most wickets, fewest runs conceded)."),
        two_plus_wickets_count=0,
        three_plus_wickets_count=0,
        three_wicket_innings_pct=m_empty(None, "pct", "innings bowled", "derived", "Percentage of innings with >= 3 bowler wickets."),
        four_plus_wickets_count=0,
        four_wicket_innings_pct=m_empty(None, "pct", "innings bowled", "derived", "Percentage of innings with >= 4 bowler wickets."),
        five_plus_wickets_count=0,
        five_wicket_innings_pct=m_empty(None, "pct", "innings bowled", "derived", "Percentage of innings with >= 5 bowler wickets."),
    )
    return BowlingDNAProfile(
        player_id=player_id,
        name=name,
        unique_name=unique_name,
        scope=prov_scope,
        canonical_format=canonical_format,
        format_group=eff_fg,
        formats_included=[],
        gender=gender,
        balls_per_over=eff_bpo,
        scheduled_overs_limit=overs_lim,
        is_multi_innings_format=(eff_fg == "Test_FC"),
        phase_framework=phase_fw,
        data_status=ins,
        status_reason="No recorded bowling deliveries match the requested filters.",
        sample_warning="Insufficient data: 0 innings bowled for the selected filters.",
        bowling_profile=core,
        phase_analysis=[],
        consistency_profile=consistency,
        innings_number_splits=[] if eff_fg == "Test_FC" else None,
        unsupported_metrics=BOWLING_UNSUPPORTED_METRICS,
    )


def build_bowling_dna_profile(
    player_id: str,
    p_row: Optional[pd.Series] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str] = None,
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    use_cache: bool = True,
) -> tuple[BowlingDNAProfile, int, bool]:
    """Compute structured Bowling DNA profile reusing D.1 single-scan context."""
    from src.analytics.data_loader import is_universal_scope

    use_uni_hint = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    prov_scope_hint = "universal" if use_uni_hint else "ipl"
    tables_hint = UNIVERSAL_TABLES if use_uni_hint else PROCESSED_TABLES
    cache_key = (
        str(tables_hint["deliveries"]),
        str(tables_hint["matches"]),
        player_id,
        prov_scope_hint,
        canonical_format,
        format_group,
        gender,
        competition,
        competition_tier,
        team_type,
        include_domestic,
        season,
        venue_id,
        opponent_team_id,
        include_super_over,
    )
    if use_cache:
        with _PROFILE_CACHE_LOCK:
            cached = _BOWLING_DNA_CACHE.get(cache_key)
            if cached is not None:
                _BOWLING_DNA_CACHE.move_to_end(cache_key)
                return cached, 0, True

    ctx: PlayerDNAContext = load_player_dna_context(
        player_id=player_id,
        p_row=p_row,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    eff_fmt, eff_fg, formats_included, eff_gender, eff_bpo, overs_lim = _resolve_cohort_or_raise(
        ctx.bowl_df, canonical_format, format_group, gender
    )

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id
    phase_fw: Literal["white_ball_overs", "red_ball_overs"] = (
        "red_ball_overs" if eff_fg == "Test_FC" else "white_ball_overs"
    )

    bowl_df = ctx.bowl_df
    if bowl_df.empty:
        profile = _build_bowling_empty_profile(
            player_id=player_id,
            name=player_name,
            unique_name=player_uniq,
            prov_scope=ctx.prov_scope,
            canonical_format=eff_fmt,
            eff_fg=eff_fg,
            gender=eff_gender,
            eff_bpo=eff_bpo,
            overs_lim=overs_lim,
        )
        if use_cache:
            with _PROFILE_CACHE_LOCK:
                _BOWLING_DNA_CACHE[cache_key] = profile
                _BOWLING_DNA_CACHE.move_to_end(cache_key)
                while len(_BOWLING_DNA_CACHE) > _PROFILE_CACHE_MAX_SIZE:
                    _BOWLING_DNA_CACHE.popitem(last=False)
        return profile, ctx.scans_executed, ctx.cache_hit

    default_bpo = eff_bpo or (5 if eff_fmt == "Hundred" else 6)

    # 1. Core career and phase aggregations via existing Phase 3 bowling calculators
    bowl_agg = _aggregate_bowling(
        bowl_df,
        group_by_phase=False,
        universal=ctx.use_uni,
        threshold_group=eff_fg,
        balls_per_over=default_bpo,
        players_df=ctx.players_lookup,
    )
    bowl_ph_agg = _aggregate_bowling(
        bowl_df,
        group_by_phase=True,
        universal=ctx.use_uni,
        threshold_group=eff_fg,
        balls_per_over=default_bpo,
        players_df=ctx.players_lookup,
    )
    row = bowl_agg[bowl_agg["player_id"] == player_id].iloc[0]

    innings_bowled = int(row["innings_bowled"])
    deliveries_bowled = int(row["deliveries_bowled"])
    legal_balls = int(row["legal_balls"])
    overs_str = str(row["overs"])
    runs_conceded = int(row["runs_conceded"])
    wickets = int(row["wickets"])
    maidens = int(row["maidens"])
    dot_balls = int(row["dot_balls"])
    wides_cnt = int(row["wides"])
    noballs_cnt = int(row["noballs"])
    economy_val = None if pd.isna(row["economy"]) else float(row["economy"])
    avg_val = None if pd.isna(row["bowling_average"]) else float(row["bowling_average"])
    sr_val = None if pd.isna(row["bowling_strike_rate"]) else float(row["bowling_strike_rate"])
    dot_pct_val = None if pd.isna(row["dot_pct"]) else float(row["dot_pct"])
    is_low_sample = bool(row["is_low_sample"])
    sample_warning = None if pd.isna(row["sample_warning"]) else str(row["sample_warning"])
    overall_status: DataStatus = "low_sample" if is_low_sample else "available"

    # 2. Extras & boundary concession computations (handling byes/legbyes/penalty cleanly)
    wide_runs = int(bowl_df["extras_wides"].sum())
    noball_runs = int(bowl_df["extras_noballs"].sum())
    byes_runs = int(bowl_df["extras_byes"].sum()) if "extras_byes" in bowl_df.columns else 0
    legbyes_runs = int(bowl_df["extras_legbyes"].sum()) if "extras_legbyes" in bowl_df.columns else 0
    penalty_runs = int(bowl_df["extras_penalty"].sum()) if "extras_penalty" in bowl_df.columns else 0

    fours_conceded = int((bowl_df["runs_batter"] == 4).sum())
    sixes_conceded = int((bowl_df["runs_batter"] == 6).sum())
    boundary_runs_conceded = (4 * fours_conceded) + (6 * sixes_conceded)

    bpo_col = bowl_df["balls_per_over"].fillna(default_bpo).astype("float64")
    decimal_overs_total = float(
        np.where(bowl_df["is_legal_delivery"], 1.0 / bpo_col, 0.0).sum()
    )

    core = BowlingCoreProfile(
        overs=_metric(overs_str, "overs", legal_balls, "legal balls", "derived", overall_status, "Overs bowled computed from per-match balls_per_over (5 for Hundred, 6 otherwise)."),
        legal_balls=_metric(legal_balls, "balls", innings_bowled, "innings bowled", "measured", overall_status, "Legal deliveries bowled excluding wides and no-balls."),
        deliveries_bowled=_metric(deliveries_bowled, "deliveries", innings_bowled, "innings bowled", "measured", overall_status, "All deliveries bowled including wides and no-balls."),
        runs_conceded=_metric(runs_conceded, "runs", innings_bowled, "innings bowled", "measured", overall_status, "Runs charged to bowler (batter runs + wides + no-balls; excludes byes, leg-byes, penalty)."),
        wickets=_metric(wickets, "wickets", innings_bowled, "innings bowled", "measured", overall_status, "Bowler-credited wickets (bowled, caught, caught & bowled, lbw, stumped, hit wicket)."),
        bowling_average=_metric(
            avg_val,
            "runs/wicket",
            wickets,
            "wickets",
            "derived",
            "insufficient_data" if wickets == 0 else overall_status,
            "Runs conceded per bowler-credited wicket.",
        ),
        economy_rate=_metric(
            economy_val,
            "runs/over",
            round(decimal_overs_total, 2),
            "decimal overs",
            "derived",
            "insufficient_data" if legal_balls == 0 else overall_status,
            "Runs conceded per over using exact format balls_per_over.",
        ),
        bowling_strike_rate=_metric(
            sr_val,
            "balls/wicket",
            wickets,
            "wickets",
            "derived",
            "insufficient_data" if wickets == 0 else overall_status,
            "Legal balls bowled per bowler-credited wicket.",
        ),
        dot_ball_pct=_metric(
            dot_pct_val,
            "pct",
            legal_balls,
            "legal balls",
            "derived",
            "insufficient_data" if legal_balls == 0 else overall_status,
            "Percentage of legal deliveries yielding 0 total runs.",
        ),
        boundary_conceded_pct=_metric(
            _round_opt(fours_conceded + sixes_conceded, legal_balls, 100.0),
            "pct",
            legal_balls,
            "legal balls",
            "derived",
            "insufficient_data" if legal_balls == 0 else overall_status,
            "Percentage of legal balls struck for bat fours or sixes (excludes boundary byes/legbyes/wides).",
        ),
        boundary_runs_conceded_pct=_metric(
            _round_opt(boundary_runs_conceded, runs_conceded, 100.0),
            "pct",
            runs_conceded,
            "runs conceded",
            "derived",
            "insufficient_data" if runs_conceded == 0 else overall_status,
            "Share of bowler runs conceded coming from bat fours and sixes.",
        ),
        wicket_frequency_pct=_metric(
            _round_opt(wickets, legal_balls, 100.0),
            "pct",
            legal_balls,
            "legal balls",
            "derived",
            "insufficient_data" if legal_balls == 0 else overall_status,
            "Percentage of legal deliveries resulting in a bowler-credited wicket.",
        ),
        wickets_per_innings=_metric(
            _round_opt(wickets, innings_bowled),
            "wickets/innings",
            innings_bowled,
            "innings bowled",
            "derived",
            overall_status,
            "Average bowler-credited wickets per bowling innings.",
        ),
        extras_breakdown=BowlingExtrasBreakdown(
            wides=wides_cnt,
            wide_runs=wide_runs,
            noballs=noballs_cnt,
            noball_runs=noball_runs,
            byes_in_overs=byes_runs,
            legbyes_in_overs=legbyes_runs,
            penalty_in_overs=penalty_runs,
            fours_conceded=fours_conceded,
            sixes_conceded=sixes_conceded,
        ),
    )

    # 3. Format-aware bowling phase analysis
    base_phases = list(RED_BALL_BASE_PHASES if eff_fg == "Test_FC" else WHITE_BALL_BASE_PHASES)
    ph_lookup: dict[str, pd.Series] = {}
    if not bowl_ph_agg.empty:
        ph_sub = bowl_ph_agg[bowl_ph_agg["player_id"] == player_id]
        for _, pr in ph_sub.iterrows():
            ph_name = str(pr["phase"])
            ph_lookup[ph_name] = pr
            if eff_fg != "Test_FC" and ph_name in OPTIONAL_LIMITED_PHASES and ph_name not in base_phases:
                base_phases.append(ph_name)

    ph_bound_map = (
        bowl_df.assign(
            _four_c=(bowl_df["runs_batter"] == 4).astype("int32"),
            _six_c=(bowl_df["runs_batter"] == 6).astype("int32"),
            _is_bound=bowl_df["runs_batter"].isin([4, 6]).astype("int32"),
        )
        .groupby("phase", sort=False)
        .agg(
            fours_c=("_four_c", "sum"),
            sixes_c=("_six_c", "sum"),
            bounds_c=("_is_bound", "sum"),
        )
        .to_dict("index")
    )

    phase_items: list[BowlingPhaseDNAItem] = []
    for ph in base_phases:
        pr = ph_lookup.get(ph)
        if pr is None:
            phase_items.append(
                BowlingPhaseDNAItem(
                    phase=ph,
                    innings_bowled=0,
                    legal_balls=0,
                    overs="0.0",
                    runs_conceded=0,
                    wickets=0,
                    dot_balls=0,
                    fours_conceded=0,
                    sixes_conceded=0,
                    is_low_sample=True,
                    sample_warning="No deliveries bowled in this phase.",
                    data_status="insufficient_data",
                )
            )
            continue
        ph_balls = int(pr["legal_balls"])
        ph_wkts = int(pr["wickets"])
        ph_low = bool(pr["is_low_sample"])
        b_info = ph_bound_map.get(ph, {"fours_c": 0, "sixes_c": 0, "bounds_c": 0})
        phase_items.append(
            BowlingPhaseDNAItem(
                phase=ph,
                innings_bowled=int(pr["innings_bowled"]),
                legal_balls=ph_balls,
                overs=str(pr["overs"]),
                runs_conceded=int(pr["runs_conceded"]),
                wickets=ph_wkts,
                dot_balls=int(pr["dot_balls"]),
                fours_conceded=int(b_info["fours_c"]),
                sixes_conceded=int(b_info["sixes_c"]),
                economy=None if pd.isna(pr["economy"]) else float(pr["economy"]),
                bowling_average=None if pd.isna(pr["bowling_average"]) else float(pr["bowling_average"]),
                bowling_strike_rate=None if pd.isna(pr["bowling_strike_rate"]) else float(pr["bowling_strike_rate"]),
                dot_pct=None if pd.isna(pr["dot_pct"]) else float(pr["dot_pct"]),
                boundary_conceded_pct=_round_opt(int(b_info["bounds_c"]), ph_balls, 100.0),
                wicket_share_pct=_round_opt(ph_wkts, wickets, 100.0),
                ball_share_pct=_round_opt(ph_balls, legal_balls, 100.0),
                is_low_sample=ph_low,
                sample_warning=None if pd.isna(pr["sample_warning"]) else str(pr["sample_warning"]),
                data_status="low_sample" if ph_low else "available",
            )
        )

    # 4. Innings-level bowling consistency & best figures
    is_legal_arr = bowl_df["is_legal_delivery"].astype("int32")
    work_b = bowl_df.assign(
        _runs_c=(bowl_df["runs_batter"] + bowl_df["extras_wides"] + bowl_df["extras_noballs"]).astype("int32"),
        _is_legal=is_legal_arr,
        _dec_ov=np.where(is_legal_arr > 0, 1.0 / bowl_df["balls_per_over"].fillna(default_bpo).astype("float64"), 0.0),
        _is_wkt=(bowl_df["is_wicket"] & bowl_df["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)).astype("int32"),
        _bpo=bowl_df["balls_per_over"].fillna(default_bpo).astype("int64"),
    )
    inn_bowl = (
        work_b.groupby(["innings_id", "match_id", "match_date", "innings_number"], sort=False)
        .agg(
            inn_legal=("_is_legal", "sum"),
            inn_dec_ov=("_dec_ov", "sum"),
            inn_runs=("_runs_c", "sum"),
            inn_wkts=("_is_wkt", "sum"),
            inn_bpo=("_bpo", "first"),
        )
        .reset_index()
        .sort_values(["match_date", "match_id", "innings_number", "innings_id"], kind="mergesort")
    )

    # Full-over spells only for economy dispersion (excludes incomplete < 1 over spells)
    full_spells = inn_bowl[inn_bowl["inn_legal"] >= inn_bowl["inn_bpo"]].copy()
    full_spells = full_spells[full_spells["inn_dec_ov"] > 0]
    full_spell_count = len(full_spells)
    excluded_partial = innings_bowled - full_spell_count

    econ_std: Optional[float] = None
    econ_med: Optional[float] = None
    if full_spell_count >= 1:
        spell_econs = full_spells["inn_runs"] / full_spells["inn_dec_ov"]
        econ_med = round(float(spell_econs.median()), 2)
        if full_spell_count >= 2:
            econ_std = round(float(spell_econs.std(ddof=1)), 2)

    wkt_inns = int((inn_bowl["inn_wkts"] >= 1).sum())
    wktless_inns = innings_bowled - wkt_inns
    two_plus = int((inn_bowl["inn_wkts"] >= 2).sum())
    three_plus = int((inn_bowl["inn_wkts"] >= 3).sum())
    four_plus = int((inn_bowl["inn_wkts"] >= 4).sum())
    five_plus = int((inn_bowl["inn_wkts"] >= 5).sum())

    # Best bowling figures: highest wickets, tie-broken by lowest runs_conceded, then latest match
    best_row = inn_bowl.sort_values(["inn_wkts", "inn_runs", "match_date"], ascending=[False, True, False]).iloc[0]
    best_w = int(best_row["inn_wkts"])
    best_r = int(best_row["inn_runs"])
    best_fig = f"{best_w}/{best_r}"

    l5_wkts: Optional[int] = None
    l5_econ: Optional[float] = None
    if len(inn_bowl) >= 5:
        l5 = inn_bowl.tail(5)
        l5_wkts = int(l5["inn_wkts"].sum())
        l5_econ = _round_opt(float(l5["inn_runs"].sum()), float(l5["inn_dec_ov"].sum()))

    l10_wkts: Optional[int] = None
    l10_econ: Optional[float] = None
    if len(inn_bowl) >= 10:
        l10 = inn_bowl.tail(10)
        l10_wkts = int(l10["inn_wkts"].sum())
        l10_econ = _round_opt(float(l10["inn_runs"].sum()), float(l10["inn_dec_ov"].sum()))

    maiden_status: DataStatus = (
        "insufficient_data" if decimal_overs_total <= 0 else overall_status
    )

    consistency = BowlingConsistencyProfile(
        innings_bowled=innings_bowled,
        full_over_spells=full_spell_count,
        excluded_partial_spells=excluded_partial,
        economy_std_dev=_metric(
            econ_std,
            "runs/over",
            full_spell_count,
            "full-over spells (>= 1 full over bowled)",
            "derived",
            "insufficient_data" if full_spell_count < 2 else overall_status,
            "Sample standard deviation of spell economy rates across complete >=1-over spells.",
        ),
        median_economy=_metric(
            econ_med,
            "runs/over",
            full_spell_count,
            "full-over spells (>= 1 full over bowled)",
            "derived",
            "insufficient_data" if full_spell_count < 1 else overall_status,
            "Median spell economy rate across complete >=1-over spells.",
        ),
        wicket_taking_innings_count=wkt_inns,
        wicket_taking_innings_pct=_metric(
            _round_opt(wkt_inns, innings_bowled, 100.0),
            "pct",
            innings_bowled,
            "innings bowled",
            "derived",
            overall_status,
            "Percentage of bowling innings with at least 1 bowler-credited wicket.",
        ),
        wicketless_innings_count=wktless_inns,
        maiden_overs_count=maidens,
        maiden_overs_pct=_metric(
            _round_opt(maidens, decimal_overs_total, 100.0),
            "pct",
            round(decimal_overs_total, 2),
            "decimal overs",
            "derived",
            maiden_status,
            "Percentage of bowled overs with 0 bowler-conceded runs (5-ball aware in Hundred).",
        ),
        best_bowling_figures=_metric(
            best_fig,
            "W/R",
            innings_bowled,
            "innings bowled",
            "measured",
            overall_status,
            "Best single-innings bowling figures (most wickets, fewest runs conceded).",
        ),
        best_bowling_wickets=best_w,
        best_bowling_runs=best_r,
        two_plus_wickets_count=two_plus,
        three_plus_wickets_count=three_plus,
        three_wicket_innings_pct=_metric(
            _round_opt(three_plus, innings_bowled, 100.0),
            "pct",
            innings_bowled,
            "innings bowled",
            "derived",
            overall_status,
            "Percentage of innings taking >= 3 bowler-credited wickets.",
        ),
        four_plus_wickets_count=four_plus,
        four_wicket_innings_pct=_metric(
            _round_opt(four_plus, innings_bowled, 100.0),
            "pct",
            innings_bowled,
            "innings bowled",
            "derived",
            overall_status,
            "Percentage of innings taking >= 4 bowler-credited wickets.",
        ),
        five_plus_wickets_count=five_plus,
        five_wicket_innings_pct=_metric(
            _round_opt(five_plus, innings_bowled, 100.0),
            "pct",
            innings_bowled,
            "innings bowled",
            "derived",
            overall_status,
            "Percentage of innings taking >= 5 bowler-credited wickets.",
        ),
        last_5_innings_wickets=l5_wkts,
        last_5_innings_economy=l5_econ,
        last_10_innings_wickets=l10_wkts,
        last_10_innings_economy=l10_econ,
    )

    # 5. Multi-innings breakdown for Test / First-Class cricket
    innings_num_splits: Optional[list[MultiInningsSplitItem]] = None
    if eff_fg == "Test_FC":
        innings_num_splits = []
        for inn_no in sorted(int(n) for n in bowl_df["innings_number"].dropna().unique()):
            sub_df = bowl_df[bowl_df["innings_number"] == inn_no]
            sub_agg = _aggregate_bowling(
                sub_df,
                group_by_phase=False,
                universal=ctx.use_uni,
                threshold_group=eff_fg,
                balls_per_over=default_bpo,
                players_df=ctx.players_lookup,
            )
            if sub_agg.empty:
                continue
            sr_row = sub_agg.iloc[0]
            innings_num_splits.append(
                MultiInningsSplitItem(
                    innings_number=inn_no,
                    label=f"Match Innings {inn_no}",
                    innings_count=int(sr_row["innings_bowled"]),
                    runs=int(sr_row["runs_conceded"]),
                    balls_or_legal_balls=int(sr_row["legal_balls"]),
                    wickets_or_dismissals=int(sr_row["wickets"]),
                    average=None if pd.isna(sr_row["bowling_average"]) else float(sr_row["bowling_average"]),
                    strike_rate_or_economy=None if pd.isna(sr_row["economy"]) else float(sr_row["economy"]),
                    overs=str(sr_row["overs"]),
                )
            )

    profile = BowlingDNAProfile(
        player_id=player_id,
        name=player_name,
        unique_name=player_uniq,
        scope=ctx.prov_scope,
        canonical_format=eff_fmt,
        format_group=eff_fg,
        formats_included=formats_included,
        gender=eff_gender,
        balls_per_over=eff_bpo,
        scheduled_overs_limit=overs_lim,
        is_multi_innings_format=(eff_fg == "Test_FC"),
        phase_framework=phase_fw,
        data_status=overall_status,
        status_reason=sample_warning,
        sample_warning=sample_warning,
        bowling_profile=core,
        phase_analysis=phase_items,
        consistency_profile=consistency,
        innings_number_splits=innings_num_splits,
        unsupported_metrics=BOWLING_UNSUPPORTED_METRICS,
    )

    if use_cache:
        with _PROFILE_CACHE_LOCK:
            _BOWLING_DNA_CACHE[cache_key] = profile
            _BOWLING_DNA_CACHE.move_to_end(cache_key)
            while len(_BOWLING_DNA_CACHE) > _PROFILE_CACHE_MAX_SIZE:
                _BOWLING_DNA_CACHE.popitem(last=False)

    return profile, ctx.scans_executed, ctx.cache_hit
