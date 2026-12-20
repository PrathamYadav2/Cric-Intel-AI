"""Exact closed-form feature attribution and counterfactual explainer for Phase 5 predictive models.

Supports all three approved pure-NumPy model families in `src/ml/models.py`:
- StandardizedRidgeRegressor (attributions in predicted runs)
- CalibratedLogisticClassifier (attributions in calibrated log-odds + separated probability summary)
- MultinomialSoftmaxClassifier (attributions in class-specific scaled logits + separated probability summary)

Note: Uses exact closed-form additive decomposition along each model's stored `feature_names`
and preprocessing statistics (`medians`, `means`, `stds`). Zero external SHAP/LIME approximations
are used, and attributions represent predictive model associations rather than causal proof.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Mapping, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.exploitation_rules import UnsupportedGapEntry
from src.analytics.matchup_finder import UNSUPPORTED_MATCHUP_NOTICES
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON
from src.ml.models import (
    CalibratedLogisticClassifier,
    MultinomialSoftmaxClassifier,
    StandardizedRidgeRegressor,
    _sigmoid,
    _softmax,
)
from src.services.simulator import (
    _build_feature_row,
    _load_priors_snapshot,
    _resolve_active_model,
    build_counterfactual_request,
    compute_causal_runtime_priors,
    describe_scenario_overrides,
    resolve_balls_completed,
    resolve_competition_tier,
    validate_base_simulation_request,
)
from src.services.simulator import WhatIfScenarioOverrides, WhatIfSimulationRequest
from src.services.sqlite_store import DEFAULT_DB_PATH

ASSOCIATION_DISCLAIMER = (
    "Feature attributions measure exact mathematical contributions within the fitted statistical model "
    "based on historical Cricsheet match states and causal priors; they indicate predictive association, "
    "not causal proof."
)

ContributionUnit = Literal["runs", "log_odds", "scaled_logit"]

# Explicit human-readable domain metadata for all 40 trained Phase 5 model features.
FEATURE_CATALOG_META: dict[str, tuple[str, str]] = {
    "current_runs": ("Current Runs Scored", "Match State"),
    "balls_completed": ("Legal Balls Completed", "Match State"),
    "balls_remaining": ("Legal Balls Remaining", "Match State"),
    "progress_frac": ("Innings Progress Fraction", "Match State"),
    "wickets_lost": ("Wickets Lost", "Wickets & Resources"),
    "wickets_in_hand": ("Wickets in Hand", "Wickets & Resources"),
    "wickets_last_5_overs": ("Wickets Lost (Last 5 Overs)", "Wickets & Resources"),
    "current_run_rate": ("Current Run Rate", "Tempo & Pressure"),
    "recent_3ov_run_rate": ("Last 3-Over Run Rate", "Tempo & Pressure"),
    "recent_5ov_run_rate": ("Last 5-Over Run Rate", "Tempo & Pressure"),
    "projected_score_delta_vs_par": ("Par-Adjusted Run Trajectory", "Tempo & Pressure"),
    "target_runs": ("Chase Target Runs", "Chase Pressure"),
    "runs_remaining": ("Runs Remaining for Target", "Chase Pressure"),
    "required_run_rate": ("Required Run Rate", "Chase Pressure"),
    "run_rate_diff": ("Current vs Required Run Rate", "Chase Pressure"),
    "rr_pressure_x_wickets": ("Run-Rate Pressure per Wicket", "Chase Pressure"),
    "venue_hist_inn1_avg": ("Venue Causal 1st-Innings Average", "Venue & Team Priors"),
    "venue_hist_chase_win_rate": ("Venue Causal Chase Win Rate", "Venue & Team Priors"),
    "venue_hist_draw_rate": ("Venue Causal Draw Rate", "Venue & Team Priors"),
    "batting_team_hist_rr": ("Batting Team Causal Run Rate", "Venue & Team Priors"),
    "bowling_team_hist_econ": ("Bowling Team Causal Economy", "Venue & Team Priors"),
    "batting_team_hist_win_rate": ("Batting Team Causal Win Rate", "Venue & Team Priors"),
    "bowling_team_hist_win_rate": ("Bowling Team Causal Win Rate", "Venue & Team Priors"),
    "batting_team_recent5_win_rate": ("Batting Team Recent-5 Win Rate", "Venue & Team Priors"),
    "bowling_team_recent5_win_rate": ("Bowling Team Recent-5 Win Rate", "Venue & Team Priors"),
    "h2h_team_win_rate": ("Head-to-Head Causal Win Rate", "Venue & Team Priors"),
    "h2h_team1_win_rate": ("Team 1 Head-to-Head Win Rate", "Venue & Team Priors"),
    "innings_number": ("Innings Number", "Multi-Innings Context"),
    "is_team1_batting": ("Team 1 Currently Batting Flag", "Multi-Innings Context"),
    "team1_lead": ("Team 1 Cumulative Lead / Deficit", "Multi-Innings Context"),
    "match_balls_elapsed": ("Total Match Legal Balls Elapsed", "Multi-Innings Context"),
    "team1_hist_win_rate": ("Team 1 Causal Win Rate", "Venue & Team Priors"),
    "team2_hist_win_rate": ("Team 2 Causal Win Rate", "Venue & Team Priors"),
    "team1_recent5_win_rate": ("Team 1 Recent-5 Win Rate", "Venue & Team Priors"),
    "team2_recent5_win_rate": ("Team 2 Recent-5 Win Rate", "Venue & Team Priors"),
    "toss_elected_field": ("Toss Winner Elected Field", "Format & Conditions"),
    "is_hundred": ("100-Ball (5-Ball Over) Indicator", "Format & Conditions"),
    "is_international": ("International Tier Indicator", "Format & Conditions"),
    "is_major_franchise": ("Major Franchise Tier Indicator", "Format & Conditions"),
    "is_modern_era": ("Modern Era (>=2018) Indicator", "Format & Conditions"),
}


class FeatureAttributionItem(BaseModel):
    """Exact single-feature attribution within a fitted Phase 5 model."""

    feature_name: str
    label: str
    category: str
    input_value: Optional[float]
    effective_value: float
    training_mean: float
    training_std: float
    standardized_z: float
    is_imputed: bool
    contribution: float
    contribution_unit: ContributionUnit
    direction: Literal["positive", "negative", "neutral"]
    probability_effect_approx: Optional[float] = None


class CounterfactualFeatureDiffItem(BaseModel):
    """Exact feature attribution delta between counterfactual and baseline states."""

    feature_name: str
    label: str
    category: str
    baseline_value: float
    counterfactual_value: float
    delta_value: float
    baseline_contribution: float
    counterfactual_contribution: float
    delta_contribution: float
    contribution_unit: ContributionUnit
    probability_delta_share: Optional[float] = None
    direction: Literal["positive", "negative", "neutral"]


class CategoryAttributionSummary(BaseModel):
    """Aggregated signed contribution grouped by domain feature category."""

    category: str
    net_contribution: float
    contribution_unit: ContributionUnit


class ModelExplanationResult(BaseModel):
    """Complete mathematical attribution breakdown for one Phase 5 model on one state."""

    model_id: str
    model_name: str
    model_version: str
    model_class: Literal[
        "StandardizedRidgeRegressor",
        "CalibratedLogisticClassifier",
        "MultinomialSoftmaxClassifier",
    ]
    task_type: str
    format_group: str
    gender: str
    target_class: Optional[str] = None
    methodology: Literal["exact_linear_additive"] = "exact_linear_additive"
    uses_external_shap_or_lime: Literal[False] = False
    proves_causation: Literal[False] = False
    is_estimate: Literal[True] = True
    association_disclaimer: str = ASSOCIATION_DISCLAIMER
    contribution_unit: ContributionUnit
    baseline_reference_value: float
    baseline_reference_probability: Optional[float] = None
    predicted_raw_value: float
    reconstructed_raw_value: float
    reconstruction_abs_error: float
    predicted_probability: Optional[float] = None
    reconstructed_probability: Optional[float] = None
    probability_reconstruction_abs_error: Optional[float] = None
    predicted_class_probabilities: Optional[dict[str, float]] = None
    attributions: list[FeatureAttributionItem]
    top_positive_drivers: list[FeatureAttributionItem]
    top_negative_drivers: list[FeatureAttributionItem]
    grouped_contributions: list[CategoryAttributionSummary]
    imputed_features: list[str]
    model_limitations: Optional[str] = None
    model_provenance: ProvenanceInfo


class CounterfactualExplanationResult(BaseModel):
    """Baseline-versus-counterfactual mathematical attribution difference for one model."""

    model_id: str
    model_class: str
    task_type: str
    contribution_unit: ContributionUnit
    target_class: Optional[str] = None
    methodology: Literal["exact_linear_additive"] = "exact_linear_additive"
    proves_causation: Literal[False] = False
    is_estimate: Literal[True] = True
    association_disclaimer: str = ASSOCIATION_DISCLAIMER
    baseline_explanation: ModelExplanationResult
    counterfactual_explanation: ModelExplanationResult
    raw_delta: float
    reconstructed_raw_delta: float
    delta_reconstruction_abs_error: float
    probability_delta: Optional[float] = None
    feature_deltas: list[CounterfactualFeatureDiffItem]


class MatchPredictionExplanationResponse(BaseModel):
    """Complete multi-model explanation payload for a simulated cricket state (+ optional scenario)."""

    is_estimate: Literal[True] = True
    proves_causation: Literal[False] = False
    uses_external_shap_or_lime: Literal[False] = False
    methodology: Literal["exact_linear_additive"] = "exact_linear_additive"
    association_disclaimer: str = ASSOCIATION_DISCLAIMER
    canonical_format: str
    format_group: str
    gender: str
    innings_number: int
    competition_tier: str
    balls_per_over: int
    scenario_description: Optional[str] = None
    model_explanations: list[ModelExplanationResult]
    counterfactual_explanations: list[CounterfactualExplanationResult] = Field(default_factory=list)
    feature_fallbacks: list[str]
    warnings: list[str]
    unsupported_gaps: list[UnsupportedGapEntry]
    provenance: ProvenanceInfo


def _unsupported_model_gaps(fmt: str) -> list[UnsupportedGapEntry]:
    gaps = [
        UnsupportedGapEntry(
            recommendation_id=f"exp_gap_no_player_ml_{fmt}",
            metric_key="native_player_ml_features",
            title="Player-Level & Tactical Intent Signals",
            status="unsupported",
            reason=(
                "Approved Phase 5 models consume scoreboard match states and causal team/venue priors only; "
                "individual batter/bowler IDs, field placements, and tactical intent are not model inputs."
            ),
        ),
        UnsupportedGapEntry(
            recommendation_id=f"exp_gap_conditions_{fmt}",
            metric_key="pitch_weather_conditions",
            title="Pitch Wear, Weather, Dew & Field Placements",
            status="unsupported",
            reason=(
                "Source Cricsheet feeds contain zero pitch deterioration telemetry, weather/dew measurements, "
                "or fielding position coordinates."
            ),
        ),
    ]
    for u in UNSUPPORTED_MATCHUP_NOTICES:
        gaps.append(
            UnsupportedGapEntry(
                recommendation_id=f"exp_gap_{u.metric_key}_{fmt}",
                metric_key=u.metric_key,
                title=u.label,
                status="unsupported",
                reason=u.reason,
            )
        )
    return gaps


def _direction_label(val: float, tol: float = 1e-9) -> Literal["positive", "negative", "neutral"]:
    if val > tol:
        return "positive"
    if val < -tol:
        return "negative"
    return "neutral"


def _extract_single_row_df(
    feature_source: pd.DataFrame | Mapping[str, Any],
    feature_names: tuple[str, ...],
) -> tuple[pd.DataFrame, np.ndarray]:
    """Extract a validated 1-row float64 vector following exact `model.feature_names` ordering."""
    if isinstance(feature_source, pd.DataFrame):
        if len(feature_source) != 1:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_FEATURE_ROW_COUNT",
                message=f"Expected exactly 1 feature row for explanation (got {len(feature_source)}).",
            )
        df = feature_source
    else:
        df = pd.DataFrame([dict(feature_source)])

    missing = [f for f in feature_names if f not in df.columns]
    if missing:
        raise AppHTTPException(
            status_code=400,
            code="MISSING_MODEL_FEATURES",
            message=f"Feature payload missing required model columns: {', '.join(missing)}.",
        )
    ordered_df = df[list(feature_names)]
    raw_arr = ordered_df.to_numpy(dtype="float64")[0]
    if np.any(np.isinf(raw_arr)):
        raise AppHTTPException(
            status_code=400,
            code="INVALID_FEATURE_VALUE",
            message="Feature vector contains +/-inf values, which cannot be explained safely.",
        )
    return ordered_df, raw_arr


def _group_contributions(
    items: list[FeatureAttributionItem],
    unit: ContributionUnit,
) -> list[CategoryAttributionSummary]:
    totals: dict[str, float] = {}
    for it in items:
        totals[it.category] = totals.get(it.category, 0.0) + it.contribution
    summaries = [
        CategoryAttributionSummary(
            category=cat,
            net_contribution=round(val, 6),
            contribution_unit=unit,
        )
        for cat, val in totals.items()
    ]
    summaries.sort(key=lambda s: abs(s.net_contribution), reverse=True)
    return summaries


def _artifact_provenance(metadata: Mapping[str, Any]) -> ProvenanceInfo:
    dp = metadata.get("dataset_provenance")
    if isinstance(dp, Mapping) and "dataset_version" in dp and "pipeline_version" in dp:
        return ProvenanceInfo(
            dataset_version=str(dp["dataset_version"]),
            pipeline_version=str(dp["pipeline_version"]),
            generated_at_utc=dp.get("generated_at_utc"),
        )
    return load_provenance("universal")


def explain_model_prediction(
    model_obj: Any,
    metadata: Mapping[str, Any],
    feature_source: pd.DataFrame | Mapping[str, Any],
    *,
    target_class: Optional[str] = None,
) -> ModelExplanationResult:
    """Compute exact closed-form additive feature contributions matching `model_obj` output."""
    if not isinstance(
        model_obj,
        (StandardizedRidgeRegressor, CalibratedLogisticClassifier, MultinomialSoftmaxClassifier),
    ):
        raise AppHTTPException(
            status_code=400,
            code="UNSUPPORTED_MODEL_CLASS",
            message=f"Model class '{type(model_obj).__name__}' is not supported for closed-form attribution.",
        )

    fnames: tuple[str, ...] = tuple(model_obj.feature_names)
    meta_feats = metadata.get("feature_list")
    if isinstance(meta_feats, (list, tuple)) and tuple(meta_feats) != fnames:
        raise AppHTTPException(
            status_code=500,
            code="MODEL_FEATURE_ORDER_MISMATCH",
            message=f"Model artifact feature_names diverged from registry feature_list for '{metadata.get('model_id')}'.",
        )

    ordered_df, raw_arr = _extract_single_row_df(feature_source, fnames)
    is_nan = np.isnan(raw_arr)
    effective = np.where(is_nan, model_obj.medians, raw_arr)
    stds_safe = np.where(model_obj.stds < 1e-8, 1.0, model_obj.stds)
    z_vec = (effective - model_obj.means) / stds_safe
    imputed_features = [fnames[i] for i in range(len(fnames)) if bool(is_nan[i])]

    model_id = str(metadata.get("model_id", "unknown_model"))
    model_name = str(metadata.get("model_name", model_id))
    model_version = str(metadata.get("model_version", "1.0.0"))
    task_type = str(metadata.get("task_type", "unknown"))
    format_group = str(metadata.get("format_group", "unknown"))
    gender = str(metadata.get("gender", "unknown"))
    limitations = str(metadata["limitations"]) if metadata.get("limitations") else None
    prov = _artifact_provenance(metadata)

    # 1. Standardized Ridge Regression (exact runs attribution)
    if isinstance(model_obj, StandardizedRidgeRegressor):
        unit: ContributionUnit = "runs"
        contribs = model_obj.weights * z_vec
        pred_raw = float(model_obj.predict(ordered_df)[0])
        base_ref = float(model_obj.intercept)
        reconstructed_raw = float(base_ref + np.sum(contribs))
        abs_err = abs(pred_raw - reconstructed_raw)

        items: list[FeatureAttributionItem] = []
        for idx, fname in enumerate(fnames):
            lbl, cat = FEATURE_CATALOG_META.get(fname, (fname, "Other"))
            c_val = float(contribs[idx])
            items.append(
                FeatureAttributionItem(
                    feature_name=fname,
                    label=lbl,
                    category=cat,
                    input_value=None if bool(is_nan[idx]) else float(raw_arr[idx]),
                    effective_value=float(effective[idx]),
                    training_mean=float(model_obj.means[idx]),
                    training_std=float(stds_safe[idx]),
                    standardized_z=float(z_vec[idx]),
                    is_imputed=bool(is_nan[idx]),
                    contribution=round(c_val, 6),
                    contribution_unit=unit,
                    direction=_direction_label(c_val),
                    probability_effect_approx=None,
                )
            )
        items.sort(key=lambda it: abs(it.contribution), reverse=True)
        return ModelExplanationResult(
            model_id=model_id,
            model_name=model_name,
            model_version=model_version,
            model_class="StandardizedRidgeRegressor",
            task_type=task_type,
            format_group=format_group,
            gender=gender,
            target_class="remaining_runs",
            contribution_unit=unit,
            baseline_reference_value=round(base_ref, 6),
            predicted_raw_value=round(pred_raw, 6),
            reconstructed_raw_value=round(reconstructed_raw, 6),
            reconstruction_abs_error=float(abs_err),
            attributions=items,
            top_positive_drivers=[it for it in items if it.direction == "positive"][:5],
            top_negative_drivers=[it for it in items if it.direction == "negative"][:5],
            grouped_contributions=_group_contributions(items, unit),
            imputed_features=imputed_features,
            model_limitations=limitations,
            model_provenance=prov,
        )

    # 2. Calibrated Logistic Classifier (exact calibrated log-odds + separated probability delta share)
    if isinstance(model_obj, CalibratedLogisticClassifier):
        unit = "log_odds"
        contribs = float(model_obj.platt_scale) * model_obj.weights * z_vec
        base_logit = float(model_obj.platt_shift + model_obj.platt_scale * model_obj.bias)
        base_prob = float(_sigmoid(np.array([base_logit], dtype="float64"))[0])

        pred_prob = float(model_obj.predict_proba(ordered_df)[0])
        pred_raw_logit = float(model_obj.platt_shift + model_obj.platt_scale * model_obj.raw_logits(ordered_df)[0])
        reconstructed_logit = float(base_logit + np.sum(contribs))
        reconstructed_prob = float(_sigmoid(np.array([reconstructed_logit], dtype="float64"))[0])

        raw_abs_err = abs(pred_raw_logit - reconstructed_logit)
        prob_abs_err = abs(pred_prob - reconstructed_prob)

        net_logit_shift = float(np.sum(contribs))
        net_prob_shift = pred_prob - base_prob

        items = []
        for idx, fname in enumerate(fnames):
            lbl, cat = FEATURE_CATALOG_META.get(fname, (fname, "Other"))
            c_val = float(contribs[idx])
            p_share = (
                (net_prob_shift * (c_val / net_logit_shift))
                if abs(net_logit_shift) > 1e-12
                else 0.0
            )
            items.append(
                FeatureAttributionItem(
                    feature_name=fname,
                    label=lbl,
                    category=cat,
                    input_value=None if bool(is_nan[idx]) else float(raw_arr[idx]),
                    effective_value=float(effective[idx]),
                    training_mean=float(model_obj.means[idx]),
                    training_std=float(stds_safe[idx]),
                    standardized_z=float(z_vec[idx]),
                    is_imputed=bool(is_nan[idx]),
                    contribution=round(c_val, 6),
                    contribution_unit=unit,
                    direction=_direction_label(c_val),
                    probability_effect_approx=round(float(p_share), 6),
                )
            )
        items.sort(key=lambda it: abs(it.contribution), reverse=True)
        return ModelExplanationResult(
            model_id=model_id,
            model_name=model_name,
            model_version=model_version,
            model_class="CalibratedLogisticClassifier",
            task_type=task_type,
            format_group=format_group,
            gender=gender,
            target_class="batting_team_win",
            contribution_unit=unit,
            baseline_reference_value=round(base_logit, 6),
            baseline_reference_probability=round(base_prob, 6),
            predicted_raw_value=round(pred_raw_logit, 6),
            reconstructed_raw_value=round(reconstructed_logit, 6),
            reconstruction_abs_error=float(raw_abs_err),
            predicted_probability=round(pred_prob, 6),
            reconstructed_probability=round(reconstructed_prob, 6),
            probability_reconstruction_abs_error=float(prob_abs_err),
            attributions=items,
            top_positive_drivers=[it for it in items if it.direction == "positive"][:5],
            top_negative_drivers=[it for it in items if it.direction == "negative"][:5],
            grouped_contributions=_group_contributions(items, unit),
            imputed_features=imputed_features,
            model_limitations=limitations,
            model_provenance=prov,
        )

    # 3. Multinomial Softmax Classifier (exact class-specific scaled logits)
    cnames = tuple(model_obj.class_names)
    sel_class = target_class or cnames[0]
    if sel_class not in cnames:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_TARGET_CLASS",
            message=f"target_class '{sel_class}' is invalid for {model_id}; expected one of {list(cnames)}.",
        )
    c_idx = cnames.index(sel_class)
    temp = max(float(model_obj.temperature), 0.1)

    contribs_all = (model_obj.weights * z_vec[:, None]) / temp  # (p, k)
    contribs_c = contribs_all[:, c_idx]
    base_logits_all = model_obj.bias / temp
    base_probs_all = _softmax(base_logits_all[None, :])[0]

    pred_probs_all = model_obj.predict_proba(ordered_df)[0]
    raw_logits_all = model_obj.raw_logits(ordered_df)[0] / temp
    reconstructed_logits_all = base_logits_all + np.sum(contribs_all, axis=0)
    reconstructed_probs_all = _softmax(reconstructed_logits_all[None, :])[0]

    pred_raw_c = float(raw_logits_all[c_idx])
    reconstructed_raw_c = float(reconstructed_logits_all[c_idx])
    raw_abs_err = float(np.max(np.abs(raw_logits_all - reconstructed_logits_all)))
    prob_abs_err = float(np.max(np.abs(pred_probs_all - reconstructed_probs_all)))

    # First-order softmax Jacobian probability sensitivity for class c (separated clearly)
    p_mid = 0.5 * (base_probs_all + pred_probs_all)
    jac_row = np.zeros(len(cnames), dtype="float64")
    for k in range(len(cnames)):
        jac_row[k] = p_mid[c_idx] * ((1.0 if k == c_idx else 0.0) - p_mid[k])
    raw_sens = contribs_all @ jac_row
    net_p_shift = float(pred_probs_all[c_idx] - base_probs_all[c_idx])
    sens_sum = float(np.sum(raw_sens))

    unit = "scaled_logit"
    items = []
    for idx, fname in enumerate(fnames):
        lbl, cat = FEATURE_CATALOG_META.get(fname, (fname, "Other"))
        c_val = float(contribs_c[idx])
        p_share = (
            net_p_shift * (float(raw_sens[idx]) / sens_sum)
            if abs(sens_sum) > 1e-12
            else float(raw_sens[idx])
        )
        items.append(
            FeatureAttributionItem(
                feature_name=fname,
                label=lbl,
                category=cat,
                input_value=None if bool(is_nan[idx]) else float(raw_arr[idx]),
                effective_value=float(effective[idx]),
                training_mean=float(model_obj.means[idx]),
                training_std=float(stds_safe[idx]),
                standardized_z=float(z_vec[idx]),
                is_imputed=bool(is_nan[idx]),
                contribution=round(c_val, 6),
                contribution_unit=unit,
                direction=_direction_label(c_val),
                probability_effect_approx=round(float(p_share), 6),
            )
        )
    items.sort(key=lambda it: abs(it.contribution), reverse=True)
    return ModelExplanationResult(
        model_id=model_id,
        model_name=model_name,
        model_version=model_version,
        model_class="MultinomialSoftmaxClassifier",
        task_type=task_type,
        format_group=format_group,
        gender=gender,
        target_class=sel_class,
        contribution_unit=unit,
        baseline_reference_value=round(float(base_logits_all[c_idx]), 6),
        baseline_reference_probability=round(float(base_probs_all[c_idx]), 6),
        predicted_raw_value=round(pred_raw_c, 6),
        reconstructed_raw_value=round(reconstructed_raw_c, 6),
        reconstruction_abs_error=float(raw_abs_err),
        predicted_probability=round(float(pred_probs_all[c_idx]), 6),
        reconstructed_probability=round(float(reconstructed_probs_all[c_idx]), 6),
        probability_reconstruction_abs_error=float(prob_abs_err),
        predicted_class_probabilities={
            cnames[k]: round(float(pred_probs_all[k]), 6) for k in range(len(cnames))
        },
        attributions=items,
        top_positive_drivers=[it for it in items if it.direction == "positive"][:5],
        top_negative_drivers=[it for it in items if it.direction == "negative"][:5],
        grouped_contributions=_group_contributions(items, unit),
        imputed_features=imputed_features,
        model_limitations=limitations,
        model_provenance=prov,
    )


def explain_counterfactual_difference(
    model_obj: Any,
    metadata: Mapping[str, Any],
    baseline_source: pd.DataFrame | Mapping[str, Any],
    counterfactual_source: pd.DataFrame | Mapping[str, Any],
    *,
    target_class: Optional[str] = None,
) -> CounterfactualExplanationResult:
    """Compute exact Δφ_j = φ_j(counterfactual) - φ_j(baseline) and probability delta shares."""
    base_exp = explain_model_prediction(
        model_obj, metadata, baseline_source, target_class=target_class
    )
    cf_exp = explain_model_prediction(
        model_obj, metadata, counterfactual_source, target_class=target_class
    )

    cf_by_name = {it.feature_name: it for it in cf_exp.attributions}
    raw_delta = cf_exp.predicted_raw_value - base_exp.predicted_raw_value

    # For probability models, compute clean Δp shares matching exact counterfactual Δp
    prob_delta: Optional[float] = None
    if base_exp.predicted_probability is not None and cf_exp.predicted_probability is not None:
        prob_delta = cf_exp.predicted_probability - base_exp.predicted_probability

    raw_diffs: list[tuple[FeatureAttributionItem, FeatureAttributionItem, float]] = []
    for b_it in base_exp.attributions:
        c_it = cf_by_name[b_it.feature_name]
        d_c = c_it.contribution - b_it.contribution
        raw_diffs.append((b_it, c_it, d_c))

    sum_dc = sum(d_c for _, _, d_c in raw_diffs)

    # For Softmax counterfactuals, refine sensitivity using exact base-to-cf weights when possible
    softmax_weights_by_feat: dict[str, float] = {}
    if isinstance(model_obj, MultinomialSoftmaxClassifier) and prob_delta is not None:
        fnames = tuple(model_obj.feature_names)
        cnames = tuple(model_obj.class_names)
        sel = target_class or cnames[0]
        c_idx = cnames.index(sel)
        temp = max(float(model_obj.temperature), 0.1)
        _, b_arr = _extract_single_row_df(baseline_source, fnames)
        _, c_arr = _extract_single_row_df(counterfactual_source, fnames)
        b_eff = np.where(np.isnan(b_arr), model_obj.medians, b_arr)
        c_eff = np.where(np.isnan(c_arr), model_obj.medians, c_arr)
        stds_safe = np.where(model_obj.stds < 1e-8, 1.0, model_obj.stds)
        dz = (c_eff - b_eff) / stds_safe
        d_all = (model_obj.weights * dz[:, None]) / temp

        b_probs = _softmax((model_obj.raw_logits(_extract_single_row_df(baseline_source, fnames)[0]) / temp))[0]
        c_probs = _softmax((model_obj.raw_logits(_extract_single_row_df(counterfactual_source, fnames)[0]) / temp))[0]
        p_mid = 0.5 * (b_probs + c_probs)
        jac = np.array(
            [p_mid[c_idx] * ((1.0 if k == c_idx else 0.0) - p_mid[k]) for k in range(len(cnames))],
            dtype="float64",
        )
        raw_s = d_all @ jac
        tot_s = float(np.sum(raw_s))
        for idx, fn in enumerate(fnames):
            softmax_weights_by_feat[fn] = (
                prob_delta * (float(raw_s[idx]) / tot_s) if abs(tot_s) > 1e-12 else 0.0
            )

    delta_items: list[CounterfactualFeatureDiffItem] = []
    for b_it, c_it, d_c in raw_diffs:
        p_share: Optional[float] = None
        if prob_delta is not None:
            if isinstance(model_obj, MultinomialSoftmaxClassifier):
                p_share = softmax_weights_by_feat.get(b_it.feature_name, 0.0)
            else:
                p_share = (prob_delta * (d_c / sum_dc)) if abs(sum_dc) > 1e-12 else 0.0

        delta_items.append(
            CounterfactualFeatureDiffItem(
                feature_name=b_it.feature_name,
                label=b_it.label,
                category=b_it.category,
                baseline_value=round(b_it.effective_value, 6),
                counterfactual_value=round(c_it.effective_value, 6),
                delta_value=round(c_it.effective_value - b_it.effective_value, 6),
                baseline_contribution=b_it.contribution,
                counterfactual_contribution=c_it.contribution,
                delta_contribution=round(d_c, 6),
                contribution_unit=base_exp.contribution_unit,
                probability_delta_share=round(float(p_share), 6) if p_share is not None else None,
                direction=_direction_label(d_c),
            )
        )

    delta_items.sort(key=lambda d: abs(d.delta_contribution), reverse=True)
    reconstructed_delta = float(sum(d.delta_contribution for d in delta_items))

    return CounterfactualExplanationResult(
        model_id=base_exp.model_id,
        model_class=base_exp.model_class,
        task_type=base_exp.task_type,
        contribution_unit=base_exp.contribution_unit,
        target_class=base_exp.target_class,
        baseline_explanation=base_exp,
        counterfactual_explanation=cf_exp,
        raw_delta=round(raw_delta, 6),
        reconstructed_raw_delta=round(reconstructed_delta, 6),
        delta_reconstruction_abs_error=float(abs(raw_delta - reconstructed_delta)),
        probability_delta=round(float(prob_delta), 6) if prob_delta is not None else None,
        feature_deltas=delta_items,
    )


def explain_simulation_state(
    req: WhatIfSimulationRequest,
    *,
    target_class: Optional[str] = None,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> MatchPredictionExplanationResponse:
    """Explain all applicable active Phase 5 models for a match state and optional scenario."""
    format_group, bpo, max_balls = validate_base_simulation_request(req)
    warnings: list[str] = []
    fallbacks: list[str] = []

    resolved_tier = resolve_competition_tier(
        req.canonical_format, req.competition, req.competition_tier, fallbacks
    )
    snapshot = _load_priors_snapshot(str(models_dir / "priors_snapshot.json"))
    priors_cohort = snapshot.get(f"{format_group}/{req.gender}", {})
    priors = compute_causal_runtime_priors(
        format_group=format_group,
        gender=req.gender,
        batting_team_id=req.batting_team_id,
        bowling_team_id=req.bowling_team_id,
        venue_id=req.venue_id,
        is_test_fc=(format_group == "Test_FC"),
        is_team1_batting=req.is_team1_batting,
        reference_date=req.reference_date,
        exclude_match_id=req.exclude_match_id,
        priors_cohort=priors_cohort,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    base_balls = resolve_balls_completed(req, bpo, max_balls)
    base_row, _ = _build_feature_row(
        req,
        format_group=format_group,
        balls_per_over=bpo,
        balls_completed=base_balls,
        max_legal_balls=max_balls,
        resolved_tier=resolved_tier,
        priors=priors,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    cf_req: Optional[WhatIfSimulationRequest] = None
    cf_row: Optional[dict[str, Any]] = None
    if req.scenario is not None:
        cf_req = build_counterfactual_request(req, req.scenario, bpo, max_balls)
        cf_balls = resolve_balls_completed(cf_req, bpo, max_balls)
        cf_row, _ = _build_feature_row(
            cf_req,
            format_group=format_group,
            balls_per_over=bpo,
            balls_completed=cf_balls,
            max_legal_balls=max_balls,
            resolved_tier=resolved_tier,
            priors=priors,
            fallbacks_out=fallbacks,
            warnings_out=warnings,
        )

    # Resolve applicable models identically to `predict_states_batch` (including Test_FC female guard)
    task_targets: list[tuple[str, Optional[str]]] = []
    if format_group == "Test_FC":
        if req.innings_number == 1:
            task_targets.append(("score_inn1", None))
        default_cls = target_class or ("team1_win" if req.is_team1_batting else "team2_win")
        task_targets.append(("test_outcome_3class", default_cls))
    elif req.innings_number == 1:
        task_targets.extend([("score_inn1", None), ("win_prob_inn1", None)])
    else:
        task_targets.append(("chase_win", None))

    model_explanations: list[ModelExplanationResult] = []
    counterfactual_explanations: list[CounterfactualExplanationResult] = []

    for task_type, cls_name in task_targets:
        (model_obj, _), meta = _resolve_active_model(
            format_group, req.gender, task_type, db_path, models_dir, registry_json_path
        )
        base_exp = explain_model_prediction(model_obj, meta, base_row, target_class=cls_name)
        model_explanations.append(base_exp)
        if cf_row is not None:
            cf_exp = explain_counterfactual_difference(
                model_obj, meta, base_row, cf_row, target_class=cls_name
            )
            counterfactual_explanations.append(cf_exp)

    return MatchPredictionExplanationResponse(
        canonical_format=req.canonical_format,
        format_group=format_group,
        gender=req.gender,
        innings_number=req.innings_number,
        competition_tier=resolved_tier,
        balls_per_over=bpo,
        scenario_description=(
            describe_scenario_overrides(req.scenario) if req.scenario is not None else None
        ),
        model_explanations=model_explanations,
        counterfactual_explanations=counterfactual_explanations,
        feature_fallbacks=list(dict.fromkeys(fallbacks)),
        warnings=list(dict.fromkeys(warnings)),
        unsupported_gaps=_unsupported_model_gaps(req.canonical_format),
        provenance=load_provenance("universal"),
    )
