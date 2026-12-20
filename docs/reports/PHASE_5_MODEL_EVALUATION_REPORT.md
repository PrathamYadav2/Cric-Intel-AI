# Phase 5: Multi-Format Model Evaluation Report

## 1. Executive Summary

Phase 5 trained, calibrated, and registered **14 production predictive models** across **5 validated format/gender cohorts** (`(T20, male)`, `(T20, female)`, `(ODI_LA, male)`, `(ODI_LA, female)`, and `(Test_FC, male)`) plus **1 explicit non-prediction registry entry** (`test_fc_female_insufficient_v1`) for Women's Test / First-Class cricket (`24` matches total, insufficient for causal held-out modeling).

Every one of the **14 approved models beats its statistical/historical baseline** on both the held-out **Validation (`2024`)** split and the **Final Held-Out Test (`2025–2026`)** split across primary error and calibration metrics.

All models are pure NumPy/CPU statistical estimators (`StandardizedRidgeRegressor`, `CalibratedLogisticClassifier` with Newton-IRLS + Platt scaling, and `MultinomialSoftmaxClassifier` with Nesterov Softmax + temperature scaling) serialized as portable JSON artifacts in `data/models/` and tracked in SQLite (`model_runs` inside `data/app.db`) and `data/models/registry.json`.

---

## 2. Cohort Coverage & Honest Data Boundaries

| Cohort (`format_group`, `gender`) | Validated Source Scope | Supported Prediction Tasks | Registry Status | Notes |
|---|---|---|---|---|
| `(T20, male)` | Men's `T20I`, `T20` (`IPL`, `BBL`, `PSL`, `CPL`, `BPL`, `SA20`, `ILT20`, `MLC`, etc.), Men's `Hundred`, Men's Domestic T20 | 1st-innings score (`score_inn1`), Chase win probability (`chase_win`), 1st-innings match win probability (`win_prob_inn1`) | **100% Approved (3 models)** | `Hundred` normalized cleanly via 5-ball overs (`balls_per_over=5`, `100` legal balls). |
| `(T20, female)` | Women's `T20I`, `T20` (`WBBL`, `WPL`, `WCPL`, `WCSL`, `FairBreak`), Women's `Hundred` | `score_inn1`, `chase_win`, `win_prob_inn1` | **100% Approved (3 models)** | Clean separation from Men's priors; strong calibration (`ECE 0.012–0.018` on Test). |
| `(ODI_LA, male)` | Men's `ODI` (ICC World Cup, Champions Trophy, bilaterals) & Men's `List-A` | `score_inn1`, `chase_win`, `win_prob_inn1` | **100% Approved (3 models)** | 300-ball schedule normalization with reduced-over chase target awareness. |
| `(ODI_LA, female)` | Women's `ODI` (Women's World Cup, ICC Championship, bilaterals) & Women's `List-A` | `score_inn1`, `chase_win`, `win_prob_inn1` | **100% Approved (3 models)** | Note: ODI Female Test split has no franchise matches; `international` covers Test split bilaterals/ICC events. |
| `(Test_FC, male)` | Men's `Test` (including WTC) & Men's `First-Class` | 1st-innings score (`score_inn1`), 3-class match outcome (`test_outcome_3class`: `team1_win`, `team2_win`, `draw`) | **100% Approved (2 models)** | Explicit multi-innings lead, total overs exhausted across innings, and `draw` probability calibrated alongside wins. |
| `(Test_FC, female)` | Women's `Test` (`24` matches total: `18` Train, `3` Val, `3` Test) | None (explicitly blocked) | **`insufficient_data` (1 entry, `is_active=false`)** | Simulator raises HTTP `400` (`UNSUPPORTED_MODEL_COHORT`) rather than fabricating predictions. |

---

## 3. Model Architectures, Features & Hyperparameters

1. **`StandardizedRidgeRegressor`** (`score_inn1`, 5 cohorts):
   - Zero-mean / unit-variance feature standardization fit strictly on Train split.
   - Closed-form ridge solution $(X^\top X + \alpha I)^{-1} X^\top y$ with validation-tuned L2 $\alpha$.
   - Empirical residual quartiles (`residual_q25`, `residual_q75`) fit on Validation residuals to emit format-calibrated 50% uncertainty intervals `[p25, p75]`.
