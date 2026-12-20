"""SQLite persistence, TTL caching, and quota/backoff tracking for live cricket feeds."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from src.services.live_normalizer import (
    NormalizedLiveMatch,
    NormalizedLiveScorecard,
    build_live_match_id,
    normalize_provider_match,
    normalize_provider_scorecard,
)
from src.services.live_providers.base import LiveCricketProvider, LiveProviderError, RawProviderMatch
from src.services.sqlite_store import DEFAULT_DB_PATH, get_connection, utc_now_iso

StatusGroup = Literal["live", "upcoming", "recent"]

LIVE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS live_matches (
    live_match_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    external_match_id TEXT NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 0,
    mock_notice TEXT,
    match_signature TEXT NOT NULL,
    canonical_historical_match_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('live', 'innings_break', 'completed', 'scheduled', 'abandoned', 'no_result')),
    status_group TEXT NOT NULL CHECK (status_group IN ('live', 'upcoming', 'recent')),
    status_detail TEXT,
    canonical_format TEXT NOT NULL,
    raw_format TEXT NOT NULL,
    format_group TEXT,
    gender TEXT NOT NULL CHECK (gender IN ('male', 'female', 'unknown')),
    team_type TEXT,
    competition TEXT NOT NULL,
    competition_tier TEXT,
    season TEXT,
    match_date TEXT NOT NULL,
    scheduled_start_utc TEXT,
    venue_id TEXT,
    venue_name TEXT,
    city TEXT,
    balls_per_over INTEGER NOT NULL DEFAULT 6,
    overs_limit INTEGER,
    team1_json TEXT NOT NULL,
    team2_json TEXT NOT NULL,
    toss_winner_name TEXT,
    toss_decision TEXT,
    winner_team_name TEXT,
    result_text TEXT,
    summary_json TEXT NOT NULL,
    provider_updated_at_utc TEXT,
    fetched_at_utc TEXT NOT NULL,
    expires_at_utc TEXT NOT NULL,
    UNIQUE(provider, external_match_id)
);

CREATE INDEX IF NOT EXISTS idx_live_matches_status_group
    ON live_matches(provider, status_group, expires_at_utc);

CREATE INDEX IF NOT EXISTS idx_live_matches_signature
    ON live_matches(match_signature);

CREATE INDEX IF NOT EXISTS idx_live_matches_date
    ON live_matches(match_date);

CREATE TABLE IF NOT EXISTS live_scorecards (
    live_match_id TEXT PRIMARY KEY REFERENCES live_matches(live_match_id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    external_match_id TEXT NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 0,
    mock_notice TEXT,
    canonical_format TEXT NOT NULL,
    balls_per_over INTEGER NOT NULL DEFAULT 6,
    innings_json TEXT NOT NULL,
    recent_deliveries_json TEXT NOT NULL,
    provider_updated_at_utc TEXT,
    fetched_at_utc TEXT NOT NULL,
    expires_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS external_entity_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('team', 'venue', 'player', 'match')),
    external_key TEXT NOT NULL,
    canonical_id TEXT NOT NULL,
    canonical_name TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(provider, entity_type, external_key)
);

CREATE INDEX IF NOT EXISTS idx_external_entity_lookup
    ON external_entity_mappings(provider, entity_type, external_key);

CREATE TABLE IF NOT EXISTS provider_sync_state (
    provider TEXT NOT NULL,
    endpoint_key TEXT NOT NULL,
    quota_date_utc TEXT NOT NULL,
    daily_calls_used INTEGER NOT NULL DEFAULT 0,
    last_fetch_utc TEXT,
    last_success_utc TEXT,
    last_error TEXT,
    backoff_until_utc TEXT,
    PRIMARY KEY (provider, endpoint_key)
);
"""


@dataclass(frozen=True)
class LiveTTLConfig:
    """Per-category TTL and quota settings for SQLite live cache."""

    live_match_ttl_seconds: int = 30
    live_scorecard_ttl_seconds: int = 25
    upcoming_ttl_seconds: int = 1800
    completed_ttl_seconds: int = 86400
    daily_quota_limit: int = 100
    default_backoff_seconds: int = 300


class LiveMatchCacheResult(BaseModel):
    """Result envelope returned by `LiveCacheService` for match listings."""

    items: list[NormalizedLiveMatch] = Field(default_factory=list)
    cache_hit: bool
    is_stale: bool
    provider: str
    fetched_at_utc: Optional[str] = None
    quota_used_today: int = 0
    quota_limit_daily: int = 100
    warning: Optional[str] = None


