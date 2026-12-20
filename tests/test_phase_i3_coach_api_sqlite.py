"""Integration and database migration tests for Module 7 Phase I.3 (`/api/v1/coaching` & SQLite extensions)."""

from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3

from fastapi.testclient import TestClient
import pytest

from src.analytics.coaching_assessment import clear_coaching_assessment_cache
from src.analytics.player_dna import clear_player_dna_cache
from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.config.paths import DATA_DIR
from src.services import sqlite_store


@pytest.fixture()
def coach_api_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return isolated FastAPI TestClient backed by a fresh temporary SQLite database."""
    clear_player_dna_cache()
    clear_coaching_assessment_cache()
    db_file = tmp_path / "test_phase_i3.db"
    sqlite_store.init_db(db_file)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_file
    return TestClient(app), db_file


def test_sqlite_migrations_idempotency_and_existing_data_preservation(tmp_path: Path) -> None:
    # Build a legacy v1 SQLite database containing pre-existing user rows before running init_db()
    legacy_db = tmp_path / "legacy_preserve.db"
    with sqlite3.connect(str(legacy_db)) as conn:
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
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO practice_sessions (session_date, session_type, duration_minutes, location, notes, created_at, updated_at)
                VALUES ('2026-12-10', 'nets', 60, 'Oval', 'Legacy record', '2026-12-10T00:00:00Z', '2026-12-10T00:00:00Z');
            INSERT INTO practice_entries (session_id, skill_category, drill_name, target, actual, unit, rating, notes, created_at)
                VALUES (1, 'batting', 'Legacy drive drill', 30, 24, 'balls', 4, 'Keep clean', '2026-12-10T00:00:00Z');
            INSERT INTO user_goals (title, description, goal_category, target_value, current_value, unit, start_date, target_date, status, created_at, updated_at)
                VALUES ('Legacy goal', 'Original', 'batting', 140, 125, 'sr', '2026-12-01', '2026-12-31', 'active', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z');
            """
        )

    # Apply additive migrations repeatedly
    sqlite_store.init_db(legacy_db)
    sqlite_store.init_db(legacy_db)

    with sqlite_store.get_connection(legacy_db) as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        }
        assert {"coaching_profiles", "coaching_roadmaps", "practice_sessions", "practice_entries", "user_goals"}.issubset(tables)

        entry_cols = {r["name"] for r in conn.execute("PRAGMA table_info(practice_entries)").fetchall()}
        goal_cols = {r["name"] for r in conn.execute("PRAGMA table_info(user_goals)").fetchall()}
        assert {"drill_id", "goal_id"}.issubset(entry_cols)
        assert {"linked_player_id", "baseline_value", "horizon", "roadmap_id", "source_goal_key"}.issubset(goal_cols)

        # Existing legacy rows preserved 100%
        assert conn.execute("SELECT COUNT(*) FROM practice_sessions").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM practice_entries").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM user_goals").fetchone()[0] == 1

    # Verify additive migration on an isolated copy of production app.db (if present) preserves live/model tables
    prod_db = DATA_DIR / "app.db"
    if prod_db.exists():
        copy_db = tmp_path / "app_copy.db"
        shutil.copy2(prod_db, copy_db)
        with sqlite3.connect(str(copy_db)) as conn:
            pre_live = conn.execute("SELECT COUNT(*) FROM live_matches").fetchone()[0]
            pre_runs = conn.execute("SELECT COUNT(*) FROM model_runs").fetchone()[0]
        sqlite_store.init_db(copy_db)
        with sqlite_store.get_connection(copy_db) as conn:
            assert conn.execute("SELECT COUNT(*) FROM live_matches").fetchone()[0] == pre_live
            assert conn.execute("SELECT COUNT(*) FROM model_runs").fetchone()[0] == pre_runs


