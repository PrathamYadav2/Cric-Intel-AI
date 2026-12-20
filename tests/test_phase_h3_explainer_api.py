"""Phase H.3 integration tests for upgraded and new Decision Explainer APIs (`/api/v1/explainer/*`)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def h3_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return isolated FastAPI TestClient wired to a fresh temporary SQLite DB."""
    temp_db = tmp_path / "test_phase_h3_explainer.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_h3_upgraded_endpoints_universal_coverage_and_recent_insights_compat(
    h3_client: tuple[TestClient, Path],
) -> None:
    client, db_path = h3_client

    # 1. Player explainer: Women's Hundred 5-ball over integration via Module 2 Cricket DNA
    r_p_h = client.post(
        f"{API_V1_PREFIX}/explainer/player",
        json={
            "player_id": "52d1dbc8",
            "role": "batting",
            "scope": "universal",
            "canonical_format": "Hundred",
            "gender": "female",
        },
    )
    assert r_p_h.status_code == 200
    d_ph = r_p_h.json()["data"]
    assert d_ph["topic"] == "player"
    bat = d_ph["statistical_evidence"]["batting"]
    assert bat["balls_per_over"] == 5
    assert bat["balls_faced"] == 570
    assert bat["boundary_runs_pct"] is not None
    assert bat["strike_rotation_pct"] is not None
    assert len(d_ph["unsupported_gaps"]) >= 1

    # Men's T20I bowler via Module 2 Bowling DNA
    r_p_t20i = client.post(
        f"{API_V1_PREFIX}/explainer/player",
        json={
            "player_id": "14f96089",
            "role": "bowling",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert r_p_t20i.status_code == 200
    assert r_p_t20i.json()["data"]["statistical_evidence"]["bowling"]["wickets"] > 0

    # 2. Matchup explainer: ODI SR shrinkage disabled policy preserved + Module 4 parity
    r_mu_odi = client.post(
        f"{API_V1_PREFIX}/explainer/matchup",
        json={
            "batter_id": "ba607b88",
            "bowler_id": "14f96089",
            "scope": "universal",
            "canonical_format": "ODI",
            "gender": "male",
        },
    )
    assert r_mu_odi.status_code == 200
    d_mu = r_mu_odi.json()["data"]
    ev_mu = d_mu["statistical_evidence"]
    assert ev_mu["balls_faced"] == 295
    assert ev_mu["runs_scored"] == 302
    assert ev_mu["shrinkage_policy_status"] == "disabled_unvalidated"
    assert ev_mu["shrunk_sr_estimate"] is None
    assert d_mu["confidence"]["status"] in {"supported", "insufficient_data"}

    # IPL T20 shrinkage active on same pair
    r_mu_ipl = client.post(
        f"{API_V1_PREFIX}/explainer/matchup",
        json={"batter_id": "ba607b88", "bowler_id": "14f96089", "scope": "ipl"},
    )
    assert r_mu_ipl.status_code == 200
    assert r_mu_ipl.json()["data"]["statistical_evidence"]["shrunk_sr_estimate"] is not None

    # 3. Team explainer: RecentInsightsCard compatibility keys + Module 3 enrichment
    r_team = client.post(f"{API_V1_PREFIX}/explainer/team", json={"team_id": "mi"})
    assert r_team.status_code == 200
    ev_t = r_team.json()["data"]["statistical_evidence"]
    for key in ("team_id", "matches_played", "normal_win_pct", "wins", "losses"):
        assert key in ev_t
    assert "chasing_vs_setting" in ev_t
    assert isinstance(ev_t.get("top_recommendations"), list)

    # 4. Venue explainer: RecentInsightsCard keys + toss_field_pct
    r_ven = client.post(f"{API_V1_PREFIX}/explainer/venue", json={"venue_id": "351ac0b1"})
    assert r_ven.status_code == 200
    ev_v = r_ven.json()["data"]["statistical_evidence"]
    for key in ("completed_normal_matches", "avg_1st_innings_score", "chase_win_pct", "toss_field_pct"):
        assert key in ev_v

    # 5. Strategy explainer: verify universal non-IPL venue bug fix (R Premadasa Colombo `146a8a08`)
    uni_plan = sqlite_store.create_tactical_plan(
        db_path=db_path,
        title="Australia vs Sri Lanka T20I Colombo Plan",
        plan_type="match_strategy",
        team_id="male_intl_australia",
        opponent_team_id="male_intl_sri_lanka",
        venue_id="146a8a08",
        match_format="T20I",
        plan_data={"bowling_plan": "Attack middle overs"},
        status="active",
    )
    r_strat = client.post(f"{API_V1_PREFIX}/explainer/strategy", json={"plan_id": uni_plan["id"]})
    assert r_strat.status_code == 200
    s_ev = r_strat.json()["data"]["statistical_evidence"]
    assert s_ev["scope"] == "universal"
    assert s_ev["head_to_head"]["matches_played"] > 0
    assert s_ev["venue_context"]["venue_id"] == "146a8a08"
    assert "canonical_venue_name" in s_ev["venue_context"]

    # Venue-only T20 plan at non-IPL Lord's (`c6e9ea3f`) also resolves universal venue_context
    venue_only_plan = sqlite_store.create_tactical_plan(
        db_path=db_path,
        title="Lord's T20 Venue Plan",
        plan_type="venue_prep",
        venue_id="c6e9ea3f",
        match_format="T20",
        plan_data={"target_par": "Assess chase bias"},
        status="active",
    )
    r_strat_v = client.post(f"{API_V1_PREFIX}/explainer/strategy", json={"plan_id": venue_only_plan["id"]})
    assert r_strat_v.status_code == 200
    sv_ev = r_strat_v.json()["data"]["statistical_evidence"]
    assert sv_ev["scope"] == "universal"
    assert sv_ev["venue_context"]["venue_id"] == "c6e9ea3f"


def test_h3_prediction_explainer_across_cohorts_and_counterfactual(
    h3_client: tuple[TestClient, Path],
) -> None:
    client, _ = h3_client

    # Men's T20I chase with counterfactual scenario -> exact H.2 reconstruction + counterfactual diffs
    r_t20i = client.post(
        f"{API_V1_PREFIX}/explainer/prediction",
        json={
            "simulation": {
                "canonical_format": "T20I",
                "gender": "male",
                "innings_number": 2,
                "current_score": 112,
                "overs_completed": 14.2,
                "wickets_lost": 3,
                "target_runs": 168,
                "batting_team_id": "male_intl_australia",
                "bowling_team_id": "male_intl_sri_lanka",
                "venue_id": "146a8a08",
                "scenario": {"additional_runs": 18, "wickets_lost_delta": -1},
            }
        },
    )
    assert r_t20i.status_code == 200
    d = r_t20i.json()["data"]
    assert d["topic"] == "prediction"
    assert d["is_estimate"] is True
    assert d["proves_causation"] is False
    assert d["uses_external_shap_or_lime"] is False
    assert len(d["model_metadata"]) >= 1
    assert "evaluation_metrics" in d["model_metadata"][0]
    for me in d["attribution_result"]["model_explanations"]:
        total = me["baseline_reference_value"] + sum(a["contribution"] for a in me["attributions"])
        assert abs(me["predicted_raw_value"] - total) < 1e-5
        assert me["reconstruction_abs_error"] < 1e-9
        if me["probability_reconstruction_abs_error"] is not None:
            assert me["probability_reconstruction_abs_error"] < 1e-9
    assert len(d["attribution_result"]["counterfactual_explanations"]) >= 1

    # Women's Hundred (5-ball overs)
    r_hun = client.post(
        f"{API_V1_PREFIX}/explainer/prediction",
        json={
            "simulation": {
                "canonical_format": "Hundred",
                "gender": "female",
                "innings_number": 2,
                "current_score": 84,
                "overs_completed": 12.3,
                "wickets_lost": 3,
                "target_runs": 135,
            }
        },
    )
    assert r_hun.status_code == 200
    assert r_hun.json()["data"]["attribution_result"]["balls_per_over"] == 5

    # Men's ODI
    r_odi = client.post(
        f"{API_V1_PREFIX}/explainer/prediction",
        json={
            "simulation": {
                "canonical_format": "ODI",
                "gender": "male",
                "innings_number": 1,
                "current_score": 195,
                "overs_completed": 34.4,
                "wickets_lost": 4,
            }
        },
    )
    assert r_odi.status_code == 200
    assert r_odi.json()["data"]["attribution_result"]["format_group"] == "ODI_LA"

    # Men's Test (3-way Softmax classifier + target_class='draw')
    r_test = client.post(
        f"{API_V1_PREFIX}/explainer/prediction",
        json={
            "target_class": "draw",
            "simulation": {
                "canonical_format": "Test",
                "gender": "male",
                "innings_number": 3,
                "current_score": 180,
                "overs_completed": 52.0,
                "wickets_lost": 4,
                "is_team1_batting": True,
                "prior_team1_runs": 340,
                "prior_team2_runs": 310,
                "prior_match_overs": 180.0,
            },
        },
    )
    assert r_test.status_code == 200
    d_test = r_test.json()["data"]
    assert d_test["simulation_result"]["baseline_prediction"]["draw_probability"] is not None
    assert any(
        me["contribution_unit"] == "scaled_logit" and me["target_class"] == "draw"
        for me in d_test["attribution_result"]["model_explanations"]
    )

    # Blocked Women's Test & First-Class cohort -> 400 UNSUPPORTED_MODEL_COHORT
    for blocked_fmt in ("Test", "First-Class"):
        r_blk = client.post(
            f"{API_V1_PREFIX}/explainer/prediction",
            json={
                "simulation": {
                    "canonical_format": blocked_fmt,
                    "gender": "female",
                    "innings_number": 1,
                    "current_score": 90,
                    "overs_completed": 30.0,
                    "wickets_lost": 3,
                }
            },
        )
        assert r_blk.status_code == 400
        assert r_blk.json()["error"]["code"] == "UNSUPPORTED_MODEL_COHORT"


def test_h3_match_decision_explainer_proxies_modules_and_missing_signals(
    h3_client: tuple[TestClient, Path],
) -> None:
    client, _ = h3_client

    # 1. Toss / Venue Choice (Module 3 + Module 5 + H.2 attribution)
    r_toss = client.post(
        f"{API_V1_PREFIX}/explainer/match-decision",
        json={
            "decision_type": "toss_venue_choice",
            "simulation": {
                "canonical_format": "T20I",
                "gender": "male",
                "innings_number": 1,
                "current_score": 0,
                "overs_completed": 0.0,
                "wickets_lost": 0,
                "batting_team_id": "male_intl_australia",
                "bowling_team_id": "male_intl_sri_lanka",
                "venue_id": "146a8a08",
                "toss_decision": "bat",
            },
        },
    )
    assert r_toss.status_code == 200
    dt = r_toss.json()["data"]
    assert dt["uses_native_player_ml"] is False
    assert dt["proves_causation"] is False
    assert "captaincy_intent_and_dressing_room_plans" in dt["unavailable_signals"]
    assert "model_toss_comparison" in dt["statistical_evidence"]
    assert "venue_history" in dt["statistical_evidence"]
    assert "module_3_opponent_exploitation" in dt["evidence_modules_used"]

    # 2. Bowling Selection (Heuristic Proxy grounded in Module 4 + Module 5)
    r_bowl = client.post(
        f"{API_V1_PREFIX}/explainer/match-decision",
        json={
            "decision_type": "bowling_selection",
            "bowler_id": "14f96089",
            "batter_ids": ["ba607b88"],
            "allocated_overs": 3.0,
            "simulation": {
                "canonical_format": "ODI",
                "gender": "male",
                "innings_number": 2,
                "current_score": 150,
                "overs_completed": 26.0,
                "wickets_lost": 2,
                "target_runs": 285,
                "batting_team_id": "male_intl_india",
                "bowling_team_id": "male_intl_australia",
            },
        },
    )
    assert r_bowl.status_code == 200
    db = r_bowl.json()["data"]
    assert db["is_heuristic_proxy"] is True
    assert db["uses_native_player_ml"] is False
    assert db["tactical_proxy_result"]["is_heuristic_proxy"] is True
    assert db["statistical_evidence"]["lineup_matchup"]["total_balls_faced"] > 0
    assert "module_4_matchup_finder" in db["evidence_modules_used"]

    # 3. Batting Order Shift in Women's Hundred (Module 2 Cricket DNA + 5-ball overs)
    r_ord = client.post(
        f"{API_V1_PREFIX}/explainer/match-decision",
        json={
            "decision_type": "batting_order_shift",
            "promoted_batter_id": "52d1dbc8",
            "horizon_overs": 4.0,
            "simulation": {
                "canonical_format": "Hundred",
                "gender": "female",
                "innings_number": 1,
                "current_score": 68,
                "overs_completed": 11.2,
                "wickets_lost": 2,
            },
        },
    )
    assert r_ord.status_code == 200
    do = r_ord.json()["data"]
    assert do["is_heuristic_proxy"] is True
    assert do["uses_native_player_ml"] is False
    assert do["balls_per_over"] == 5
    assert do["statistical_evidence"]["promoted_batter_dna"]["balls_faced"] == 570
    assert "module_2_cricket_dna" in do["evidence_modules_used"]

    # Missing bowler_id -> 400 MISSING_DECISION_CONTEXT
    r_missing = client.post(
        f"{API_V1_PREFIX}/explainer/match-decision",
        json={
            "decision_type": "bowling_selection",
            "simulation": {
                "canonical_format": "T20",
                "gender": "male",
                "innings_number": 1,
                "current_score": 45,
                "overs_completed": 6.0,
                "wickets_lost": 1,
                "batting_team_id": "mi",
            },
        },
    )
    assert r_missing.status_code == 400
    assert r_missing.json()["error"]["code"] == "MISSING_DECISION_CONTEXT"


def test_h3_historical_review_zero_leakage_universal_and_errors(
    h3_client: tuple[TestClient, Path],
) -> None:
    client, _ = h3_client

    # Representative universal match review cases (with counterfactual checks + zero-leakage assertions)
    cases = [
        ("995469", None, 10.0, {"additional_runs": 12, "wickets_lost_delta": -1}, "T20I", 6),
        ("962023", None, None, None, "T20I", 6),
        ("1521230", None, 5.0, None, "Hundred", 5),
        ("979845", None, None, None, "List-A", 6),
        ("wi_212064", None, None, None, "List-A", 6),
        ("955069", None, None, None, "T20", 6),
        ("995455", 3, None, None, "Test", 6),
        ("997991", 1, None, None, "First-Class", 6),
    ]
    for mid, inn, ov_cp, alt_scen, exp_fmt, exp_bpo in cases:
        payload: dict = {"match_id": mid}
        if inn is not None:
            payload["innings_number"] = inn
        if ov_cp is not None:
            payload["overs_checkpoint"] = ov_cp
        if alt_scen is not None:
            payload["alternative_scenario"] = alt_scen

        r = client.post(f"{API_V1_PREFIX}/explainer/historical-review", json=payload)
        assert r.status_code == 200, f"Failed for match_id={mid}: {r.text}"
        d = r.json()["data"]
        assert d["canonical_format"] == exp_fmt
        assert d["balls_per_over"] == exp_bpo
        assert d["proves_causation"] is False
        assert d["causal_guard"]["strict_no_future_leakage"] is True
        assert d["causal_guard"]["excluded_match_id"] == mid
        assert d["causal_guard"]["observed_outcome_excluded_from_model_inputs"] is True
        assert (
            d["checkpoint_state"]["checkpoint_balls"]
            < d["checkpoint_state"]["total_innings_legal_balls"]
        )
        assert "strictly excluded" in d["observed_match_outcome"]["note"].lower()
        assert "never proves" in d["counterfactual_disclaimer"].lower()
        if alt_scen is not None:
            assert d["simulation_result"]["scenario_comparison"] is not None
            assert len(d["attribution_result"]["counterfactual_explanations"]) >= 1

    # Not found -> 404 MATCH_NOT_FOUND
    r_404 = client.post(
        f"{API_V1_PREFIX}/explainer/historical-review",
        json={"match_id": "unknown_match_id_xyz"},
    )
    assert r_404.status_code == 404
    assert r_404.json()["error"]["code"] == "MATCH_NOT_FOUND"

    # Women's Test -> 400 UNSUPPORTED_MODEL_COHORT
    r_wt = client.post(
        f"{API_V1_PREFIX}/explainer/historical-review",
        json={"match_id": "798375"},
    )
    assert r_wt.status_code == 400
    assert r_wt.json()["error"]["code"] == "UNSUPPORTED_MODEL_COHORT"
