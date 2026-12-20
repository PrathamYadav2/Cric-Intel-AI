"""Vectorized format-aware bowling and phase-wise bowling analytics."""

import math
from typing import Iterable, Optional
import numpy as np
import pandas as pd

from src.analytics.batting import _infer_format_group
from src.analytics.data_loader import (
    is_universal_scope,
    load_deliveries,
    load_innings,
    load_match_balls_per_over,
    load_players_lookup,
)
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    apply_sample_warning,
    format_overs_count,
    get_format_thresholds,
    safe_pct,
    safe_ratio,
)

BOWLING_COLUMNS: list[str] = [
    "match_id",
    "innings_id",
    "over_number",
    "phase",
    "bowler_id",
    "runs_batter",
    "runs_total",
    "extras_wides",
    "extras_noballs",
    "is_legal_delivery",
    "is_wicket",
    "wicket_kind",
]


def _format_overs(legal_balls: int, balls_per_over: int = 6) -> str:
    """Format legal ball count into standard cricket overs notation."""
    return format_overs_count(legal_balls, balls_per_over)


def _format_overs_mixed(
    legal_balls: int,
    decimal_overs: float,
    bpo_min: int,
    bpo_max: int,
) -> str:
    """Format overs cleanly when pure (5- or 6-ball) or mixed (Hundred + 6-ball cricket)."""
    if bpo_min == bpo_max:
        return _format_overs(legal_balls, bpo_min)
    whole = int(math.floor(decimal_overs + 1e-9))
    rem = int(round((decimal_overs - whole) * 6.0))
    if rem >= 6:
        whole += 1
        rem = 0
    return f"{whole}.{rem}"


def _resolve_delivery_bpo(
    df: pd.DataFrame,
    universal: bool,
    fallback_bpo: int,
) -> pd.Series:
    """Resolve per-delivery `balls_per_over` (5 for Hundred, 6 otherwise)."""
    default_bpo = fallback_bpo if fallback_bpo > 0 else 6
    if "balls_per_over" in df.columns:
        return df["balls_per_over"].fillna(default_bpo).astype("int64")
    if "match_id" in df.columns and not df.empty:
        mids = df["match_id"].dropna().astype(str).unique().tolist()
        if mids:
            bpo_map = load_match_balls_per_over(mids, universal=universal)
            if bpo_map:
                return df["match_id"].map(bpo_map).fillna(default_bpo).astype("int64")
    return pd.Series(default_bpo, index=df.index, dtype="int64")


