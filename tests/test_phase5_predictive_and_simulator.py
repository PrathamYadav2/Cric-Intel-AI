"""Comprehensive tests for Phase 5 multi-format splits, causal features, models, registry, and simulator."""

from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON
from src.ml.metrics import (
    binary_classification_metrics,
    multiclass_classification_metrics,
    regression_metrics,
)
from src.ml.models import (
    CalibratedLogisticClassifier,
    MultinomialSoftmaxClassifier,
    StandardizedRidgeRegressor,
)
from src.ml.registry import (
    get_model_run,
    list_model_runs,
    load_model_artifact,
    save_model_artifact,
)
from src.ml.universal_features import compute_universal_causal_priors
from src.ml.universal_splits import (
    UniversalSplitConfig,
    assign_universal_chronological_splits,
    classify_universal_modelling_matches,
)
from src.services import sqlite_store


@pytest.fixture()
def sim_client(tmp_path: Path) -> TestClient:
    """TestClient wired to a temporary SQLite DB while reading trained registry.json artifacts."""
    temp_db = tmp_path / "test_phase5_sim.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app)


def test_universal_splits_and_causal_leakage_isolation() -> None:
    """Verify chronological split ordering, Test draw preservation, and strict < match_date priors."""
    matches = pd.DataFrame([
        {
            "match_id": "m1", "season": "2023", "match_date": "2023-05-01", "format_group": "Test_FC",
            "canonical_format": "Test", "gender": "male", "balls_per_over": 6, "overs_limit": None,
            "venue_id": "v1", "is_international": True, "is_major_franchise": False, "toss_decision": "bat",
            "winner_team_id": None, "outcome_result": "draw", "outcome_method": None, "innings_count": 4,
        },
        {
            "match_id": "m2", "season": "2024", "match_date": "2024-05-01", "format_group": "Test_FC",
            "canonical_format": "Test", "gender": "male", "balls_per_over": 6, "overs_limit": None,
            "venue_id": "v1", "is_international": True, "is_major_franchise": False, "toss_decision": "bat",
            "winner_team_id": "t1", "outcome_result": None, "outcome_method": None, "innings_count": 4,
        },
        {
            "match_id": "m3", "season": "2024", "match_date": "2024-05-01", "format_group": "Test_FC",
            "canonical_format": "Test", "gender": "male", "balls_per_over": 6, "overs_limit": None,
            "venue_id": "v1", "is_international": True, "is_major_franchise": False, "toss_decision": "field",
            "winner_team_id": "t2", "outcome_result": None, "outcome_method": None, "innings_count": 3,
        },
        {
            "match_id": "m4", "season": "2025", "match_date": "2025-05-01", "format_group": "Test_FC",
            "canonical_format": "Test", "gender": "male", "balls_per_over": 6, "overs_limit": None,
            "venue_id": "v1", "is_international": True, "is_major_franchise": False, "toss_decision": "bat",
            "winner_team_id": "t1", "outcome_result": None, "outcome_method": None, "innings_count": 4,
        },
    ])
    innings = pd.DataFrame([
        {"match_id": "m1", "innings_number": 1, "batting_team_id": "t1", "bowling_team_id": "t2", "is_super_over": False, "is_declared": False, "powerplay_to": None, "target_overs": None, "total_runs": 400, "legal_deliveries": 600, "total_wickets": 10},
        {"match_id": "m2", "innings_number": 1, "batting_team_id": "t1", "bowling_team_id": "t2", "is_super_over": False, "is_declared": False, "powerplay_to": None, "target_overs": None, "total_runs": 350, "legal_deliveries": 540, "total_wickets": 10},
        {"match_id": "m3", "innings_number": 1, "batting_team_id": "t2", "bowling_team_id": "t1", "is_super_over": False, "is_declared": False, "powerplay_to": None, "target_overs": None, "total_runs": 280, "legal_deliveries": 480, "total_wickets": 10},
        {"match_id": "m4", "innings_number": 1, "batting_team_id": "t1", "bowling_team_id": "t2", "is_super_over": False, "is_declared": False, "powerplay_to": None, "target_overs": None, "total_runs": 500, "legal_deliveries": 660, "total_wickets": 10},
    ])
    mt = pd.DataFrame([
        {"match_id": "m1", "team_id": "t1", "is_match_winner": False},
        {"match_id": "m1", "team_id": "t2", "is_match_winner": False},
        {"match_id": "m2", "team_id": "t1", "is_match_winner": True},
        {"match_id": "m2", "team_id": "t2", "is_match_winner": False},
        {"match_id": "m3", "team_id": "t1", "is_match_winner": False},
        {"match_id": "m3", "team_id": "t2", "is_match_winner": True},
        {"match_id": "m4", "team_id": "t1", "is_match_winner": True},
        {"match_id": "m4", "team_id": "t2", "is_match_winner": False},
    ])

    splits_df = assign_universal_chronological_splits(
        format_group="Test_FC",
        gender="male",
        matches_df=matches,
        innings_df=innings,
        config=UniversalSplitConfig(),
    )
    assert splits_df.set_index("match_id")["split"].to_dict() == {
        "m1": "train", "m2": "val", "m3": "val", "m4": "test"
    }
    assert bool(splits_df.loc[splits_df["match_id"] == "m1", "is_clean_test_outcome"].iloc[0]) is True

    priors = compute_universal_causal_priors(splits_df, innings, mt)
    # Same-day doubleheader isolation: m2 and m3 on 2024-05-01 must see identical prior (only m1)
    p_m2 = priors[priors["match_id"] == "m2"].iloc[0]
    p_m3 = priors[priors["match_id"] == "m3"].iloc[0]
    assert p_m2["venue_prior_matches"] == 1
    assert p_m3["venue_prior_matches"] == 1
    assert p_m2["venue_hist_inn1_avg"] == p_m3["venue_hist_inn1_avg"]


