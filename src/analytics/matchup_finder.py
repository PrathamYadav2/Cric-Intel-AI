"""Phase F.2 Tactical Matchup Finder Core Analytics & Empirical Bayes Validation Layer."""

from __future__ import annotations

from collections import OrderedDict
from datetime import timedelta
from threading import Lock
from typing import Any, Iterable, Literal, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.data_loader import is_universal_scope
from src.analytics.dna_profiles import (
    DataStatus,
    MultiInningsSplitItem,
    RED_BALL_BASE_PHASES,
    UnsupportedMetricNotice,
    WHITE_BALL_BASE_PHASES,
)
from src.analytics.exploitation import (
    CORRELATION_NOTE,
    DismissalModeProfile,
    build_dismissal_mode_breakdown,
)
from src.analytics.exploitation_context import load_cohort_baseline
from src.analytics.matchup_context import (
    MAX_MATRIX_PLAYERS,
    MatchupContext,
    check_matchup_cohort_isolation,
    load_matchup_batch_context,
    load_matchup_duel_context,
    overs_string_for_context,
    resolve_team_active_players,
    verify_player_exists,
    verify_team_exists,
)
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    NON_DISMISSAL_WICKET_KINDS,
    get_format_thresholds,
)
from src.analytics.player_dna import load_player_dna_context
from src.analytics.venues import COMPLETED_NORMAL_MATCH_RULE
from src.api.schemas import AppHTTPException

_DUEL_PROFILE_CACHE_MAX = 32
_MATRIX_PROFILE_CACHE_MAX = 12
_MATCHUP_FINDER_LOCK = Lock()
_DUEL_PROFILE_CACHE: OrderedDict[tuple[Any, ...], "BatterVsBowlerDuelProfile"] = OrderedDict()

UNSUPPORTED_MATCHUP_NOTICES: list[UnsupportedMetricNotice] = [
    UnsupportedMetricNotice(
        metric_key="pace_vs_spin_splits",
        label="Pace vs. Spin & Bowling Variation Splits",
        reason=(
            "Cricsheet universal datasets (`players.parquet` and `deliveries/`) do not classify "
            "bowlers as pace or spin or store delivery variations; never fabricated."
        ),
    ),
    UnsupportedMetricNotice(
        metric_key="handedness_and_bowling_arm_splits",
        label="Batter Handedness (LHB/RHB) & Bowling Arm Splits",
        reason="Player registry (`players.parquet`) contains no batting handedness or bowling arm metadata.",
    ),
    UnsupportedMetricNotice(
        metric_key="delivery_tracking_and_conditions",
        label="Release Speed, Pitch Map, Wagon Wheel, Dew & Pitch Soil",
        reason="Ball-by-ball records lack Hawk-Eye coordinates, speeds, weather, dew, and soil telemetry.",
    ),
]

# Empirically calibrated from F.2 chronological holdout backtest across universal deliveries:
# - T20 (k=36): SR shrinkage WRMSE 46.575 beats Raw H2H (76.997) & Cohort Baseline (48.767)
# - Test_FC (k=90): SR shrinkage WRMSE 19.315 beats Raw H2H (31.411) & Cohort Baseline (19.572)
# - ODI_LA (k=60): SR shrinkage WRMSE 31.039 slightly trails Cohort Baseline (30.302) -> DISABLED
# - Dismissal prob shrinkage: Cohort Baseline slightly beats k=36/60/90 on Brier/LogLoss -> DISABLED
SHRINKAGE_VALIDATION_POLICY: dict[str, dict[str, Any]] = {
    "T20": {
        "k_balls": 36,
        "sr_shrinkage_enabled": True,
        "dismissal_shrinkage_enabled": False,
        "sr_clip": (55.0, 210.0),
        "default_cohort_sr": 124.68,
        "default_cohort_out_rate": 0.05076,
        "note": (
            "Chronological holdout backtest (n=5,895 pairs): T20 Strike Rate shrinkage (k=36) "
            "reduced WRMSE to 46.58 vs 48.77 cohort / 77.00 raw H2H. Dismissal probability shrinkage "
            "disabled because calibrated cohort baseline outperformed on Brier/Log-Loss."
        ),
    },
    "ODI_LA": {
        "k_balls": 60,
        "sr_shrinkage_enabled": False,
        "dismissal_shrinkage_enabled": False,
        "sr_clip": (40.0, 145.0),
        "default_cohort_sr": 80.92,
        "default_cohort_out_rate": 0.02598,
        "note": (
            "Chronological holdout backtest (n=1,587 pairs): ODI/List-A shrinkage (k=60) WRMSE "
            "31.04 did not beat cohort baseline 30.30; both SR and dismissal shrinkage disabled — "
            "retaining raw H2H + cohort baseline + sample confidence warnings."
        ),
    },
    "Test_FC": {
        "k_balls": 90,
        "sr_shrinkage_enabled": True,
        "dismissal_shrinkage_enabled": False,
        "sr_clip": (22.0, 95.0),
        "default_cohort_sr": 51.15,
        "default_cohort_out_rate": 0.01670,
        "note": (
            "Chronological holdout backtest (n=6,945 pairs): Test/FC Strike Rate shrinkage (k=90) "
            "reduced WRMSE to 19.32 vs 19.57 cohort / 31.41 raw H2H. Dismissal probability shrinkage "
            "disabled because calibrated cohort baseline outperformed on Brier/Log-Loss."
        ),
    },
}


def clear_matchup_finder_cache() -> None:
    """Clear matchup duel profile cache."""
    with _MATCHUP_FINDER_LOCK:
        _DUEL_PROFILE_CACHE.clear()


class MatchupMetricSummary(BaseModel):
    """Exact measured & derived matchup statistics with strict dismissal and overs attribution."""

    innings_faced: int
    balls_faced: int
    legal_balls: int
    overs: str
    balls_per_over: Optional[int] = None
    batter_runs: int
    bowler_runs_conceded: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    batting_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    dismissal_rate_pct: Optional[float] = None
    dot_ball_pct_batting: Optional[float] = None
    dot_ball_pct_bowling: Optional[float] = None
    boundary_pct: Optional[float] = None
    boundary_runs_pct: Optional[float] = None
    fours: int
    sixes: int
    boundary_runs: int
    dot_balls_batting: int
    dot_balls_bowling: int
    bowler_credited_wickets: int
    non_bowler_team_outs: int
    non_dismissals: int
    wides_conceded: int
    noballs_conceded: int
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class EmpiricalBayesMatchupEstimate(BaseModel):
    """Explicitly tagged Empirical Bayes prior-adjusted estimate separated from raw H2H stats."""

    is_estimate: bool = True
    shrinkage_policy_status: Literal["sr_enabled_dismissal_disabled", "disabled_unvalidated"]
    format_group: str
    k_balls: int
    observed_balls: int
    cohort_sr_baseline: float
    batter_prior_sr: float
    bowler_prior_sr: float
    prior_sr: float
    shrunk_sr: Optional[float] = None
    cohort_dismissal_pct_baseline: float
    shrunk_dismissal_pct: Optional[float] = None
    validation_note: str


class MatchupPhaseSplitItem(BaseModel):
    """Format-appropriate phase split for Batter vs Bowler."""

    phase: str
    innings_faced: int
    balls_faced: int
    legal_balls: int
    overs: str
    batter_runs: int
    bowler_runs_conceded: int
    bowler_wickets: int
    non_bowler_outs: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    dot_ball_pct: Optional[float] = None
    boundary_pct: Optional[float] = None
    fours: int
    sixes: int
    is_low_sample: bool
    data_status: DataStatus


