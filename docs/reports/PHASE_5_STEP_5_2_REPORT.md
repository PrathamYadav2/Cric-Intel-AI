# Phase 5 — Step 5.2 Report: Causal Feature Pipeline & Chronological Split Builder

**Status:** Completed (No models trained yet; Step 5.3 ready)  
**Environment:** Windows 11, Python 3.12.4 (`.venv`), Intel Core i3-1215U, 8 GB RAM (7.73 GB usable), CPU-only (`numpy==2.5.5`, `pandas==3.1.2`, `pyarrow==26.0.1`)

---

## 1. Files Created

| File | Purpose |
|---|---|
| `src/ml/__init__.py` | Public exports for chronological splits and causal feature builders |
| `src/ml/splits.py` | Match-grouped chronological splitter, anomaly/Super Over filtering, walk-forward CV fold builder, and split integrity checks |
| `src/ml/features.py` | Strictly causal `< match_date` venue/team prior builder, pre-delivery scoreboard & rolling 3/5-over run-rate features, and domain/leakage validators |
| `tests/test_ml_splits.py` | 5 unit & integration tests covering chronological boundaries, Super Over/D/L filtering, walk-forward folds, and real IPL dataset splits |
| `tests/test_ml_features.py` | 4 unit & integration tests covering doubleheader/future leakage isolation, rolling run rates, chase math, domain validation, and real IPL pipeline execution |

*(No Phase 1–4 files, canonical Parquet tables, or `data/app.db` were modified.)*

---

## 2. Split Counts by Match and Season

Using `assign_chronological_splits()` with `clean_decided_only=True` and `exclude_super_over=True` on `data/processed/` (`1,243` total matches -> `1,185` clean completed normal 20-over decided matches; `285,001` normal deliveries):

### Summary by Split
| Split | Seasons | Date Range | Clean Decided Matches |
|---|---:|---|---:|
| `train` | 16 (`2007/08`–`2023`) | `2008-04-18` to `2023-05-26` | 977 |
| `val` | 1 (`2024`) | `2024-03-22` to `2024-05-26` | 70 |
| `test` | 2 (`2025`–`2026`) | `2025-03-22` to `2026-05-31` | 138 |
| **Total** | **19** | **`2008-04-18` to `2026-05-31`** | **1,185** |

### Season Breakdown (`BY_SEASON`)
- **`train` (977):** `2007/08`: 54, `2009`: 53, `2009/10`: 59, `2011`: 69, `2012`: 73, `2013`: 73, `2014`: 57, `2015`: 52, `2016`: 56, `2017`: 57, `2018`: 57, `2019`: 57, `2020/21`: 56, `2021`: 59, `2022`: 74, `2023`: 71.
- **`val` (70):** `2024`: 70.
- **`test` (138):** `2025`: 68, `2026`: 70.

---

## 3. Feature Definitions & Formulas

### 3.1 Live Pre-Delivery State Features (`src/ml/features.py`)
Computed strictly **before** delivery $k$ (`1 .. k-1` inside the same innings, zero future-delivery peeking):
- `current_runs` ($R_{\text{before}}$): Cumulative `runs_total` strictly prior to delivery $k$.
- `legal_balls_completed` ($L_{\text{before}}$): Cumulative `is_legal_delivery` strictly prior to delivery $k$ (`0..120`).
- `overs_completed_decimal`: $\lfloor L_{\text{before}} / 6 \rfloor + (L_{\text{before}} \bmod 6) \times 0.1$.
- `wickets_lost` ($W_{\text{before}}$): Cumulative `is_wicket` (excluding `retired hurt`) strictly prior to delivery $k$.
- `balls_remaining`: $\max(0, 120 - L_{\text{before}})$; `wickets_in_hand`: $\max(0, 10 - W_{\text{before}})$.
- `current_run_rate`: $\frac{R_{\text{before}}}{L_{\text{before}} / 6}$ when $L_{\text{before}} > 0$, else `NaN`.
- `runs_last_3_overs`, `recent_3ov_run_rate`: Runs scored since legal delivery $\max(0, L_{\text{before}} - 18)$ divided by $\min(L_{\text{before}}, 18) / 6$ (else `NaN` when $L_{\text{before}} == 0$).
- `runs_last_5_overs`, `recent_5ov_run_rate`, `wickets_last_5_overs`: Same causal legal-ball window using $\max(0, L_{\text{before}} - 30)$ legal balls.
- `season_start_year` & `is_impact_player_era`: `1` if `season_start_year >= 2023`, else `0`.

### 3.2 Chase Features (`innings_number == 2` only)
- `target_runs`: Chasing target from `innings.parquet` (`NaN` in 1st innings).
- `runs_remaining`: `target_runs - current_runs` (`NaN` when no target exists).
- `required_run_rate`: $\frac{\text{runs\_remaining} \times 6}{\text{balls\_remaining}}$ when `target_runs` exists and `balls_remaining > 0`, else `NaN`.
- `run_rate_diff`: `current_run_rate - required_run_rate` (`NaN` when either is `NaN`).

### 3.3 Causal Historical Priors (`match_date < current_match_date`)
Aggregated by `(entity, match_date)` first, then shifted strictly by 1 distinct prior date so same-day doubleheaders never see each other:
- `venue_prior_matches`, `venue_hist_inn1_avg`, `venue_hist_chase_win_rate`: Shrunk with $m = 5$ matches (`MIN_VENUE_COMPLETED_MATCHES`) toward causal global mean (`< match_date`).
- `batting_team_prior_matches`, `batting_team_hist_win_rate`, `batting_team_hist_rr`, `bowling_team_prior_matches`, `bowling_team_hist_win_rate`, `bowling_team_hist_econ`: Shrunk with $m = 10$ match-equivalents ($m \times 110$ balls for rates) toward causal league priors (`< match_date`).

