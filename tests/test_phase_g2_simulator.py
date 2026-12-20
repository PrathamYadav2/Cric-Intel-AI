"""Phase G.2 Unit, Contract, Causal-Leakage, and Endpoint Tests for Expanded What-If Simulator."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.api.schemas import AppHTTPException
from src.ml.universal_splits import UniversalSplitConfig, assign_universal_chronological_splits
from src.services import sqlite_store
from src.services.simulator import (
    WhatIfScenarioOverrides,
    WhatIfSimulationRequest,
    _legal_balls_to_overs,
    _overs_to_legal_balls,
    apply_ball_delta,
    compute_causal_runtime_priors,
    resolve_competition_tier,
    run_what_if_simulation,
)


@pytest.fixture()
def g2_client(tmp_path: Path) -> TestClient:
    temp_db = tmp_path / "test_phase_g2_sim.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app)


def test_ball_arithmetic_six_and_five_ball_boundaries():
    """Verify exact cricket ball math: 10.3+0.3==11.0 (6-ball), 10.4+0.1==11.0 (5-ball), negatives & limits."""
    # Six-ball T20: 10.3 (63) + 0.3 (3) = 66 balls = 11.0 overs
    b6 = _overs_to_legal_balls(10.3, 6)
    assert b6 == 63
    n6 = apply_ball_delta(b6, 0.3, None, 6, 120)
    assert n6 == 66
    assert _legal_balls_to_overs(n6, 6) == 11.0

    # Negative rollover: 10.0 (60) - 0.2 (-2) = 58 balls = 9.4 overs
    n6_neg = apply_ball_delta(60, -0.2, None, 6, 120)
    assert n6_neg == 58
    assert _legal_balls_to_overs(n6_neg, 6) == 9.4

    # Five-ball Hundred: 10.4 (54) + 0.1 (1) = 55 balls = 11.0 overs
    b5 = _overs_to_legal_balls(10.4, 5)
    assert b5 == 54
    n5 = apply_ball_delta(b5, 0.1, None, 5, 100)
    assert n5 == 55
    assert _legal_balls_to_overs(n5, 5) == 11.0

    # Zero & upper bound enforcement
    assert apply_ball_delta(0, 0.0, 0, 5, 100) == 0
    assert apply_ball_delta(98, 0.0, 1, 5, 100) == 99
    with pytest.raises(AppHTTPException) as exc_hi:
        apply_ball_delta(98, 0.0, 2, 5, 100)
    assert exc_hi.value.code == "INVALID_SCENARIO_OVERS"

    with pytest.raises(AppHTTPException) as exc_lo:
        apply_ball_delta(1, 0.0, -2, 6, 120)
    assert exc_lo.value.code == "INVALID_SCENARIO_OVERS"

    # End-to-end Hundred balls_completed_override (0..99 valid, 100 invalid) & 10.3 + 0.3 via API
    res_t20 = run_what_if_simulation(
        WhatIfSimulationRequest(
            canonical_format="T20I",
            gender="male",
            innings_number=1,
            current_score=82,
            overs_completed=10.3,
            wickets_lost=2,
            scenario=WhatIfScenarioOverrides(overs_delta=0.3, additional_runs=6),
        )
    )
    assert res_t20.scenario_comparison is not None
    assert res_t20.scenario_comparison.scenario_prediction.diagnostics["balls_completed"] == 66

    res_hun = run_what_if_simulation(
        WhatIfSimulationRequest(
            canonical_format="Hundred",
            gender="female",
            innings_number=2,
            current_score=65,
            overs_completed=10.4,
            balls_completed_override=54,
            wickets_lost=2,
            target_runs=135,
            scenario=WhatIfScenarioOverrides(overs_delta=0.1, additional_runs=4),
        )
    )
    assert res_hun.balls_per_over == 5
    assert res_hun.scenario_comparison is not None
    assert res_hun.scenario_comparison.scenario_prediction.diagnostics["balls_completed"] == 55

    with pytest.raises(AppHTTPException) as exc_hun100:
        run_what_if_simulation(
            WhatIfSimulationRequest(
                canonical_format="Hundred",
                gender="male",
                innings_number=1,
                current_score=140,
                overs_completed=19.4,
                balls_completed_override=100,
                wickets_lost=5,
            )
        )
    assert exc_hun100.value.code == "INVALID_BALLS_COUNT"


def test_shortened_matches_and_competition_tier_inference():
    """Verify shortened scheduled_overs math and safe competition_tier inference across cohorts."""
    short_t20 = run_what_if_simulation(
        WhatIfSimulationRequest(
            canonical_format="T20",
            gender="male",
            innings_number=2,
            current_score=58,
            overs_completed=6.0,
            scheduled_overs=12.0,
            wickets_lost=2,
            target_runs=112,
        )
    )
    diag = short_t20.baseline_prediction.diagnostics
    assert diag["scheduled_max_balls"] == 72
    assert diag["balls_remaining"] == 36
    assert diag["required_run_rate"] == 9.0

    with pytest.raises(AppHTTPException) as exc_bad_sched:
        run_what_if_simulation(
            WhatIfSimulationRequest(
                canonical_format="T20",
                gender="male",
                innings_number=1,
                current_score=40,
                overs_completed=5.0,
                scheduled_overs=25.0,
                wickets_lost=1,
            )
        )
    assert exc_bad_sched.value.code == "INVALID_SCHEDULED_OVERS"

    # Competition tier metadata inference & fallback validation
    fb: list[str] = []
    assert resolve_competition_tier("Test", None, None, fb) == "international"
    assert resolve_competition_tier("ODI", None, None, fb) == "international"
    assert resolve_competition_tier("T20I", None, None, fb) == "international"
    assert resolve_competition_tier("T20", "Indian Premier League", None, fb) == "major_franchise"
    assert resolve_competition_tier("T20", "Big Bash League", None, fb) == "major_franchise"
    assert resolve_competition_tier("T20", "Women's Premier League", None, fb) == "major_franchise"
    assert resolve_competition_tier("Hundred", "The Hundred Men's Competition", None, fb) == "major_franchise"
    assert resolve_competition_tier("First-Class", "County Championship", None, fb) == "domestic"

    # Incompatible combinations rejected cleanly
    with pytest.raises(AppHTTPException) as exc_t20i:
        resolve_competition_tier("T20I", None, "major_franchise", fb)
    assert exc_t20i.value.code == "CONFLICTING_FORMAT_FILTERS"

    with pytest.raises(AppHTTPException) as exc_ipl:
        resolve_competition_tier("T20", "Indian Premier League", "international", fb)
    assert exc_ipl.value.code == "CONFLICTING_COMPETITION_FILTERS"


def test_causal_features_zero_future_leakage_and_fallback_notices():
    """Verify < reference_date causal H2H & recent-5 isolation plus honest wickets_last_5_overs fallback."""
    matches_clean = pd.DataFrame([
        {
            "match_id": "m1", "season": "2023", "match_date": "2023-05-01", "format_group": "T20",
            "canonical_format": "T20I", "gender": "male", "balls_per_over": 6, "overs_limit": 20,
            "venue_id": "v1", "is_international": True, "is_major_franchise": False, "toss_decision": "bat",
            "winner_team_id": "t_bat", "outcome_result": None, "outcome_method": None, "innings_count": 2,
        },
        {
            "match_id": "m2_future", "season": "2025", "match_date": "2025-06-01", "format_group": "T20",
            "canonical_format": "T20I", "gender": "male", "balls_per_over": 6, "overs_limit": 20,
            "venue_id": "v1", "is_international": True, "is_major_franchise": False, "toss_decision": "field",
            "winner_team_id": "t_bowl", "outcome_result": None, "outcome_method": None, "innings_count": 2,
        },
    ])
    innings_clean = pd.DataFrame([
        {"match_id": "m1", "innings_number": 1, "batting_team_id": "t_bat", "bowling_team_id": "t_bowl", "is_super_over": False, "is_declared": False, "powerplay_to": 6.0, "target_overs": None, "total_runs": 180, "legal_deliveries": 120, "total_wickets": 6},
        {"match_id": "m1", "innings_number": 2, "batting_team_id": "t_bowl", "bowling_team_id": "t_bat", "is_super_over": False, "is_declared": False, "powerplay_to": 6.0, "target_overs": 20.0, "total_runs": 150, "legal_deliveries": 120, "total_wickets": 8},
        {"match_id": "m2_future", "innings_number": 1, "batting_team_id": "t_bat", "bowling_team_id": "t_bowl", "is_super_over": False, "is_declared": False, "powerplay_to": 6.0, "target_overs": None, "total_runs": 110, "legal_deliveries": 120, "total_wickets": 10},
        {"match_id": "m2_future", "innings_number": 2, "batting_team_id": "t_bowl", "bowling_team_id": "t_bat", "is_super_over": False, "is_declared": False, "powerplay_to": 6.0, "target_overs": 20.0, "total_runs": 111, "legal_deliveries": 90, "total_wickets": 2},
    ])
    mt_clean = pd.DataFrame([
        {"match_id": "m1", "team_id": "t_bat", "is_match_winner": True},
        {"match_id": "m1", "team_id": "t_bowl", "is_match_winner": False},
        {"match_id": "m2_future", "team_id": "t_bat", "is_match_winner": False},
        {"match_id": "m2_future", "team_id": "t_bowl", "is_match_winner": True},
    ])

    # Mutated future archive where m2_future had an absurd 400-run chase & winner flipped
    matches_tampered = matches_clean.copy()
    matches_tampered.loc[matches_tampered["match_id"] == "m2_future", "winner_team_id"] = "t_bat"
    innings_tampered = innings_clean.copy()
    innings_tampered.loc[innings_tampered["match_id"] == "m2_future", "total_runs"] = 400

    cls_1 = assign_universal_chronological_splits("T20", "male", matches_clean, innings_clean, UniversalSplitConfig())
    cls_2 = assign_universal_chronological_splits("T20", "male", matches_tampered, innings_tampered, UniversalSplitConfig())

    fb1: list[str] = []; warn1: list[str] = []
    fb2: list[str] = []; warn2: list[str] = []

    with patch("src.services.simulator._load_cohort_causal_tables", return_value=(cls_1, innings_clean, mt_clean, matches_clean)):
        p1 = compute_causal_runtime_priors(
            format_group="T20", gender="male", batting_team_id="t_bat", bowling_team_id="t_bowl",
            venue_id="v1", is_test_fc=False, is_team1_batting=True, reference_date="2024-06-01",
            exclude_match_id=None, priors_cohort={}, fallbacks_out=fb1, warnings_out=warn1,
        )
    with patch("src.services.simulator._load_cohort_causal_tables", return_value=(cls_2, innings_tampered, mt_clean, matches_tampered)):
        p2 = compute_causal_runtime_priors(
            format_group="T20", gender="male", batting_team_id="t_bat", bowling_team_id="t_bowl",
            venue_id="v1", is_test_fc=False, is_team1_batting=True, reference_date="2024-06-01",
            exclude_match_id=None, priors_cohort={}, fallbacks_out=fb2, warnings_out=warn2,
        )

    assert p1 == p2
    assert round(p1["h2h_team_win_rate"], 4) == round((1.0 + 5.0 * 0.5) / 6.0, 4)
    assert round(p1["batting_team_recent5_win_rate"], 4) == round((1.0 + 3.0 * 0.5) / 4.0, 4)

    # Verify fallback notice when wickets_last_5_overs & teams omitted
    res_fb = run_what_if_simulation(
        WhatIfSimulationRequest(
            canonical_format="T20I",
            gender="male",
            innings_number=1,
            current_score=65,
            overs_completed=8.0,
            wickets_lost=2,
        )
    )
    assert any("wickets_last_5_overs" in f for f in res_fb.feature_fallbacks)
    assert any("h2h_team_win_rate" in f for f in res_fb.feature_fallbacks)


def test_compare_and_chase_grid_endpoints_and_limits(g2_client: TestClient):
    """Verify /simulations/compare (max 5 + unsupported surfacing) and /simulations/chase-grid (max 36)."""
    base_t20 = {
        "canonical_format": "T20I",
        "gender": "male",
        "innings_number": 2,
        "current_score": 95,
        "overs_completed": 11.3,
        "wickets_lost": 3,
        "target_runs": 175,
        "batting_team_id": "male_intl_india",
        "bowling_team_id": "male_intl_australia",
    }

    r_cmp = g2_client.post(
        f"{API_V1_PREFIX}/simulations/compare",
        json={
            "baseline": base_t20,
            "scenarios": [
                {"name": "Burst +18 in 0.3 ov", "overrides": {"additional_runs": 18, "overs_delta": 0.3}},
                {"name": "Double strike", "overrides": {"wickets_lost_delta": 2, "overs_delta": 1.0}},
                {"name": "All out (invalid)", "overrides": {"wickets_lost_delta": 7}},
            ],
        },
    )
    assert r_cmp.status_code == 200
    dcmp = r_cmp.json()["data"]
    assert dcmp["scenarios"][0]["status"] == "supported"
    assert dcmp["scenarios"][0]["batting_team_win_prob_delta"] > 0
    assert dcmp["scenarios"][1]["status"] == "supported"
    assert dcmp["scenarios"][2]["status"] == "unsupported"
    assert dcmp["scenarios"][2]["error_code"] == "INVALID_SCENARIO_WICKETS"

    # > 5 scenarios rejected with 400 SCENARIO_LIMIT_EXCEEDED
    r_too_many = g2_client.post(
        f"{API_V1_PREFIX}/simulations/compare",
        json={
            "baseline": base_t20,
            "scenarios": [{"name": f"s{i}", "overrides": {"additional_runs": i}} for i in range(6)],
        },
    )
    assert r_too_many.status_code == 400
    assert r_too_many.json()["error"]["code"] == "SCENARIO_LIMIT_EXCEEDED"

    # Chase Grid: Women's Hundred 5-ball sensitivity + 36-cell max enforcement
    r_grid = g2_client.post(
        f"{API_V1_PREFIX}/simulations/chase-grid",
        json={
            "baseline": {
                "canonical_format": "Hundred",
                "gender": "female",
                "innings_number": 2,
                "current_score": 60,
                "overs_completed": 10.0,
                "balls_completed_override": 50,
                "wickets_lost": 3,
                "target_runs": 135,
            }
        },
    )
    assert r_grid.status_code == 200
    dg = r_grid.json()["data"]
    assert dg["balls_per_over"] == 5
    assert dg["scheduled_max_balls"] == 100
    assert len(dg["cells"]) == 25
    assert all(c["is_estimate"] is True for c in dg["cells"])

    # 7 x 6 = 42 > 36 rejected with CHASE_GRID_LIMIT_EXCEEDED
    r_grid_over = g2_client.post(
        f"{API_V1_PREFIX}/simulations/chase-grid",
        json={
            "baseline": base_t20,
            "target_values": [150, 160, 170, 180, 190, 200, 210],
            "remaining_balls_values": [12, 24, 36, 48, 60, 72],
        },
    )
    assert r_grid_over.status_code == 400
    assert r_grid_over.json()["error"]["code"] == "CHASE_GRID_LIMIT_EXCEEDED"


def test_tactical_impact_heuristic_proxy_and_presets(g2_client: TestClient):
    """Verify tactical-impact strict proxy disclosure & zero-leakage historical match presets."""
    # 1. Bowling Strategy via Module 4 (A Zampa vs India T20I)
    r_bowl = g2_client.post(
        f"{API_V1_PREFIX}/simulations/tactical-impact",
        json={
            "baseline": {
                "canonical_format": "T20I",
                "gender": "male",
                "innings_number": 1,
                "current_score": 88,
                "overs_completed": 10.0,
                "wickets_lost": 2,
                "batting_team_id": "male_intl_india",
                "bowling_team_id": "male_intl_australia",
            },
            "mode": "bowling_strategy",
            "bowler_id": "14f96089",
            "batting_team_id": "male_intl_india",
            "allocated_overs": 3.0,
        },
    )
    assert r_bowl.status_code == 200
    db = r_bowl.json()["data"]
    assert db["is_heuristic_proxy"] is True
    assert db["uses_native_player_ml"] is False
    assert db["is_estimate"] is True
    assert db["supporting_evidence"]["source_module"] == "tactical_matchup_finder"
    assert db["supporting_evidence"]["sample_balls"] > 0
    gap_keys = {g["metric_key"] for g in db["unsupported_gaps"]}
    assert "native_player_ml_features" in gap_keys
    assert "pace_vs_spin_splits" in gap_keys
    assert "handedness_and_bowling_arm_splits" in gap_keys

    # 2. Batting Order via Cricket DNA (V Kohli T20I)
    r_bat = g2_client.post(
        f"{API_V1_PREFIX}/simulations/tactical-impact",
        json={
            "baseline": {
                "canonical_format": "T20I",
                "gender": "male",
                "innings_number": 1,
                "current_score": 45,
                "overs_completed": 5.0,
                "wickets_lost": 1,
            },
            "mode": "batting_order",
            "promoted_batter_id": "ba607b88",
            "horizon_overs": 4.0,
        },
    )
    assert r_bat.status_code == 200
    assert r_bat.json()["data"]["is_heuristic_proxy"] is True
    assert r_bat.json()["data"]["supporting_evidence"]["source_module"] == "cricket_dna"

    # 3. Real Historical Match Checkpoint Presets (T20I 995469, Women's Hundred 1521230, Men's Test 995455)
    p_t20i = g2_client.get(
        f"{API_V1_PREFIX}/simulations/presets/995469",
        params={"innings_number": 2, "overs_checkpoint": 10.0},
    )
    assert p_t20i.status_code == 200
    req_t20i = p_t20i.json()["data"]["simulation_request"]
    assert req_t20i["reference_date"] == "2016-09-09"
    assert req_t20i["exclude_match_id"] == "995469"
    assert req_t20i["overs_completed"] == 10.0
    assert g2_client.post(f"{API_V1_PREFIX}/simulations/what-if", json=req_t20i).status_code == 200

    p_hun = g2_client.get(f"{API_V1_PREFIX}/simulations/presets/1521230")
    assert p_hun.status_code == 200
    hun_data = p_hun.json()["data"]
    assert hun_data["balls_per_over"] == 5
    assert 0 <= hun_data["simulation_request"]["balls_completed_override"] <= 99
    assert g2_client.post(f"{API_V1_PREFIX}/simulations/what-if", json=hun_data["simulation_request"]).status_code == 200

    p_test = g2_client.get(
        f"{API_V1_PREFIX}/simulations/presets/995455",
        params={"innings_number": 3},
    )
    assert p_test.status_code == 200
    req_test = p_test.json()["data"]["simulation_request"]
    assert req_test["innings_number"] == 3
    assert req_test["prior_team1_runs"] > 0
    assert g2_client.post(f"{API_V1_PREFIX}/simulations/what-if", json=req_test).status_code == 200

    assert g2_client.get(f"{API_V1_PREFIX}/simulations/presets/nonexistent_mid_999").status_code == 404
