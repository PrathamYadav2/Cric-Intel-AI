"""Integration tests for Team, Venue, and Matchup analytics endpoints (`/api/v1`)."""

from fastapi.testclient import TestClient

from src.analytics.matchups import compute_batter_vs_bowler
from src.analytics.teams import compute_team_records
from src.analytics.venues import compute_venue_stats
from src.api.main import API_V1_PREFIX, create_app

client = TestClient(create_app())


def test_teams_list_and_win_percentage_denominators() -> None:
    resp = client.get(f"{API_V1_PREFIX}/teams")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    assert body["meta"]["total"] == 15
    assert "normal_win_pct_formula" in body["meta"]
    assert "effective_win_pct_formula" in body["meta"]

    expected = compute_team_records().set_index("team_id")
    for item in body["data"]:
        tid = item["team_id"]
        assert item["wins"] + item["losses"] + item["ties"] + item["no_results"] == item["matches_played"]
        assert item["wins"] == int(expected.loc[tid, "wins"])
        assert item["super_over_wins"] == int(expected.loc[tid, "super_over_wins"])
        assert item["normal_win_pct"] == float(expected.loc[tid, "normal_win_pct"])
        assert item["effective_win_pct"] == float(expected.loc[tid, "effective_win_pct"])


def test_team_detail_phases_and_head_to_head() -> None:
    r_mi = client.get(f"{API_V1_PREFIX}/teams/mi")
    assert r_mi.status_code == 200
    assert r_mi.json()["data"]["canonical_team_name"] == "Mumbai Indians"

    r_ph = client.get(f"{API_V1_PREFIX}/teams/mi/phases")
    assert r_ph.status_code == 200
    phases = {p["phase"] for p in r_ph.json()["data"]}
    assert {"powerplay", "middle", "death"}.issubset(phases)

    r_h2h = client.get(f"{API_V1_PREFIX}/teams/head-to-head", params={"team_a": "mi", "team_b": "csk"})
    assert r_h2h.status_code == 200
    h = r_h2h.json()["data"]
    assert h["matches_played"] == h["team_a_wins"] + h["team_b_wins"] + h["ties"] + h["no_results"]

    # Same team -> 400; unknown team -> 404
    assert client.get(f"{API_V1_PREFIX}/teams/head-to-head", params={"team_a": "mi", "team_b": "mi"}).status_code == 400
    assert client.get(f"{API_V1_PREFIX}/teams/unknown_team").status_code == 404


def test_venues_normal_20_over_filtering_and_phases() -> None:
    r_list = client.get(f"{API_V1_PREFIX}/venues", params={"page_size": 50})
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["meta"]["total"] == 36
    assert "completed_normal_match_rule" in body["meta"]

    # Check M Chinnaswamy (`351ac0b1`) matches Phase 3 output exactly (including non-DL shortened count)
    r_ch = client.get(f"{API_V1_PREFIX}/venues/351ac0b1")
    assert r_ch.status_code == 200
    ch = r_ch.json()["data"]
    expected = compute_venue_stats(venue_id="351ac0b1").iloc[0]
    assert ch["total_matches"] == int(expected["total_matches"])
    assert ch["completed_normal_matches"] == int(expected["completed_normal_matches"])
    assert ch["dl_matches"] == int(expected["dl_matches"])
    assert ch["shortened_non_dl_matches"] == int(expected["shortened_non_dl_matches"])
    assert ch["abandoned_no_result_matches"] == int(expected["abandoned_no_result_matches"])
    assert ch["avg_1st_innings_score"] == float(expected["avg_1st_innings_score"])

    r_vph = client.get(f"{API_V1_PREFIX}/venues/351ac0b1/phases")
    assert r_vph.status_code == 200
    assert {"powerplay", "middle", "death"}.issubset({p["phase"] for p in r_vph.json()["data"]})

    assert client.get(f"{API_V1_PREFIX}/venues/unknown_venue").status_code == 404


def test_matchups_calculations_and_12_ball_threshold() -> None:
    # Missing both batter_id and bowler_id -> 400
    r_bad = client.get(f"{API_V1_PREFIX}/matchups")
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "MATCHUP_FILTER_REQUIRED"

    # V Kohli (`ba607b88`) matchups
    r_mu = client.get(f"{API_V1_PREFIX}/matchups", params={"batter_id": "ba607b88", "page_size": 100})
    assert r_mu.status_code == 200
    body = r_mu.json()
    assert body["provenance"]["pipeline_version"] == "0.2.0-phase2"
    rows = body["data"]
    assert len(rows) > 0

    # Top matchup matches Phase 3 output
    expected = compute_batter_vs_bowler(batter_id="ba607b88").iloc[0]
    top = rows[0]
    assert top["bowler_id"] == str(expected["bowler_id"])
    assert top["balls_faced"] == int(expected["balls_faced"])
    assert top["runs_scored"] == int(expected["runs_scored"])
    assert top["dismissals"] == int(expected["dismissals"])
    assert top["is_low_sample"] is False

    # Verify 12-ball low-sample threshold on small matchups
    r_small = client.get(
        f"{API_V1_PREFIX}/matchups",
        params={"batter_id": "ba607b88", "season": "2024", "phase": "death"},
    )
    assert r_small.status_code == 200
    for item in r_small.json()["data"]:
        if item["balls_faced"] < 12:
            assert item["is_low_sample"] is True
            assert item["sample_warning"] is not None
        else:
            assert item["is_low_sample"] is False
