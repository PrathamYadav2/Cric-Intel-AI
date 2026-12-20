"""Format-aware Personal Cricket Coach API endpoints (`/api/v1/coaching`)."""

from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from src.api.filters import (
    CompetitionTierParam,
    FormatGroupParam,
    FormatParam,
    GenderParam,
    ScopeParam,
    TeamTypeParam,
)
from src.api.routers.practice import get_db_path
from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    PaginationMeta,
    load_provenance,
)
from src.services import sqlite_store
from src.services.coaching import (
    CoachingGoalsCommitRequest,
    CoachingGoalsCommitResult,
    CoachingProfileOut,
    CoachingProfilePayload,
    CoachingRoadmapCreateRequest,
    CoachingRoadmapStatus,
    CoachingRoadmapUpdatePayload,
    CuratedDrill,
    DevelopmentRoadmap,
    PersonalAssessmentResponse,
    PlayerCoachingPlan,
    PracticeProgressSummary,
    SavedCoachingRoadmapOut,
    build_player_coaching,
    build_practice_progress,
    commit_coaching_goals_service,
    create_or_persist_roadmap_service,
    get_assessment_with_practice_bridge,
    list_curated_drills,
    list_saved_roadmaps_service,
    save_coaching_profile_service,
    update_saved_roadmap_service,
)

router = APIRouter(prefix="/coaching", tags=["coaching"])


class CoachingRoadmapCreateResponse(BaseModel):
    """Response payload for generating and optionally persisting a development roadmap."""

    roadmap: DevelopmentRoadmap
    saved_roadmap: Optional[SavedCoachingRoadmapOut] = None
    persisted: bool
    duplicate_prevented: bool = False


@router.get("/drills", response_model=ApiResponse[list[CuratedDrill]])
def get_coaching_drills(
    skill_category: Optional[
        Literal["batting", "bowling", "fielding", "wicketkeeping", "pressure"]
    ] = Query(default=None),
    phase: Optional[Literal["powerplay", "middle", "death", "new_ball", "all"]] = Query(default=None),
    format_focus: Optional[Literal["all", "T20", "ODI_LA", "Test_FC", "limited_overs"]] = Query(default=None),
    role: Optional[Literal["batter", "bowler", "all_rounder", "wicketkeeper_batter", "all"]] = Query(default=None),
    difficulty: Optional[Literal["foundational", "intermediate", "advanced"]] = Query(default=None),
) -> ApiResponse[list[CuratedDrill]]:
    """List curated non-medical cricket skill drills filtered by category, phase, format, role, or difficulty."""
    drills = list_curated_drills(
        skill_category=skill_category,
        phase=phase,
        format_focus=format_focus,
        role=role,
        difficulty=difficulty,
    )
    return ApiResponse(
        data=drills,
        meta={"total": len(drills), "advice_type": "curated_general"},
        provenance=load_provenance(),
    )


@router.get("/progress", response_model=ApiResponse[PracticeProgressSummary])
def get_coaching_progress(
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeProgressSummary]:
    """Summarize practice sessions, drill target progress, and goals from SQLite."""
    summary = build_practice_progress(db_path)
    return ApiResponse(
        data=summary,
        meta={"has_history": summary.has_history},
        provenance=summary.provenance,
    )


