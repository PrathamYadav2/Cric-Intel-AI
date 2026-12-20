"""Player Intelligence & Cricket DNA API endpoints (`/api/v1/players`)."""

import math
from typing import Any, Callable, Literal, Optional

from fastapi import APIRouter, Query
import pandas as pd
from pydantic import BaseModel

from src.analytics.batting import compute_batting_stats
from src.analytics.bowling import compute_bowling_stats
from src.analytics.dna_archetypes import (
    PlayerArchetypesProfile,
    PlayerSimilarityProfile,
    build_player_archetypes_profile,
    build_player_similarity_profile,
)
from src.analytics.dna_profiles import (
    BattingDNAProfile,
    BowlingDNAProfile,
    build_batting_dna_profile,
    build_bowling_dna_profile,
)
from src.analytics.dna_splits import (
    CareerEvolutionProfile,
    OppositionDNAProfile,
    PressureDNAProfile,
    VenueDNAProfile,
    build_career_evolution_profile,
    build_opposition_dna_profile,
    build_pressure_dna_profile,
    build_venue_dna_profile,
)
from src.analytics.player_dna import build_player_dna_bundle
from src.api.filters import (
    CompetitionTierParam,
    FormatGroupParam,
    FormatParam,
    GenderParam,
    PhaseParam,
    ScopeParam,
    TeamTypeParam,
    resolve_scope_and_validate,
    validate_opponent_filter,
    validate_venue_filter,
)
from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    PaginationMeta,
    load_provenance,
)
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

router = APIRouter(prefix="/players", tags=["players"])


class PlayerSummary(BaseModel):
    """Searchable player identity with known aliases and participation flags."""

    player_id: str
    name: str
    unique_name: str
    is_ipl_player: bool
    has_male_matches: Optional[bool] = None
    has_female_matches: Optional[bool] = None
    has_international_matches: Optional[bool] = None
    aliases: list[str]


class BattingMetrics(BaseModel):
    """Format-aware batting statistics matching Phase 3 `batting.py` output."""

    innings_batted: int
    runs: int
    balls_faced: int
    fours: int
    sixes: int
    dot_balls: int
    boundary_runs: int
    dismissals: int
    not_outs: int
    highest_score: Optional[int] = None
    fifties: Optional[int] = None
    hundreds: Optional[int] = None
    average: Optional[float] = None
    strike_rate: Optional[float] = None
    boundary_ball_pct: Optional[float] = None
    boundary_runs_pct: Optional[float] = None
    dot_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class BattingPhaseMetrics(BattingMetrics):
    """Phase-split batting statistics."""

    phase: str


class BowlingMetrics(BaseModel):
    """Format-aware bowling statistics matching Phase 3 `bowling.py` output."""

    innings_bowled: int
    deliveries_bowled: int
    legal_balls: int
    overs: str
    runs_conceded: int
    wickets: int
    maidens: Optional[int] = None
    five_wicket_hauls: Optional[int] = None
    dot_balls: int
    wides: int
    noballs: int
    economy: Optional[float] = None
    bowling_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    dot_pct: Optional[float] = None
    is_low_sample: bool
    sample_warning: Optional[str] = None


class BowlingPhaseMetrics(BowlingMetrics):
    """Phase-split bowling statistics."""

    phase: str


class FormatCareerSummary(BaseModel):
    """Per-format batting & bowling comparison summary inside Universal Cricket DNA."""

    canonical_format: str
    batting: Optional[BattingMetrics] = None
    bowling: Optional[BowlingMetrics] = None


class PlayerDNAProfile(BaseModel):
    """Complete Cricket DNA profile for a player across IPL or universal formats."""

    player_id: str
    name: str
    unique_name: str
    is_ipl_player: bool
    has_male_matches: Optional[bool] = None
    has_female_matches: Optional[bool] = None
    has_international_matches: Optional[bool] = None
    aliases: list[str]
    scope: str = "ipl"
    career_batting: Optional[BattingMetrics] = None
    career_bowling: Optional[BowlingMetrics] = None
    phase_batting: list[BattingPhaseMetrics]
    phase_bowling: list[BowlingPhaseMetrics]
    format_breakdown: Optional[list[FormatCareerSummary]] = None


