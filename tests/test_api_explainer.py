"""Integration tests for rule-based Decision Explainer API (`/api/v1/explainer`)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.analytics.batting import compute_batting_stats
from src.analytics.matchups import compute_batter_vs_bowler
from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def explainer_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return TestClient wired to an isolated temporary SQLite database."""
    temp_db = tmp_path / "test_explainer.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_explain_player_valid_low_sample_and_404(explainer_client: tuple[TestClient, Path]) -> None:
    client, _ = explainer_client

    # Career batter V Kohli (`ba607b88`)
    r_ok = client.post(
        f"{API_V1_PREFIX}/explainer/player",
        json={"player_id": "ba607b88", "role": "batting", "season": "2024"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    d = body["data"]
    assert d["topic"] == "player"
    assert d["is_low_sample"] is False
    assert d["statistical_evidence"]["batting"]["runs"] == 741
    assert any("correlation" in lim.lower() for lim in d["limitations"])

    # Low-sample batter (<30 balls) must carry is_low_sample=True
    low_pid = str(compute_batting_stats().query("balls_faced < 30").iloc[0]["player_id"])
    r_low = client.post(
        f"{API_V1_PREFIX}/explainer/player",
        json={"player_id": low_pid, "role": "batting"},
    )
    assert r_low.status_code == 200
    assert r_low.json()["data"]["is_low_sample"] is True

    # Unknown player -> 404 PLAYER_NOT_FOUND
    r_404 = client.post(f"{API_V1_PREFIX}/explainer/player", json={"player_id": "unknown_xyz"})
    assert r_404.status_code == 404
    assert r_404.json()["error"]["code"] == "PLAYER_NOT_FOUND"


def test_explain_matchup_valid_low_sample_and_errors(explainer_client: tuple[TestClient, Path]) -> None:
    client, _ = explainer_client

    # V Kohli vs RA Jadeja (large sample)
    top_mu = compute_batter_vs_bowler(batter_id="ba607b88").iloc[0]
    r_ok = client.post(
        f"{API_V1_PREFIX}/explainer/matchup",
        json={"batter_id": "ba607b88", "bowler_id": str(top_mu["bowler_id"])},
    )
    assert r_ok.status_code == 200
    d = r_ok.json()["data"]
    assert d["is_low_sample"] is False
    assert d["statistical_evidence"]["balls_faced"] == int(top_mu["balls_faced"])

    # Small matchup (<12 balls)
    small_mu = compute_batter_vs_bowler(batter_id="ba607b88").query("balls_faced < 12").iloc[0]
    r_low = client.post(
        f"{API_V1_PREFIX}/explainer/matchup",
        json={"batter_id": "ba607b88", "bowler_id": str(small_mu["bowler_id"])},
    )
    assert r_low.status_code == 200
    assert r_low.json()["data"]["is_low_sample"] is True

    # Same player -> 400
    r_same = client.post(
        f"{API_V1_PREFIX}/explainer/matchup",
        json={"batter_id": "ba607b88", "bowler_id": "ba607b88"},
    )
    assert r_same.status_code == 400
    assert r_same.json()["error"]["code"] == "INVALID_MATCHUP_PLAYERS"

    # Unknown player -> 404
    assert (
        client.post(
            f"{API_V1_PREFIX}/explainer/matchup",
            json={"batter_id": "ba607b88", "bowler_id": "nope"},
        ).status_code
        == 404
    )


def test_explain_team_venue_strategy_and_validation(explainer_client: tuple[TestClient, Path]) -> None:
    client, db_path = explainer_client

    r_team = client.post(f"{API_V1_PREFIX}/explainer/team", json={"team_id": "mi"})
    assert r_team.status_code == 200
    assert r_team.json()["data"]["statistical_evidence"]["team_id"] == "mi"
    assert client.post(f"{API_V1_PREFIX}/explainer/team", json={"team_id": "unknown"}).status_code == 404

    r_venue = client.post(f"{API_V1_PREFIX}/explainer/venue", json={"venue_id": "351ac0b1"})
    assert r_venue.status_code == 200
    assert r_venue.json()["data"]["statistical_evidence"]["venue_id"] == "351ac0b1"
    assert client.post(f"{API_V1_PREFIX}/explainer/venue", json={"venue_id": "unknown"}).status_code == 404

    # Strategy explanation using temp SQLite plan
    plan = sqlite_store.create_tactical_plan(
        db_path=db_path,
        title="MI vs CSK Wankhede Plan",
        plan_type="match_strategy",
        team_id="mi",
        opponent_team_id="csk",
        venue_id="9e236baa",
        plan_data={"batting_strategy": "Attack powerplay"},
        status="active",
    )
    r_strat = client.post(f"{API_V1_PREFIX}/explainer/strategy", json={"plan_id": plan["id"]})
    assert r_strat.status_code == 200
    s_data = r_strat.json()["data"]
    assert s_data["topic"] == "strategy"
    assert "head_to_head" in s_data["statistical_evidence"]
    assert "venue_context" in s_data["statistical_evidence"]

    assert client.post(f"{API_V1_PREFIX}/explainer/strategy", json={"plan_id": 9999}).status_code == 404

    # Invalid payload -> 422
    r_422 = client.post(f"{API_V1_PREFIX}/explainer/player", json={"player_id": ""})
    assert r_422.status_code == 422
    assert r_422.json()["error"]["code"] == "VALIDATION_ERROR"
