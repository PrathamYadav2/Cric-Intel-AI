# CricIntel AI — What-If Match Simulator Phase G.5 Final Integration & Validation Report

**Phase:** G.5 — What-If Match Simulator Final Integration & Validation  
**Date:** 2026-12-18  
**Module Status:** **VALIDATED (Phases G.1–G.5 Complete)**  
**Scope:** End-to-end validation of `Module 5: What-If Match Simulator` spanning Phase 5 trained NumPy models (`14` active + `1` insufficient-data blocker), G.2/G.3 backend services & 5 API endpoints, G.4 `/what-if-simulator` React frontend, cross-module stability, raw Parquet calculation parity, latency/memory benchmarks, and live desktop/mobile browser E2E.

---

## 1. Confirmed Bug Found & Fixed During Phase G.5

During live browser E2E inspection of the Historical Match Preset drawer (`MatchSituationSection.tsx`), archive match rows displayed `"[object Object] vs [object Object]"` because `/api/v1/matches` returns `teams` as `MatchTeamSummary[]` objects (`{ team_id, canonical_team_name, raw_team_name, team_order }`) rather than `string[]`.

- **Fix Applied:** Added `formatMatchTeamsLabel()` in `frontend/src/api/simulationApi.ts` (using `canonical_team_name || raw_team_name || team_id` with string fallback), updated `fetchHistoricalMatchesForPreset()` search filtering & `MatchSituationSection.tsx` card labels, and updated `frontend/src/test/whatIfSimulator.test.tsx` to mock full `MatchTeamSummary[]` objects.
- **Post-Fix Verification:** Re-ran `npx.cmd tsc --noEmit`, `npm.cmd run build` (`8.65s`), `npx.cmd vitest run` (`29/29 passed`), and live `1440×900` browser check confirming archive cards render readable names (`India vs New Zealand`, etc.) and click-to-load `1539436` updates the checkpoint banner (`New Zealand vs India (2026-11-01 · 9 ov / 54 legal balls)`) and simulation cards cleanly.

---

## 2. Independent Raw Parquet / Preset / API Reconciliation

Independently sliced `data/universal/deliveries/format_group=<fg>/gender=<g>` strictly `<= checkpoint_balls` (`runs_total`, `wicket_count`, prior Test innings team totals) and compared against `GET /api/v1/simulations/presets/{match_id}` and `POST /api/v1/simulations/what-if`:

| Cohort / Competition | Match ID | Inn | `cp_balls` (`bpo`) | Parquet == API Score/Wkts | Model Fired | Prob Sum | Status |
| :--- | :--- | ---: | ---: | :--- | :--- | ---: | :--- |
| Men's `T20I` | `995469` | `2` | `60` (`6b`) | `99/3` == `99/3` | `t20_male_chase_win_v1` | `1.0000` | **PASS** |
| Women's `T20I` | `962023` | `2` | `48` (`6b`) | `38/3` == `38/3` | `t20_female_chase_win_v1` | `1.0000` | **PASS** |
| Men's `ODI` | `997995` | `2` | `90` (`6b`) | `67/2` == `67/2` | `odi_la_male_chase_win_v1` | `1.0000` | **PASS** |
| Women's `ODI` | `962017` | `1` | `120` (`6b`) | `63/4` == `63/4` | `odi_la_female_win_prob_inn1_v1` | `1.0000` | **PASS** |
| Men's `Test` (Multi-Inn) | `995455` | `3` | `150` (`6b`) | `87/3` == `87/3` (+ prior inn lead) | `test_fc_male_outcome_3class_v1` | `1.0000` | **PASS** |
| Men's `First-Class` | `997991` | `1` | `198` (`6b`) | `103/4` == `103/4` | `test_fc_male_outcome_3class_v1` | `1.0000` | **PASS** |
| Men's `Hundred` | `1521264` | `1` | `52` (`5b`) | `81/2` == `81/2` | `t20_male_win_prob_inn1_v1` | `1.0000` | **PASS** |
| Women's `Hundred` | `1521230` | `2` | `44` (`5b`) | `74/2` == `74/2` | `t20_female_chase_win_v1` | `1.0000` | **PASS** |
| `IPL` (`T20` Male) | `981019` | `2` | `60` (`6b`) | `112/0` == `112/0` | `t20_male_chase_win_v1` | `1.0000` | **PASS** |
| `BBL` (`T20` Male) | `897763` | `1` | `60` (`6b`) | `79/2` == `79/2` | `t20_male_win_prob_inn1_v1` | `1.0000` | **PASS** |
| `WPL` (`T20` Female) | `1513703` | `2` | `54` (`6b`) | `91/1` == `91/1` | `t20_female_chase_win_v1` | `1.0000` | **PASS** |
| Domestic `T20` (`SMAT`) | `955069` | `1` | `48` (`6b`) | `59/1` == `59/1` | `t20_male_win_prob_inn1_v1` | `1.0000` | **PASS** |
| **Women's `Test` (Insufficient)** | `798375` | — | — | Blocked (`24` matches) | `test_fc_female_insufficient_v1` | — | **HTTP 400 `UNSUPPORTED_MODEL_COHORT`** |

---

## 3. Model, Feature Alignment & Tactical Proxy Validation

