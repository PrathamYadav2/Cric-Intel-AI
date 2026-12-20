"""Cross-module end-to-end workflows and OpenAPI contract audit tests (Phase 4 Step 2.9)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def workflow_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return a TestClient bound to an isolated temporary SQLite database."""
    temp_db = tmp_path / "test_cross_module.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_openapi_schema_and_cors_contract(workflow_client: tuple[TestClient, Path]) -> None:
    client, _ = workflow_client
    r_openapi = client.get("/openapi.json")
    assert r_openapi.status_code == 200
    spec = r_openapi.json()
    assert spec["openapi"].startswith("3.")
    paths = spec["paths"]
    assert f"{API_V1_PREFIX}/health" in paths
    assert f"{API_V1_PREFIX}/matches/{{match_id}}/scorecard" in paths
    assert f"{API_V1_PREFIX}/strategy/plans/{{plan_id}}/export" in paths
    assert f"{API_V1_PREFIX}/coaching/progress" in paths
    assert f"{API_V1_PREFIX}/explainer/strategy" in paths

    # Verify CORS preflight allows PUT for Practice/Strategy updates
    r_opt = client.options(
        f"{API_V1_PREFIX}/strategy/plans/1",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
        },
    )
    assert r_opt.status_code == 200
    assert "PUT" in r_opt.headers.get("access-control-allow-methods", "")


def test_workflow_a_match_intelligence(workflow_client: tuple[TestClient, Path]) -> None:
    client, _ = workflow_client

    # 1. Search matches in season 2017 for SRH
    m_list = client.get(f"{API_V1_PREFIX}/matches", params={"season": "2017", "team_id": "srh"})
    assert m_list.status_code == 200
    first_match = m_list.json()["data"][0]
    mid = first_match["match_id"]
    assert mid == "1082591"

    # 2. Fetch match detail
    m_detail = client.get(f"{API_V1_PREFIX}/matches/{mid}")
    assert m_detail.status_code == 200
    pom_id = m_detail.json()["data"]["player_of_match"]["player_id"]

    # 3. Fetch scorecard and verify totals
    m_card = client.get(f"{API_V1_PREFIX}/matches/{mid}/scorecard")
    assert m_card.status_code == 200
    inn1 = m_card.json()["data"]["innings"][0]
    assert inn1["total_runs"] == 207 and inn1["total_wickets"] == 4

    # 4. Fetch relevant player & team analytics
    assert client.get(f"{API_V1_PREFIX}/players/{pom_id}/batting", params={"season": "2017"}).status_code == 200
    assert client.get(f"{API_V1_PREFIX}/teams/srh", params={"season": "2017"}).status_code == 200

    # 5. Generate Decision Explainer response for that player
    exp = client.post(
        f"{API_V1_PREFIX}/explainer/player",
        json={"player_id": pom_id, "role": "batting", "season": "2017"},
    )
    assert exp.status_code == 200
    assert exp.json()["data"]["statistical_evidence"]["batting"]["runs"] > 0


def test_workflow_b_player_intelligence(workflow_client: tuple[TestClient, Path]) -> None:
    client, _ = workflow_client

    # 1. Search by name and alias
    r_name = client.get(f"{API_V1_PREFIX}/players", params={"q": "V Kohli"})
    r_alias = client.get(f"{API_V1_PREFIX}/players", params={"q": "Navdeep Saini"})
    assert r_name.status_code == 200 and r_alias.status_code == 200
    kohli_id = [p["player_id"] for p in r_name.json()["data"] if p["name"] == "V Kohli"][0]
    assert any(p["player_id"] == "21d4e29b" for p in r_alias.json()["data"])

    # 2. Profile + 3. Batting & Bowling stats
    assert client.get(f"{API_V1_PREFIX}/players/{kohli_id}").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/players/{kohli_id}/batting").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/players/{kohli_id}/bowling").status_code == 200

    # 4. Coaching recommendations + 5. Available drills
    r_coach = client.get(f"{API_V1_PREFIX}/coaching/player/{kohli_id}")
    r_drills = client.get(f"{API_V1_PREFIX}/coaching/drills", params={"skill_category": "batting"})
    assert r_coach.status_code == 200 and r_drills.status_code == 200
    assert len(r_coach.json()["data"]["recommendations"]) >= 1
    assert len(r_drills.json()["data"]) >= 1


