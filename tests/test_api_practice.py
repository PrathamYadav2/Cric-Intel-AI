"""Integration and database tests for Practice Tracker (`/api/v1/practice`) using tmp_path SQLite."""

from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def practice_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return a FastAPI TestClient wired to an isolated temporary SQLite database."""
    temp_db = tmp_path / "test_practice.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_db_init_and_idempotent_reinit(tmp_path: Path) -> None:
    db_file = tmp_path / "init_check.db"
    sqlite_store.init_db(db_file)
    sqlite_store.init_db(db_file)  # Repeated call must be safe and idempotent

    with sqlite_store.get_connection(db_file) as conn:
        tables = sorted(
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        assert {"practice_entries", "practice_sessions", "user_goals"}.issubset(set(tables))
        fk_on = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_on == 1


def test_session_crud_and_cascade_entry_deletion(practice_client: tuple[TestClient, Path]) -> None:
    client, db_path = practice_client

    # Create session with 1 nested entry atomically
    create_resp = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={
            "session_date": "2026-12-01",
            "session_type": "nets",
            "duration_minutes": 90,
            "location": "Academy Ground",
            "notes": "Focus on yorkers and pull shot",
            "entries": [
                {
                    "skill_category": "batting",
                    "drill_name": "Throwdowns vs short ball",
                    "target": 30,
                    "actual": 26,
                    "unit": "balls",
                    "rating": 4,
                }
            ],
        },
    )
    assert create_resp.status_code == 201
    c_body = create_resp.json()
    assert set(c_body.keys()) == {"data", "meta", "provenance"}
    sess = c_body["data"]
    sid = sess["id"]
    assert sess["session_type"] == "nets"
    assert len(sess["entries"]) == 1

    # List & Get
    list_resp = client.get(f"{API_V1_PREFIX}/practice/sessions", params={"session_type": "nets"})
    assert list_resp.status_code == 200
    assert list_resp.json()["meta"]["total"] == 1

    get_resp = client.get(f"{API_V1_PREFIX}/practice/sessions/{sid}")
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["id"] == sid

    # Update session
    upd_resp = client.put(
        f"{API_V1_PREFIX}/practice/sessions/{sid}",
        json={
            "session_date": "2026-12-01",
            "session_type": "match_simulation",
            "duration_minutes": 110,
            "location": "Main Turf",
            "notes": "Updated notes",
        },
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["data"]["session_type"] == "match_simulation"
    assert upd_resp.json()["data"]["duration_minutes"] == 110

    # Delete session -> must cascade-delete related entries
    del_resp = client.delete(f"{API_V1_PREFIX}/practice/sessions/{sid}")
    assert del_resp.status_code == 200
    assert del_resp.json()["data"] == {"deleted_session_id": sid, "deleted_entries_count": 1}

    with sqlite_store.get_connection(db_path) as conn:
        rem_entries = conn.execute(
            "SELECT COUNT(*) FROM practice_entries WHERE session_id = ?", (sid,)
        ).fetchone()[0]
        assert rem_entries == 0


def test_entry_crud_and_foreign_key_enforcement(practice_client: tuple[TestClient, Path]) -> None:
    client, db_path = practice_client

    s_id = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={"session_date": "2026-12-02", "session_type": "bowling", "duration_minutes": 60},
    ).json()["data"]["id"]

    # Create entry
    e_resp = client.post(
        f"{API_V1_PREFIX}/practice/sessions/{s_id}/entries",
        json={
            "skill_category": "bowling",
            "drill_name": "Wide yorker spot bowling",
            "target": 24,
            "actual": 20,
            "unit": "balls",
            "rating": 5,
        },
    )
    assert e_resp.status_code == 201
    e_id = e_resp.json()["data"]["id"]

    # List entries for session
    l_resp = client.get(f"{API_V1_PREFIX}/practice/sessions/{s_id}/entries")
    assert l_resp.status_code == 200
    assert len(l_resp.json()["data"]) == 1

    # Update entry
    u_resp = client.put(
        f"{API_V1_PREFIX}/practice/entries/{e_id}",
        json={
            "skill_category": "bowling",
            "drill_name": "Wide yorker spot bowling",
            "target": 24,
            "actual": 23,
            "unit": "balls",
            "rating": 5,
        },
    )
    assert u_resp.status_code == 200
    assert u_resp.json()["data"]["actual"] == 23.0

    # Delete entry
    d_resp = client.delete(f"{API_V1_PREFIX}/practice/entries/{e_id}")
    assert d_resp.status_code == 200
    assert client.get(f"{API_V1_PREFIX}/practice/sessions/{s_id}/entries").json()["data"] == []

    # Direct store FK enforcement check (nonexistent session_id must raise IntegrityError)
    with pytest.raises(sqlite3.IntegrityError):
        sqlite_store.create_entry(
            db_path=db_path,
            session_id=999999,
            skill_category="batting",
            drill_name="Invalid FK drill",
        )


def test_goal_crud_and_export(practice_client: tuple[TestClient, Path]) -> None:
    client, _ = practice_client

    # Create goal
    g_resp = client.post(
        f"{API_V1_PREFIX}/practice/goals",
        json={
            "title": "Improve death-over yorker accuracy",
            "description": "Hit target cone 20/24 balls",
            "goal_category": "bowling",
            "target_value": 24,
            "current_value": 15,
            "unit": "balls",
            "start_date": "2026-12-01",
            "target_date": "2026-12-31",
            "status": "active",
        },
    )
    assert g_resp.status_code == 201
    g_id = g_resp.json()["data"]["id"]

    # List & Get goal
    assert client.get(f"{API_V1_PREFIX}/practice/goals", params={"status": "active"}).json()["meta"]["total"] == 1
    assert client.get(f"{API_V1_PREFIX}/practice/goals/{g_id}").status_code == 200

    # Update goal
    u_resp = client.put(
        f"{API_V1_PREFIX}/practice/goals/{g_id}",
        json={
            "title": "Improve death-over yorker accuracy",
            "goal_category": "bowling",
            "target_value": 24,
            "current_value": 24,
            "unit": "balls",
            "start_date": "2026-12-01",
            "target_date": "2026-12-31",
            "status": "completed",
        },
    )
    assert u_resp.status_code == 200
    assert u_resp.json()["data"]["status"] == "completed"

    # Also add 1 session to verify JSON export
    client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={"session_date": "2026-12-03", "session_type": "fitness", "duration_minutes": 45},
    )
    exp = client.get(f"{API_V1_PREFIX}/practice/export")
    assert exp.status_code == 200
    exp_body = exp.json()
    assert exp_body["data"]["counts"] == {"sessions": 1, "entries": 0, "goals": 1}
    assert len(exp_body["data"]["practice_sessions"]) == 1
    assert len(exp_body["data"]["user_goals"]) == 1

    # Delete goal
    assert client.delete(f"{API_V1_PREFIX}/practice/goals/{g_id}").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/practice/goals/{g_id}").status_code == 404


def test_validation_404_and_transaction_rollback(practice_client: tuple[TestClient, Path]) -> None:
    client, db_path = practice_client

    # Invalid inputs -> 422 VALIDATION_ERROR
    r_bad_dur = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={"session_date": "2026-12-01", "session_type": "nets", "duration_minutes": 0},
    )
    assert r_bad_dur.status_code == 422
    assert r_bad_dur.json()["error"]["code"] == "VALIDATION_ERROR"

    r_bad_goal = client.post(
        f"{API_V1_PREFIX}/practice/goals",
        json={
            "title": "Bad date goal",
            "goal_category": "batting",
            "target_value": 100,
            "unit": "runs",
            "start_date": "2026-12-10",
            "target_date": "2026-12-01",
        },
    )
    assert r_bad_goal.status_code == 422

    r_bad_range = client.get(
        f"{API_V1_PREFIX}/practice/sessions",
        params={"date_from": "2026-12-10", "date_to": "2026-12-01"},
    )
    assert r_bad_range.status_code == 400
    assert r_bad_range.json()["error"]["code"] == "INVALID_DATE_RANGE"

    # Missing IDs -> 404
    assert client.get(f"{API_V1_PREFIX}/practice/sessions/999").json()["error"]["code"] == "SESSION_NOT_FOUND"
    assert client.post(
        f"{API_V1_PREFIX}/practice/sessions/999/entries",
        json={"skill_category": "batting", "drill_name": "Drive"},
    ).json()["error"]["code"] == "SESSION_NOT_FOUND"
    assert client.put(
        f"{API_V1_PREFIX}/practice/entries/999",
        json={"skill_category": "batting", "drill_name": "Drive"},
    ).json()["error"]["code"] == "ENTRY_NOT_FOUND"
    assert client.get(f"{API_V1_PREFIX}/practice/goals/999").json()["error"]["code"] == "GOAL_NOT_FOUND"

    # Transaction rollback check: invalid rating (99 violates SQLite CHECK 1..5) in nested entry
    # must roll back parent session insert as well!
    with pytest.raises(sqlite3.IntegrityError):
        sqlite_store.create_session(
            db_path=db_path,
            session_date="2026-12-03",
            session_type="nets",
            duration_minutes=30,
            entries=[{"skill_category": "batting", "drill_name": "Bad rating", "rating": 99}],
        )
    with sqlite_store.get_connection(db_path) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM practice_sessions").fetchone()[0]
        assert cnt == 0