class LiveScorecardCacheResult(BaseModel):
    """Result envelope returned by `LiveCacheService` for match scorecards."""

    scorecard: Optional[NormalizedLiveScorecard] = None
    cache_hit: bool
    is_stale: bool
    provider: str
    fetched_at_utc: Optional[str] = None
    quota_used_today: int = 0
    quota_limit_daily: int = 100
    warning: Optional[str] = None


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _status_to_group(status: str) -> StatusGroup:
    if status in ("live", "innings_break"):
        return "live"
    if status == "scheduled":
        return "upcoming"
    return "recent"


def init_live_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    """Idempotently initialize live cache and mapping tables without modifying existing tables."""
    with get_connection(db_path) as conn:
        conn.executescript(LIVE_SCHEMA_SQL)
        # Safe additive column check for future migrations
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(live_matches)").fetchall()}
        if "status_detail" not in cols:
            conn.execute("ALTER TABLE live_matches ADD COLUMN status_detail TEXT")
    return db_path


def upsert_entity_mapping(
    db_path: Path,
    provider: str,
    entity_type: Literal["team", "venue", "player", "match"],
    external_key: str,
    canonical_id: str,
    canonical_name: Optional[str] = None,
    notes: Optional[str] = None,
) -> None:
    """Insert or update an external-to-canonical ID mapping."""
    init_live_db(db_path)
    now = utc_now_iso()
    norm_key = external_key.strip() if entity_type == "match" else external_key.strip().lower()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO external_entity_mappings
                (provider, entity_type, external_key, canonical_id, canonical_name, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider, entity_type, external_key) DO UPDATE SET
                canonical_id = excluded.canonical_id,
                canonical_name = excluded.canonical_name,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (provider, entity_type, norm_key, canonical_id, canonical_name, notes, now, now),
        )


def get_entity_mappings_map(
    db_path: Path,
    provider: str,
    entity_type: Literal["team", "venue", "player", "match"],
) -> dict[str, str]:
    """Return `{external_key: canonical_id}` dictionary for a provider and entity type."""
    init_live_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT external_key, canonical_id
            FROM external_entity_mappings
            WHERE provider = ? AND entity_type = ?
            """,
            (provider, entity_type),
        ).fetchall()
    return {str(r["external_key"]): str(r["canonical_id"]) for r in rows}


def upsert_live_match(
    db_path: Path,
    match: NormalizedLiveMatch,
    ttl_seconds: int,
    now_dt: Optional[datetime] = None,
) -> None:
    """Atomically insert or update one normalized live/recent/scheduled match in SQLite."""
    init_live_db(db_path)
    now = now_dt or datetime.now(timezone.utc)
    fetched_iso = now.isoformat()
    expires_iso = (now + timedelta(seconds=max(0, ttl_seconds))).isoformat()
    status_group = _status_to_group(match.status)

    summary_payload = {
        "innings_scores": [s.model_dump() for s in match.innings_scores],
        "crease_state": match.crease_state.model_dump() if match.crease_state else None,
    }

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO live_matches (
                live_match_id, provider, external_match_id, is_mock, mock_notice,
                match_signature, canonical_historical_match_id, status, status_group,
                status_detail, canonical_format, raw_format, format_group, gender,
                team_type, competition, competition_tier, season, match_date,
                scheduled_start_utc, venue_id, venue_name, city, balls_per_over,
                overs_limit, team1_json, team2_json, toss_winner_name, toss_decision,
                winner_team_name, result_text, summary_json, provider_updated_at_utc,
                fetched_at_utc, expires_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider, external_match_id) DO UPDATE SET
                is_mock = excluded.is_mock,
                mock_notice = excluded.mock_notice,
                match_signature = excluded.match_signature,
                canonical_historical_match_id = COALESCE(excluded.canonical_historical_match_id, live_matches.canonical_historical_match_id),
                status = excluded.status,
                status_group = excluded.status_group,
                status_detail = excluded.status_detail,
                canonical_format = excluded.canonical_format,
                raw_format = excluded.raw_format,
                format_group = excluded.format_group,
                gender = excluded.gender,
                team_type = excluded.team_type,
                competition = excluded.competition,
                competition_tier = excluded.competition_tier,
                season = excluded.season,
                match_date = excluded.match_date,
                scheduled_start_utc = excluded.scheduled_start_utc,
                venue_id = COALESCE(excluded.venue_id, live_matches.venue_id),
                venue_name = excluded.venue_name,
                city = excluded.city,
                balls_per_over = excluded.balls_per_over,
                overs_limit = excluded.overs_limit,
                team1_json = excluded.team1_json,
                team2_json = excluded.team2_json,
                toss_winner_name = excluded.toss_winner_name,
                toss_decision = excluded.toss_decision,
                winner_team_name = excluded.winner_team_name,
                result_text = excluded.result_text,
                summary_json = excluded.summary_json,
                provider_updated_at_utc = excluded.provider_updated_at_utc,
                fetched_at_utc = excluded.fetched_at_utc,
                expires_at_utc = excluded.expires_at_utc
            """,
            (
                match.live_match_id,
                match.provider,
                match.external_match_id,
                1 if match.is_mock else 0,
                match.mock_notice,
                match.match_signature,
                match.canonical_historical_match_id,
                match.status,
                status_group,
                match.status_detail,
                match.canonical_format,
                match.raw_format,
                match.format_group,
                match.gender,
                match.team_type,
                match.competition,
                match.competition_tier,
                match.season,
                match.match_date,
                match.scheduled_start_utc,
                match.venue_id,
                match.venue_name,
                match.city,
                match.balls_per_over,
                match.overs_limit,
                match.team1.model_dump_json(),
                match.team2.model_dump_json(),
                match.toss_winner_name,
                match.toss_decision,
                match.winner_team_name,
                match.result_text,
                json.dumps(summary_payload),
                match.provider_updated_at_utc,
                fetched_iso,
                expires_iso,
            ),
        )


