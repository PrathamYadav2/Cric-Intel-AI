# CricIntel AI — What-If Match Simulator Phase G.2 Completion Report

**Phase:** G.2 — Simulation Engine Corrections & Expansion  
**Date:** 2026-12-18  
**Scope:** Backend Simulation Core & FastAPI Workflow Endpoints ONLY (No frontend UI edits, no Phase 5 model retraining, no alterations to Modules 2, 3, or 4)

---

## 1. Executive Summary

Phase G.2 resolves the six correctness, causal-integrity, and multi-scenario workflow gaps identified in `WHAT_IF_SIMULATOR_AUDIT.md` and `WHAT_IF_SIMULATOR_ARCHITECTURE.md`:

1. **Ball-Accurate Overs Arithmetic:** Replaced unsafe float subtraction/addition on cricket overs (`10.3 + 0.3` previously produced `10.6`) with exact integer legal-ball arithmetic (`_overs_to_legal_balls`, `_legal_balls_to_overs`, `apply_ball_delta`) supporting both 6-ball cricket (`10.3 + 0.3 -> 11.0`) and 5-ball Hundred (`10.4 + 0.1 -> 11.0`), plus `balls_completed_override` (`0..99` in Hundred; up to format `max_legal_balls`) and shortened-match `scheduled_overs`.
2. **Metadata-Driven Competition Tier Inference:** Removed the hardcoded `"major_franchise"` default in `WhatIfSimulationRequest`; added `resolve_competition_tier()` inferring `"international"` for `Test`/`ODI`/`T20I`, competition metadata / `"major_franchise"` for `Hundred`/franchise leagues, and `"domestic"` fallback for `First-Class`/`List-A` with explicit fallback notices.
3. **Causal Runtime Priors & Honest Feature Fallbacks:** Added strict `< reference_date` (`exclude_match_id` supported) causal calculation (`compute_causal_runtime_priors`) for `h2h_team_win_rate`, `h2h_team1_win_rate`, `recent5_win_rate`, team priors, and venue priors from `universal/matches.parquet` + `universal/innings.parquet`. When `wickets_last_5_overs` is omitted, `np.nan` is passed to the Phase 5 sklearn/custom predictors so each model uses its train-learned median (`self.medians`) and appends an explicit disclosure in `feature_fallbacks`, rather than copying an unrelated match statistic.
4. **Vectorized Multi-Scenario & Sensitivity Workflows (`src/services/simulation_scenarios.py`):**
   - `POST /api/v1/simulations/compare`: Baseline + up to 5 named counterfactual scenarios evaluated in one vectorized `predict_states_batch()` pass, reporting score/probability deltas and marking invalid counterfactuals individually as `status="unsupported"` with `error_code`/`error_message`.
   - `POST /api/v1/simulations/chase-grid`: Vectorized limited-overs `Target x Remaining Balls` sensitivity grid (up to `36` cells), rejecting `Test`/`First-Class` (`CHASE_GRID_UNSUPPORTED_FORMAT`) and non-chase states (`CHASE_GRID_REQUIRES_INNINGS_2`), and preserving Hundred 5-ball overs display.
   - `POST /api/v1/simulations/tactical-impact`: Transparent tactical strategy proxy combining Module 4 `build_bowler_vs_lineup` (`bowling_strategy`) and Cricket DNA `build_batting_dna_profile` (`batting_order`) with calibrated Phase 5 state simulation. Strictly tagged `is_heuristic_proxy: true`, `uses_native_player_ml: false`, `is_estimate: true`, plus `unsupported_gaps` disclosing absent native player ML, pace/spin, and handedness attributes.
   - `GET /api/v1/simulations/presets/{match_id}`: Non-leaky historical match checkpoint extractor reading deliveries strictly `<= checkpoint_balls` (`< match_date` priors, excluding `match_id`), while enforcing `UNSUPPORTED_MODEL_COHORT` for `Test_FC / female` (`24` matches).

---

## 2. Modified & Created Files

