"""Integration tests for curated Personal Cricket Coach API (`/api/v1/coaching`)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.analytics.batting import compute_batting_stats
from src.analytics.bowling import compute_bowling_stats
from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def coaching_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return TestClient wired to an isolated temporary SQLite database."""
    temp_db = tmp_path / "test_coaching.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_player_coaching_batting_bowling_and_404(coaching_client: tuple[TestClient, Path]) -> None:
    client, _ = coaching_client

    # V Kohli (`ba607b88`)
    r_all = client.get(f"{API_V1_PREFIX}/coaching/player/ba607b88")
    assert r_all.status_code == 200
    body = r_all.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    assert body["data"]["advice_type"] == "curated_general"
    assert "not medical" in body["data"]["disclaimer"].lower()
    assert len(body["data"]["recommendations"]) >= 1

    r_bat = client.get(f"{API_V1_PREFIX}/coaching/player/ba607b88/batting")
    assert r_bat.status_code == 200
    assert all(rec["skill_category"] == "batting" for rec in r_bat.json()["data"]["recommendations"])

    # Top bowler from Phase 3
    top_bowler = str(compute_bowling_stats().iloc[0]["player_id"])
    r_bowl = client.get(f"{API_V1_PREFIX}/coaching/player/{top_bowler}/bowling")
    assert r_bowl.status_code == 200
    assert all(rec["skill_category"] == "bowling" for rec in r_bowl.json()["data"]["recommendations"])

    # Low-sample batter preserves sample warning
    low_pid = str(compute_batting_stats().query("balls_faced < 30").iloc[0]["player_id"])
    r_low = client.get(f"{API_V1_PREFIX}/coaching/player/{low_pid}/batting")
    assert r_low.status_code == 200
    assert r_low.json()["data"]["recommendations"][0]["is_low_sample"] is True

    # Unknown player -> 404
    assert client.get(f"{API_V1_PREFIX}/coaching/player/unknown_xyz").status_code == 404


def test_curated_drills_filtering_and_validation(coaching_client: tuple[TestClient, Path]) -> None:
    client, _ = coaching_client

    r_all = client.get(f"{API_V1_PREFIX}/coaching/drills")
    assert r_all.status_code == 200
    assert r_all.json()["meta"]["total"] >= 6

    r_bat_death = client.get(
        f"{API_V1_PREFIX}/coaching/drills",
        params={"skill_category": "batting", "phase": "death"},
    )
    assert r_bat_death.status_code == 200
    drills = r_bat_death.json()["data"]
    assert len(drills) >= 1
    assert all(d["skill_category"] == "batting" and d["phase"] == "death" for d in drills)

    # Invalid filter -> 422
    assert (
        client.get(f"{API_V1_PREFIX}/coaching/drills", params={"skill_category": "medical"}).status_code
        == 422
    )


def test_practice_progress_empty_and_populated(coaching_client: tuple[TestClient, Path]) -> None:
    client, db_path = coaching_client

    # Empty history
    r_empty = client.get(f"{API_V1_PREFIX}/coaching/progress")
    assert r_empty.status_code == 200
    e_data = r_empty.json()["data"]
    assert e_data["has_history"] is False
    assert e_data["total_sessions"] == 0
    assert e_data["goals_summary"]["avg_completion_pct"] is None

    # Populate via sqlite_store
    sqlite_store.create_session(
        db_path=db_path,
        session_date="2026-12-03",
        session_type="nets",
        duration_minutes=75,
        entries=[
            {
                "skill_category": "batting",
                "drill_name": "Strike rotation",
                "target": 20,
                "actual": 18,
                "unit": "balls",
                "rating": 4,
            }
        ],
    )
    sqlite_store.create_goal(
        db_path=db_path,
        title="Reach 85% yorker accuracy",
        goal_category="bowling",
        target_value=100,
        current_value=80,
        unit="pct",
        start_date="2026-12-01",
        target_date="2026-12-31",
    )

    r_pop = client.get(f"{API_V1_PREFIX}/coaching/progress")
    assert r_pop.status_code == 200
    p_data = r_pop.json()["data"]
    assert p_data["has_history"] is True
    assert p_data["total_sessions"] == 1
    assert p_data["total_duration_minutes"] == 75
    assert p_data["total_entries"] == 1
    assert p_data["skill_breakdown"]["batting"]["avg_rating"] == 4.0
    assert p_data["skill_breakdown"]["batting"]["avg_target_achievement_pct"] == 90.0
    assert p_data["goals_summary"]["avg_completion_pct"] == 80.0
