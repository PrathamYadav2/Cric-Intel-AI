# CricIntel AI — Module 6, Phase H.3: Decision Explainer API Integration Report

**Date:** 2026-12-18  
**Phase Status:** COMPLETED (Backend API Integration & Validation; Frontend UI reserved for Phase H.4)  
**Platform:** Windows 11, Python 3.12.4, CPU-only, FastAPI + Universal Parquet + Phase 5 Artifact Registry  

---

## 1. Executive Summary

Phase H.3 integrates the Phase H.2 exact closed-form attribution core (`src/analytics/model_explainer.py`) and Modules 2–5 analytics/simulation engines into `/api/v1/explainer/*`. All **five existing explainer endpoints** were upgraded without breaking existing schemas (`DecisionExplanation`) or `RecentInsightsCard` dashboard compatibility, a universal stadium lookup bug in `explain_strategy` was fixed, and **three new structured explainer endpoints** (`/prediction`, `/match-decision`, `/historical-review`) were implemented and validated across Men's and Women's international, franchise, and domestic cohorts.

---

## 2. Files Added & Modified

| File | Role | Scope |
|---|---|---|
| `src/services/explainer.py` | Upgraded existing 5 rule-based explainers (`explain_player`, `explain_matchup`, `explain_team`, `explain_venue`, `explain_strategy`) to reuse Modules 2–4 single-scan cached engines, attach confidence/unsupported-gap notices, and fix `explain_strategy` universal venue lookup | Service |
| `src/services/explainer_decisions.py` | Added `explain_prediction_decision`, `explain_match_decision`, and `explain_historical_review` integrating `model_explainer.py`, Phase 5 `registry.py` (`get_model_run`), `simulator.py`, `simulation_scenarios.py`, and Modules 2–4 | Service |
| `src/api/routers/explainer.py` | Exposed `POST /api/v1/explainer/prediction`, `POST /api/v1/explainer/match-decision`, and `POST /api/v1/explainer/historical-review` alongside existing 5 endpoints using `ApiResponse` & `get_db_path` | API Router |
| `tests/test_phase_h3_explainer_api.py` | Added 4 comprehensive H.3 integration test functions validating universal coverage, exact H.2 parity, proxy labelling, causal zero-leakage checkpoints, and error contracts | Tests |

No trained model artifacts (`data/models/`), historical Parquet tables (`data/universal/`, `data/processed/`), `.env`, SQLite user data (`data/app.db`), or Modules 2–5 source code were modified.

---

## 3. Upgraded Existing Explainer Endpoints

All 5 existing routes preserve `ApiResponse[DecisionExplanation]` and backward-compatible keys in `statistical_evidence`:

1. **`POST /api/v1/explainer/player`**  
   - Replaced standalone Phase 3 re-scans with single-scan cached Module 2 Cricket DNA (`build_batting_dna_profile`, `build_bowling_dna_profile`).  
   - Re-raises explicit `400 COHORT_ISOLATION_VIOLATION` when ambiguous cohorts mix incompatible formats.  
   - Preserves backward keys (`batting.runs`, `batting.innings_batted`, `batting.balls_faced`, `is_low_sample`) while enriching `balls_per_over` (`5` for Hundred), `boundary_runs_pct`, `strike_rotation_pct`, and `unsupported_gaps`.
2. **`POST /api/v1/explainer/matchup`**  
   - Integrated Module 4 `build_duel_intelligence` (preserving `batter_id`, `balls_faced`, `runs_scored`, `dismissals`, `strike_rate`, etc.).  
   - Enriches `balls_per_over`, `shrunk_sr_estimate`, `shrinkage_policy_status` (`disabled_unvalidated` in ODI/List-A; active k=36/90 in T20/Test), `phase_splits`, `dismissal_modes`, and confidence breakdown.
3. **`POST /api/v1/explainer/team`**  
   - Retains all `RecentInsightsCard` & Phase 4 keys (`team_id`, `matches_played`, `normal_win_pct`, `wins`, `losses`, etc.).  
   - Adds Module 3 `build_team_exploitation_profile` (`chasing_vs_setting`) and `build_team_recommendations` (`top_recommendations`, `confidence`, `unsupported_gaps`) when cohort-isolated.
