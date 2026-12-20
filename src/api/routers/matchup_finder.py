"""Tactical Matchup Finder & Confidence Engine API endpoints (`/api/v1/matchup-finder`)."""

from typing import Optional

from fastapi import APIRouter, Query

from src.analytics.matchup_context import MAX_MATRIX_PLAYERS
from src.analytics.matchup_rules import (
    AlternativeMatchupsResponse,
    AlternativeRole,
    AttackIntelligenceResponse,
    DuelIntelligenceResponse,
    LineupIntelligenceResponse,
    MatrixIntelligenceResponse,
    build_alternative_matchups,
    build_attack_intelligence,
    build_duel_intelligence,
    build_lineup_intelligence,
    build_matrix_intelligence,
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
    validate_opponent_filter,
    validate_venue_filter,
)
from src.api.schemas import ApiResponse, AppHTTPException, load_provenance

router = APIRouter(prefix="/matchup-finder", tags=["matchup-finder"])


def _clean_required_id(raw_id: str, field_name: str) -> str:
    cleaned = raw_id.strip()
    if not cleaned:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_PLAYER_ID",
            message=f"{field_name} must be a non-empty canonical identifier.",
        )
    return cleaned


def _parse_player_csv(
    raw_csv: Optional[str],
    field_name: str,
    *,
    max_items: int = MAX_MATRIX_PLAYERS,
) -> Optional[list[str]]:
    """Parse and validate a comma-separated canonical player_id list (<= 11, unique, non-empty)."""
    if raw_csv is None:
        return None
    tokens = [tok.strip() for tok in raw_csv.split(",") if tok.strip()]
    if not tokens:
        raise AppHTTPException(
            status_code=400,
            code="EMPTY_LINEUP",
            message=f"{field_name} must contain at least one canonical player_id.",
        )
    if len(tokens) > max_items:
        raise AppHTTPException(
            status_code=400,
            code="MATRIX_LIMIT_EXCEEDED",
            message=f"{field_name} supports at most {max_items} players per request (received {len(tokens)}).",
        )
    if len(tokens) != len(set(tokens)):
        raise AppHTTPException(
            status_code=400,
            code="DUPLICATE_PLAYER_IDS",
            message=f"{field_name} contains duplicate player_id values.",
        )
    return tokens


def _prepare_matchup_filters(
    *,
    scope: Optional[str],
    canonical_format: Optional[str],
    format_group: Optional[str],
    gender: Optional[str],
    competition: Optional[str],
    competition_tier: Optional[str],
    team_type: Optional[str],
    include_domestic: Optional[bool],
    phase: Optional[str],
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
) -> tuple[bool, Optional[str], str, Optional[str], Optional[str]]:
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
    return use_uni, eff_scope, prov_scope, clean_venue_id, clean_opponent_id


