"""Format-aware Team, Venue, and Batter-vs-Bowler Matchup APIs reusing Phase 3 analytics."""

import math
from typing import Any, Optional

from fastapi import APIRouter, Query
import pandas as pd
from pydantic import BaseModel

from src.analytics.matchups import compute_batter_vs_bowler, compute_team_head_to_head
from src.analytics.teams import compute_team_phase_stats, compute_team_records
from src.analytics.venues import (
    COMPLETED_NORMAL_MATCH_RULE,
    compute_venue_phase_stats,
    compute_venue_stats,
)
from src.api.filters import (
    CompetitionTierParam,
    FormatGroupParam,
    FormatParam,
    GenderParam,
    PhaseParam,
    ScopeParam,
    TeamTypeParam,
    resolve_scope_and_validate,
)
from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    PaginationMeta,
    load_provenance,
)
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

router = APIRouter(tags=["analytics"])


class TeamRecordItem(BaseModel):
    """Team performance record with explicit normal, draw, and Super Over denominators."""

    team_id: str
    canonical_team_name: str
    gender: Optional[str] = None
    team_type: Optional[str] = None
    is_active: bool
    season: Optional[str] = None
    matches_played: int
    wins: int
    losses: int
    ties: int
    draws: int = 0
    super_over_wins: int
    no_results: int
    dl_wins: int
    toss_wins: int
    decided_normal_matches: int
    decided_including_super_over: int
    normal_win_pct: Optional[float] = None
    effective_win_pct: Optional[float] = None
    draw_pct: Optional[float] = None
    toss_win_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class TeamPhaseItem(BaseModel):
    """Team phase-wise batting run rate and bowling economy."""

    team_id: str
    canonical_team_name: str
    phase: str
    bat_matches: int
    bat_runs: int
    bat_legal_balls: int
    bat_wickets_lost: int
    batting_run_rate: Optional[float] = None
    bowl_matches: int
    bowl_runs_conceded: int
    bowl_legal_balls: int
    bowl_wickets_taken: int
    bowling_economy: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class TeamHeadToHeadItem(BaseModel):
    """Head-to-head comparison between two canonical teams."""

    team_a: str
    team_a_name: str
    team_b: str
    team_b_name: str
    matches_played: int
    decided_normal_matches: int
    team_a_wins: int
    team_b_wins: int
    ties: int
    draws: int = 0
    team_a_super_over_wins: int
    team_b_super_over_wins: int
    no_results: int
    team_a_normal_win_pct: Optional[float] = None
    team_b_normal_win_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class VenueStatsItem(BaseModel):
    """Venue analytics separating completed normal matches from D/L, shortened, and draws."""

    venue_id: str
    canonical_venue_name: str
    unique_name: str
    total_matches: int
    completed_normal_matches: int
    decided_normal_matches: int
    tied_matches: int
    drawn_matches: int = 0
    dl_matches: int
    shortened_non_dl_matches: int
    shortened_any_matches: int
    abandoned_no_result_matches: int
    bat_first_wins: int
    chase_wins: int
    avg_1st_innings_score: Optional[float] = None
    avg_2nd_innings_score: Optional[float] = None
    bat_first_win_pct: Optional[float] = None
    chase_win_pct: Optional[float] = None
    toss_bat_pct: Optional[float] = None
    toss_field_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class VenuePhaseItem(BaseModel):
    """Phase-wise scoring and wicket rate across completed normal matches at a venue."""

    venue_id: str
    canonical_venue_name: str
    phase: str
    matches_count: int
    legal_balls: int
    runs: int
    wickets: int
    bowler_wickets: int
    run_rate: Optional[float] = None
    balls_per_wicket: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class MatchupItem(BaseModel):
    """Batter-vs-bowler head-to-head metrics without inferred bowling style."""

    batter_id: str
    batter_name: str
    bowler_id: str
    bowler_name: str
    innings_faced: int
    balls_faced: int
    legal_balls: int
    runs_scored: int
    dismissals: int
    fours: int
    sixes: int
    dot_balls: int
    strike_rate: Optional[float] = None
    average: Optional[float] = None
    dismissal_rate_pct: Optional[float] = None
    boundary_ball_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