2. **`CalibratedLogisticClassifier`** (`chase_win`, `win_prob_inn1`, 8 models across T20 & ODI/LA):
   - L2-regularized Newton-IRLS solver fit on Train (`l2_reg` tuned on Validation).
   - Post-hoc Platt scaling (`a * z + b`) fit on Validation logits to align predicted probabilities with empirical outcome frequencies.
3. **`MultinomialSoftmaxClassifier`** (`test_outcome_3class`, `Test_FC / male`):
   - Accelerated Nesterov gradient descent on Train logits for classes `[team1_win, team2_win, draw]` (`l2_reg = 25.0`).
   - Post-hoc temperature scaling (`temperature = 1.0` selected via Validation NLL search).

| Model ID | Features | Selected Regularization | Uncertainty / Calibration Parameters |
|---|---|---|---|
| `t20_male_score_inn1_v1` | 21 | `alpha = 10.0` | `residual_q25 = -14.59`, `residual_q75 = +13.22` |
| `t20_male_chase_win_v1` | 24 | `l2_reg = 50.0` | Platt calibrated on Val (`2024`) |
| `t20_male_win_prob_inn1_v1` | 19 | `l2_reg = 1000.0` | Platt calibrated on Val (`2024`) |
| `t20_female_score_inn1_v1` | 21 | `alpha = 200.0` | `residual_q25 = -10.60`, `residual_q75 = +12.24` |
| `t20_female_chase_win_v1` | 24 | `l2_reg = 10.0` | Platt calibrated on Val (`2024`) |
| `t20_female_win_prob_inn1_v1` | 19 | `l2_reg = 10.0` | Platt calibrated on Val (`2024`) |
| `odi_la_male_score_inn1_v1` | 21 | `alpha = 1000.0` | `residual_q25 = -43.25`, `residual_q75 = +14.56` |
| `odi_la_male_chase_win_v1` | 24 | `l2_reg = 1000.0` | Platt calibrated on Val (`2024`) |
| `odi_la_male_win_prob_inn1_v1` | 19 | `l2_reg = 50.0` | Platt calibrated on Val (`2024`) |
| `odi_la_female_score_inn1_v1` | 21 | `alpha = 50.0` | `residual_q25 = -27.92`, `residual_q75 = +19.94` |
| `odi_la_female_chase_win_v1` | 24 | `l2_reg = 10.0` | Platt calibrated on Val (`2024`) |
| `odi_la_female_win_prob_inn1_v1` | 19 | `l2_reg = 1000.0` | Platt calibrated on Val (`2024`) |
| `test_fc_male_score_inn1_v1` | 13 | `alpha = 10.0` | `residual_q25 = -50.00`, `residual_q75 = +53.06` |
| `test_fc_male_outcome_3class_v1` | 18 | `l2_reg = 25.0` | `temperature = 1.0` |

---

## 4. Quantitative Held-Out Test Performance (`2025–2026` vs Statistical Baselines)

### 4.1 Regression: First-Innings Score Projection (`score_inn1`)

| Model ID | Test Samples (`N`) | Model MAE | Baseline MAE | Model RMSE | Baseline RMSE | Model $R^2$ | Baseline $R^2$ | Within 10% / 15% | 50% Interval Coverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `t20_male_score_inn1_v1` | 40,404 | **18.333** | 23.988 | **24.722** | 30.743 | **0.6459** | 0.4524 | 38.10% / 53.03% | 50.06% |
| `t20_female_score_inn1_v1` | 20,011 | **16.139** | 20.538 | **21.873** | 27.088 | **0.6865** | 0.5192 | 43.21% / 59.18% | 48.39% |
| `odi_la_male_score_inn1_v1` | 11,666 | **33.355** | 49.269 | **44.222** | 60.021 | **0.5827** | 0.2312 | 21.74% / 31.42% | 52.42% |
| `odi_la_female_score_inn1_v1` | 5,318 | **30.916** | 45.328 | **41.900** | 56.751 | **0.5452** | 0.1658 | 25.07% / 35.95% | 51.39% |
| `test_fc_male_score_inn1_v1` | 5,054 | **70.157** | 99.399 | **93.855** | 125.830 | **0.5281** | 0.1517 | 12.70% / 17.33% | 48.00% |

All 5 score projection models achieve ~50% empirical interval coverage on out-of-time 2025–2026 matches (`48.00%–52.42%`), confirming unbiased interval calibration across formats.