@router.get("/duel", response_model=ApiResponse[DuelIntelligenceResponse])
def get_matchup_duel(
    batter_id: str = Query(..., min_length=1),
    bowler_id: str = Query(..., min_length=1),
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
    opponent_team_id: Optional[str] = Query(default=None),
    include_super_over: bool = Query(default=False),
    history_limit: int = Query(default=50, ge=1, le=200),
) -> ApiResponse[DuelIntelligenceResponse]:
    """Return observed H2H duel metrics, sample-gated verdict, phase/chasing splits, and venue comparison."""
    clean_batter = _clean_required_id(batter_id, "batter_id")
    clean_bowler = _clean_required_id(bowler_id, "bowler_id")
    if clean_batter == clean_bowler:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_MATCHUP_PLAYERS",
            message="batter_id and bowler_id must be different canonical players.",
        )

    _, eff_scope, prov_scope, clean_venue, clean_opp = _prepare_matchup_filters(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
        venue_id=venue_id,
        opponent_team_id=opponent_team_id,
    )
    duel = build_duel_intelligence(
        clean_batter,
        clean_bowler,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue,
        phase=phase,
        opponent_team_id=clean_opp,
        include_super_over=include_super_over,
        history_limit=history_limit,
    )
    return ApiResponse(
        data=duel,
        meta={
            "scope": duel.scope,
            "canonical_format": duel.canonical_format,
            "format_group": duel.format_group,
            "gender": duel.gender,
            "balls_per_over": duel.balls_per_over,
            "data_status": duel.data_status,
            "verdict_status": duel.verdict.status,
            "confidence_score": duel.verdict.confidence_score,
            "sr_shrinkage_enabled": duel.verdict.shrunk_estimate_is_enabled,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/bowler-vs-lineup", response_model=ApiResponse[LineupIntelligenceResponse])
def get_bowler_vs_lineup(
    bowler_id: str = Query(..., min_length=1),
    batter_ids: Optional[str] = Query(
        default=None,
        description="Comma-separated canonical batter player IDs (1..11).",
    ),
    batting_team_id: Optional[str] = Query(default=None),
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
) -> ApiResponse[LineupIntelligenceResponse]:
    """Evaluate a bowler against a batting lineup or team's active batters (max 11)."""
    clean_bowler = _clean_required_id(bowler_id, "bowler_id")
    parsed_batters = _parse_player_csv(batter_ids, "batter_ids", max_items=MAX_MATRIX_PLAYERS)
    clean_team = batting_team_id.strip() if batting_team_id and batting_team_id.strip() else None
    if parsed_batters is None and clean_team is None:
        raise AppHTTPException(
            status_code=400,
            code="MATCHUP_PLAYERS_REQUIRED",
            message="Provide `batter_ids` or `batting_team_id` to evaluate bowler-vs-lineup.",
        )

    _, eff_scope, prov_scope, clean_venue, _ = _prepare_matchup_filters(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
        venue_id=venue_id,
    )
    lineup = build_lineup_intelligence(
        clean_bowler,
        batter_ids=parsed_batters,
        batting_team_id=clean_team,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue,
        phase=phase,
        include_super_over=include_super_over,
    )
    return ApiResponse(
        data=lineup,
        meta={
            "scope": lineup.scope,
            "canonical_format": lineup.canonical_format,
            "format_group": lineup.format_group,
            "gender": lineup.gender,
            "balls_per_over": lineup.balls_per_over,
            "batters_evaluated": lineup.batters_evaluated,
            "assessments_count": len(lineup.assessments),
            "suppressed_count": len(lineup.suppressed_assessments),
            "data_status": lineup.data_status,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/batter-vs-attack", response_model=ApiResponse[AttackIntelligenceResponse])
def get_batter_vs_attack(
    batter_id: str = Query(..., min_length=1),
    bowler_ids: Optional[str] = Query(
        default=None,
        description="Comma-separated canonical bowler player IDs (1..11).",
    ),
    bowling_team_id: Optional[str] = Query(default=None),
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
) -> ApiResponse[AttackIntelligenceResponse]:
    """Evaluate a batter against an opposing bowling attack or team's active bowlers (max 11)."""
    clean_batter = _clean_required_id(batter_id, "batter_id")
    parsed_bowlers = _parse_player_csv(bowler_ids, "bowler_ids", max_items=MAX_MATRIX_PLAYERS)
    clean_team = bowling_team_id.strip() if bowling_team_id and bowling_team_id.strip() else None
    if parsed_bowlers is None and clean_team is None:
        raise AppHTTPException(
            status_code=400,
            code="MATCHUP_PLAYERS_REQUIRED",
            message="Provide `bowler_ids` or `bowling_team_id` to evaluate batter-vs-attack.",
        )

    _, eff_scope, prov_scope, clean_venue, _ = _prepare_matchup_filters(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
        venue_id=venue_id,
    )
    attack = build_attack_intelligence(
        clean_batter,
        bowler_ids=parsed_bowlers,
        bowling_team_id=clean_team,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue,
        phase=phase,
        include_super_over=include_super_over,
    )
    return ApiResponse(
        data=attack,
        meta={
            "scope": attack.scope,
            "canonical_format": attack.canonical_format,
            "format_group": attack.format_group,
            "gender": attack.gender,
            "balls_per_over": attack.balls_per_over,
            "bowlers_evaluated": attack.bowlers_evaluated,
            "assessments_count": len(attack.assessments),
            "suppressed_count": len(attack.suppressed_assessments),
            "data_status": attack.data_status,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/alternatives", response_model=ApiResponse[AlternativeMatchupsResponse])
def get_alternative_matchups(
    target_player_id: str = Query(..., min_length=1),
    role: AlternativeRole = Query(default="find_bowlers_for_batter"),
    candidate_team_id: Optional[str] = Query(default=None),
    candidate_ids: Optional[str] = Query(
        default=None,
        description="Optional comma-separated candidate player IDs (1..11).",
    ),
    exclude_player_id: Optional[str] = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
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
) -> ApiResponse[AlternativeMatchupsResponse]:
    """Rank evidence-backed alternative bowlers or batters for a target player."""
    clean_target = _clean_required_id(target_player_id, "target_player_id")
    parsed_candidates = _parse_player_csv(candidate_ids, "candidate_ids", max_items=MAX_MATRIX_PLAYERS)
    clean_team = candidate_team_id.strip() if candidate_team_id and candidate_team_id.strip() else None
    clean_exclude = exclude_player_id.strip() if exclude_player_id and exclude_player_id.strip() else None

    _, eff_scope, prov_scope, clean_venue, _ = _prepare_matchup_filters(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
        venue_id=venue_id,
    )
    alts = build_alternative_matchups(
        clean_target,
        role=role,
        candidate_team_id=clean_team,
        candidate_ids=parsed_candidates,
        exclude_player_id=clean_exclude,
        limit=limit,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue,
        phase=phase,
        include_super_over=include_super_over,
    )
    return ApiResponse(
        data=alts,
        meta={
            "scope": alts.scope,
            "canonical_format": alts.canonical_format,
            "format_group": alts.format_group,
            "gender": alts.gender,
            "balls_per_over": alts.balls_per_over,
            "alternatives_count": len(alts.alternatives),
            "suppressed_count": len(alts.suppressed_alternatives),
            "shrinkage_policy_status": alts.shrinkage_policy_status,
            "data_status": alts.data_status,
        },
        provenance=load_provenance(prov_scope),
    )


@router.get("/matrix", response_model=ApiResponse[MatrixIntelligenceResponse])
def get_matchup_matrix(
    batter_ids: Optional[str] = Query(
        default=None,
        description="Comma-separated canonical batter player IDs (1..11).",
    ),
    bowler_ids: Optional[str] = Query(
        default=None,
        description="Comma-separated canonical bowler player IDs (1..11).",
    ),
    batting_team_id: Optional[str] = Query(default=None),
    bowling_team_id: Optional[str] = Query(default=None),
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
) -> ApiResponse[MatrixIntelligenceResponse]:
    """Return bounded <= 11x11 Batter x Bowler matchup matrix with sample-gated highlights."""
    parsed_batters = _parse_player_csv(batter_ids, "batter_ids", max_items=MAX_MATRIX_PLAYERS)
    parsed_bowlers = _parse_player_csv(bowler_ids, "bowler_ids", max_items=MAX_MATRIX_PLAYERS)
    clean_bat_team = batting_team_id.strip() if batting_team_id and batting_team_id.strip() else None
    clean_bowl_team = bowling_team_id.strip() if bowling_team_id and bowling_team_id.strip() else None

    if parsed_batters is None and clean_bat_team is None:
        raise AppHTTPException(
            status_code=400,
            code="MATCHUP_PLAYERS_REQUIRED",
            message="Provide `batter_ids` or `batting_team_id` for the matrix rows.",
        )
    if parsed_bowlers is None and clean_bowl_team is None:
        raise AppHTTPException(
            status_code=400,
            code="MATCHUP_PLAYERS_REQUIRED",
            message="Provide `bowler_ids` or `bowling_team_id` for the matrix columns.",
        )

    _, eff_scope, prov_scope, clean_venue, _ = _prepare_matchup_filters(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
        venue_id=venue_id,
    )
    matrix = build_matrix_intelligence(
        batter_ids=parsed_batters,
        bowler_ids=parsed_bowlers,
        batting_team_id=clean_bat_team,
        bowling_team_id=clean_bowl_team,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=clean_venue,
        phase=phase,
        include_super_over=include_super_over,
    )
    return ApiResponse(
        data=matrix,
        meta={
            "scope": matrix.scope,
            "canonical_format": matrix.canonical_format,
            "format_group": matrix.format_group,
            "gender": matrix.gender,
            "balls_per_over": matrix.balls_per_over,
            "batters_count": len(matrix.batters),
            "bowlers_count": len(matrix.bowlers),
            "cells_count": len(matrix.cells),
            "data_status": matrix.data_status,
        },
        provenance=load_provenance(prov_scope),
    )
