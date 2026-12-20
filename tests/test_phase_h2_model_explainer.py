"""Phase H.2 Unit & Mathematical Reconstruction Tests for Closed-Form Model Explainer."""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
import pandas as pd
import pytest

from src.analytics.model_explainer import (
    FEATURE_CATALOG_META,
    explain_counterfactual_difference,
    explain_model_prediction,
    explain_simulation_state,
)
from src.api.schemas import AppHTTPException
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON
from src.ml.models import _sigmoid, _softmax
from src.ml.registry import load_model_artifact
from src.services.simulator import WhatIfScenarioOverrides, WhatIfSimulationRequest, run_what_if_simulation


def _synthetic_feature_vector(feature_names: tuple[str, ...], means: np.ndarray, stds: np.ndarray, offset: float = 0.45) -> dict[str, float]:
    """Build deterministic non-trivial feature dictionary shifted smoothly from training means."""
    row: dict[str, float] = {}
    for i, fname in enumerate(feature_names):
        sign = 1.0 if i % 2 == 0 else -0.7
        row[fname] = float(means[i] + sign * offset * max(stds[i], 1.0))
    return row


def test_h2_exact_reconstruction_across_all_14_active_models() -> None:
    """Verify closed-form attributions reconstruct exact raw & probability predictions for all 14 models."""
    reg = json.loads(MODEL_REGISTRY_JSON.read_text(encoding="utf-8"))["models"]
    active = [m for m in reg.values() if m.get("is_active")]
    assert len(active) == 14

    verified_families: set[str] = set()
    for meta in active:
        model_id = meta["model_id"]
        model_obj, art_meta = load_model_artifact(meta["artifact_path"], models_dir=DATA_MODELS_DIR)
        assert tuple(model_obj.feature_names) == tuple(art_meta["feature_list"])
        for f in model_obj.feature_names:
            assert f in FEATURE_CATALOG_META, f"Missing FEATURE_CATALOG_META entry for {f}"

        row_base = _synthetic_feature_vector(model_obj.feature_names, model_obj.means, model_obj.stds, offset=0.4)
        row_cf = _synthetic_feature_vector(model_obj.feature_names, model_obj.means, model_obj.stds, offset=-0.35)

        res = explain_model_prediction(model_obj, meta, row_base)
        verified_families.add(res.model_class)

        assert res.methodology == "exact_linear_additive"
        assert res.uses_external_shap_or_lime is False
        assert res.proves_causation is False
        assert res.is_estimate is True
        assert "not causal proof" in res.association_disclaimer.lower()
        assert res.model_id == model_id
        assert len(res.attributions) == len(model_obj.feature_names)

        # Verify mathematical reconstruction tolerance
        assert res.reconstruction_abs_error < 1e-8
        sum_attr = res.baseline_reference_value + sum(a.contribution for a in res.attributions)
        assert abs(sum_attr - res.predicted_raw_value) < 1e-4

        df1 = pd.DataFrame([row_base])[list(model_obj.feature_names)]
        if res.model_class == "StandardizedRidgeRegressor":
            assert res.contribution_unit == "runs"
            assert all(a.probability_effect_approx is None for a in res.attributions)
            raw_pred = float(model_obj.predict(df1)[0])
            assert abs(res.predicted_raw_value - raw_pred) < 1e-5
        elif res.model_class == "CalibratedLogisticClassifier":
            assert res.contribution_unit == "log_odds"
            assert res.probability_reconstruction_abs_error is not None
            assert res.probability_reconstruction_abs_error < 1e-8
            prob = float(model_obj.predict_proba(df1)[0])
            assert abs((res.predicted_probability or 0.0) - prob) < 1e-5
            # Sum of separated probability shares equals (p(x) - p(mean))
            p_base = res.baseline_reference_probability or 0.0
            sum_pshare = sum(a.probability_effect_approx or 0.0 for a in res.attributions)
            assert abs(sum_pshare - (prob - p_base)) < 1e-4
        else:
            assert res.contribution_unit == "scaled_logit"
            assert res.probability_reconstruction_abs_error is not None
            assert res.probability_reconstruction_abs_error < 1e-8
            probs = model_obj.predict_proba(df1)[0]
            assert abs((res.predicted_probability or 0.0) - float(probs[0])) < 1e-5
            assert res.predicted_class_probabilities is not None
            assert abs(sum(res.predicted_class_probabilities.values()) - 1.0) < 1e-5

        # Counterfactual diff reconstruction across every single model
        cf_diff = explain_counterfactual_difference(model_obj, meta, row_base, row_cf)
        assert cf_diff.delta_reconstruction_abs_error < 1e-5
        sum_dc = sum(d.delta_contribution for d in cf_diff.feature_deltas)
        assert abs(sum_dc - cf_diff.raw_delta) < 1e-4
        if cf_diff.probability_delta is not None:
            sum_dp = sum(d.probability_delta_share or 0.0 for d in cf_diff.feature_deltas)
            assert abs(sum_dp - cf_diff.probability_delta) < 1e-4

    assert verified_families == {
        "StandardizedRidgeRegressor",
        "CalibratedLogisticClassifier",
        "MultinomialSoftmaxClassifier",
    }


