"""Integration and error-handling tests for Phase B Live Cricket API (`/api/v1/live/*`)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.live import get_db_path, get_live_provider, get_ttl_config
from src.services import live_store
from src.services.live_providers import (
    MOCK_DATA_NOTICE,
    LiveProviderError,
    MockFixtureProvider,
)
from src.services.live_store import LiveTTLConfig


@pytest.fixture()
def live_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return FastAPI TestClient wired to an isolated tmp_path SQLite DB and MockFixtureProvider."""
    temp_db = tmp_path / "test_live_api.db"
    live_store.init_live_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    app.dependency_overrides[get_live_provider] = lambda: MockFixtureProvider()
    app.dependency_overrides[get_ttl_config] = lambda: LiveTTLConfig()
    return TestClient(app), temp_db


def test_live_status_cold_and_after_requests_never_exposes_secrets(
    live_client: tuple[TestClient, Path],
) -> None:
    client, _ = live_client

    cold = client.get(f"{API_V1_PREFIX}/live/status")
    assert cold.status_code == 200
    body = cold.json()
    assert body["meta"]["is_mock"] is True
    assert body["meta"]["mock_label"] == "MOCK DATA"
    assert "provenance" in body

    data = body["data"]
    assert data["configured"] is True
    assert data["provider_name"] == "mock"
    assert data["is_mock"] is True
    assert data["data_mode"] == "MOCK DATA"
    assert "MOCK DATA" in data["disclaimer"]
    assert data["mock_notice"] == MOCK_DATA_NOTICE
    assert data["api_key_configured"] is False
    assert "api_key" not in {k for k in data if k != "api_key_configured"}
    assert data["cache_counts"] == {
        "live": 0,
        "upcoming": 0,
        "recent": 0,
        "total_matches": 0,
        "scorecards": 0,
        "entity_mappings": 0,
    }
    assert data["quota_guard"]["daily_limit"] == 100
    assert data["quota_guard"]["calls_used_today"] == 0
    assert data["last_error"] is None

    # Populate matches & 1 scorecard, then verify status counts update
    assert client.get(f"{API_V1_PREFIX}/live/matches?status=all").status_code == 200
    assert (
        client.get(
            f"{API_V1_PREFIX}/live/matches/mock:mock_ipl_t20_live_001/scorecard"
        ).status_code
        == 200
    )

    warm = client.get(f"{API_V1_PREFIX}/live/status").json()["data"]
    assert warm["cache_counts"]["total_matches"] == 6
    assert warm["cache_counts"]["live"] == 3
    assert warm["cache_counts"]["upcoming"] == 2
    assert warm["cache_counts"]["recent"] == 1
    assert warm["cache_counts"]["scorecards"] == 1
    assert warm["quota_guard"]["calls_used_today"] >= 4


def test_list_live_matches_statuses_and_mock_labels(
    live_client: tuple[TestClient, Path],
) -> None:
    client, _ = live_client

    all_resp = client.get(f"{API_V1_PREFIX}/live/matches")
    assert all_resp.status_code == 200
    all_json = all_resp.json()
    assert all_json["meta"]["total"] == 6
    assert all_json["meta"]["freshness"]["is_mock"] is True
    assert all_json["meta"]["freshness"]["mock_label"] == "MOCK DATA"
    assert all_json["meta"]["freshness"]["mock_notice"] == MOCK_DATA_NOTICE
    assert all(
        item["is_mock"] is True and item["mock_label"] == "MOCK DATA"
        for item in all_json["data"]
    )

    # Repeat read hits SQLite cache cleanly
    cached_resp = client.get(f"{API_V1_PREFIX}/live/matches").json()
    assert cached_resp["meta"]["freshness"]["cache_hit"] is True

    # Status group checks
    live_items = client.get(f"{API_V1_PREFIX}/live/matches?status=live").json()["data"]
    assert {m["status"] for m in live_items} == {"live", "innings_break"}

    break_items = client.get(f"{API_V1_PREFIX}/live/matches?status=innings_break").json()["data"]
    assert len(break_items) == 1
    assert break_items[0]["status"] == "innings_break"

    recent_items = client.get(f"{API_V1_PREFIX}/live/matches?status=recent").json()["data"]
    assert len(recent_items) == 1
    assert recent_items[0]["status"] == "completed"

    upcoming_items = client.get(f"{API_V1_PREFIX}/live/matches?status=upcoming").json()["data"]
    assert len(upcoming_items) == 2
    assert all(m["status"] == "scheduled" for m in upcoming_items)

    completed_items = client.get(f"{API_V1_PREFIX}/live/matches?status=completed").json()["data"]
    assert len(completed_items) == 1


