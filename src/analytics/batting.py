"""Vectorized format-aware batting and phase-wise batting analytics."""

from typing import Iterable, Optional
import pandas as pd

from src.analytics.data_loader import is_universal_scope, load_deliveries, load_innings, load_players_lookup
from src.analytics.metrics_config import (
    NON_DISMISSAL_WICKET_KINDS,
    apply_sample_warning,
    get_format_thresholds,
    safe_pct,
    safe_ratio,
)

BATTING_COLUMNS: list[str] = [
    "match_id",
    "innings_id",
    "phase",
    "batter_id",
    "non_striker_id",
    "runs_batter",
    "extras_wides",
    "is_wicket",
    "wicket_kind",
    "player_out_id",
]


def _infer_format_group(
    format_group: Optional[str | Iterable[str]],
    canonical_format: Optional[str | Iterable[str]],
) -> Optional[str]:
    if isinstance(format_group, str):
        return format_group
    if isinstance(canonical_format, str):
        cf = canonical_format.strip()
        if cf in ("Test", "First-Class"):
            return "Test_FC"
        if cf in ("ODI", "List-A"):
            return "ODI_LA"
        if cf in ("T20", "T20I", "Hundred"):
            return "T20"
    return None


def _aggregate_batting(
    df: pd.DataFrame,
    group_by_phase: bool,
    universal: bool = False,
    threshold_group: Optional[str] = None,
    players_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Compute vectorized batting metrics from a column-pruned deliveries DataFrame."""
    if df.empty:
        return pd.DataFrame()

    key_cols = ["player_id", "phase"] if group_by_phase else ["player_id"]

    # 1. Distinct innings batted across batter, non_striker, and player_out roles
    b_cols = ["innings_id", "phase"] if group_by_phase else ["innings_id"]
    part_batter = df[b_cols + ["batter_id"]].rename(columns={"batter_id": "player_id"})
    part_non_striker = df[b_cols + ["non_striker_id"]].rename(columns={"non_striker_id": "player_id"})
    out_mask = df["player_out_id"].notna()
    part_out = df.loc[out_mask, b_cols + ["player_out_id"]].rename(
        columns={"player_out_id": "player_id"}
    )

    appearances = pd.concat([part_batter, part_non_striker, part_out], ignore_index=True)
    appearances = appearances.drop_duplicates(subset=key_cols + ["innings_id"])
    innings_batted = appearances.groupby(key_cols, sort=False)["innings_id"].nunique()

    # 2. Striker delivery metrics (wides are NOT balls faced by the batter)
    work = df.assign(
        is_ball_faced=(df["extras_wides"] == 0).astype("int32"),
        is_four=(df["runs_batter"] == 4).astype("int32"),
        is_six=(df["runs_batter"] == 6).astype("int32"),
        is_dot=((df["extras_wides"] == 0) & (df["runs_batter"] == 0)).astype("int32"),
        boundary_runs=(df["runs_batter"].where(df["runs_batter"].isin([4, 6]), 0)).astype("int32"),
    )
    striker_keys = ["batter_id", "phase"] if group_by_phase else ["batter_id"]
    striker_agg = work.groupby(striker_keys, sort=False).agg(
        runs=("runs_batter", "sum"),
        balls_faced=("is_ball_faced", "sum"),
        fours=("is_four", "sum"),
        sixes=("is_six", "sum"),
        dot_balls=("is_dot", "sum"),
        boundary_runs=("boundary_runs", "sum"),
    )
    striker_agg.index.names = key_cols

    # 3. Per-innings milestones (highest_score, fifties, hundreds) for career summary
    if not group_by_phase:
        inn_scores = (
            work.groupby(["batter_id", "innings_id"], sort=False)["runs_batter"]
            .sum()
            .reset_index()
            .rename(columns={"batter_id": "player_id", "runs_batter": "inn_runs"})
        )
        inn_milestones = inn_scores.assign(
            is_fifty=((inn_scores["inn_runs"] >= 50) & (inn_scores["inn_runs"] < 100)).astype("int32"),
            is_hundred=(inn_scores["inn_runs"] >= 100).astype("int32"),
        ).groupby("player_id", sort=False).agg(
            highest_score=("inn_runs", "max"),
            fifties=("is_fifty", "sum"),
            hundreds=("is_hundred", "sum"),
        )
    else:
        inn_milestones = None

    # 4. Dismissals credited to `player_out_id` (excluding retired hurt & retired not out)
    dismissal_mask = (
        df["is_wicket"]
        & df["player_out_id"].notna()
        & (~df["wicket_kind"].isin(NON_DISMISSAL_WICKET_KINDS))
    )
    out_keys = ["player_out_id", "phase"] if group_by_phase else ["player_out_id"]
    dismissals = df.loc[dismissal_mask].groupby(out_keys, sort=False)["innings_id"].count()
    dismissals.index.names = key_cols

    # Combine around distinct innings_batted so non-striker-only appearances are never dropped
    result = pd.DataFrame({"innings_batted": innings_batted})
    result = result.join(striker_agg, how="left").fillna(
        {"runs": 0, "balls_faced": 0, "fours": 0, "sixes": 0, "dot_balls": 0, "boundary_runs": 0}
    )
    if inn_milestones is not None:
        result = result.join(inn_milestones, how="left").fillna(
            {"highest_score": 0, "fifties": 0, "hundreds": 0}
        )
        for mcol in ("highest_score", "fifties", "hundreds"):
            result[mcol] = result[mcol].astype("int64")

    result["dismissals"] = dismissals.reindex(result.index, fill_value=0).astype("int64")

    for col in ("innings_batted", "runs", "balls_faced", "fours", "sixes", "dot_balls", "boundary_runs"):
        result[col] = result[col].astype("int64")

    result["not_outs"] = (result["innings_batted"] - result["dismissals"]).clip(lower=0)
    result["average"] = safe_ratio(result["runs"], result["dismissals"])
    result["strike_rate"] = safe_ratio(result["runs"], result["balls_faced"], scale=100.0)
    result["boundary_ball_pct"] = safe_pct(result["fours"] + result["sixes"], result["balls_faced"])
    result["boundary_runs_pct"] = safe_pct(result["boundary_runs"], result["runs"])
    result["dot_pct"] = safe_pct(result["dot_balls"], result["balls_faced"])

    result = result.reset_index()
    players = (
        players_df[["player_id", "name", "unique_name"]]
        if players_df is not None
        else load_players_lookup(universal=universal)[["player_id", "name", "unique_name"]]
    )
    result = result.merge(players, on="player_id", how="left")

    thresholds = get_format_thresholds(threshold_group)
    if group_by_phase:
        min_ph_balls = thresholds["phase_batting_balls"]
        low_mask = result["balls_faced"] < min_ph_balls
        msg = f"Low sample size (<{min_ph_balls} balls faced in phase)"
    else:
        min_balls = thresholds["batting_balls"]
        min_inn = thresholds["batting_innings"]
        low_mask = (result["balls_faced"] < min_balls) | (result["innings_batted"] < min_inn)
        msg = f"Low sample size (<{min_balls} balls faced or <{min_inn} innings)"

    result = apply_sample_warning(result, low_mask, msg)
    return result.sort_values(["runs", "balls_faced"], ascending=[False, True]).reset_index(drop=True)


def _filter_batting_opponent(
    df: pd.DataFrame,
    opponent_team_id: Optional[str],
    include_super_over: bool,
    universal: bool,
) -> pd.DataFrame:
    """Restrict batting deliveries to innings where `opponent_team_id` was the bowling team."""
    if opponent_team_id is None or df.empty:
        return df
    if "bowling_team_id" in df.columns:
        return df[df["bowling_team_id"] == opponent_team_id]
    inn = load_innings(
        columns=["innings_id", "bowling_team_id"],
        match_ids=set(df["match_id"].dropna().astype(str).unique()),
        include_super_over=include_super_over,
        universal=universal,
    )
    opp_inns = set(inn.loc[inn["bowling_team_id"] == opponent_team_id, "innings_id"])
    return df[df["innings_id"].isin(opp_inns)]


def compute_batting_stats(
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
    """Compute batting statistics across filtered IPL or universal deliveries."""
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
            BATTING_COLUMNS,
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
            player_batting_id=player_id if universal else None,
            opponent_team_id=opponent_team_id,
        )
    )
    if player_id is not None and not df.empty:
        df = df[
            (df["batter_id"] == player_id)
            | (df["non_striker_id"] == player_id)
            | (df["player_out_id"] == player_id)
        ]
    df = _filter_batting_opponent(df, opponent_team_id, include_super_over, universal)
    out = _aggregate_batting(
        df,
        group_by_phase=False,
        universal=universal,
        threshold_group=_infer_format_group(format_group, canonical_format),
        players_df=players_df,
    )
    if player_id is not None and not out.empty:
        out = out[out["player_id"] == player_id].reset_index(drop=True)
    return out


def compute_batting_phase_stats(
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
    """Compute batting statistics broken down by delivery phase."""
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
            BATTING_COLUMNS,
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
            player_batting_id=player_id if universal else None,
            opponent_team_id=opponent_team_id,
        )
    )
    if player_id is not None and not df.empty:
        df = df[
            (df["batter_id"] == player_id)
            | (df["non_striker_id"] == player_id)
            | (df["player_out_id"] == player_id)
        ]
    df = _filter_batting_opponent(df, opponent_team_id, include_super_over, universal)
    out = _aggregate_batting(
        df,
        group_by_phase=True,
        universal=universal,
        threshold_group=_infer_format_group(format_group, canonical_format),
        players_df=players_df,
    )
    if player_id is not None and not out.empty:
        out = out[out["player_id"] == player_id].reset_index(drop=True)
    return out
