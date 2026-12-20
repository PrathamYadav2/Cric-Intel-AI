"""Format-aware What-If Match Simulator service backed by calibrated Phase 5 models."""

from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any, Literal, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.api.filters import FORMAT_TO_GROUP, FormatParam, GenderParam
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON, UNIVERSAL_TABLES
from src.ml.registry import list_model_runs, load_model_artifact
from src.ml.universal_splits import classify_universal_modelling_matches
from src.services.sqlite_store import DEFAULT_DB_PATH

SIMULATION_DISCLAIMER = (
    "Simulated statistical estimate derived from historical Cricsheet match states and causal priors; "
    "not a deterministic forecast or guaranteed match outcome."
)

CompetitionTierLiteral = Literal["international", "major_franchise", "domestic"]


class WhatIfScenarioOverrides(BaseModel):
    """Optional counterfactual modifications to compare against the baseline match state."""

    wickets_lost_delta: int = Field(default=0, ge=-9, le=9)
    additional_runs: int = Field(default=0, ge=-200, le=300)
    overs_delta: float = Field(default=0.0, ge=-50.0, le=50.0)
    balls_delta: Optional[int] = Field(default=None, ge=-300, le=300)
    target_runs_override: Optional[int] = Field(default=None, ge=1, le=1000)
    scoring_approach: Optional[Literal["aggressive", "balanced", "defensive"]] = None


class WhatIfSimulationRequest(BaseModel):
    """Validated input contract for multi-format What-If match simulation."""

    canonical_format: FormatParam = "T20"
    gender: GenderParam = "male"
    innings_number: int = Field(ge=1, le=4)
    current_score: int = Field(ge=0, le=1500)
    overs_completed: float = Field(ge=0.0, le=300.0)
    wickets_lost: int = Field(ge=0, le=9)
    target_runs: Optional[int] = Field(default=None, ge=1, le=1500)

    # Optional shortened-match, direct balls (e.g. Hundred 0..99), & recent-5w inputs
    scheduled_overs: Optional[float] = Field(default=None, gt=0.0, le=50.0)
    balls_completed_override: Optional[int] = Field(default=None, ge=0, le=1800)
    wickets_last_5_overs: Optional[int] = Field(default=None, ge=0, le=10)

    # Optional Test/First-Class multi-innings context
    is_team1_batting: bool = True
    prior_team1_runs: int = Field(default=0, ge=0, le=2000)
    prior_team2_runs: int = Field(default=0, ge=0, le=2000)
    prior_match_overs: float = Field(default=0.0, ge=0.0, le=450.0)

    # Optional live tempo, causal cutoff date & entity context
    recent_3ov_runs: Optional[int] = Field(default=None, ge=0, le=150)
    recent_5ov_runs: Optional[int] = Field(default=None, ge=0, le=250)
    batting_team_id: Optional[str] = None
    bowling_team_id: Optional[str] = None
    venue_id: Optional[str] = None
    competition: Optional[str] = None
    competition_tier: Optional[CompetitionTierLiteral] = None
    toss_decision: Literal["bat", "field"] = "field"
    reference_date: Optional[str] = None
    exclude_match_id: Optional[str] = None
    scenario: Optional[WhatIfScenarioOverrides] = None


class SingleStatePrediction(BaseModel):
    """Predicted score/probability bundle for one match state."""

    projected_score_mean: Optional[float] = None
    projected_score_p25: Optional[float] = None
    projected_score_p75: Optional[float] = None
    batting_team_win_probability: Optional[float] = None
    bowling_team_win_probability: Optional[float] = None
    team1_win_probability: Optional[float] = None
    team2_win_probability: Optional[float] = None
    draw_probability: Optional[float] = None
    diagnostics: dict[str, Any]


class ScenarioComparison(BaseModel):
    """Comparison between baseline state and counterfactual What-If scenario."""

    scenario_description: str
    scenario_prediction: SingleStatePrediction
    projected_score_delta: Optional[float] = None
    batting_team_win_prob_delta: Optional[float] = None
    draw_prob_delta: Optional[float] = None


class WhatIfSimulationResponse(BaseModel):
    """Complete simulation output with explicit estimate labeling, models used, and assumptions."""

    is_estimate: bool = True
    disclaimer: str = SIMULATION_DISCLAIMER
    canonical_format: str
    format_group: str
    gender: str
    innings_number: int
    competition_tier: str = "major_franchise"
    balls_per_over: int = 6
    baseline_prediction: SingleStatePrediction
    scenario_comparison: Optional[ScenarioComparison] = None
    models_used: list[dict[str, Any]]
    feature_fallbacks: list[str] = Field(default_factory=list)
    assumptions: list[str]
    warnings: list[str]
    provenance: ProvenanceInfo


# ---------------------------------------------------------------------------
# Ball-Accurate Cricket Overs Arithmetic & Format Bounds
# ---------------------------------------------------------------------------


def balls_per_over_for(canonical_format: str) -> int:
    """Return legal balls per over (5 for Hundred, 6 for all other formats)."""
    return 5 if canonical_format == "Hundred" else 6


def _overs_to_legal_balls(overs_val: float, balls_per_over: int) -> int:
    """Convert cricket overs notation (`12.3`) into legal balls, rejecting invalid ball digits."""
    if overs_val < 0 or math.isnan(overs_val) or math.isinf(overs_val):
        raise AppHTTPException(
            status_code=400,
            code="INVALID_OVERS",
            message="overs_completed must be a finite non-negative number.",
        )
    whole = int(math.floor(overs_val + 1e-9))
    frac_balls = int(round((overs_val - whole) * 10.0))
    if frac_balls < 0 or frac_balls >= balls_per_over:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_OVERS",
            message=(
                f"Invalid overs value {overs_val}: fractional ball digit must be between 0 and "
                f"{balls_per_over - 1} for balls_per_over={balls_per_over}."
            ),
        )
    return whole * balls_per_over + frac_balls


