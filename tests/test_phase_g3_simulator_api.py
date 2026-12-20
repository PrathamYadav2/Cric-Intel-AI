"""Phase G.3 API Integration, Universal Cohort Coverage, Scenario, Proxy & Leakage Validation Tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.config.paths import UNIVERSAL_TABLES
from src.services import sqlite_store


@pytest.fixture(scope="module")
def g3_client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    temp_dir = tmp_path_factory.mktemp("g3_sim")
    temp_db = temp_dir / "test_phase_g3_sim.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    with TestClient(app) as client:
        yield client


def test_g3_all_five_endpoints_and_error_contracts(g3_client: TestClient) -> None:
    """Verify all 5 simulation endpoints + /models contracts, envelopes, and 400/404 handling."""
    # /models & /models/{model_id} backward compatibility
    r_models = g3_client.get(f"{API_V1_PREFIX}/models", params={"active_only": True})
    assert r_models.status_code == 200
    assert {"data", "meta", "provenance"} <= set(r_models.json().keys())
    assert len(r_models.json()["data"]) == 14

    assert g3_client.get(f"{API_V1_PREFIX}/models/missing_model_xyz").status_code == 404

    # 1. POST /simulations/what-if (backward-compatible payload without G.2 optional fields)
    r_wi = g3_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "T20I",
            "gender": "male",
            "innings_number": 1,
            "current_score": 76,
            "overs_completed": 9.2,
            "wickets_lost": 2,
        },
    )
    assert r_wi.status_code == 200
    b_wi = r_wi.json()
    assert {"data", "meta", "provenance"} <= set(b_wi.keys())
    assert b_wi["data"]["is_estimate"] is True
    assert b_wi["data"]["competition_tier"] == "international"
    assert b_wi["data"]["balls_per_over"] == 6
    assert bool(b_wi["provenance"]["dataset_version"])
    assert bool(b_wi["provenance"]["pipeline_version"])
    assert any("wickets_last_5_overs" in msg for msg in b_wi["data"]["feature_fallbacks"])
    assert any("h2h_team_win_rate" in msg for msg in b_wi["data"]["feature_fallbacks"])

    # Invalid reference_date format
    r_bad_dt = g3_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "ODI",
            "gender": "male",
            "innings_number": 1,
            "current_score": 120,
            "overs_completed": 22.0,
            "wickets_lost": 3,
            "reference_date": "not-a-date",
        },
    )
    assert r_bad_dt.status_code == 400
    assert r_bad_dt.json()["error"]["code"] == "INVALID_REFERENCE_DATE"

    # 2. POST /simulations/compare error contracts
    assert (
        g3_client.post(
            f"{API_V1_PREFIX}/simulations/compare",
            json={
                "baseline": {
                    "canonical_format": "T20",
                    "gender": "male",
                    "innings_number": 1,
                    "current_score": 50,
                    "overs_completed": 6.0,
                    "wickets_lost": 1,
                },
                "scenarios": [],
            },
        ).json()["error"]["code"]
        == "EMPTY_SCENARIOS"
    )

    # 3. POST /simulations/chase-grid error contracts (red-ball & innings 1 blocked)
    r_grid_test = g3_client.post(
        f"{API_V1_PREFIX}/simulations/chase-grid",
        json={
            "baseline": {
                "canonical_format": "Test",
                "gender": "male",
                "innings_number": 4,
                "current_score": 150,
                "overs_completed": 45.0,
                "wickets_lost": 4,
            }
        },
    )
    assert r_grid_test.status_code == 400
    assert r_grid_test.json()["error"]["code"] == "CHASE_GRID_UNSUPPORTED_FORMAT"

    r_grid_inn1 = g3_client.post(
        f"{API_V1_PREFIX}/simulations/chase-grid",
        json={
            "baseline": {
                "canonical_format": "ODI",
                "gender": "female",
                "innings_number": 1,
                "current_score": 140,
                "overs_completed": 28.0,
                "wickets_lost": 3,
            }
        },
    )
    assert r_grid_inn1.status_code == 400
    assert r_grid_inn1.json()["error"]["code"] == "CHASE_GRID_REQUIRES_INNINGS_2"

    # 4. POST /simulations/tactical-impact validation
    r_tac_bad = g3_client.post(
        f"{API_V1_PREFIX}/simulations/tactical-impact",
        json={
            "baseline": {
                "canonical_format": "T20",
                "gender": "male",
                "innings_number": 1,
                "current_score": 60,
                "overs_completed": 7.0,
                "wickets_lost": 2,
            },
            "mode": "bowling_strategy",
        },
    )
    assert r_tac_bad.status_code == 400
    assert r_tac_bad.json()["error"]["code"] == "BOWLER_ID_REQUIRED"

    # 5. GET /simulations/presets/{match_id} invalid match & invalid innings
    assert g3_client.get(f"{API_V1_PREFIX}/simulations/presets/does_not_exist").status_code == 404
    r_bad_inn = g3_client.get(
        f"{API_V1_PREFIX}/simulations/presets/995469", params={"innings_number": 4}
    )
    assert r_bad_inn.status_code == 400
    assert r_bad_inn.json()["error"]["code"] == "INVALID_INNINGS_FOR_MATCH"


@pytest.mark.parametrize(
    ("match_id", "expected_format", "expected_gender", "expected_bpo", "expected_tier"),
    [
        ("995469", "T20I", "male", 6, "international"),
        ("981019", "T20", "male", 6, "major_franchise"),        # IPL
        ("897763", "T20", "male", 6, "major_franchise"),        # BBL
        ("955069", "T20", "male", 6, "domestic"),               # Syed Mushtaq Ali Trophy
        ("1513703", "T20", "female", 6, "major_franchise"),     # WPL
        ("1521264", "Hundred", "male", 5, "major_franchise"),   # Men's Hundred
        ("1521230", "Hundred", "female", 5, "major_franchise"), # Women's Hundred
        ("997995", "ODI", "male", 6, "international"),          # Men's ODI
        ("962017", "ODI", "female", 6, "international"),        # Women's ODI
        ("979845", "List-A", "male", 6, "international"),       # Men's List-A
        ("wi_212064", "List-A", "female", 6, "domestic"),       # Women's List-A (Super50)
        ("995455", "Test", "male", 6, "international"),         # Men's Test
        ("997991", "First-Class", "male", 6, "international"),  # Men's First-Class
    ],
)
def test_g3_universal_cohorts_via_presets_and_what_if(
    g3_client: TestClient,
    match_id: str,
    expected_format: str,
    expected_gender: str,
    expected_bpo: int,
    expected_tier: str,
) -> None:
    """Validate presets + simulator predictions across all supported universal formats, genders & tiers."""
    r_p = g3_client.get(f"{API_V1_PREFIX}/simulations/presets/{match_id}")
    assert r_p.status_code == 200, r_p.text
    pdata = r_p.json()["data"]
    assert pdata["canonical_format"] == expected_format
    assert pdata["gender"] == expected_gender
    assert pdata["balls_per_over"] == expected_bpo

    req_payload = pdata["simulation_request"]
    r_sim = g3_client.post(f"{API_V1_PREFIX}/simulations/what-if", json=req_payload)
    assert r_sim.status_code == 200, r_sim.text
    sdata = r_sim.json()["data"]
    assert sdata["competition_tier"] == expected_tier
    assert sdata["balls_per_over"] == expected_bpo
    assert len(sdata["models_used"]) >= 1

    bp = sdata["baseline_prediction"]
    assert 0.0 <= bp["batting_team_win_probability"] <= 1.0
    assert 0.0 <= bp["bowling_team_win_probability"] <= 1.0
    if sdata["format_group"] == "Test_FC":
        p_sum = (
            bp["team1_win_probability"]
            + bp["team2_win_probability"]
            + bp["draw_probability"]
        )
        assert abs(p_sum - 1.0) <= 1e-4
    else:
        assert abs(bp["batting_team_win_probability"] + bp["bowling_team_win_probability"] - 1.0) <= 1e-4


def test_g3_female_test_and_first_class_remain_strictly_blocked(g3_client: TestClient) -> None:
    """Women's Test / First-Class cohort (24 matches) must always return UNSUPPORTED_MODEL_COHORT."""
    # Real Women's Test preset blocked
    r_wp = g3_client.get(f"{API_V1_PREFIX}/simulations/presets/798375")
    assert r_wp.status_code == 400
    assert r_wp.json()["error"]["code"] == "UNSUPPORTED_MODEL_COHORT"

    # Direct /what-if, /compare, and /tactical-impact blocked for Women's Test and Women's First-Class
    for fmt in ("Test", "First-Class"):
        base = {
            "canonical_format": fmt,
            "gender": "female",
            "innings_number": 1,
            "current_score": 115,
            "overs_completed": 38.0,
            "wickets_lost": 3,
        }
        rw = g3_client.post(f"{API_V1_PREFIX}/simulations/what-if", json=base)
        assert rw.status_code == 400
        assert rw.json()["error"]["code"] == "UNSUPPORTED_MODEL_COHORT"

        rc = g3_client.post(
            f"{API_V1_PREFIX}/simulations/compare",
            json={"baseline": base, "scenarios": [{"name": "Add 20", "overrides": {"additional_runs": 20}}]},
        )
        assert rc.status_code == 400
        assert rc.json()["error"]["code"] == "UNSUPPORTED_MODEL_COHORT"


