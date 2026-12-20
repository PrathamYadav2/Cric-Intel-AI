"""Integration tests for Tactical Strategy Lab (`/api/v1/strategy`) using tmp_path SQLite."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def strategy_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return a FastAPI TestClient bound to an isolated temporary SQLite DB."""
    temp_db = tmp_path / "test_strategy.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_idempotent_init_and_practice_tables_preserved(tmp_path: Path) -> None:
    db_file = tmp_path / "migrate_check.db"
    sqlite_store.init_db(db_file)
    # Seed a practice session before repeated init_db
    sess = sqlite_store.create_session(db_file, "2026-12-01", "nets", 60)
    sqlite_store.init_db(db_file)

    with sqlite_store.get_connection(db_file) as conn:
        tables = sorted(
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        assert {"practice_entries", "practice_sessions", "tactical_plans", "user_goals"}.issubset(
            set(tables)
        )
        cnt = conn.execute("SELECT COUNT(*) FROM practice_sessions WHERE id = ?", (sess["id"],)).fetchone()[0]
        assert cnt == 1


def test_tactical_plan_crud_and_export(strategy_client: tuple[TestClient, Path]) -> None:
    client, db_path = strategy_client

    # Seed practice session to ensure strategy operations do not affect practice data
    sqlite_store.create_session(db_path, "2026-12-02", "fitness", 45)

    plan_payload = {
        "title": "MI vs CSK Powerplay & Death Plan",
        "description": "Target middle-overs spin and death yorkers at Wankhede",
        "plan_type": "match_strategy",
        "match_format": "T20",
        "team_id": "mi",
        "opponent_team_id": "csk",
        "venue_id": "9e236baa",
        "season": "2024",
        "status": "active",
        "plan_data": {
            "batting_strategy": {"powerplay_target": 55},
            "bowling_strategy": {"death_overs": ["Jasprit Bumrah"]},
            "field_placement_notes": "Deep point and fine leg back after over 6",
            "opponent_weaknesses": ["High-pace back-of-length"],
            "player_matchups": [{"batter_id": "ba607b88", "bowler_id": "462411b3"}],
            "phase_wise_plans": {"powerplay": "Attack wide lines", "death": "Wide yorkers"},
            "match_situation_notes": "Chase-friendly venue",
        },
    }

    c_resp = client.post(f"{API_V1_PREFIX}/strategy/plans", json=plan_payload)
    assert c_resp.status_code == 201
    c_body = c_resp.json()
    assert set(c_body.keys()) == {"data", "meta", "provenance"}
    pid = c_body["data"]["id"]
    assert c_body["data"]["plan_data"]["batting_strategy"]["powerplay_target"] == 55

    # Retrieve
    g_resp = client.get(f"{API_V1_PREFIX}/strategy/plans/{pid}")
    assert g_resp.status_code == 200
    assert g_resp.json()["data"]["title"] == plan_payload["title"]

    # Update
    updated_payload = {**plan_payload, "status": "completed", "title": "MI vs CSK Updated Plan"}
    u_resp = client.put(f"{API_V1_PREFIX}/strategy/plans/{pid}", json=updated_payload)
    assert u_resp.status_code == 200
    assert u_resp.json()["data"]["status"] == "completed"
    assert u_resp.json()["data"]["title"] == "MI vs CSK Updated Plan"

    # Export
    e_resp = client.get(f"{API_V1_PREFIX}/strategy/plans/{pid}/export")
    assert e_resp.status_code == 200
    e_body = e_resp.json()
    assert e_body["data"]["schema_version"] == "strategy_plan_v1"
    assert e_body["data"]["plan"]["id"] == pid

    # Delete
    d_resp = client.delete(f"{API_V1_PREFIX}/strategy/plans/{pid}")
    assert d_resp.status_code == 200
    assert d_resp.json()["data"] == {"deleted_plan_id": pid}
    assert client.get(f"{API_V1_PREFIX}/strategy/plans/{pid}").status_code == 404

    # Verify practice records stayed completely untouched
    with sqlite_store.get_connection(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM practice_sessions").fetchone()[0] == 1


def test_filtering_pagination_and_validation_errors(strategy_client: tuple[TestClient, Path]) -> None:
    client, _ = strategy_client

    for idx, (st, ptype, season) in enumerate(
        [
            ("draft", "batting_plan", "2024"),
            ("active", "bowling_plan", "2024"),
            ("active", "batting_plan", "2023"),
        ],
        start=1,
    ):
        r = client.post(
            f"{API_V1_PREFIX}/strategy/plans",
            json={
                "title": f"Plan {idx}",
                "plan_type": ptype,
                "season": season,
                "status": st,
                "plan_data": {"notes": f"step {idx}"},
            },
        )
        assert r.status_code == 201

    # Filters
    f_resp = client.get(
        f"{API_V1_PREFIX}/strategy/plans",
        params={"status": "active", "plan_type": "batting_plan", "season": "2023"},
    )
    assert f_resp.status_code == 200
    assert f_resp.json()["meta"]["total"] == 1

    # Pagination
    p_resp = client.get(f"{API_V1_PREFIX}/strategy/plans", params={"page": 1, "page_size": 2})
    assert p_resp.status_code == 200
    assert len(p_resp.json()["data"]) == 2
    assert p_resp.json()["meta"]["total"] == 3

    # Invalid plan_data (array instead of JSON object) -> 422
    bad_json_obj = client.post(
        f"{API_V1_PREFIX}/strategy/plans",
        json={"title": "Bad", "plan_type": "batting_plan", "plan_data": ["not", "an", "object"]},
    )
    assert bad_json_obj.status_code == 422
    assert bad_json_obj.json()["error"]["code"] == "VALIDATION_ERROR"

    # Malformed raw JSON body -> 422
    bad_raw = client.post(
        f"{API_V1_PREFIX}/strategy/plans",
        content="{broken json",
        headers={"Content-Type": "application/json"},
    )
    assert bad_raw.status_code == 422

    # Invalid status -> 422
    bad_status = client.post(
        f"{API_V1_PREFIX}/strategy/plans",
        json={"title": "Bad Status", "plan_type": "batting_plan", "status": "unknown", "plan_data": {}},
    )
    assert bad_status.status_code == 422

    # Unknown plan ID -> 404 PLAN_NOT_FOUND
    for method, url in [
        ("GET", f"{API_V1_PREFIX}/strategy/plans/999"),
        ("GET", f"{API_V1_PREFIX}/strategy/plans/999/export"),
        ("DELETE", f"{API_V1_PREFIX}/strategy/plans/999"),
    ]:
        resp = client.request(method, url)
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "PLAN_NOT_FOUND"
