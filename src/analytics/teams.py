"""Format-aware team performance, draw/tie/Super-Over denominators, and phase stats."""

from typing import Iterable, Optional
import numpy as np
import pandas as pd

from src.analytics.data_loader import (
    is_universal_scope,
    load_deliveries,
    load_innings,
    load_match_balls_per_over,
    load_match_teams,
    load_matches,
    load_teams_lookup,
)
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    MIN_TEAM_DECIDED_MATCHES,
    apply_sample_warning,
    safe_pct,
    safe_ratio,
)


def compute_team_records(
    season: Optional[str | Iterable[str]] = None,
    by_season: bool = False,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> pd.DataFrame:
    """Compute canonical team win/loss/tie/draw/super-over/no-result records with explicit denominators."""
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
    matches = load_matches(
        columns=[
            "match_id",
            "season",
            "winner_team_id",
            "outcome_result",
            "outcome_method",
            "eliminator_team_id",
        ],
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
    if matches.empty:
        return pd.DataFrame()

    mt = load_match_teams(universal=universal)[
        ["match_id", "team_id", "is_toss_winner", "is_match_winner"]
    ]
    joined = mt.merge(matches, on="match_id", how="inner")

    joined = joined.assign(
        normal_win=(joined["is_match_winner"]).astype("int32"),
        is_tie=(joined["outcome_result"] == "tie").astype("int32"),
        is_draw=(joined["outcome_result"] == "draw").astype("int32"),
        is_no_result=(joined["outcome_result"] == "no result").astype("int32"),
        super_over_win=(joined["eliminator_team_id"] == joined["team_id"]).astype("int32"),
        dl_win=(joined["is_match_winner"] & (joined["outcome_method"] == "D/L")).astype("int32"),
        toss_win=joined["is_toss_winner"].astype("int32"),
    )

    group_cols = ["team_id", "season"] if by_season else ["team_id"]
    agg = joined.groupby(group_cols, sort=False).agg(
        matches_played=("match_id", "nunique"),
        wins=("normal_win", "sum"),
        ties=("is_tie", "sum"),
        draws=("is_draw", "sum"),
        super_over_wins=("super_over_win", "sum"),
        no_results=("is_no_result", "sum"),
        dl_wins=("dl_win", "sum"),
        toss_wins=("toss_win", "sum"),
    ).reset_index()

    # Normal losses exclude wins, ties, draws (Test/First-Class), and no-results
    agg["losses"] = (
        agg["matches_played"] - agg["wins"] - agg["ties"] - agg["draws"] - agg["no_results"]
    ).clip(lower=0)

    agg["decided_normal_matches"] = agg["wins"] + agg["losses"]
    agg["decided_including_super_over"] = agg["wins"] + agg["losses"] + agg["ties"]
    agg["normal_win_pct"] = safe_pct(agg["wins"], agg["decided_normal_matches"])
    agg["effective_win_pct"] = safe_pct(
        agg["wins"] + agg["super_over_wins"], agg["decided_including_super_over"]
    )
    agg["draw_pct"] = safe_pct(agg["draws"], agg["matches_played"])
    agg["toss_win_pct"] = safe_pct(agg["toss_wins"], agg["matches_played"])

    teams = load_teams_lookup(universal=universal)
    result = agg.merge(teams, on="team_id", how="left")
    result = apply_sample_warning(
        result,
        result["decided_normal_matches"] < MIN_TEAM_DECIDED_MATCHES,
        f"Low sample size (<{MIN_TEAM_DECIDED_MATCHES} decided normal matches)",
    )
    sort_cols = ["season", "wins", "normal_win_pct"] if by_season else ["wins", "normal_win_pct"]
    sort_asc = [True, False, False] if by_season else [False, False]
    return result.sort_values(sort_cols, ascending=sort_asc).reset_index(drop=True)


def compute_team_phase_stats(
    season: Optional[str | Iterable[str]] = None,
    team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> pd.DataFrame:
    """Compute batting run rate and bowling economy per canonical team and delivery phase."""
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
    deliv = load_deliveries(
        columns=[
            "innings_id",
            "phase",
            "runs_total",
            "runs_batter",
            "extras_wides",
            "extras_noballs",
            "is_legal_delivery",
            "is_wicket",
            "wicket_kind",
        ],
        season=season,
        include_super_over=False,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if deliv.empty:
        return pd.DataFrame()

    inn_ids = set(deliv["innings_id"].unique())
    inn = load_innings(
        columns=["innings_id", "match_id", "batting_team_id", "bowling_team_id"],
        include_super_over=False,
        universal=universal,
    )
    inn = inn[inn["innings_id"].isin(inn_ids)]
    if team_id is not None:
        inn = inn[(inn["batting_team_id"] == team_id) | (inn["bowling_team_id"] == team_id)]
        if inn.empty:
            return pd.DataFrame()

    merged = deliv.merge(inn, on="innings_id", how="inner")
    bpo_map = load_match_balls_per_over(
        merged["match_id"].dropna().astype(str).unique().tolist(),
        universal=universal,
    )
    bpo_series = merged["match_id"].map(bpo_map).fillna(6).astype("float64")
    is_legal_arr = merged["is_legal_delivery"].astype("int32")
    merged = merged.assign(
        is_legal=is_legal_arr,
        _decimal_over_frac=np.where(is_legal_arr > 0, 1.0 / bpo_series, 0.0),
        bowler_runs=(merged["runs_batter"] + merged["extras_wides"] + merged["extras_noballs"]).astype("int32"),
        is_wkt=merged["is_wicket"].astype("int32"),
        is_bowler_wkt=(
            merged["is_wicket"] & merged["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)
        ).astype("int32"),
    )

    bat = merged.groupby(["batting_team_id", "phase"], sort=False).agg(
        bat_matches=("match_id", "nunique"),
        bat_runs=("runs_total", "sum"),
        bat_legal_balls=("is_legal", "sum"),
        bat_decimal_overs=("_decimal_over_frac", "sum"),
        bat_wickets_lost=("is_wkt", "sum"),
    ).reset_index().rename(columns={"batting_team_id": "team_id"})
    bat["batting_run_rate"] = safe_ratio(bat["bat_runs"], bat["bat_decimal_overs"])
    bat = bat.drop(columns=["bat_decimal_overs"])

    bowl = merged.groupby(["bowling_team_id", "phase"], sort=False).agg(
        bowl_matches=("match_id", "nunique"),
        bowl_runs_conceded=("bowler_runs", "sum"),
        bowl_legal_balls=("is_legal", "sum"),
        bowl_decimal_overs=("_decimal_over_frac", "sum"),
        bowl_wickets_taken=("is_bowler_wkt", "sum"),
    ).reset_index().rename(columns={"bowling_team_id": "team_id"})
    bowl["bowling_economy"] = safe_ratio(bowl["bowl_runs_conceded"], bowl["bowl_decimal_overs"])
    bowl = bowl.drop(columns=["bowl_decimal_overs"])

    combined = bat.merge(bowl, on=["team_id", "phase"], how="outer")
    if team_id is not None:
        combined = combined[combined["team_id"] == team_id]

    teams = load_teams_lookup(universal=universal)[["team_id", "canonical_team_name"]]
    combined = combined.merge(teams, on="team_id", how="left")
    combined = apply_sample_warning(
        combined,
        (combined["bat_matches"].fillna(0) < MIN_TEAM_DECIDED_MATCHES)
        | (combined["bowl_matches"].fillna(0) < MIN_TEAM_DECIDED_MATCHES),
        f"Low sample size (<{MIN_TEAM_DECIDED_MATCHES} matches in phase)",
    )
    return combined.sort_values(["team_id", "phase"]).reset_index(drop=True)