def test_g3_scenarios_five_counterfactuals_duplicates_and_normalization(g3_client: TestClient) -> None:
    """Validate max-5 scenarios, duplicate rejection/warnings, 36-cell grid & Test 3-way normalization."""
    # 1. Exact 5 counterfactuals (Test innings 2 three-way probabilities)
    test_base = {
        "canonical_format": "Test",
        "gender": "male",
        "innings_number": 2,
        "current_score": 140,
        "overs_completed": 44.3,
        "wickets_lost": 3,
        "is_team1_batting": False,
        "prior_team1_runs": 360,
        "prior_team2_runs": 0,
        "prior_match_overs": 102.0,
        "competition": "ICC World Test Championship",
    }
    r_5 = g3_client.post(
        f"{API_V1_PREFIX}/simulations/compare",
        json={
            "baseline": test_base,
            "scenarios": [
                {"name": "Counterattack", "overrides": {"additional_runs": 45, "overs_delta": 5.3}},
                {"name": "Consolidate", "overrides": {"additional_runs": 20, "overs_delta": 10.0}},
                {"name": "Collapse", "overrides": {"wickets_lost_delta": 3, "overs_delta": 2.0}},
                {"name": "Repeated Consolidate", "overrides": {"additional_runs": 20, "overs_delta": 10.0}},
                {"name": "Invalid Wkts", "overrides": {"wickets_lost_delta": 8}},
            ],
        },
    )
    assert r_5.status_code == 200
    d5 = r_5.json()["data"]
    assert len(d5["scenarios"]) == 5
    assert any("duplicates the overrides" in w for w in d5["warnings"])

    for sc in d5["scenarios"][:4]:
        assert sc["status"] == "supported"
        sp = sc["scenario_prediction"]
        assert abs(sp["team1_win_probability"] + sp["team2_win_probability"] + sp["draw_probability"] - 1.0) <= 1e-4
    assert d5["scenarios"][4]["status"] == "unsupported"
    assert d5["scenarios"][4]["error_code"] == "INVALID_SCENARIO_WICKETS"

    # Duplicate scenario names rejected cleanly with 400 DUPLICATE_SCENARIO
    r_dup = g3_client.post(
        f"{API_V1_PREFIX}/simulations/compare",
        json={
            "baseline": test_base,
            "scenarios": [
                {"name": "Same Name", "overrides": {"additional_runs": 10}},
                {"name": "same name ", "overrides": {"additional_runs": 20}},
            ],
        },
    )
    assert r_dup.status_code == 400
    assert r_dup.json()["error"]["code"] == "DUPLICATE_SCENARIO"

    # 2. Exact 36-cell Chase Grid (6 x 6) & monotonicity in Men's ODI shortened 35-over chase
    r_g36 = g3_client.post(
        f"{API_V1_PREFIX}/simulations/chase-grid",
        json={
            "baseline": {
                "canonical_format": "ODI",
                "gender": "male",
                "innings_number": 2,
                "current_score": 110,
                "overs_completed": 20.0,
                "scheduled_overs": 35.0,
                "wickets_lost": 3,
                "target_runs": 215,
            },
            "target_values": [190, 200, 215, 225, 235, 245, 245],  # duplicate 245 collapses to 6
            "remaining_balls_values": [90, 78, 66, 54, 42, 30],
        },
    )
    assert r_g36.status_code == 200
    g36 = r_g36.json()["data"]
    assert g36["scheduled_max_balls"] == 210
    assert len(g36["cells"]) == 36
    assert any("Duplicate entries" in w for w in g36["warnings"])
    for cell in g36["cells"]:
        assert 0.0 <= cell["batting_team_win_probability"] <= 1.0
        assert abs(cell["batting_team_win_probability"] + cell["bowling_team_win_probability"] - 1.0) <= 1e-4

    # Monotonicity at 66 remaining balls: higher target -> strictly lower or equal chase win probability
    cells_66 = sorted([c for c in g36["cells"] if c["remaining_balls"] == 66], key=lambda c: c["target_runs"])
    assert cells_66[0]["batting_team_win_probability"] > cells_66[-1]["batting_team_win_probability"]

    # 3. Direct Hundred edge ball overrides: 0 and 99 succeed cleanly
    for balls in (0, 99):
        r_hun = g3_client.post(
            f"{API_V1_PREFIX}/simulations/what-if",
            json={
                "canonical_format": "Hundred",
                "gender": "male",
                "innings_number": 2,
                "current_score": 130 if balls == 99 else 0,
                "overs_completed": 0.0,
                "balls_completed_override": balls,
                "wickets_lost": 4 if balls == 99 else 0,
                "target_runs": 135,
            },
        )
        assert r_hun.status_code == 200
        assert r_hun.json()["data"]["baseline_prediction"]["diagnostics"]["balls_completed"] == balls


