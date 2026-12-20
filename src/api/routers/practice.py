"""Practice Tracker & Goals API endpoints (`/api/v1/practice`) backed by SQLite."""

from datetime import date
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator, model_validator

from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    PaginationMeta,
    load_provenance,
)
from src.services import sqlite_store
from src.services.practice_tracker import (
    PracticeAnalyticsReport,
    PracticeCalendarResponse,
    build_practice_calendar_and_planner,
    compute_practice_analytics,
)

router = APIRouter(prefix="/practice", tags=["practice"])

GoalStatus = Literal["active", "completed", "paused", "abandoned", "archived"]
SessionDifficulty = Literal["foundational", "intermediate", "advanced"]
ScheduleKind = Literal["planned_session", "rest_day"]
ScheduleStatus = Literal["planned", "completed", "skipped"]


def get_db_path() -> Path:
    """Dependency returning the active SQLite database path (overridable in tests)."""
    db_path = sqlite_store.DEFAULT_DB_PATH
    sqlite_store.init_db(db_path)
    return db_path


class _NonEmptyMixin(BaseModel):
    """Ensure required text fields are not blank whitespace."""

    @staticmethod
    def _check_non_empty(v: str, field_name: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError(f"{field_name} must not be empty.")
        return stripped


class PracticeEntryPayload(_NonEmptyMixin):
    """Request payload for creating or updating a practice drill entry."""

    skill_category: str = Field(min_length=1, max_length=80)
    drill_name: str = Field(min_length=1, max_length=120)
    target: Optional[float] = Field(default=None, ge=0)
    actual: Optional[float] = Field(default=None, ge=0)
    unit: Optional[str] = Field(default=None, max_length=40)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    notes: Optional[str] = Field(default=None, max_length=1000)
    drill_id: Optional[str] = Field(default=None, max_length=80)
    goal_id: Optional[int] = Field(default=None, ge=1)

    @field_validator("skill_category", "drill_name")
    @classmethod
    def _validate_texts(cls, v: str, info: Any) -> str:
        return cls._check_non_empty(v, info.field_name)


class PracticeEntryOut(BaseModel):
    """Serialized practice entry row."""

    id: int
    session_id: int
    skill_category: str
    drill_name: str
    target: Optional[float] = None
    actual: Optional[float] = None
    unit: Optional[str] = None
    rating: Optional[int] = None
    notes: Optional[str] = None
    drill_id: Optional[str] = None
    goal_id: Optional[int] = None
    created_at: str


class PracticeSessionCreate(_NonEmptyMixin):
    """Request payload for creating a practice session (with optional initial entries)."""

    session_date: date
    session_type: str = Field(min_length=1, max_length=80)
    duration_minutes: int = Field(ge=1, le=1440)
    location: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=2000)
    match_format: Optional[str] = Field(default=None, max_length=30)
    training_focus: Optional[str] = Field(default=None, max_length=80)
    session_rating: Optional[int] = Field(default=None, ge=1, le=5)
    difficulty: Optional[SessionDifficulty] = None
    goal_id: Optional[int] = Field(default=None, ge=1)
    entries: list[PracticeEntryPayload] = Field(default_factory=list)

    @field_validator("session_type")
    @classmethod
    def _validate_type(cls, v: str) -> str:
        return cls._check_non_empty(v, "session_type")


class PracticeSessionUpdate(_NonEmptyMixin):
    """Request payload for updating a practice session."""

    session_date: date
    session_type: str = Field(min_length=1, max_length=80)
    duration_minutes: int = Field(ge=1, le=1440)
    location: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=2000)
    match_format: Optional[str] = Field(default=None, max_length=30)
    training_focus: Optional[str] = Field(default=None, max_length=80)
    session_rating: Optional[int] = Field(default=None, ge=1, le=5)
    difficulty: Optional[SessionDifficulty] = None
    goal_id: Optional[int] = Field(default=None, ge=1)

    @field_validator("session_type")
    @classmethod
    def _validate_type(cls, v: str) -> str:
        return cls._check_non_empty(v, "session_type")


class PracticeSessionSummary(BaseModel):
    """Practice session record without nested entries."""

    id: int
    session_date: str
    session_type: str
    duration_minutes: int
    location: Optional[str] = None
    notes: Optional[str] = None
    match_format: Optional[str] = None
    training_focus: Optional[str] = None
    session_rating: Optional[int] = None
    difficulty: Optional[str] = None
    goal_id: Optional[int] = None
    created_at: str
    updated_at: str


