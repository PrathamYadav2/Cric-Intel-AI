"""Phase B.2 tests for BigBallsProvider using sanitized Big Balls API fixtures."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.live import get_db_path, get_live_provider, get_ttl_config
from src.services import live_store
from src.services.live_normalizer import normalize_provider_match
from src.services.live_providers import BigBallsProvider, LiveCricketProvider, LiveProviderError
from src.services.live_store import LiveCacheService, LiveTTLConfig

FIXED_NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _sanitized_bigballs_fixtures() -> tuple[list[dict], dict, dict[str, dict], dict[str, dict]]:
    """Sanitized fixtures matching actual Big Balls authenticated endpoints (zero secrets)."""
    matches = [
        # 1. Live Test match (New Zealand vs Australia)
        {
            "id": "54b95c4f-b7f6-4f42-8160-1a139f816554",
            "sport": "cricket",
            "league": "Test Cricket",
            "home": {"id": "tm_nz", "name": "New Zealand", "short_name": "NZ", "logo_url": None},
            "away": {"id": "tm_aus", "name": "Australia", "short_name": "AUS", "logo_url": None},
            "kickoff_utc": "2026-12-09T02:20:00.000Z",
            "status": "live",
            "score": {"home": 0, "away": 294},
            "linescore": {"away": [294], "home": []},
            "attendance": None,
            "broadcast": None,
            "round": None,
            "has_odds": True,
        },
        # 2. Women's Franchise T20 (WBBL completed with populated scorecard)
        {
            "id": "0d6eed9d-e590-4de8-aa04-64f173ae4269",
            "sport": "cricket",
            "league": "Women's Big Bash League",
            "home": {"id": "tm_ps", "name": "Perth Scorchers Women", "short_name": "PSW"},
            "away": {"id": "tm_ss", "name": "Sydney Sixers Women", "short_name": "SSW"},
            "kickoff_utc": "2026-12-05T00:00:00.000Z",
            "status": "finished",
            "score": {"home": 124, "away": 123},
            "linescore": {"away": [123], "home": [124]},
        },
        # 3. Women's The Hundred (5-ball overs)
        {
            "id": "hun-w-001",
            "sport": "cricket",
            "league": "The Hundred (Women's)",
            "home": {"id": "tm_oi", "name": "Oval Invincibles", "short_name": "OI"},
            "away": {"id": "tm_sb", "name": "Southern Brave", "short_name": "SB"},
            "kickoff_utc": "2026-12-07T14:30:00.000Z",
            "status": "finished",
            "score": {"home": 146, "away": 135},
            "linescore": {"home": [146], "away": [135]},
        },
        # 4. Women's T20I under generic "T20I Cricket" league
        {
            "id": "934c9ee3-967c-4399-8cde-c5d2b44d690b",
            "sport": "cricket",
            "league": "T20I Cricket",
            "home": {"id": "tm_wiw", "name": "West Indies Women", "short_name": "WIW"},
            "away": {"id": "tm_pakw", "name": "Pakistan Women", "short_name": "PAKW"},
            "kickoff_utc": "2026-12-08T22:30:00.000Z",
            "status": "finished",
            "score": {"home": 0, "away": 114},
            "linescore": None,
        },
        # 5. Scheduled ODI with placeholder teams & missing optional fields
        {
            "id": "f23a1908-ae2a-41aa-b6fc-cb7c245caf27",
            "sport": "cricket",
            "league": "ODI Cricket",
            "home": {"id": "tm_b3", "name": "Unmapped Regional XI"},
            "away": {"id": "tm_a1", "name": "Mystery Nomads"},
            "kickoff_utc": "2026-12-15T08:00:00.000Z",
            "status": "scheduled",
            "score": None,
            "linescore": None,
        },
    ]

    games_strip = {
        "games": [
            {
                "game_id": "54b95c4f-b7f6-4f42-8160-1a139f816554",
                "sport": "cricket",
                "status": "live",
                "scheduled_at": "2026-12-09T02:20:00.000Z",
                "home_team": {"id": "tm_nz", "name": "New Zealand", "abbreviation": "NZ", "score": None},
                "away_team": {"id": "tm_aus", "name": "Australia", "abbreviation": "AUS", "score": 294},
                "venue": "Perth Stadium, Perth",
            }
        ]
    }

    states = {
        "54b95c4f-b7f6-4f42-8160-1a139f816554": {
            "match_id": "54b95c4f-b7f6-4f42-8160-1a139f816554",
            "state": {
                "innings_number": 1,
                "batting_team": {"id": "tm_aus", "name": "Australia"},
                "overs_bowled": 90,
                "runs_scored": 294,
                "wickets_fallen": 6,
                "current_run_rate": 3.27,
                "target": None,
                "required_run_rate": None,
                "dls_target": None,
                "result_method": None,
                "recorded_at": "2026-12-09T09:55:09.262Z",
            },
        }
    }

    scorecards = {
        "0d6eed9d-e590-4de8-aa04-64f173ae4269": {
            "match_id": "0d6eed9d-e590-4de8-aa04-64f173ae4269",
            "innings": [
                {
                    "innings_number": 1,
                    "batting": [
                        {
                            "innings_number": 1,
                            "player_id": "p_mooney",
                            "player_name": "BL Mooney",
                            "runs": 11,
                            "balls": 12,
                            "fours": 1,
                            "sixes": 1,
                            "strike_rate": "91.67",
                            "dismissal_type": "caught",
                            "data_changed_at": "2026-12-09T03:30:12.546Z",
                        },
                        {
                            "innings_number": 1,
                            "player_id": "p_edgar",
                            "player_name": "AL Edgar",
                            "runs": 3,
                            "balls": 2,
                            "fours": 0,
                            "sixes": 0,
                            "strike_rate": None,
                            "dismissal_type": None,
                            "data_changed_at": "2026-12-09T03:30:12.606Z",
                        },
                    ],
                    "bowling": [
                        {
                            "innings_number": 1,
                            "player_id": "p_cheatle",
                            "player_name": "L Cheatle",
                            "overs": "4.0",
                            "maidens": 0,
                            "runs": 17,
                            "wickets": 2,
                            "economy": "4.25",
                            "wides": 1,
                            "no_balls": 2,
                        }
                    ],
                }
            ],
        },
        "hun-w-001": {
            "match_id": "hun-w-001",
            "innings": [
                {
                    "innings_number": 1,
                    "batting": [
                        {
                            "innings_number": 1,
                            "player_name": "Alice Capsey",
                            "runs": 58,
                            "balls": 35,
                            "fours": 7,
                            "sixes": 1,
                            "strike_rate": "165.71",
                            "dismissal_type": "bowled",
                        }
                    ],
                    "bowling": [
                        {
                            "innings_number": 1,
                            "player_name": "Lauren Bell",
                            "overs": "4.0",
                            "maidens": 0,
                            "runs": 24,
                            "wickets": 2,
                            "economy": "6.00",
                            "wides": 0,
                            "no_balls": 0,
                        }
                    ],
                }
            ],
        },
    }
    return matches, games_strip, states, scorecards


def _make_mock_client(
    called_paths: list[str],
    force_status: int | None = None,
    force_headers: dict[str, str] | None = None,
) -> httpx.Client:
    matches, games_strip, states, scorecards = _sanitized_bigballs_fixtures()
    matches_by_id = {m["id"]: m for m in matches}

    def handler(request: httpx.Request) -> httpx.Response:
        called_paths.append(request.url.path)
        assert "/deliveries" not in request.url.path

        if force_status is not None:
            return httpx.Response(
                force_status,
                headers=force_headers or {},
                json={"error": {"code": "err", "message": "upstream failure"}},
            )

        path = request.url.path
        if path == "/v1/cricket/matches":
            return httpx.Response(200, json={"data": matches, "meta": {"total": len(matches)}})
        if path == "/v1/games":
            return httpx.Response(200, json={"data": games_strip, "meta": {"cached": False}})
        if path.startswith("/v1/cricket/matches/") and path.endswith("/state"):
            mid = path.split("/")[4]
            st = states.get(mid, {"match_id": mid, "state": None})
            return httpx.Response(200, json={"data": st, "meta": {"available": mid in states}})
        if path.startswith("/v1/cricket/matches/") and path.endswith("/scorecard"):
            mid = path.split("/")[4]
            sc = scorecards.get(mid, {"match_id": mid, "innings": []})
            return httpx.Response(200, json={"data": sc, "meta": {"available": mid in scorecards}})
        if path.startswith("/v1/cricket/matches/"):
            mid = path.split("/")[4]
            if mid in matches_by_id:
                return httpx.Response(200, json={"data": matches_by_id[mid], "meta": {}})
            return httpx.Response(404, json={"error": {"code": "not_found", "message": "Missing"}})
        return httpx.Response(404, json={"error": {"code": "not_found", "message": path}})

    return httpx.Client(
        base_url="https://api.bigballsdata.com",
        transport=httpx.MockTransport(handler),
    )


def test_bigballs_provider_normalization_formats_gender_and_unknown_teams() -> None:
    called: list[str] = []
    client = _make_mock_client(called)
    provider = BigBallsProvider(
        api_key="bbs_live_dummy_secret_for_tests",
        client=client,
        now_fn=lambda: FIXED_NOW,
    )
    assert isinstance(provider, LiveCricketProvider)
    assert provider.provider_name == "bigballs"
    assert provider.is_mock is False

    live = provider.fetch_live_matches()
    recent = provider.fetch_recent_matches()
    upcoming = provider.fetch_upcoming_fixtures()

    assert len(live) == 1
    assert live[0].external_match_id == "54b95c4f-b7f6-4f42-8160-1a139f816554"
    assert live[0].venue_name == "Perth Stadium, Perth"
    assert live[0].innings_scores[0].runs == 294
    assert live[0].innings_scores[0].wickets == 6
    assert live[0].innings_scores[0].overs == "90"
    assert live[0].crease_state is not None
    assert live[0].crease_state.current_run_rate == 3.27

    assert len(recent) == 3
    assert len(upcoming) == 1

    norm_all = [normalize_provider_match(m) for m in (live + recent + upcoming)]
    by_id = {m.external_match_id: m for m in norm_all}

    assert by_id["54b95c4f-b7f6-4f42-8160-1a139f816554"].canonical_format == "Test"
    assert by_id["54b95c4f-b7f6-4f42-8160-1a139f816554"].gender == "male"

    # Women's T20I inside generic "T20I Cricket" league correctly resolves to female
    assert by_id["934c9ee3-967c-4399-8cde-c5d2b44d690b"].canonical_format == "T20I"
    assert by_id["934c9ee3-967c-4399-8cde-c5d2b44d690b"].gender == "female"

    # Women's The Hundred preserves 5-ball overs
    assert by_id["hun-w-001"].canonical_format == "Hundred"
    assert by_id["hun-w-001"].balls_per_over == 5
    assert by_id["hun-w-001"].gender == "female"

    # Unknown regional/mystery teams stay unmapped (None) safely
    sched = by_id["f23a1908-ae2a-41aa-b6fc-cb7c245caf27"]
    assert sched.canonical_format == "ODI"
    assert sched.team1.canonical_team_id is None
    assert sched.team1.raw_team_name == "Unmapped Regional XI"
    assert sched.team2.canonical_team_id is None
    assert sched.status == "scheduled"
    assert all("/deliveries" not in p for p in called)


def test_bigballs_scorecard_and_missing_fields_handling() -> None:
    called: list[str] = []
    client = _make_mock_client(called)
    provider = BigBallsProvider(
        api_key="bbs_live_dummy_secret_for_tests",
        client=client,
        now_fn=lambda: FIXED_NOW,
    )

    wbbl_sc = provider.fetch_match_scorecard("0d6eed9d-e590-4de8-aa04-64f173ae4269")
    assert wbbl_sc is not None
    assert wbbl_sc.is_mock is False
    assert wbbl_sc.recent_deliveries == []
    assert len(wbbl_sc.innings) == 1
    inn0 = wbbl_sc.innings[0]
    assert inn0.batting[0].strike_rate == pytest.approx(91.67)
    assert inn0.batting[0].dismissal_status == "out"
    assert inn0.batting[1].strike_rate is None
    assert inn0.batting[1].dismissal_status == "not out"
    assert inn0.bowling[0].noballs == 2
    assert inn0.bowling[0].economy == pytest.approx(4.25)

    # Scheduled match with empty innings -> returns None cleanly
    assert provider.fetch_match_scorecard("f23a1908-ae2a-41aa-b6fc-cb7c245caf27") is None
    assert all("/deliveries" not in p for p in called)


def test_bigballs_api_endpoints_quota_stale_and_no_silent_mock_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temp_db = tmp_path / "bb_live.db"
    live_store.init_live_db(temp_db)
    secret_sentinel = "bbs_live_super_secret_should_never_leak_999"

    called: list[str] = []
    client = _make_mock_client(called)
    provider = BigBallsProvider(
        api_key=secret_sentinel,
        client=client,
        now_fn=lambda: FIXED_NOW,
    )

    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    app.dependency_overrides[get_live_provider] = lambda: provider
    app.dependency_overrides[get_ttl_config] = lambda: LiveTTLConfig(
        live_match_ttl_seconds=0,
        daily_quota_limit=5,
    )
    api = TestClient(app)

    status_resp = api.get(f"{API_V1_PREFIX}/live/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()["data"]
    assert status_data["provider_name"] == "bigballs"
    assert status_data["is_mock"] is False
    assert status_data["data_mode"] == "LIVE"
    assert status_data["api_key_configured"] is True
    assert secret_sentinel not in status_resp.text

    # Populate matches & Hundred scorecard
    list_resp = api.get(f"{API_V1_PREFIX}/live/matches?status=all")
    assert list_resp.status_code == 200
    assert list_resp.json()["meta"]["total"] == 5
    assert list_resp.json()["meta"]["freshness"]["is_mock"] is False
    assert list_resp.json()["meta"]["freshness"]["mock_label"] is None

    hundred_sc = api.get(f"{API_V1_PREFIX}/live/matches/bigballs:hun-w-001/scorecard")
    assert hundred_sc.status_code == 200
    sc_data = hundred_sc.json()["data"]
    assert sc_data["available"] is True
    assert sc_data["is_mock"] is False
    assert sc_data["balls_per_over"] == 5
    assert sc_data["recent_deliveries"] == []

    # Simulate 429 Retry-After on subsequent expired live refresh -> serves stale Big Balls data (never mock!)
    failing_client = _make_mock_client(
        [],
        force_status=429,
        force_headers={"Retry-After": "90", "X-RateLimit-4xx-Cooldown": "1"},
    )
    failing_provider = BigBallsProvider(
        api_key=secret_sentinel,
        client=failing_client,
        now_fn=lambda: FIXED_NOW,
    )
    app.dependency_overrides[get_live_provider] = lambda: failing_provider

    stale_resp = api.get(f"{API_V1_PREFIX}/live/matches?status=live")
    assert stale_resp.status_code == 200
    stale_json = stale_resp.json()
    assert len(stale_json["data"]) == 1
    assert stale_json["data"][0]["is_mock"] is False
    assert stale_json["meta"]["freshness"]["is_stale"] is True
    assert "rate limited" in stale_json["meta"]["freshness"]["warning"].lower()
    assert secret_sentinel not in stale_resp.text

    # Cold DB + missing key under explicit CRICINTEL_LIVE_PROVIDER=bigballs -> 503 (never silently uses mock!)
    from src.api.schemas import AppHTTPException

    monkeypatch.setenv("CRICINTEL_LIVE_PROVIDER", "bigballs")
    monkeypatch.setattr("src.api.routers.live.get_bbs_api_key", lambda: None)
    with pytest.raises(AppHTTPException) as app_exc:
        get_live_provider()
    assert app_exc.value.status_code == 503
    assert app_exc.value.code == "LIVE_PROVIDER_NOT_CONFIGURED"

    with pytest.raises(LiveProviderError) as exc_info:
        BigBallsProvider(api_key="").fetch_live_matches()
    assert exc_info.value.code == "MISSING_API_KEY"

    # Cold DB + upstream 503/500 failure -> 503 LIVE_PROVIDER_UNAVAILABLE (never silently substitutes mock!)
    cold_fail_db = tmp_path / "cold_fail.db"
    live_store.init_live_db(cold_fail_db)
    app_cold_fail = create_app()
    app_cold_fail.dependency_overrides[get_db_path] = lambda: cold_fail_db
    app_cold_fail.dependency_overrides[get_live_provider] = lambda: BigBallsProvider(
        api_key=secret_sentinel,
        client=_make_mock_client([], force_status=502),
        now_fn=lambda: FIXED_NOW,
    )
    app_cold_fail.dependency_overrides[get_ttl_config] = lambda: LiveTTLConfig()
    cold_fail_resp = TestClient(app_cold_fail).get(f"{API_V1_PREFIX}/live/matches?status=live")
    assert cold_fail_resp.status_code == 503
    assert cold_fail_resp.json()["error"]["code"] == "LIVE_PROVIDER_UNAVAILABLE"
    assert secret_sentinel not in cold_fail_resp.text

    # Quota exhaustion (after 90s Retry-After backoff expires) serves stale Big Balls data (never mock)
    cache_q = LiveCacheService(
        db_path=temp_db,
        ttl_config=LiveTTLConfig(live_match_ttl_seconds=0, daily_quota_limit=1),
    )
    backoff_res = cache_q.get_matches(
        provider,
        "live",
        now_dt=datetime.now(timezone.utc) + timedelta(seconds=5),
    )
    assert backoff_res.is_stale is True
    assert "backoff" in (backoff_res.warning or "").lower()

    quota_res = cache_q.get_matches(
        provider,
        "live",
        now_dt=datetime.now(timezone.utc) + timedelta(seconds=120),
    )
    assert quota_res.is_stale is True
    assert quota_res.items and all(m.is_mock is False for m in quota_res.items)
    assert "quota limit" in (quota_res.warning or "").lower()

    # Explicit CRICINTEL_LIVE_PROVIDER=mock selects MockFixtureProvider cleanly
    monkeypatch.setenv("CRICINTEL_LIVE_PROVIDER", "mock")
    mock_prov = get_live_provider()
    assert mock_prov.provider_name == "mock"
    assert mock_prov.is_mock is True


def test_bigballs_second_innings_preserves_first_innings_without_mixing_snapshots() -> None:
    """Verify completed 1st innings + live 2nd innings state without mixing active-innings snapshots."""
    matches = [
        {
            "id": "t20i-minor-001",
            "sport": "cricket",
            "league": "T20I Cricket",
            "home": {"id": "tm_m1", "name": "Team Alpha"},
            "away": {"id": "tm_m2", "name": "Team Beta"},
            "kickoff_utc": "2026-12-09T14:00:00Z",
            "status": "live",
            "linescore": {"home": [120], "away": [40]},
        },
        {
            "id": "ilt20-live-1ae1",
            "sport": "cricket",
            "league": "International League T20",
            "home": {"id": "tm_sw", "name": "Sharjah Warriorz"},
            "away": {"id": "tm_adkr", "name": "Abu Dhabi Knight Riders"},
            "kickoff_utc": "2026-12-09T14:30:00Z",
            "status": "live",
            # Suppose linescore for ADKR lags slightly behind /state (105 vs 111)
            "linescore": {"home": [183], "away": [105]},
        },
    ]
    states = {
        "ilt20-live-1ae1": {
            "match_id": "ilt20-live-1ae1",
            "state": {
                "innings_number": 2,
                "batting_team": {"id": "tm_adkr", "name": "Abu Dhabi Knight Riders"},
                "overs_bowled": 13.2,
                "runs_scored": 111,
                "wickets_fallen": 2,
                "current_run_rate": 8.41,
                "target": 184,
                "required_run_rate": 10.74,
                "recorded_at": "2026-12-09T17:35:34.230Z",
            },
        }
    }

    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if p == "/v1/cricket/matches":
            return httpx.Response(200, json={"data": matches})
        if p == "/v1/games":
            return httpx.Response(200, json={"data": {"games": []}})
        if p.endswith("/state"):
            mid = p.split("/")[4]
            return httpx.Response(200, json={"data": states.get(mid, {"match_id": mid, "state": None})})
        return httpx.Response(404)

    # Cap max_live_state_enrich=1 so priority sorting must pick ILT20 over generic T20I Cricket
    prov = BigBallsProvider(
        api_key="bbs_live_dummy_secret_for_tests",
        client=httpx.Client(base_url="https://api.bigballsdata.com", transport=httpx.MockTransport(handler)),
        max_live_state_enrich=1,
        now_fn=lambda: FIXED_NOW,
    )
    live = prov.fetch_live_matches()
    ilt = next(m for m in live if m.external_match_id == "ilt20-live-1ae1")
    assert len(ilt.innings_scores) == 2
    assert ilt.innings_scores[0].innings_number == 1
    assert ilt.innings_scores[0].batting_team_name == "Sharjah Warriorz"
    assert ilt.innings_scores[0].runs == 183
    assert ilt.innings_scores[0].wickets is None
    assert ilt.innings_scores[1].innings_number == 2
    assert ilt.innings_scores[1].batting_team_name == "Abu Dhabi Knight Riders"
    assert ilt.innings_scores[1].runs == 111
    assert ilt.innings_scores[1].wickets == 2
    assert ilt.innings_scores[1].overs == "13.2"

    # Also verify quota-safe 120s TTL config for BigBallsProvider
    ttl_cfg = get_ttl_config(prov)
    assert ttl_cfg.live_match_ttl_seconds == 120
    assert ttl_cfg.live_scorecard_ttl_seconds == 120
    assert ttl_cfg.daily_quota_limit == 900