---

## 4. Leakage Prevention Safeguards

1. **Match-Grouped Splitting (`splits.py`):** Splits operate purely on unique `match_id`, `split_deliveries_by_match()` checks `groupby("match_id")["split"].nunique() == 1`, and `validate_split_integrity()` verifies `max(train.date) < min(val.date) < min(test.date)`.
2. **Same-Day Doubleheader Isolation (`features.py`):** IPL has `296` duplicate match dates across `1,243` matches; grouping by `match_date_dt` prior to shifting enforces strict `< match_date_dt`, verified via `historical_cutoff_max_date < match_date_dt` assertions.
3. **Intra-Innings Causality:** `_compute_innings_causal_states()` computes pre-delivery prefix sums (`1..k-1`), verified by counterfactual tests mutating future deliveries and future matches without altering earlier predictions.
4. **Forbidden Post-Match List (`FORBIDDEN_FEATURE_COLUMNS`) & Separation:** `extract_features_and_target()` blocks `target_col` and all post-match fields (`winner_team_id`, `win_by_runs`, `win_by_wickets`, `outcome_method`, `outcome_result`, `eliminator_team_id`, `player_of_match_id`, `final_total_runs`, etc.) from entering feature matrices `X`.
5. **Super Over & Anomaly Separation:** Super Overs (`is_super_over == True`) are excluded by default; `D/L`, abandoned, shortened, and tied matches are separated via `classify_modelling_matches()`.

---

## 5. Missing Data Handling

Missing values are **never silently filled with arbitrary constants**:
- **`current_run_rate`, `recent_3ov_run_rate`, `recent_5ov_run_rate`:** Explicitly `NaN` when `legal_balls_completed == 0` (`2,524` deliveries across `285,001` rows, covering ball 1 of every innings plus wides/no-balls before ball 1).
- **`target_runs`, `runs_remaining`, `required_run_rate`, `run_rate_diff`:** Explicitly `NaN` for all `147,114` 1st-innings deliveries where no target exists (`validate_feature_frame()` fails if `required_run_rate` is ever non-null without a target).
- **Historical Priors (`venue_hist_*`, `batting_team_hist_*`, `bowling_team_hist_*`):** Explicitly `NaN` only on the very first IPL match day (`225` deliveries on `2008-04-18`) where `global_prior_matches == 0`; thereafter, rare entities (`< 5` venues or new teams) shrink deterministically toward the causal global baseline using empirical Bayes shrinkage.
- **Invalid Input Rejections:** `validate_match_dates()` raises `ValueError` on missing/invalid `match_date`; `validate_feature_frame()` raises `FeatureValidationError` on `inf/-inf`, negative runs, `legal_balls_completed > 120`, or `wickets_lost` outside `[0, 10]`.

---

## 6. Test Results

1. **Focused Step 5.2 Tests:**
   - Command: `.\.venv\Scripts\python.exe -m pytest tests/test_ml_splits.py tests/test_ml_features.py -v`
   - Result: **`9 passed in 16.55s`** (`5` in `test_ml_splits.py`, `4` in `test_ml_features.py`; `0` failed, `0` skipped).
2. **Full Repository Test Suite:**
   - Command: `.\.venv\Scripts\python.exe -m pytest -v`
   - Result: **`82 passed, 1 warning in 43.19s`** (`0` failed, `0` skipped; includes Phase 2 `12`, Phase 3 `6`, Phase 4 `55`, and Phase 5.2 `9` tests).
   - Non-blocking warning: `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`

---

## 7. Runtime & Memory Observations

Measured directly on the real IPL dataset (`285,001` clean deliveries across `1,185` matches) on local CPU:
- `assign_chronological_splits()`: **`0.214 s`**
- `load_causal_feature_inputs()` (column-pruned): **`0.107 s`**
- `build_match_level_features()` (`1,243` rows): **`0.479 s`**
- `build_delivery_state_features()` (`285,001` rows × `59` columns): **`121.92 MB`** resulting DataFrame RAM, **`245.08 MB`** peak traced Python memory under `tracemalloc` (`46.550 s` with `tracemalloc` overhead; full real-data end-to-end tests complete in `< 16.55s` without `tracemalloc`).

---

## 8. Known Limitations

- Cricsheet lacks pitch reports, dew/weather, pre-match Playing XI, bowling style (`pace`/`spin`), and batter handedness; these remain intentionally absent rather than fabricated.
- Same-day doubleheader isolation (`< match_date_dt`) means Match 2 on a doubleheader day does not use venue conditions from Match 1 earlier that same afternoon (conservative choice to prevent timestamp/clock ambiguity in Cricsheet dates).
- Real IPL `match_id = 419155` contains `121` legal deliveries (`has_miscounted_overs == True`); pre-delivery `legal_balls_completed` reaches `120` (valid) while `balls_remaining` clamps safely at `0`.

---

## 9. Readiness for Step 5.3

Step 5.2 satisfies all readiness criteria for **Step 5.3 (Baseline Models & Chronological Backtest Harness)**:
- Chronological splits (`train`: 977, `val`: 70, `test`: 138) and walk-forward folds are locked and tested.
- Leakage-free pre-match and ball-by-ball feature matrices (`X, y`) validate cleanly with zero target/post-match contamination and low RAM footprint (`~122 MB`).