class PracticeSessionDetail(PracticeSessionSummary):
    """Practice session record including child entries."""

    entries: list[PracticeEntryOut]


class GoalPayload(_NonEmptyMixin):
    """Request payload for creating or updating a training goal."""

    title: str = Field(min_length=1, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    goal_category: str = Field(min_length=1, max_length=80)
    target_value: float = Field(gt=0)
    current_value: float = Field(default=0.0, ge=0)
    unit: str = Field(min_length=1, max_length=40)
    start_date: date
    target_date: date
    status: GoalStatus = "active"
    baseline_value: Optional[float] = Field(default=None, ge=0)
    horizon: Optional[Literal["short_term", "long_term"]] = None
    linked_player_id: Optional[str] = Field(default=None, max_length=40)
    progress_note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("title", "goal_category", "unit")
    @classmethod
    def _validate_texts(cls, v: str, info: Any) -> str:
        return cls._check_non_empty(v, info.field_name)

    @model_validator(mode="after")
    def _validate_date_order(self) -> "GoalPayload":
        if self.target_date < self.start_date:
            raise ValueError("target_date cannot be earlier than start_date.")
        return self


class GoalOut(BaseModel):
    """Serialized user goal row."""

    id: int
    title: str
    description: Optional[str] = None
    goal_category: str
    target_value: float
    current_value: float
    unit: str
    start_date: str
    target_date: str
    status: str
    linked_player_id: Optional[str] = None
    baseline_value: Optional[float] = None
    horizon: Optional[str] = None
    roadmap_id: Optional[int] = None
    source_goal_key: Optional[str] = None
    created_at: str
    updated_at: str


class GoalProgressCheckpointPayload(BaseModel):
    """Request payload for recording a timestamped goal progress update."""

    current_value: float = Field(ge=0)
    status: Optional[GoalStatus] = None
    note: Optional[str] = Field(default=None, max_length=500)


class GoalProgressLogOut(BaseModel):
    """Serialized timestamped progress update row."""

    id: int
    goal_id: int
    previous_value: Optional[float] = None
    new_value: float
    previous_status: Optional[str] = None
    new_status: str
    note: Optional[str] = None
    recorded_at: str


class TrainingScheduleCreate(_NonEmptyMixin):
    """User-authored weekly training plan or rest day payload."""

    plan_date: date
    entry_kind: ScheduleKind = "planned_session"
    title: str = Field(min_length=1, max_length=160)
    session_type: Optional[str] = Field(default=None, max_length=80)
    training_focus: Optional[str] = Field(default=None, max_length=80)
    planned_duration_minutes: Optional[int] = Field(default=None, ge=0, le=1440)
    match_format: Optional[str] = Field(default=None, max_length=30)
    goal_id: Optional[int] = Field(default=None, ge=1)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("title")
    @classmethod
    def _validate_title(cls, v: str) -> str:
        return cls._check_non_empty(v, "title")


class TrainingScheduleUpdate(BaseModel):
    """Partial update payload for an existing training schedule slot."""

    status: Optional[ScheduleStatus] = None
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    plan_date: Optional[date] = None
    planned_duration_minutes: Optional[int] = Field(default=None, ge=0, le=1440)
    notes: Optional[str] = Field(default=None, max_length=1000)


class TrainingScheduleCompletePayload(BaseModel):
    """Payload converting a planned session into a completed practice session."""

    duration_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    session_rating: Optional[int] = Field(default=None, ge=1, le=5)
    difficulty: Optional[SessionDifficulty] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


class TrainingScheduleOut(BaseModel):
    """Serialized training schedule / rest day row."""

    id: int
    plan_date: str
    entry_kind: str
    title: str
    session_type: Optional[str] = None
    training_focus: Optional[str] = None
    planned_duration_minutes: Optional[int] = None
    match_format: Optional[str] = None
    goal_id: Optional[int] = None
    linked_session_id: Optional[int] = None
    status: str
    notes: Optional[str] = None
    created_at: str
    updated_at: str
    created: Optional[bool] = None


# --- Sessions ---

@router.post("/sessions", status_code=201, response_model=ApiResponse[PracticeSessionDetail])
def create_practice_session(
    payload: PracticeSessionCreate,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeSessionDetail]:
    """Create a new practice session and any initial drill entries atomically."""
    if payload.goal_id is not None and sqlite_store.get_goal(db_path, payload.goal_id) is None:
        raise AppHTTPException(
            status_code=404,
            code="GOAL_NOT_FOUND",
            message=f"Goal '{payload.goal_id}' was not found.",
        )
    for ent in payload.entries:
        if ent.goal_id is not None and sqlite_store.get_goal(db_path, ent.goal_id) is None:
            raise AppHTTPException(
                status_code=404,
                code="GOAL_NOT_FOUND",
                message=f"Goal '{ent.goal_id}' was not found.",
            )
    created = sqlite_store.create_session(
        db_path=db_path,
        session_date=payload.session_date.isoformat(),
        session_type=payload.session_type,
        duration_minutes=payload.duration_minutes,
        location=payload.location,
        notes=payload.notes,
        match_format=payload.match_format,
        training_focus=payload.training_focus,
        session_rating=payload.session_rating,
        difficulty=payload.difficulty,
        goal_id=payload.goal_id,
        entries=[e.model_dump() for e in payload.entries],
    )
    return ApiResponse(
        data=PracticeSessionDetail(**created),
        meta={"created_entries": len(created["entries"])},
        provenance=load_provenance(),
    )


@router.get("/sessions", response_model=ApiResponse[list[PracticeSessionSummary]])
def list_practice_sessions(
    session_type: Optional[str] = Query(default=None),
    match_format: Optional[str] = Query(default=None),
    training_focus: Optional[str] = Query(default=None),
    difficulty: Optional[SessionDifficulty] = Query(default=None),
    goal_id: Optional[int] = Query(default=None, ge=1),
    q: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[PracticeSessionSummary]]:
    """List practice sessions with search, focus/format/difficulty filters, and pagination."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_DATE_RANGE",
            message="date_from cannot be later than date_to.",
        )
    rows, total = sqlite_store.list_sessions(
        db_path=db_path,
        session_type=session_type,
        match_format=match_format,
        training_focus=training_focus,
        difficulty=difficulty,
        goal_id=goal_id,
        q=q,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        data=[PracticeSessionSummary(**r) for r in rows],
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(),
    )


@router.get("/sessions/{session_id}", response_model=ApiResponse[PracticeSessionDetail])
def get_practice_session(
    session_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeSessionDetail]:
    """Return one practice session along with its entries."""
    row = sqlite_store.get_session(db_path, session_id)
    if row is None:
        raise AppHTTPException(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=f"Practice session '{session_id}' was not found.",
        )
    return ApiResponse(
        data=PracticeSessionDetail(**row),
        meta={"entries_count": len(row["entries"])},
        provenance=load_provenance(),
    )


@router.put("/sessions/{session_id}", response_model=ApiResponse[PracticeSessionDetail])
def update_practice_session(
    session_id: int,
    payload: PracticeSessionUpdate,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeSessionDetail]:
    """Update an existing practice session."""
    updated = sqlite_store.update_session(
        db_path=db_path,
        session_id=session_id,
        session_date=payload.session_date.isoformat(),
        session_type=payload.session_type,
        duration_minutes=payload.duration_minutes,
        location=payload.location,
        notes=payload.notes,
        match_format=payload.match_format,
        training_focus=payload.training_focus,
        session_rating=payload.session_rating,
        difficulty=payload.difficulty,
        goal_id=payload.goal_id,
    )
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=f"Practice session '{session_id}' was not found.",
        )
    return ApiResponse(
        data=PracticeSessionDetail(**updated),
        meta={"entries_count": len(updated["entries"])},
        provenance=load_provenance(),
    )


@router.delete("/sessions/{session_id}", response_model=ApiResponse[dict[str, int]])
def delete_practice_session(
    session_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a practice session and cascade-delete its entries."""
    deleted = sqlite_store.delete_session(db_path, session_id)
    if deleted is None:
        raise AppHTTPException(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=f"Practice session '{session_id}' was not found.",
        )
    return ApiResponse(
        data=deleted,
        meta={"cascade_deleted": True},
        provenance=load_provenance(),
    )


# --- Entries ---

@router.post("/sessions/{session_id}/entries", status_code=201, response_model=ApiResponse[PracticeEntryOut])
def create_practice_entry(
    session_id: int,
    payload: PracticeEntryPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeEntryOut]:
    """Add a drill entry to an existing practice session."""
    if sqlite_store.get_session(db_path, session_id) is None:
        raise AppHTTPException(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=f"Practice session '{session_id}' was not found.",
        )
    created = sqlite_store.create_entry(db_path=db_path, session_id=session_id, **payload.model_dump())
    return ApiResponse(
        data=PracticeEntryOut(**created),
        meta={"session_id": session_id},
        provenance=load_provenance(),
    )


@router.get("/sessions/{session_id}/entries", response_model=ApiResponse[list[PracticeEntryOut]])
def list_practice_entries(
    session_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[PracticeEntryOut]]:
    """List all entries for a practice session."""
    rows = sqlite_store.list_entries_for_session(db_path, session_id)
    if rows is None:
        raise AppHTTPException(
            status_code=404,
            code="SESSION_NOT_FOUND",
            message=f"Practice session '{session_id}' was not found.",
        )
    return ApiResponse(
        data=[PracticeEntryOut(**r) for r in rows],
        meta={"session_id": session_id, "total": len(rows)},
        provenance=load_provenance(),
    )


@router.put("/entries/{entry_id}", response_model=ApiResponse[PracticeEntryOut])
def update_practice_entry(
    entry_id: int,
    payload: PracticeEntryPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeEntryOut]:
    """Update an existing drill entry."""
    updated = sqlite_store.update_entry(db_path=db_path, entry_id=entry_id, **payload.model_dump())
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="ENTRY_NOT_FOUND",
            message=f"Practice entry '{entry_id}' was not found.",
        )
    return ApiResponse(
        data=PracticeEntryOut(**updated),
        meta={"entry_id": entry_id},
        provenance=load_provenance(),
    )