### 4.2 Binary Classification: Chase Win (`chase_win`) & Innings 1 Match Win (`win_prob_inn1`)

| Model ID | Test Samples (`N`) | Base Rate | Model Brier | Baseline Brier | Model Log Loss | Baseline Log Loss | ROC-AUC (Model vs Base) | Accuracy | ECE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `t20_male_chase_win_v1` | 35,025 | 0.5095 | **0.11038** | 0.14878 | **0.34288** | 0.45655 | **0.9270** vs 0.8701 | 83.97% | 0.02258 |
| `t20_male_win_prob_inn1_v1` | 40,106 | 0.4770 | **0.19775** | 0.24947 | **0.57774** | 0.69209 | **0.7672** vs 0.5000 | 69.08% | 0.04519 |
| `t20_female_chase_win_v1` | 17,006 | 0.4351 | **0.10465** | 0.13015 | **0.32143** | 0.40018 | **0.9338** vs 0.8981 | 84.53% | 0.01834 |
| `t20_female_win_prob_inn1_v1` | 19,894 | 0.5315 | **0.17750** | 0.25055 | **0.52529** | 0.69425 | **0.8096** vs 0.5000 | 72.80% | 0.01212 |
| `odi_la_male_chase_win_v1` | 7,420 | 0.5003 | **0.14408** | 0.16867 | **0.44051** | 0.50732 | **0.8772** vs 0.8328 | 78.89% | 0.03565 |
| `odi_la_male_win_prob_inn1_v1` | 11,566 | 0.4886 | **0.22239** | 0.24990 | **0.63409** | 0.69295 | **0.6920** vs 0.5000 | 62.90% | 0.03780 |
| `odi_la_female_chase_win_v1` | 2,521 | 0.4609 | **0.10700** | 0.14248 | **0.33044** | 0.43570 | **0.9326** vs 0.8844 | 84.45% | 0.04960 |
| `odi_la_female_win_prob_inn1_v1` | 5,283 | 0.4560 | **0.18379** | 0.24945 | **0.54318** | 0.69205 | **0.7962** vs 0.5000 | 71.70% | 0.03076 |

### 4.3 Multi-Class Classification: Test & First-Class 3-Class Outcome (`test_fc_male_outcome_3class_v1`)

| Metric (Held-Out Test `2025–2026`, `N = 15,963` over checkpoints) | Model | Historical Base-Rate Baseline |
|---|---:|---:|
| **Multiclass Brier Score** (sum across 3 classes) | **0.55233** | 0.66951 |
| **Multiclass Log Loss** | **0.92233** | 1.10287 |
| **3-Class Accuracy** | **56.27%** | 31.73% |
| **`team1_win`** — AUC / Brier / ECE (base rate `0.3173`) | `0.7042` / `0.19066` / `0.02991` | `0.5000` / `0.21825` / `0.04040` |
| **`team2_win`** — AUC / Brier / ECE (base rate `0.2744`) | `0.7606` / `0.16456` / `0.02853` | `0.5000` / `0.20158` / `0.04957` |
| **`draw`** — AUC / Brier / ECE (base rate `0.4083`) | **`0.7512`** / `0.19711` / **`0.01761`** | `0.5000` / `0.24968` / `0.08998` |

---

## 5. Known Limitations & Explicit Scope Boundaries

1. **Missing Pre-Match & Environmental Signals:** Cricsheet JSON lacks pitch reports, weather/rain-delay forecasts, dew, boundary size, toss/Playing XI confirmation prior to ball 1, and ball-tracking speed/turn metrics.
2. **Test Match Declaration & Time Remaining Proxy:** Cricsheet records match day/over progress rather than exact remaining playing minutes after rain interruptions; `prior_match_overs` and cumulative runs/wickets serve as our observable draw-pressure proxy.
3. **Women's Test / First-Class Cricket:** Only `24` historical matches exist in the archive (`18` Train, `3` Val, `3` Test), which is explicitly rejected (`test_fc_female_insufficient_v1`) to uphold the platform's **no-false-support** commitment.
4. **Statistical Estimate Disclaimer:** Every simulation payload returns `"is_estimate": true` and a disclaimer noting that outputs are calibrated statistical estimates from historical Cricsheet match states and causal priors, not deterministic forecasts.