- **All 14 Active Phase 5 Models Verified:** Invoked every `(format_group, gender, innings)` path and verified exact equality between `artifact["feature_names"]`, `metadata["feature_list"]`, and `registry.json["feature_list"]` across all `14/14` active JSON model artifacts (`t20_male_*`, `t20_female_*`, `odi_la_male_*`, `odi_la_female_*`, `test_fc_male_score_inn1_v1`, `test_fc_male_outcome_3class_v1`).
- **Causal Integrity:** Runtime priors enforce strict `match_date_dt < reference_date` filtering and exclude `exclude_match_id`; missing `wickets_last_5_overs` propagates `np.nan` for train-median imputation with explicit `feature_fallbacks` notices.
- **Tactical Proxy Reconciliation (`is_heuristic_proxy: true`, `uses_native_player_ml: false`, `is_estimate: true`):**
  - `bowling_strategy` (`A Zampa` `14f96089` vs `male_intl_india`, `T20I`): `POST /simulations/tactical-impact` matched `build_bowler_vs_lineup` identically (`238` legal balls, observed `7.87` RPO).
  - `batting_order` (`V Kohli` `ba607b88` Men's T20I & `BL Mooney` `52d1dbc8` Women's T20I): matched `build_batting_dna_profile` identically (`2,915` balls / `135.95` SR and `2,993` balls / `127.5` SR).

---

## 4. Complete Regression Suites & Performance Benchmarks

### A. Backend & Frontend Verification Suites
- **Complete Backend Regression (`python -m pytest -v`):** **`185 passed, 1 warning in 287.76s (0:04:47)`** across all `31` backend test files (`0 failed`, `0 skipped`; warning is upstream Starlette `BlockingPortal` deprecation).
- **TypeScript Check (`npx.cmd tsc --noEmit`):** **PASS** (`0` errors, post-fix).
- **Production Vite Build (`npm.cmd run build`):** **PASS** (`✓ built in 8.65s`, 2,083 modules, post-fix).
- **Complete Vitest Frontend Suite (`npx.cmd vitest run`):** **`7 passed (7)` test files | `29 passed (29)` tests in `17.45s`** (`0 failed`, `0 skipped`, post-fix).

### B. Latency & Memory Measurements (`tracemalloc`, Windows 11 Intel i3-1215U / 8 GB RAM)

| Endpoint / Workload | Cold Latency | Warm Latency (5-run mean) | Peak Traced Memory |
| :--- | ---: | ---: | ---: |
| `POST /api/v1/simulations/what-if` | `1169.07 ms` | `91.76 ms` | `20.62 MB` |
| `POST /api/v1/simulations/compare` (5 scenarios) | `142.05 ms` | `95.02 ms` | `11.25 MB` |
| `POST /api/v1/simulations/chase-grid` (36 cells) | `134.60 ms` | `91.27 ms` | `11.24 MB` |
| `POST /api/v1/simulations/tactical-impact` (`bowling_strategy`) | `1842.21 ms` | `276.46 ms` | `19.59 MB` |
| `GET /api/v1/simulations/presets/995469` | `157.73 ms` | `107.65 ms` | `0.61 MB` |

---

## 5. Cross-Module & Live Browser Verification (`http://127.0.0.1:5173`)

Verified live against FastAPI (`127.0.0.1:8000`):
- **Cross-Module Stability (`1440×900`):** Home Dashboard (`/`), Match Centre (`/match-centre`), Player Intelligence (`/player-intelligence`), Team Intelligence (`/team-intelligence`), and Matchup Finder (`/matchup-finder`) loaded with `0` console errors, `0` HTTP 4xx/5xx responses, and `0` horizontal overflow.
- **What-If Simulator (`1440×900` Desktop & `390×844` Mobile):** Verified all 7 sections (Historical Presets via archive click & ID lookup, 3-counterfactual Recharts comparison, 25-cell interactive Chase Grid clicking, Cricket DNA Batting Order Shift proxy for `V Kohli`, 15-entry Model Evidence & Registry table, Hundred 5-ball + Test 3-way controls, and Women's `Test` `UNSUPPORTED_MODEL_COHORT` blocking) with `0` console errors, `0` HTTP 4xx/5xx errors, and `0` horizontal overflow.
- **Inspected Host-Verified Screenshots:**
  - Desktop `1440×900` (`1539436` loaded preset & simulation cards): `C:/Users/pratham/.gemini/antigravity/brain/205f8932-030d-42b2-a8ce-7ceada614b41/browser_evidence/8a22aa11-2814-45b4-b5ec-1f9367dcc73c/final_step_12.png`
  - Mobile `390×844`: `C:/Users/pratham/.gemini/antigravity/brain/205f8932-030d-42b2-a8ce-7ceada614b41/browser_evidence/abf2e2f9-5f1e-42b2-a8ce-7ceada614b41/final_step_49.png`

---

## 6. Known Limitations & Unresolved Issues

- **Unresolved Critical Issues:** None.
- **Known Domain Boundaries (By Design):**
  1. Approved Phase 5 predictive models do not natively ingest player IDs, batting position, bowler over allocations, pace/spin type, handedness, or pitch/weather telemetry; Tactical Impact (`POST /api/v1/simulations/tactical-impact`) remains explicitly labelled `is_heuristic_proxy: true`, `uses_native_player_ml: false`.
  2. Women's `Test` / `First-Class` (`24` historical matches) remains blocked cleanly (`400 UNSUPPORTED_MODEL_COHORT`).
  3. All simulation outputs carry `"is_estimate": true` disclaimers distinguishing calibrated historical model estimates from deterministic match guarantees.