@router.delete("/entries/{entry_id}", response_model=ApiResponse[dict[str, int]])
def delete_practice_entry(
    entry_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a drill entry by ID."""
    if not sqlite_store.delete_entry(db_path, entry_id):
        raise AppHTTPException(
            status_code=404,
            code="ENTRY_NOT_FOUND",
            message=f"Practice entry '{entry_id}' was not found.",
        )
    return ApiResponse(
        data={"deleted_entry_id": entry_id},
        meta=None,
        provenance=load_provenance(),
    )


# --- Goals ---

@router.post("/goals", status_code=201, response_model=ApiResponse[GoalOut])
def create_user_goal(
    payload: GoalPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[GoalOut]:
    """Create a user training goal."""
    created = sqlite_store.create_goal(
        db_path=db_path,
        title=payload.title,
        description=payload.description,
        goal_category=payload.goal_category,
        target_value=payload.target_value,
        current_value=payload.current_value,
        unit=payload.unit,
        start_date=payload.start_date.isoformat(),
        target_date=payload.target_date.isoformat(),
        status=payload.status,
        baseline_value=payload.baseline_value,
        horizon=payload.horizon,
        linked_player_id=payload.linked_player_id,
    )
    return ApiResponse(
        data=GoalOut(**created),
        meta=None,
        provenance=load_provenance(),
    )


@router.get("/goals", response_model=ApiResponse[list[GoalOut]])
def list_user_goals(
    status: Optional[GoalStatus] = Query(default=None),
    goal_category: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[GoalOut]]:
    """List user training goals with optional filters and pagination."""
    rows, total = sqlite_store.list_goals(
        db_path=db_path,
        status=status,
        goal_category=goal_category,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        data=[GoalOut(**r) for r in rows],
        meta=PaginationMeta(page=page, page_size=page_size, total=total),
        provenance=load_provenance(),
    )


@router.get("/goals/{goal_id}", response_model=ApiResponse[GoalOut])
def get_user_goal(
    goal_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[GoalOut]:
    """Return a single user goal by ID."""
    row = sqlite_store.get_goal(db_path, goal_id)
    if row is None:
        raise AppHTTPException(
            status_code=404,
            code="GOAL_NOT_FOUND",
            message=f"Goal '{goal_id}' was not found.",
        )
    return ApiResponse(data=GoalOut(**row), meta=None, provenance=load_provenance())


@router.put("/goals/{goal_id}", response_model=ApiResponse[GoalOut])
def update_user_goal(
    goal_id: int,
    payload: GoalPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[GoalOut]:
    """Update an existing user goal."""
    updated = sqlite_store.update_goal(
        db_path=db_path,
        goal_id=goal_id,
        title=payload.title,
        description=payload.description,
        goal_category=payload.goal_category,
        target_value=payload.target_value,
        current_value=payload.current_value,
        unit=payload.unit,
        start_date=payload.start_date.isoformat(),
        target_date=payload.target_date.isoformat(),
        status=payload.status,
        progress_note=payload.progress_note,
    )
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="GOAL_NOT_FOUND",
            message=f"Goal '{goal_id}' was not found.",
        )
    return ApiResponse(data=GoalOut(**updated), meta=None, provenance=load_provenance())


@router.delete("/goals/{goal_id}", response_model=ApiResponse[dict[str, int]])
def delete_user_goal(
    goal_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a user goal by ID."""
    if not sqlite_store.delete_goal(db_path, goal_id):
        raise AppHTTPException(
            status_code=404,
            code="GOAL_NOT_FOUND",
            message=f"Goal '{goal_id}' was not found.",
        )
    return ApiResponse(
        data={"deleted_goal_id": goal_id},
        meta=None,
        provenance=load_provenance(),
    )


# --- Export ---

@router.get("/export", response_model=ApiResponse[dict[str, Any]])
def export_all_practice(
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, Any]]:
    """Export all user-owned practice sessions, entries, and goals as structured JSON."""
    exported = sqlite_store.export_practice_data(db_path)
    return ApiResponse(
        data=exported,
        meta=exported["counts"],
        provenance=load_provenance(),
    )