class MatchupChasingSettingItem(BaseModel):
    """Batting-first (innings 1) vs chasing (innings 2) duel split."""

    split_key: Literal["batting_first", "chasing"]
    label: str
    matches_count: int
    innings_faced: int
    balls_faced: int
    legal_balls: int
    overs: str
    batter_runs: int
    bowler_runs_conceded: int
    bowler_wickets: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    dot_ball_pct: Optional[float] = None
    boundary_pct: Optional[float] = None
    data_status: DataStatus


class MatchupVenueSplitSummary(BaseModel):
    """Venue-contextualized matchup split paired with empirical ground scoring baseline."""

    venue_id: str
    venue_name: str
    duel_matches: int
    duel_balls_faced: int
    duel_legal_balls: int
    duel_overs: str
    duel_batter_runs: int
    duel_bowler_runs_conceded: int
    duel_wickets: int
    duel_sr: Optional[float] = None
    duel_economy: Optional[float] = None
    overall_duel_sr: Optional[float] = None
    overall_duel_economy: Optional[float] = None
    venue_completed_normal_matches: int
    venue_avg_1st_innings_score: Optional[float] = None
    venue_chase_win_pct: Optional[float] = None
    data_status: DataStatus


class MatchupHistoryRow(BaseModel):
    """Chronological single-match / single-innings Batter vs Bowler encounter entry."""

    match_id: str
    match_date: str
    canonical_format: Optional[str] = None
    competition: Optional[str] = None
    season: Optional[str] = None
    venue_id: Optional[str] = None
    venue_name: Optional[str] = None
    innings_number: int
    batting_team_id: Optional[str] = None
    bowling_team_id: Optional[str] = None
    balls_faced: int
    legal_balls: int
    overs: str
    batter_runs: int
    bowler_runs_conceded: int
    bowler_wickets: int
    non_bowler_outs: int
    fours: int
    sixes: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    dismissal_kinds: list[str]
    phases_faced: list[str]


class MatchupRecencySnapshot(BaseModel):
    """Trailing 24-month duel snapshot anchored to latest match date."""

    window_label: str
    matches_count: int
    balls_faced: int
    batter_runs: int
    bowler_wickets: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    data_status: DataStatus


class BatterVsBowlerDuelProfile(BaseModel):
    """Comprehensive Phase F.2 Batter vs Bowler Duel Dossier."""

    batter_id: str
    batter_name: str
    bowler_id: str
    bowler_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    formats_included: list[str]
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    is_multi_innings_format: bool
    phase_framework: Literal["white_ball_overs", "red_ball_overs"]
    data_status: DataStatus
    correlation_note: str = CORRELATION_NOTE
    summary: MatchupMetricSummary
    shrinkage_estimate: Optional[EmpiricalBayesMatchupEstimate] = None
    phase_splits: list[MatchupPhaseSplitItem]
    dismissal_modes: DismissalModeProfile
    non_bowler_out_kinds: dict[str, int]
    chasing_vs_setting: list[MatchupChasingSettingItem]
    innings_number_splits: Optional[list[MultiInningsSplitItem]] = None
    venue_comparison: Optional[MatchupVenueSplitSummary] = None
    match_history: list[MatchupHistoryRow]
    recent_24m_snapshot: MatchupRecencySnapshot
    unsupported_metrics: list[UnsupportedMetricNotice] = Field(
        default_factory=lambda: list(UNSUPPORTED_MATCHUP_NOTICES)
    )


class MatchupCandidateItem(BaseModel):
    """Single matchup row inside Bowler-vs-Lineup or Batter-vs-Attack evaluation."""

    batter_id: str
    batter_name: str
    bowler_id: str
    bowler_name: str
    innings_faced: int
    balls_faced: int
    legal_balls: int
    overs: str
    batter_runs: int
    bowler_runs_conceded: int
    bowler_wickets: int
    non_bowler_outs: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    average: Optional[float] = None
    dismissal_rate_pct: Optional[float] = None
    dot_ball_pct: Optional[float] = None
    boundary_pct: Optional[float] = None
    shrunk_sr: Optional[float] = None
    best_phase_for_bowler: Optional[str] = None
    is_low_sample: bool
    data_status: DataStatus


class BowlerVsLineupProfile(BaseModel):
    """Bowler evaluation against a batting lineup (team or custom batters list)."""

    bowler_id: str
    bowler_name: str
    batting_team_id: Optional[str] = None
    batting_team_name: Optional[str] = None
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    data_status: DataStatus
    correlation_note: str = CORRELATION_NOTE
    batters_evaluated: int
    total_balls_faced: int
    total_bowler_wickets: int
    overall_economy_vs_lineup: Optional[float] = None
    matchups: list[MatchupCandidateItem]
    unsupported_metrics: list[UnsupportedMetricNotice] = Field(
        default_factory=lambda: list(UNSUPPORTED_MATCHUP_NOTICES)
    )


class BatterVsAttackProfile(BaseModel):
    """Batter evaluation against an opposing bowling attack (team or custom bowlers list)."""

    batter_id: str
    batter_name: str
    bowling_team_id: Optional[str] = None
    bowling_team_name: Optional[str] = None
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    data_status: DataStatus
    correlation_note: str = CORRELATION_NOTE
    bowlers_evaluated: int
    total_balls_faced: int
    total_runs_scored: int
    overall_sr_vs_attack: Optional[float] = None
    matchups: list[MatchupCandidateItem]
    unsupported_metrics: list[UnsupportedMetricNotice] = Field(
        default_factory=lambda: list(UNSUPPORTED_MATCHUP_NOTICES)
    )


class MatchupMatrixCell(BaseModel):
    """Compact cell inside bounded Lineup vs Attack matrix (<= 11x11)."""

    batter_id: str
    batter_name: str
    bowler_id: str
    bowler_name: str
    balls_faced: int
    legal_balls: int
    overs: str
    batter_runs: int
    bowler_runs_conceded: int
    bowler_wickets: int
    strike_rate: Optional[float] = None
    economy_rate: Optional[float] = None
    shrunk_sr: Optional[float] = None
    is_low_sample: bool
    data_status: DataStatus


class MatrixPlayerHeader(BaseModel):
    player_id: str
    name: str


class MatchupMatrixProfile(BaseModel):
    """Bounded squad-vs-squad matchup grid (max 11 batters x 11 bowlers) in one Parquet pass."""

    batting_team_id: Optional[str] = None
    batting_team_name: Optional[str] = None
    bowling_team_id: Optional[str] = None
    bowling_team_name: Optional[str] = None
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    data_status: DataStatus
    correlation_note: str = CORRELATION_NOTE
    batters: list[MatrixPlayerHeader]
    bowlers: list[MatrixPlayerHeader]
    cells: list[MatchupMatrixCell]
    unsupported_metrics: list[UnsupportedMetricNotice] = Field(
        default_factory=lambda: list(UNSUPPORTED_MATCHUP_NOTICES)
    )


