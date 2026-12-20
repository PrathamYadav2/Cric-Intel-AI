# CricIntel AI — What-If Match Simulator Phase G.3 API Integration & Validation Report

**Phase:** G.3 — What-If Simulator API Integration & Validation  
**Date:** 2026-12-18  
**Scope:** Backend API contracts, universal cohort validation, scenario & duplicate handling, tactical proxy verification, causal leakage & data integrity checks, latency/memory benchmarks, and complete backend regression suite (`python -m pytest -v`). Zero frontend files, Phase 5 ML artifacts, Parquet datasets, or completed Modules 2, 3, and 4 were altered.

---

## 1. Audited & Hardened Edge Cases

Inspecting the G.2 simulator implementation against Phase G.3 validation requirements identified and resolved four backend edge-case issues:

1. **Duplicate Scenario Validation (`compare_what_if_scenarios`, `src/services/simulation_scenarios.py`):**
   - Duplicate trimmed, case-insensitive scenario names now fail fast with HTTP `400 DUPLICATE_SCENARIO`; blank scenario names fail with `400 INVALID_SCENARIO_NAME`.
   - Differently named scenarios with identical `WhatIfScenarioOverrides` tuples evaluate deterministically and emit an explicit warning (`"Scenario '<B>' duplicates the overrides of '<A>'."`).
2. **Chase Grid Axis Deduplication Transparency (`compute_chase_sensitivity_grid`, `src/services/simulation_scenarios.py`):**
   - Duplicate `target_values` or `remaining_balls_values` collapse to unique sorted grid axes while appending an explicit notice in `warnings` (`"Duplicate entries in target_values were collapsed."`).
3. **Probability Normalization Invariant (`predict_states_batch`, `src/services/simulator.py`):**
   - In limited-overs models (`score_inn1` + `win_prob_inn1` and `chase_win`), `bowling_team_win_probability` is derived from rounded `batting_team_win_probability` (`round(max(0.0, 1.0 - p_bat_r), 4)`) so `p_bat + p_bowl == 1.0` strictly without rounding drift.
   - In `Test_FC` 3-class predictions (`test_fc_male_outcome_3class_v1`), `draw_probability` is computed as `round(max(0.0, min(1.0, 1.0 - p_t1_r - p_t2_r)), 4)` so `team1_win_probability + team2_win_probability + draw_probability == 1.0` strictly to `1e-4`.
4. **Preset All-Out Prefix Walkback Safety (`load_match_simulation_preset`, `src/services/simulation_scenarios.py`):**
   - Extracted shared `_slice_strict_prefix(target_balls)` helper so walking back `cp_balls` when the 10th wicket falls on `cp_balls` preserves strict non-extra cutoff boundaries identical to the primary slice.

---

## 2. Verified API Endpoints & Sample Payloads

All endpoints wrap results in `ApiResponse[T]` (`{ data, meta, provenance }`) and return `ErrorResponse` (`{ error: { code, message, details } }`) on validation failures.

| Endpoint | Request / Params | Verified Success & Error Codes |
| :--- | :--- | :--- |
| `POST /api/v1/simulations/what-if` | `WhatIfSimulationRequest` (optional `scenario`) | `200`, `400 INVALID_OVERS`, `INVALID_BALLS_COUNT`, `INVALID_SCHEDULED_OVERS`, `INVALID_INNINGS_FOR_FORMAT`, `TARGET_RUNS_REQUIRED`, `TARGET_RUNS_FORBIDDEN_IN_INN1`, `INVALID_REFERENCE_DATE`, `CONFLICTING_FORMAT_FILTERS`, `CONFLICTING_COMPETITION_FILTERS`, `UNSUPPORTED_MODEL_COHORT` |
| `POST /api/v1/simulations/compare` | `{ baseline, scenarios[1..5] }` | `200` (with per-item `supported` / `unsupported` status), `400 EMPTY_SCENARIOS`, `SCENARIO_LIMIT_EXCEEDED`, `DUPLICATE_SCENARIO`, `INVALID_SCENARIO_NAME` |
| `POST /api/v1/simulations/chase-grid` | `{ baseline, target_values?, remaining_balls_values?, wickets_lost_override? }` | `200` (`<= 36` cells), `400 CHASE_GRID_LIMIT_EXCEEDED`, `EMPTY_CHASE_GRID_AXIS`, `INVALID_CHASE_GRID_TARGET`, `INVALID_CHASE_GRID_BALLS`, `CHASE_GRID_UNSUPPORTED_FORMAT`, `CHASE_GRID_REQUIRES_INNINGS_2` |
| `POST /api/v1/simulations/tactical-impact` | `{ baseline, mode: "bowling_strategy" \| "batting_order", ... }` | `200` (`is_heuristic_proxy: true`, `uses_native_player_ml: false`), `400 BOWLER_ID_REQUIRED`, `LINEUP_OR_TEAM_REQUIRED`, `PROMOTED_BATTER_REQUIRED`, `UNSUPPORTED_MODEL_COHORT` |
| `GET /api/v1/simulations/presets/{match_id}` | `innings_number?`, `overs_checkpoint?` | `200`, `404 MATCH_NOT_FOUND`, `400 UNSUPPORTED_MODEL_COHORT`, `INVALID_INNINGS_FOR_MATCH`, `INVALID_CHECKPOINT_OVERS`, `PRESET_DATA_UNAVAILABLE`, `PRESET_INNINGS_ALL_OUT` |