def test_list_live_matches_filters_search_and_pagination(
    live_client: tuple[TestClient, Path],
) -> None:
    client, _ = live_client

    # Format + gender filter: Women's Hundred
    hundred_w = client.get(
        f"{API_V1_PREFIX}/live/matches?format=Hundred&gender=female"
    ).json()
    assert hundred_w["meta"]["total"] == 1
    assert hundred_w["data"][0]["live_match_id"] == "mock:mock_hundred_w_done_004"
    assert hundred_w["data"][0]["balls_per_over"] == 5

    # Competition substring filter
    wpl = client.get(
        f"{API_V1_PREFIX}/live/matches?competition=Women's Premier League"
    ).json()
    assert wpl["meta"]["total"] == 1
    assert wpl["data"][0]["live_match_id"] == "mock:mock_wpl_sched_006"

    # Search query `q` & alias `search` across venue, team, city
    lords = client.get(f"{API_V1_PREFIX}/live/matches?q=Lord's").json()
    assert lords["meta"]["total"] == 1
    assert lords["data"][0]["canonical_format"] == "Test"

    rcb_search = client.get(f"{API_V1_PREFIX}/live/matches?search=RCB").json()
    assert rcb_search["meta"]["total"] == 1
    assert rcb_search["data"][0]["live_match_id"] == "mock:mock_ipl_t20_live_001"

    # Pagination
    p1 = client.get(f"{API_V1_PREFIX}/live/matches?page=1&page_size=2").json()
    p2 = client.get(f"{API_V1_PREFIX}/live/matches?page=2&page_size=2").json()
    assert p1["meta"]["total"] == 6
    assert len(p1["data"]) == 2
    assert len(p2["data"]) == 2
    assert {m["live_match_id"] for m in p1["data"]}.isdisjoint(
        {m["live_match_id"] for m in p2["data"]}
    )


def test_live_match_detail_and_missing_id_404(
    live_client: tuple[TestClient, Path],
) -> None:
    client, _ = live_client

    # Direct cold detail request works without calling /live/matches first
    resp = client.get(f"{API_V1_PREFIX}/live/matches/mock:mock_ipl_t20_live_001")
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["mock_label"] == "MOCK DATA"
    detail = body["data"]
    assert detail["live_match_id"] == "mock:mock_ipl_t20_live_001"
    assert detail["is_mock"] is True
    assert detail["mock_label"] == "MOCK DATA"
    assert detail["venue_name"] == "Wankhede Stadium"
    assert detail["team1"]["canonical_team_id"] == "mi"
    assert detail["team2"]["canonical_team_id"] == "rcb"
    assert len(detail["innings_scores"]) == 2
    assert detail["crease_state"]["striker_name"] == "Virat Kohli"
    assert detail["crease_state"]["bowler_name"] == "Jasprit Bumrah"
    assert detail["crease_state"]["runs_needed"] == 34

    # Scheduled upcoming fixture detail
    sched = client.get(f"{API_V1_PREFIX}/live/matches/mock:mock_t20i_sched_005")
    assert sched.status_code == 200
    sched_data = sched.json()["data"]
    assert sched_data["status"] == "scheduled"
    assert sched_data["scheduled_start_utc"] == "2026-12-11T13:30:00+00:00"
    assert sched_data["crease_state"] is None
    assert sched_data["toss_winner_name"] is None

    # Multi-innings Test match detail (3 innings + crease state)
    test_det = client.get(f"{API_V1_PREFIX}/live/matches/mock:mock_test_live_003")
    assert test_det.status_code == 200
    test_data = test_det.json()["data"]
    assert test_data["canonical_format"] == "Test"
    assert len(test_data["innings_scores"]) == 3
    assert test_data["crease_state"]["striker_name"] == "Shubman Gill"

    # Unknown ID -> 404 standardized error
    missing = client.get(f"{API_V1_PREFIX}/live/matches/mock:nonexistent_999")
    assert missing.status_code == 404
    err = missing.json()["error"]
    assert err["code"] == "LIVE_MATCH_NOT_FOUND"