def _signed_overs_delta_to_balls(overs_delta: float, balls_per_over: int) -> int:
    """Convert a signed cricket overs delta (`+0.3` or `-1.2`) into signed integer legal balls."""
    if math.isnan(overs_delta) or math.isinf(overs_delta):
        raise AppHTTPException(
            status_code=400,
            code="INVALID_OVERS",
            message="overs_delta must be a finite number.",
        )
    if abs(overs_delta) < 1e-9:
        return 0
    sign = -1 if overs_delta < 0 else 1
    return sign * _overs_to_legal_balls(abs(overs_delta), balls_per_over)


def _legal_balls_to_overs(legal_balls: int, balls_per_over: int) -> float:
    """Convert non-negative integer legal balls into exact cricket `X.Y` float notation."""
    if legal_balls < 0:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_OVERS",
            message="legal_balls cannot be negative.",
        )
    whole = legal_balls // balls_per_over
    rem = legal_balls % balls_per_over
    return float(f"{whole}.{rem}")


def resolve_max_legal_balls(
    canonical_format: str,
    format_group: str,
    balls_per_over: int,
    scheduled_overs: Optional[float] = None,
) -> Optional[int]:
    """Return max legal balls for format, supporting reduced shortened-match overs cleanly."""
    if format_group == "Test_FC":
        if scheduled_overs is not None:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_SCHEDULED_OVERS",
                message=f"scheduled_overs is only valid for limited-overs cricket, not {canonical_format}.",
            )
        return None

    std_max = 300 if format_group == "ODI_LA" else (100 if canonical_format == "Hundred" else 120)
    if scheduled_overs is None:
        return std_max

    sched_balls = _overs_to_legal_balls(scheduled_overs, balls_per_over)
    if sched_balls < balls_per_over or sched_balls > std_max:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_SCHEDULED_OVERS",
            message=(
                f"scheduled_overs ({scheduled_overs}) must map between {balls_per_over} and "
                f"{std_max} legal balls for {canonical_format}."
            ),
        )
    return sched_balls


def resolve_balls_completed(
    req: WhatIfSimulationRequest,
    balls_per_over: int,
    max_legal_balls: Optional[int],
) -> int:
    """Resolve current legal balls from `balls_completed_override` (if set) or `overs_completed`."""
    if req.balls_completed_override is not None:
        balls = int(req.balls_completed_override)
        if req.canonical_format == "Hundred" and (balls < 0 or balls > 99):
            raise AppHTTPException(
                status_code=400,
                code="INVALID_BALLS_COUNT",
                message=f"balls_completed_override for Hundred must be between 0 and 99 (got {balls}).",
            )
    else:
        balls = _overs_to_legal_balls(req.overs_completed, balls_per_over)

    if max_legal_balls is not None and balls >= max_legal_balls:
        raise AppHTTPException(
            status_code=400,
            code="INNINGS_ALREADY_COMPLETE",
            message=f"balls_completed ({balls}) must be < max_legal_balls ({max_legal_balls}) for live simulation.",
        )
    return balls


def apply_ball_delta(
    base_balls: int,
    overs_delta: float,
    balls_delta: Optional[int],
    balls_per_over: int,
    max_legal_balls: Optional[int],
) -> int:
    """Apply integer-ball or cricket-notation `overs_delta` without decimal `.6`/`.8` rollover bugs."""
    delta = (
        int(balls_delta)
        if balls_delta is not None
        else _signed_overs_delta_to_balls(overs_delta, balls_per_over)
    )
    new_balls = base_balls + delta
    if new_balls < 0:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_SCENARIO_OVERS",
            message=f"Scenario resulting balls ({new_balls}) cannot be negative.",
        )
    if max_legal_balls is not None and new_balls >= max_legal_balls:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_SCENARIO_OVERS",
            message=(
                f"Scenario resulting balls ({new_balls}) must remain < max_legal_balls ({max_legal_balls})."
            ),
        )
    return new_balls