def _aggregate_bowling(
    df: pd.DataFrame,
    group_by_phase: bool,
    universal: bool = False,
    threshold_group: Optional[str] = None,
    balls_per_over: int = 6,
    players_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Compute vectorized bowling metrics from a column-pruned deliveries DataFrame."""
    if df.empty:
        return pd.DataFrame()

    bpo_series = _resolve_delivery_bpo(df, universal=universal, fallback_bpo=balls_per_over)
    key_cols = ["bowler_id", "phase"] if group_by_phase else ["bowler_id"]
    is_legal_arr = df["is_legal_delivery"].astype("int32")
    work = df.assign(
        bowler_runs_conceded=(
            df["runs_batter"] + df["extras_wides"] + df["extras_noballs"]
        ).astype("int32"),
        is_legal=is_legal_arr,
        _bpo=bpo_series,
        _legal_over_frac=np.where(is_legal_arr > 0, 1.0 / bpo_series.astype("float64"), 0.0),
        is_bowler_wicket=(
            df["is_wicket"] & df["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)
        ).astype("int32"),
        is_dot_legal=(df["is_legal_delivery"] & (df["runs_total"] == 0)).astype("int32"),
        has_wide=(df["extras_wides"] > 0).astype("int32"),
        has_noball=(df["extras_noballs"] > 0).astype("int32"),
    )

    agg = work.groupby(key_cols, sort=False).agg(
        innings_bowled=("innings_id", "nunique"),
        deliveries_bowled=("innings_id", "count"),
        legal_balls=("is_legal", "sum"),
        decimal_overs=("_legal_over_frac", "sum"),
        bpo_min=("_bpo", "min"),
        bpo_max=("_bpo", "max"),
        runs_conceded=("bowler_runs_conceded", "sum"),
        wickets=("is_bowler_wicket", "sum"),
        dot_balls=("is_dot_legal", "sum"),
        wides=("has_wide", "sum"),
        noballs=("has_noball", "sum"),
    )

    result = agg.reset_index().rename(columns={"bowler_id": "player_id"})

    if not group_by_phase:
        # Maidens & five-wicket hauls when over_number is available (supports 5-ball & 6-ball overs)
        if "over_number" in work.columns:
            over_agg = work.groupby(["bowler_id", "innings_id", "over_number"], sort=False).agg(
                ov_legal=("is_legal", "sum"),
                ov_runs=("bowler_runs_conceded", "sum"),
                ov_bpo=("_bpo", "first"),
            )
            maidens = (
                over_agg[(over_agg["ov_legal"] == over_agg["ov_bpo"]) & (over_agg["ov_runs"] == 0)]
                .groupby("bowler_id")
                .size()
            )
            result["maidens"] = result["player_id"].map(maidens).fillna(0).astype("int64")

        inn_wkts = (
            work.groupby(["bowler_id", "innings_id"], sort=False)["is_bowler_wicket"]
            .sum()
            .reset_index()
        )
        five_w = (
            inn_wkts[inn_wkts["is_bowler_wicket"] >= 5]
            .groupby("bowler_id")
            .size()
        )
        result["five_wicket_hauls"] = result["player_id"].map(five_w).fillna(0).astype("int64")

    result["overs"] = [
        _format_overs_mixed(int(lb), float(dec), int(bmin), int(bmax))
        for lb, dec, bmin, bmax in zip(
            result["legal_balls"],
            result["decimal_overs"],
            result["bpo_min"],
            result["bpo_max"],
        )
    ]
    result["economy"] = safe_ratio(result["runs_conceded"], result["decimal_overs"])
    result["bowling_average"] = safe_ratio(result["runs_conceded"], result["wickets"])
    result["bowling_strike_rate"] = safe_ratio(result["legal_balls"], result["wickets"])
    result["dot_pct"] = safe_pct(result["dot_balls"], result["legal_balls"])
    result = result.drop(columns=["decimal_overs", "bpo_min", "bpo_max"])

    players = (
        players_df[["player_id", "name", "unique_name"]]
        if players_df is not None
        else load_players_lookup(universal=universal)[["player_id", "name", "unique_name"]]
    )
    result = result.merge(players, on="player_id", how="left")

    thresholds = get_format_thresholds(threshold_group)
    if group_by_phase:
        min_ph_balls = thresholds["phase_bowling_legal_balls"]
        low_mask = result["legal_balls"] < min_ph_balls
        msg = f"Low sample size (<{min_ph_balls} legal balls in phase)"
    else:
        min_balls = thresholds["bowling_legal_balls"]
        min_inn = thresholds["bowling_innings"]
        low_mask = (result["legal_balls"] < min_balls) | (result["innings_bowled"] < min_inn)
        msg = f"Low sample size (<{min_balls} legal balls or <{min_inn} innings)"

    result = apply_sample_warning(result, low_mask, msg)
    return result.sort_values(["wickets", "economy"], ascending=[False, True]).reset_index(drop=True)


def _filter_bowling_opponent(
    df: pd.DataFrame,
    opponent_team_id: Optional[str],
    include_super_over: bool,
    universal: bool,
) -> pd.DataFrame:
    """Restrict bowling deliveries to innings where `opponent_team_id` was the batting team."""
    if opponent_team_id is None or df.empty:
        return df
    if "batting_team_id" in df.columns:
        return df[df["batting_team_id"] == opponent_team_id]
    inn = load_innings(
        columns=["innings_id", "batting_team_id"],
        match_ids=set(df["match_id"].dropna().astype(str).unique()),
        include_super_over=include_super_over,
        universal=universal,
    )
    opp_inns = set(inn.loc[inn["batting_team_id"] == opponent_team_id, "innings_id"])
    return df[df["innings_id"].isin(opp_inns)]


def compute_bowling_stats(
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
    player_id: Optional[str] = None,
    deliveries_df: Optional[pd.DataFrame] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    opponent_team_id: Optional[str] = None,
    players_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Compute bowling statistics across filtered IPL or universal deliveries."""
    universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df = (
        deliveries_df
        if deliveries_df is not None
        else load_deliveries(
            BOWLING_COLUMNS,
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
            bowler_id=player_id if universal else None,
            opponent_team_id=opponent_team_id,
        )
    )
    if player_id is not None and not df.empty:
        df = df[df["bowler_id"] == player_id]
    df = _filter_bowling_opponent(df, opponent_team_id, include_super_over, universal)
    bpo = 5 if canonical_format == "Hundred" else 6
    out = _aggregate_bowling(
        df,
        group_by_phase=False,
        universal=universal,
        threshold_group=_infer_format_group(format_group, canonical_format),
        balls_per_over=bpo,
        players_df=players_df,
    )
    if player_id is not None and not out.empty:
        out = out[out["player_id"] == player_id].reset_index(drop=True)
    return out


def compute_bowling_phase_stats(
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    include_super_over: bool = False,
    player_id: Optional[str] = None,
    deliveries_df: Optional[pd.DataFrame] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    opponent_team_id: Optional[str] = None,
    players_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Compute bowling statistics broken down by delivery phase."""
    universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df = (
        deliveries_df
        if deliveries_df is not None
        else load_deliveries(
            BOWLING_COLUMNS,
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
            bowler_id=player_id if universal else None,
            opponent_team_id=opponent_team_id,
        )
    )
    if player_id is not None and not df.empty:
        df = df[df["bowler_id"] == player_id]
    df = _filter_bowling_opponent(df, opponent_team_id, include_super_over, universal)
    bpo = 5 if canonical_format == "Hundred" else 6
    out = _aggregate_bowling(
        df,
        group_by_phase=True,
        universal=universal,
        threshold_group=_infer_format_group(format_group, canonical_format),
        balls_per_over=bpo,
        players_df=players_df,
    )
    if player_id is not None and not out.empty:
        out = out[out["player_id"] == player_id].reset_index(drop=True)
    return out
