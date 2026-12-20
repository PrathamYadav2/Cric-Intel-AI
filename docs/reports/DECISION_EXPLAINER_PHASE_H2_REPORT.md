# CricIntel AI — AI Cricket Decision Explainer Phase H.2 Completion Report

**Phase:** H.2 — Core Explainability Engine (`src/analytics/model_explainer.py`)  
**Date:** 2026-12-18  
**Scope:** Closed-form predictive feature attribution & baseline-vs-counterfactual engine across all `14` active Phase 5 models and `3` model families (`StandardizedRidgeRegressor`, `CalibratedLogisticClassifier`, `MultinomialSoftmaxClassifier`). Existing Phase 5 trained models, historical Parquet files, Modules 2–5, existing Explainer API contracts (`src/api/routers/explainer.py`, `src/services/explainer.py`), SQLite user records, `.env`, and frontend code were completely preserved.

---

## 1. Files Created & Updated

| File | Action | Purpose |
| :--- | :--- | :--- |
| `src/analytics/model_explainer.py` | Created | Closed-form attribution engine (`explain_model_prediction`, `explain_counterfactual_difference`, `explain_simulation_state`), Pydantic response contracts (`FeatureAttributionItem`, `CounterfactualFeatureDiffItem`, `CategoryAttributionSummary`, `ModelExplanationResult`, `CounterfactualExplanationResult`, `MatchPredictionExplanationResponse`), human-readable metadata for all 40 trained features (`FEATURE_CATALOG_META`), explicit association-vs-causation disclaimers, and `unsupported_gaps` surfacing. |
| `tests/test_phase_h2_model_explainer.py` | Created | Dedicated unit & integration tests covering all 14 active models, all 3 model families, exact reconstruction tolerance, counterfactual deltas, imputation/error edge cases, and `Test_FC / female` blocking. |
| `docs/reports/DECISION_EXPLAINER_PHASE_H2_REPORT.md` | Created | This Phase H.2 implementation & verification report. |
| `docs/reports/FEATURE_COVERAGE_MATRIX.md` | Modified | Updated Row 6 to record Phase H.2 closed-form attribution core completion (`H.3` API & `H.4` UI pending). |
| `docs/development/DEVELOPMENT_ROADMAP.md` | Modified | Updated Active Module Roadmap for Phase H.2 completion. |

---

## 2. Attribution Methodology & Unit Preservation

- **Method:** `methodology = "exact_linear_additive"`, `uses_external_shap_or_lime = False`, `proves_causation = False`, `is_estimate = True`.
- **Exact Feature Order:** Every vector extraction indexes strictly by `model_obj.feature_names` and cross-checks `tuple(metadata["feature_list"]) == tuple(model_obj.feature_names)` (`MODEL_FEATURE_ORDER_MISMATCH` if diverged). Missing columns raise `400 MISSING_MODEL_FEATURES`; `+/-inf` raises `400 INVALID_FEATURE_VALUE`.
- **Imputation Disclosure:** `np.nan` entries (e.g., omitted `wickets_last_5_overs`) use train-learned `model_obj.medians`, flag `is_imputed = True` (`input_value = None`), and populate `imputed_features` + `feature_fallbacks`.
- **Preserved Native Units:**
  - `StandardizedRidgeRegressor` (`score_inn1`, 5 models): contributions $\phi_j = w_j z_j$ in **`runs`** (`baseline_reference_value = intercept`); `probability_effect_approx = None`.
  - `CalibratedLogisticClassifier` (`chase_win`, `win_prob_inn1`, 8 models): contributions $\phi_j = \text{platt\_scale} \cdot w_j \cdot z_j$ in calibrated **`log_odds`** (`baseline_reference_value = platt_shift + platt_scale * bias`), cleanly separated from proportional probability interpretation (`probability_effect_approx` & `predicted_probability`).
  - `MultinomialSoftmaxClassifier` (`test_outcome_3class`, `test_fc_male_outcome_3class_v1`): contributions $\phi_{j,c} = (W_{j,c} \cdot z_j) / T$ in class-specific **`scaled_logit`** (`target_class` in `{"team1_win", "team2_win", "draw"}`), cleanly separated from first-order Softmax probability sensitivity and normalized 3-class probabilities.
- **Unsupported Cohort Guard:** Women's `Test` and `First-Class` (`Test_FC / female`, `test_fc_female_insufficient_v1`) raises HTTP `400 UNSUPPORTED_MODEL_COHORT` via `_resolve_active_model` without fabricating explanations.

---

## 3. Model Coverage & Verified Mathematical Reconstruction Accuracy

Verified directly against all `14` active JSON model artifacts in `data/models/` (runs + counterfactual diffs executed sequentially across all 14 models in **`293.10 ms` total**, **`0.33 MB` peak traced memory** via `tracemalloc`):