# ---------------------------------------------------------------------------
# Competition Tier Inference & Metadata Mapping
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _load_competition_tier_lookup() -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Build deterministic mapping from canonical competition names in universal matches to tiers."""
    if not UNIVERSAL_TABLES["matches"].is_file():
        return {}, {}
    df = pd.read_parquet(
        UNIVERSAL_TABLES["matches"],
        columns=["competition", "canonical_format", "competition_tier"],
    ).dropna(subset=["competition", "competition_tier"])
    if df.empty:
        return {}, {}

    fmt_map: dict[tuple[str, str], str] = {}
    for (comp, fmt), grp in df.groupby(["competition", "canonical_format"], sort=False):
        mode_tier = str(grp["competition_tier"].mode().iloc[0])
        fmt_map[(str(comp).strip().lower(), str(fmt))] = mode_tier

    comp_map: dict[str, str] = {}
    for comp, grp in df.groupby("competition", sort=False):
        mode_tier = str(grp["competition_tier"].mode().iloc[0])
        comp_map[str(comp).strip().lower()] = mode_tier

    return fmt_map, comp_map


def resolve_competition_tier(
    canonical_format: str,
    competition: Optional[str],
    explicit_tier: Optional[CompetitionTierLiteral],
    fallbacks_out: list[str],
) -> str:
    """Infer & validate `competition_tier` safely without unsafe franchise defaults on international formats."""
    inferred_from_meta: Optional[str] = None
    if competition and competition.strip():
        fmt_map, comp_map = _load_competition_tier_lookup()
        key_l = competition.strip().lower()
        inferred_from_meta = fmt_map.get((key_l, canonical_format)) or comp_map.get(key_l)
        if inferred_from_meta is None:
            fallbacks_out.append(
                f"Competition '{competition}' was not found in competition metadata; using format-safe tier fallback."
            )

    if explicit_tier is not None:
        if inferred_from_meta is not None and explicit_tier != inferred_from_meta:
            raise AppHTTPException(
                status_code=400,
                code="CONFLICTING_COMPETITION_FILTERS",
                message=(
                    f"Competition '{competition}' has tier '{inferred_from_meta}', "
                    f"which conflicts with competition_tier='{explicit_tier}'."
                ),
            )
        tier = explicit_tier
    elif inferred_from_meta is not None:
        tier = inferred_from_meta
    elif canonical_format in ("Test", "ODI", "T20I"):
        tier = "international"
    elif canonical_format == "Hundred":
        tier = "major_franchise"
    elif canonical_format == "T20":
        tier = "major_franchise"
        fallbacks_out.append(
            "competition and competition_tier omitted for T20; defaulted to 'major_franchise' tier."
        )
    else:
        # First-Class / List-A
        tier = "domestic"
        fallbacks_out.append(
            f"competition and competition_tier omitted for {canonical_format}; defaulted to 'domestic' tier."
        )

    # Reject impossible format + tier combinations cleanly
    if canonical_format in ("Test", "ODI", "T20I") and tier != "international":
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_FORMAT_FILTERS",
            message=f"canonical_format={canonical_format!r} requires competition_tier='international', not {tier!r}.",
        )
    if canonical_format == "Hundred" and tier == "international":
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_FORMAT_FILTERS",
            message="canonical_format='Hundred' is a franchise competition and cannot use competition_tier='international'.",
        )
    return tier


# ---------------------------------------------------------------------------
# Causal Historical Priors (`< reference_date`) & Model Loaders
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _load_priors_snapshot(snapshot_path_str: str) -> dict[str, Any]:
    path = Path(snapshot_path_str)
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=32)
def _load_cached_model(artifact_rel_path: str, models_dir_str: str) -> tuple[Any, dict[str, Any]]:
    return load_model_artifact(artifact_rel_path, models_dir=Path(models_dir_str))


@lru_cache(maxsize=6)
def _load_cohort_causal_tables(
    format_group: str, gender: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load minimal lightweight match/innings/match_teams tables for one (format_group, gender) cohort."""
    if not UNIVERSAL_TABLES["matches"].is_file():
        empty = pd.DataFrame()
        return empty, empty, empty, empty

    m_df = pd.read_parquet(
        UNIVERSAL_TABLES["matches"],
        columns=[
            "match_id",
            "season",
            "match_date",
            "format_group",
            "canonical_format",
            "gender",
            "balls_per_over",
            "overs_limit",
            "venue_id",
            "is_international",
            "is_major_franchise",
            "toss_decision",
            "winner_team_id",
            "outcome_result",
            "outcome_method",
            "innings_count",
        ],
        filters=[("format_group", "==", format_group), ("gender", "==", gender)],
    )
    if m_df.empty:
        empty = pd.DataFrame()
        return empty, empty, empty, empty

    mids = m_df["match_id"].tolist()
    inn_df = pd.read_parquet(
        UNIVERSAL_TABLES["innings"],
        columns=[
            "match_id",
            "innings_number",
            "batting_team_id",
            "bowling_team_id",
            "is_super_over",
            "is_declared",
            "powerplay_to",
            "target_overs",
            "total_runs",
            "legal_deliveries",
            "total_wickets",
        ],
        filters=[("match_id", "in", mids)],
    )
    mt_df = pd.read_parquet(
        UNIVERSAL_TABLES["match_teams"],
        columns=["match_id", "team_id", "is_match_winner"],
        filters=[("match_id", "in", mids)],
    )
    classified = classify_universal_modelling_matches(m_df, inn_df)
    normal_inn = inn_df[inn_df["is_super_over"] == False].copy()
    return classified, normal_inn, mt_df, m_df