def _summarize_slice(
    df: pd.DataFrame,
    *,
    bpo: Optional[int],
    min_balls: int,
) -> MatchupMetricSummary:
    if df.empty:
        return MatchupMetricSummary(
            innings_faced=0,
            balls_faced=0,
            legal_balls=0,
            overs="0.0",
            balls_per_over=bpo,
            batter_runs=0,
            bowler_runs_conceded=0,
            fours=0,
            sixes=0,
            boundary_runs=0,
            dot_balls_batting=0,
            dot_balls_bowling=0,
            bowler_credited_wickets=0,
            non_bowler_team_outs=0,
            non_dismissals=0,
            wides_conceded=0,
            noballs_conceded=0,
            is_low_sample=True,
            sample_warning=f"Insufficient head-to-head sample (0 balls; threshold {min_balls}).",
            data_status="insufficient_data",
        )

    is_bf = df["extras_wides"] == 0
    is_legal = df["is_legal_delivery"].astype(bool)
    bpo_series = df["balls_per_over"].fillna(bpo or 6).astype("float64")
    dec_ov = float(np.where(is_legal, 1.0 / np.where(bpo_series > 0, bpo_series, 6.0), 0.0).sum())

    balls_faced = int(is_bf.sum())
    legal_balls = int(is_legal.sum())
    innings_faced = int(df["innings_id"].nunique())
    batter_runs = int(df["runs_batter"].sum())
    wides = int(df["extras_wides"].sum())
    noballs = int(df["extras_noballs"].sum())
    bowler_runs = batter_runs + wides + noballs
    fours = int((df["runs_batter"] == 4).sum())
    sixes = int((df["runs_batter"] == 6).sum())
    bdry_runs = fours * 4 + sixes * 6
    dot_bat = int((is_bf & (df["runs_batter"] == 0)).sum())
    dot_bowl = int((is_legal & (df["runs_batter"] == 0) & (df["extras_wides"] == 0) & (df["extras_noballs"] == 0)).sum())

    is_wkt = df["is_wicket"].astype(bool)
    is_target_out = is_wkt & (df["player_out_id"] == df["batter_id"])
    wk_kind = df["wicket_kind"].astype("object").fillna("").astype(str)
    bowler_wkts = int((is_target_out & wk_kind.isin(BOWLER_CREDITED_WICKET_KINDS)).sum())
    non_dism = int((is_target_out & wk_kind.isin(NON_DISMISSAL_WICKET_KINDS)).sum())
    non_bowler_outs = int((is_target_out & (~wk_kind.isin(BOWLER_CREDITED_WICKET_KINDS | NON_DISMISSAL_WICKET_KINDS))).sum())

    sr = round((batter_runs * 100.0) / balls_faced, 2) if balls_faced > 0 else None
    econ = round(bowler_runs / dec_ov, 2) if dec_ov > 0 else None
    avg = round(batter_runs / bowler_wkts, 2) if bowler_wkts > 0 else None
    bowl_sr = round(legal_balls / bowler_wkts, 2) if bowler_wkts > 0 else None
    dism_rate = round((bowler_wkts * 100.0) / balls_faced, 2) if balls_faced > 0 else None
    dot_bat_pct = round((dot_bat * 100.0) / balls_faced, 2) if balls_faced > 0 else None
    dot_bowl_pct = round((dot_bowl * 100.0) / legal_balls, 2) if legal_balls > 0 else None
    bdry_pct = round(((fours + sixes) * 100.0) / balls_faced, 2) if balls_faced > 0 else None
    bdry_runs_pct = round((bdry_runs * 100.0) / batter_runs, 2) if batter_runs > 0 else None

    is_low = balls_faced < min_balls
    status: DataStatus = "available" if not is_low else "low_sample"
    warn = f"Low sample size ({balls_faced} < {min_balls} balls threshold)" if is_low else None

    return MatchupMetricSummary(
        innings_faced=innings_faced,
        balls_faced=balls_faced,
        legal_balls=legal_balls,
        overs=overs_string_for_context(legal_balls, dec_ov, bpo),
        balls_per_over=bpo,
        batter_runs=batter_runs,
        bowler_runs_conceded=bowler_runs,
        strike_rate=sr,
        economy_rate=econ,
        batting_average=avg,
        bowling_strike_rate=bowl_sr,
        dismissal_rate_pct=dism_rate,
        dot_ball_pct_batting=dot_bat_pct,
        dot_ball_pct_bowling=dot_bowl_pct,
        boundary_pct=bdry_pct,
        boundary_runs_pct=bdry_runs_pct,
        fours=fours,
        sixes=sixes,
        boundary_runs=bdry_runs,
        dot_balls_batting=dot_bat,
        dot_balls_bowling=dot_bowl,
        bowler_credited_wickets=bowler_wkts,
        non_bowler_team_outs=non_bowler_outs,
        non_dismissals=non_dism,
        wides_conceded=wides,
        noballs_conceded=noballs,
        is_low_sample=is_low,
        sample_warning=warn,
        data_status=status,
    )


def compute_empirical_bayes_matchup_estimate(
    *,
    batter_id: str,
    bowler_id: str,
    observed_balls: int,
    observed_runs: int,
    observed_bowler_wickets: int,
    scope: str,
    canonical_format: Optional[str],
    format_group: str,
    gender: Optional[str],
    include_domestic: Optional[bool],
) -> EmpiricalBayesMatchupEstimate:
    """Compute Empirical Bayes prior & shrunk SR strictly following F.2 backtest validation policy."""
    policy = SHRINKAGE_VALIDATION_POLICY.get(format_group, SHRINKAGE_VALIDATION_POLICY["T20"])
    k_balls = int(policy["k_balls"])
    sr_lo, sr_hi = policy["sr_clip"]

    baseline = load_cohort_baseline(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        include_domestic=include_domestic,
    )
    coh_sr_raw = baseline.overall_batting.get("run_rate", (None, None))[0]
    bpo_coh = 5.0 if canonical_format == "Hundred" else 6.0
    coh_sr = (coh_sr_raw / bpo_coh * 100.0) if coh_sr_raw is not None else float(policy["default_cohort_sr"])
    coh_out_pct = float(policy["default_cohort_out_rate"]) * 100.0

    # Derive batter & bowler baseline strike rates from cached PlayerDNAContext (single scan / cached)
    bat_ctx = load_player_dna_context(
        player_id=batter_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        include_domestic=include_domestic,
    )
    bowl_ctx = load_player_dna_context(
        player_id=bowler_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        include_domestic=include_domestic,
    )

    if not bat_ctx.bat_df.empty:
        bf_b = int((bat_ctx.bat_df["extras_wides"] == 0).sum())
        runs_b = int(bat_ctx.bat_df["runs_batter"].sum())
        batter_prior_sr = ((runs_b + 0.01 * coh_sr * 60.0) / (bf_b + 60.0)) * 100.0
    else:
        batter_prior_sr = coh_sr

    if not bowl_ctx.bowl_df.empty:
        # Convert career bowler balls faced & batter runs conceded
        bf_w = int((bowl_ctx.bowl_df["extras_wides"] == 0).sum())
        runs_w = int(bowl_ctx.bowl_df["runs_batter"].sum())
        bowler_prior_sr = ((runs_w + 0.01 * coh_sr * 60.0) / (bf_w + 60.0)) * 100.0
    else:
        bowler_prior_sr = coh_sr

    prior_sr = float(np.clip(batter_prior_sr + bowler_prior_sr - coh_sr, sr_lo, sr_hi))

    shrunk_sr: Optional[float] = None
    if policy["sr_shrinkage_enabled"]:
        obs_sr = (observed_runs * 100.0 / observed_balls) if observed_balls > 0 else prior_sr
        shrunk_sr = round(float((observed_balls * obs_sr + k_balls * prior_sr) / (observed_balls + k_balls)), 2)

    policy_status: Literal["sr_enabled_dismissal_disabled", "disabled_unvalidated"] = (
        "sr_enabled_dismissal_disabled" if policy["sr_shrinkage_enabled"] else "disabled_unvalidated"
    )

    return EmpiricalBayesMatchupEstimate(
        is_estimate=True,
        shrinkage_policy_status=policy_status,
        format_group=format_group,
        k_balls=k_balls,
        observed_balls=observed_balls,
        cohort_sr_baseline=round(coh_sr, 2),
        batter_prior_sr=round(batter_prior_sr, 2),
        bowler_prior_sr=round(bowler_prior_sr, 2),
        prior_sr=round(prior_sr, 2),
        shrunk_sr=shrunk_sr,
        cohort_dismissal_pct_baseline=round(coh_out_pct, 2),
        shrunk_dismissal_pct=None,  # Disabled per F.2 backtest (cohort baseline outperformed Brier/LogLoss)
        validation_note=str(policy["note"]),
    )