def _deserialize_match_row(row: Any) -> NormalizedLiveMatch:
    summary = json.loads(row["summary_json"])
    return NormalizedLiveMatch(
        live_match_id=row["live_match_id"],
        provider=row["provider"],
        external_match_id=row["external_match_id"],
        is_mock=bool(row["is_mock"]),
        mock_notice=row["mock_notice"],
        match_signature=row["match_signature"],
        canonical_historical_match_id=row["canonical_historical_match_id"],
        status=row["status"],
        status_detail=row["status_detail"],
        canonical_format=row["canonical_format"],
        raw_format=row["raw_format"],
        format_group=row["format_group"],
        gender=row["gender"],
        team_type=row["team_type"],
        competition=row["competition"],
        competition_tier=row["competition_tier"],
        season=row["season"],
        match_date=row["match_date"],
        scheduled_start_utc=row["scheduled_start_utc"],
        venue_id=row["venue_id"],
        venue_name=row["venue_name"],
        city=row["city"],
        balls_per_over=int(row["balls_per_over"]),
        overs_limit=row["overs_limit"],
        team1=json.loads(row["team1_json"]),
        team2=json.loads(row["team2_json"]),
        toss_winner_name=row["toss_winner_name"],
        toss_decision=row["toss_decision"],
        winner_team_name=row["winner_team_name"],
        result_text=row["result_text"],
        innings_scores=summary.get("innings_scores", []),
        crease_state=summary.get("crease_state"),
        provider_updated_at_utc=row["provider_updated_at_utc"],
    )