### Verified Sanitized Endpoint Output Snippets

**`POST /api/v1/simulations/compare` (`scenarios[0]` of 5):**
```json
{
  "name": "S1",
  "description": "runs +12, overs +0.3",
  "status": "supported",
  "error_code": null,
  "error_message": null,
  "is_estimate": true,
  "scenario_prediction": {
    "projected_score_mean": null,
    "projected_score_p25": null,
    "projected_score_p75": null,
    "batting_team_win_probability": 0.7083,
    "bowling_team_win_probability": 0.2917
  }
}
```

**`POST /api/v1/simulations/tactical-impact` (`bowling_strategy`, `A Zampa` vs `India` T20I):**
```json
{
  "is_heuristic_proxy": true,
  "uses_native_player_ml": false,
  "is_estimate": true,
  "projected_score_delta": -26.2,
  "batting_team_win_prob_delta": -0.2228
}
```

---

## 3. Universal Cohort Coverage Validation

Verified live preset extraction (`GET /api/v1/simulations/presets/{match_id}`) + simulation execution (`POST /api/v1/simulations/what-if`) across 13 representative universal cohorts plus strict rejection of Women's Test / First-Class:

| Cohort / League Tested | Match ID | Format | Gender | Balls/Over | Resolved Tier | Verified Result |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| International Men's T20I | `995469` | `T20I` | `male` | `6` | `international` | **PASS** (`p_bat + p_bowl == 1.0`) |
| Indian Premier League (IPL) | `981019` | `T20` | `male` | `6` | `major_franchise` | **PASS** |
| Big Bash League (BBL) | `897763` | `T20` | `male` | `6` | `major_franchise` | **PASS** |
| Syed Mushtaq Ali Trophy (Domestic T20) | `955069` | `T20` | `male` | `6` | `domestic` | **PASS** |
| Women's Premier League (WPL) | `1513703` | `T20` | `female` | `6` | `major_franchise` | **PASS** |
| The Hundred Men's Competition | `1521264` | `Hundred` | `male` | `5` | `major_franchise` | **PASS** (`5`-ball math + `balls_completed_override`) |
| The Hundred Women's Competition | `1521230` | `Hundred` | `female` | `5` | `major_franchise` | **PASS** (`5`-ball math + `balls_completed_override`) |
| Men's ODI | `997995` | `ODI` | `male` | `6` | `international` | **PASS** |
| Women's ODI | `962017` | `ODI` | `female` | `6` | `international` | **PASS** |
| Men's List-A (WCL Div 5) | `979845` | `List-A` | `male` | `6` | `international` | **PASS** |
| Women's List-A (Super50 Domestic) | `wi_212064` | `List-A` | `female` | `6` | `domestic` | **PASS** |
| Men's Test | `995455` | `Test` | `male` | `6` | `international` | **PASS** (`p_t1 + p_t2 + p_draw == 1.0`) |
| Men's First-Class | `997991` | `First-Class` | `male` | `6` | `international` | **PASS** (`p_t1 + p_t2 + p_draw == 1.0`) |
| **Women's Test / First-Class** | `798375` | `Test` / `First-Class` | `female` | `6` | Blocked | **BLOCKED (`400 UNSUPPORTED_MODEL_COHORT`)** (`24` Test matches; `0` FC) |