| File | Action | Purpose |
| :--- | :--- | :--- |
| `src/services/simulator.py` | Modified | Ball-unit overs math (`_overs_to_legal_balls`, `_legal_balls_to_overs`, `apply_ball_delta`), `balls_completed_override`, `scheduled_overs`, `resolve_competition_tier`, `compute_causal_runtime_priors`, honest `wickets_last_5_overs` `nan` imputation + `feature_fallbacks`, vectorized `predict_states_batch`. |
| `src/services/simulation_scenarios.py` | Created | G.2 orchestration & Pydantic contracts for `compare_what_if_scenarios`, `compute_chase_sensitivity_grid`, `evaluate_tactical_impact`, and `load_match_simulation_preset`. |
| `src/api/routers/simulations.py` | Modified | Registered `POST /simulations/compare`, `POST /simulations/chase-grid`, `POST /simulations/tactical-impact`, and `GET /simulations/presets/{match_id}` while preserving existing `/models`, `/models/{model_id}`, and `/simulations/what-if`. |
| `tests/test_phase_g2_simulator.py` | Created | 5 comprehensive test suites covering 6/5-ball boundaries, shortened overs, competition tier inference, causal date filtering & leakage prevention, batch endpoints/limits, tactical proxy flagging, and preset extraction. |
| `docs/reports/WHAT_IF_SIMULATOR_PHASE_G2_REPORT.md` | Created | This G.2 verification & architecture compliance report. |
| `docs/reports/FEATURE_COVERAGE_MATRIX.md` | Modified | Updated Row 5 to mark Phase G.2 Backend Complete and note remaining G.4/G.5 scope. |
| `docs/development/DEVELOPMENT_ROADMAP.md` | Modified | Updated Active Module Roadmap for Module 5 Phase G.2 completion. |

---

## 3. API Endpoints & Error Contracts

| Method & Path | Envelope `data` Model | Validation / Guardrails |
| :--- | :--- | :--- |
| `POST /api/v1/simulations/what-if` | `WhatIfSimulationResponse` | Existing endpoint preserved; now outputs `competition_tier`, `balls_per_over`, `feature_fallbacks`; rejects invalid fractional balls (e.g. `10.5` in Hundred, `10.6` in T20) with `400 INVALID_OVERS`. |
| `POST /api/v1/simulations/compare` | `CompareScenariosResponse` | Rejects `0` scenarios (`400 EMPTY_SCENARIOS`) and `> 5` scenarios (`400 SCENARIO_LIMIT_EXCEEDED`); per-scenario constraint errors return `status="unsupported"` cleanly. |
| `POST /api/v1/simulations/chase-grid` | `ChaseGridResponse` | Rejects `> 36` cells (`400 CHASE_GRID_LIMIT_EXCEEDED`), empty axes (`400 EMPTY_CHASE_GRID_AXIS`), red-ball formats (`400 CHASE_GRID_UNSUPPORTED_FORMAT`), and non-innings-2 states (`400 CHASE_GRID_REQUIRES_INNINGS_2`). |
| `POST /api/v1/simulations/tactical-impact` | `TacticalImpactResponse` | Always includes `is_heuristic_proxy: true`, `uses_native_player_ml: false`, `heuristic_notice`, `supporting_evidence`, and `unsupported_gaps`. |
| `GET /api/v1/simulations/presets/{match_id}` | `MatchSimulationPresetResponse` | Supports `innings_number` (`1..4`) and `overs_checkpoint`; returns `404 MATCH_NOT_FOUND` on unknown ID, `400 UNSUPPORTED_MODEL_COHORT` for `Test_FC female`, and `400 PRESET_DATA_UNAVAILABLE` if no standard innings exist. |

---

## 4. Test Execution & Regression Results

### A. Focused Simulation Suite (`tests/test_phase_g2_simulator.py` + `tests/test_phase5_predictive_and_simulator.py`)
Command:
```powershell
python -m pytest tests/test_phase_g2_simulator.py tests/test_phase5_predictive_and_simulator.py -v
```
Result: **`9 passed, 1 warning in 22.16s`** (`0 failed`, `0 skipped`; warning is upstream Starlette `BlockingPortal` deprecation).