def _opt_float(val: Any) -> Optional[float]:
    if val is None or (isinstance(val, float) and math.isnan(val)) or pd.isna(val):
        return None
    return float(val)


def _opt_int(val: Any) -> Optional[int]:
    if val is None or pd.isna(val):
        return None
    return int(val)


def _opt_str(val: Any) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    return str(val)


def _load_player_or_404(player_id: str, universal: bool = False) -> pd.Series:
    table_path = UNIVERSAL_TABLES["players"] if universal else PROCESSED_TABLES["players"]
    cols = (
        [
            "player_id",
            "name",
            "unique_name",
            "is_ipl_player",
            "has_male_matches",
            "has_female_matches",
            "has_international_matches",
        ]
        if universal
        else ["player_id", "name", "unique_name", "is_ipl_player"]
    )
    df = pd.read_parquet(
        table_path,
        columns=cols,
        filters=[("player_id", "==", player_id)],
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="PLAYER_NOT_FOUND",
            message=f"Player '{player_id}' was not found.",
        )
    return df.iloc[0]


def _load_aliases_for_players(player_ids: list[str], universal: bool = False) -> dict[str, list[str]]:
    if not player_ids:
        return {}
    table_path = UNIVERSAL_TABLES["player_aliases"] if universal else PROCESSED_TABLES["player_aliases"]
    al_df = pd.read_parquet(
        table_path,
        columns=["player_id", "alias_name"],
        filters=[("player_id", "in", player_ids)],
    )
    grouped: dict[str, list[str]] = {}
    for row in al_df.itertuples(index=False):
        lst = grouped.setdefault(row.player_id, [])
        if row.alias_name not in lst:
            lst.append(row.alias_name)
    return grouped


def _row_to_batting(row: pd.Series, include_phase: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "innings_batted": int(row["innings_batted"]),
        "runs": int(row["runs"]),
        "balls_faced": int(row["balls_faced"]),
        "fours": int(row["fours"]),
        "sixes": int(row["sixes"]),
        "dot_balls": int(row["dot_balls"]),
        "boundary_runs": int(row["boundary_runs"]),
        "dismissals": int(row["dismissals"]),
        "not_outs": int(row["not_outs"]),
        "highest_score": _opt_int(row["highest_score"]) if "highest_score" in row.index else None,
        "fifties": _opt_int(row["fifties"]) if "fifties" in row.index else None,
        "hundreds": _opt_int(row["hundreds"]) if "hundreds" in row.index else None,
        "average": _opt_float(row["average"]),
        "strike_rate": _opt_float(row["strike_rate"]),
        "boundary_ball_pct": _opt_float(row["boundary_ball_pct"]),
        "boundary_runs_pct": _opt_float(row["boundary_runs_pct"]),
        "dot_pct": _opt_float(row["dot_pct"]),
        "is_low_sample": bool(row["is_low_sample"]),
        "sample_warning": _opt_str(row["sample_warning"]),
    }
    if include_phase:
        data["phase"] = str(row["phase"])
    return data


def _row_to_bowling(row: pd.Series, include_phase: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "innings_bowled": int(row["innings_bowled"]),
        "deliveries_bowled": int(row["deliveries_bowled"]),
        "legal_balls": int(row["legal_balls"]),
        "overs": str(row["overs"]),
        "runs_conceded": int(row["runs_conceded"]),
        "wickets": int(row["wickets"]),
        "maidens": _opt_int(row["maidens"]) if "maidens" in row.index else None,
        "five_wicket_hauls": _opt_int(row["five_wicket_hauls"]) if "five_wicket_hauls" in row.index else None,
        "dot_balls": int(row["dot_balls"]),
        "wides": int(row["wides"]),
        "noballs": int(row["noballs"]),
        "economy": _opt_float(row["economy"]),
        "bowling_average": _opt_float(row["bowling_average"]),
        "bowling_strike_rate": _opt_float(row["bowling_strike_rate"]),
        "dot_pct": _opt_float(row["dot_pct"]),
        "is_low_sample": bool(row["is_low_sample"]),
        "sample_warning": _opt_str(row["sample_warning"]),
    }
    if include_phase:
        data["phase"] = str(row["phase"])
    return data