# --- Module 8: Analytics, Goal History & Weekly Planner / Calendar ---


@router.get("/goals/{goal_id}/history", response_model=ApiResponse[list[GoalProgressLogOut]])
def get_goal_progress_history(
    goal_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[GoalProgressLogOut]]:
    """List timestamped progress updates for a user goal."""
    rows = sqlite_store.list_goal_progress_logs(db_path, goal_id)
    if rows is None:
        raise AppHTTPException(
            status_code=404,
            code="GOAL_NOT_FOUND",
            message=f"Goal '{goal_id}' was not found.",
        )
    return ApiResponse(
        data=[GoalProgressLogOut(**r) for r in rows],
        meta={"goal_id": goal_id, "total": len(rows)},
        provenance=load_provenance(),
    )


@router.post("/goals/{goal_id}/progress", response_model=ApiResponse[GoalOut])
def post_goal_progress_checkpoint(
    goal_id: int,
    payload: GoalProgressCheckpointPayload,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[GoalOut]:
    """Record a progress value and optional status change cleanly into goal_progress_logs."""
    updated = sqlite_store.record_goal_progress(
        db_path=db_path,
        goal_id=goal_id,
        new_value=payload.current_value,
        new_status=payload.status,
        note=payload.note,
    )
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="GOAL_NOT_FOUND",
            message=f"Goal '{goal_id}' was not found.",
        )
    return ApiResponse(data=GoalOut(**updated), meta={"goal_id": goal_id}, provenance=load_provenance())


