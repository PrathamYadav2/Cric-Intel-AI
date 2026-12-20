"""Tactical Strategy Lab API endpoints (`/api/v1/strategy`) backed by SQLite & Modules 3–6."""

from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator

from src.api.routers.practice import get_db_path
from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    PaginationMeta,
    load_provenance,
)
from src.services import sqlite_store
from src.services.strategy_lab import (
    PlanComparisonResponse,
    StrategyWorkspaceAssembleRequest,
    StrategyWorkspaceAssembleResponse,
    assemble_tactical_workspace,
    compare_tactical_plans,
)

router = APIRouter(prefix="/strategy", tags=["strategy_lab"])

PlanStatus = Literal["draft", "active", "completed", "archived"]


class TacticalPlanPayload(BaseModel):
    """Request payload for creating or updating a tactical strategy plan."""

    title: str = Field(min_length=1, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    plan_type: str = Field(min_length=1, max_length=80)
    match_format: str = Field(default="T20", min_length=1, max_length=30)
    gender: Optional[Literal["male", "female"]] = None
    competition: Optional[str] = Field(default=None, max_length=120)
    team_id: Optional[str] = Field(default=None, max_length=60)
    opponent_team_id: Optional[str] = Field(default=None, max_length=60)
    venue_id: Optional[str] = Field(default=None, max_length=60)
    season: Optional[str] = Field(default=None, max_length=20)
    plan_data: dict[str, Any]
    status: PlanStatus = "draft"
    change_summary: Optional[str] = Field(default=None, max_length=240)

    @field_validator("title", "plan_type", "match_format")
    @classmethod
    def _check_non_empty(cls, v: str, info: Any) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError(f"{info.field_name} must not be empty.")
        return stripped


class TacticalPlanOut(BaseModel):
    """Serialized tactical strategy plan record."""

    id: int
    title: str
    description: Optional[str] = None
    plan_type: str
    match_format: str
    gender: Optional[str] = None
    competition: Optional[str] = None
    team_id: Optional[str] = None
    opponent_team_id: Optional[str] = None
    venue_id: Optional[str] = None
    season: Optional[str] = None
    plan_data: dict[str, Any]
    status: str
    revision_number: int = 1
    parent_plan_id: Optional[int] = None
    created_at: str
    updated_at: str


class TacticalPlanDuplicatePayload(BaseModel):
    """Optional overrides when cloning an existing tactical plan."""

    title: Optional[str] = Field(default=None, max_length=150)
    status: PlanStatus = "draft"


class TacticalPlanRevisionOut(BaseModel):
    """Immutable historical snapshot of a tactical plan."""

    id: int
    plan_id: int
    revision_number: int
    title: str
    description: Optional[str] = None
    plan_type: str
    match_format: str
    gender: Optional[str] = None
    competition: Optional[str] = None
    team_id: Optional[str] = None
    opponent_team_id: Optional[str] = None
    venue_id: Optional[str] = None
    season: Optional[str] = None
    status: str
    plan_data: dict[str, Any]
    change_summary: Optional[str] = None
    created_at: str


@router.post("/plans", status_code=201, response_model=ApiResponse[TacticalPlanOut])
def create_plan(
    payload: TacticalPlanPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TacticalPlanOut]:
    """Create a new tactical strategy plan and record v1 revision."""
    data = payload.model_dump()
    if data.get("change_summary") is None:
        data["change_summary"] = "Initial plan created"
    created = sqlite_store.create_tactical_plan(db_path=db_path, **data)
    return ApiResponse(
        data=TacticalPlanOut(**created),
        meta={"plan_id": created["id"], "revision_number": created.get("revision_number", 1)},
        provenance=load_provenance(),
    )


@router.get("/plans", response_model=ApiResponse[list[TacticalPlanOut]])
def list_plans(
    status: Optional[PlanStatus] = Query(default=None),
    plan_type: Optional[str] = Query(default=None),
    match_format: Optional[str] = Query(default=None),
    season: Optional[str] = Query(default=None),
    gender: Optional[Literal["male", "female"]] = Query(default=None),
    competition: Optional[str] = Query(default=None),
    team_id: Optional[str] = Query(default=None),
    opponent_team_id: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[TacticalPlanOut]]:
    """List tactical strategy plans with optional filtering and pagination."""
    rows, total = sqlite_store.list_tactical_plans(
        db_path=db_path,
        status=status,
        plan_type=plan_type,
        match_format=match_format,
        season=season,
        gender=gender,
        competition=competition,
        team_id=team_id,
        opponent_team_id=opponent_team_id,
        q=q,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        data=[TacticalPlanOut(**r) for r in rows],
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(),
    )


@router.get("/plans/compare", response_model=ApiResponse[PlanComparisonResponse])
def compare_plans_endpoint(
    left_id: int = Query(ge=1),
    right_id: int = Query(ge=1),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PlanComparisonResponse]:
    """Compare two saved tactical plans side by side."""
    res = compare_tactical_plans(db_path=db_path, left_id=left_id, right_id=right_id)
    return ApiResponse(
        data=res,
        meta={"left_id": left_id, "right_id": right_id},
        provenance=load_provenance(),
    )


@router.get("/plans/{plan_id}", response_model=ApiResponse[TacticalPlanOut])
def get_plan(
    plan_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TacticalPlanOut]:
    """Retrieve a single tactical plan by ID."""
    row = sqlite_store.get_tactical_plan(db_path, plan_id)
    if row is None:
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )
    return ApiResponse(
        data=TacticalPlanOut(**row),
        meta={"plan_id": plan_id},
        provenance=load_provenance(),
    )