def list_cached_matches(
    db_path: Path,
    provider: str,
    status_group: Optional[StatusGroup] = None,
) -> tuple[list[NormalizedLiveMatch], Optional[str], Optional[str]]:
    """Return cached matches along with `(oldest_expires_at, newest_fetched_at)`."""
    init_live_db(db_path)
    clauses = ["provider = ?"]
    params: list[Any] = [provider]
    if status_group is not None:
        clauses.append("status_group = ?")
        params.append(status_group)
    where_sql = " AND ".join(clauses)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM live_matches
            WHERE {where_sql}
            ORDER BY match_date DESC, live_match_id ASC
            """,
            params,
        ).fetchall()

    if not rows:
        return [], None, None
    oldest_exp = min(str(r["expires_at_utc"]) for r in rows)
    newest_fetch = max(str(r["fetched_at_utc"]) for r in rows)
    return [_deserialize_match_row(r) for r in rows], oldest_exp, newest_fetch


def upsert_live_scorecard(
    db_path: Path,
    scorecard: NormalizedLiveScorecard,
    ttl_seconds: int,
    now_dt: Optional[datetime] = None,
) -> None:
    """Atomically insert or update a match scorecard in SQLite."""
    init_live_db(db_path)
    now = now_dt or datetime.now(timezone.utc)
    fetched_iso = now.isoformat()
    expires_iso = (now + timedelta(seconds=max(0, ttl_seconds))).isoformat()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO live_scorecards (
                live_match_id, provider, external_match_id, is_mock, mock_notice,
                canonical_format, balls_per_over, innings_json, recent_deliveries_json,
                provider_updated_at_utc, fetched_at_utc, expires_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(live_match_id) DO UPDATE SET
                is_mock = excluded.is_mock,
                mock_notice = excluded.mock_notice,
                canonical_format = excluded.canonical_format,
                balls_per_over = excluded.balls_per_over,
                innings_json = excluded.innings_json,
                recent_deliveries_json = excluded.recent_deliveries_json,
                provider_updated_at_utc = excluded.provider_updated_at_utc,
                fetched_at_utc = excluded.fetched_at_utc,
                expires_at_utc = excluded.expires_at_utc
            """,
            (
                scorecard.live_match_id,
                scorecard.provider,
                scorecard.external_match_id,
                1 if scorecard.is_mock else 0,
                scorecard.mock_notice,
                scorecard.canonical_format,
                scorecard.balls_per_over,
                json.dumps(scorecard.innings),
                json.dumps(scorecard.recent_deliveries),
                scorecard.provider_updated_at_utc,
                fetched_iso,
                expires_iso,
            ),
        )


def get_cached_scorecard(
    db_path: Path,
    live_match_id: str,
) -> tuple[Optional[NormalizedLiveScorecard], Optional[str], Optional[str]]:
    """Return cached scorecard `(scorecard, expires_at_utc, fetched_at_utc)`."""
    init_live_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM live_scorecards WHERE live_match_id = ?",
            (live_match_id,),
        ).fetchone()
    if row is None:
        return None, None, None
    card = NormalizedLiveScorecard(
        live_match_id=row["live_match_id"],
        provider=row["provider"],
        external_match_id=row["external_match_id"],
        is_mock=bool(row["is_mock"]),
        mock_notice=row["mock_notice"],
        canonical_format=row["canonical_format"],
        balls_per_over=int(row["balls_per_over"]),
        innings=json.loads(row["innings_json"]),
        recent_deliveries=json.loads(row["recent_deliveries_json"]),
        provider_updated_at_utc=row["provider_updated_at_utc"],
    )
    return card, str(row["expires_at_utc"]), str(row["fetched_at_utc"])


