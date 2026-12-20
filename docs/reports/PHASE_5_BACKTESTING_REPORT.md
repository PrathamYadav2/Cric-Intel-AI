# Phase 5: Chronological Backtesting & Leakage-Audit Report

## 1. Chronological Split & Zero-Leakage Protocol

To guarantee real-world predictive integrity across multi-format tournaments and franchise leagues spanning 2001–2026:

- **Strict Calendar Boundaries (`src/ml/universal_splits.py`):**
  - **Train:** `match_date <= 2023-12-31`
  - **Validation (Hyperparameter Tuning, Platt/Temperature Calibration, Residual Quantiles):** `2024-01-01 <= match_date <= 2024-12-31`
  - **Held-Out Test (Final Evaluation):** `match_date >= 2025-01-01`
- **No Match-ID Leakage:** Random delivery splits are strictly prohibited. All over-by-over checkpoints from a match stay in the same chronological partition as the match.
- **Strictly Causal Historical Priors (`src/ml/universal_features.py`):**
  - Every venue mean, team historical win rate, recent-5-match rolling form, and head-to-head (H2H) differential uses **daily-shifted cumulative statistics** (`< match_date`).
  - Matches played on the same calendar day (`== match_date`) never contaminate one another's priors.
  - Verified deterministically in automated test `test_universal_splits_and_causal_leakage_isolation` (identical match features before and after synthetic future outcome perturbation).

---

## 2. Dataset Sizes & Temporal Spans per Task

| Model ID | Train Window & Matches | Validation Window (`2024`) | Test Window (`2025–2026`) |
|---|---|---|---|
| `t20_male_score_inn1_v1` | `2005-02-17` to `2023-12-27` (`6,683` matches) | `2024-01-01` to `2024-12-31` (`1,100` matches / `21,790` states) | `2025-01-01` to `2026-11-03` (`2,036` matches / `40,404` states) |
| `t20_male_chase_win_v1` | `2005-02-17` to `2023-12-27` (`5,999` matches) | `2024-01-01` to `2024-12-31` (`1,068` matches / `19,672` states) | `2025-01-01` to `2026-11-03` (`1,904` matches / `35,025` states) |
| `t20_male_win_prob_inn1_v1` | `2005-02-17` to `2023-12-27` (`6,616` matches) | `2024-01-01` to `2024-12-31` (`1,091` matches / `21,611` states) | `2025-01-01` to `2026-11-03` (`2,021` matches / `40,106` states) |
| `t20_female_score_inn1_v1` | `2009-06-18` to `2023-12-28` (`1,735` matches) | `2024-01-01` to `2024-12-31` (`442` matches / `8,762` states) | `2025-01-01` to `2026-10-25` (`1,011` matches / `20,011` states) |
| `t20_female_chase_win_v1` | `2009-06-18` to `2023-12-28` (`1,708` matches) | `2024-01-01` to `2024-12-31` (`437` matches / `7,888` states) | `2025-01-01` to `2026-10-25` (`949` matches / `17,006` states) |
| `t20_female_win_prob_inn1_v1` | `2009-06-18` to `2023-12-28` (`1,728` matches) | `2024-01-01` to `2024-12-31` (`437` matches / `8,665` states) | `2025-01-01` to `2026-10-25` (`1,005` matches / `19,894` states) |
| `odi_la_male_score_inn1_v1` | `2002-06-27` to `2023-12-23` (`2,849` matches) | `2024-01-08` to `2024-12-19` (`207` matches / `4,785` states) | `2025-01-05` to `2026-11-02` (`487` matches / `11,666` states) |
| `odi_la_male_chase_win_v1` | `2002-06-27` to `2023-12-23` (`2,827` matches) | `2024-01-08` to `2024-12-19` (`208` matches / `4,244` states) | `2025-01-05` to `2026-11-02` (`349` matches / `7,420` states) |
| `odi_la_male_win_prob_inn1_v1` | `2002-06-27` to `2023-12-23` (`2,844` matches) | `2024-01-08` to `2024-12-19` (`208` matches / `4,812` states) | `2025-01-05` to `2026-11-02` (`483` matches / `11,566` states) |
| `odi_la_female_score_inn1_v1` | `2007-01-22` to `2023-12-30` (`489` matches) | `2024-01-02` to `2024-12-27` (`103` matches / `2,430` states) | `2025-01-10` to `2026-10-28` (`221` matches / `5,318` states) |
| `odi_la_female_chase_win_v1` | `2007-01-22` to `2023-12-30` (`479` matches) | `2024-01-02` to `2024-12-27` (`103` matches / `2,132` states) | `2025-01-10` to `2026-10-28` (`119` matches / `2,521` states) |
| `odi_la_female_win_prob_inn1_v1` | `2007-01-22` to `2023-12-30` (`484` matches) | `2024-01-02` to `2024-12-27` (`103` matches / `2,430` states) | `2025-01-10` to `2026-10-28` (`220` matches / `5,283` states) |
| `test_fc_male_score_inn1_v1` | `2001-12-19` to `2023-12-26` (`2,353` matches) | `2024-01-03` to `2024-12-27` (`237` matches / `2,214` states) | `2025-01-03` to `2026-10-31` (`529` matches / `5,054` states) |
| `test_fc_male_outcome_3class_v1` | `2001-12-19` to `2023-12-26` (`2,373` matches) | `2024-01-03` to `2024-12-27` (`236` matches / `7,196` states) | `2025-01-03` to `2026-10-31` (`530` matches / `15,963` states) |
| `test_fc_female_insufficient_v1` | `2003-02-22` to `2023-12-31` (`18` matches) | `2024` (`3` matches) | `2025–2026` (`3` matches) — blocked |