def compute_causal_runtime_priors(
    *,
    format_group: str,
    gender: str,
    batting_team_id: Optional[str],
    bowling_team_id: Optional[str],
    venue_id: Optional[str],
    is_test_fc: bool,
    is_team1_batting: bool,
    reference_date: Optional[str],
    exclude_match_id: Optional[str],
    priors_cohort: dict[str, Any],
    fallbacks_out: list[str],
    warnings_out: list[str],
) -> dict[str, float]:
    """Resolve strictly `< reference_date` priors cleanly with explicit fallback notices."""
    g_pri = priors_cohort.get(
        "global", {"inn1_avg": 160.0, "chase_win_rate": 0.5, "draw_rate": 0.0, "hist_rr": 8.0}
    )

    classified, normal_inn, mt_df, _ = _load_cohort_causal_tables(format_group, gender)
    if classified.empty:
        fallbacks_out.append(f"No historical match archive found for ({format_group}, {gender}); using global defaults.")
        return {
            "venue_hist_inn1_avg": float(g_pri["inn1_avg"]),
            "venue_hist_chase_win_rate": float(g_pri["chase_win_rate"]),
            "venue_hist_draw_rate": float(g_pri.get("draw_rate", 0.0)),
            "batting_team_hist_rr": float(g_pri["hist_rr"]),
            "bowling_team_hist_econ": float(g_pri["hist_rr"]),
            "batting_team_hist_win_rate": 0.5,
            "bowling_team_hist_win_rate": 0.5,
            "batting_team_recent5_win_rate": 0.5,
            "bowling_team_recent5_win_rate": 0.5,
            "h2h_team_win_rate": 0.5,
        }

    hist = classified
    if reference_date is not None:
        ref_dt = pd.to_datetime(reference_date, errors="coerce")
        if pd.isna(ref_dt):
            raise AppHTTPException(
                status_code=400,
                code="INVALID_REFERENCE_DATE",
                message=f"Invalid reference_date '{reference_date}'. Expected ISO YYYY-MM-DD.",
            )
        hist = hist[hist["match_date_dt"] < ref_dt]
    if exclude_match_id:
        hist = hist[hist["match_id"] != exclude_match_id]

    if hist.empty:
        fallbacks_out.append("Zero historical matches prior to reference_date; using neutral cohort priors.")
        return {
            "venue_hist_inn1_avg": float(g_pri["inn1_avg"]),
            "venue_hist_chase_win_rate": float(g_pri["chase_win_rate"]),
            "venue_hist_draw_rate": float(g_pri.get("draw_rate", 0.0)),
            "batting_team_hist_rr": float(g_pri["hist_rr"]),
            "bowling_team_hist_econ": float(g_pri["hist_rr"]),
            "batting_team_hist_win_rate": 0.5,
            "bowling_team_hist_win_rate": 0.5,
            "batting_team_recent5_win_rate": 0.5,
            "bowling_team_recent5_win_rate": 0.5,
            "h2h_team_win_rate": 0.5,
        }

    decided_col = "is_clean_test_outcome" if is_test_fc else "is_clean_limited_decided"
    hist_mids = set(hist["match_id"].tolist())
    inn_sub = normal_inn[normal_inn["match_id"].isin(hist_mids)]

    # Global baselines strictly from `< reference_date`
    inn1_sub = inn_sub[inn_sub["innings_number"] == 1][
        ["match_id", "batting_team_id", "bowling_team_id", "total_runs"]
    ].rename(
        columns={
            "batting_team_id": "inn1_bat",
            "bowling_team_id": "inn1_bowl",
            "total_runs": "inn1_runs",
        }
    )
    inn2_sub = inn_sub[inn_sub["innings_number"] == 2][
        ["match_id", "batting_team_id"]
    ].rename(columns={"batting_team_id": "inn2_bat"})
    hm = hist.merge(inn1_sub, on="match_id", how="left").merge(inn2_sub, on="match_id", how="left")

    c_inn1 = hm[hm["is_clean_1st_innings_target"]]
    glob_inn1_avg = float(c_inn1["inn1_runs"].mean()) if not c_inn1.empty else float(g_pri["inn1_avg"])

    c_dec = hm[hm[decided_col]]
    if not c_dec.empty:
        glob_chase_wr = (
            float((c_dec["inn2_bat"] == c_dec["winner_team_id"]).mean())
            if not is_test_fc
            else 0.5
        )
        glob_draw_rate = float(c_dec["is_draw"].mean()) if is_test_fc else 0.0
    else:
        glob_chase_wr = float(g_pri["chase_win_rate"])
        glob_draw_rate = float(g_pri.get("draw_rate", 0.0))

    clean_inn = inn_sub.merge(
        hm[["match_id", "is_abandoned_no_result"]], on="match_id", how="inner"
    )
    clean_inn = clean_inn[~clean_inn["is_abandoned_no_result"]]
    tot_runs = float(clean_inn["total_runs"].sum()) if not clean_inn.empty else 0.0
    tot_balls = float(clean_inn["legal_deliveries"].sum()) if not clean_inn.empty else 0.0
    glob_rr = (tot_runs * 6.0 / tot_balls) if tot_balls > 0 else float(g_pri["hist_rr"])

    # Venue priors (`< reference_date`, weight=5)
    v_weight = 5.0
    if venue_id:
        vh = hm[hm["venue_id"] == venue_id]
        if vh.empty:
            warnings_out.append(f"Venue '{venue_id}' has zero causal history before reference_date; using global baseline.")
            fallbacks_out.append("venue_priors: fell back to causal global baseline (0 prior venue matches).")
            v_inn1_avg, v_chase_wr, v_draw_rate = glob_inn1_avg, glob_chase_wr, glob_draw_rate
        else:
            v_c1 = vh[vh["is_clean_1st_innings_target"]]
            v_cd = vh[vh[decided_col]]
            if len(vh) < 5:
                warnings_out.append(f"Venue '{venue_id}' has < 5 causal matches ({len(vh)}); shrunk toward global par.")
            n1 = float(len(v_c1))
            v_inn1_avg = (float(v_c1["inn1_runs"].sum()) + v_weight * glob_inn1_avg) / (n1 + v_weight)
            nd = float(len(v_cd))
            cw = float((v_cd["inn2_bat"] == v_cd["winner_team_id"]).sum()) if (not is_test_fc and nd > 0) else 0.0
            dr = float(v_cd["is_draw"].sum()) if (is_test_fc and nd > 0) else 0.0
            v_chase_wr = (cw + v_weight * glob_chase_wr) / (nd + v_weight)
            v_draw_rate = (dr + v_weight * glob_draw_rate) / (nd + v_weight)
    else:
        v_inn1_avg, v_chase_wr, v_draw_rate = glob_inn1_avg, glob_chase_wr, glob_draw_rate

    # Team overall + genuine trailing-5 recent form (`< reference_date`)
    mt_hist = mt_df[mt_df["match_id"].isin(hist_mids)].merge(
        hm[["match_id", "match_date_dt", decided_col, "is_draw"]],
        on="match_id",
        how="inner",
    )
    team_weight = 10.0
    ball_weight = team_weight * (300.0 if is_test_fc else 120.0)

    def _team_stats(tid: Optional[str], role_label: str) -> tuple[float, float, float, float]:
        if not tid:
            fallbacks_out.append(f"{role_label}_recent5_win_rate: no team_id provided; neutral 0.50 used.")
            return 0.5, 0.5, glob_rr, glob_rr
        t_rows = mt_hist[(mt_hist["team_id"] == tid) & (mt_hist[decided_col])]
        if t_rows.empty:
            warnings_out.append(f"Team '{tid}' has zero causal decided matches before reference_date; using neutral 0.50 prior.")
            fallbacks_out.append(f"{role_label}_priors: neutral 0.50 / global RR fallback.")
            return 0.5, 0.5, glob_rr, glob_rr

        pts = np.where(
            t_rows["is_match_winner"],
            1.0,
            np.where(is_test_fc & t_rows["is_draw"], 0.5, 0.0),
        )
        t_rows = t_rows.assign(_pts=pts).sort_values(["match_date_dt", "match_id"])
        n_dec = float(len(t_rows))
        tot_pts = float(t_rows["_pts"].sum())
        hist_wr = (tot_pts + team_weight * 0.5) / (n_dec + team_weight)

        # Genuine recent-5 decided match dates (NEVER copying overall win_rate silently)
        daily_t = (
            t_rows.groupby("match_date_dt", as_index=False)
            .agg(pts=("_pts", "sum"), cnt=("_pts", "count"))
            .sort_values("match_date_dt")
            .tail(5)
        )
        r5_pts = float(daily_t["pts"].sum())
        r5_cnt = float(daily_t["cnt"].sum())
        recent5_wr = (r5_pts + 3.0 * 0.5) / (r5_cnt + 3.0)

        bi = clean_inn[clean_inn["batting_team_id"] == tid]
        wi = clean_inn[clean_inn["bowling_team_id"] == tid]
        b_r = float(bi["total_runs"].sum()) if not bi.empty else 0.0
        b_b = float(bi["legal_deliveries"].sum()) if not bi.empty else 0.0
        w_r = float(wi["total_runs"].sum()) if not wi.empty else 0.0
        w_b = float(wi["legal_deliveries"].sum()) if not wi.empty else 0.0
        h_rr = (b_r * 6.0 + ball_weight * glob_rr) / (b_b + ball_weight)
        h_econ = (w_r * 6.0 + ball_weight * glob_rr) / (w_b + ball_weight)
        return hist_wr, recent5_wr, h_rr, h_econ

    bat_wr, bat_r5, bat_rr, _ = _team_stats(batting_team_id, "batting_team")
    bowl_wr, bowl_r5, _, bowl_econ = _team_stats(bowling_team_id, "bowling_team")

    # Genuine causal pairwise H2H win rate (`< reference_date`)
    h2h_wr = 0.5
    if batting_team_id and bowling_team_id and batting_team_id != bowling_team_id:
        h2h_mids = set(mt_hist.loc[mt_hist["team_id"] == batting_team_id, "match_id"]) & set(
            mt_hist.loc[mt_hist["team_id"] == bowling_team_id, "match_id"]
        )
        h2h_dec = hm[(hm["match_id"].isin(h2h_mids)) & (hm[decided_col])]
        if h2h_dec.empty:
            fallbacks_out.append("h2h_team_win_rate: 0 prior decided meetings before reference_date; neutral 0.50 used.")
        else:
            ref_team = batting_team_id if (not is_test_fc or is_team1_batting) else bowling_team_id
            h_pts = float(
                np.where(
                    h2h_dec["winner_team_id"] == ref_team,
                    1.0,
                    np.where(is_test_fc & h2h_dec["is_draw"], 0.5, 0.0),
                ).sum()
            )
            h2h_wr = (h_pts + 5.0 * 0.5) / (float(len(h2h_dec)) + 5.0)
    else:
        fallbacks_out.append("h2h_team_win_rate: teams omitted or identical; neutral 0.50 used.")

    return {
        "venue_hist_inn1_avg": float(v_inn1_avg),
        "venue_hist_chase_win_rate": float(v_chase_wr),
        "venue_hist_draw_rate": float(v_draw_rate),
        "batting_team_hist_rr": float(bat_rr),
        "bowling_team_hist_econ": float(bowl_econ),
        "batting_team_hist_win_rate": float(bat_wr),
        "bowling_team_hist_win_rate": float(bowl_wr),
        "batting_team_recent5_win_rate": float(bat_r5),
        "bowling_team_recent5_win_rate": float(bowl_r5),
        "h2h_team_win_rate": float(h2h_wr),
    }


