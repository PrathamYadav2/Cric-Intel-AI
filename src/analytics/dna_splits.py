"""Phase D.3 advanced DNA analytics: Pressure DNA, Opposition DNA, Venue DNA, and Career Evolution."""

from collections import OrderedDict
import math
import re
from threading import Lock
from typing import Any, Literal, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel

from src.analytics.batting import _aggregate_batting, _infer_format_group
from src.analytics.bowling import _aggregate_bowling, _format_overs_mixed
from src.analytics.data_loader import is_universal_scope, load_teams_lookup, load_venues_lookup
from src.analytics.dna_profiles import DataStatus, _resolve_cohort_or_raise, _round_opt
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    NON_DISMISSAL_WICKET_KINDS,
    get_format_thresholds,
)
from src.analytics.player_dna import PlayerDNAContext, load_player_dna_context
from src.api.schemas import AppHTTPException
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

_SPLITS_CACHE_MAX_SIZE = 64
_SPLITS_CACHE_LOCK = Lock()
_SPLITS_CACHE: OrderedDict[tuple[Any, ...], Any] = OrderedDict()

_KNOCKOUT_STAGE_RE = re.compile(r"(?:final|semi|qualifier|eliminator|knockout)", re.IGNORECASE)
_PRESSURE_MIN_INNINGS = 8
_CLOSE_RUN_MARGINS: dict[str, int] = {"T20": 15, "ODI_LA": 25, "Test_FC": 40}


def clear_dna_splits_cache() -> None:
    """Clear bounded caches for Pressure, Opposition, Venue, and Career Evolution DNA."""
    with _SPLITS_CACHE_LOCK:
        _SPLITS_CACHE.clear()


def _check_gender_isolation(role_dfs: list[pd.DataFrame], gender: Optional[str]) -> Optional[str]:
    if gender is not None:
        return gender
    g_set: set[str] = set()
    for df in role_dfs:
        if not df.empty and "gender" in df.columns:
            g_set.update(df["gender"].dropna().astype(str).unique())
    if len(g_set) > 1:
        raise AppHTTPException(
            status_code=400,
            code="MIXED_GENDERS",
            message=(
                f"Player has records across multiple genders ({sorted(g_set)}). "
                "Specify 'gender' to keep men's and women's cohorts isolated."
            ),
            details={"available_genders": sorted(g_set)},
        )
    return next(iter(g_set)) if len(g_set) == 1 else None


def _batting_innings_consistency(df: pd.DataFrame, player_id: str) -> tuple[Optional[float], Optional[float]]:
    if df.empty:
        return None, None
    work = df.assign(
        _runs=(df["runs_batter"].where(df["batter_id"] == player_id, 0)).astype("int64"),
    )
    scores = work.groupby("innings_id", sort=False)["_runs"].sum()
    n = len(scores)
    med = round(float(scores.median()), 2) if n >= 1 else None
    std = round(float(scores.std(ddof=1)), 2) if n >= 2 else None
    return med, std


def _extract_batting_summary(
    sub_df: pd.DataFrame,
    player_id: str,
    use_uni: bool,
    threshold_group: Optional[str],
    players_lookup: pd.DataFrame,
) -> Optional[dict[str, Any]]:
    if sub_df.empty:
        return None
    agg = _aggregate_batting(
        sub_df,
        group_by_phase=False,
        universal=use_uni,
        threshold_group=threshold_group,
        players_df=players_lookup,
    )
    sub = agg[agg["player_id"] == player_id]
    if sub.empty:
        return None
    r = sub.iloc[0]
    med, std = _batting_innings_consistency(sub_df, player_id)
    inn_cnt = int(r["innings_batted"])
    balls_f = int(r["balls_faced"])
    is_low = bool(r["is_low_sample"])
    return {
        "matches_count": int(sub_df["match_id"].nunique()),
        "innings_batted": inn_cnt,
        "runs": int(r["runs"]),
        "balls_faced": balls_f,
        "dismissals": int(r["dismissals"]),
        "not_outs": int(r["not_outs"]),
        "highest_score": int(r["highest_score"]),
        "fours": int(r["fours"]),
        "sixes": int(r["sixes"]),
        "fifties": int(r["fifties"]),
        "hundreds": int(r["hundreds"]),
        "average": None if pd.isna(r["average"]) else float(r["average"]),
        "strike_rate": None if pd.isna(r["strike_rate"]) else float(r["strike_rate"]),
        "boundary_pct": None if pd.isna(r["boundary_ball_pct"]) else float(r["boundary_ball_pct"]),
        "dot_pct": None if pd.isna(r["dot_pct"]) else float(r["dot_pct"]),
        "consistency_median_runs": med,
        "consistency_std_dev_runs": std,
        "is_low_sample": is_low,
        "sample_warning": None if pd.isna(r["sample_warning"]) else str(r["sample_warning"]),
        "data_status": "low_sample" if is_low else "available",
    }


def _extract_bowling_summary(
    sub_df: pd.DataFrame,
    player_id: str,
    use_uni: bool,
    threshold_group: Optional[str],
    default_bpo: int,
    players_lookup: pd.DataFrame,
) -> Optional[dict[str, Any]]:
    if sub_df.empty:
        return None
    agg = _aggregate_bowling(
        sub_df,
        group_by_phase=False,
        universal=use_uni,
        threshold_group=threshold_group,
        balls_per_over=default_bpo,
        players_df=players_lookup,
    )
    sub = agg[agg["player_id"] == player_id]
    if sub.empty:
        return None
    r = sub.iloc[0]
    legal_b = int(r["legal_balls"])
    bound_c = int(sub_df["runs_batter"].isin([4, 6]).sum())
    is_low = bool(r["is_low_sample"])
    return {
        "matches_count": int(sub_df["match_id"].nunique()),
        "innings_bowled": int(r["innings_bowled"]),
        "legal_balls": legal_b,
        "overs": str(r["overs"]),
        "runs_conceded": int(r["runs_conceded"]),
        "wickets": int(r["wickets"]),
        "maidens": int(r["maidens"]),
        "five_wicket_hauls": int(r["five_wicket_hauls"]),
        "economy": None if pd.isna(r["economy"]) else float(r["economy"]),
        "bowling_average": None if pd.isna(r["bowling_average"]) else float(r["bowling_average"]),
        "bowling_strike_rate": None if pd.isna(r["bowling_strike_rate"]) else float(r["bowling_strike_rate"]),
        "dot_pct": None if pd.isna(r["dot_pct"]) else float(r["dot_pct"]),
        "boundary_conceded_pct": _round_opt(bound_c, legal_b, 100.0),
        "is_low_sample": is_low,
        "sample_warning": None if pd.isna(r["sample_warning"]) else str(r["sample_warning"]),
        "data_status": "low_sample" if is_low else "available",
    }