def test_h2_softmax_all_three_classes_and_simulation_integration() -> None:
    """Verify Test/FC 3-class explanations across team1_win, team2_win, draw & end-to-end simulation states."""
    reg = json.loads(MODEL_REGISTRY_JSON.read_text(encoding="utf-8"))["models"]
    meta_test = reg["test_fc_male_outcome_3class_v1"]
    m_test, _ = load_model_artifact(meta_test["artifact_path"], models_dir=DATA_MODELS_DIR)
    row = _synthetic_feature_vector(m_test.feature_names, m_test.means, m_test.stds, offset=0.5)

    probs_sum = 0.0
    for cls_name in ("team1_win", "team2_win", "draw"):
        exp = explain_model_prediction(m_test, meta_test, row, target_class=cls_name)
        assert exp.target_class == cls_name
        assert exp.contribution_unit == "scaled_logit"
        assert exp.reconstruction_abs_error < 1e-8
        probs_sum += exp.predicted_probability or 0.0
    assert abs(probs_sum - 1.0) < 1e-4

    # Invalid target class rejected loudly
    with pytest.raises(AppHTTPException) as exc_cls:
        explain_model_prediction(m_test, meta_test, row, target_class="super_over")
    assert exc_cls.value.code == "INVALID_TARGET_CLASS"

    # End-to-end simulation explanation across limited-overs Inn 1, Inn 2 (Hundred), and Test Inn 3
    for req in [
        WhatIfSimulationRequest(
            canonical_format="T20",
            gender="male",
            innings_number=1,
            current_score=84,
            overs_completed=10.2,
            wickets_lost=2,
            scenario=WhatIfScenarioOverrides(wickets_lost_delta=2, overs_delta=0.4, additional_runs=6),
        ),
        WhatIfSimulationRequest(
            canonical_format="Hundred",
            gender="female",
            innings_number=2,
            current_score=70,
            overs_completed=10.4,
            balls_completed_override=54,
            wickets_lost=3,
            target_runs=135,
            scenario=WhatIfScenarioOverrides(overs_delta=0.1, additional_runs=10),
        ),
        WhatIfSimulationRequest(
            canonical_format="Test",
            gender="male",
            innings_number=3,
            current_score=165,
            overs_completed=52.0,
            wickets_lost=4,
            is_team1_batting=True,
            prior_team1_runs=340,
            prior_team2_runs=295,
            prior_match_overs=180.0,
            scenario=WhatIfScenarioOverrides(additional_runs=35, wickets_lost_delta=1),
        ),
    ]:
        sim_out = run_what_if_simulation(req)
        exp_out = explain_simulation_state(req)
        assert exp_out.balls_per_over == sim_out.balls_per_over
        assert exp_out.proves_causation is False
        assert exp_out.uses_external_shap_or_lime is False
        assert len(exp_out.model_explanations) >= 1
        assert len(exp_out.counterfactual_explanations) == len(exp_out.model_explanations)
        assert any(g.metric_key == "pace_vs_spin_splits" for g in exp_out.unsupported_gaps)
        assert any(g.metric_key == "pitch_weather_conditions" for g in exp_out.unsupported_gaps)

        # Cross-check predicted value vs simulator output exactly
        if req.innings_number == 1 and req.canonical_format != "Test":
            score_exp = next(e for e in exp_out.model_explanations if e.task_type == "score_inn1")
            win_exp = next(e for e in exp_out.model_explanations if e.task_type == "win_prob_inn1")
            assert abs((req.current_score + score_exp.predicted_raw_value) - sim_out.baseline_prediction.projected_score_mean) <= 0.11
            assert abs((win_exp.predicted_probability or 0.0) - (sim_out.baseline_prediction.batting_team_win_probability or 0.0)) <= 1e-4
        elif req.canonical_format == "Hundred":
            chase_exp = exp_out.model_explanations[0]
            assert abs((chase_exp.predicted_probability or 0.0) - (sim_out.baseline_prediction.batting_team_win_probability or 0.0)) <= 1e-4