@router.get("/player/{player_id}", response_model=ApiResponse[PlayerCoachingPlan])
def get_player_coaching(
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
) -> ApiResponse[PlayerCoachingPlan]:
    """Generate rule-based format-aware batting and bowling skill recommendations."""
    plan = build_player_coaching(
        player_id=player_id,
        focus="all",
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
    return ApiResponse(
        data=plan,
        meta={"recommendations_count": len(plan.recommendations), "season": season, "scope": plan.scope},
        provenance=plan.provenance,
    )


@router.get("/player/{player_id}/batting", response_model=ApiResponse[PlayerCoachingPlan])
def get_player_batting_coaching(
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
) -> ApiResponse[PlayerCoachingPlan]:
    """Generate batting-only format-aware curated skill recommendations."""
    plan = build_player_coaching(
        player_id=player_id,
        focus="batting",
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
    return ApiResponse(
        data=plan,
        meta={"recommendations_count": len(plan.recommendations), "season": season, "scope": plan.scope},
        provenance=plan.provenance,
    )


@router.get("/player/{player_id}/bowling", response_model=ApiResponse[PlayerCoachingPlan])
def get_player_bowling_coaching(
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
) -> ApiResponse[PlayerCoachingPlan]:
    """Generate bowling-only format-aware curated skill recommendations."""
    plan = build_player_coaching(
        player_id=player_id,
        focus="bowling",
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
    return ApiResponse(
        data=plan,
        meta={"recommendations_count": len(plan.recommendations), "season": season, "scope": plan.scope},
        provenance=plan.provenance,
    )


# --- Phase I.3 Endpoints ---


@router.get("/assessment/{player_id}", response_model=ApiResponse[PersonalAssessmentResponse])
def get_personal_coach_assessment(
    player_id: str,
    profile_id: Optional[int] = Query(default=None, ge=1),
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
    include_cohort_comparison: bool = Query(default=True),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PersonalAssessmentResponse]:
    """Return single-scan Personal Cricket Coach assessment with cohort Z-scores and Module 8 feedback."""
    result = get_assessment_with_practice_bridge(
        player_id,
        db_path=db_path,
        profile_id=profile_id,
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
        include_cohort_comparison=include_cohort_comparison,
    )
    return ApiResponse(
        data=result,
        meta={
            "role": result.role_classification.role,
            "data_status": result.data_status,
            "scans_executed": result.scans_executed,
            "cache_hit": result.cache_hit,
            "scope": result.scope,
        },
        provenance=result.provenance,
    )


@router.post("/roadmap", response_model=ApiResponse[CoachingRoadmapCreateResponse])
def create_coaching_roadmap(
    payload: CoachingRoadmapCreateRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[CoachingRoadmapCreateResponse]:
    """Generate a personalized coaching roadmap and optionally persist it without duplicates."""
    roadmap, saved = create_or_persist_roadmap_service(db_path, payload)
    dup = bool(saved.duplicate_prevented) if saved is not None else False
    return ApiResponse(
        data=CoachingRoadmapCreateResponse(
            roadmap=roadmap,
            saved_roadmap=saved,
            persisted=saved is not None,
            duplicate_prevented=dup,
        ),
        meta={
            "persisted": saved is not None,
            "duplicate_prevented": dup,
            "roadmap_id": saved.id if saved is not None else None,
            "milestones_count": len(roadmap.measurable_milestones),
        },
        provenance=roadmap.provenance,
    )


@router.get("/roadmaps", response_model=ApiResponse[list[SavedCoachingRoadmapOut]])
def list_coaching_roadmaps(
    player_id: Optional[str] = Query(default=None),
    profile_id: Optional[int] = Query(default=None, ge=1),
    canonical_format: Optional[FormatParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    status: Optional[CoachingRoadmapStatus] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[SavedCoachingRoadmapOut]]:
    """List saved coaching roadmaps from SQLite with optional player, format, gender, and status filters."""
    items, total = list_saved_roadmaps_service(
        db_path,
        player_id=player_id,
        profile_id=profile_id,
        canonical_format=canonical_format,
        gender=gender,
        status=status,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        data=items,
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(),
    )


@router.patch("/roadmaps/{roadmap_id}", response_model=ApiResponse[SavedCoachingRoadmapOut])
def update_coaching_roadmap(
    roadmap_id: int,
    payload: CoachingRoadmapUpdatePayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[SavedCoachingRoadmapOut]:
    """Update status, title, or milestone completion states on a saved coaching roadmap."""
    updated = update_saved_roadmap_service(db_path, roadmap_id, payload)
    return ApiResponse(
        data=updated,
        meta={"roadmap_id": updated.id, "status": updated.status},
        provenance=load_provenance(),
    )


@router.delete("/roadmaps/{roadmap_id}", response_model=ApiResponse[dict[str, int]])
def delete_coaching_roadmap(
    roadmap_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a saved coaching roadmap by ID."""
    if not sqlite_store.delete_coaching_roadmap(db_path, roadmap_id):
        raise AppHTTPException(
            status_code=404,
            code="ROADMAP_NOT_FOUND",
            message=f"Coaching roadmap '{roadmap_id}' was not found.",
        )
    return ApiResponse(
        data={"deleted_roadmap_id": roadmap_id},
        meta=None,
        provenance=load_provenance(),
    )


@router.post("/profile", response_model=ApiResponse[CoachingProfileOut])
def save_coaching_profile(
    payload: CoachingProfilePayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[CoachingProfileOut]:
    """Create or update a manual coaching profile (no duplicate profile fingerprints)."""
    saved = save_coaching_profile_service(db_path, payload)
    return ApiResponse(
        data=saved,
        meta={"profile_id": saved.id, "created": saved.created},
        provenance=load_provenance(),
    )


@router.get("/profiles", response_model=ApiResponse[list[CoachingProfileOut]])
def list_coaching_profiles(
    linked_player_id: Optional[str] = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[CoachingProfileOut]]:
    """List manual coaching profiles stored in SQLite."""
    rows = sqlite_store.list_coaching_profiles(db_path, linked_player_id=linked_player_id)
    out = [CoachingProfileOut(**r, created=False) for r in rows]
    return ApiResponse(
        data=out,
        meta={"total": len(out)},
        provenance=load_provenance(),
    )


@router.get("/profile/{profile_id}", response_model=ApiResponse[CoachingProfileOut])
def get_coaching_profile(
    profile_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[CoachingProfileOut]:
    """Fetch a single coaching profile by ID."""
    row = sqlite_store.get_coaching_profile(db_path, profile_id)
    if row is None:
        raise AppHTTPException(
            status_code=404,
            code="PROFILE_NOT_FOUND",
            message=f"Coaching profile '{profile_id}' was not found.",
        )
    return ApiResponse(
        data=CoachingProfileOut(**row, created=False),
        meta={"profile_id": profile_id},
        provenance=load_provenance(),
    )


@router.delete("/profile/{profile_id}", response_model=ApiResponse[dict[str, int]])
def delete_coaching_profile(
    profile_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a coaching profile (cascades to owned coaching roadmaps)."""
    if not sqlite_store.delete_coaching_profile(db_path, profile_id):
        raise AppHTTPException(
            status_code=404,
            code="PROFILE_NOT_FOUND",
            message=f"Coaching profile '{profile_id}' was not found.",
        )
    return ApiResponse(
        data={"deleted_profile_id": profile_id},
        meta=None,
        provenance=load_provenance(),
    )


@router.post("/goals/commit", response_model=ApiResponse[CoachingGoalsCommitResult])
def commit_coaching_goals(
    payload: CoachingGoalsCommitRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[CoachingGoalsCommitResult]:
    """Commit generated coaching goals atomically into SQLite user_goals (Module 8 Practice Tracker)."""
    res = commit_coaching_goals_service(db_path, payload)
    return ApiResponse(
        data=res,
        meta={
            "committed_count": res.committed_count,
            "skipped_duplicate_count": res.skipped_duplicate_count,
            "starter_session_id": res.starter_session["id"] if res.starter_session else None,
        },
        provenance=load_provenance(),
    )