def _get_quota_used_today(db_path: Path, provider: str, quota_date: str) -> int:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(daily_calls_used), 0) AS total_calls
            FROM provider_sync_state
            WHERE provider = ? AND quota_date_utc = ?
            """,
            (provider, quota_date),
        ).fetchone()
    return int(row["total_calls"]) if row is not None else 0


def _get_endpoint_sync_state(db_path: Path, provider: str, endpoint_key: str) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM provider_sync_state WHERE provider = ? AND endpoint_key = ?",
            (provider, endpoint_key),
        ).fetchone()
    return dict(row) if row is not None else None


def _record_sync_attempt(
    db_path: Path,
    provider: str,
    endpoint_key: str,
    now_dt: datetime,
    success: bool,
    error_message: Optional[str] = None,
    backoff_seconds: Optional[int] = None,
) -> None:
    today = now_dt.strftime("%Y-%m-%d")
    now_iso = now_dt.isoformat()
    backoff_iso = (
        (now_dt + timedelta(seconds=backoff_seconds)).isoformat()
        if backoff_seconds is not None and backoff_seconds > 0
        else None
    )
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT quota_date_utc, daily_calls_used FROM provider_sync_state WHERE provider = ? AND endpoint_key = ?",
            (provider, endpoint_key),
        ).fetchone()
        prev_calls = (
            int(existing["daily_calls_used"])
            if existing is not None and existing["quota_date_utc"] == today
            else 0
        )
        new_calls = prev_calls + 1
        conn.execute(
            """
            INSERT INTO provider_sync_state
                (provider, endpoint_key, quota_date_utc, daily_calls_used, last_fetch_utc, last_success_utc, last_error, backoff_until_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider, endpoint_key) DO UPDATE SET
                quota_date_utc = excluded.quota_date_utc,
                daily_calls_used = excluded.daily_calls_used,
                last_fetch_utc = excluded.last_fetch_utc,
                last_success_utc = COALESCE(excluded.last_success_utc, provider_sync_state.last_success_utc),
                last_error = excluded.last_error,
                backoff_until_utc = excluded.backoff_until_utc
            """,
            (
                provider,
                endpoint_key,
                today,
                new_calls,
                now_iso,
                now_iso if success else None,
                error_message,
                None if success else backoff_iso,
            ),
        )


class LiveCacheService:
    """Coordinates SQLite TTL caching, quota/backoff protection, normalization, and stale fallback."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        ttl_config: Optional[LiveTTLConfig] = None,
        known_teams_catalog: Optional[dict[tuple[str, str], tuple[str, str]]] = None,
    ) -> None:
        self.db_path = db_path
        self.ttl_config = ttl_config or LiveTTLConfig()
        self.known_teams_catalog = known_teams_catalog
        init_live_db(self.db_path)

    def _ttl_for_status_group(self, status_group: StatusGroup) -> int:
        if status_group == "live":
            return self.ttl_config.live_match_ttl_seconds
        if status_group == "upcoming":
            return self.ttl_config.upcoming_ttl_seconds
        return self.ttl_config.completed_ttl_seconds

    def get_matches(
        self,
        provider: LiveCricketProvider,
        status_group: StatusGroup,
        force_refresh: bool = False,
        now_dt: Optional[datetime] = None,
    ) -> LiveMatchCacheResult:
        """Return fresh cached matches or fetch from provider with quota/backoff/stale fallback."""
        now = now_dt or datetime.now(timezone.utc)
        today = now.strftime("%Y-%m-%d")
        prov_name = provider.provider_name
        endpoint_key = f"matches:{status_group}"

        cached, oldest_exp, newest_fetch = list_cached_matches(
            self.db_path, prov_name, status_group=status_group
        )
        exp_dt = _parse_iso(oldest_exp)
        is_fresh = bool(cached and exp_dt is not None and exp_dt > now)

        if is_fresh and not force_refresh:
            return LiveMatchCacheResult(
                items=cached,
                cache_hit=True,
                is_stale=False,
                provider=prov_name,
                fetched_at_utc=newest_fetch,
                quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
                quota_limit_daily=self.ttl_config.daily_quota_limit,
            )

        # Check backoff window
        sync_state = _get_endpoint_sync_state(self.db_path, prov_name, endpoint_key)
        backoff_dt = _parse_iso(sync_state["backoff_until_utc"]) if sync_state else None
        if backoff_dt is not None and backoff_dt > now:
            return LiveMatchCacheResult(
                items=cached,
                cache_hit=bool(cached),
                is_stale=True,
                provider=prov_name,
                fetched_at_utc=newest_fetch,
                quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
                quota_limit_daily=self.ttl_config.daily_quota_limit,
                warning=f"Provider '{prov_name}' is in backoff until {backoff_dt.isoformat()}; returning cached data.",
            )

        # Check daily quota limit
        quota_used = _get_quota_used_today(self.db_path, prov_name, today)
        if quota_used >= self.ttl_config.daily_quota_limit:
            return LiveMatchCacheResult(
                items=cached,
                cache_hit=bool(cached),
                is_stale=True,
                provider=prov_name,
                fetched_at_utc=newest_fetch,
                quota_used_today=quota_used,
                quota_limit_daily=self.ttl_config.daily_quota_limit,
                warning=f"Daily quota limit ({self.ttl_config.daily_quota_limit}) reached for '{prov_name}'; returning cached data.",
            )

        # Fetch upstream from provider
        try:
            raw_list: list[RawProviderMatch]
            if status_group == "live":
                raw_list = provider.fetch_live_matches()
            elif status_group == "upcoming":
                raw_list = provider.fetch_upcoming_fixtures()
            else:
                raw_list = provider.fetch_recent_matches()
        except Exception as exc:
            backoff_s = (
                exc.retry_after_seconds
                if isinstance(exc, LiveProviderError) and exc.retry_after_seconds
                else self.ttl_config.default_backoff_seconds
            )
            _record_sync_attempt(
                self.db_path,
                prov_name,
                endpoint_key,
                now,
                success=False,
                error_message=str(exc),
                backoff_seconds=backoff_s,
            )
            return LiveMatchCacheResult(
                items=cached,
                cache_hit=bool(cached),
                is_stale=True,
                provider=prov_name,
                fetched_at_utc=newest_fetch,
                quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
                quota_limit_daily=self.ttl_config.daily_quota_limit,
                warning=f"Provider fetch failed ({exc}); serving stale cache.",
            )

        team_map = get_entity_mappings_map(self.db_path, prov_name, "team")
        venue_map = get_entity_mappings_map(self.db_path, prov_name, "venue")
        match_map = get_entity_mappings_map(self.db_path, prov_name, "match")

        ttl = self._ttl_for_status_group(status_group)
        normalized: list[NormalizedLiveMatch] = []
        for raw in raw_list:
            norm = normalize_provider_match(
                raw,
                team_mappings=team_map,
                venue_mappings=venue_map,
                match_mappings=match_map,
                known_teams_catalog=self.known_teams_catalog,
            )
            upsert_live_match(self.db_path, norm, ttl_seconds=ttl, now_dt=now)
            normalized.append(norm)

        _record_sync_attempt(self.db_path, prov_name, endpoint_key, now, success=True)
        return LiveMatchCacheResult(
            items=normalized,
            cache_hit=False,
            is_stale=False,
            provider=prov_name,
            fetched_at_utc=now.isoformat(),
            quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
            quota_limit_daily=self.ttl_config.daily_quota_limit,
        )

    def get_scorecard(
        self,
        provider: LiveCricketProvider,
        external_match_id: str,
        force_refresh: bool = False,
        now_dt: Optional[datetime] = None,
    ) -> LiveScorecardCacheResult:
        """Return fresh cached scorecard or fetch from provider with stale-cache fallback."""
        now = now_dt or datetime.now(timezone.utc)
        today = now.strftime("%Y-%m-%d")
        prov_name = provider.provider_name
        live_match_id = build_live_match_id(prov_name, external_match_id)
        endpoint_key = f"scorecard:{external_match_id}"

        cached_card, exp_iso, fetch_iso = get_cached_scorecard(self.db_path, live_match_id)
        exp_dt = _parse_iso(exp_iso)
        is_fresh = bool(cached_card is not None and exp_dt is not None and exp_dt > now)

        if is_fresh and not force_refresh:
            return LiveScorecardCacheResult(
                scorecard=cached_card,
                cache_hit=True,
                is_stale=False,
                provider=prov_name,
                fetched_at_utc=fetch_iso,
                quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
                quota_limit_daily=self.ttl_config.daily_quota_limit,
            )

        quota_used = _get_quota_used_today(self.db_path, prov_name, today)
        if quota_used >= self.ttl_config.daily_quota_limit:
            return LiveScorecardCacheResult(
                scorecard=cached_card,
                cache_hit=cached_card is not None,
                is_stale=True,
                provider=prov_name,
                fetched_at_utc=fetch_iso,
                quota_used_today=quota_used,
                quota_limit_daily=self.ttl_config.daily_quota_limit,
                warning=f"Daily quota limit ({self.ttl_config.daily_quota_limit}) reached; serving cached scorecard.",
            )

        try:
            raw_card = provider.fetch_match_scorecard(external_match_id)
        except Exception as exc:
            backoff_s = (
                exc.retry_after_seconds
                if isinstance(exc, LiveProviderError) and exc.retry_after_seconds
                else self.ttl_config.default_backoff_seconds
            )
            _record_sync_attempt(
                self.db_path,
                prov_name,
                endpoint_key,
                now,
                success=False,
                error_message=str(exc),
                backoff_seconds=backoff_s,
            )
            return LiveScorecardCacheResult(
                scorecard=cached_card,
                cache_hit=cached_card is not None,
                is_stale=True,
                provider=prov_name,
                fetched_at_utc=fetch_iso,
                quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
                quota_limit_daily=self.ttl_config.daily_quota_limit,
                warning=f"Scorecard fetch failed ({exc}); serving stale cache.",
            )

        _record_sync_attempt(self.db_path, prov_name, endpoint_key, now, success=True)
        if raw_card is None:
            return LiveScorecardCacheResult(
                scorecard=cached_card,
                cache_hit=cached_card is not None,
                is_stale=cached_card is not None,
                provider=prov_name,
                fetched_at_utc=fetch_iso,
                quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
                quota_limit_daily=self.ttl_config.daily_quota_limit,
            )

        # Read format/status metadata from cached live_match row if present
        match_rows, _, _ = list_cached_matches(self.db_path, prov_name)
        matched_row = next((m for m in match_rows if m.live_match_id == live_match_id), None)
        cf = matched_row.canonical_format if matched_row else "Unknown"
        bpo = matched_row.balls_per_over if matched_row else 6
        ttl = (
            self.ttl_config.completed_ttl_seconds
            if matched_row and matched_row.status in ("completed", "abandoned", "no_result")
            else self.ttl_config.live_scorecard_ttl_seconds
        )

        norm_card = normalize_provider_scorecard(raw_card, canonical_format=cf, balls_per_over=bpo)
        if matched_row is not None:
            upsert_live_scorecard(self.db_path, norm_card, ttl_seconds=ttl, now_dt=now)

        return LiveScorecardCacheResult(
            scorecard=norm_card,
            cache_hit=False,
            is_stale=False,
            provider=prov_name,
            fetched_at_utc=now.isoformat(),
            quota_used_today=_get_quota_used_today(self.db_path, prov_name, today),
            quota_limit_daily=self.ttl_config.daily_quota_limit,
        )