def test_h2_imputation_edge_cases_and_blocked_female_test_cohort() -> None:
    """Verify NaN median imputation tagging, inf/missing feature validation, and Test_FC female guard."""
    reg = json.loads(MODEL_REGISTRY_JSON.read_text(encoding="utf-8"))["models"]
    meta_t20 = reg["t20_male_chase_win_v1"]
    m_t20, _ = load_model_artifact(meta_t20["artifact_path"], models_dir=DATA_MODELS_DIR)

    row_nan = _synthetic_feature_vector(m_t20.feature_names, m_t20.means, m_t20.stds, offset=0.2)
    row_nan["wickets_last_5_overs"] = float("nan")
    res_nan = explain_model_prediction(m_t20, meta_t20, row_nan)
    assert "wickets_last_5_overs" in res_nan.imputed_features
    w5_attr = next(a for a in res_nan.attributions if a.feature_name == "wickets_last_5_overs")
    assert w5_attr.is_imputed is True
    assert w5_attr.input_value is None
    assert abs(w5_attr.effective_value - float(m_t20.medians[m_t20.feature_names.index("wickets_last_5_overs")])) < 1e-9
    assert res_nan.reconstruction_abs_error < 1e-8

    # Missing feature rejected cleanly
    row_missing = dict(row_nan)
    del row_missing["runs_remaining"]
    with pytest.raises(AppHTTPException) as exc_miss:
        explain_model_prediction(m_t20, meta_t20, row_missing)
    assert exc_miss.value.code == "MISSING_MODEL_FEATURES"

    # +/- inf feature rejected cleanly
    row_inf = dict(row_nan)
    row_inf["runs_remaining"] = float("inf")
    with pytest.raises(AppHTTPException) as exc_inf:
        explain_model_prediction(m_t20, meta_t20, row_inf)
    assert exc_inf.value.code == "INVALID_FEATURE_VALUE"

    # Unsupported Women's Test / First-Class blocked cleanly
    for fmt in ("Test", "First-Class"):
        with pytest.raises(AppHTTPException) as exc_blk:
            explain_simulation_state(
                WhatIfSimulationRequest(
                    canonical_format=fmt,  # type: ignore[arg-type]
                    gender="female",
                    innings_number=1,
                    current_score=105,
                    overs_completed=36.0,
                    wickets_lost=3,
                )
            )
        assert exc_blk.value.code == "UNSUPPORTED_MODEL_COHORT"