def test_metrics_and_model_persistence_roundtrip(tmp_path: Path) -> None:
    """Verify regression, binary, 3-class metrics and JSON model artifact serialization."""
    rng = np.random.default_rng(42)
    X = pd.DataFrame({
        "f1": rng.normal(0, 1, 200),
        "f2": rng.normal(10, 3, 200),
    })
    y_reg = 50.0 + 4.0 * X["f1"].to_numpy() - 2.0 * X["f2"].to_numpy() + rng.normal(0, 1.0, 200)
    ridge = StandardizedRidgeRegressor.fit(X.iloc[:150], y_reg[:150], ("f1", "f2"), alpha=1.0)
    ridge.calibrate_intervals(X.iloc[150:], y_reg[150:])
    reg_m = regression_metrics(y_reg[150:], ridge.predict(X.iloc[150:]))
    assert reg_m["mae"] < 2.0 and reg_m["r2"] > 0.9

    art_path = save_model_artifact("unit_ridge", ridge, {"model_id": "unit_ridge"}, models_dir=tmp_path)
    loaded_ridge, meta = load_model_artifact(str(art_path), models_dir=tmp_path)
    assert meta["model_id"] == "unit_ridge"
    np.testing.assert_allclose(ridge.predict(X.iloc[150:]), loaded_ridge.predict(X.iloc[150:]))

    y_bin = (X["f1"].to_numpy() > 0).astype(int)
    clf = CalibratedLogisticClassifier.fit(X.iloc[:150], y_bin[:150], ("f1", "f2"), l2_reg=1.0)
    clf.fit_platt_calibration(X.iloc[150:], y_bin[150:])
    bin_m = binary_classification_metrics(y_bin[150:], clf.predict_proba(X.iloc[150:]))
    assert bin_m["roc_auc"] > 0.95 and bin_m["brier_score"] < 0.1

    y_mc = np.where(X["f1"].to_numpy() < -0.5, 0, np.where(X["f1"].to_numpy() > 0.5, 1, 2))
    mc = MultinomialSoftmaxClassifier.fit(X.iloc[:150], y_mc[:150], ("f1", "f2"), l2_reg=1.0)
    mc.fit_temperature_scaling(X.iloc[150:], y_mc[150:])
    mc_m = multiclass_classification_metrics(y_mc[150:], mc.predict_proba(X.iloc[150:]))
    assert mc_m["accuracy"] > 0.75


def test_real_trained_registry_models_and_baselines() -> None:
    """Verify all 14 approved models beat baselines on val/test and Women's Test is insufficient_data."""
    assert MODEL_REGISTRY_JSON.is_file()
    models = list_model_runs(registry_json_path=MODEL_REGISTRY_JSON)
    assert len(models) == 15

    approved = [m for m in models if m["status"] == "approved"]
    assert len(approved) == 14
    for m in approved:
        assert m["is_active"] is True
        val_m = m["evaluation_metrics"]["val"]
        test_m = m["evaluation_metrics"]["test"]
        b_val = m["baseline_metrics"]["val"]
        b_test = m["baseline_metrics"]["test"]
        if m["task_type"] == "score_inn1":
            assert val_m["mae"] < b_val["mae"]
            assert test_m["mae"] < b_test["mae"]
        else:
            assert val_m["brier_score"] < b_val["brier_score"]
            assert test_m["brier_score"] < b_test["brier_score"]
        art_file = DATA_MODELS_DIR / f"{m['model_id']}.json"
        assert art_file.is_file()

    w_test = get_model_run("test_fc_female_insufficient_v1", registry_json_path=MODEL_REGISTRY_JSON)
    assert w_test is not None
    assert w_test["status"] == "insufficient_data"
    assert w_test["is_active"] is False