| Model ID | Model Class | Native Unit | Raw Recon Abs Error | Prob Recon Abs Error | CF Delta Recon Error |
| :--- | :--- | :--- | ---: | ---: | ---: |
| `t20_male_score_inn1_v1` | `StandardizedRidgeRegressor` | `runs` | `1.42e-14` | — | `1.07e-14` |
| `t20_male_chase_win_v1` | `CalibratedLogisticClassifier` | `log_odds` | `6.66e-16` | `8.33e-17` | `3.00e-06` |
| `t20_male_win_prob_inn1_v1` | `CalibratedLogisticClassifier` | `log_odds` | `4.44e-16` | `2.22e-16` | `2.00e-06` |
| `t20_female_score_inn1_v1` | `StandardizedRidgeRegressor` | `runs` | `0.00e+00` | — | `1.00e-06` |
| `t20_female_chase_win_v1` | `CalibratedLogisticClassifier` | `log_odds` | `0.00e+00` | `0.00e+00` | `2.00e-06` |
| `t20_female_win_prob_inn1_v1` | `CalibratedLogisticClassifier` | `log_odds` | `4.44e-16` | `0.00e+00` | `1.00e-06` |
| `odi_la_male_score_inn1_v1` | `StandardizedRidgeRegressor` | `runs` | `0.00e+00` | — | `0.00e+00` |
| `odi_la_male_chase_win_v1` | `CalibratedLogisticClassifier` | `log_odds` | `2.22e-16` | `8.33e-17` | `2.00e-06` |
| `odi_la_male_win_prob_inn1_v1` | `CalibratedLogisticClassifier` | `log_odds` | `2.22e-16` | `0.00e+00` | `0.00e+00` |
| `odi_la_female_score_inn1_v1` | `StandardizedRidgeRegressor` | `runs` | `1.42e-14` | — | `1.00e-06` |
| `odi_la_female_chase_win_v1` | `CalibratedLogisticClassifier` | `log_odds` | `4.44e-16` | `2.78e-17` | `2.00e-06` |
| `odi_la_female_win_prob_inn1_v1` | `CalibratedLogisticClassifier` | `log_odds` | `0.00e+00` | `0.00e+00` | `1.00e-06` |
| `test_fc_male_score_inn1_v1` | `StandardizedRidgeRegressor` | `runs` | `0.00e+00` | — | `2.00e-06` |
| `test_fc_male_outcome_3class_v1` | `MultinomialSoftmaxClassifier` | `scaled_logit` | `1.11e-16` | `2.78e-17` | `2.00e-06` |

- **Maximum unrounded raw prediction reconstruction error:** `1.42e-14` (`<= 1e-8`).
- **Maximum unrounded probability reconstruction error:** `2.22e-16` (`<= 1e-8`).
- **Maximum counterfactual delta rounding error:** `3.00e-06` (solely from 6-decimal rounding on exported `FeatureAttributionItem.contribution`).

---

## 4. Test Execution Results

### A. Focused Suite (`tests/test_phase_h2_model_explainer.py` + `tests/test_api_explainer.py` + `tests/test_phase5_predictive_and_simulator.py`)
```powershell
python -m pytest tests/test_phase_h2_model_explainer.py tests/test_api_explainer.py tests/test_phase5_predictive_and_simulator.py -v
```
- **Result:** **`10 passed, 1 warning in 11.98s`** (`0 failed`, `0 skipped`).

### B. Complete Backend Regression Suite (`python -m pytest -v`)
```powershell
python -m pytest -v
```
- **Result:** **`188 passed, 1 warning in 389.58s (0:06:29)`** across all `32` backend test files (`0 failed`, `0 skipped`; warning is upstream Starlette `BlockingPortal` deprecation). Confirms all existing model predictions, Modules 2–5, and existing `/api/v1/explainer/*` endpoints remain unchanged.

---

## 5. Known Limitations & Next Phase

1. **No New API Routes Exposed Yet (`H.3`):** Existing `/api/v1/explainer/*` contracts were intentionally left unchanged; `/explainer/prediction`, `/explainer/match-decision`, `/explainer/historical-review`, and Module 2–4 evidence upgrades belong to Phase H.3.
2. **Association vs. Causation:** Attributions reflect predictive model behavior strictly on Cricsheet match states and causal priors; absent feed signals (`pace_vs_spin_splits`, `handedness_and_bowling_arm_splits`, `field_placements`, `pitch_weather_conditions`, `native_player_ml_features`) remain surfaced in `unsupported_gaps`.
3. **Women's `Test` / `First-Class` Cohort:** Remains explicitly blocked (`UNSUPPORTED_MODEL_COHORT`, `24` matches).