def _resolve_active_model(
    format_group: str,
    gender: str,
    task_type: str,
    db_path: Path,
    models_dir: Path,
    registry_json_path: Path,
) -> tuple[Any, dict[str, Any]]:
    runs = list_model_runs(
        db_path=db_path,
        registry_json_path=registry_json_path,
        format_group=format_group,
        gender=gender,
        task_type=task_type,
        active_only=True,
    )
    if not runs:
        all_runs = list_model_runs(
            db_path=db_path,
            registry_json_path=registry_json_path,
            format_group=format_group,
            gender=gender,
            active_only=False,
        )
        if all_runs and all_runs[0]["status"] == "insufficient_data":
            raise AppHTTPException(
                status_code=400,
                code="UNSUPPORTED_MODEL_COHORT",
                message=all_runs[0]["limitations"],
            )
        raise AppHTTPException(
            status_code=400,
            code="MODEL_NOT_AVAILABLE",
            message=f"No approved active model found for ({format_group}, {gender}, {task_type}).",
        )

    meta = runs[0]
    art_path = meta.get("artifact_path")
    if not art_path:
        raise AppHTTPException(
            status_code=500,
            code="MODEL_ARTIFACT_MISSING",
            message=f"Active model '{meta['model_id']}' has no artifact path.",
        )
    return _load_cached_model(str(art_path), str(models_dir)), meta