def test_live_scorecard_t20_five_ball_hundred_scheduled_and_404(
    live_client: tuple[TestClient, Path],
) -> None:
    client, _ = live_client

    # 1. Live T20 scorecard with 2 innings & recent balls
    ipl_resp = client.get(
        f"{API_V1_PREFIX}/live/matches/mock:mock_ipl_t20_live_001/scorecard"
    )
    assert ipl_resp.status_code == 200
    ipl = ipl_resp.json()["data"]
    assert ipl["available"] is True
    assert ipl["is_mock"] is True
    assert ipl["mock_label"] == "MOCK DATA"
    assert ipl["balls_per_over"] == 6
    assert len(ipl["innings"]) == 2
    assert ipl["innings"][0]["batting"][0]["name"] == "Rohit Sharma"
    assert ipl["innings"][1]["bowling"][0]["name"] == "Jasprit Bumrah"
    assert len(ipl["recent_deliveries"]) == 2

    # 2. Women's The Hundred with 5-ball over notation
    hundred_resp = client.get(
        f"{API_V1_PREFIX}/live/matches/mock:mock_hundred_w_done_004/scorecard"
    )
    assert hundred_resp.status_code == 200
    hundred = hundred_resp.json()["data"]
    assert hundred["available"] is True
    assert hundred["canonical_format"] == "Hundred"
    assert hundred["balls_per_over"] == 5
    assert "5-ball" in hundred["over_notation_note"]
    assert hundred["innings"][0]["fall_of_wickets"][0]["over_ball"] == "5.4"
    assert hundred["mock_label"] == "MOCK DATA"

    # 3. Scheduled fixture returns available=False rather than fake scorecard rows
    sched_resp = client.get(
        f"{API_V1_PREFIX}/live/matches/mock:mock_t20i_sched_005/scorecard"
    )
    assert sched_resp.status_code == 200
    sched = sched_resp.json()["data"]
    assert sched["available"] is False
    assert sched["innings"] == []
    assert "scheduled" in sched["unavailable_reason"].lower()
    assert sched["mock_label"] == "MOCK DATA"

    # 4. Nonexistent match scorecard -> 404
    missing_sc = client.get(
        f"{API_V1_PREFIX}/live/matches/mock:missing_id/scorecard"
    )
    assert missing_sc.status_code == 404
    assert missing_sc.json()["error"]["code"] == "LIVE_MATCH_NOT_FOUND"


def test_validation_and_upstream_provider_error_handling(tmp_path: Path) -> None:
    temp_db = tmp_path / "test_live_errors.db"
    live_store.init_live_db(temp_db)

    failing_provider = MockFixtureProvider(
        raise_error=LiveProviderError(
            code="RATE_LIMIT",
            message="429 upstream quota exceeded",
            status_code=429,
            retry_after_seconds=90,
        )
    )
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    app.dependency_overrides[get_live_provider] = lambda: failing_provider
    app.dependency_overrides[get_ttl_config] = lambda: LiveTTLConfig(live_match_ttl_seconds=0)
    client = TestClient(app)

    # Validation 422
    bad_status = client.get(f"{API_V1_PREFIX}/live/matches?status=invalid")
    assert bad_status.status_code == 422
    assert bad_status.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_format = client.get(f"{API_V1_PREFIX}/live/matches?format=Indoor")
    assert bad_format.status_code == 422
    assert bad_format.json()["error"]["code"] == "VALIDATION_ERROR"

    # Conflicting filters 400
    conflict = client.get(
        f"{API_V1_PREFIX}/live/matches?format=T20&canonical_format=ODI"
    )
    assert conflict.status_code == 400
    assert conflict.json()["error"]["code"] == "CONFLICTING_FILTERS"

    conflict_q = client.get(f"{API_V1_PREFIX}/live/matches?q=Mumbai&search=Delhi")
    assert conflict_q.status_code == 400
    assert conflict_q.json()["error"]["code"] == "CONFLICTING_FILTERS"

    # Cold empty cache + upstream 429 error -> 503 standardized error & status records last_error + backoff
    unavail = client.get(f"{API_V1_PREFIX}/live/matches?status=live")
    assert unavail.status_code == 503
    assert unavail.json()["error"]["code"] == "LIVE_PROVIDER_UNAVAILABLE"

    status_after_err = client.get(f"{API_V1_PREFIX}/live/status").json()["data"]
    assert "429 upstream quota exceeded" in (status_after_err["last_error"] or "")
    assert status_after_err["quota_guard"]["backoff_active"] is True

    # Now seed cache with healthy provider on a fresh DB, expire TTL immediately (0s), then fail upstream -> stale 200 fallback
    warm_db = tmp_path / "test_live_stale.db"
    live_store.init_live_db(warm_db)
    app_stale = create_app()
    app_stale.dependency_overrides[get_db_path] = lambda: warm_db
    app_stale.dependency_overrides[get_ttl_config] = lambda: LiveTTLConfig(
        live_match_ttl_seconds=0
    )
    app_stale.dependency_overrides[get_live_provider] = lambda: MockFixtureProvider()
    stale_client = TestClient(app_stale)
    assert stale_client.get(f"{API_V1_PREFIX}/live/matches?status=live").status_code == 200

    # Switch to failing provider -> serves cached live fixtures with is_stale=True
    app_stale.dependency_overrides[get_live_provider] = lambda: MockFixtureProvider(
        raise_error=LiveProviderError("TIMEOUT", "Upstream read timeout", status_code=504)
    )
    degraded = stale_client.get(f"{API_V1_PREFIX}/live/matches?status=live")
    assert degraded.status_code == 200
    deg_json = degraded.json()
    assert len(deg_json["data"]) >= 2
    assert deg_json["meta"]["freshness"]["is_stale"] is True
    assert deg_json["meta"]["freshness"]["warning"] is not None