@router.put("/plans/{plan_id}", response_model=ApiResponse[TacticalPlanOut])
def update_plan(
    plan_id: int,
    payload: TacticalPlanPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TacticalPlanOut]:
    """Update an existing tactical strategy plan and record next revision snapshot."""
    data = payload.model_dump()
    if data.get("change_summary") is None:
        data["change_summary"] = "Plan updated"
    updated = sqlite_store.update_tactical_plan(db_path=db_path, plan_id=plan_id, **data)
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )
    return ApiResponse(
        data=TacticalPlanOut(**updated),
        meta={"plan_id": plan_id, "revision_number": updated.get("revision_number", 1)},
        provenance=load_provenance(),
    )


@router.post("/plans/{plan_id}/duplicate", status_code=201, response_model=ApiResponse[TacticalPlanOut])
def duplicate_plan(
    plan_id: int,
    payload: Optional[TacticalPlanDuplicatePayload] = None,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TacticalPlanOut]:
    """Duplicate an existing tactical strategy plan into a new editable plan."""
    opts = payload or TacticalPlanDuplicatePayload()
    cloned = sqlite_store.duplicate_tactical_plan(
        db_path=db_path,
        plan_id=plan_id,
        new_title=opts.title,
        status=opts.status,
    )
    if cloned is None:
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )
    return ApiResponse(
        data=TacticalPlanOut(**cloned),
        meta={"source_plan_id": plan_id, "plan_id": cloned["id"]},
        provenance=load_provenance(),
    )


@router.get("/plans/{plan_id}/revisions", response_model=ApiResponse[list[TacticalPlanRevisionOut]])
def get_plan_revisions(
    plan_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[TacticalPlanRevisionOut]]:
    """List immutable revision snapshots for a tactical plan."""
    revs = sqlite_store.list_tactical_plan_revisions(db_path=db_path, plan_id=plan_id)
    if revs is None:
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )
    return ApiResponse(
        data=[TacticalPlanRevisionOut(**r) for r in revs],
        meta={"plan_id": plan_id, "count": len(revs)},
        provenance=load_provenance(),
    )


@router.post("/plans/{plan_id}/revisions/{revision_id}/restore", response_model=ApiResponse[TacticalPlanOut])
def restore_plan_revision(
    plan_id: int,
    revision_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TacticalPlanOut]:
    """Restore an earlier tactical plan revision as the active head revision."""
    restored = sqlite_store.restore_tactical_plan_revision(
        db_path=db_path, plan_id=plan_id, revision_id=revision_id
    )
    if restored is None:
        raise AppHTTPException(
            status_code=404,
            code="REVISION_NOT_FOUND",
            message=f"Revision '{revision_id}' for tactical plan '{plan_id}' was not found.",
        )
    return ApiResponse(
        data=TacticalPlanOut(**restored),
        meta={"plan_id": plan_id, "restored_revision_id": revision_id},
        provenance=load_provenance(),
    )


@router.delete("/plans/{plan_id}", response_model=ApiResponse[dict[str, int]])
def delete_plan(
    plan_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a tactical strategy plan by ID."""
    if not sqlite_store.delete_tactical_plan(db_path, plan_id):
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )
    return ApiResponse(
        data={"deleted_plan_id": plan_id},
        meta=None,
        provenance=load_provenance(),
    )


@router.get("/plans/{plan_id}/export", response_model=ApiResponse[dict[str, Any]])
def export_plan(
    plan_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, Any]]:
    """Export a single tactical strategy plan as a structured JSON document."""
    row = sqlite_store.get_tactical_plan(db_path, plan_id)
    if row is None:
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )
    revs = sqlite_store.list_tactical_plan_revisions(db_path, plan_id) or []
    export_doc = {
        "exported_at_utc": sqlite_store.utc_now_iso(),
        "schema_version": "strategy_plan_v1",
        "plan": TacticalPlanOut(**row).model_dump(),
        "revisions": revs,
    }
    return ApiResponse(
        data=export_doc,
        meta={"plan_id": plan_id},
        provenance=load_provenance(),
    )


@router.post("/workspace/assemble", response_model=ApiResponse[StrategyWorkspaceAssembleResponse])
def assemble_workspace_endpoint(
    payload: StrategyWorkspaceAssembleRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[StrategyWorkspaceAssembleResponse]:
    """Assemble integrated Modules 3–6 intelligence under universal cricket rules."""
    result = assemble_tactical_workspace(payload=payload, db_path=db_path)
    return ApiResponse(
        data=result,
        meta={
            "canonical_format": result.capabilities.canonical_format,
            "gender": result.capabilities.gender,
            "balls_per_over": result.capabilities.balls_per_over,
        },
        provenance=result.provenance,
    )