def _build_feature_row(
    req: WhatIfSimulationRequest,
    *,
    format_group: str,
    balls_per_over: int,
    balls_completed: int,
    max_legal_balls: Optional[int],
    resolved_tier: str,
    priors: dict[str, float],
    fallbacks_out: list[str],
    warnings_out: list[str],
) -> tuple[dict[str, Any], float]:
    """Build single simulation state feature dictionary preserving exact trained model feature keys."""
    crr = (
        (req.current_score * float(balls_per_over)) / balls_completed
        if balls_completed > 0
        else float(priors["batting_team_hist_rr"])
    )
    r3_rr = (req.recent_3ov_runs / 3.0) if req.recent_3ov_runs is not None else crr
    r5_rr = (req.recent_5ov_runs / 5.0) if req.recent_5ov_runs is not None else crr

    if req.scenario and req.scenario.scoring_approach:
        approach_delta = {"aggressive": 1.4, "balanced": 0.0, "defensive": -1.2}[
            req.scenario.scoring_approach
        ]
        r3_rr = max(1.0, r3_rr + approach_delta)
        r5_rr = max(1.0, r5_rr + approach_delta * 0.75)

    if req.wickets_last_5_overs is not None:
        w5 = float(req.wickets_last_5_overs)
    else:
        w5 = float("nan")
        fallbacks_out.append(
            "wickets_last_5_overs omitted; imputed via model training-cohort median."
        )

    is_modern = 1.0
    if req.reference_date:
        try:
            if int(req.reference_date[:4]) < 2018:
                is_modern = 0.0
        except ValueError:
            pass

    row: dict[str, Any] = {
        "current_runs": float(req.current_score),
        "balls_completed": float(balls_completed),
        "wickets_lost": float(req.wickets_lost),
        "wickets_in_hand": float(10 - req.wickets_lost),
        "current_run_rate": float(crr),
        "recent_3ov_run_rate": float(r3_rr),
        "recent_5ov_run_rate": float(r5_rr),
        "wickets_last_5_overs": w5,
        "venue_hist_inn1_avg": priors["venue_hist_inn1_avg"],
        "venue_hist_chase_win_rate": priors["venue_hist_chase_win_rate"],
        "venue_hist_draw_rate": priors["venue_hist_draw_rate"],
        "batting_team_hist_rr": priors["batting_team_hist_rr"],
        "bowling_team_hist_econ": priors["bowling_team_hist_econ"],
        "batting_team_hist_win_rate": priors["batting_team_hist_win_rate"],
        "bowling_team_hist_win_rate": priors["bowling_team_hist_win_rate"],
        "batting_team_recent5_win_rate": priors["batting_team_recent5_win_rate"],
        "bowling_team_recent5_win_rate": priors["bowling_team_recent5_win_rate"],
        "h2h_team_win_rate": priors["h2h_team_win_rate"],
        "toss_elected_field": 1.0 if req.toss_decision == "field" else 0.0,
        "is_hundred": 1.0 if balls_per_over == 5 else 0.0,
        "is_international": 1.0 if resolved_tier == "international" else 0.0,
        "is_major_franchise": 1.0 if resolved_tier == "major_franchise" else 0.0,
        "is_modern_era": is_modern,
    }

    if format_group == "Test_FC":
        prior_match_balls = _overs_to_legal_balls(req.prior_match_overs, balls_per_over)
        t1_tot = req.prior_team1_runs + (req.current_score if req.is_team1_batting else 0)
        t2_tot = req.prior_team2_runs + (0 if req.is_team1_batting else req.current_score)
        team1_lead = float(t1_tot - t2_tot)
        t1_wr = (
            priors["batting_team_hist_win_rate"]
            if req.is_team1_batting
            else priors["bowling_team_hist_win_rate"]
        )
        t2_wr = (
            priors["bowling_team_hist_win_rate"]
            if req.is_team1_batting
            else priors["batting_team_hist_win_rate"]
        )
        t1_r5 = (
            priors["batting_team_recent5_win_rate"]
            if req.is_team1_batting
            else priors["bowling_team_recent5_win_rate"]
        )
        t2_r5 = (
            priors["bowling_team_recent5_win_rate"]
            if req.is_team1_batting
            else priors["batting_team_recent5_win_rate"]
        )
        row.update(
            {
                "innings_number": float(req.innings_number),
                "is_team1_batting": 1.0 if req.is_team1_batting else 0.0,
                "team1_lead": team1_lead,
                "match_balls_elapsed": float(prior_match_balls + balls_completed),
                "team1_hist_win_rate": float(t1_wr),
                "team2_hist_win_rate": float(t2_wr),
                "team1_recent5_win_rate": float(t1_r5),
                "team2_recent5_win_rate": float(t2_r5),
                "h2h_team1_win_rate": priors["h2h_team_win_rate"],
            }
        )
        return row, crr

    assert max_legal_balls is not None
    balls_remaining = max(1, max_legal_balls - balls_completed)
    progress_frac = min(1.0, balls_completed / float(max_legal_balls))
    row["balls_remaining"] = float(balls_remaining)
    row["progress_frac"] = float(progress_frac)

    if req.innings_number == 1:
        par_proj = float(req.current_score) + priors["venue_hist_inn1_avg"] * (
            1.0 - progress_frac
        ) * (((10 - req.wickets_lost) / 10.0) ** 0.6)
        row["projected_score_delta_vs_par"] = par_proj - priors["venue_hist_inn1_avg"]
    else:
        assert req.target_runs is not None
        runs_remaining = max(0, req.target_runs - req.current_score)
        rrr = (runs_remaining * float(balls_per_over)) / float(balls_remaining)
        rr_diff = crr - rrr
        row["target_runs"] = float(req.target_runs)
        row["runs_remaining"] = float(runs_remaining)
        row["required_run_rate"] = float(rrr)
        row["run_rate_diff"] = float(rr_diff)
        row["rr_pressure_x_wickets"] = float(rrr / max(10 - req.wickets_lost, 1))
        if rrr > 24.0:
            warnings_out.append(
                f"Required run rate ({rrr:.2f}) is extreme; extrapolation uncertainty is elevated."
            )

    return row, crr


