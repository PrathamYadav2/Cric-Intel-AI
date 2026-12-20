"""Backend API and analytics tests for Module 8: Practice & Progress Tracker."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def mod8_client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_file = tmp_path / "module8_test.db"
    sqlite_store.init_db(db_file)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_file
    return TestClient(app), db_file


def test_legacy_goal_abandoned_migration_preserves_ids(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy_goals.db"
    with sqlite3.connect(str(legacy)) as conn:
        conn.executescript(
            """
            CREATE TABLE practice_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_date TEXT NOT NULL,
                session_type TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL,
                location TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE practice_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES practice_sessions(id) ON DELETE CASCADE,
                skill_category TEXT NOT NULL,
                drill_name TEXT NOT NULL,
                target REAL,
                actual REAL,
                unit TEXT,
                rating INTEGER,
                notes TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE user_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                goal_category TEXT NOT NULL,
                target_value REAL NOT NULL,
                current_value REAL NOT NULL DEFAULT 0,
                unit TEXT NOT NULL,
                start_date TEXT NOT NULL,
                target_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'paused', 'archived')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO user_goals (id, title, goal_category, target_value, current_value, unit, start_date, target_date, status, created_at, updated_at)
                VALUES (42, 'Keep Original ID', 'batting', 150, 120, 'sr', '2026-12-01', '2026-12-31', 'active', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');
            """
        )

    sqlite_store.init_db(legacy)
    sqlite_store.init_db(legacy)
    row = sqlite_store.get_goal(legacy, 42)
    assert row is not None
    assert row["id"] == 42
    assert row["title"] == "Keep Original ID"

    upd = sqlite_store.record_goal_progress(legacy, 42, 118.0, new_status="abandoned", note="Switched focus")
    assert upd is not None
    assert upd["status"] == "abandoned"


def test_session_filters_goal_history_and_analytics_streaks(mod8_client: tuple[TestClient, Path]) -> None:
    client, _ = mod8_client
    today = date.today()
    d_minus_2 = (today - timedelta(days=2)).isoformat()
    d_minus_1 = (today - timedelta(days=1)).isoformat()
    d_today = today.isoformat()

    # Create a custom goal with abandoned transition check + history
    g_res = client.post(
        f"{API_V1_PREFIX}/practice/goals",
        json={
            "title": "Raise Wicketkeeping Clean Gather %",
            "goal_category": "wicketkeeping",
            "target_value": 92.0,
            "current_value": 80.0,
            "baseline_value": 80.0,
            "unit": "pct",
            "horizon": "short_term",
            "start_date": d_minus_2,
            "target_date": (today + timedelta(days=28)).isoformat(),
        },
    )
    assert g_res.status_code == 201
    gid = g_res.json()["data"]["id"]

    # Log 2 sessions on d-2 and d_today, plus schedule 1 rest day on d-1 to verify rest-day streak bridging
    r_s1 = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={
            "session_date": d_minus_2,
            "session_type": "wicketkeeping_drills",
            "duration_minutes": 60,
            "match_format": "T20I",
            "training_focus": "wicketkeeping",
            "session_rating": 4,
            "difficulty": "intermediate",
            "goal_id": gid,
            "notes": "Standing up to spin",
            "entries": [
                {
                    "skill_category": "wicketkeeping",
                    "drill_name": "Standing-Up to Spin Blind-Sight & Stumping Drill",
                    "target": 36,
                    "actual": 32,
                    "unit": "balls",
                    "rating": 4,
                    "drill_id": "wk_standing_up_gather",
                    "goal_id": gid,
                }
            ],
        },
    )
    assert r_s1.status_code == 201
    # Verify logging a drill entry did NOT auto-complete the goal
    assert client.get(f"{API_V1_PREFIX}/practice/goals/{gid}").json()["data"]["status"] == "active"

    # Rest day on d-1 (user-scheduled)
    r_rest = client.post(
        f"{API_V1_PREFIX}/practice/planner",
        json={
            "plan_date": d_minus_1,
            "entry_kind": "rest_day",
            "title": "Active Recovery Rest Day",
        },
    )
    assert r_rest.status_code == 201

    # Duplicate rest day on same date prevents creating a second row
    r_rest_dup = client.post(
        f"{API_V1_PREFIX}/practice/planner",
        json={
            "plan_date": d_minus_1,
            "entry_kind": "rest_day",
            "title": "Active Recovery Rest Day",
        },
    )
    assert r_rest_dup.json()["meta"]["duplicate_prevented"] is True

    # Today's batting & fitness session
    r_s2 = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={
            "session_date": d_today,
            "session_type": "nets",
            "duration_minutes": 90,
            "match_format": "ODI",
            "training_focus": "batting",
            "session_rating": 5,
            "difficulty": "advanced",
            "notes": "Middle overs gap placement",
            "entries": [
                {"skill_category": "batting", "drill_name": "Strike Rotation", "target": 30, "actual": 27, "unit": "balls", "rating": 5},
                {"skill_category": "fitness", "drill_name": "Shuttle Conditioning", "target": 10, "actual": 10, "unit": "reps", "rating": 5},
            ],
        },
    )
    assert r_s2.status_code == 201

    # Search & filter sessions
    f_res = client.get(f"{API_V1_PREFIX}/practice/sessions", params={"q": "gap", "difficulty": "advanced"})
    assert f_res.status_code == 200
    assert f_res.json()["meta"]["total"] == 1

    # Record explicit progress checkpoint -> history endpoint returns timestamped log
    p_upd = client.post(
        f"{API_V1_PREFIX}/practice/goals/{gid}/progress",
        json={"current_value": 92.0, "status": "completed", "note": "Hit 33/36 cleanly"},
    )
    assert p_upd.status_code == 200
    assert p_upd.json()["data"]["status"] == "completed"

    hist = client.get(f"{API_V1_PREFIX}/practice/goals/{gid}/history")
    assert hist.status_code == 200
    assert hist.json()["meta"]["total"] == 2  # initial creation + explicit progress update

    # Analytics summary
    ana = client.get(f"{API_V1_PREFIX}/practice/analytics").json()["data"]
    assert ana["derived_from_logs_only"] is True
    assert ana["total_sessions"] == 2
    assert ana["total_practice_hours"] == 2.5
    assert ana["streaks"]["active_training_days"] == 2
    assert ana["streaks"]["current_streak_days"] == 2  # rest day bridged without inflating active days
    assert len(ana["category_distribution"]) == 3
    assert ana["goals_summary"]["status_counts"]["completed"] == 1


def test_weekly_planner_complete_conversion_and_module7_bridge(mod8_client: tuple[TestClient, Path]) -> None:
    client, _ = mod8_client
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    # Commit a real goal from Module 7 Personal Coach -> verify appears in Module 8 + planner linkage
    c_resp = client.post(
        f"{API_V1_PREFIX}/coaching/goals/commit",
        json={"player_id": "14f96089", "horizon": "short_term", "scope": "universal", "canonical_format": "T20I", "gender": "male"},
    )
    assert c_resp.status_code == 200
    coach_gid = c_resp.json()["data"]["committed_goals"][0]["id"]

    # Schedule a planned session linked to that goal (auto_scheduled must remain False)
    pl_resp = client.post(
        f"{API_V1_PREFIX}/practice/planner",
        json={
            "plan_date": tomorrow,
            "entry_kind": "planned_session",
            "title": "Yorker & Channel Corridor",
            "session_type": "bowling_nets",
            "training_focus": "bowling",
            "planned_duration_minutes": 45,
            "match_format": "T20I",
            "goal_id": coach_gid,
        },
    )
    assert pl_resp.status_code == 201
    sched_id = pl_resp.json()["data"]["id"]

    cal = client.get(f"{API_V1_PREFIX}/practice/calendar").json()["data"]
    assert cal["auto_scheduled"] is False
    assert cal["planned_count"] >= 1
    assert any(u["id"] == sched_id for u in cal["upcoming_schedules"])

    # Convert planned slot -> completed real practice_session atomically
    comp = client.post(
        f"{API_V1_PREFIX}/practice/planner/{sched_id}/complete",
        json={"duration_minutes": 50, "session_rating": 5, "difficulty": "intermediate"},
    )
    assert comp.status_code == 200
    comp_data = comp.json()["data"]
    assert comp_data["schedule"]["status"] == "completed"
    assert comp_data["created_session"]["duration_minutes"] == 50
    assert comp_data["created_session"]["goal_id"] == coach_gid

    # Goal remains active until user explicitly updates goal attainment
    assert client.get(f"{API_V1_PREFIX}/practice/goals/{coach_gid}").json()["data"]["status"] == "active"

    # Module 7 coaching/progress immediately sees the completed session!
    assert client.get(f"{API_V1_PREFIX}/coaching/progress").json()["data"]["total_sessions"] == 1