def _opt_float(val: Any) -> Optional[float]:
    if val is None or (isinstance(val, float) and math.isnan(val)) or pd.isna(val):
        return None
    return float(val)


def _opt_str(val: Any) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    return str(val)


def _opt_int(val: Any, default: int = 0) -> int:
    if val is None or pd.isna(val):
        return default
    return int(val)


def _resolve_team_exists(team_id: str, scope: Optional[str], use_uni: bool) -> bool:
    """Verify team exists in target table; auto-detects universal teams when scope is omitted."""
    if use_uni:
        df = pd.read_parquet(
            UNIVERSAL_TABLES["teams"],
            columns=["team_id"],
            filters=[("team_id", "==", team_id)],
        )
        if not df.empty:
            return True
        raise AppHTTPException(
            status_code=404,
            code="TEAM_NOT_FOUND",
            message=f"Team '{team_id}' was not found.",
        )

    df = pd.read_parquet(
        PROCESSED_TABLES["teams"],
        columns=["team_id"],
        filters=[("team_id", "==", team_id)],
    )
    if not df.empty:
        return False

    if scope is None and UNIVERSAL_TABLES["teams"].is_file():
        uni_df = pd.read_parquet(
            UNIVERSAL_TABLES["teams"],
            columns=["team_id"],
            filters=[("team_id", "==", team_id)],
        )
        if not uni_df.empty:
            return True

    raise AppHTTPException(
        status_code=404,
        code="TEAM_NOT_FOUND",
        message=f"Team '{team_id}' was not found.",
    )


def _verify_venue_exists(venue_id: str, universal: bool = False) -> None:
    table_path = UNIVERSAL_TABLES["venues"] if universal else PROCESSED_TABLES["venues"]
    df = pd.read_parquet(
        table_path,
        columns=["venue_id"],
        filters=[("venue_id", "==", venue_id)],
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="VENUE_NOT_FOUND",
            message=f"Venue '{venue_id}' was not found.",
        )


def _row_to_team_item(r: pd.Series) -> TeamRecordItem:
    return TeamRecordItem(
        team_id=str(r["team_id"]),
        canonical_team_name=str(r["canonical_team_name"]),
        gender=_opt_str(r["gender"]) if "gender" in r.index else None,
        team_type=_opt_str(r["team_type"]) if "team_type" in r.index else None,
        is_active=bool(r["is_active"]),
        season=str(r["season"]) if "season" in r.index and pd.notna(r["season"]) else None,
        matches_played=int(r["matches_played"]),
        wins=int(r["wins"]),
        losses=int(r["losses"]),
        ties=int(r["ties"]),
        draws=int(r["draws"]) if "draws" in r.index else 0,
        super_over_wins=int(r["super_over_wins"]),
        no_results=int(r["no_results"]),
        dl_wins=int(r["dl_wins"]),
        toss_wins=int(r["toss_wins"]),
        decided_normal_matches=int(r["decided_normal_matches"]),
        decided_including_super_over=int(r["decided_including_super_over"]),
        normal_win_pct=_opt_float(r["normal_win_pct"]),
        effective_win_pct=_opt_float(r["effective_win_pct"]),
        draw_pct=_opt_float(r["draw_pct"]) if "draw_pct" in r.index else None,
        toss_win_pct=_opt_float(r["toss_win_pct"]),
        is_low_sample=bool(r["is_low_sample"]),
        sample_warning=_opt_str(r["sample_warning"]),
    )