def predict_states_batch(
    requests: list[WhatIfSimulationRequest],
    *,
    format_group: str,
    gender: str,
    balls_per_over: int,
    max_legal_balls: Optional[int],
    resolved_tier: str,
    priors: dict[str, float],
    db_path: Path,
    models_dir: Path,
    registry_json_path: Path,
    fallbacks_out: list[str],
    warnings_out: list[str],
) -> tuple[list[SingleStatePrediction], list[dict[str, Any]]]:
    """Vectorized batch evaluation over validated requests sharing one (format_group, gender, innings)."""
    if not requests:
        return [], []

    rows: list[dict[str, Any]] = []
    balls_list: list[int] = []
    crrs: list[float] = []
    for r in requests:
        b = resolve_balls_completed(r, balls_per_over, max_legal_balls)
        row, crr = _build_feature_row(
            r,
            format_group=format_group,
            balls_per_over=balls_per_over,
            balls_completed=b,
            max_legal_balls=max_legal_balls,
            resolved_tier=resolved_tier,
            priors=priors,
            fallbacks_out=fallbacks_out,
            warnings_out=warnings_out,
        )
        rows.append(row)
        balls_list.append(b)
        crrs.append(crr)

    X_df = pd.DataFrame(rows)
    models_used: list[dict[str, Any]] = []

    if format_group == "Test_FC":
        has_inn1 = any(r.innings_number == 1 for r in requests)
        proj_means: Optional[np.ndarray] = None
        score_model_obj: Any = None
        if has_inn1:
            (score_model_obj, _), score_meta = _resolve_active_model(
                "Test_FC", gender, "score_inn1", db_path, models_dir, registry_json_path
            )
            models_used.append({
                "model_id": score_meta["model_id"],
                "model_version": score_meta["model_version"],
                "task_type": "score_inn1",
            })
            proj_means = score_model_obj.predict(X_df)

        (test_model, _), test_meta = _resolve_active_model(
            "Test_FC", gender, "test_outcome_3class", db_path, models_dir, registry_json_path
        )
        models_used.append({
            "model_id": test_meta["model_id"],
            "model_version": test_meta["model_version"],
            "task_type": "test_outcome_3class",
        })
        probs_mat = test_model.predict_proba(X_df)

        preds: list[SingleStatePrediction] = []
        for idx, r in enumerate(requests):
            p_t1_r = round(float(probs_mat[idx, 0]), 4)
            p_t2_r = round(float(probs_mat[idx, 1]), 4)
            p_draw_r = round(max(0.0, min(1.0, 1.0 - p_t1_r - p_t2_r)), 4)
            bat_win_r = p_t1_r if r.is_team1_batting else p_t2_r
            bowl_win_r = p_t2_r if r.is_team1_batting else p_t1_r
            pm = pp25 = pp75 = None
            if r.innings_number == 1 and proj_means is not None and score_model_obj is not None:
                pm = round(max(float(r.current_score), float(r.current_score) + float(proj_means[idx])), 1)
                pp25 = round(max(float(r.current_score), pm + score_model_obj.residual_q25), 1)
                pp75 = round(max(pp25, pm + score_model_obj.residual_q75), 1)
            preds.append(
                SingleStatePrediction(
                    projected_score_mean=pm,
                    projected_score_p25=pp25,
                    projected_score_p75=pp75,
                    batting_team_win_probability=bat_win_r,
                    bowling_team_win_probability=bowl_win_r,
                    team1_win_probability=p_t1_r,
                    team2_win_probability=p_t2_r,
                    draw_probability=p_draw_r,
                    diagnostics={
                        "balls_completed": balls_list[idx],
                        "balls_per_over": balls_per_over,
                        "current_run_rate": round(crrs[idx], 2),
                        "team1_lead": int(rows[idx]["team1_lead"]),
                        "match_balls_elapsed": int(rows[idx]["match_balls_elapsed"]),
                        "venue_par_score": round(priors["venue_hist_inn1_avg"], 1),
                    },
                )
            )
        return preds, models_used

    # Limited-overs batch prediction
    assert max_legal_balls is not None
    inn_no = requests[0].innings_number
    if inn_no == 1:
        (score_model, _), score_meta = _resolve_active_model(
            format_group, gender, "score_inn1", db_path, models_dir, registry_json_path
        )
        (win_model, _), win_meta = _resolve_active_model(
            format_group, gender, "win_prob_inn1", db_path, models_dir, registry_json_path
        )
        models_used.extend([
            {"model_id": score_meta["model_id"], "model_version": score_meta["model_version"], "task_type": "score_inn1"},
            {"model_id": win_meta["model_id"], "model_version": win_meta["model_version"], "task_type": "win_prob_inn1"},
        ])
        rem_preds = score_model.predict(X_df)
        win_probs = win_model.predict_proba(X_df)
        preds = []
        for idx, r in enumerate(requests):
            pm = round(max(float(r.current_score), float(r.current_score) + float(rem_preds[idx])), 1)
            pp25 = round(max(float(r.current_score), pm + score_model.residual_q25), 1)
            pp75 = round(max(pp25, pm + score_model.residual_q75), 1)
            if pm > priors["venue_hist_inn1_avg"] * 1.75:
                warnings_out.append(
                    "Projected total lies far above typical historical par scores (out-of-distribution regime)."
                )
            p_bat_r = round(float(win_probs[idx]), 4)
            preds.append(
                SingleStatePrediction(
                    projected_score_mean=pm,
                    projected_score_p25=pp25,
                    projected_score_p75=pp75,
                    batting_team_win_probability=p_bat_r,
                    bowling_team_win_probability=round(max(0.0, 1.0 - p_bat_r), 4),
                    diagnostics={
                        "balls_completed": balls_list[idx],
                        "balls_remaining": int(rows[idx]["balls_remaining"]),
                        "balls_per_over": balls_per_over,
                        "scheduled_max_balls": max_legal_balls,
                        "current_run_rate": round(crrs[idx], 2),
                        "venue_par_score": round(priors["venue_hist_inn1_avg"], 1),
                    },
                )
            )
        return preds, models_used

    # Innings 2 chase vectorized prediction
    needs_model = any(int(rows[i]["runs_remaining"]) > 0 for i in range(len(requests)))
    chase_probs = np.ones(len(requests), dtype="float64")
    if needs_model:
        (chase_model, _), chase_meta = _resolve_active_model(
            format_group, gender, "chase_win", db_path, models_dir, registry_json_path
        )
        models_used.append({
            "model_id": chase_meta["model_id"],
            "model_version": chase_meta["model_version"],
            "task_type": "chase_win",
        })
        raw_probs = chase_model.predict_proba(X_df)
        for idx in range(len(requests)):
            if int(rows[idx]["runs_remaining"]) > 0:
                chase_probs[idx] = float(raw_probs[idx])

    preds = []
    for idx, r in enumerate(requests):
        p_chase_r = round(float(chase_probs[idx]), 4)
        preds.append(
            SingleStatePrediction(
                batting_team_win_probability=p_chase_r,
                bowling_team_win_probability=round(max(0.0, 1.0 - p_chase_r), 4),
                diagnostics={
                    "target_runs": r.target_runs,
                    "runs_remaining": int(rows[idx]["runs_remaining"]),
                    "balls_completed": balls_list[idx],
                    "balls_remaining": int(rows[idx]["balls_remaining"]),
                    "balls_per_over": balls_per_over,
                    "scheduled_max_balls": max_legal_balls,
                    "current_run_rate": round(crrs[idx], 2),
                    "required_run_rate": round(float(rows[idx]["required_run_rate"]), 2),
                    "run_rate_diff": round(float(rows[idx]["run_rate_diff"]), 2),
                    "venue_par_score": round(priors["venue_hist_inn1_avg"], 1),
                },
            )
        )
    return preds, models_used


def validate_base_simulation_request(req: WhatIfSimulationRequest) -> tuple[str, int, Optional[int]]:
    """Validate format, innings, target, and scheduled overs invariants before prediction."""
    format_group = FORMAT_TO_GROUP[req.canonical_format]
    bpo = balls_per_over_for(req.canonical_format)
    max_balls = resolve_max_legal_balls(req.canonical_format, format_group, bpo, req.scheduled_overs)

    if format_group != "Test_FC" and req.innings_number > 2:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_INNINGS_FOR_FORMAT",
            message=f"innings_number={req.innings_number} is invalid for {req.canonical_format}; limited-overs uses 1 or 2.",
        )
    if format_group != "Test_FC" and req.innings_number == 2 and req.target_runs is None:
        raise AppHTTPException(
            status_code=400,
            code="TARGET_RUNS_REQUIRED",
            message="target_runs is required when simulating a 2nd-innings limited-overs chase.",
        )
    if format_group != "Test_FC" and req.innings_number == 1 and req.target_runs is not None:
        raise AppHTTPException(
            status_code=400,
            code="TARGET_RUNS_FORBIDDEN_IN_INN1",
            message="target_runs must not be provided for a 1st-innings simulation.",
        )
    return format_group, bpo, max_balls