def get_live_status_snapshot(
    db_path: Path,
    provider_name: str,
    ttl_config: LiveTTLConfig,
    now_dt: Optional[datetime] = None,
) -> dict[str, Any]:
    """Return SQLite cache counts, daily quota status, backoff status, and latest sync error."""
    init_live_db(db_path)
    now = now_dt or datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")

    with get_connection(db_path) as conn:
        group_rows = conn.execute(
            """
            SELECT status_group, COUNT(*) AS cnt
            FROM live_matches
            WHERE provider = ?
            GROUP BY status_group
            """,
            (provider_name,),
        ).fetchall()
        scorecard_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM live_scorecards WHERE provider = ?",
            (provider_name,),
        ).fetchone()
        mapping_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM external_entity_mappings WHERE provider = ?",
            (provider_name,),
        ).fetchone()
        sync_rows = conn.execute(
            """
            SELECT endpoint_key, quota_date_utc, daily_calls_used, last_fetch_utc,
                   last_success_utc, last_error, backoff_until_utc
            FROM provider_sync_state
            WHERE provider = ?
            ORDER BY last_fetch_utc DESC
            """,
            (provider_name,),
        ).fetchall()

    counts = {"live": 0, "upcoming": 0, "recent": 0}
    for r in group_rows:
        grp = str(r["status_group"])
        if grp in counts:
            counts[grp] = int(r["cnt"])
    total_matches = sum(counts.values())
    scorecard_count = int(scorecard_row["cnt"]) if scorecard_row is not None else 0
    mapping_count = int(mapping_row["cnt"]) if mapping_row is not None else 0

    calls_used_today = sum(
        int(r["daily_calls_used"]) for r in sync_rows if str(r["quota_date_utc"]) == today
    )
    calls_remaining = max(0, ttl_config.daily_quota_limit - calls_used_today)
    quota_exhausted = calls_used_today >= ttl_config.daily_quota_limit

    last_fetch_utc = next((str(r["last_fetch_utc"]) for r in sync_rows if r["last_fetch_utc"]), None)
    last_success_utc = next(
        (str(r["last_success_utc"]) for r in sync_rows if r["last_success_utc"]), None
    )
    last_error = next((str(r["last_error"]) for r in sync_rows if r["last_error"]), None)

    active_backoffs: list[datetime] = []
    for r in sync_rows:
        b_dt = _parse_iso(r["backoff_until_utc"])
        if b_dt is not None and b_dt > now:
            active_backoffs.append(b_dt)
    backoff_until_utc = max(active_backoffs).isoformat() if active_backoffs else None

    return {
        "cache_counts": {
            "live": counts["live"],
            "upcoming": counts["upcoming"],
            "recent": counts["recent"],
            "total_matches": total_matches,
            "scorecards": scorecard_count,
            "entity_mappings": mapping_count,
        },
        "quota_guard": {
            "daily_limit": ttl_config.daily_quota_limit,
            "calls_used_today": calls_used_today,
            "calls_remaining_today": calls_remaining,
            "quota_exhausted": quota_exhausted,
            "backoff_active": backoff_until_utc is not None,
            "backoff_until_utc": backoff_until_utc,
        },
        "last_fetch_utc": last_fetch_utc,
        "last_success_utc": last_success_utc,
        "last_error": last_error,
    }