---

## 4. Data Integrity, Tactical Proxy & Causal Leakage Checks

- **Strict Causal Priors & Zero Future Leakage:**
  - `compute_causal_runtime_priors` filters historical archive matches strictly on `match_date_dt < ref_dt` and excludes `exclude_match_id` (`test_causal_features_zero_future_leakage_and_fallback_notices`).
  - `GET /api/v1/simulations/presets/995469` at `overs_checkpoint=10.0` (60 legal balls, innings 2) reconciles **exactly** with `data/universal/deliveries/format_group=T20/gender=male` prefix slice `<= 60` legal deliveries (`current_score`, `wickets_lost`, `recent_3ov_runs`, `recent_5ov_runs`, and `wickets_last_5_overs`), with `reference_date = "2016-09-09"` and `exclude_match_id = "995469"`.
- **Tactical Proxy Compliance:**
  - Both `bowling_strategy` (`build_bowler_vs_lineup`) and `batting_order` (`build_batting_dna_profile`, e.g., `E Perry` Women's T20I & `V Kohli` Men's T20I) set `is_heuristic_proxy = True`, `uses_native_player_ml = False`, `is_estimate = True`, and explicitly report `unsupported_gaps` covering `native_player_ml_features`, `pace_vs_spin_splits`, and `handedness_and_bowling_arm_splits`.
- **Artifact & Module Preservation:**
  - Verified via `git status --short data/models data/universal src/analytics frontend` and `git diff --name-only`: zero edits to trained Phase 5 `.json` models, `registry.json`, `priors_snapshot.json`, universal Parquet datasets, Modules 2–4 (`src/analytics/*`), or frontend code.

---

## 5. Test Results & Latency / Memory Benchmarks

### A. Focused Simulation Suite (`tests/test_phase_g3_simulator_api.py` + `test_phase_g2_simulator.py` + `test_phase5_predictive_and_simulator.py`)
```powershell
python -m pytest tests/test_phase_g3_simulator_api.py tests/test_phase_g2_simulator.py tests/test_phase5_predictive_and_simulator.py -v
```
- **Result:** **`26 passed, 1 warning in 8.96s`** (`0 failed`, `0 skipped`; `17` new G.3 parametrized/integration checks + `5` G.2 checks + `4` Phase 5 checks).

### B. Complete Backend Regression Suite
```powershell
python -m pytest -v
```
- **Result:** **`185 passed, 1 warning in 241.06s (0:04:01)`** (`0 failed`, `0 skipped` across all `31` backend test files; warning is upstream Starlette `BlockingPortal` deprecation).

### C. Cold / Warm Latency & Peak Traced Memory (`tracemalloc`, Windows 11 Intel i3-1215U / 8 GB RAM)

| Endpoint | Cold Latency | Warm Latency (5-run mean) | Peak Traced Memory |
| :--- | ---: | ---: | ---: |
| `POST /api/v1/simulations/what-if` | `1091.68 ms` | `75.30 ms` | `20.62 MB` |
| `POST /api/v1/simulations/compare` (5 scenarios) | `138.83 ms` | `73.52 ms` | `11.25 MB` |
| `POST /api/v1/simulations/chase-grid` (36 cells) | `150.07 ms` | `74.45 ms` | `11.24 MB` |
| `POST /api/v1/simulations/tactical-impact` | `1212.60 ms` | `175.23 ms` | `19.60 MB` |
| `GET /api/v1/simulations/presets/995469` | `92.29 ms` | `62.78 ms` | `0.61 MB` |

---

## 6. Known Limitations & Remaining Scope

1. **No Native Player-Level ML Features:** Approved Phase 5 models consume match scoreboard state and team/venue priors only; batting-order and bowling-allocation impacts remain clearly tagged heuristic proxies (`uses_native_player_ml: false`).
2. **Women's Test / First-Class Unsupported:** Blocked cleanly (`400 UNSUPPORTED_MODEL_COHORT`) due to sparse training history (`24` matches).
3. **Absent Delivery Physics Telemetry:** Cricsheet Parquet tables lack pace/spin type, handedness, bowling arm, live pitch deterioration, and weather/dew feeds (`unsupported_gaps`).
4. **Remaining Module 5 Phases:** **G.4** (`/what-if-simulator` React UI) and **G.5** (Final Module 5 E2E Integration & Validation) remain pending.