def build_counterfactual_request(
    req: WhatIfSimulationRequest,
    sc: WhatIfScenarioOverrides,
    balls_per_over: int,
    max_legal_balls: Optional[int],
) -> WhatIfSimulationRequest:
    """Apply ball-safe counterfactual deltas onto a validated baseline request."""
    new_wkts = req.wickets_lost + sc.wickets_lost_delta
    if new_wkts < 0 or new_wkts > 9:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_SCENARIO_WICKETS",
            message=f"Scenario wickets_lost ({new_wkts}) must remain between 0 and 9.",
        )
    new_score = req.current_score + sc.additional_runs
    if new_score < 0:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_SCENARIO_SCORE",
            message="Scenario current_score cannot be negative.",
        )
    base_balls = resolve_balls_completed(req, balls_per_over, max_legal_balls)
    new_balls = apply_ball_delta(
        base_balls, sc.overs_delta, sc.balls_delta, balls_per_over, max_legal_balls
    )
    new_overs = _legal_balls_to_overs(new_balls, balls_per_over)
    new_target = sc.target_runs_override if sc.target_runs_override is not None else req.target_runs

    return req.model_copy(
        update={
            "wickets_lost": new_wkts,
            "current_score": new_score,
            "overs_completed": new_overs,
            "balls_completed_override": new_balls if req.balls_completed_override is not None else None,
            "target_runs": new_target,
            "scenario": sc,
        }
    )


def describe_scenario_overrides(sc: WhatIfScenarioOverrides) -> str:
    """Format concise human-readable scenario delta summary."""
    parts = []
    if sc.wickets_lost_delta:
        parts.append(f"wickets {sc.wickets_lost_delta:+d}")
    if sc.additional_runs:
        parts.append(f"runs {sc.additional_runs:+d}")
    if sc.balls_delta is not None and sc.balls_delta != 0:
        parts.append(f"balls {sc.balls_delta:+d}")
    elif sc.overs_delta:
        parts.append(f"overs {sc.overs_delta:+.1f}")
    if sc.target_runs_override is not None:
        parts.append(f"target={sc.target_runs_override}")
    if sc.scoring_approach:
        parts.append(f"approach={sc.scoring_approach}")
    return ", ".join(parts) or "identical counterfactual"


def run_what_if_simulation(
    req: WhatIfSimulationRequest,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> WhatIfSimulationResponse:
    """Validate cricket state & run baseline + optional What-If counterfactual simulation."""
    format_group, bpo, max_balls = validate_base_simulation_request(req)
    warnings: list[str] = []
    fallbacks: list[str] = []

    resolved_tier = resolve_competition_tier(
        req.canonical_format, req.competition, req.competition_tier, fallbacks
    )

    snapshot = _load_priors_snapshot(str(models_dir / "priors_snapshot.json"))
    priors_cohort = snapshot.get(f"{format_group}/{req.gender}", {})
    priors = compute_causal_runtime_priors(
        format_group=format_group,
        gender=req.gender,
        batting_team_id=req.batting_team_id,
        bowling_team_id=req.bowling_team_id,
        venue_id=req.venue_id,
        is_test_fc=(format_group == "Test_FC"),
        is_team1_batting=req.is_team1_batting,
        reference_date=req.reference_date,
        exclude_match_id=req.exclude_match_id,
        priors_cohort=priors_cohort,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    req_list = [req]
    if req.scenario is not None:
        req_list.append(build_counterfactual_request(req, req.scenario, bpo, max_balls))

    preds, models_used = predict_states_batch(
        req_list,
        format_group=format_group,
        gender=req.gender,
        balls_per_over=bpo,
        max_legal_balls=max_balls,
        resolved_tier=resolved_tier,
        priors=priors,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )
    baseline_pred = preds[0]

    scenario_comp: Optional[ScenarioComparison] = None
    if req.scenario is not None:
        sc_pred = preds[1]
        score_delta = (
            round(sc_pred.projected_score_mean - baseline_pred.projected_score_mean, 1)
            if sc_pred.projected_score_mean is not None and baseline_pred.projected_score_mean is not None
            else None
        )
        win_delta = (
            round(sc_pred.batting_team_win_probability - baseline_pred.batting_team_win_probability, 4)
            if sc_pred.batting_team_win_probability is not None and baseline_pred.batting_team_win_probability is not None
            else None
        )
        draw_delta = (
            round(sc_pred.draw_probability - baseline_pred.draw_probability, 4)
            if sc_pred.draw_probability is not None and baseline_pred.draw_probability is not None
            else None
        )
        scenario_comp = ScenarioComparison(
            scenario_description=describe_scenario_overrides(req.scenario),
            scenario_prediction=sc_pred,
            projected_score_delta=score_delta,
            batting_team_win_prob_delta=win_delta,
            draw_prob_delta=draw_delta,
        )

    assumptions: list[str] = [
        f"Format cohort: {req.canonical_format} ({format_group}, {req.gender}, {bpo} balls/over, tier={resolved_tier}).",
        "Assumes standard non-D/L match rules unless shortened scheduled_overs is explicitly set.",
        "Assumes neutral pitch deterioration, weather, and dew (unobserved in Cricsheet feeds).",
    ]
    if req.reference_date:
        assumptions.append(f"Causal feature cutoff: strictly match_date < {req.reference_date}.")

    return WhatIfSimulationResponse(
        canonical_format=req.canonical_format,
        format_group=format_group,
        gender=req.gender,
        innings_number=req.innings_number,
        competition_tier=resolved_tier,
        balls_per_over=bpo,
        baseline_prediction=baseline_pred,
        scenario_comparison=scenario_comp,
        models_used=models_used,
        feature_fallbacks=list(dict.fromkeys(fallbacks)),
        assumptions=assumptions,
        warnings=list(dict.fromkeys(warnings)),
        provenance=load_provenance("universal"),
    )
