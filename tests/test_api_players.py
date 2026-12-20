"""Integration tests for Player Intelligence & DNA endpoints (`/api/v1/players`)."""

from fastapi.testclient import TestClient

from src.analytics.batting import compute_batting_stats
from src.analytics.bowling import compute_bowling_stats
from src.api.main import API_V1_PREFIX, create_app

client = TestClient(create_app())


def test_player_search_by_exact_name_and_pagination() -> None:
    resp = client.get(f"{API_V1_PREFIX}/players", params={"q": "V Kohli", "is_ipl_player": True})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    assert body["provenance"]["pipeline_version"] == "0.2.0-phase2"
    ids = {p["player_id"] for p in body["data"]}
    assert "ba607b88" in ids  # Virat Kohli


def test_player_search_by_alias_from_player_aliases() -> None:
    # `21d4e29b` is stored as `NA Saini` in people.csv and `Navdeep Saini` in aliases
    resp = client.get(f"{API_V1_PREFIX}/players", params={"q": "Navdeep Saini"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] >= 1
    match = [p for p in body["data"] if p["player_id"] == "21d4e29b"]
    assert len(match) == 1
    assert "Navdeep Saini" in match[0]["aliases"]


def test_unknown_player_returns_404() -> None:
    for suffix in ["", "/batting", "/bowling"]:
        resp = client.get(f"{API_V1_PREFIX}/players/unknown_xyz{suffix}")
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "PLAYER_NOT_FOUND"


def test_player_dna_profile_matches_phase3_outputs() -> None:
    kohli_id = "ba607b88"
    resp = client.get(f"{API_V1_PREFIX}/players/{kohli_id}")
    assert resp.status_code == 200
    body = resp.json()
    d = body["data"]

    expected_bat = compute_batting_stats(player_id=kohli_id).iloc[0]
    assert d["career_batting"]["runs"] == int(expected_bat["runs"])
    assert d["career_batting"]["balls_faced"] == int(expected_bat["balls_faced"])
    assert d["career_batting"]["is_low_sample"] is False
    assert d["career_batting"]["sample_warning"] is None
    assert len(d["phase_batting"]) >= 3


def test_player_batting_and_bowling_filters_and_super_over_toggle() -> None:
    # KL Rahul (`b17e2f24`) played in double Super Over match `1216517` (season 2020/21)
    kl_id = "b17e2f24"
    r_no_so = client.get(
        f"{API_V1_PREFIX}/players/{kl_id}/batting",
        params={"season": "2020/21", "include_super_over": False},
    )
    r_with_so = client.get(
        f"{API_V1_PREFIX}/players/{kl_id}/batting",
        params={"season": "2020/21", "include_super_over": True},
    )
    assert r_no_so.status_code == 200 and r_with_so.status_code == 200
    assert r_with_so.json()["data"]["runs"] > r_no_so.json()["data"]["runs"]

    # Phase + venue filter for batting
    r_phase = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/batting",
        params={"season": "2024", "venue_id": "351ac0b1", "phase": "powerplay"},
    )
    assert r_phase.status_code == 200
    expected_ph = compute_batting_stats(
        season="2024", venue_id="351ac0b1", phase="powerplay", player_id="ba607b88"
    ).iloc[0]
    assert r_phase.json()["data"]["runs"] == int(expected_ph["runs"])

    # Bowling stats check (YS Chahal `57ee1fde` or top bowler from Phase 3)
    top_bowler_row = compute_bowling_stats().iloc[0]
    top_bowler_id = str(top_bowler_row["player_id"])
    r_bowl = client.get(f"{API_V1_PREFIX}/players/{top_bowler_id}/bowling")
    assert r_bowl.status_code == 200
    assert r_bowl.json()["data"]["wickets"] == int(top_bowler_row["wickets"])


def test_player_low_sample_warning_and_invalid_phase() -> None:
    # Find a real low-sample batter (<30 balls) from Phase 3
    low_row = compute_batting_stats().query("balls_faced < 30").iloc[0]
    low_pid = str(low_row["player_id"])
    resp = client.get(f"{API_V1_PREFIX}/players/{low_pid}/batting")
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["is_low_sample"] is True
    assert d["sample_warning"] is not None

    bad_phase = client.get(f"{API_V1_PREFIX}/players/ba607b88/batting", params={"phase": "invalid"})
    assert bad_phase.status_code == 422
    assert bad_phase.json()["error"]["code"] == "VALIDATION_ERROR"
