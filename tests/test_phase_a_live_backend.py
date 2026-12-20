"""Phase A unit tests: provider-independent live data SQLite core, normalizer, mock provider & TTL cache."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.ml.registry import init_model_runs_table
from src.services.live_normalizer import (
    build_match_signature,
    normalize_live_format,
    normalize_live_gender,
    normalize_provider_match,
)
from src.services.live_providers import (
    MOCK_DATA_NOTICE,
    LiveCricketProvider,
    LiveProviderError,
    MockFixtureProvider,
    RawProviderMatch,
    RawProviderTeam,
)
from src.services.live_store import (
    LiveCacheService,
    LiveTTLConfig,
    get_entity_mappings_map,
    init_live_db,
    list_cached_matches,
    upsert_entity_mapping,
    upsert_live_match,
)
from src.services.sqlite_store import (
    create_session,
    create_tactical_plan,
    get_connection,
    init_db,
    list_sessions,
    list_tactical_plans,
)


def _sample_raw_match(**overrides) -> RawProviderMatch:
    base = dict(
        external_match_id="ext_m_101",
        provider="mock",
        is_mock=True,
        mock_notice=MOCK_DATA_NOTICE,
        status="live",
        raw_format="T20",
        raw_gender="male",
        team_type="club",
        competition="Indian Premier League",
        season="2026",
        match_date="2026-04-12",
        venue_name="Wankhede Stadium",
        external_venue_id="VEN_WANKHEDE",
        balls_per_over=6,
        overs_limit=20,
        team1=RawProviderTeam(external_team_id="TM_MI", name="Mumbai Indians", short_name="MI"),
        team2=RawProviderTeam(
            external_team_id="TM_RCB", name="Royal Challengers Bangalore", short_name="RCB"
        ),
    )
    base.update(overrides)
    return RawProviderMatch(**base)


def test_sqlite_creation_persistence_and_repeat_init(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_a.db"
    init_live_db(db_path)
    init_live_db(db_path)

    with get_connection(db_path) as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

    assert {
        "live_matches",
        "live_scorecards",
        "external_entity_mappings",
        "provider_sync_state",
    }.issubset(tables)

    now = datetime(2026, 4, 12, 14, 0, tzinfo=timezone.utc)
    norm1 = normalize_provider_match(_sample_raw_match(status_detail="Innings 1"))
    upsert_live_match(db_path, norm1, ttl_seconds=30, now_dt=now)

    # Repeat upsert updates existing row rather than inserting duplicates
    norm2 = normalize_provider_match(_sample_raw_match(status_detail="Innings 2"))
    upsert_live_match(db_path, norm2, ttl_seconds=30, now_dt=now + timedelta(seconds=10))

    init_live_db(db_path)
    items, _, _ = list_cached_matches(db_path, provider="mock")
    assert len(items) == 1
    assert items[0].status_detail == "Innings 2"


def test_existing_sqlite_tables_and_records_remain_intact(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy_plus_live.db"
    init_db(db_path)
    init_model_runs_table(db_path)

    session = create_session(
        db_path=db_path,
        session_date="2026-04-01",
        session_type="batting",
        duration_minutes=60,
        match_format="T20",
    )
    plan = create_tactical_plan(
        db_path=db_path,
        title="Death Bowling Plan",
        plan_type="bowling",
        plan_data={"overs": "16-20"},
        match_format="T20",
        team_id="mi",
    )

    # Initialize live tables repeatedly on existing database
    init_live_db(db_path)
    init_live_db(db_path)

    sessions, session_total = list_sessions(db_path)
    plans, plan_total = list_tactical_plans(db_path)
    assert session_total == 1 and len(sessions) == 1
    assert sessions[0]["id"] == session["id"]
    assert plan_total == 1 and len(plans) == 1
    assert plans[0]["id"] == plan["id"]

    with get_connection(db_path) as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    assert {
        "practice_sessions",
        "practice_entries",
        "user_goals",
        "tactical_plans",
        "model_runs",
        "live_matches",
        "live_scorecards",
        "external_entity_mappings",
        "provider_sync_state",
    }.issubset(tables)


def test_mock_provider_fixtures_and_scorecards() -> None:
    provider = MockFixtureProvider()
    assert isinstance(provider, LiveCricketProvider)
    assert provider.provider_name == "mock"
    assert provider.is_mock is True

    live = provider.fetch_live_matches()
    recent = provider.fetch_recent_matches()
    upcoming = provider.fetch_upcoming_fixtures()
    all_matches = live + recent + upcoming

    assert len(live) >= 2
    assert len(recent) >= 1
    assert len(upcoming) >= 2
    assert all(m.is_mock is True and m.mock_notice == MOCK_DATA_NOTICE for m in all_matches)

    statuses = {m.status for m in all_matches}
    assert {"live", "innings_break", "completed", "scheduled"}.issubset(statuses)

    genders = {m.raw_gender for m in all_matches}
    assert {"male", "female"}.issubset(genders)

    formats = {m.raw_format for m in all_matches}
    assert {"Test", "ODI", "T20I", "T20", "Hundred"}.issubset(formats)

    ipl_card = provider.fetch_match_scorecard("mock_ipl_t20_live_001")
    assert ipl_card is not None
    assert ipl_card.is_mock is True
    assert len(ipl_card.innings) == 2
    assert len(ipl_card.recent_deliveries) >= 1

    hundred_card = provider.fetch_match_scorecard("mock_hundred_w_done_004")
    assert hundred_card is not None
    assert hundred_card.is_mock is True
    assert len(hundred_card.innings) >= 1
    hundred_raw = next(m for m in all_matches if m.external_match_id == "mock_hundred_w_done_004")
    hundred_norm = normalize_provider_match(hundred_raw)
    assert hundred_norm.canonical_format == "Hundred"
    assert hundred_norm.balls_per_over == 5

    assert provider.fetch_match_scorecard("does_not_exist") is None


def test_format_gender_and_team_normalization(tmp_path: Path) -> None:
    assert normalize_live_format("T20I", None, "international") == ("T20I", "T20", 6)
    assert normalize_live_format("The Hundred", 5, "club") == ("Hundred", "T20", 5)
    assert normalize_live_format("100-ball", None, "club") == ("Hundred", "T20", 5)
    assert normalize_live_format("Test", None, "international") == ("Test", "Test_FC", 6)
    assert normalize_live_format("Mystery Exhibition", None, None) == ("Unknown", None, 6)

    assert normalize_live_gender("women", "WPL") == "female"
    assert normalize_live_gender(None, "Women's Premier League") == "female"
    assert normalize_live_gender(None, "Bilateral", ["Australia Women", "India Women"]) == "female"
    assert normalize_live_gender("men", "IPL") == "male"
    assert normalize_live_gender(None, "Local Cup", ["City XI", "Town XI"]) == "unknown"

    # Known IPL team resolves without inventing IDs; unknown team stays unmapped (None)
    norm_known = normalize_provider_match(_sample_raw_match())
    assert norm_known.team1.canonical_team_id == "mi"
    assert norm_known.team2.canonical_team_id == "rcb"

    raw_unknown = _sample_raw_match(
        competition="County Warmup",
        team_type="club",
        team1=RawProviderTeam(external_team_id="EXT_T1", name="Uncharted Strikers"),
        team2=RawProviderTeam(external_team_id="EXT_T2", name="Harbor Rockets"),
    )
    norm_unmapped = normalize_provider_match(raw_unknown)
    assert norm_unmapped.team1.canonical_team_id is None
    assert norm_unmapped.team1.raw_team_name == "Uncharted Strikers"
    assert norm_unmapped.team1.mapping_source == "unmapped"
    assert norm_unmapped.team2.canonical_team_id is None

    # Explicit SQLite entity mapping (including uppercase external_team_id) resolves team cleanly
    db_path = tmp_path / "mappings.db"
    upsert_entity_mapping(db_path, "mock", "team", "EXT_T1", "uncharted_canonical", "Uncharted")
    upsert_entity_mapping(db_path, "mock", "venue", "VEN_WANKHEDE", "v_wankhede", "Wankhede")
    team_map = get_entity_mappings_map(db_path, "mock", "team")
    venue_map = get_entity_mappings_map(db_path, "mock", "venue")

    norm_mapped = normalize_provider_match(
        raw_unknown, team_mappings=team_map, venue_mappings=venue_map
    )
    assert norm_mapped.team1.canonical_team_id == "uncharted_canonical"
    assert norm_mapped.team1.mapping_source == "entity_map"
    assert norm_mapped.venue_id == "v_wankhede"


def test_duplicate_detection_and_signature_collisions() -> None:
    sig_ab = build_match_signature("2026-04-12", "T20", "male", "mi", "rcb", "IPL", "Wankhede")
    sig_ba = build_match_signature("2026-04-12", "T20", "male", "rcb", "mi", "IPL", "Wankhede")
    assert sig_ab == sig_ba

    # Collision checks across date, format, gender, competition, and venue (e.g. same-day doubleheader)
    sig_other_date = build_match_signature(
        "2026-04-13", "T20", "male", "mi", "rcb", "IPL", "Wankhede"
    )
    sig_other_gender = build_match_signature(
        "2026-04-12", "T20", "female", "mi", "rcb", "IPL", "Wankhede"
    )
    sig_other_format = build_match_signature(
        "2026-04-12", "ODI", "male", "mi", "rcb", "IPL", "Wankhede"
    )
    sig_other_venue = build_match_signature(
        "2026-04-12", "T20", "male", "mi", "rcb", "IPL", "M Chinnaswamy Stadium"
    )
    assert len({sig_ab, sig_other_date, sig_other_gender, sig_other_format, sig_other_venue}) == 5


def test_ttl_cache_hit_miss_stale_fallback_backoff_and_quota(tmp_path: Path) -> None:
    db_path = tmp_path / "cache.db"
    ttl_cfg = LiveTTLConfig(
        live_match_ttl_seconds=30,
        live_scorecard_ttl_seconds=25,
        upcoming_ttl_seconds=1800,
        completed_ttl_seconds=86400,
        daily_quota_limit=3,
        default_backoff_seconds=120,
    )
    cache = LiveCacheService(db_path=db_path, ttl_config=ttl_cfg)
    provider = MockFixtureProvider()
    t0 = datetime(2026, 4, 12, 15, 0, tzinfo=timezone.utc)

    # 1. Cold miss fetches upstream and uses 1 quota unit
    res1 = cache.get_matches(provider, "live", now_dt=t0)
    assert res1.cache_hit is False
    assert res1.is_stale is False
    assert res1.quota_used_today == 1
    assert provider.call_count == 1
    assert len(res1.items) >= 2

    # 2. Warm TTL hit returns cache with zero upstream calls
    res2 = cache.get_matches(provider, "live", now_dt=t0 + timedelta(seconds=10))
    assert res2.cache_hit is True
    assert res2.is_stale is False
    assert res2.quota_used_today == 1
    assert provider.call_count == 1

    # 3. Expired TTL refetches successfully
    res3 = cache.get_matches(provider, "live", now_dt=t0 + timedelta(seconds=45))
    assert res3.cache_hit is False
    assert res3.is_stale is False
    assert res3.quota_used_today == 2
    assert provider.call_count == 2

    # 4. Scorecard cold miss + warm hit
    sc1 = cache.get_scorecard(provider, "mock_ipl_t20_live_001", now_dt=t0 + timedelta(seconds=46))
    assert sc1.cache_hit is False
    assert sc1.is_stale is False
    assert sc1.scorecard is not None
    assert sc1.quota_used_today == 3
    assert provider.call_count == 3

    sc_hit = cache.get_scorecard(
        provider, "mock_ipl_t20_live_001", now_dt=t0 + timedelta(seconds=55)
    )
    assert sc_hit.cache_hit is True
    assert sc_hit.is_stale is False
    assert sc_hit.scorecard is not None
    assert provider.call_count == 3

    # 5. Daily quota exhaustion blocks upstream call and returns stale cached data
    res_quota = cache.get_matches(provider, "live", now_dt=t0 + timedelta(seconds=100))
    assert res_quota.cache_hit is True
    assert res_quota.is_stale is True
    assert res_quota.quota_used_today == 3
    assert res_quota.warning is not None and "quota limit" in res_quota.warning.lower()
    assert provider.call_count == 3

    # 6. Next UTC day resets daily quota; upstream failure triggers backoff & stale fallback
    t_next_day = t0 + timedelta(days=1)
    failing_provider = MockFixtureProvider(
        raise_error=LiveProviderError(
            code="RATE_LIMIT",
            message="429 Too Many Requests",
            status_code=429,
            retry_after_seconds=90,
        )
    )
    res_fail = cache.get_matches(failing_provider, "live", now_dt=t_next_day)
    assert res_fail.cache_hit is True
    assert res_fail.is_stale is True
    assert len(res_fail.items) >= 2
    assert res_fail.warning is not None and "stale cache" in res_fail.warning.lower()
    assert failing_provider.call_count == 1

    # During backoff window, healthy provider is NOT called until backoff expires
    healthy_next = MockFixtureProvider()
    res_backoff = cache.get_matches(
        healthy_next, "live", now_dt=t_next_day + timedelta(seconds=30)
    )
    assert res_backoff.is_stale is True
    assert res_backoff.warning is not None and "backoff" in res_backoff.warning.lower()
    assert healthy_next.call_count == 0