---

## 3. Validation vs Held-Out Test Temporal Stability

Comparing Validation (`2024`) to unseen future Test (`2025–2026`) confirms zero severe temporal drift or overfit:

- **T20 Male Score Projection (`score_inn1`):** Val MAE `18.679` ($R^2 = 0.6080$) -> Test MAE `18.333` ($R^2 = 0.6459$)
- **T20 Male Chase Win (`chase_win`):** Val Brier `0.12170` (AUC `0.9113`, ECE `0.01985`) -> Test Brier `0.11038` (AUC `0.9270`, ECE `0.02258`)
- **T20 Female Chase Win (`chase_win`):** Val Brier `0.09870` (AUC `0.9405`, ECE `0.01313`) -> Test Brier `0.10465` (AUC `0.9338`, ECE `0.01834`)
- **ODI/LA Male Score Projection:** Val MAE `37.095` ($R^2 = 0.4029$) -> Test MAE `33.355` ($R^2 = 0.5827$)
- **ODI/LA Female Chase Win:** Val Brier `0.09880` (AUC `0.9374`, ECE `0.02035`) -> Test Brier `0.10700` (AUC `0.9326`, ECE `0.04960`)
- **Test/FC Male 3-Class Outcome:** Val Brier `0.52669` (Log Loss `0.87554`, Acc `57.35%`) -> Test Brier `0.55233` (Log Loss `0.92233`, Acc `56.27%`)

---

## 4. Stratified Backtest Breakdown (Competition Tier & Match Stage)

Held-out Test (`2025–2026`) performance improves monotonically as the innings progresses (`stage_early` -> `stage_middle` -> `stage_late`) across all formats, and generalizes cleanly across both `international` and `major_franchise` cricket:

| Model / Cohort | International (`test`) | Major Franchise (`test`) | Stage Early (`test`) | Stage Middle (`test`) | Stage Late (`test`) |
|---|---|---|---|---|---|
| `t20_male_score_inn1_v1` (MAE / $R^2$) | `19.269` / `0.6623` | `17.831` / `0.5966` | `25.909` / `0.3783` | `16.558` / `0.7411` | `10.223` / `0.8979` |
| `t20_male_chase_win_v1` (Brier / AUC) | `0.09471` / `0.9452` | `0.13040` / `0.9029` | `0.14800` / `0.8712` | `0.09927` / `0.9401` | `0.06200` / `0.9767` |
| `t20_female_score_inn1_v1` (MAE / $R^2$) | `16.643` / `0.6963` | `15.460` / `0.5934` | `23.692` / `0.4214` | `14.151` / `0.7910` | `8.414` / `0.9190` |
| `t20_female_chase_win_v1` (Brier / AUC) | `0.09832` / `0.9428` | `0.13741` / `0.8954` | `0.13910` / `0.8855` | `0.09413` / `0.9465` | `0.05736` / `0.9789` |
| `odi_la_male_score_inn1_v1` (MAE / $R^2$) | `34.545` / `0.5757` | — *(Domestic List-A + Int'l)* | `45.194` / `0.3647` | `30.651` / `0.6846` | `19.799` / `0.8283` |
| `odi_la_male_chase_win_v1` (Brier / AUC) | `0.13876` / `0.8835` | — *(Domestic List-A + Int'l)* | `0.17825` / `0.8196` | `0.13097` / `0.8991` | `0.09524` / `0.9460` |
| `odi_la_female_score_inn1_v1` (MAE / $R^2$) | `31.105` / `0.6251` | — | `42.109` / `0.2947` | `28.281` / `0.6455` | `18.434` / `0.8371` |
| `odi_la_female_chase_win_v1` (Brier / AUC) | `0.10700` / `0.9326` | — | `0.12806` / `0.9033` | `0.10004` / `0.9422` | `0.07429` / `0.9687` |
| `test_fc_male_score_inn1_v1` (MAE / $R^2$) | `79.742` / `0.5227` | — | `86.112` / `0.3178` | `48.258` / `0.6645` | `33.170` / `0.7755` |

---

## 5. Registry Governance & Promotion Rules

- Only models outperforming their format baseline on Validation/Test and meeting calibration gates receive `status = "approved"` and `is_active = True`.
- Every run records immutable training period, dataset provenance, hyperparameters, validation/test metrics, and known limitations in both `data/models/registry.json` and SQLite table `model_runs` (`data/app.db`).
- Re-running the full backtest pipeline (`.\.venv\Scripts\python.exe -m src.ml.backtest`) reproduces identical metrics deterministically.