@router.get("", response_model=ApiResponse[list[PlayerSummary]])
def list_players(
    q: Optional[str] = Query(default=None, min_length=1),
    scope: Optional[ScopeParam] = Query(default=None),
    is_ipl_player: Optional[bool] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    is_international_player: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ApiResponse[list[PlayerSummary]]:
    """Search players across canonical names and `player_aliases.parquet`."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        gender=gender,
        team_type="international" if is_international_player else None,
    )
    if is_international_player is not None and scope != "ipl":
        use_uni = True
        prov_scope = "universal"

    table_path = UNIVERSAL_TABLES["players"] if use_uni else PROCESSED_TABLES["players"]
    cols = (
        [
            "player_id",
            "name",
            "unique_name",
            "is_ipl_player",
            "has_male_matches",
            "has_female_matches",
            "has_international_matches",
        ]
        if use_uni
        else ["player_id", "name", "unique_name", "is_ipl_player"]
    )
    players = pd.read_parquet(table_path, columns=cols)

    if is_ipl_player is not None:
        players = players[players["is_ipl_player"] == is_ipl_player]
    if use_uni:
        if gender == "male":
            players = players[players["has_male_matches"] == True]
        elif gender == "female":
            players = players[players["has_female_matches"] == True]
        if is_international_player is not None:
            players = players[players["has_international_matches"] == is_international_player]

    if q is not None:
        needle = q.strip().lower()
        name_match = players["name"].str.lower().str.contains(needle, regex=False, na=False) | players[
            "unique_name"
        ].str.lower().str.contains(needle, regex=False, na=False)

        alias_path = UNIVERSAL_TABLES["player_aliases"] if use_uni else PROCESSED_TABLES["player_aliases"]
        aliases_df = pd.read_parquet(alias_path, columns=["player_id", "alias_name"])
        alias_matched_ids = set(
            aliases_df.loc[
                aliases_df["alias_name"].str.lower().str.contains(needle, regex=False, na=False),
                "player_id",
            ]
        )
        players = players[name_match | players["player_id"].isin(alias_matched_ids)]

    players = players.sort_values(["is_ipl_player", "name", "player_id"], ascending=[False, True, True])
    total = len(players)
    start = (page - 1) * page_size
    page_df = players.iloc[start : start + page_size]

    aliases_map = _load_aliases_for_players(page_df["player_id"].tolist(), universal=use_uni)
    items = [
        PlayerSummary(
            player_id=row.player_id,
            name=row.name,
            unique_name=row.unique_name,
            is_ipl_player=bool(row.is_ipl_player),
            has_male_matches=bool(row.has_male_matches) if use_uni else None,
            has_female_matches=bool(row.has_female_matches) if use_uni else None,
            has_international_matches=bool(row.has_international_matches) if use_uni else None,
            aliases=aliases_map.get(row.player_id, []),
        )
        for row in page_df.itertuples(index=False)
    ]

    return ApiResponse(
        data=items,
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(prov_scope),
    )


@router.get("/{player_id}", response_model=ApiResponse[PlayerDNAProfile])
def get_player_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[PlayerDNAProfile]:
    """Return Cricket DNA profile combining aliases, career stats, phase splits, and format breakdown."""
    use_uni, _ = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    use_uni, clean_venue_id = validate_venue_filter(venue_id, use_uni=use_uni, scope=scope)
    use_uni, clean_opponent_id = validate_opponent_filter(opponent_team_id, use_uni=use_uni, scope=scope)
    eff_scope = "universal" if use_uni else scope
    prov_scope = "universal" if use_uni else "ipl"

    p_row = _load_player_or_404(player_id, universal=use_uni)
    aliases = _load_aliases_for_players([player_id], universal=use_uni).get(player_id, [])

    bundle = build_player_dna_bundle(
        player_id=player_id,
        p_row=p_row,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue_id,
        opponent_team_id=clean_opponent_id,
        include_super_over=include_super_over,
    )

    career_bat = BattingMetrics(**_row_to_batting(bundle.career_batting)) if bundle.career_batting is not None else None
    career_bowl = BowlingMetrics(**_row_to_bowling(bundle.career_bowling)) if bundle.career_bowling is not None else None
    phase_bat = [
        BattingPhaseMetrics(**_row_to_batting(r, include_phase=True))
        for _, r in bundle.phase_batting.iterrows()
    ]
    phase_bowl = [
        BowlingPhaseMetrics(**_row_to_bowling(r, include_phase=True))
        for _, r in bundle.phase_bowling.iterrows()
    ]
    fmt_breakdown = (
        [
            FormatCareerSummary(
                canonical_format=fs.canonical_format,
                batting=BattingMetrics(**_row_to_batting(fs.batting)) if fs.batting is not None else None,
                bowling=BowlingMetrics(**_row_to_bowling(fs.bowling)) if fs.bowling is not None else None,
            )
            for fs in bundle.format_breakdown
        ]
        if bundle.format_breakdown is not None
        else None
    )

    profile = PlayerDNAProfile(
        player_id=str(p_row["player_id"]),
        name=str(p_row["name"]),
        unique_name=str(p_row["unique_name"]),
        is_ipl_player=bool(p_row["is_ipl_player"]),
        has_male_matches=bool(p_row["has_male_matches"]) if use_uni else None,
        has_female_matches=bool(p_row["has_female_matches"]) if use_uni else None,
        has_international_matches=bool(p_row["has_international_matches"]) if use_uni else None,
        aliases=aliases,
        scope=prov_scope,
        career_batting=career_bat,
        career_bowling=career_bowl,
        phase_batting=phase_bat,
        phase_bowling=phase_bowl,
        format_breakdown=fmt_breakdown,
    )
    return ApiResponse(
        data=profile,
        meta={
            "scope": prov_scope,
            "canonical_format": canonical_format,
            "competition": competition,
            "venue_id": clean_venue_id,
            "opponent_team_id": clean_opponent_id,
            "include_super_over": include_super_over,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/{player_id}/batting", response_model=ApiResponse[Optional[BattingMetrics]])
def get_player_batting(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    phase: Optional[PhaseParam] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[Optional[BattingMetrics]]:
    """Return filtered batting statistics across IPL or universal formats/competitions."""
    use_uni, _ = resolve_scope_and_validate(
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
    use_uni, clean_venue_id = validate_venue_filter(venue_id, use_uni=use_uni, scope=scope)
    use_uni, clean_opponent_id = validate_opponent_filter(opponent_team_id, use_uni=use_uni, scope=scope)
    eff_scope = "universal" if use_uni else scope
    prov_scope = "universal" if use_uni else "ipl"

    _load_player_or_404(player_id, universal=use_uni)
    df = compute_batting_stats(
        season=season,
        venue_id=clean_venue_id,
        phase=phase,
        include_super_over=include_super_over,
        player_id=player_id,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        opponent_team_id=clean_opponent_id,
    )
    payload = BattingMetrics(**_row_to_batting(df.iloc[0])) if not df.empty else None
    return ApiResponse(
        data=payload,
        meta={
            "scope": prov_scope,
            "canonical_format": canonical_format,
            "gender": gender,
            "competition": competition,
            "season": season,
            "venue_id": clean_venue_id,
            "opponent_team_id": clean_opponent_id,
            "phase": phase,
            "include_super_over": include_super_over,
            "has_records": payload is not None,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/{player_id}/bowling", response_model=ApiResponse[Optional[BowlingMetrics]])
def get_player_bowling(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    phase: Optional[PhaseParam] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[Optional[BowlingMetrics]]:
    """Return filtered bowling statistics across IPL or universal formats/competitions."""
    use_uni, _ = resolve_scope_and_validate(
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
    use_uni, clean_venue_id = validate_venue_filter(venue_id, use_uni=use_uni, scope=scope)
    use_uni, clean_opponent_id = validate_opponent_filter(opponent_team_id, use_uni=use_uni, scope=scope)
    eff_scope = "universal" if use_uni else scope
    prov_scope = "universal" if use_uni else "ipl"

    _load_player_or_404(player_id, universal=use_uni)
    df = compute_bowling_stats(
        season=season,
        venue_id=clean_venue_id,
        phase=phase,
        include_super_over=include_super_over,
        player_id=player_id,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        opponent_team_id=clean_opponent_id,
    )
    payload = BowlingMetrics(**_row_to_bowling(df.iloc[0])) if not df.empty else None
    return ApiResponse(
        data=payload,
        meta={
            "scope": prov_scope,
            "canonical_format": canonical_format,
            "gender": gender,
            "competition": competition,
            "season": season,
            "venue_id": clean_venue_id,
            "opponent_team_id": clean_opponent_id,
            "phase": phase,
            "include_super_over": include_super_over,
            "has_records": payload is not None,
        },
        provenance=load_provenance(prov_scope),
    )


def _prepare_dna_filters(
    player_id: str,
    scope: Optional[str],
    canonical_format: Optional[str],
    format_group: Optional[str],
    gender: Optional[str],
    competition: Optional[str],
    competition_tier: Optional[str],
    team_type: Optional[str],
    include_domestic: Optional[bool],
    venue_id: Optional[str],
    opponent_team_id: Optional[str],
) -> tuple[bool, Optional[str], str, Optional[str], Optional[str], pd.Series]:
    use_uni, _ = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    use_uni, clean_venue_id = validate_venue_filter(venue_id, use_uni=use_uni, scope=scope)
    use_uni, clean_opponent_id = validate_opponent_filter(opponent_team_id, use_uni=use_uni, scope=scope)
    eff_scope = "universal" if use_uni else scope
    prov_scope = "universal" if use_uni else "ipl"
    p_row = _load_player_or_404(player_id, universal=use_uni)
    return use_uni, eff_scope, prov_scope, clean_venue_id, clean_opponent_id, p_row


@router.get("/{player_id}/dna/batting", response_model=ApiResponse[BattingDNAProfile])
def get_player_batting_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[BattingDNAProfile]:
    """Return structured Phase D.2 Batting DNA profile (scoring, progression, consistency)."""
    _, eff_scope, prov_scope, clean_venue_id, clean_opponent_id, p_row = _prepare_dna_filters(
        player_id=player_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
    )
    profile, scans, cache_hit = build_batting_dna_profile(
        player_id=player_id,
        p_row=p_row,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue_id,
        opponent_team_id=clean_opponent_id,
        include_super_over=include_super_over,
    )
    return ApiResponse(
        data=profile,
        meta={
            "scope": prov_scope,
            "canonical_format": profile.canonical_format,
            "format_group": profile.format_group,
            "gender": profile.gender,
            "competition": competition,
            "season": season,
            "venue_id": clean_venue_id,
            "opponent_team_id": clean_opponent_id,
            "include_super_over": include_super_over,
            "data_status": profile.data_status,
            "scans_executed": scans,
            "cache_hit": cache_hit,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/{player_id}/dna/bowling", response_model=ApiResponse[BowlingDNAProfile])
def get_player_bowling_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[BowlingDNAProfile]:
    """Return structured Phase D.2 Bowling DNA profile (extras, phases, consistency)."""
    _, eff_scope, prov_scope, clean_venue_id, clean_opponent_id, p_row = _prepare_dna_filters(
        player_id=player_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
    )
    profile, scans, cache_hit = build_bowling_dna_profile(
        player_id=player_id,
        p_row=p_row,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue_id,
        opponent_team_id=clean_opponent_id,
        include_super_over=include_super_over,
    )
    return ApiResponse(
        data=profile,
        meta={
            "scope": prov_scope,
            "canonical_format": profile.canonical_format,
            "format_group": profile.format_group,
            "gender": profile.gender,
            "competition": competition,
            "season": season,
            "venue_id": clean_venue_id,
            "opponent_team_id": clean_opponent_id,
            "include_super_over": include_super_over,
            "data_status": profile.data_status,
            "scans_executed": scans,
            "cache_hit": cache_hit,
        },
        provenance=load_provenance(prov_scope),
    )


def _run_dna_profile_endpoint(
    builder: Callable[..., tuple[Any, int, bool]],
    player_id: str,
    scope: Optional[str],
    canonical_format: Optional[str],
    format_group: Optional[str],
    gender: Optional[str],
    competition: Optional[str],
    competition_tier: Optional[str],
    team_type: Optional[str],
    include_domestic: Optional[bool],
    season: Optional[str],
    venue_id: Optional[str],
    opponent_team_id: Optional[str],
    include_super_over: bool,
    **extra_kwargs: Any,
) -> ApiResponse[Any]:
    _, eff_scope, prov_scope, clean_venue_id, clean_opponent_id, p_row = _prepare_dna_filters(
        player_id=player_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
    )
    profile, scans, cache_hit = builder(
        player_id=player_id,
        p_row=p_row,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue_id,
        opponent_team_id=clean_opponent_id,
        include_super_over=include_super_over,
        **extra_kwargs,
    )
    return ApiResponse(
        data=profile,
        meta={
            "scope": prov_scope,
            "canonical_format": getattr(profile, "canonical_format", canonical_format),
            "format_group": getattr(profile, "format_group", format_group),
            "gender": getattr(profile, "gender", gender),
            "competition": competition,
            "season": season,
            "venue_id": clean_venue_id,
            "opponent_team_id": clean_opponent_id,
            "include_super_over": include_super_over,
            "data_status": profile.data_status,
            "scans_executed": scans,
            "cache_hit": cache_hit,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/{player_id}/dna/pressure", response_model=ApiResponse[PressureDNAProfile])
def get_player_pressure_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[PressureDNAProfile]:
    """Return Pressure DNA (chasing vs defending, high RRR, close matches, knockouts, final overs)."""
    return _run_dna_profile_endpoint(
        build_pressure_dna_profile,
        player_id,
        scope,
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


@router.get("/{player_id}/dna/opposition", response_model=ApiResponse[OppositionDNAProfile])
def get_player_opposition_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[OppositionDNAProfile]:
    """Return format-isolated batting and bowling splits by canonical opponent team."""
    return _run_dna_profile_endpoint(
        build_opposition_dna_profile,
        player_id,
        scope,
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


@router.get("/{player_id}/dna/venues", response_model=ApiResponse[VenueDNAProfile])
def get_player_venue_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[VenueDNAProfile]:
    """Return format-isolated batting and bowling splits across canonical cricket venues."""
    return _run_dna_profile_endpoint(
        build_venue_dna_profile,
        player_id,
        scope,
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


@router.get("/{player_id}/dna/evolution", response_model=ApiResponse[CareerEvolutionProfile])
def get_player_career_evolution_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[CareerEvolutionProfile]:
    """Return chronological year-wise and season-wise format-isolated career progression."""
    return _run_dna_profile_endpoint(
        build_career_evolution_profile,
        player_id,
        scope,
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


@router.get("/{player_id}/dna/archetypes", response_model=ApiResponse[PlayerArchetypesProfile])
def get_player_archetypes_dna(
    player_id: str,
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[PlayerArchetypesProfile]:
    """Return transparent heuristic batting/bowling role archetypes with supporting metrics."""
    return _run_dna_profile_endpoint(
        build_player_archetypes_profile,
        player_id,
        scope,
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


@router.get("/{player_id}/dna/similarity", response_model=ApiResponse[PlayerSimilarityProfile])
def get_player_similarity_dna(
    player_id: str,
    role: Literal["batting", "bowling"] = Query(default="batting"),
    limit: int = Query(default=10, ge=1, le=25),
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
) -> ApiResponse[PlayerSimilarityProfile]:
    """Return normalized peer similarity rankings within the same format, gender, and role."""
    return _run_dna_profile_endpoint(
        build_player_similarity_profile,
        player_id,
        scope,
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
        role=role,
        limit=limit,
    )