def evaluate_chronological_shrinkage_split(
    deliveries_df: pd.DataFrame,
    matches_df: pd.DataFrame,
    *,
    cutoff_date: str,
    k_balls: int = 36,
    min_holdout_balls: int = 12,
    sr_clip: tuple[float, float] = (55.0, 210.0),
) -> dict[str, Any]:
    """Run leak-free chronological train/holdout validation comparing Raw H2H, Cohort, and Shrinkage."""
    m = matches_df.copy()
    m["_is_train"] = m["match_date"].astype(str) <= cutoff_date
    mid_train_map = {str(mid): bool(flag) for mid, flag in zip(m["match_id"], m["_is_train"])}

    work = deliveries_df.copy()
    work["_is_train"] = work["match_id"].astype(str).map(mid_train_map)
    work = work[work["_is_train"].notna()].copy()
    work["_is_train"] = work["_is_train"].astype(bool)
    work["_bf"] = (work["extras_wides"] == 0).astype("int32")
    work["_wkt"] = (
        work["is_wicket"].astype(bool)
        & (work["player_out_id"] == work["batter_id"])
        & work["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)
    ).astype("int32")

    tr = work[work["_is_train"]]
    ho = work[~work["_is_train"]]
    if tr.empty or ho.empty:
        return {"evaluated_pairs": 0, "leakage_verified_max_train_date": None}

    max_train_date = str(m.loc[m["_is_train"], "match_date"].max())
    min_hold_date = str(m.loc[~m["_is_train"], "match_date"].min())
    assert max_train_date <= cutoff_date < min_hold_date

    tr_pair = tr.groupby(["batter_id", "bowler_id"], as_index=False).agg(bf=("_bf", "sum"), runs=("runs_batter", "sum"), wkts=("_wkt", "sum"))
    ho_pair = ho.groupby(["batter_id", "bowler_id"], as_index=False).agg(bf=("_bf", "sum"), runs=("runs_batter", "sum"), wkts=("_wkt", "sum"))
    tr_bat = tr.groupby("batter_id", as_index=False).agg(bf=("_bf", "sum"), runs=("runs_batter", "sum"), wkts=("_wkt", "sum"))
    tr_bowl = tr.groupby("bowler_id", as_index=False).agg(bf=("_bf", "sum"), runs=("runs_batter", "sum"), wkts=("_wkt", "sum"))

    coh_bf = float(tr_bat["bf"].sum())
    coh_sr = (float(tr_bat["runs"].sum()) / coh_bf) * 100.0 if coh_bf > 0 else 120.0
    bat_sr_map = {r.batter_id: ((r.runs + 0.01 * coh_sr * 60.0) / (r.bf + 60.0)) * 100.0 for r in tr_bat.itertuples()}
    bowl_sr_map = {r.bowler_id: ((r.runs + 0.01 * coh_sr * 60.0) / (r.bf + 60.0)) * 100.0 for r in tr_bowl.itertuples()}

    merged = ho_pair[ho_pair["bf"] >= min_holdout_balls].merge(
        tr_pair[tr_pair["bf"] >= 1], on=["batter_id", "bowler_id"], how="inner", suffixes=("_ho", "_tr")
    )
    if merged.empty:
        return {
            "evaluated_pairs": 0,
            "leakage_verified_max_train_date": max_train_date,
            "min_holdout_date": min_hold_date,
        }

    n_tr = merged["bf_tr"].to_numpy(dtype=float)
    r_tr = merged["runs_tr"].to_numpy(dtype=float)
    raw_sr = (r_tr / n_tr) * 100.0
    n_ho = merged["bf_ho"].to_numpy(dtype=float)
    act_sr = (merged["runs_ho"].to_numpy(dtype=float) / n_ho) * 100.0

    b_sr = merged["batter_id"].map(bat_sr_map).fillna(coh_sr).to_numpy(dtype=float)
    w_sr = merged["bowler_id"].map(bowl_sr_map).fillna(coh_sr).to_numpy(dtype=float)
    prior_sr = np.clip(b_sr + w_sr - coh_sr, sr_clip[0], sr_clip[1])
    shrunk_sr = (n_tr * raw_sr + k_balls * prior_sr) / (n_tr + k_balls)
    coh_vec = np.full_like(act_sr, coh_sr)

    def _wrmse(pred: np.ndarray) -> float:
        return round(float(np.sqrt(np.average((pred - act_sr) ** 2, weights=n_ho))), 3)

    return {
        "evaluated_pairs": int(len(merged)),
        "leakage_verified_max_train_date": max_train_date,
        "min_holdout_date": min_hold_date,
        "raw_sr_wrmse": _wrmse(raw_sr),
        "cohort_sr_wrmse": _wrmse(coh_vec),
        "shrinkage_sr_wrmse": _wrmse(shrunk_sr),
    }


def build_batter_vs_bowler_duel(
    batter_id: str,
    bowler_id: str,
    *,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    history_limit: int = 50,
    use_cache: bool = True,
) -> BatterVsBowlerDuelProfile:
    """Build complete Phase F.2 Batter vs Bowler Duel Profile from single-scan context."""
    cache_key = (
        batter_id,
        bowler_id,
        scope,
        str(canonical_format),
        str(format_group),
        str(gender),
        str(competition),
        str(competition_tier),
        str(team_type),
        include_domestic,
        str(season),
        venue_id,
        str(phase),
        opponent_team_id,
        include_super_over,
        history_limit,
    )
    if use_cache:
        with _MATCHUP_FINDER_LOCK:
            hit = _DUEL_PROFILE_CACHE.get(cache_key)
            if hit is not None:
                _DUEL_PROFILE_CACHE.move_to_end(cache_key)
                return hit

    ctx = load_matchup_duel_context(
        batter_id=batter_id,
        bowler_id=bowler_id,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        opponent_team_id=opponent_team_id,
        use_cache=use_cache,
    )

    eff_canon, eff_group, eff_gender = check_matchup_cohort_isolation(
        ctx, canonical_format=canonical_format, format_group=format_group, gender=gender
    )
    thresholds = get_format_thresholds(eff_group)
    min_balls = int(thresholds["matchup_balls"])
    is_multi = eff_group == "Test_FC"
    phase_fw: Literal["white_ball_overs", "red_ball_overs"] = "red_ball_overs" if is_multi else "white_ball_overs"

    if eff_canon == "Hundred":
        bpo: Optional[int] = 5
    elif not ctx.matches_df.empty and "balls_per_over" in ctx.matches_df.columns:
        vals = ctx.matches_df["balls_per_over"].dropna().astype(int).unique().tolist()
        bpo = int(vals[0]) if len(vals) == 1 else (None if len(vals) > 1 else 6)
    else:
        bpo = 6

    p_map = dict(zip(ctx.players_lookup["player_id"], ctx.players_lookup["name"]))
    batter_name = str(p_map.get(batter_id, batter_id))
    bowler_name = str(p_map.get(bowler_id, bowler_id))
    df = ctx.deliv_df

    summary = _summarize_slice(df, bpo=bpo, min_balls=min_balls)

    # Dismissal breakdown (explicitly separating bowler-credited vs non-bowler outs)
    if df.empty:
        dism_profile = DismissalModeProfile(
            total_dismissals=0,
            non_dismissal_retired_count=0,
            data_status="insufficient_data",
            modes=[],
        )
        non_bowler_kinds: dict[str, int] = {}
    else:
        credited_df = df[
            df["is_wicket"].astype(bool)
            & (df["player_out_id"] == df["batter_id"])
            & df["wicket_kind"].astype("object").fillna("").astype(str).isin(BOWLER_CREDITED_WICKET_KINDS)
        ]
        dism_profile = build_dismissal_mode_breakdown(credited_df, player_id=batter_id)
        nb_df = df[
            df["is_wicket"].astype(bool)
            & (df["player_out_id"] == df["batter_id"])
            & (~df["wicket_kind"].astype("object").fillna("").astype(str).isin(BOWLER_CREDITED_WICKET_KINDS | NON_DISMISSAL_WICKET_KINDS))
        ]
        non_bowler_kinds = (
            {str(k): int(v) for k, v in nb_df["wicket_kind"].astype("object").fillna("other").astype(str).value_counts().items()}
            if not nb_df.empty
            else {}
        )

    # Phase splits
    base_phases = list(RED_BALL_BASE_PHASES if is_multi else WHITE_BALL_BASE_PHASES)
    if not df.empty:
        extra_ph = [str(p) for p in df["phase"].dropna().unique() if str(p) not in base_phases]
        all_phases = base_phases + sorted(extra_ph)
    else:
        all_phases = base_phases

    phase_splits: list[MatchupPhaseSplitItem] = []
    min_phase_b = max(6, min_balls // 2)
    for ph in all_phases:
        sub = df[df["phase"].astype(str) == ph] if not df.empty else pd.DataFrame()
        if sub.empty and ph not in base_phases:
            continue
        ps = _summarize_slice(sub, bpo=bpo, min_balls=min_phase_b)
        phase_splits.append(
            MatchupPhaseSplitItem(
                phase=ph,
                innings_faced=ps.innings_faced,
                balls_faced=ps.balls_faced,
                legal_balls=ps.legal_balls,
                overs=ps.overs,
                batter_runs=ps.batter_runs,
                bowler_runs_conceded=ps.bowler_runs_conceded,
                bowler_wickets=ps.bowler_credited_wickets,
                non_bowler_outs=ps.non_bowler_team_outs,
                strike_rate=ps.strike_rate,
                economy_rate=ps.economy_rate,
                dot_ball_pct=ps.dot_ball_pct_batting,
                boundary_pct=ps.boundary_pct,
                fours=ps.fours,
                sixes=ps.sixes,
                is_low_sample=ps.is_low_sample,
                data_status=ps.data_status,
            )
        )

    # Chasing vs Setting splits (White-ball or 1st vs 2nd innings reference)
    chasing_setting: list[MatchupChasingSettingItem] = []
    for skey, lbl, target_inns in (
        ("batting_first", "Batting First (1st Innings)", (1,)),
        ("chasing", "Chasing (2nd Innings)", (2,)),
    ):
        sub = df[df["innings_number"].isin(target_inns)] if (not is_multi and not df.empty) else pd.DataFrame()
        cs = _summarize_slice(sub, bpo=bpo, min_balls=min_balls)
        chasing_setting.append(
            MatchupChasingSettingItem(
                split_key=skey,
                label=lbl,
                matches_count=int(sub["match_id"].nunique()) if not sub.empty else 0,
                innings_faced=cs.innings_faced,
                balls_faced=cs.balls_faced,
                legal_balls=cs.legal_balls,
                overs=cs.overs,
                batter_runs=cs.batter_runs,
                bowler_runs_conceded=cs.bowler_runs_conceded,
                bowler_wickets=cs.bowler_credited_wickets,
                strike_rate=cs.strike_rate,
                economy_rate=cs.economy_rate,
                dot_ball_pct=cs.dot_ball_pct_batting,
                boundary_pct=cs.boundary_pct,
                data_status="not_applicable" if is_multi else cs.data_status,
            )
        )

    # Red-Ball 1st-4th innings splits
    inn_splits: Optional[list[MultiInningsSplitItem]] = None
    if is_multi and not df.empty:
        inn_splits = []
        for inn_no in (1, 2, 3, 4):
            sub_i = df[df["innings_number"] == inn_no]
            if sub_i.empty:
                continue
            ps_i = _summarize_slice(sub_i, bpo=bpo or 6, min_balls=min_balls)
            inn_splits.append(
                MultiInningsSplitItem(
                    innings_number=inn_no,
                    label=f"Match Innings {inn_no}",
                    innings_count=ps_i.innings_faced,
                    runs=ps_i.batter_runs,
                    balls_or_legal_balls=ps_i.balls_faced,
                    wickets_or_dismissals=ps_i.bowler_credited_wickets,
                    average=ps_i.batting_average,
                    strike_rate_or_economy=ps_i.strike_rate,
                    overs=ps_i.overs,
                )
            )
        if not inn_splits:
            inn_splits = None

    # Venue comparison when venue_id is provided
    venue_comp: Optional[MatchupVenueSplitSummary] = None
    if venue_id is not None:
        v_map = dict(zip(ctx.venues_lookup["venue_id"], ctx.venues_lookup["canonical_venue_name"]))
        v_name = str(v_map.get(venue_id, venue_id))
        from src.analytics.venues import compute_venue_stats
        v_stats_df = compute_venue_stats(
            venue_id=venue_id,
            scope=ctx.prov_scope,
            canonical_format=eff_canon,
            format_group=eff_group if ctx.use_uni else None,
            gender=eff_gender,
            include_domestic=include_domestic,
        )
        if not v_stats_df.empty:
            vr = v_stats_df.iloc[0]
            v_norm_m = int(vr["completed_normal_matches"])
            v_avg1 = float(vr["avg_1st_innings_score"]) if pd.notna(vr["avg_1st_innings_score"]) else None
            v_chase = float(vr["chase_win_pct"]) if pd.notna(vr["chase_win_pct"]) else None
        else:
            v_norm_m, v_avg1, v_chase = 0, None, None

        # Compare venue duel slice against overall (non-venue-filtered) duel if needed
        overall_duel_ctx = load_matchup_duel_context(
            batter_id=batter_id,
            bowler_id=bowler_id,
            season=season,
            venue_id=None,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=eff_canon or canonical_format,
            format_group=eff_group,
            gender=eff_gender or gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            opponent_team_id=opponent_team_id,
            use_cache=use_cache,
        )
        ov_sum = _summarize_slice(overall_duel_ctx.deliv_df, bpo=bpo, min_balls=min_balls)
        venue_comp = MatchupVenueSplitSummary(
            venue_id=venue_id,
            venue_name=v_name,
            duel_matches=int(df["match_id"].nunique()) if not df.empty else 0,
            duel_balls_faced=summary.balls_faced,
            duel_legal_balls=summary.legal_balls,
            duel_overs=summary.overs,
            duel_batter_runs=summary.batter_runs,
            duel_bowler_runs_conceded=summary.bowler_runs_conceded,
            duel_wickets=summary.bowler_credited_wickets,
            duel_sr=summary.strike_rate,
            duel_economy=summary.economy_rate,
            overall_duel_sr=ov_sum.strike_rate,
            overall_duel_economy=ov_sum.economy_rate,
            venue_completed_normal_matches=v_norm_m,
            venue_avg_1st_innings_score=v_avg1,
            venue_chase_win_pct=v_chase,
            data_status=summary.data_status,
        )

    # Chronological Match-by-Match History (newest-first)
    history: list[MatchupHistoryRow] = []
    if not df.empty:
        v_map = dict(zip(ctx.venues_lookup["venue_id"], ctx.venues_lookup["canonical_venue_name"]))
        grouped = df.groupby(["match_id", "innings_number"], sort=False)
        rows_tmp: list[MatchupHistoryRow] = []
        for (mid, inn_no), sub in grouped:
            ms = _summarize_slice(sub, bpo=int(sub["balls_per_over"].iloc[0]), min_balls=1)
            first = sub.iloc[0]
            vid = str(first["venue_id"]) if pd.notna(first["venue_id"]) else None
            d_kinds = (
                sub.loc[
                    sub["is_wicket"].astype(bool) & (sub["player_out_id"] == batter_id),
                    "wicket_kind",
                ]
                .astype("object")
                .dropna()
                .astype(str)
                .tolist()
            )
            ph_list = [str(p) for p in sub["phase"].dropna().unique().tolist()]
            rows_tmp.append(
                MatchupHistoryRow(
                    match_id=str(mid),
                    match_date=str(first["match_date"] or ""),
                    canonical_format=str(first["canonical_format"]) if pd.notna(first["canonical_format"]) else eff_canon,
                    competition=str(first["competition"]) if pd.notna(first["competition"]) else None,
                    season=str(first["season"]) if pd.notna(first["season"]) else None,
                    venue_id=vid,
                    venue_name=str(v_map.get(vid, vid)) if vid else None,
                    innings_number=int(inn_no),
                    batting_team_id=str(first["batting_team_id"]) if pd.notna(first.get("batting_team_id")) else None,
                    bowling_team_id=str(first["bowling_team_id"]) if pd.notna(first.get("bowling_team_id")) else None,
                    balls_faced=ms.balls_faced,
                    legal_balls=ms.legal_balls,
                    overs=ms.overs,
                    batter_runs=ms.batter_runs,
                    bowler_runs_conceded=ms.bowler_runs_conceded,
                    bowler_wickets=ms.bowler_credited_wickets,
                    non_bowler_outs=ms.non_bowler_team_outs,
                    fours=ms.fours,
                    sixes=ms.sixes,
                    strike_rate=ms.strike_rate,
                    economy_rate=ms.economy_rate,
                    dismissal_kinds=d_kinds,
                    phases_faced=ph_list,
                )
            )
        rows_tmp.sort(key=lambda r: (r.match_date, r.match_id, r.innings_number), reverse=True)
        history = rows_tmp[: max(1, history_limit)]

    # Trailing 24m recency snapshot
    if df.empty or ctx.matches_df.empty:
        recency = MatchupRecencySnapshot(
            window_label="No matches in cohort",
            matches_count=0,
            balls_faced=0,
            batter_runs=0,
            bowler_wickets=0,
            data_status="insufficient_data",
        )
    else:
        dates = pd.to_datetime(ctx.matches_df["match_date"], errors="coerce").dropna()
        if dates.empty:
            recency = MatchupRecencySnapshot(
                window_label="No dated matches",
                matches_count=0,
                balls_faced=0,
                batter_runs=0,
                bowler_wickets=0,
                data_status="insufficient_data",
            )
        else:
            anchor = dates.max()
            cutoff = (anchor - timedelta(days=730)).strftime("%Y-%m-%d")
            rec_sub = df[df["match_date"].astype(str) >= cutoff]
            rs = _summarize_slice(rec_sub, bpo=bpo, min_balls=min_balls)
            recency = MatchupRecencySnapshot(
                window_label=f"{cutoff} to {anchor.strftime('%Y-%m-%d')} (24m)",
                matches_count=int(rec_sub["match_id"].nunique()) if not rec_sub.empty else 0,
                balls_faced=rs.balls_faced,
                batter_runs=rs.batter_runs,
                bowler_wickets=rs.bowler_credited_wickets,
                strike_rate=rs.strike_rate,
                economy_rate=rs.economy_rate,
                data_status=rs.data_status,
            )

    # Empirical Bayes Shrinkage Estimate (strictly conditioned on validated policy)
    eb_est = compute_empirical_bayes_matchup_estimate(
        batter_id=batter_id,
        bowler_id=bowler_id,
        observed_balls=summary.balls_faced,
        observed_runs=summary.batter_runs,
        observed_bowler_wickets=summary.bowler_credited_wickets,
        scope=ctx.prov_scope,
        canonical_format=eff_canon,
        format_group=eff_group,
        gender=eff_gender,
        include_domestic=include_domestic,
    )

    profile = BatterVsBowlerDuelProfile(
        batter_id=batter_id,
        batter_name=batter_name,
        bowler_id=bowler_id,
        bowler_name=bowler_name,
        scope=ctx.prov_scope,
        canonical_format=eff_canon,
        format_group=eff_group,
        formats_included=list(ctx.present_formats),
        gender=eff_gender,
        balls_per_over=bpo,
        is_multi_innings_format=is_multi,
        phase_framework=phase_fw,
        data_status=summary.data_status,
        summary=summary,
        shrinkage_estimate=eb_est,
        phase_splits=phase_splits,
        dismissal_modes=dism_profile,
        non_bowler_out_kinds=non_bowler_kinds,
        chasing_vs_setting=chasing_setting,
        innings_number_splits=inn_splits,
        venue_comparison=venue_comp,
        match_history=history,
        recent_24m_snapshot=recency,
    )
    if use_cache:
        with _MATCHUP_FINDER_LOCK:
            _DUEL_PROFILE_CACHE[cache_key] = profile
            _DUEL_PROFILE_CACHE.move_to_end(cache_key)
            while len(_DUEL_PROFILE_CACHE) > _DUEL_PROFILE_CACHE_MAX:
                _DUEL_PROFILE_CACHE.popitem(last=False)
    return profile


def _pair_candidate_item(
    sub_df: pd.DataFrame,
    *,
    batter_id: str,
    batter_name: str,
    bowler_id: str,
    bowler_name: str,
    bpo: Optional[int],
    min_balls: int,
    k_balls: int,
    prior_sr: Optional[float],
    sr_enabled: bool,
) -> MatchupCandidateItem:
    ms = _summarize_slice(sub_df, bpo=bpo, min_balls=min_balls)
    shrunk_sr: Optional[float] = None
    if sr_enabled and prior_sr is not None:
        obs_sr = ms.strike_rate if ms.strike_rate is not None else prior_sr
        shrunk_sr = round((ms.balls_faced * obs_sr + k_balls * prior_sr) / (ms.balls_faced + k_balls), 2)

    best_phase: Optional[str] = None
    if not sub_df.empty:
        best_score = -1e9
        for ph, ph_df in sub_df.groupby("phase", sort=False, observed=True):
            ps = _summarize_slice(ph_df, bpo=bpo, min_balls=1)
            if ps.balls_faced < 4:
                continue
            ph_score = (ps.bowler_credited_wickets * 25.0) - (ps.economy_rate or 0.0)
            if ph_score > best_score:
                best_score = ph_score
                best_phase = str(ph)

    return MatchupCandidateItem(
        batter_id=batter_id,
        batter_name=batter_name,
        bowler_id=bowler_id,
        bowler_name=bowler_name,
        innings_faced=ms.innings_faced,
        balls_faced=ms.balls_faced,
        legal_balls=ms.legal_balls,
        overs=ms.overs,
        batter_runs=ms.batter_runs,
        bowler_runs_conceded=ms.bowler_runs_conceded,
        bowler_wickets=ms.bowler_credited_wickets,
        non_bowler_outs=ms.non_bowler_team_outs,
        strike_rate=ms.strike_rate,
        economy_rate=ms.economy_rate,
        average=ms.batting_average,
        dismissal_rate_pct=ms.dismissal_rate_pct,
        dot_ball_pct=ms.dot_ball_pct_batting,
        boundary_pct=ms.boundary_pct,
        shrunk_sr=shrunk_sr,
        best_phase_for_bowler=best_phase,
        is_low_sample=ms.is_low_sample,
        data_status=ms.data_status,
    )


def build_bowler_vs_lineup(
    bowler_id: str,
    *,
    batter_ids: Optional[list[str]] = None,
    batting_team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> BowlerVsLineupProfile:
    """Rank one bowler against a batting lineup (custom batters list or active team top 11)."""
    use_uni = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    bowler_name = verify_player_exists(bowler_id, universal=use_uni)
    bat_team_name: Optional[str] = None
    target_batters = list(batter_ids or [])
    if not target_batters and batting_team_id:
        bat_team_name = verify_team_exists(batting_team_id, universal=use_uni)
        target_batters = resolve_team_active_players(
            batting_team_id,
            role="batters",
            limit=MAX_MATRIX_PLAYERS,
            season=season,
            venue_id=venue_id,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
        )
    if not target_batters:
        return BowlerVsLineupProfile(
            bowler_id=bowler_id,
            bowler_name=bowler_name,
            batting_team_id=batting_team_id,
            batting_team_name=bat_team_name,
            scope="universal" if use_uni else "ipl",
            canonical_format=canonical_format if isinstance(canonical_format, str) else None,
            format_group=format_group if isinstance(format_group, str) else "T20",
            gender=gender if isinstance(gender, str) else None,
            data_status="insufficient_data",
            batters_evaluated=0,
            total_balls_faced=0,
            total_bowler_wickets=0,
            matchups=[],
        )

    ctx = load_matchup_batch_context(
        batter_ids=target_batters,
        bowler_ids=[bowler_id],
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    eff_canon, eff_group, eff_gender = check_matchup_cohort_isolation(
        ctx, canonical_format=canonical_format, format_group=format_group, gender=gender
    )
    bpo = 5 if eff_canon == "Hundred" else 6
    min_balls = int(get_format_thresholds(eff_group)["matchup_balls"])
    policy = SHRINKAGE_VALIDATION_POLICY.get(eff_group, SHRINKAGE_VALIDATION_POLICY["T20"])
    p_map = dict(zip(ctx.players_lookup["player_id"], ctx.players_lookup["name"]))

    matchups: list[MatchupCandidateItem] = []
    for bid in target_batters:
        sub = ctx.deliv_df[ctx.deliv_df["batter_id"] == bid] if not ctx.deliv_df.empty else pd.DataFrame()
        matchups.append(
            _pair_candidate_item(
                sub,
                batter_id=bid,
                batter_name=str(p_map.get(bid, bid)),
                bowler_id=bowler_id,
                bowler_name=bowler_name,
                bpo=bpo,
                min_balls=min_balls,
                k_balls=int(policy["k_balls"]),
                prior_sr=float(policy["default_cohort_sr"]),
                sr_enabled=bool(policy["sr_shrinkage_enabled"]),
            )
        )

    # Rank favorable targets for the bowler first (wickets desc, lower SR asc, volume desc)
    matchups.sort(
        key=lambda x: (
            x.balls_faced == 0,
            x.is_low_sample,
            -x.bowler_wickets,
            x.strike_rate if x.strike_rate is not None else 999.0,
            -x.balls_faced,
        )
    )
    tot_sum = _summarize_slice(ctx.deliv_df, bpo=bpo, min_balls=min_balls)
    return BowlerVsLineupProfile(
        bowler_id=bowler_id,
        bowler_name=bowler_name,
        batting_team_id=batting_team_id,
        batting_team_name=bat_team_name,
        scope=ctx.prov_scope,
        canonical_format=eff_canon,
        format_group=eff_group,
        gender=eff_gender,
        balls_per_over=bpo,
        data_status=tot_sum.data_status if any(m.balls_faced > 0 for m in matchups) else "insufficient_data",
        batters_evaluated=len(matchups),
        total_balls_faced=tot_sum.balls_faced,
        total_bowler_wickets=tot_sum.bowler_credited_wickets,
        overall_economy_vs_lineup=tot_sum.economy_rate,
        matchups=matchups,
    )


def build_batter_vs_attack(
    batter_id: str,
    *,
    bowler_ids: Optional[list[str]] = None,
    bowling_team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> BatterVsAttackProfile:
    """Rank one batter against an opposing bowling attack (custom bowlers list or active team top 11)."""
    use_uni = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    batter_name = verify_player_exists(batter_id, universal=use_uni)
    bowl_team_name: Optional[str] = None
    target_bowlers = list(bowler_ids or [])
    if not target_bowlers and bowling_team_id:
        bowl_team_name = verify_team_exists(bowling_team_id, universal=use_uni)
        target_bowlers = resolve_team_active_players(
            bowling_team_id,
            role="bowlers",
            limit=MAX_MATRIX_PLAYERS,
            season=season,
            venue_id=venue_id,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
        )
    if not target_bowlers:
        return BatterVsAttackProfile(
            batter_id=batter_id,
            batter_name=batter_name,
            bowling_team_id=bowling_team_id,
            bowling_team_name=bowl_team_name,
            scope="universal" if use_uni else "ipl",
            canonical_format=canonical_format if isinstance(canonical_format, str) else None,
            format_group=format_group if isinstance(format_group, str) else "T20",
            gender=gender if isinstance(gender, str) else None,
            data_status="insufficient_data",
            bowlers_evaluated=0,
            total_balls_faced=0,
            total_runs_scored=0,
            matchups=[],
        )

    ctx = load_matchup_batch_context(
        batter_ids=[batter_id],
        bowler_ids=target_bowlers,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    eff_canon, eff_group, eff_gender = check_matchup_cohort_isolation(
        ctx, canonical_format=canonical_format, format_group=format_group, gender=gender
    )
    bpo = 5 if eff_canon == "Hundred" else 6
    min_balls = int(get_format_thresholds(eff_group)["matchup_balls"])
    policy = SHRINKAGE_VALIDATION_POLICY.get(eff_group, SHRINKAGE_VALIDATION_POLICY["T20"])
    p_map = dict(zip(ctx.players_lookup["player_id"], ctx.players_lookup["name"]))

    matchups: list[MatchupCandidateItem] = []
    for wid in target_bowlers:
        sub = ctx.deliv_df[ctx.deliv_df["bowler_id"] == wid] if not ctx.deliv_df.empty else pd.DataFrame()
        matchups.append(
            _pair_candidate_item(
                sub,
                batter_id=batter_id,
                batter_name=batter_name,
                bowler_id=wid,
                bowler_name=str(p_map.get(wid, wid)),
                bpo=bpo,
                min_balls=min_balls,
                k_balls=int(policy["k_balls"]),
                prior_sr=float(policy["default_cohort_sr"]),
                sr_enabled=bool(policy["sr_shrinkage_enabled"]),
            )
        )

    # Sort scoring opportunities highest-SR / fewest dismissals first among sampled duels
    matchups.sort(
        key=lambda x: (
            x.balls_faced == 0,
            x.is_low_sample,
            -(x.strike_rate if x.strike_rate is not None else -1.0),
            x.bowler_wickets,
            -x.balls_faced,
        )
    )
    tot_sum = _summarize_slice(ctx.deliv_df, bpo=bpo, min_balls=min_balls)
    return BatterVsAttackProfile(
        batter_id=batter_id,
        batter_name=batter_name,
        bowling_team_id=bowling_team_id,
        bowling_team_name=bowl_team_name,
        scope=ctx.prov_scope,
        canonical_format=eff_canon,
        format_group=eff_group,
        gender=eff_gender,
        balls_per_over=bpo,
        data_status=tot_sum.data_status if any(m.balls_faced > 0 for m in matchups) else "insufficient_data",
        bowlers_evaluated=len(matchups),
        total_balls_faced=tot_sum.balls_faced,
        total_runs_scored=tot_sum.batter_runs,
        overall_sr_vs_attack=tot_sum.strike_rate,
        matchups=matchups,
    )


def build_lineup_vs_attack_matrix(
    *,
    batter_ids: Optional[list[str]] = None,
    bowler_ids: Optional[list[str]] = None,
    batting_team_id: Optional[str] = None,
    bowling_team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> MatchupMatrixProfile:
    """Compute bounded <= 11x11 Batting Lineup vs Bowling Attack matrix in ONE single delivery scan."""
    use_uni = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    bat_team_name = verify_team_exists(batting_team_id, universal=use_uni) if batting_team_id else None
    bowl_team_name = verify_team_exists(bowling_team_id, universal=use_uni) if bowling_team_id else None

    target_batters = list(batter_ids or [])
    target_bowlers = list(bowler_ids or [])
    if not target_batters and batting_team_id:
        target_batters = resolve_team_active_players(
            batting_team_id,
            role="batters",
            limit=MAX_MATRIX_PLAYERS,
            season=season,
            venue_id=venue_id,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
        )
    if not target_bowlers and bowling_team_id:
        target_bowlers = resolve_team_active_players(
            bowling_team_id,
            role="bowlers",
            limit=MAX_MATRIX_PLAYERS,
            season=season,
            venue_id=venue_id,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
        )

    if not target_batters or not target_bowlers:
        return MatchupMatrixProfile(
            batting_team_id=batting_team_id,
            batting_team_name=bat_team_name,
            bowling_team_id=bowling_team_id,
            bowling_team_name=bowl_team_name,
            scope="universal" if use_uni else "ipl",
            canonical_format=canonical_format if isinstance(canonical_format, str) else None,
            format_group=format_group if isinstance(format_group, str) else "T20",
            gender=gender if isinstance(gender, str) else None,
            data_status="insufficient_data",
            batters=[MatrixPlayerHeader(player_id=bid, name=bid) for bid in target_batters],
            bowlers=[MatrixPlayerHeader(player_id=wid, name=wid) for wid in target_bowlers],
            cells=[],
        )

    ctx = load_matchup_batch_context(
        batter_ids=target_batters,
        bowler_ids=target_bowlers,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    eff_canon, eff_group, eff_gender = check_matchup_cohort_isolation(
        ctx, canonical_format=canonical_format, format_group=format_group, gender=gender
    )
    bpo = 5 if eff_canon == "Hundred" else 6
    min_balls = int(get_format_thresholds(eff_group)["matchup_balls"])
    policy = SHRINKAGE_VALIDATION_POLICY.get(eff_group, SHRINKAGE_VALIDATION_POLICY["T20"])
    k_balls = int(policy["k_balls"])
    coh_sr = float(policy["default_cohort_sr"])
    sr_enabled = bool(policy["sr_shrinkage_enabled"])
    p_map = dict(zip(ctx.players_lookup["player_id"], ctx.players_lookup["name"]))

    # Group once over (batter_id, bowler_id) for O(B*W) cell assembly
    cell_groups: dict[tuple[str, str], pd.DataFrame] = {}
    if not ctx.deliv_df.empty:
        for (bid, wid), sub in ctx.deliv_df.groupby(["batter_id", "bowler_id"], sort=False):
            cell_groups[(str(bid), str(wid))] = sub

    cells: list[MatchupMatrixCell] = []
    any_data = False
    for bid in target_batters:
        bname = str(p_map.get(bid, bid))
        for wid in target_bowlers:
            wname = str(p_map.get(wid, wid))
            sub = cell_groups.get((bid, wid), pd.DataFrame())
            ms = _summarize_slice(sub, bpo=bpo, min_balls=min_balls)
            if ms.balls_faced > 0:
                any_data = True
            shrunk_sr = None
            if sr_enabled:
                obs_sr = ms.strike_rate if ms.strike_rate is not None else coh_sr
                shrunk_sr = round((ms.balls_faced * obs_sr + k_balls * coh_sr) / (ms.balls_faced + k_balls), 2)
            cells.append(
                MatchupMatrixCell(
                    batter_id=bid,
                    batter_name=bname,
                    bowler_id=wid,
                    bowler_name=wname,
                    balls_faced=ms.balls_faced,
                    legal_balls=ms.legal_balls,
                    overs=ms.overs,
                    batter_runs=ms.batter_runs,
                    bowler_runs_conceded=ms.bowler_runs_conceded,
                    bowler_wickets=ms.bowler_credited_wickets,
                    strike_rate=ms.strike_rate,
                    economy_rate=ms.economy_rate,
                    shrunk_sr=shrunk_sr,
                    is_low_sample=ms.is_low_sample,
                    data_status=ms.data_status,
                )
            )

    return MatchupMatrixProfile(
        batting_team_id=batting_team_id,
        batting_team_name=bat_team_name,
        bowling_team_id=bowling_team_id,
        bowling_team_name=bowl_team_name,
        scope=ctx.prov_scope,
        canonical_format=eff_canon,
        format_group=eff_group,
        gender=eff_gender,
        balls_per_over=bpo,
        data_status="available" if any_data else "insufficient_data",
        batters=[MatrixPlayerHeader(player_id=bid, name=str(p_map.get(bid, bid))) for bid in target_batters],
        bowlers=[MatrixPlayerHeader(player_id=wid, name=str(p_map.get(wid, wid))) for wid in target_bowlers],
        cells=cells,
    )