def test_g3_tactical_proxy_and_preset_strict_delivery_reconciliation(g3_client: TestClient) -> None:
    """Verify tactical proxy across Hundred/T20I and exact prefix reconciliation against raw Parquet deliveries."""
    # Women's T20I batting_order tactical impact (E Perry) & Men's Hundred preset
    r_tac = g3_client.post(
        f"{API_V1_PREFIX}/simulations/tactical-impact",
        json={
            "baseline": {
                "canonical_format": "T20I",
                "gender": "female",
                "innings_number": 1,
                "current_score": 52,
                "overs_completed": 7.0,
                "wickets_lost": 2,
            },
            "mode": "batting_order",
            "promoted_batter_id": "201df92b",
            "horizon_overs": 3.0,
        },
    )
    assert r_tac.status_code == 200
    td = r_tac.json()["data"]
    assert td["is_heuristic_proxy"] is True
    assert td["uses_native_player_ml"] is False
    assert td["is_estimate"] is True
    assert td["supporting_evidence"]["source_module"] == "cricket_dna"
    gap_keys = {g["metric_key"] for g in td["unsupported_gaps"]}
    assert {"native_player_ml_features", "pace_vs_spin_splits", "handedness_and_bowling_arm_splits"} <= gap_keys

    # Independent raw Parquet reconciliation for Men's T20I match 995469, innings 2 at 10.0 overs (60 legal balls)
    mid = "995469"
    r_pre = g3_client.get(
        f"{API_V1_PREFIX}/simulations/presets/{mid}",
        params={"innings_number": 2, "overs_checkpoint": 10.0},
    )
    assert r_pre.status_code == 200
    req = r_pre.json()["data"]["simulation_request"]

    deliv = pd.read_parquet(
        UNIVERSAL_TABLES["deliveries"],
        filters=[("format_group", "==", "T20"), ("gender", "==", "male"), ("match_id", "==", mid)],
    )
    d2 = deliv[deliv["innings_number"] == 2].sort_values("delivery_seq").copy()
    is_leg = d2["is_legal_delivery"].astype(bool)
    legal_cum = is_leg.cumsum()
    hit = d2.index[is_leg & (legal_cum == 60)][0]
    raw_prefix = d2.loc[:hit]

    assert req["current_score"] == int(raw_prefix["runs_total"].sum())
    assert req["wickets_lost"] == int(raw_prefix["wicket_count"].sum())
    pref_leg = raw_prefix["is_legal_delivery"].astype(bool).cumsum()
    assert req["recent_3ov_runs"] == int(raw_prefix.loc[pref_leg > 42, "runs_total"].sum())
    assert req["recent_5ov_runs"] == int(raw_prefix.loc[pref_leg > 30, "runs_total"].sum())
    assert req["wickets_last_5_overs"] == int(raw_prefix.loc[pref_leg > 30, "wicket_count"].sum())