def test_coaching_profile_crud_validation_and_cascade(coach_api_client: tuple[TestClient, Path]) -> None:
    client, _ = coach_api_client

    # Invalid linked player -> 404
    bad_prof = client.post(
        f"{API_V1_PREFIX}/coaching/profile",
        json={"profile_name": "Invalid Link", "linked_player_id": "nonexistent_pid"},
    )
    assert bad_prof.status_code == 404

    # Create Men's T20I batter profile (`ba607b88`)
    r_create = client.post(
        f"{API_V1_PREFIX}/coaching/profile",
        json={
            "profile_name": "Virat Training Plan",
            "linked_player_id": "ba607b88",
            "preferred_format": "T20I",
            "gender": "male",
            "self_reported_role": "batter",
            "batting_hand": "right",
            "bowling_style": "right-arm medium",
            "weekly_practice_hours": 8.5,
            "constraints_notes": "Focus on middle-overs spin rotation.",
        },
    )
    assert r_create.status_code == 200
    prof = r_create.json()["data"]
    assert prof["created"] is True
    pid = prof["id"]

    # Duplicate submission updates cleanly instead of inserting a second row
    r_dup = client.post(
        f"{API_V1_PREFIX}/coaching/profile",
        json={
            "profile_name": "Virat Training Plan",
            "linked_player_id": "ba607b88",
            "preferred_format": "T20I",
            "gender": "male",
            "weekly_practice_hours": 10.0,
        },
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["data"]["id"] == pid
    assert r_dup.json()["data"]["created"] is False
    assert r_dup.json()["data"]["weekly_practice_hours"] == 10.0

    # List & get single
    r_list = client.get(f"{API_V1_PREFIX}/coaching/profiles", params={"linked_player_id": "ba607b88"})
    assert r_list.status_code == 200
    assert len(r_list.json()["data"]) == 1

    # Persist roadmap attached to profile_id -> verify cascade delete on profile removal
    r_rm = client.post(
        f"{API_V1_PREFIX}/coaching/roadmap",
        json={
            "player_id": "ba607b88",
            "profile_id": pid,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "include_cohort_comparison": False,
            "persist": True,
        },
    )
    assert r_rm.status_code == 200
    rid = r_rm.json()["data"]["saved_roadmap"]["id"]
    assert len(client.get(f"{API_V1_PREFIX}/coaching/roadmaps", params={"profile_id": pid}).json()["data"]) == 1

    r_del = client.delete(f"{API_V1_PREFIX}/coaching/profile/{pid}")
    assert r_del.status_code == 200
    assert client.get(f"{API_V1_PREFIX}/coaching/profile/{pid}").status_code == 404
    # Owned roadmap cascaded cleanly!
    assert len(client.get(f"{API_V1_PREFIX}/coaching/roadmaps", params={"player_id": "ba607b88"}).json()["data"]) == 0
    assert client.delete(f"{API_V1_PREFIX}/coaching/roadmaps/{rid}").status_code == 404


def test_assessment_endpoint_universal_formats_and_hundred(coach_api_client: tuple[TestClient, Path]) -> None:
    client, _ = coach_api_client

    # Women's Hundred (`52d1dbc8` BL Mooney, 5-ball overs)
    r_hun = client.get(
        f"{API_V1_PREFIX}/coaching/assessment/52d1dbc8",
        params={"scope": "universal", "canonical_format": "Hundred", "gender": "female", "include_cohort_comparison": False},
    )
    assert r_hun.status_code == 200
    hun = r_hun.json()["data"]
    assert hun["balls_per_over"] == 5
    assert hun["gender"] == "female"
    assert hun["role_classification"]["role"] == "wicketkeeper_batter"
    assert hun["practice_reassessment"]["has_practice_history"] is False

    # Men's Test (`e087956b` BA Stokes)
    r_test = client.get(
        f"{API_V1_PREFIX}/coaching/assessment/e087956b",
        params={"scope": "universal", "canonical_format": "Test", "gender": "male", "include_cohort_comparison": False},
    )
    assert r_test.status_code == 200
    assert r_test.json()["data"]["role_classification"]["role"] == "all_rounder"

    # Mixed format groups blocked cleanly (400)
    r_mix = client.get(f"{API_V1_PREFIX}/coaching/assessment/ba607b88", params={"scope": "universal"})
    assert r_mix.status_code == 400
    assert r_mix.json()["error"]["code"] == "MIXED_INCOMPATIBLE_FORMATS"

    # Unknown player -> 404
    assert client.get(f"{API_V1_PREFIX}/coaching/assessment/missing_pid_000").status_code == 404

    # Expanded drills endpoint supports fielding/wicketkeeping/pressure while keeping medical -> 422
    r_wk = client.get(f"{API_V1_PREFIX}/coaching/drills", params={"skill_category": "wicketkeeping"})
    assert r_wk.status_code == 200
    assert r_wk.json()["meta"]["total"] >= 3
    assert client.get(f"{API_V1_PREFIX}/coaching/drills", params={"skill_category": "medical"}).status_code == 422


def test_roadmap_persistence_dedup_and_module8_goals_commit_bridge(coach_api_client: tuple[TestClient, Path]) -> None:
    client, db_path = coach_api_client

    # 1. Generate and persist Men's T20I bowler roadmap (`14f96089` A Zampa)
    r_rm1 = client.post(
        f"{API_V1_PREFIX}/coaching/roadmap",
        json={
            "player_id": "14f96089",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "include_cohort_comparison": False,
            "persist": True,
        },
    )
    assert r_rm1.status_code == 200
    rm1_data = r_rm1.json()["data"]
    assert rm1_data["persisted"] is True
    assert rm1_data["duplicate_prevented"] is False
    rm_id = rm1_data["saved_roadmap"]["id"]

    # 2. Second identical submission prevents duplicate active roadmap creation
    r_rm2 = client.post(
        f"{API_V1_PREFIX}/coaching/roadmap",
        json={
            "player_id": "14f96089",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "include_cohort_comparison": False,
            "persist": True,
        },
    )
    assert r_rm2.status_code == 200
    assert r_rm2.json()["data"]["duplicate_prevented"] is True
    assert r_rm2.json()["data"]["saved_roadmap"]["id"] == rm_id

    # Update milestone state on saved roadmap
    first_ms = rm1_data["roadmap"]["measurable_milestones"][0]["milestone_id"]
    r_patch = client.patch(
        f"{API_V1_PREFIX}/coaching/roadmaps/{rm_id}",
        json={"milestone_updates": {first_ms: "in_progress"}},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["data"]["milestone_statuses"][first_ms] == "in_progress"

    # 3. Commit generated goals into Module 8 user_goals + starter practice entries cleanly
    r_commit = client.post(
        f"{API_V1_PREFIX}/coaching/goals/commit",
        json={
            "player_id": "14f96089",
            "roadmap_id": rm_id,
            "horizon": "short_term",
            "log_starter_practice_entries": True,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert r_commit.status_code == 200
    c_res = r_commit.json()["data"]
    assert c_res["committed_count"] >= 1
    assert c_res["skipped_duplicate_count"] == 0
    assert c_res["starter_session"] is not None
    assert len(c_res["starter_session"]["entries"]) >= 1
    # Strict invariant: goals must NEVER be marked completed just because drills were recommended
    assert all(g["status"] == "active" for g in c_res["committed_goals"])
    assert all(e["drill_id"] for e in c_res["starter_session"]["entries"])

    # 4. Committing exact same cohort goals again safely skips duplicates without creating extra user_goals
    r_commit_dup = client.post(
        f"{API_V1_PREFIX}/coaching/goals/commit",
        json={
            "player_id": "14f96089",
            "roadmap_id": rm_id,
            "horizon": "short_term",
            "log_starter_practice_entries": True,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert r_commit_dup.status_code == 200
    dup_res = r_commit_dup.json()["data"]
    assert dup_res["committed_count"] == 0
    assert dup_res["skipped_duplicate_count"] == c_res["committed_count"]
    assert dup_res["starter_session"] is None

    # 5. Verify Module 8 endpoints (/practice/goals & /coaching/progress) read committed rows seamlessly
    r_mod8_goals = client.get(f"{API_V1_PREFIX}/practice/goals")
    assert r_mod8_goals.status_code == 200
    assert r_mod8_goals.json()["meta"]["total"] == c_res["committed_count"]

    r_prog = client.get(f"{API_V1_PREFIX}/coaching/progress")
    assert r_prog.status_code == 200
    assert r_prog.json()["data"]["has_history"] is True
    assert r_prog.json()["data"]["total_sessions"] == 1
    assert r_prog.json()["data"]["goals_summary"]["active_goals"] == c_res["committed_count"]
    assert r_prog.json()["data"]["goals_summary"]["completed_goals"] == 0

    # 6. Practice feedback appears directly in /assessment/{player_id}
    r_reassess = client.get(
        f"{API_V1_PREFIX}/coaching/assessment/14f96089",
        params={"scope": "universal", "canonical_format": "T20I", "gender": "male", "include_cohort_comparison": False},
    )
    assert r_reassess.status_code == 200
    pr = r_reassess.json()["data"]["practice_reassessment"]
    assert pr["has_practice_history"] is True
    assert pr["sessions_in_cohort_format"] == 1
    assert pr["active_player_goals_count"] == c_res["committed_count"]

    # 7. Insufficient-data goal commit must be cleanly rejected (400 INSUFFICIENT_COACHING_DATA)
    r_bad_commit = client.post(
        f"{API_V1_PREFIX}/coaching/goals/commit",
        json={"player_id": "ba607b88", "scope": "universal", "canonical_format": "Hundred", "gender": "male"},
    )
    assert r_bad_commit.status_code == 400
    assert r_bad_commit.json()["error"]["code"] == "INSUFFICIENT_COACHING_DATA"

    # 8. Transaction rollback integrity check on forced FK failure during commit_coach_goals_transaction
    with pytest.raises(ValueError, match="ROADMAP_NOT_FOUND"):
        sqlite_store.commit_coach_goals_transaction(
            db_path,
            player_id="14f96089",
            goal_items=[
                {
                    "title": "Rollback test",
                    "goal_category": "bowling",
                    "target_value": 6.5,
                    "current_value": 7.1,
                    "unit": "runs/over",
                    "start_date": "2026-12-18",
                    "target_date": "2027-01-15",
                    "source_goal_key": "rollback_key",
                }
            ],
            roadmap_id=999999,
        )
    assert client.get(f"{API_V1_PREFIX}/practice/goals").json()["meta"]["total"] == c_res["committed_count"]