def _row_to_venue_item(r: pd.Series) -> VenueStatsItem:
    return VenueStatsItem(
        venue_id=str(r["venue_id"]),
        canonical_venue_name=str(r["canonical_venue_name"]),
        unique_name=str(r["unique_name"]),
        total_matches=int(r["total_matches"]),
        completed_normal_matches=int(r["completed_normal_matches"]),
        decided_normal_matches=int(r["decided_normal_matches"]),
        tied_matches=int(r["tied_matches"]),
        drawn_matches=int(r["drawn_matches"]) if "drawn_matches" in r.index else 0,
        dl_matches=int(r["dl_matches"]),
        shortened_non_dl_matches=int(r["shortened_non_dl_matches"]),
        shortened_any_matches=int(r["shortened_any_matches"]),
        abandoned_no_result_matches=int(r["abandoned_no_result_matches"]),
        bat_first_wins=int(r["bat_first_wins"]),
        chase_wins=int(r["chase_wins"]),
        avg_1st_innings_score=_opt_float(r["avg_1st_innings_score"]),
        avg_2nd_innings_score=_opt_float(r["avg_2nd_innings_score"]),
        bat_first_win_pct=_opt_float(r["bat_first_win_pct"]),
        chase_win_pct=_opt_float(r["chase_win_pct"]),
        toss_bat_pct=_opt_float(r["toss_bat_pct"]),
        toss_field_pct=_opt_float(r["toss_field_pct"]),
        is_low_sample=bool(r["is_low_sample"]),
        sample_warning=_opt_str(r["sample_warning"]),
    )


