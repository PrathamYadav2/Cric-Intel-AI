"""Format-aware batter-vs-bowler and team-vs-team matchup analytics."""

from typing import Iterable, Optional
import pandas as pd

from src.analytics.batting import _infer_format_group
from src.analytics.data_loader import (
    is_universal_scope,
    load_deliveries,
    load_match_teams,
    load_matches,
    load_players_lookup,
    load_teams_lookup,
)
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    MIN_TEAM_DECIDED_MATCHES,
    apply_sample_warning,
    get_format_thresholds,
    safe_pct,
    safe_ratio,
)

MATCHUP_COLUMNS: list[str] = [
    "innings_id",
    "batter_id",
    "bowler_id",
    "runs_batter",
    "extras_wides",
    "extras_noballs",
    "is_legal_delivery",
    "is_wicket",
    "wicket_kind",
    "player_out_id",
]


def compute_batter_vs_bowler(
    batter_id: Optional[str] = None,
    bowler_id: Optional[str] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
    deliveries_df: Optional[pd.DataFrame] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> pd.DataFrame:
    """Compute head-to-head batter vs bowler matchup metrics with format-aware sample warnings."""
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
            MATCHUP_COLUMNS,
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
            batter_id=batter_id if universal else None,
            bowler_id=bowler_id if universal else None,
        )
    )
    if batter_id is not None and not df.empty:
        df = df[df["batter_id"] == batter_id]
    if bowler_id is not None and not df.empty:
        df = df[df["bowler_id"] == bowler_id]
    if df.empty:
        return pd.DataFrame()

    work = df.assign(
        is_ball_faced=(df["extras_wides"] == 0).astype("int32"),
        is_legal=df["is_legal_delivery"].astype("int32"),
        is_four=(df["runs_batter"] == 4).astype("int32"),
        is_six=(df["runs_batter"] == 6).astype("int32"),
        is_dot=((df["extras_wides"] == 0) & (df["runs_batter"] == 0)).astype("int32"),
        is_dismissal=(
            df["is_wicket"]
            & (df["player_out_id"] == df["batter_id"])
            & df["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)
        ).astype("int32"),
    )

    agg = work.groupby(["batter_id", "bowler_id"], sort=False).agg(
        innings_faced=("innings_id", "nunique"),
        balls_faced=("is_ball_faced", "sum"),
        legal_balls=("is_legal", "sum"),
        runs_scored=("runs_batter", "sum"),
        dismissals=("is_dismissal", "sum"),
        fours=("is_four", "sum"),
        sixes=("is_six", "sum"),
        dot_balls=("is_dot", "sum"),
    )

    result = agg.reset_index()
    result["strike_rate"] = safe_ratio(result["runs_scored"], result["balls_faced"], scale=100.0)
    result["average"] = safe_ratio(result["runs_scored"], result["dismissals"])
    result["boundary_ball_pct"] = safe_pct(result["fours"] + result["sixes"], result["balls_faced"])
    result["dot_pct"] = safe_pct(result["dot_balls"], result["balls_faced"])

    players = load_players_lookup(universal=universal)[["player_id", "name"]]
    result = result.merge(
        players.rename(columns={"player_id": "batter_id", "name": "batter_name"}),
        on="batter_id",
        how="left",
    ).merge(
        players.rename(columns={"player_id": "bowler_id", "name": "bowler_name"}),
        on="bowler_id",
        how="left",
    )

    min_balls = get_format_thresholds(_infer_format_group(format_group, canonical_format))["matchup_balls"]
    result = apply_sample_warning(
        result,
        result["balls_faced"] < min_balls,
        f"Low sample size (<{min_balls} balls faced in matchup)",
    )
    return result.sort_values(["balls_faced", "runs_scored"], ascending=[False, False]).reset_index(
        drop=True
    )


def compute_team_head_to_head(
    team_a: str,
    team_b: str,
    season: Optional[str | Iterable[str]] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> dict[str, object]:
    """Compute head-to-head match record between two canonical teams (including Test draws)."""
    if team_a == team_b:
        raise ValueError("team_a and team_b must be different canonical team IDs")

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
    mt_df = load_match_teams(universal=universal)[["match_id", "team_id"]]
    mids_a = set(mt_df.loc[mt_df["team_id"] == team_a, "match_id"])
    mids_b = set(mt_df.loc[mt_df["team_id"] == team_b, "match_id"])
    shared_mids = mids_a & mids_b

    matches = load_matches(
        columns=["match_id", "winner_team_id", "outcome_result", "eliminator_team_id"],
        season=season,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    h2h = matches[matches["match_id"].isin(shared_mids)]

    total_matches = len(h2h)
    no_results = int((h2h["outcome_result"] == "no result").sum())
    ties = int((h2h["outcome_result"] == "tie").sum())
    draws = int((h2h["outcome_result"] == "draw").sum())
    team_a_wins = int((h2h["winner_team_id"] == team_a).sum())
    team_b_wins = int((h2h["winner_team_id"] == team_b).sum())
    team_a_so_wins = int((h2h["eliminator_team_id"] == team_a).sum())
    team_b_so_wins = int((h2h["eliminator_team_id"] == team_b).sum())
    decided_normal = team_a_wins + team_b_wins

    teams = load_teams_lookup(universal=universal).set_index("team_id")["canonical_team_name"].to_dict()
    low_sample = decided_normal < MIN_TEAM_DECIDED_MATCHES
    return {
        "team_a": team_a,
        "team_a_name": teams.get(team_a, team_a),
        "team_b": team_b,
        "team_b_name": teams.get(team_b, team_b),
        "matches_played": total_matches,
        "decided_normal_matches": decided_normal,
        "team_a_wins": team_a_wins,
        "team_b_wins": team_b_wins,
        "ties": ties,
        "draws": draws,
        "team_a_super_over_wins": team_a_so_wins,
        "team_b_super_over_wins": team_b_so_wins,
        "no_results": no_results,
        "team_a_normal_win_pct": round((team_a_wins / decided_normal) * 100.0, 2)
        if decided_normal > 0
        else None,
        "team_b_normal_win_pct": round((team_b_wins / decided_normal) * 100.0, 2)
        if decided_normal > 0
        else None,
        "is_low_sample": low_sample,
        "sample_warning": (
            f"Low sample size (<{MIN_TEAM_DECIDED_MATCHES} decided normal matches)"
            if low_sample
            else None
        ),
    }