@router.get("/analytics", response_model=ApiResponse[PracticeAnalyticsReport])
def get_practice_analytics(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    match_format: Optional[str] = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeAnalyticsReport]:
    """Return weekly/monthly consistency, streaks, skill breakdown, drill completion, and goal history."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_DATE_RANGE",
            message="date_from cannot be later than date_to.",
        )
    report = compute_practice_analytics(
        db_path,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        match_format=match_format,
    )
    return ApiResponse(
        data=report,
        meta={"has_history": report.has_history, "total_sessions": report.total_sessions},
        provenance=report.provenance,
    )


@router.get("/calendar", response_model=ApiResponse[PracticeCalendarResponse])
def get_practice_calendar(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[PracticeCalendarResponse]:
    """Return calendar history, planned vs completed sessions, rest days, and upcoming schedule."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_DATE_RANGE",
            message="date_from cannot be later than date_to.",
        )
    cal = build_practice_calendar_and_planner(
        db_path,
        month=month,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
    )
    return ApiResponse(
        data=cal,
        meta={"days_count": len(cal.days), "planned_count": cal.planned_count, "auto_scheduled": False},
        provenance=cal.provenance,
    )


@router.get("/planner", response_model=ApiResponse[list[TrainingScheduleOut]])
def list_training_planner(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    status: Optional[ScheduleStatus] = Query(default=None),
    goal_id: Optional[int] = Query(default=None, ge=1),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[TrainingScheduleOut]]:
    """List user-authored weekly training plan items and rest days."""
    rows = sqlite_store.list_training_schedules(
        db_path,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        status=status,
        goal_id=goal_id,
    )
    return ApiResponse(
        data=[TrainingScheduleOut(**r) for r in rows],
        meta={"total": len(rows)},
        provenance=load_provenance(),
    )