Covered Phase G.2 test cases:
1. `test_ball_arithmetic_six_and_five_ball_boundaries` — verified `10.3 + 0.3 == 11.0` (T20 6-ball), `10.4 + 0.1 == 11.0` (Hundred 5-ball), invalid `.5` in Hundred / `.6` in T20 rejection, `balls_completed_override` (`0..99` vs `>= 100` rejection), and `balls_delta`.
2. `test_shortened_matches_and_competition_tier_inference` — verified `scheduled_overs` shortened T20/ODI bounds & rejection when `overs_completed > scheduled_overs`, plus tier resolution across `Test`/`ODI`/`T20I` (`international`), `Hundred`/IPL/BBL/WPL (`major_franchise`), and `First-Class`/`List-A` (`domestic`).
3. `test_causal_features_zero_future_leakage_and_fallback_notices` — verified strict `< reference_date` filtering so future H2H/recent matches do not shift historical simulation priors, and confirmed `feature_fallbacks` reports when `wickets_last_5_overs` uses train-median imputation.
4. `test_compare_and_chase_grid_endpoints_and_limits` — verified `/compare` (`> 5` rejected with `SCENARIO_LIMIT_EXCEEDED`, invalid counterfactual marked `unsupported` alongside valid ones), `/chase-grid` (`> 36` rejected with `CHASE_GRID_LIMIT_EXCEEDED`, Hundred 5-ball `overs_remaining_display`, Test red-ball rejection).
5. `test_tactical_impact_heuristic_proxy_and_presets` — verified `/tactical-impact` returns `is_heuristic_proxy=True`, `uses_native_player_ml=False`, and `unsupported_gaps` without inventing pace/spin or LHB/RHB data; verified `/presets/{match_id}` extracts strictly `<= checkpoint_balls` with `exclude_match_id` and blocks `Test_FC female` (`400 UNSUPPORTED_MODEL_COHORT`).

### B. Complete Backend Regression Suite (`python -m pytest -v`)
Command:
```powershell
python -m pytest -v
```
Result: **`168 passed, 1 warning in 200.72s (0:03:20)`** (`0 failed`, `0 skipped` across all `30` backend test files, covering Phases 1–5, Match Centre Live Backend A/B/B.2, Cricket DNA D.1–D.3, Opponent Exploitation E.2–E.3, Tactical Matchup Finder F.2–F.3, and What-If Simulator G.2).

---

## 5. Performance & Memory Measurements (`tracemalloc`, Windows 11 Intel i3-1215U / 8 GB RAM)

| Endpoint / Workload | Cold Latency | Warm Latency | Peak Traced Memory |
| :--- | ---: | ---: | ---: |
| `POST /api/v1/simulations/what-if` | `1137.4 ms` | `86.63 ms` | `20.63 MB` |
| `POST /api/v1/simulations/compare` (3 scenarios) | `148.1 ms` | `75.31 ms` | `11.25 MB` |
| `POST /api/v1/simulations/chase-grid` (25 cells) | `149.9 ms` | `79.04 ms` | `11.24 MB` |
| `POST /api/v1/simulations/tactical-impact` (`bowling_strategy`) | `1620.5 ms` | `220.25 ms` | `19.60 MB` |
| `GET /api/v1/simulations/presets/995469` | `90.9 ms` | `67.95 ms` | `0.61 MB` |

All endpoints execute comfortably inside interactive CPU budgets and well within an 8 GB RAM footprint.

---

## 6. Known Limitations & Next Phase Scope

1. **No Native Player-Level Features in Phase 5 Models:** The 14 active Phase 5 predictive models consume match-state and causal team/venue priors only. `POST /api/v1/simulations/tactical-impact` therefore operates as an explicitly labelled heuristic proxy layered over Module 4 and Cricket DNA evidence (`is_heuristic_proxy: true`, `uses_native_player_ml: false`).
2. **Women's Test / First-Class Unsupported:** `Test_FC / female` remains blocked with HTTP `400 UNSUPPORTED_MODEL_COHORT` due to insufficient historical volume (`24` matches).
3. **Absent Delivery-Level Physics Attributes:** Source Cricsheet Parquet tables lack pace/spin classification, bowler arm, batter handedness, pitch telemetry, and live weather. These remain surfaced in `unsupported_gaps`.
4. **Pending Phases:** Frontend UI implementation (`G.4` `/what-if-simulator`) and final end-to-end validation (`G.5`) remain pending and are outside Phase G.2 scope.
