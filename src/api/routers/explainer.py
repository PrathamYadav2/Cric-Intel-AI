"""Format-aware Decision Explainer API endpoints (`/api/v1/explainer`)."""

from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.api.filters import (
    CompetitionTierParam,
    FormatGroupParam,
    FormatParam,
    GenderParam,
    PhaseParam,
    ScopeParam,
    TeamTypeParam,
)
from src.api.routers.practice import get_db_path
from src.api.schemas import ApiResponse
from src.services.explainer import (
    DecisionExplanation,
    explain_matchup,
    explain_player,
    explain_strategy,
    explain_team,
    explain_venue,
)
from src.services.explainer_decisions import (
    HistoricalReviewRequest,
    HistoricalReviewResponse,
    MatchDecisionExplainRequest,
    MatchDecisionExplainResponse,
    PredictionExplainRequest,
    PredictionExplainResponse,
    explain_historical_review,
    explain_match_decision,
    explain_prediction_decision,
)

router = APIRouter(prefix="/explainer", tags=["explainer"])


class _UniversalFilterMixin(BaseModel):
    """Optional universal scope and format/competition filters."""

    scope: Optional[ScopeParam] = None
    canonical_format: Optional[FormatParam] = None
    format_group: Optional[FormatGroupParam] = None
    gender: Optional[GenderParam] = None
    competition: Optional[str] = None
    competition_tier: Optional[CompetitionTierParam] = None
    team_type: Optional[TeamTypeParam] = None
    include_domestic: Optional[bool] = None


class PlayerExplainRequest(_UniversalFilterMixin):
    """Request body for player explanation."""

    player_id: str = Field(min_length=1)
    role: Literal["auto", "batting", "bowling"] = "auto"
    season: Optional[str] = None
    venue_id: Optional[str] = None
    phase: Optional[PhaseParam] = None
    include_super_over: bool = False
    question: Optional[str] = Field(default=None, max_length=300)


class MatchupExplainRequest(_UniversalFilterMixin):
    """Request body for batter-vs-bowler matchup explanation."""

    batter_id: str = Field(min_length=1)
    bowler_id: str = Field(min_length=1)
    season: Optional[str] = None
    venue_id: Optional[str] = None
    phase: Optional[PhaseParam] = None
    include_super_over: bool = False
    question: Optional[str] = Field(default=None, max_length=300)


class TeamExplainRequest(_UniversalFilterMixin):
    """Request body for team explanation."""

    team_id: str = Field(min_length=1)
    season: Optional[str] = None
    question: Optional[str] = Field(default=None, max_length=300)


class VenueExplainRequest(_UniversalFilterMixin):
    """Request body for venue explanation."""

    venue_id: str = Field(min_length=1)
    season: Optional[str] = None
    question: Optional[str] = Field(default=None, max_length=300)


class StrategyExplainRequest(BaseModel):
    """Request body for tactical strategy plan explanation."""

    plan_id: int = Field(ge=1)
    question: Optional[str] = Field(default=None, max_length=300)


@router.post("/player", response_model=ApiResponse[DecisionExplanation])
def post_explain_player(payload: PlayerExplainRequest) -> ApiResponse[DecisionExplanation]:
    """Explain a player's batting/bowling profile from format-aware Phase 3 analytics."""
    res = explain_player(**payload.model_dump())
    return ApiResponse(data=res, meta={"topic": "player"}, provenance=res.provenance)


@router.post("/matchup", response_model=ApiResponse[DecisionExplanation])
def post_explain_matchup(payload: MatchupExplainRequest) -> ApiResponse[DecisionExplanation]:
    """Explain a batter-vs-bowler matchup with format-aware sample-size cautions."""
    res = explain_matchup(**payload.model_dump())
    return ApiResponse(data=res, meta={"topic": "matchup"}, provenance=res.provenance)


@router.post("/team", response_model=ApiResponse[DecisionExplanation])
def post_explain_team(payload: TeamExplainRequest) -> ApiResponse[DecisionExplanation]:
    """Explain a team's win/draw percentage and phase trends."""
    res = explain_team(**payload.model_dump())
    return ApiResponse(data=res, meta={"topic": "team"}, provenance=res.provenance)


@router.post("/venue", response_model=ApiResponse[DecisionExplanation])
def post_explain_venue(payload: VenueExplainRequest) -> ApiResponse[DecisionExplanation]:
    """Explain venue scoring and chasing/result trends across formats."""
    res = explain_venue(**payload.model_dump())
    return ApiResponse(data=res, meta={"topic": "venue"}, provenance=res.provenance)


@router.post("/strategy", response_model=ApiResponse[DecisionExplanation])
def post_explain_strategy(
    payload: StrategyExplainRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[DecisionExplanation]:
    """Explain a saved Tactical Strategy Lab plan with linked historical context."""
    res = explain_strategy(plan_id=payload.plan_id, db_path=db_path, question=payload.question)
    return ApiResponse(data=res, meta={"topic": "strategy"}, provenance=res.provenance)


@router.post("/prediction", response_model=ApiResponse[PredictionExplainResponse])
def post_explain_prediction(
    payload: PredictionExplainRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PredictionExplainResponse]:
    """Explain calibrated Phase 5 predictions using exact closed-form H.2 feature attributions."""
    res = explain_prediction_decision(payload, db_path=db_path)
    return ApiResponse(
        data=res,
        meta={"topic": "prediction", "canonical_format": res.attribution_result.canonical_format, "gender": res.attribution_result.gender},
        provenance=res.provenance,
    )


@router.post("/match-decision", response_model=ApiResponse[MatchDecisionExplainResponse])
def post_explain_match_decision(
    payload: MatchDecisionExplainRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[MatchDecisionExplainResponse]:
    """Explain a tactical match decision synthesizing Modules 2–5 and H.2 attributions."""
    res = explain_match_decision(payload, db_path=db_path)
    return ApiResponse(
        data=res,
        meta={
            "topic": "match_decision",
            "decision_type": res.decision_type,
            "is_heuristic_proxy": res.is_heuristic_proxy,
        },
        provenance=res.provenance,
    )


@router.post("/historical-review", response_model=ApiResponse[HistoricalReviewResponse])
def post_explain_historical_review(
    payload: HistoricalReviewRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[HistoricalReviewResponse]:
    """Audit a completed historical match from a leak-free pre-outcome checkpoint."""
    res = explain_historical_review(payload, db_path=db_path)
    return ApiResponse(
        data=res,
        meta={
            "topic": "historical_review",
            "match_id": res.match_id,
            "checkpoint_balls": res.checkpoint_state["checkpoint_balls"],
        },
        provenance=res.provenance,
    )