@router.get("/teams", response_model=ApiResponse[list[TeamRecordItem]])
def list_teams(
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
    by_season: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ApiResponse[list[TeamRecordItem]]:
    """Return canonical team records across IPL or universal formats/genders/competitions."""
    _, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df = compute_team_records(
        season=season,
        by_season=by_season,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    total = len(df)
    start = (page - 1) * page_size
    page_df = df.iloc[start : start + page_size]
    items = [_row_to_team_item(r) for _, r in page_df.iterrows()]
    return ApiResponse(
        data=items,
        meta={
            "page": page,
            "page_size": page_size,
            "total": total,
            "scope": prov_scope,
            "normal_win_pct_formula": "wins / (wins + losses) * 100",
            "effective_win_pct_formula": "(wins + super_over_wins) / (wins + losses + ties) * 100",
        },
        provenance=load_provenance(prov_scope),
    )


# IMPORTANT: Registered before `/teams/{team_id}` so `head-to-head` is not captured as a team_id.
@router.get("/teams/head-to-head", response_model=ApiResponse[TeamHeadToHeadItem])
def get_team_head_to_head(
    team_a: str = Query(..., min_length=1),
    team_b: str = Query(..., min_length=1),
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
) -> ApiResponse[TeamHeadToHeadItem]:
    """Return head-to-head comparison between two canonical teams across formats."""
    if team_a == team_b:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_MATCHUP_TEAMS",
            message="team_a and team_b must be different team IDs.",
        )
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    a_uni = _resolve_team_exists(team_a, scope=scope, use_uni=use_uni)
    b_uni = _resolve_team_exists(team_b, scope=scope, use_uni=use_uni)
    eff_scope = "universal" if (use_uni or a_uni or b_uni) else scope
    eff_prov = "universal" if (use_uni or a_uni or b_uni) else prov_scope

    h2h = compute_team_head_to_head(
        team_a=team_a,
        team_b=team_b,
        season=season,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    return ApiResponse(
        data=TeamHeadToHeadItem(**h2h),
        meta={"season": season, "scope": eff_prov, "canonical_format": canonical_format},
        provenance=load_provenance(eff_prov),
    )


@router.get("/teams/{team_id}", response_model=ApiResponse[TeamRecordItem])
def get_team_detail(
    team_id: str,
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
) -> ApiResponse[TeamRecordItem]:
    """Return overall or filtered record for a single canonical team."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    auto_uni = _resolve_team_exists(team_id, scope=scope, use_uni=use_uni)
    eff_scope = "universal" if (use_uni or auto_uni) else scope
    eff_prov = "universal" if (use_uni or auto_uni) else prov_scope

    df = compute_team_records(
        season=season,
        by_season=False,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    row_df = df[df["team_id"] == team_id] if not df.empty else pd.DataFrame()
    if row_df.empty:
        raise AppHTTPException(
            status_code=404,
            code="TEAM_SEASON_NOT_FOUND",
            message=f"Team '{team_id}' has no matches for the requested filter.",
        )
    return ApiResponse(
        data=_row_to_team_item(row_df.iloc[0]),
        meta={
            "season": season,
            "scope": eff_prov,
            "canonical_format": canonical_format,
            "normal_win_pct_formula": "wins / (wins + losses) * 100",
            "effective_win_pct_formula": "(wins + super_over_wins) / (wins + losses + ties) * 100",
        },
        provenance=load_provenance(eff_prov),
    )


@router.get("/teams/{team_id}/phases", response_model=ApiResponse[list[TeamPhaseItem]])
def get_team_phases(
    team_id: str,
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
) -> ApiResponse[list[TeamPhaseItem]]:
    """Return phase-wise batting run rate and bowling economy for a canonical team."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    auto_uni = _resolve_team_exists(team_id, scope=scope, use_uni=use_uni)
    eff_scope = "universal" if (use_uni or auto_uni) else scope
    eff_prov = "universal" if (use_uni or auto_uni) else prov_scope

    df = compute_team_phase_stats(
        season=season,
        team_id=team_id,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    items = [
        TeamPhaseItem(
            team_id=str(r["team_id"]),
            canonical_team_name=str(r["canonical_team_name"]),
            phase=str(r["phase"]),
            bat_matches=_opt_int(r["bat_matches"]),
            bat_runs=_opt_int(r["bat_runs"]),
            bat_legal_balls=_opt_int(r["bat_legal_balls"]),
            bat_wickets_lost=_opt_int(r["bat_wickets_lost"]),
            batting_run_rate=_opt_float(r["batting_run_rate"]),
            bowl_matches=_opt_int(r["bowl_matches"]),
            bowl_runs_conceded=_opt_int(r["bowl_runs_conceded"]),
            bowl_legal_balls=_opt_int(r["bowl_legal_balls"]),
            bowl_wickets_taken=_opt_int(r["bowl_wickets_taken"]),
            bowling_economy=_opt_float(r["bowling_economy"]),
            is_low_sample=bool(r["is_low_sample"]),
            sample_warning=_opt_str(r["sample_warning"]),
        )
        for _, r in df.iterrows()
    ]
    return ApiResponse(
        data=items,
        meta={"season": season, "scope": eff_prov, "phases_count": len(items)},
        provenance=load_provenance(eff_prov),
    )


@router.get("/venues", response_model=ApiResponse[list[VenueStatsItem]])
def list_venues(
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ApiResponse[list[VenueStatsItem]]:
    """Return canonical venue statistics across IPL or universal formats/competitions."""
    _, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    df = compute_venue_stats(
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
    total = len(df)
    start = (page - 1) * page_size
    page_df = df.iloc[start : start + page_size]
    items = [_row_to_venue_item(r) for _, r in page_df.iterrows()]
    return ApiResponse(
        data=items,
        meta={
            "page": page,
            "page_size": page_size,
            "total": total,
            "scope": prov_scope,
            "completed_normal_match_rule": COMPLETED_NORMAL_MATCH_RULE,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/venues/{venue_id}", response_model=ApiResponse[VenueStatsItem])
def get_venue_detail(
    venue_id: str,
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
) -> ApiResponse[VenueStatsItem]:
    """Return venue statistics for a single canonical stadium."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    _verify_venue_exists(venue_id, universal=use_uni)
    df = compute_venue_stats(
        season=season,
        venue_id=venue_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="VENUE_SEASON_NOT_FOUND",
            message=f"Venue '{venue_id}' has no matches for the requested filter.",
        )
    return ApiResponse(
        data=_row_to_venue_item(df.iloc[0]),
        meta={
            "season": season,
            "scope": prov_scope,
            "completed_normal_match_rule": COMPLETED_NORMAL_MATCH_RULE,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/venues/{venue_id}/phases", response_model=ApiResponse[list[VenuePhaseItem]])
def get_venue_phases(
    venue_id: str,
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
) -> ApiResponse[list[VenuePhaseItem]]:
    """Return phase-wise scoring and wicket rates across completed normal matches at a venue."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    _verify_venue_exists(venue_id, universal=use_uni)
    df = compute_venue_phase_stats(
        venue_id=venue_id,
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
    items = [
        VenuePhaseItem(
            venue_id=str(r["venue_id"]),
            canonical_venue_name=str(r["canonical_venue_name"]),
            phase=str(r["phase"]),
            matches_count=int(r["matches_count"]),
            legal_balls=int(r["legal_balls"]),
            runs=int(r["runs"]),
            wickets=int(r["wickets"]),
            bowler_wickets=int(r["bowler_wickets"]),
            run_rate=_opt_float(r["run_rate"]),
            balls_per_wicket=_opt_float(r["balls_per_wicket"]),
            is_low_sample=bool(r["is_low_sample"]),
            sample_warning=_opt_str(r["sample_warning"]),
        )
        for _, r in df.iterrows()
    ]
    return ApiResponse(
        data=items,
        meta={"season": season, "scope": prov_scope, "phases_count": len(items)},
        provenance=load_provenance(prov_scope),
    )


@router.get("/matchups", response_model=ApiResponse[list[MatchupItem]])
def get_matchups(
    batter_id: Optional[str] = Query(default=None),
    bowler_id: Optional[str] = Query(default=None),
    scope: Optional[ScopeParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    competition_tier: Optional[CompetitionTierParam] = Query(default=None),
    team_type: Optional[TeamTypeParam] = Query(default=None),
    include_domestic: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
    venue_id: Optional[str] = Query(default=None),
    phase: Optional[PhaseParam] = Query(default=None),
    include_super_over: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ApiResponse[list[MatchupItem]]:
    """Return batter-vs-bowler matchup statistics with format-aware sample warnings."""
    if batter_id is None and bowler_id is None:
        raise AppHTTPException(
            status_code=400,
            code="MATCHUP_FILTER_REQUIRED",
            message="Provide at least one of batter_id or bowler_id.",
        )

    _, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
    )
    df = compute_batter_vs_bowler(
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
    )
    total = len(df)
    start = (page - 1) * page_size
    page_df = df.iloc[start : start + page_size]

    items = []
    for _, r in page_df.iterrows():
        bf = int(r["balls_faced"])
        dism = int(r["dismissals"])
        dism_rate = round((dism / bf) * 100.0, 2) if bf > 0 else None
        items.append(
            MatchupItem(
                batter_id=str(r["batter_id"]),
                batter_name=str(r["batter_name"]),
                bowler_id=str(r["bowler_id"]),
                bowler_name=str(r["bowler_name"]),
                innings_faced=int(r["innings_faced"]),
                balls_faced=bf,
                legal_balls=int(r["legal_balls"]),
                runs_scored=int(r["runs_scored"]),
                dismissals=dism,
                fours=int(r["fours"]),
                sixes=int(r["sixes"]),
                dot_balls=int(r["dot_balls"]),
                strike_rate=_opt_float(r["strike_rate"]),
                average=_opt_float(r["average"]),
                dismissal_rate_pct=dism_rate,
                boundary_ball_pct=_opt_float(r["boundary_ball_pct"]),
                dot_pct=_opt_float(r["dot_pct"]),
                is_low_sample=bool(r["is_low_sample"]),
                sample_warning=_opt_str(r["sample_warning"]),
            )
        )

    return ApiResponse(
        data=items,
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(prov_scope),
    )