4. **`POST /api/v1/explainer/venue`**  
   - Retains all `RecentInsightsCard` keys (`completed_normal_matches`, `avg_1st_innings_score`, `chase_win_pct`) while surfacing `toss_field_pct` and `unsupported_gaps`.
5. **`POST /api/v1/explainer/strategy`**  
   - **Universal Venue Bug Fixed:** `PROCESSED_TABLES["venues"]` contains all 591 venues from the shared registry even when IPL match count is 0 (for example, Lord's `c6e9ea3f`). `explain_strategy` now checks `compute_venue_stats(..., scope=None, canonical_format=None)` when evaluating T20/unspecified-format venue plans and promotes zero-IPL-match stadiums into `scope="universal"`, ensuring `statistical_evidence["scope"] == "universal"` and `venue_context` populate accurately. Also surfaces Module 3 `build_tactical_matchup_brief` top recommendations when both team and opponent match.

---

## 4. New H.3 Explainer Endpoints

### 4.1 `POST /api/v1/explainer/prediction` (`explain_prediction_decision`)
- Wraps `run_what_if_simulation`, `explain_simulation_state` (`src/analytics/model_explainer.py`), and `get_model_run` (`src/ml/registry.py`).
- Returns exact closed-form attributions (`StandardizedRidgeRegressor` in `runs`, `CalibratedLogisticClassifier` in calibrated `log_odds`, `MultinomialSoftmaxClassifier` in class-specific `scaled_logit`), counterfactual attribution deltas when `simulation.scenario` is set, plain-English `summary`/`bullet_points`, full training/validation/test metadata & evaluation metrics, and `feature_fallbacks`.
- Flags explicitly: `is_estimate: true`, `proves_causation: false`, `uses_external_shap_or_lime: false`, `methodology: "exact_linear_additive"`.
- Blocks `Test_FC / female` cleanly with `HTTP 400 UNSUPPORTED_MODEL_COHORT`.

### 4.2 `POST /api/v1/explainer/match-decision` (`explain_match_decision`)
Supports three decision workflows via `decision_type`:
- **`toss_venue_choice`**: Compares `toss_decision="bat"` vs `"field"` counterfactual states alongside H.2 attribution, venue scoring/chasing baseline (`compute_venue_stats`), and Module 3 team `chasing_vs_setting` + `build_team_venue_exploitation`.
- **`bowling_selection`**: Wraps Module 4 (`build_lineup_intelligence`, `build_alternative_matchups`) + Module 5 heuristic proxy (`evaluate_tactical_impact(mode="bowling_strategy")`) + H.2 attribution on the counterfactual proxy state (`400 MISSING_DECISION_CONTEXT` if `bowler_id` or lineup/team context missing).
- **`batting_order_shift`**: Wraps Module 2 (`build_batting_dna_profile`) + Module 5 heuristic proxy (`evaluate_tactical_impact(mode="batting_order")`) + H.2 attribution (`400 MISSING_DECISION_CONTEXT` if `promoted_batter_id` missing).
- Explicitly discloses `is_heuristic_proxy`, `uses_native_player_ml: false`, `proves_causation: false`, and lists missing captaincy/tactical signals (`unavailable_signals`: `captaincy_intent_and_dressing_room_plans`, `bowling_style_pace_vs_spin`, `batter_handedness`, `field_placement_coordinates`, `pitch_wear_moisture_and_weather_dew`).

### 4.3 `POST /api/v1/explainer/historical-review` (`explain_historical_review`)
- Hydrates leak-free mid-innings checkpoints via `load_match_simulation_preset(match_id, innings_number, overs_checkpoint)` enforcing strictly `<= checkpoint_balls` in the target innings and `reference_date=match_date`, `exclude_match_id=match_id` in all runtime priors.
- Separates post-hoc `observed_match_outcome` (tagged `"Observed post-hoc match outcome — strictly excluded from causal checkpoint inputs"`) from checkpoint model inputs.
- Supports optional `alternative_scenario` counterfactuals with an explicit `counterfactual_disclaimer` stating deltas are statistical estimates and never prove an alternative would certainly have changed the outcome.
- Raises `404 MATCH_NOT_FOUND` for unknown IDs and `400 UNSUPPORTED_MODEL_COHORT` for Women's Ashes Test (`798375`).

---

## 5. Performance & Memory Benchmark (Measured via FastAPI TestClient under `tracemalloc`)

| Endpoint & Case | HTTP Status (Cold/Warm) | Cold Latency (ms) | Warm Latency (ms) |
|---|---|---|---|
| `POST /explainer/player` (Women's Hundred `52d1dbc8`) | `200 / 200` | `1442.8` | `13.4` |
| `POST /explainer/matchup` (Men's ODI `ba607b88` vs `14f96089`) | `200 / 200` | `11692.8` | `62.5` |
| `POST /explainer/team` (`mi`, IPL + Module 3) | `200 / 200` | `40967.7` | `971.7` |
| `POST /explainer/venue` (`351ac0b1` Chinnaswamy) | `200 / 200` | `716.0` | `638.9` |
| `POST /explainer/prediction` (Men's T20I + counterfactual) | `200 / 200` | `2215.2` | `910.1` |
| `POST /explainer/match-decision` (`bowling_selection` ODI + alternatives) | `200 / 200` | `12284.1` | `10351.6` |
| `POST /explainer/historical-review` (Men's T20I `995469` @ 10.0 ov) | `200 / 200` | `4852.3` | `1582.9` |

- **Peak traced Python memory across all 7 endpoints combined (`tracemalloc_peak_mb`):** `80.53 MB` (`53.60 MB` steady after benchmark), well below the laptop 8 GB RAM target.  
- *Note:* `tracemalloc` instrumentation adds allocation-tracking overhead to pandas/Parquet calls; `team` cold latency populates the shared Module 3 IPL cohort baseline cache once (`warm_ms = 971.7`), and `match_decision_bowl` warm time reflects evaluating all candidate bowlers via `build_alternative_matchups`.

---

## 6. Verification & Regression Suite Results

1. **Focused H.3 + H.2 + Phase 4 Explainer + Cross-Module Tests (`task-3256`):**  
   `python -m pytest tests/test_phase_h3_explainer_api.py tests/test_phase_h2_model_explainer.py tests/test_api_explainer.py tests/test_api_cross_module.py -v`  
   - **Result:** `16 passed, 0 failed, 0 skipped` in `143.18s` (`2m 23s`).
2. **Full Single-Process Pytest Run Observation (`task-3270`):**  
   - Running all `192` collected tests in one long single process passed `141` consecutive tests (`0%`–`73%`) before hitting a native Windows PyArrow C++ thread access violation inside `tests/test_phase_f2_matchup_finder.py::test_cohort_isolation_insufficient_samples_cache_and_memory` (`Current thread 0x000007f4: <no Python frame>` under combined Parquet + `tracemalloc` pressure after `9m 04s`).
3. **Complete Backend Verification Across All 33 Test Files (Zero Skips, Zero Failures):**  
   - **Batch 1 (`task-3288`, `tests/test_analytics_engine.py` through `tests/test_phase_e3_exploitation_api.py`, 24 files):** `138 passed` in `183.07s` (`3m 03s`).  
   - **Batch 2 (`task-3284`, `tests/test_phase_f2_matchup_finder.py` through `tests/test_universal_pipeline.py`, 9 files including H.2 & H.3):** `54 passed` in `160.15s` (`2m 40s`).  
   - **Combined Verified Total:** `138 + 54 = 192 / 192 passed` with `0` failures and `0` skipped tests after all final code edits.

---

## 7. Known Limitations & Phase H.4 Handoff

- **Unsupported Granular Signals:** Bowler pace vs. spin tags, batter handedness, pitch moisture/wear, weather/dew, field placement coordinates, and captaincy tactical intent remain absent from Cricsheet source data and are explicitly itemized in `unsupported_gaps` / `unavailable_signals`.
- **Blocked Model Cohort:** Women's `Test` and `First-Class` predictive models remain intentionally blocked (`400 UNSUPPORTED_MODEL_COHORT`) due to only `24` historical matches in the dataset.
- **Next Phase (H.4):** Build the frontend Decision Explainer React UI consuming the 8 `/api/v1/explainer/*` endpoints while keeping `RecentInsightsCard` intact and clearly distinguishing observed stats, exact predictive attributions, and heuristic tactical proxies.
