"""Live, recent, and upcoming cricket API endpoints (`/api/v1/live/*`).

Exposes the Phase A SQLite TTL cache, normalizer, and provider abstraction.
Uses `BigBallsProvider` when `BBS_API_KEY` is configured (or `CRICINTEL_LIVE_PROVIDER=bigballs`),
preserving `MockFixtureProvider` as an explicit/unconfigured development fallback.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from src.api.filters import FormatParam
from src.api.schemas import (
    ApiResponse,
    AppHTTPException,
    load_provenance,
)
from src.config.env import get_bbs_api_key, get_env_secret
from src.services import live_store
from src.services.live_normalizer import NormalizedLiveMatch, NormalizedLiveTeam
from src.services.live_providers import (
    MOCK_DATA_NOTICE,
    BigBallsProvider,
    LiveCricketProvider,
    MockFixtureProvider,
    RawProviderCreaseState,
    RawProviderInningsScore,
)
from src.services.live_store import LiveCacheService, LiveTTLConfig

router = APIRouter(prefix="/live", tags=["live"])

LiveStatusFilter = Literal[
    "all",
    "live",
    "recent",
    "upcoming",
    "innings_break",
    "completed",
    "scheduled",
    "abandoned",
    "no_result",
]
LiveGenderFilter = Literal["male", "female", "unknown"]

MOCK_DISCLAIMER = (
    "MOCK DATA: Responses originate from deterministic MockFixtureProvider fixtures "
    "for local development and testing; not real-time match telemetry."
)
BIGBALLS_DISCLAIMER = (
    "LIVE PROVIDER: Big Balls Sports Data Free tier (5-minute live state ingest; "
    "ball-by-ball deliveries excluded)."
)


def get_db_path() -> Path:
    """Return active SQLite database path with live tables initialized (overridable in tests)."""
    db_path = live_store.DEFAULT_DB_PATH
    live_store.init_live_db(db_path)
    return db_path


def get_live_provider() -> LiveCricketProvider:
    """Resolve active live provider without silently falling back to mock on explicit config."""
    mode = (get_env_secret("CRICINTEL_LIVE_PROVIDER") or "auto").strip().lower()
    if mode == "mock":
        return MockFixtureProvider()

    api_key = get_bbs_api_key()
    if mode == "bigballs":
        if not api_key:
            raise AppHTTPException(
                status_code=503,
                code="LIVE_PROVIDER_NOT_CONFIGURED",
                message="BBS_API_KEY is not configured; cannot start BigBallsProvider.",
            )
        return BigBallsProvider(api_key=api_key)

    if mode not in ("auto", ""):
        raise AppHTTPException(
            status_code=500,
            code="INVALID_LIVE_PROVIDER_CONFIG",
            message=f"Unsupported CRICINTEL_LIVE_PROVIDER setting: {mode!r}.",
        )

    if api_key:
        return BigBallsProvider(api_key=api_key)
    return MockFixtureProvider()


def get_ttl_config(
    provider: LiveCricketProvider = Depends(get_live_provider),
) -> LiveTTLConfig:
    """Return quota-safe TTL guardrails tuned per provider (overridable in tests)."""
    if provider.provider_name == "bigballs":
        return LiveTTLConfig(
            live_match_ttl_seconds=120,
            live_scorecard_ttl_seconds=120,
            upcoming_ttl_seconds=3600,
            completed_ttl_seconds=86400,
            daily_quota_limit=900,
            default_backoff_seconds=300,
        )
    return LiveTTLConfig()


class LiveCacheCountsOut(BaseModel):
    """Cached SQLite entity counts per status bucket for the active provider."""

    live: int
    upcoming: int
    recent: int
    total_matches: int
    scorecards: int
    entity_mappings: int


class LiveQuotaGuardOut(BaseModel):
    """Sanitized daily quota and rate-limit backoff state (no secrets exposed)."""

    daily_limit: int
    calls_used_today: int
    calls_remaining_today: int
    quota_exhausted: bool
    backoff_active: bool
    backoff_until_utc: Optional[str] = None


class LiveStatusData(BaseModel):
    """Payload returned by `GET /api/v1/live/status`."""

    configured: bool
    provider_name: str
    is_mock: bool
    data_mode: Literal["MOCK DATA", "LIVE", "UNCONFIGURED"]
    mock_notice: Optional[str] = None
    disclaimer: str
    api_key_configured: bool = False
    cache_counts: LiveCacheCountsOut
    quota_guard: LiveQuotaGuardOut
    last_fetch_utc: Optional[str] = None
    last_success_utc: Optional[str] = None
    last_error: Optional[str] = None


class LiveFreshnessInfo(BaseModel):
    """Freshness and stale-fallback metadata attached to live match responses."""

    provider: str
    is_mock: bool
    mock_label: Optional[str] = None
    mock_notice: Optional[str] = None
    cache_hit: bool
    is_stale: bool
    fetched_at_utc: Optional[str] = None
    warning: Optional[str] = None
    quota_used_today: int = 0
    quota_limit_daily: int = 100
    quota_remaining_today: int = 100


class LiveMatchSummaryOut(BaseModel):
    """Normalized live, recent, or scheduled match summary."""

    live_match_id: str
    external_match_id: str
    match_signature: str
    canonical_historical_match_id: Optional[str] = None
    provider: str
    is_mock: bool
    mock_label: Optional[str] = None
    mock_notice: Optional[str] = None
    status: str
    status_detail: Optional[str] = None
    canonical_format: str
    raw_format: str
    format_group: Optional[str] = None
    gender: str
    team_type: Optional[str] = None
    competition: str
    competition_tier: Optional[str] = None
    season: Optional[str] = None
    match_date: str
    scheduled_start_utc: Optional[str] = None
    venue_id: Optional[str] = None
    venue_name: Optional[str] = None
    city: Optional[str] = None
    balls_per_over: int = 6
    overs_limit: Optional[int] = None
    team1: NormalizedLiveTeam
    team2: NormalizedLiveTeam
    winner_team_name: Optional[str] = None
    result_text: Optional[str] = None
    innings_scores: list[RawProviderInningsScore] = Field(default_factory=list)
    provider_updated_at_utc: Optional[str] = None


class LiveMatchDetailOut(LiveMatchSummaryOut):
    """Detailed live, recent, or scheduled match snapshot including toss & active crease state."""

    toss_winner_name: Optional[str] = None
    toss_decision: Optional[str] = None
    crease_state: Optional[RawProviderCreaseState] = None
    freshness: LiveFreshnessInfo


class LiveScorecardData(BaseModel):
    """Normalized scorecard payload for `/api/v1/live/matches/{live_match_id}/scorecard`."""

    live_match_id: str
    provider: str
    external_match_id: str
    is_mock: bool
    mock_label: Optional[str] = None
    mock_notice: Optional[str] = None
    available: bool
    unavailable_reason: Optional[str] = None
    canonical_format: str
    balls_per_over: int = 6
    over_notation_note: str
    innings: list[dict[str, Any]] = Field(default_factory=list)
    recent_deliveries: list[dict[str, Any]] = Field(default_factory=list)
    provider_updated_at_utc: Optional[str] = None
    freshness: LiveFreshnessInfo


def _mock_label(is_mock: bool) -> Optional[str]:
    return "MOCK DATA" if is_mock else None


def _build_freshness(
    provider: LiveCricketProvider,
    cache_hit: bool,
    is_stale: bool,
    fetched_at_utc: Optional[str],
    warning: Optional[str],
    quota_used_today: int,
    quota_limit_daily: int,
    mock_notice: Optional[str] = None,
) -> LiveFreshnessInfo:
    notice = mock_notice or (MOCK_DATA_NOTICE if provider.is_mock else None)
    return LiveFreshnessInfo(
        provider=provider.provider_name,
        is_mock=provider.is_mock,
        mock_label=_mock_label(provider.is_mock),
        mock_notice=notice,
        cache_hit=cache_hit,
        is_stale=is_stale,
        fetched_at_utc=fetched_at_utc,
        warning=warning,
        quota_used_today=quota_used_today,
        quota_limit_daily=quota_limit_daily,
        quota_remaining_today=max(0, quota_limit_daily - quota_used_today),
    )


def _to_summary_out(match: NormalizedLiveMatch) -> LiveMatchSummaryOut:
    return LiveMatchSummaryOut(
        live_match_id=match.live_match_id,
        external_match_id=match.external_match_id,
        match_signature=match.match_signature,
        canonical_historical_match_id=match.canonical_historical_match_id,
        provider=match.provider,
        is_mock=match.is_mock,
        mock_label=_mock_label(match.is_mock),
        mock_notice=match.mock_notice,
        status=match.status,
        status_detail=match.status_detail,
        canonical_format=match.canonical_format,
        raw_format=match.raw_format,
        format_group=match.format_group,
        gender=match.gender,
        team_type=match.team_type,
        competition=match.competition,
        competition_tier=match.competition_tier,
        season=match.season,
        match_date=match.match_date,
        scheduled_start_utc=match.scheduled_start_utc,
        venue_id=match.venue_id,
        venue_name=match.venue_name,
        city=match.city,
        balls_per_over=match.balls_per_over,
        overs_limit=match.overs_limit,
        team1=match.team1,
        team2=match.team2,
        winner_team_name=match.winner_team_name,
        result_text=match.result_text,
        innings_scores=match.innings_scores,
        provider_updated_at_utc=match.provider_updated_at_utc,
    )


def _status_groups_for_filter(status: LiveStatusFilter) -> list[live_store.StatusGroup]:
    if status == "all":
        return ["live", "upcoming", "recent"]
    if status in ("live", "innings_break"):
        return ["live"]
    if status in ("upcoming", "scheduled"):
        return ["upcoming"]
    return ["recent"]


def _matches_search(match: NormalizedLiveMatch, query_lower: str) -> bool:
    fields = [
        match.live_match_id,
        match.external_match_id,
        match.competition,
        match.venue_name,
        match.city,
        match.status_detail,
        match.result_text,
        match.team1.raw_team_name,
        match.team1.canonical_team_name,
        match.team1.short_name,
        match.team2.raw_team_name,
        match.team2.canonical_team_name,
        match.team2.short_name,
    ]
    return any(val and query_lower in val.lower() for val in fields)


def _sort_key(match: NormalizedLiveMatch) -> tuple[int, str, str]:
    priority = {
        "live": 0,
        "innings_break": 1,
        "scheduled": 2,
        "completed": 3,
        "abandoned": 4,
        "no_result": 5,
    }.get(match.status, 9)
    # Scheduled fixtures chronological ascending; recent/other newest date first
    date_sort = match.match_date if match.status == "scheduled" else _invert_date(match.match_date)
    return (priority, date_sort, match.live_match_id)


def _invert_date(date_str: str) -> str:
    return "".join(chr(255 - ord(c)) for c in date_str[:10])


def _resolve_live_match(
    db_path: Path,
    cache: LiveCacheService,
    provider: LiveCricketProvider,
    live_match_id: str,
    force_refresh: bool = False,
) -> tuple[NormalizedLiveMatch, LiveFreshnessInfo]:
    """Find a match in SQLite cache or warm provider groups, raising 404 when absent."""
    matched: Optional[NormalizedLiveMatch] = None
    group_result = None

    if not force_refresh:
        cached_all, _, _ = live_store.list_cached_matches(db_path, provider.provider_name)
        matched = next((m for m in cached_all if m.live_match_id == live_match_id), None)

    groups_to_check: list[live_store.StatusGroup] = (
        [live_store._status_to_group(matched.status)]
        if matched is not None
        else ["live", "recent", "upcoming"]
    )

    warnings: list[str] = []
    any_stale = False
    all_cache_hits = True
    latest_fetch: Optional[str] = None
    quota_used = 0
    quota_limit = cache.ttl_config.daily_quota_limit

    for idx, grp in enumerate(groups_to_check):
        res = cache.get_matches(provider, grp, force_refresh=force_refresh)
        all_cache_hits = all_cache_hits and res.cache_hit
        any_stale = any_stale or res.is_stale
        quota_used = max(quota_used, res.quota_used_today)
        quota_limit = res.quota_limit_daily
        if res.fetched_at_utc and (latest_fetch is None or res.fetched_at_utc > latest_fetch):
            latest_fetch = res.fetched_at_utc
        if res.warning:
            warnings.append(res.warning)

        hit = next((m for m in res.items if m.live_match_id == live_match_id), None)
        if hit is not None:
            matched = hit
            group_result = res
            break

        # On cold DB without force_refresh, stop only once found
        if matched is not None and idx == 0:
            break

    if matched is None:
        if warnings:
            raise AppHTTPException(
                status_code=503,
                code="LIVE_PROVIDER_UNAVAILABLE",
                message="Live cricket provider is temporarily unavailable and match is not cached.",
                details={"live_match_id": live_match_id, "warnings": warnings},
            )
        raise AppHTTPException(
            status_code=404,
            code="LIVE_MATCH_NOT_FOUND",
            message=f"Live match '{live_match_id}' was not found.",
            details={"live_match_id": live_match_id},
        )

    freshness = _build_freshness(
        provider=provider,
        cache_hit=group_result.cache_hit if group_result else all_cache_hits,
        is_stale=group_result.is_stale if group_result else any_stale,
        fetched_at_utc=group_result.fetched_at_utc if group_result else latest_fetch,
        warning=" | ".join(warnings) if warnings else None,
        quota_used_today=quota_used,
        quota_limit_daily=quota_limit,
        mock_notice=matched.mock_notice,
    )
    return matched, freshness


@router.get("/status", response_model=ApiResponse[LiveStatusData])
def get_live_status(
    db_path: Path = Depends(get_db_path),
    provider: LiveCricketProvider = Depends(get_live_provider),
    ttl_config: LiveTTLConfig = Depends(get_ttl_config),
) -> ApiResponse[LiveStatusData]:
    """Return provider configuration, SQLite cache counts, quota guard, and last error."""
    snapshot = live_store.get_live_status_snapshot(db_path, provider.provider_name, ttl_config)
    data_mode: Literal["MOCK DATA", "LIVE", "UNCONFIGURED"] = (
        "MOCK DATA" if provider.is_mock else "LIVE"
    )
    disclaimer = (
        MOCK_DISCLAIMER
        if provider.is_mock
        else (
            BIGBALLS_DISCLAIMER
            if provider.provider_name == "bigballs"
            else "Connected to live cricket provider."
        )
    )
    payload = LiveStatusData(
        configured=True,
        provider_name=provider.provider_name,
        is_mock=provider.is_mock,
        data_mode=data_mode,
        mock_notice=MOCK_DATA_NOTICE if provider.is_mock else None,
        disclaimer=disclaimer,
        api_key_configured=not provider.is_mock,
        cache_counts=LiveCacheCountsOut(**snapshot["cache_counts"]),
        quota_guard=LiveQuotaGuardOut(**snapshot["quota_guard"]),
        last_fetch_utc=snapshot["last_fetch_utc"],
        last_success_utc=snapshot["last_success_utc"],
        last_error=snapshot["last_error"],
    )
    return ApiResponse(
        data=payload,
        meta={
            "provider": provider.provider_name,
            "is_mock": provider.is_mock,
            "mock_label": _mock_label(provider.is_mock),
        },
        provenance=load_provenance("universal"),
    )


@router.get("/matches", response_model=ApiResponse[list[LiveMatchSummaryOut]])
def list_live_matches(
    status: LiveStatusFilter = Query(default="all"),
    format: Optional[FormatParam] = Query(default=None),
    canonical_format: Optional[FormatParam] = Query(default=None),
    gender: Optional[LiveGenderFilter] = Query(default=None),
    competition: Optional[str] = Query(default=None, min_length=1, max_length=160),
    q: Optional[str] = Query(default=None, min_length=1, max_length=120),
    search: Optional[str] = Query(default=None, min_length=1, max_length=120),
    force_refresh: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db_path: Path = Depends(get_db_path),
    provider: LiveCricketProvider = Depends(get_live_provider),
    ttl_config: LiveTTLConfig = Depends(get_ttl_config),
) -> ApiResponse[list[LiveMatchSummaryOut]]:
    """List live, recent, and upcoming matches with filtering, pagination, and mock indicators."""
    if format is not None and canonical_format is not None and format != canonical_format:
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_FILTERS",
            message="Query parameters 'format' and 'canonical_format' must match when both are specified.",
        )
    if q is not None and search is not None and q.strip() != search.strip():
        raise AppHTTPException(
            status_code=400,
            code="CONFLICTING_FILTERS",
            message="Query parameters 'q' and 'search' must match when both are specified.",
        )

    effective_format = canonical_format or format
    effective_query = (q or search or "").strip().lower()
    comp_filter = competition.strip().lower() if competition else None

    cache = LiveCacheService(db_path=db_path, ttl_config=ttl_config)
    groups = _status_groups_for_filter(status)

    combined: dict[str, NormalizedLiveMatch] = {}
    cache_hits: list[bool] = []
    any_stale = False
    warnings: list[str] = []
    latest_fetch: Optional[str] = None
    quota_used = 0
    quota_limit = ttl_config.daily_quota_limit

    for grp in groups:
        res = cache.get_matches(provider, grp, force_refresh=force_refresh)
        cache_hits.append(res.cache_hit)
        any_stale = any_stale or res.is_stale
        quota_used = max(quota_used, res.quota_used_today)
        quota_limit = res.quota_limit_daily
        if res.fetched_at_utc and (latest_fetch is None or res.fetched_at_utc > latest_fetch):
            latest_fetch = res.fetched_at_utc
        if res.warning:
            warnings.append(res.warning)
        for item in res.items:
            combined[item.live_match_id] = item

    if not combined and warnings:
        raise AppHTTPException(
            status_code=503,
            code="LIVE_PROVIDER_UNAVAILABLE",
            message="Live cricket provider failed and no cached fixtures are available.",
            details={"warnings": warnings},
        )

    filtered = list(combined.values())
    if status in ("innings_break", "completed", "scheduled", "abandoned", "no_result"):
        filtered = [m for m in filtered if m.status == status]
    if effective_format is not None:
        filtered = [m for m in filtered if m.canonical_format == effective_format]
    if gender is not None:
        filtered = [m for m in filtered if m.gender == gender]
    if comp_filter:
        filtered = [m for m in filtered if comp_filter in m.competition.lower()]
    if effective_query:
        filtered = [m for m in filtered if _matches_search(m, effective_query)]

    filtered.sort(key=_sort_key)
    total = len(filtered)
    start = (page - 1) * page_size
    page_items = [_to_summary_out(m) for m in filtered[start : start + page_size]]

    freshness = _build_freshness(
        provider=provider,
        cache_hit=all(cache_hits) if cache_hits else False,
        is_stale=any_stale,
        fetched_at_utc=latest_fetch,
        warning=" | ".join(warnings) if warnings else None,
        quota_used_today=quota_used,
        quota_limit_daily=quota_limit,
    )

    return ApiResponse(
        data=page_items,
        meta={
            "page": page,
            "page_size": page_size,
            "total": total,
            "freshness": freshness.model_dump(),
        },
        provenance=load_provenance("universal"),
    )


@router.get("/matches/{live_match_id}", response_model=ApiResponse[LiveMatchDetailOut])
def get_live_match_detail(
    live_match_id: str,
    force_refresh: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
    provider: LiveCricketProvider = Depends(get_live_provider),
    ttl_config: LiveTTLConfig = Depends(get_ttl_config),
) -> ApiResponse[LiveMatchDetailOut]:
    """Return full normalized detail and active crease state for one live, recent, or scheduled match."""
    cache = LiveCacheService(db_path=db_path, ttl_config=ttl_config)
    match, freshness = _resolve_live_match(
        db_path=db_path,
        cache=cache,
        provider=provider,
        live_match_id=live_match_id,
        force_refresh=force_refresh,
    )

    summary = _to_summary_out(match)
    detail = LiveMatchDetailOut(
        **summary.model_dump(),
        toss_winner_name=match.toss_winner_name,
        toss_decision=match.toss_decision,
        crease_state=match.crease_state,
        freshness=freshness,
    )
    return ApiResponse(
        data=detail,
        meta={
            "provider": provider.provider_name,
            "is_mock": match.is_mock,
            "mock_label": _mock_label(match.is_mock),
            "freshness": freshness.model_dump(),
        },
        provenance=load_provenance("universal"),
    )


@router.get("/matches/{live_match_id}/scorecard", response_model=ApiResponse[LiveScorecardData])
def get_live_match_scorecard(
    live_match_id: str,
    force_refresh: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
    provider: LiveCricketProvider = Depends(get_live_provider),
    ttl_config: LiveTTLConfig = Depends(get_ttl_config),
) -> ApiResponse[LiveScorecardData]:
    """Return innings batting/bowling scorecard, recent balls, and 5-ball Hundred metadata."""
    cache = LiveCacheService(db_path=db_path, ttl_config=ttl_config)
    match, _ = _resolve_live_match(
        db_path=db_path,
        cache=cache,
        provider=provider,
        live_match_id=live_match_id,
        force_refresh=False,
    )

    sc_res = cache.get_scorecard(provider, match.external_match_id, force_refresh=force_refresh)
    if sc_res.scorecard is None and sc_res.warning:
        raise AppHTTPException(
            status_code=503,
            code="LIVE_PROVIDER_UNAVAILABLE",
            message="Live scorecard provider is temporarily unavailable and no cached scorecard exists.",
            details={"live_match_id": live_match_id, "warning": sc_res.warning},
        )

    if sc_res.scorecard is None:
        bpo = match.balls_per_over
        over_note = (
            "5-ball overs (The Hundred)" if bpo == 5 else f"{bpo}-ball overs"
        )
        reason = (
            "Scorecard not yet available because match is scheduled."
            if match.status == "scheduled"
            else "Detailed scorecard is unavailable from provider for this match."
        )
        freshness = _build_freshness(
            provider=provider,
            cache_hit=sc_res.cache_hit,
            is_stale=sc_res.is_stale,
            fetched_at_utc=sc_res.fetched_at_utc,
            warning=sc_res.warning,
            quota_used_today=sc_res.quota_used_today,
            quota_limit_daily=sc_res.quota_limit_daily,
            mock_notice=match.mock_notice,
        )
        payload = LiveScorecardData(
            live_match_id=match.live_match_id,
            provider=match.provider,
            external_match_id=match.external_match_id,
            is_mock=match.is_mock,
            mock_label=_mock_label(match.is_mock),
            mock_notice=match.mock_notice,
            available=False,
            unavailable_reason=reason,
            canonical_format=match.canonical_format,
            balls_per_over=bpo,
            over_notation_note=over_note,
            innings=[],
            recent_deliveries=[],
            provider_updated_at_utc=match.provider_updated_at_utc,
            freshness=freshness,
        )
    else:
        card = sc_res.scorecard
        bpo = card.balls_per_over
        over_note = (
            "5-ball overs (The Hundred)" if bpo == 5 else f"{bpo}-ball overs"
        )
        freshness = _build_freshness(
            provider=provider,
            cache_hit=sc_res.cache_hit,
            is_stale=sc_res.is_stale,
            fetched_at_utc=sc_res.fetched_at_utc,
            warning=sc_res.warning,
            quota_used_today=sc_res.quota_used_today,
            quota_limit_daily=sc_res.quota_limit_daily,
            mock_notice=card.mock_notice,
        )
        payload = LiveScorecardData(
            live_match_id=card.live_match_id,
            provider=card.provider,
            external_match_id=card.external_match_id,
            is_mock=card.is_mock,
            mock_label=_mock_label(card.is_mock),
            mock_notice=card.mock_notice,
            available=True,
            unavailable_reason=None,
            canonical_format=card.canonical_format,
            balls_per_over=bpo,
            over_notation_note=over_note,
            innings=card.innings,
            recent_deliveries=card.recent_deliveries,
            provider_updated_at_utc=card.provider_updated_at_utc,
            freshness=freshness,
        )

    return ApiResponse(
        data=payload,
        meta={
            "provider": provider.provider_name,
            "is_mock": payload.is_mock,
            "mock_label": payload.mock_label,
            "freshness": payload.freshness.model_dump(),
        },
        provenance=load_provenance("universal"),
    )