def test_workflow_c_practice_tracking(workflow_client: tuple[TestClient, Path]) -> None:
    client, _ = workflow_client

    # 1. Create session
    s = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={"session_date": "2026-12-03", "session_type": "nets", "duration_minutes": 60},
    )
    assert s.status_code == 201
    sid = s.json()["data"]["id"]

    # 2. Add entry
    e = client.post(
        f"{API_V1_PREFIX}/practice/sessions/{sid}/entries",
        json={"skill_category": "bowling", "drill_name": "Yorker spot", "target": 24, "actual": 18, "rating": 4},
    )
    assert e.status_code == 201

    # 3. Create goal
    g = client.post(
        f"{API_V1_PREFIX}/practice/goals",
        json={
            "title": "85% yorker accuracy",
            "goal_category": "bowling",
            "target_value": 24,
            "current_value": 18,
            "unit": "balls",
            "start_date": "2026-12-01",
            "target_date": "2026-12-31",
        },
    )
    assert g.status_code == 201
    gid = g.json()["data"]["id"]

    # 4. Fetch coaching progress
    prog = client.get(f"{API_V1_PREFIX}/coaching/progress")
    assert prog.status_code == 200
    assert prog.json()["data"]["has_history"] is True
    assert prog.json()["data"]["total_sessions"] == 1
    assert prog.json()["data"]["total_entries"] == 1

    # 5. Export practice data
    exp = client.get(f"{API_V1_PREFIX}/practice/export")
    assert exp.status_code == 200
    assert exp.json()["data"]["counts"] == {"sessions": 1, "entries": 1, "goals": 1}

    # 6. Delete session & goal -> verify cascade & clean state
    d_s = client.delete(f"{API_V1_PREFIX}/practice/sessions/{sid}")
    assert d_s.status_code == 200
    assert d_s.json()["data"]["deleted_entries_count"] == 1
    assert client.delete(f"{API_V1_PREFIX}/practice/goals/{gid}").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/coaching/progress").json()["data"]["has_history"] is False


def test_workflow_d_tactical_strategy(workflow_client: tuple[TestClient, Path]) -> None:
    client, _ = workflow_client

    # 1. Create plan
    c = client.post(
        f"{API_V1_PREFIX}/strategy/plans",
        json={
            "title": "MI vs CSK Strategy",
            "plan_type": "match_strategy",
            "team_id": "mi",
            "opponent_team_id": "csk",
            "venue_id": "9e236baa",
            "plan_data": {"powerplay": "Target early swing"},
            "status": "draft",
        },
    )
    assert c.status_code == 201
    pid = c.json()["data"]["id"]

    # 2. Retrieve + 3. Update
    assert client.get(f"{API_V1_PREFIX}/strategy/plans/{pid}").status_code == 200
    u = client.put(
        f"{API_V1_PREFIX}/strategy/plans/{pid}",
        json={
            "title": "MI vs CSK Finalized Strategy",
            "plan_type": "match_strategy",
            "team_id": "mi",
            "opponent_team_id": "csk",
            "venue_id": "9e236baa",
            "plan_data": {"powerplay": "Target early swing", "death": "Wide yorkers"},
            "status": "active",
        },
    )
    assert u.status_code == 200 and u.json()["data"]["status"] == "active"

    # 4. Generate strategy explanation
    exp = client.post(f"{API_V1_PREFIX}/explainer/strategy", json={"plan_id": pid})
    assert exp.status_code == 200
    assert "head_to_head" in exp.json()["data"]["statistical_evidence"]

    # 5. Export + 6. Delete
    assert client.get(f"{API_V1_PREFIX}/strategy/plans/{pid}/export").status_code == 200
    assert client.delete(f"{API_V1_PREFIX}/strategy/plans/{pid}").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/strategy/plans/{pid}").status_code == 404


def test_workflow_e_team_and_venue_intelligence(workflow_client: tuple[TestClient, Path]) -> None:
    client, _ = workflow_client

    assert client.get(f"{API_V1_PREFIX}/teams/mi").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/teams/head-to-head", params={"team_a": "mi", "team_b": "csk"}).status_code == 200
    assert client.get(f"{API_V1_PREFIX}/teams/mi/phases").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/venues/351ac0b1").status_code == 200
    assert client.get(f"{API_V1_PREFIX}/venues/351ac0b1/phases").status_code == 200

    assert client.post(f"{API_V1_PREFIX}/explainer/team", json={"team_id": "mi"}).status_code == 200
    assert client.post(f"{API_V1_PREFIX}/explainer/venue", json={"venue_id": "351ac0b1"}).status_code == 200