@router.post("/planner", status_code=201, response_model=ApiResponse[TrainingScheduleOut])
def create_training_plan_slot(
    payload: TrainingScheduleCreate,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TrainingScheduleOut]:
    """Schedule a user-authored training session or rest day (no duplicate active plan slots)."""
    try:
        row, created = sqlite_store.create_training_schedule(
            db_path,
            plan_date=payload.plan_date.isoformat(),
            entry_kind=payload.entry_kind,
            title=payload.title,
            session_type=payload.session_type,
            training_focus=payload.training_focus,
            planned_duration_minutes=payload.planned_duration_minutes,
            match_format=payload.match_format,
            goal_id=payload.goal_id,
            notes=payload.notes,
        )
    except ValueError as exc:
        if str(exc).startswith("GOAL_NOT_FOUND:"):
            raise AppHTTPException(
                status_code=404,
                code="GOAL_NOT_FOUND",
                message=f"Goal '{payload.goal_id}' was not found.",
            ) from exc
        raise
    return ApiResponse(
        data=TrainingScheduleOut(**row, created=created),
        meta={"duplicate_prevented": not created},
        provenance=load_provenance(),
    )


@router.patch("/planner/{schedule_id}", response_model=ApiResponse[TrainingScheduleOut])
def update_training_plan_slot(
    schedule_id: int,
    payload: TrainingScheduleUpdate,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TrainingScheduleOut]:
    """Update a planned training slot or rest day."""
    updated = sqlite_store.update_training_schedule(
        db_path,
        schedule_id,
        status=payload.status,
        title=payload.title,
        plan_date=payload.plan_date.isoformat() if payload.plan_date else None,
        planned_duration_minutes=payload.planned_duration_minutes,
        notes=payload.notes,
    )
    if updated is None:
        raise AppHTTPException(
            status_code=404,
            code="SCHEDULE_NOT_FOUND",
            message=f"Training schedule slot '{schedule_id}' was not found.",
        )
    return ApiResponse(data=TrainingScheduleOut(**updated), meta=None, provenance=load_provenance())


@router.post("/planner/{schedule_id}/complete", response_model=ApiResponse[dict[str, Any]])
def complete_training_plan_slot(
    schedule_id: int,
    payload: TrainingScheduleCompletePayload = TrainingScheduleCompletePayload(),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, Any]]:
    """Mark a scheduled training slot complete and log the corresponding practice_session atomically."""
    res = sqlite_store.complete_training_schedule_to_session(
        db_path,
        schedule_id,
        duration_minutes=payload.duration_minutes,
        session_rating=payload.session_rating,
        difficulty=payload.difficulty,
        notes=payload.notes,
    )
    if res is None:
        raise AppHTTPException(
            status_code=404,
            code="SCHEDULE_NOT_FOUND",
            message=f"Training schedule slot '{schedule_id}' was not found.",
        )
    return ApiResponse(data=res, meta={"schedule_id": schedule_id}, provenance=load_provenance())


@router.delete("/planner/{schedule_id}", response_model=ApiResponse[dict[str, int]])
def delete_training_plan_slot(
    schedule_id: int,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, int]]:
    """Delete a scheduled training plan slot or rest day."""
    if not sqlite_store.delete_training_schedule(db_path, schedule_id):
        raise AppHTTPException(
            status_code=404,
            code="SCHEDULE_NOT_FOUND",
            message=f"Training schedule slot '{schedule_id}' was not found.",
        )
    return ApiResponse(
        data={"deleted_schedule_id": schedule_id},
        meta=None,
        provenance=load_provenance(),
    )