def _grouped_batting_stats(
    df: pd.DataFrame,
    group_cols: list[str],
    player_id: str,
) -> dict[tuple[str, ...], dict[str, Any]]:
    """Compute vectorized batting + consistency aggregates across all `group_cols` in a single pass."""
    if df.empty:
        return {}
    clean = df.dropna(subset=group_cols)
    if clean.empty:
        return {}

    inn_meta = clean[group_cols + ["innings_id", "match_id"]].drop_duplicates(
        subset=group_cols + ["innings_id"]
    )
    meta_agg = inn_meta.groupby(group_cols, sort=False).agg(
        matches_count=("match_id", "nunique"),
        innings_batted=("innings_id", "nunique"),
    )

    work = clean.assign(
        _s_runs=np.where(clean["batter_id"] == player_id, clean["runs_batter"], 0).astype("int64"),
        _s_ball=np.where((clean["batter_id"] == player_id) & (clean["extras_wides"] == 0), 1, 0).astype("int32"),
        _s_four=np.where((clean["batter_id"] == player_id) & (clean["runs_batter"] == 4), 1, 0).astype("int32"),
        _s_six=np.where((clean["batter_id"] == player_id) & (clean["runs_batter"] == 6), 1, 0).astype("int32"),
        _s_dot=np.where(
            (clean["batter_id"] == player_id) & (clean["extras_wides"] == 0) & (clean["runs_batter"] == 0),
            1,
            0,
        ).astype("int32"),
        _s_dis=np.where(
            clean["is_wicket"]
            & (clean["player_out_id"] == player_id)
            & (~clean["wicket_kind"].isin(NON_DISMISSAL_WICKET_KINDS)),
            1,
            0,
        ).astype("int32"),
    )
    deliv_agg = work.groupby(group_cols, sort=False).agg(
        runs=("_s_runs", "sum"),
        balls_faced=("_s_ball", "sum"),
        fours=("_s_four", "sum"),
        sixes=("_s_six", "sum"),
        dot_balls=("_s_dot", "sum"),
        dismissals=("_s_dis", "sum"),
    )

    inn_scores = (
        work.groupby(group_cols + ["innings_id"], sort=False)["_s_runs"]
        .sum()
        .reset_index()
    )
    inn_scores = inn_scores.assign(
        _fifty=((inn_scores["_s_runs"] >= 50) & (inn_scores["_s_runs"] < 100)).astype("int32"),
        _hundred=(inn_scores["_s_runs"] >= 100).astype("int32"),
    )
    inn_agg = inn_scores.groupby(group_cols, sort=False).agg(
        highest_score=("_s_runs", "max"),
        fifties=("_fifty", "sum"),
        hundreds=("_hundred", "sum"),
        med_runs=("_s_runs", "median"),
        std_runs=("_s_runs", "std"),
    )

    merged = meta_agg.join(deliv_agg, how="left").join(inn_agg, how="left").reset_index()
    out: dict[tuple[str, ...], dict[str, Any]] = {}
    fmt_idx = group_cols.index("canonical_format") if "canonical_format" in group_cols else -1

    for row in merged.itertuples(index=False):
        key = tuple(str(getattr(row, c)) for c in group_cols)
        fmt_s = str(getattr(row, "canonical_format")) if fmt_idx >= 0 else None
        fg_s = _infer_format_group(None, fmt_s)
        thresh = get_format_thresholds(fg_s)

        inn_b = int(row.innings_batted)
        runs_v = int(row.runs)
        balls_v = int(row.balls_faced)
        fours_v = int(row.fours)
        sixes_v = int(row.sixes)
        dots_v = int(row.dot_balls)
        dis_v = int(row.dismissals)
        not_outs_v = max(0, inn_b - dis_v)
        is_low = (balls_v < thresh["batting_balls"]) or (inn_b < thresh["batting_innings"])
        warn = (
            f"Low sample size (<{thresh['batting_balls']} balls faced or <{thresh['batting_innings']} innings)"
            if is_low
            else None
        )
        out[key] = {
            "matches_count": int(row.matches_count),
            "innings_batted": inn_b,
            "runs": runs_v,
            "balls_faced": balls_v,
            "dismissals": dis_v,
            "not_outs": not_outs_v,
            "highest_score": int(row.highest_score),
            "fours": fours_v,
            "sixes": sixes_v,
            "fifties": int(row.fifties),
            "hundreds": int(row.hundreds),
            "average": _round_opt(runs_v, dis_v),
            "strike_rate": _round_opt(runs_v, balls_v, 100.0),
            "boundary_pct": _round_opt(fours_v + sixes_v, balls_v, 100.0),
            "dot_pct": _round_opt(dots_v, balls_v, 100.0),
            "consistency_median_runs": None if pd.isna(row.med_runs) else round(float(row.med_runs), 2),
            "consistency_std_dev_runs": None if pd.isna(row.std_runs) else round(float(row.std_runs), 2),
            "is_low_sample": is_low,
            "sample_warning": warn,
            "data_status": "low_sample" if is_low else "available",
        }
    return out