def test_models_and_simulations_api_across_all_formats(sim_client: TestClient) -> None:
    """Verify /models and /simulations/what-if across T20, Hundred, ODI, Test, Women's, and errors."""
    r_list = sim_client.get(f"{API_V1_PREFIX}/models", params={"active_only": True})
    assert r_list.status_code == 200
    assert len(r_list.json()["data"]) == 14

    r_f = sim_client.get(f"{API_V1_PREFIX}/models", params={"format_group": "ODI_LA", "gender": "female"})
    assert r_f.status_code == 200
    assert len(r_f.json()["data"]) == 3

    r_det = sim_client.get(f"{API_V1_PREFIX}/models/t20_male_chase_win_v1")
    assert r_det.status_code == 200
    assert r_det.json()["data"]["status"] == "approved"

    assert sim_client.get(f"{API_V1_PREFIX}/models/nonexistent_model").status_code == 404

    # 1. Men's T20 / IPL 1st innings + What-If losing 2 extra wickets in powerplay
    r_t20_1 = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "T20",
            "gender": "male",
            "innings_number": 1,
            "current_score": 48,
            "overs_completed": 6.0,
            "wickets_lost": 1,
            "batting_team_id": "mi",
            "bowling_team_id": "csk",
            "scenario": {"wickets_lost_delta": 2},
        },
    )
    assert r_t20_1.status_code == 200
    d1 = r_t20_1.json()["data"]
    assert d1["is_estimate"] is True
    assert d1["baseline_prediction"]["projected_score_mean"] >= 48
    assert d1["scenario_comparison"]["projected_score_delta"] < 0
    assert d1["scenario_comparison"]["batting_team_win_prob_delta"] < 0

    # 2. Women's T20I 2nd-innings chase + target override
    r_wt20 = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "T20I",
            "gender": "female",
            "innings_number": 2,
            "current_score": 85,
            "overs_completed": 12.0,
            "wickets_lost": 3,
            "target_runs": 145,
            "competition_tier": "international",
            "scenario": {"target_runs_override": 170},
        },
    )
    assert r_wt20.status_code == 200
    assert r_wt20.json()["data"]["scenario_comparison"]["batting_team_win_prob_delta"] < 0

    # 3. Hundred (5-ball overs): 10.4 valid, 10.5 rejected
    r_hun = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "Hundred",
            "gender": "male",
            "innings_number": 2,
            "current_score": 70,
            "overs_completed": 10.4,
            "wickets_lost": 3,
            "target_runs": 140,
        },
    )
    assert r_hun.status_code == 200
    assert r_hun.json()["data"]["baseline_prediction"]["diagnostics"]["balls_per_over"] == 5
    assert r_hun.json()["data"]["baseline_prediction"]["diagnostics"]["balls_completed"] == 54

    r_hun_bad = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "Hundred",
            "gender": "male",
            "innings_number": 1,
            "current_score": 50,
            "overs_completed": 10.5,
            "wickets_lost": 2,
        },
    )
    assert r_hun_bad.status_code == 400
    assert r_hun_bad.json()["error"]["code"] == "INVALID_OVERS"

    # 4. Men's & Women's ODI
    r_odi = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "ODI",
            "gender": "male",
            "innings_number": 1,
            "current_score": 165,
            "overs_completed": 30.0,
            "wickets_lost": 3,
            "competition_tier": "international",
        },
    )
    assert r_odi.status_code == 200
    assert 220 <= r_odi.json()["data"]["baseline_prediction"]["projected_score_mean"] <= 400

    # 5. Men's Test multi-innings 3-way outcome (team1_win + team2_win + draw == 1.0)
    r_test = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "Test",
            "gender": "male",
            "innings_number": 3,
            "current_score": 180,
            "overs_completed": 55.0,
            "wickets_lost": 4,
            "is_team1_batting": True,
            "prior_team1_runs": 320,
            "prior_team2_runs": 290,
            "prior_match_overs": 185.0,
            "competition_tier": "international",
        },
    )
    assert r_test.status_code == 200
    tp = r_test.json()["data"]["baseline_prediction"]
    prob_sum = tp["team1_win_probability"] + tp["team2_win_probability"] + tp["draw_probability"]
    assert abs(prob_sum - 1.0) <= 0.002

    # 6. Women's Test rejected honestly with UNSUPPORTED_MODEL_COHORT
    r_wtest = sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={
            "canonical_format": "Test",
            "gender": "female",
            "innings_number": 1,
            "current_score": 100,
            "overs_completed": 35.0,
            "wickets_lost": 2,
        },
    )
    assert r_wtest.status_code == 400
    assert r_wtest.json()["error"]["code"] == "UNSUPPORTED_MODEL_COHORT"

    # 7. Invalid target_runs combinations
    assert sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={"canonical_format": "T20", "gender": "male", "innings_number": 2, "current_score": 50, "overs_completed": 6.0, "wickets_lost": 1},
    ).status_code == 400
    assert sim_client.post(
        f"{API_V1_PREFIX}/simulations/what-if",
        json={"canonical_format": "T20", "gender": "male", "innings_number": 1, "current_score": 50, "overs_completed": 6.0, "wickets_lost": 1, "target_runs": 150},
    ).status_code == 400