def _grouped_bowling_stats(
    df: pd.DataFrame,
    group_cols: list[str],
) -> dict[tuple[str, ...], dict[str, Any]]:
    """Compute vectorized bowling + 5-ball Hundred aggregates across all `group_cols` in a single pass."""
    if df.empty:
        return {}
    clean = df.dropna(subset=group_cols)
    if clean.empty:
        return {}

    bpo_s = clean["balls_per_over"].fillna(6).astype("int64") if "balls_per_over" in clean.columns else pd.Series(6, index=clean.index, dtype="int64")
    is_legal = clean["is_legal_delivery"].astype("int32")
    work = clean.assign(
        _runs_c=(clean["runs_batter"] + clean["extras_wides"] + clean["extras_noballs"]).astype("int32"),
        _is_legal=is_legal,
        _bpo=bpo_s,
        _dec_ov=np.where(is_legal > 0, 1.0 / bpo_s.astype("float64"), 0.0),
        _is_wkt=(clean["is_wicket"] & clean["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)).astype("int32"),
        _is_dot=(clean["is_legal_delivery"] & (clean["runs_total"] == 0)).astype("int32"),
        _is_bound=clean["runs_batter"].isin([4, 6]).astype("int32"),
    )

    agg = work.groupby(group_cols, sort=False).agg(
        matches_count=("match_id", "nunique"),
        innings_bowled=("innings_id", "nunique"),
        legal_balls=("_is_legal", "sum"),
        decimal_overs=("_dec_ov", "sum"),
        bpo_min=("_bpo", "min"),
        bpo_max=("_bpo", "max"),
        runs_conceded=("_runs_c", "sum"),
        wickets=("_is_wkt", "sum"),
        dot_balls=("_is_dot", "sum"),
        bounds_c=("_is_bound", "sum"),
    )

    ov_agg = work.groupby(group_cols + ["innings_id", "over_number"], sort=False).agg(
        ov_legal=("_is_legal", "sum"),
        ov_runs=("_runs_c", "sum"),
        ov_bpo=("_bpo", "first"),
    ).reset_index()
    maidens_s = (
        ov_agg[(ov_agg["ov_legal"] == ov_agg["ov_bpo"]) & (ov_agg["ov_runs"] == 0)]
        .groupby(group_cols, sort=False)
        .size()
    )

    inn_wkts = work.groupby(group_cols + ["innings_id"], sort=False)["_is_wkt"].sum().reset_index()
    five_w_s = inn_wkts[inn_wkts["_is_wkt"] >= 5].groupby(group_cols, sort=False).size()

    agg["maidens"] = maidens_s.reindex(agg.index, fill_value=0).astype("int64")
    agg["five_wicket_hauls"] = five_w_s.reindex(agg.index, fill_value=0).astype("int64")

    merged = agg.reset_index()
    out: dict[tuple[str, ...], dict[str, Any]] = {}
    fmt_idx = group_cols.index("canonical_format") if "canonical_format" in group_cols else -1

    for row in merged.itertuples(index=False):
        key = tuple(str(getattr(row, c)) for c in group_cols)
        fmt_s = str(getattr(row, "canonical_format")) if fmt_idx >= 0 else None
        fg_s = _infer_format_group(None, fmt_s)
        thresh = get_format_thresholds(fg_s)

        inn_w = int(row.innings_bowled)
        lb = int(row.legal_balls)
        dec_ov = float(row.decimal_overs)
        rc = int(row.runs_conceded)
        wkts = int(row.wickets)
        dots = int(row.dot_balls)
        bounds = int(row.bounds_c)
        is_low = (lb < thresh["bowling_legal_balls"]) or (inn_w < thresh["bowling_innings"])
        warn = (
            f"Low sample size (<{thresh['bowling_legal_balls']} legal balls or <{thresh['bowling_innings']} innings)"
            if is_low
            else None
        )
        out[key] = {
            "matches_count": int(row.matches_count),
            "innings_bowled": inn_w,
            "legal_balls": lb,
            "overs": _format_overs_mixed(lb, dec_ov, int(row.bpo_min), int(row.bpo_max)),
            "runs_conceded": rc,
            "wickets": wkts,
            "maidens": int(row.maidens),
            "five_wicket_hauls": int(row.five_wicket_hauls),
            "economy": _round_opt(rc, dec_ov),
            "bowling_average": _round_opt(rc, wkts),
            "bowling_strike_rate": _round_opt(lb, wkts),
            "dot_pct": _round_opt(dots, lb, 100.0),
            "boundary_conceded_pct": _round_opt(bounds, lb, 100.0),
            "is_low_sample": is_low,
            "sample_warning": warn,
            "data_status": "low_sample" if is_low else "available",
        }
    return out


# ---------------------------------------------------------------------------
# 1. PRESSURE DNA
# ---------------------------------------------------------------------------


class PressureSituationSplit(BaseModel):
    """Measured batting or bowling stats inside one explicitly defined pressure context."""

    situation_key: str
    label: str
    role: Literal["batting", "bowling"]
    rule_definition: str
    metric_kind: Literal["measured"] = "measured"
    is_retrospective_outcome: bool = False
    outcome_note: Optional[str] = None
    matches_count: int
    innings_count: int
    balls_or_legal_balls: int
    runs: int
    wickets_or_dismissals: int
    average: Optional[float] = None
    strike_rate_or_economy: Optional[float] = None
    overs: Optional[str] = None
    boundary_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class PressureClassificationTag(BaseModel):
    """Derived heuristic pressure classification strictly gated by minimum sample thresholds."""

    tag_key: str
    label: str
    role: Literal["batting", "bowling"]
    is_heuristic: bool = True
    metric_kind: Literal["derived"] = "derived"
    label_granted: bool
    confidence: Literal["high", "moderate", "insufficient_data"]
    rule_summary: str
    supporting_metrics: dict[str, Any]


class PressureDNAProfile(BaseModel):
    """Complete Pressure DNA across chasing, target-defense, high asking rates, close games, and finals."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    formats_included: list[str]
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    data_status: DataStatus
    batting_situations: list[PressureSituationSplit]
    bowling_situations: list[PressureSituationSplit]
    pressure_classifications: list[PressureClassificationTag]


def _make_pressure_split(
    key: str,
    label: str,
    role: Literal["batting", "bowling"],
    rule_def: str,
    stats: Optional[dict[str, Any]],
    retrospective: bool = False,
) -> PressureSituationSplit:
    note = (
        "Retrospective split grouped by final match outcome; not a pre-match predictive feature."
        if retrospective
        else None
    )
    if stats is None:
        return PressureSituationSplit(
            situation_key=key,
            label=label,
            role=role,
            rule_definition=rule_def,
            is_retrospective_outcome=retrospective,
            outcome_note=note,
            matches_count=0,
            innings_count=0,
            balls_or_legal_balls=0,
            runs=0,
            wickets_or_dismissals=0,
            overs="0.0" if role == "bowling" else None,
            is_low_sample=True,
            sample_warning="No deliveries recorded in this pressure context.",
            data_status="insufficient_data",
        )
    if role == "batting":
        return PressureSituationSplit(
            situation_key=key,
            label=label,
            role=role,
            rule_definition=rule_def,
            is_retrospective_outcome=retrospective,
            outcome_note=note,
            matches_count=stats["matches_count"],
            innings_count=stats["innings_batted"],
            balls_or_legal_balls=stats["balls_faced"],
            runs=stats["runs"],
            wickets_or_dismissals=stats["dismissals"],
            average=stats["average"],
            strike_rate_or_economy=stats["strike_rate"],
            boundary_pct=stats["boundary_pct"],
            dot_pct=stats["dot_pct"],
            is_low_sample=stats["is_low_sample"],
            sample_warning=stats["sample_warning"],
            data_status=stats["data_status"],
        )
    return PressureSituationSplit(
        situation_key=key,
        label=label,
        role=role,
        rule_definition=rule_def,
        is_retrospective_outcome=retrospective,
        outcome_note=note,
        matches_count=stats["matches_count"],
        innings_count=stats["innings_bowled"],
        balls_or_legal_balls=stats["legal_balls"],
        runs=stats["runs_conceded"],
        wickets_or_dismissals=stats["wickets"],
        average=stats["bowling_average"],
        strike_rate_or_economy=stats["economy"],
        overs=stats["overs"],
        boundary_pct=stats["boundary_conceded_pct"],
        dot_pct=stats["dot_pct"],
        is_low_sample=stats["is_low_sample"],
        sample_warning=stats["sample_warning"],
        data_status=stats["data_status"],
    )


def _close_match_mask(df: pd.DataFrame, format_group: str) -> pd.Series:
    if df.empty:
        return pd.Series(False, index=df.index)
    run_margin = _CLOSE_RUN_MARGINS.get(format_group, 15)
    is_tie = df["outcome_result"].fillna("") == "tie"
    close_runs = df["win_by_runs"].notna() & (df["win_by_runs"] <= run_margin) & (df["win_by_runs"] > 0)
    close_wkts = df["win_by_wickets"].notna() & (df["win_by_wickets"] <= 2) & (df["win_by_wickets"] > 0)
    return is_tie | close_runs | close_wkts


def _high_rrr_chase_mask(df: pd.DataFrame, format_group: str) -> tuple[pd.Series, str]:
    if df.empty:
        return pd.Series(False, index=df.index), "Target runs unavailable."
    has_target = df["target_runs"].notna()
    if format_group == "Test_FC":
        mask = (df["innings_number"] == 4) & has_target & (df["target_runs"] >= 200)
        return mask, "Test/FC 4th-innings chase with target >= 200 runs."

    rrr_thresh = 6.0 if format_group == "ODI_LA" else 9.0
    default_overs = 50.0 if format_group == "ODI_LA" else 20.0
    eff_ov = df["target_overs"].where(df["target_overs"].notna() & (df["target_overs"] > 0), default_overs)
    init_rrr = df["target_runs"].astype("float64") / eff_ov.astype("float64")
    mask = has_target & (init_rrr >= rrr_thresh)
    return mask, f"Chase innings with initial target asking rate >= {rrr_thresh:.1f} runs/over."


def build_pressure_dna_profile(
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
) -> tuple[PressureDNAProfile, int, bool]:
    """Compute Pressure DNA splits across chasing, defending, high target RRR, close games, and knockouts."""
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
    combined_role = pd.concat([ctx.bat_df, ctx.bowl_df], ignore_index=True) if (not ctx.bat_df.empty or not ctx.bowl_df.empty) else pd.DataFrame()
    eff_fmt, eff_fg, formats_included, eff_gender, eff_bpo, _ = _resolve_cohort_or_raise(
        combined_role, canonical_format, format_group, gender
    )

    tables = UNIVERSAL_TABLES if ctx.use_uni else PROCESSED_TABLES
    cache_key = (
        "pressure",
        str(tables["deliveries"]),
        player_id,
        ctx.prov_scope,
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
        with _SPLITS_CACHE_LOCK:
            cached = _SPLITS_CACHE.get(cache_key)
            if cached is not None:
                _SPLITS_CACHE.move_to_end(cache_key)
                return cached, 0, True

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id

    bat_df = ctx.bat_df
    bowl_df = ctx.bowl_df
    default_bpo = eff_bpo or (5 if eff_fmt == "Hundred" else 6)
    close_margin_txt = f"Tie, <= {_CLOSE_RUN_MARGINS.get(eff_fg, 15)} runs, or <= 2 wickets"

    bat_splits: list[PressureSituationSplit] = []
    bowl_splits: list[PressureSituationSplit] = []
    tags: list[PressureClassificationTag] = []

    if not bat_df.empty:
        bat_first_m = bat_df["target_runs"].isna() & (bat_df["innings_number"].isin([1, 2]) if eff_fg == "Test_FC" else (bat_df["innings_number"] == 1))
        chasing_m = bat_df["target_runs"].notna()
        succ_chase_m = chasing_m & (bat_df["winner_team_id"] == bat_df["batting_team_id"])
        unsucc_chase_m = chasing_m & bat_df["winner_team_id"].notna() & (bat_df["winner_team_id"] != bat_df["batting_team_id"])
        high_rrr_m, high_rrr_def = _high_rrr_chase_mask(bat_df, eff_fg)
        close_bat_m = _close_match_mask(bat_df, eff_fg)
        decisive_bat_m = (
            bat_df["innings_number"].isin([3, 4])
            if eff_fg == "Test_FC"
            else bat_df["stage"].fillna("").astype(str).str.contains(_KNOCKOUT_STAGE_RE)
        )
        fin_phase = "late_innings" if eff_fg == "Test_FC" else "death"
        fin_bat_m = bat_df["phase"] == fin_phase

        bat_specs = [
            ("batting_first", "Batting First / Setting Target", bat_first_m, "Innings with no chase target (setting total / 1st–2nd innings in Test/FC).", False),
            ("chasing", "Chasing Target", chasing_m, "Innings with a recorded `target_runs` chase target.", False),
            ("successful_chases", "Successful Chases", succ_chase_m, "Chase innings where batting team won the match.", True),
            ("unsuccessful_chases", "Unsuccessful Chases", unsucc_chase_m, "Chase innings where batting team did not win.", True),
            ("high_rrr_chases", "High Required Run-Rate Chases", high_rrr_m, high_rrr_def, False),
            ("close_matches", "Close Matches (Batting)", close_bat_m, f"Matches decided by {close_margin_txt}.", True),
            ("decisive_situations", "Later Innings / Knockouts (Batting)", decisive_bat_m, "3rd/4th innings in Test/FC, or Finals/Semi-Finals/Knockouts in limited overs.", False),
            ("final_phase", f"{'Late Innings' if eff_fg == 'Test_FC' else 'Death Overs'} (Batting)", fin_bat_m, f"Deliveries in phase `{fin_phase}`.", False),
        ]
        bat_stats_map: dict[str, Optional[dict[str, Any]]] = {}
        for key, label, mask, rule_def, retro in bat_specs:
            stats = _extract_batting_summary(bat_df[mask], player_id, ctx.use_uni, eff_fg, ctx.players_lookup)
            bat_stats_map[key] = stats
            bat_splits.append(_make_pressure_split(key, label, "batting", rule_def, stats, retro))

        # Gated derived batting pressure classification (never grant clutch without sufficient sample)
        ch = bat_stats_map.get("chasing")
        bf = bat_stats_map.get("batting_first")
        ch_inn = ch["innings_batted"] if ch else 0
        bf_inn = bf["innings_batted"] if bf else 0
        ch_avg = ch["average"] if ch else None
        bf_avg = bf["average"] if bf else None
        ch_sr = ch["strike_rate"] if ch else None
        bf_sr = bf["strike_rate"] if bf else None
        can_classify_chase = (
            ch is not None
            and bf is not None
            and not ch["is_low_sample"]
            and not bf["is_low_sample"]
            and ch_inn >= _PRESSURE_MIN_INNINGS
            and bf_inn >= _PRESSURE_MIN_INNINGS
            and ch_avg is not None
            and bf_avg is not None
        )
        chase_granted = bool(
            can_classify_chase
            and ch_avg >= bf_avg * 1.1
            and ((ch_sr or 0) >= (bf_sr or 0) * 0.95)
        )
        tags.append(
            PressureClassificationTag(
                tag_key="chase_specialist_batting",
                label="Chase Performer (Batting)",
                role="batting",
                label_granted=chase_granted,
                confidence=(
                    "insufficient_data"
                    if not can_classify_chase
                    else ("high" if min(ch_inn, bf_inn) >= 20 else "moderate")
                ),
                rule_summary=(
                    f"Requires >= {_PRESSURE_MIN_INNINGS} innings in both chasing and setting phases above format sample thresholds, "
                    "plus chasing average >= 1.10x setting average and chasing SR >= 0.95x setting SR."
                ),
                supporting_metrics={
                    "chasing_innings": ch_inn,
                    "chasing_avg": ch_avg,
                    "chasing_sr": ch_sr,
                    "setting_innings": bf_inn,
                    "setting_avg": bf_avg,
                    "setting_sr": bf_sr,
                },
            )
        )

    if not bowl_df.empty:
        bowl_first_m = bowl_df["target_runs"].isna() & (bowl_df["innings_number"].isin([1, 2]) if eff_fg == "Test_FC" else (bowl_df["innings_number"] == 1))
        defend_m = bowl_df["target_runs"].notna()
        def_win_m = defend_m & (bowl_df["winner_team_id"] == bowl_df["bowling_team_id"])
        def_loss_m = defend_m & bowl_df["winner_team_id"].notna() & (bowl_df["winner_team_id"] != bowl_df["bowling_team_id"])
        close_bowl_m = _close_match_mask(bowl_df, eff_fg)
        decisive_bowl_m = (
            bowl_df["innings_number"].isin([3, 4])
            if eff_fg == "Test_FC"
            else bowl_df["stage"].fillna("").astype(str).str.contains(_KNOCKOUT_STAGE_RE)
        )
        fin_phase = "late_innings" if eff_fg == "Test_FC" else "death"
        fin_bowl_m = bowl_df["phase"] == fin_phase

        bowl_specs = [
            ("bowling_first", "Bowling First (Pre-Target)", bowl_first_m, "Innings bowling first before a chase target is set.", False),
            ("defending_target", "Defending Target", defend_m, "Innings defending a recorded `target_runs`.", False),
            ("targets_defended", "Successfully Defended Targets", def_win_m, "Target defense innings won by the bowling team.", True),
            ("targets_not_defended", "Unsuccessful Target Defenses", def_loss_m, "Target defense innings lost or unresolved against target.", True),
            ("close_matches", "Close Matches (Bowling)", close_bowl_m, f"Matches decided by {close_margin_txt}.", True),
            ("decisive_situations", "Later Innings / Knockouts (Bowling)", decisive_bowl_m, "3rd/4th innings in Test/FC, or Finals/Semi-Finals/Knockouts in limited overs.", False),
            ("final_phase", f"{'Late Innings' if eff_fg == 'Test_FC' else 'Death Overs'} (Bowling)", fin_bowl_m, f"Deliveries bowled in phase `{fin_phase}`.", False),
        ]
        bowl_stats_map: dict[str, Optional[dict[str, Any]]] = {}
        for key, label, mask, rule_def, retro in bowl_specs:
            stats = _extract_bowling_summary(
                bowl_df[mask], player_id, ctx.use_uni, eff_fg, default_bpo, ctx.players_lookup
            )
            bowl_stats_map[key] = stats
            bowl_splits.append(_make_pressure_split(key, label, "bowling", rule_def, stats, retro))

        df_stat = bowl_stats_map.get("defending_target")
        death_stat = bowl_stats_map.get("final_phase")
        d_inns = df_stat["innings_bowled"] if df_stat else 0
        f_inns = death_stat["innings_bowled"] if death_stat else 0
        can_classify_def = (
            df_stat is not None
            and death_stat is not None
            and not df_stat["is_low_sample"]
            and not death_stat["is_low_sample"]
            and d_inns >= _PRESSURE_MIN_INNINGS
            and f_inns >= _PRESSURE_MIN_INNINGS
        )
        econ_gate = 6.5 if eff_fg == "ODI_LA" else (3.5 if eff_fg == "Test_FC" else 9.0)
        death_econ = death_stat["economy"] if death_stat else None
        def_granted = bool(can_classify_def and death_econ is not None and death_econ <= econ_gate)
        tags.append(
            PressureClassificationTag(
                tag_key="death_defense_specialist_bowling",
                label=f"{'Late-Innings' if eff_fg == 'Test_FC' else 'Death-Overs'} Defense Bowler",
                role="bowling",
                label_granted=def_granted,
                confidence=(
                    "insufficient_data"
                    if not can_classify_def
                    else ("high" if min(d_inns, f_inns) >= 18 else "moderate")
                ),
                rule_summary=(
                    f"Requires >= {_PRESSURE_MIN_INNINGS} defending and final-phase innings above format thresholds, "
                    f"with final-phase economy <= {econ_gate:.1f}."
                ),
                supporting_metrics={
                    "defending_innings": d_inns,
                    "defending_economy": df_stat["economy"] if df_stat else None,
                    "final_phase_innings": f_inns,
                    "final_phase_economy": death_econ,
                    "final_phase_wickets": death_stat["wickets"] if death_stat else 0,
                },
            )
        )

    overall_status: DataStatus = "available" if (bat_splits or bowl_splits) else "insufficient_data"
    profile = PressureDNAProfile(
        player_id=player_id,
        name=player_name,
        unique_name=player_uniq,
        scope=ctx.prov_scope,
        canonical_format=eff_fmt,
        format_group=eff_fg,
        formats_included=formats_included,
        gender=eff_gender,
        balls_per_over=eff_bpo,
        data_status=overall_status,
        batting_situations=bat_splits,
        bowling_situations=bowl_splits,
        pressure_classifications=tags,
    )

    if use_cache:
        with _SPLITS_CACHE_LOCK:
            _SPLITS_CACHE[cache_key] = profile
            _SPLITS_CACHE.move_to_end(cache_key)
            while len(_SPLITS_CACHE) > _SPLITS_CACHE_MAX_SIZE:
                _SPLITS_CACHE.popitem(last=False)

    return profile, ctx.scans_executed, ctx.cache_hit


# ---------------------------------------------------------------------------
# 2. OPPOSITION DNA
# ---------------------------------------------------------------------------


class OppositionBattingItem(BaseModel):
    """Player batting record against a single canonical opponent within one cricket format."""

    opponent_team_id: str
    opponent_team_name: str
    opponent_team_type: Optional[str] = None
    canonical_format: str
    gender: Optional[str] = None
    matches_count: int
    innings_batted: int
    runs: int
    balls_faced: int
    dismissals: int
    not_outs: int
    highest_score: int
    fifties: int
    hundreds: int
    average: Optional[float] = None
    strike_rate: Optional[float] = None
    boundary_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    consistency_median_runs: Optional[float] = None
    consistency_std_dev_runs: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class OppositionBowlingItem(BaseModel):
    """Player bowling record against a single canonical opponent within one cricket format."""

    opponent_team_id: str
    opponent_team_name: str
    opponent_team_type: Optional[str] = None
    canonical_format: str
    gender: Optional[str] = None
    matches_count: int
    innings_bowled: int
    legal_balls: int
    overs: str
    runs_conceded: int
    wickets: int
    maidens: int
    five_wicket_hauls: int
    economy: Optional[float] = None
    bowling_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    dot_pct: Optional[float] = None
    boundary_conceded_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class OppositionDNAProfile(BaseModel):
    """Format-wise player batting & bowling breakdowns by canonical opponent team."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    gender: Optional[str] = None
    formats_included: list[str]
    data_status: DataStatus
    batting_by_opponent: list[OppositionBattingItem]
    bowling_by_opponent: list[OppositionBowlingItem]


def build_opposition_dna_profile(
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
) -> tuple[OppositionDNAProfile, int, bool]:
    """Compute format-wise batting and bowling splits grouped strictly by canonical `team_id`."""
    ctx = load_player_dna_context(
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
    eff_gender = _check_gender_isolation([ctx.bat_df, ctx.bowl_df], gender)

    tables = UNIVERSAL_TABLES if ctx.use_uni else PROCESSED_TABLES
    cache_key = (
        "opposition",
        str(tables["deliveries"]),
        player_id,
        ctx.prov_scope,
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
        with _SPLITS_CACHE_LOCK:
            cached = _SPLITS_CACHE.get(cache_key)
            if cached is not None:
                _SPLITS_CACHE.move_to_end(cache_key)
                return cached, 0, True

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id

    teams_df = load_teams_lookup(universal=ctx.use_uni)
    team_name_map = dict(zip(teams_df["team_id"], teams_df["canonical_team_name"]))
    team_type_map = (
        dict(zip(teams_df["team_id"], teams_df["team_type"]))
        if "team_type" in teams_df.columns
        else {}
    )

    bat_items: list[OppositionBattingItem] = []
    if not ctx.bat_df.empty and "bowling_team_id" in ctx.bat_df.columns:
        bat_grouped = _grouped_batting_stats(ctx.bat_df, ["bowling_team_id", "canonical_format"], player_id)
        for (opp_s, fmt_s), stats in bat_grouped.items():
            bat_items.append(
                OppositionBattingItem(
                    opponent_team_id=opp_s,
                    opponent_team_name=str(team_name_map.get(opp_s, opp_s)),
                    opponent_team_type=team_type_map.get(opp_s),
                    canonical_format=fmt_s,
                    gender=eff_gender,
                    **{k: stats[k] for k in (
                        "matches_count", "innings_batted", "runs", "balls_faced",
                        "dismissals", "not_outs", "highest_score", "fifties", "hundreds",
                        "average", "strike_rate", "boundary_pct", "dot_pct",
                        "consistency_median_runs", "consistency_std_dev_runs",
                        "is_low_sample", "sample_warning", "data_status",
                    )},
                )
            )
    bat_items.sort(key=lambda x: (-x.runs, x.canonical_format, x.opponent_team_id))

    bowl_items: list[OppositionBowlingItem] = []
    if not ctx.bowl_df.empty and "batting_team_id" in ctx.bowl_df.columns:
        bowl_grouped = _grouped_bowling_stats(ctx.bowl_df, ["batting_team_id", "canonical_format"])
        for (opp_s, fmt_s), stats in bowl_grouped.items():
            bowl_items.append(
                OppositionBowlingItem(
                    opponent_team_id=opp_s,
                    opponent_team_name=str(team_name_map.get(opp_s, opp_s)),
                    opponent_team_type=team_type_map.get(opp_s),
                    canonical_format=fmt_s,
                    gender=eff_gender,
                    **{k: stats[k] for k in (
                        "matches_count", "innings_bowled", "legal_balls", "overs",
                        "runs_conceded", "wickets", "maidens", "five_wicket_hauls",
                        "economy", "bowling_average", "bowling_strike_rate",
                        "dot_pct", "boundary_conceded_pct",
                        "is_low_sample", "sample_warning", "data_status",
                    )},
                )
            )
    bowl_items.sort(key=lambda x: (-x.wickets, x.economy if x.economy is not None else 999.0, x.opponent_team_id))

    formats_included = sorted({x.canonical_format for x in bat_items} | {x.canonical_format for x in bowl_items})
    profile = OppositionDNAProfile(
        player_id=player_id,
        name=player_name,
        unique_name=player_uniq,
        scope=ctx.prov_scope,
        canonical_format=canonical_format or (formats_included[0] if len(formats_included) == 1 else None),
        gender=eff_gender,
        formats_included=formats_included,
        data_status="available" if (bat_items or bowl_items) else "insufficient_data",
        batting_by_opponent=bat_items,
        bowling_by_opponent=bowl_items,
    )

    if use_cache:
        with _SPLITS_CACHE_LOCK:
            _SPLITS_CACHE[cache_key] = profile
            _SPLITS_CACHE.move_to_end(cache_key)
            while len(_SPLITS_CACHE) > _SPLITS_CACHE_MAX_SIZE:
                _SPLITS_CACHE.popitem(last=False)

    return profile, ctx.scans_executed, ctx.cache_hit


# ---------------------------------------------------------------------------
# 3. VENUE DNA
# ---------------------------------------------------------------------------


class VenueBattingItem(BaseModel):
    """Player batting performance at a single canonical ground within one cricket format."""

    venue_id: str
    canonical_venue_name: str
    unique_venue_name: str
    is_ipl_venue: Optional[bool] = None
    canonical_format: str
    gender: Optional[str] = None
    matches_count: int
    innings_batted: int
    runs: int
    balls_faced: int
    dismissals: int
    not_outs: int
    highest_score: int
    average: Optional[float] = None
    strike_rate: Optional[float] = None
    boundary_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    consistency_median_runs: Optional[float] = None
    consistency_std_dev_runs: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class VenueBowlingItem(BaseModel):
    """Player bowling performance at a single canonical ground within one cricket format."""

    venue_id: str
    canonical_venue_name: str
    unique_venue_name: str
    is_ipl_venue: Optional[bool] = None
    canonical_format: str
    gender: Optional[str] = None
    matches_count: int
    innings_bowled: int
    legal_balls: int
    overs: str
    runs_conceded: int
    wickets: int
    maidens: int
    economy: Optional[float] = None
    bowling_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    dot_pct: Optional[float] = None
    boundary_conceded_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None
    data_status: DataStatus


class VenueDNAProfile(BaseModel):
    """Format-wise player batting & bowling breakdowns by canonical venue."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    gender: Optional[str] = None
    formats_included: list[str]
    data_status: DataStatus
    batting_by_venue: list[VenueBattingItem]
    bowling_by_venue: list[VenueBowlingItem]


def build_venue_dna_profile(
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
) -> tuple[VenueDNAProfile, int, bool]:
    """Compute format-wise batting and bowling splits grouped strictly by canonical `venue_id`."""
    ctx = load_player_dna_context(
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
    eff_gender = _check_gender_isolation([ctx.bat_df, ctx.bowl_df], gender)

    tables = UNIVERSAL_TABLES if ctx.use_uni else PROCESSED_TABLES
    cache_key = (
        "venues",
        str(tables["deliveries"]),
        player_id,
        ctx.prov_scope,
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
        with _SPLITS_CACHE_LOCK:
            cached = _SPLITS_CACHE.get(cache_key)
            if cached is not None:
                _SPLITS_CACHE.move_to_end(cache_key)
                return cached, 0, True

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id

    venues_df = load_venues_lookup(universal=ctx.use_uni)
    v_name_map = dict(zip(venues_df["venue_id"], venues_df["canonical_venue_name"]))
    v_uniq_map = dict(zip(venues_df["venue_id"], venues_df["unique_name"]))
    v_ipl_map = dict(zip(venues_df["venue_id"], venues_df["is_ipl_venue"]))

    bat_items: list[VenueBattingItem] = []
    if not ctx.bat_df.empty and "venue_id" in ctx.bat_df.columns:
        bat_grouped = _grouped_batting_stats(ctx.bat_df, ["venue_id", "canonical_format"], player_id)
        for (vid_s, fmt_s), stats in bat_grouped.items():
            bat_items.append(
                VenueBattingItem(
                    venue_id=vid_s,
                    canonical_venue_name=str(v_name_map.get(vid_s, vid_s)),
                    unique_venue_name=str(v_uniq_map.get(vid_s, vid_s)),
                    is_ipl_venue=bool(v_ipl_map[vid_s]) if vid_s in v_ipl_map else None,
                    canonical_format=fmt_s,
                    gender=eff_gender,
                    **{k: stats[k] for k in (
                        "matches_count", "innings_batted", "runs", "balls_faced",
                        "dismissals", "not_outs", "highest_score", "average", "strike_rate",
                        "boundary_pct", "dot_pct", "consistency_median_runs",
                        "consistency_std_dev_runs", "is_low_sample", "sample_warning", "data_status",
                    )},
                )
            )
    bat_items.sort(key=lambda x: (-x.runs, x.canonical_format, x.venue_id))

    bowl_items: list[VenueBowlingItem] = []
    if not ctx.bowl_df.empty and "venue_id" in ctx.bowl_df.columns:
        bowl_grouped = _grouped_bowling_stats(ctx.bowl_df, ["venue_id", "canonical_format"])
        for (vid_s, fmt_s), stats in bowl_grouped.items():
            bowl_items.append(
                VenueBowlingItem(
                    venue_id=vid_s,
                    canonical_venue_name=str(v_name_map.get(vid_s, vid_s)),
                    unique_venue_name=str(v_uniq_map.get(vid_s, vid_s)),
                    is_ipl_venue=bool(v_ipl_map[vid_s]) if vid_s in v_ipl_map else None,
                    canonical_format=fmt_s,
                    gender=eff_gender,
                    **{k: stats[k] for k in (
                        "matches_count", "innings_bowled", "legal_balls", "overs",
                        "runs_conceded", "wickets", "maidens", "economy",
                        "bowling_average", "bowling_strike_rate", "dot_pct",
                        "boundary_conceded_pct", "is_low_sample", "sample_warning", "data_status",
                    )},
                )
            )
    bowl_items.sort(key=lambda x: (-x.wickets, x.economy if x.economy is not None else 999.0, x.venue_id))

    formats_included = sorted({x.canonical_format for x in bat_items} | {x.canonical_format for x in bowl_items})
    profile = VenueDNAProfile(
        player_id=player_id,
        name=player_name,
        unique_name=player_uniq,
        scope=ctx.prov_scope,
        canonical_format=canonical_format or (formats_included[0] if len(formats_included) == 1 else None),
        gender=eff_gender,
        formats_included=formats_included,
        data_status="available" if (bat_items or bowl_items) else "insufficient_data",
        batting_by_venue=bat_items,
        bowling_by_venue=bowl_items,
    )

    if use_cache:
        with _SPLITS_CACHE_LOCK:
            _SPLITS_CACHE[cache_key] = profile
            _SPLITS_CACHE.move_to_end(cache_key)
            while len(_SPLITS_CACHE) > _SPLITS_CACHE_MAX_SIZE:
                _SPLITS_CACHE.popitem(last=False)

    return profile, ctx.scans_executed, ctx.cache_hit


# ---------------------------------------------------------------------------
# 4. CAREER EVOLUTION
# ---------------------------------------------------------------------------


class EvolutionPointItem(BaseModel):
    """Single chronological year or season snapshot within one cricket format."""

    period: str
    period_type: Literal["year", "season"]
    canonical_format: str
    matches_count: int
    innings_batted: int = 0
    runs: int = 0
    balls_faced: int = 0
    batting_average: Optional[float] = None
    strike_rate: Optional[float] = None
    boundary_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    consistency_median_runs: Optional[float] = None
    consistency_std_dev_runs: Optional[float] = None
    fifties: int = 0
    hundreds: int = 0
    innings_bowled: int = 0
    legal_balls: int = 0
    overs: Optional[str] = None
    runs_conceded: int = 0
    wickets: int = 0
    bowling_economy: Optional[float] = None
    bowling_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    bowling_dot_pct: Optional[float] = None
    is_low_sample: bool
    data_status: DataStatus


class RecentVsCareerDelta(BaseModel):
    """Comparison of latest chronological year vs full career baseline inside one format."""

    canonical_format: str
    recent_period: str
    recent_innings_batted: int
    career_innings_batted: int
    recent_batting_avg: Optional[float] = None
    career_batting_avg: Optional[float] = None
    recent_strike_rate: Optional[float] = None
    career_strike_rate: Optional[float] = None
    recent_innings_bowled: int
    career_innings_bowled: int
    recent_bowling_economy: Optional[float] = None
    career_bowling_economy: Optional[float] = None
    recent_bowling_sr: Optional[float] = None
    career_bowling_sr: Optional[float] = None
    data_status: DataStatus


class CareerEvolutionProfile(BaseModel):
    """Chronological year-wise and season-wise format-isolated career progression."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    gender: Optional[str] = None
    formats_included: list[str]
    data_status: DataStatus
    yearly_progression: list[EvolutionPointItem]
    season_progression: list[EvolutionPointItem]
    recent_vs_career: list[RecentVsCareerDelta]


def _build_evolution_series(
    bat_df: pd.DataFrame,
    bowl_df: pd.DataFrame,
    period_col: str,
    period_type: Literal["year", "season"],
    player_id: str,
    use_uni: bool,
    players_lookup: pd.DataFrame,
) -> list[EvolutionPointItem]:
    bat_grouped = _grouped_batting_stats(bat_df, ["canonical_format", period_col], player_id) if not bat_df.empty else {}
    bowl_grouped = _grouped_bowling_stats(bowl_df, ["canonical_format", period_col]) if not bowl_df.empty else {}

    mids_map: dict[tuple[str, str], set[str]] = {}
    if not bat_df.empty:
        for (fmt_s, per_s), grp in bat_df.groupby(["canonical_format", period_col], sort=False):
            mids_map.setdefault((str(fmt_s), str(per_s)), set()).update(grp["match_id"].astype(str).tolist())
    if not bowl_df.empty:
        for (fmt_s, per_s), grp in bowl_df.groupby(["canonical_format", period_col], sort=False):
            mids_map.setdefault((str(fmt_s), str(per_s)), set()).update(grp["match_id"].astype(str).tolist())

    keys = sorted(set(bat_grouped.keys()) | set(bowl_grouped.keys()), key=lambda kv: (kv[0], kv[1]))
    items: list[EvolutionPointItem] = []
    for key in keys:
        fmt_s, per_s = key
        bat_s = bat_grouped.get(key)
        bowl_s = bowl_grouped.get(key)
        if bat_s is None and bowl_s is None:
            continue

        m_cnt = len(mids_map.get(key, set())) or max(
            bat_s["matches_count"] if bat_s else 0,
            bowl_s["matches_count"] if bowl_s else 0,
        )
        is_low = (bat_s["is_low_sample"] if bat_s else True) and (bowl_s["is_low_sample"] if bowl_s else True)
        status: DataStatus = "low_sample" if is_low else "available"
        items.append(
            EvolutionPointItem(
                period=per_s,
                period_type=period_type,
                canonical_format=fmt_s,
                matches_count=m_cnt,
                innings_batted=bat_s["innings_batted"] if bat_s else 0,
                runs=bat_s["runs"] if bat_s else 0,
                balls_faced=bat_s["balls_faced"] if bat_s else 0,
                batting_average=bat_s["average"] if bat_s else None,
                strike_rate=bat_s["strike_rate"] if bat_s else None,
                boundary_pct=bat_s["boundary_pct"] if bat_s else None,
                dot_pct=bat_s["dot_pct"] if bat_s else None,
                consistency_median_runs=bat_s["consistency_median_runs"] if bat_s else None,
                consistency_std_dev_runs=bat_s["consistency_std_dev_runs"] if bat_s else None,
                fifties=bat_s["fifties"] if bat_s else 0,
                hundreds=bat_s["hundreds"] if bat_s else 0,
                innings_bowled=bowl_s["innings_bowled"] if bowl_s else 0,
                legal_balls=bowl_s["legal_balls"] if bowl_s else 0,
                overs=bowl_s["overs"] if bowl_s else None,
                runs_conceded=bowl_s["runs_conceded"] if bowl_s else 0,
                wickets=bowl_s["wickets"] if bowl_s else 0,
                bowling_economy=bowl_s["economy"] if bowl_s else None,
                bowling_average=bowl_s["bowling_average"] if bowl_s else None,
                bowling_strike_rate=bowl_s["bowling_strike_rate"] if bowl_s else None,
                bowling_dot_pct=bowl_s["dot_pct"] if bowl_s else None,
                is_low_sample=is_low,
                data_status=status,
            )
        )
    return items


def build_career_evolution_profile(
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
) -> tuple[CareerEvolutionProfile, int, bool]:
    """Build year-wise, season-wise, and recent-vs-career evolution per format."""
    ctx = load_player_dna_context(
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
    eff_gender = _check_gender_isolation([ctx.bat_df, ctx.bowl_df], gender)

    tables = UNIVERSAL_TABLES if ctx.use_uni else PROCESSED_TABLES
    cache_key = (
        "evolution",
        str(tables["deliveries"]),
        player_id,
        ctx.prov_scope,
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
        with _SPLITS_CACHE_LOCK:
            cached = _SPLITS_CACHE.get(cache_key)
            if cached is not None:
                _SPLITS_CACHE.move_to_end(cache_key)
                return cached, 0, True

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id

    bat_df = ctx.bat_df.assign(
        calendar_year=ctx.bat_df["match_date"].astype(str).str.slice(0, 4)
    ) if not ctx.bat_df.empty else ctx.bat_df
    bowl_df = ctx.bowl_df.assign(
        calendar_year=ctx.bowl_df["match_date"].astype(str).str.slice(0, 4)
    ) if not ctx.bowl_df.empty else ctx.bowl_df

    yearly = _build_evolution_series(
        bat_df, bowl_df, "calendar_year", "year", player_id, ctx.use_uni, ctx.players_lookup
    )
    seasonal = _build_evolution_series(
        bat_df, bowl_df, "season", "season", player_id, ctx.use_uni, ctx.players_lookup
    )

    formats_included = sorted({p.canonical_format for p in yearly})
    recent_deltas: list[RecentVsCareerDelta] = []
    for fmt_s in formats_included:
        fmt_years = [p for p in yearly if p.canonical_format == fmt_s]
        if not fmt_years:
            continue
        latest = fmt_years[-1]
        fg_s = _infer_format_group(None, fmt_s)
        bpo = 5 if fmt_s == "Hundred" else 6

        b_fmt = bat_df[bat_df["canonical_format"] == fmt_s] if not bat_df.empty else pd.DataFrame()
        w_fmt = bowl_df[bowl_df["canonical_format"] == fmt_s] if not bowl_df.empty else pd.DataFrame()
        car_b = _extract_batting_summary(b_fmt, player_id, ctx.use_uni, fg_s, ctx.players_lookup)
        car_w = _extract_bowling_summary(w_fmt, player_id, ctx.use_uni, fg_s, bpo, ctx.players_lookup)

        recent_status: DataStatus = (
            "low_sample"
            if (latest.is_low_sample or ((car_b is None or car_b["is_low_sample"]) and (car_w is None or car_w["is_low_sample"])))
            else "available"
        )
        recent_deltas.append(
            RecentVsCareerDelta(
                canonical_format=fmt_s,
                recent_period=latest.period,
                recent_innings_batted=latest.innings_batted,
                career_innings_batted=car_b["innings_batted"] if car_b else 0,
                recent_batting_avg=latest.batting_average,
                career_batting_avg=car_b["average"] if car_b else None,
                recent_strike_rate=latest.strike_rate,
                career_strike_rate=car_b["strike_rate"] if car_b else None,
                recent_innings_bowled=latest.innings_bowled,
                career_innings_bowled=car_w["innings_bowled"] if car_w else 0,
                recent_bowling_economy=latest.bowling_economy,
                career_bowling_economy=car_w["economy"] if car_w else None,
                recent_bowling_sr=latest.bowling_strike_rate,
                career_bowling_sr=car_w["bowling_strike_rate"] if car_w else None,
                data_status=recent_status,
            )
        )

    profile = CareerEvolutionProfile(
        player_id=player_id,
        name=player_name,
        unique_name=player_uniq,
        scope=ctx.prov_scope,
        canonical_format=canonical_format or (formats_included[0] if len(formats_included) == 1 else None),
        gender=eff_gender,
        formats_included=formats_included,
        data_status="available" if yearly else "insufficient_data",
        yearly_progression=yearly,
        season_progression=seasonal,
        recent_vs_career=recent_deltas,
    )

    if use_cache:
        with _SPLITS_CACHE_LOCK:
            _SPLITS_CACHE[cache_key] = profile
            _SPLITS_CACHE.move_to_end(cache_key)
            while len(_SPLITS_CACHE) > _SPLITS_CACHE_MAX_SIZE:
                _SPLITS_CACHE.popitem(last=False)

    return profile, ctx.scans_executed, ctx.cache_hit
