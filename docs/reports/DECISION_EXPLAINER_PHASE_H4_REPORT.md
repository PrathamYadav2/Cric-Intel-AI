# CricIntel AI — Module 6, Phase H.4: AI Cricket Decision Explainer Frontend & Latency Investigation Report

**Date:** 2026-12-18  
**Phase Status:** COMPLETED (Frontend UI Integration, Explainer Latency Optimization & Browser E2E Validation; Phase H.5 reserved for final cross-module parity sign-off)  
**Routes:** `/ai-predictions` (active in sidebar & Quick Tools) and `/decision-explainer`  
**Platform:** React 18 + TypeScript + Vite 6 + Tailwind CSS + Recharts + FastAPI  

---

## 1. Executive Summary

Phase H.4 delivers the interactive **AI Decision Explainer & Evidence Attribution** React interface connected to all eight backend endpoints (`/api/v1/explainer/*`), preserves the locked Home Dashboard (`QuickToolsCard` & `RecentInsightsCard`) without visual changes, and investigates + eliminates the H.3 warm latency bottleneck on `POST /api/v1/explainer/match-decision` inside Explainer-owned code (`src/services/explainer_decisions.py`).

---

## 2. Files Added & Modified

| File | Role | Layer |
|---|---|---|
| `src/services/explainer_decisions.py` | Added bounded Explainer-owned `@lru_cache` evidence wrappers, optional `include_alternatives` flag, and fixed `matches_played.value` formatting in `toss_venue_choice` | Backend Service |
| `frontend/src/types/api.ts` | Extended `DecisionExplanation` with `confidence` & `unsupported_gaps`; added complete H.3 TypeScript contracts for `/prediction`, `/match-decision`, `/historical-review`, `/player`, `/matchup`, `/team`, `/venue`, and `/strategy` | Frontend Types |
| `frontend/src/api/explainerApi.ts` | Added bounded 32-entry LRU API client wrapping all 8 `/api/v1/explainer/*` POST routes | Frontend API Client |
| `frontend/src/components/explainer/ExplainerShared.tsx` | Built `ObservedBadge`, `ExactAttributionBadge`, `ConfidenceProvenanceBar`, `BulletNarrativeCard`, Recharts diverging `ContributionWaterfallChart`, `CounterfactualDeltaCard`, `LimitationsAndGapsPanel`, and `ExplainerErrorCard` (`UNSUPPORTED_MODEL_COHORT`) | UI Components |
| `frontend/src/components/explainer/PredictionExplainPanel.tsx` | Section 6: Format/gender-aware prediction explainer, baseline vs. counterfactual controls, exact attribution waterfalls, model metadata, and blocked-cohort guard | UI Component |
| `frontend/src/components/explainer/MatchDecisionPanel.tsx` | Section 7: `toss_venue_choice`, `bowling_selection`, and `batting_order_shift` workflows with explicit `Heuristic Proxy` tags, ranked alternatives, and `unavailable_signals` | UI Component |
| `frontend/src/components/explainer/HistoricalReviewPanel.tsx` | Section 8: Universal match search, checkpoint controls, causal cutoff guardrails, separated pre-outcome vs. observed post-hoc outcome cards, and counterfactual disclaimer | UI Component |
| `frontend/src/components/explainer/PlayerAndMatchupPanels.tsx` | Sections 1 & 2: Player Diagnosis (Cricket DNA batting/bowling & 5b/ov Hundred) and Matchup Explanation (Observed H2H vs. EB Shrunk SR est., dismissal modes, phase chart) | UI Components |
| `frontend/src/components/explainer/TeamVenueStrategyPanels.tsx` | Sections 3, 4 & 5: Team Exploitation (`chasing_vs_setting`, recommendations, phase chart), Venue Benchmarks (`toss_field_pct`, bat/chase splits), and Strategy Plan Explorer (`/strategy/plans`) | UI Components |
| `frontend/src/pages/DecisionExplainerPage.tsx` | Main 8-tab page shell (`?tab=` URL state, epistemic legend, shared catalog bootstrap) | Frontend Page |
| `frontend/src/App.tsx` | Wired `<DecisionExplainerPage />` to `/ai-predictions` and `/decision-explainer` | Routing |
| `frontend/src/config/navigation.ts` | Marked `ai-predictions` (`isReady: true`) with updated Decision Explainer summary | Navigation |
| `frontend/src/test/decisionExplainer.test.tsx` | Added Vitest unit & integration suite covering client LRU cache, all 8 tabs, blocked Women's Test banner, and error/retry flow | Frontend Tests |

---

## 3. Match-Decision Latency Investigation (`POST /explainer/match-decision`)

### 3.1 Measured Stage Breakdown (Unoptimized H.3 Baseline)
Profiling `explain_match_decision(decision_type='bowling_selection', bowler_id='14f96089', batter_ids=['ba607b88'])` without `tracemalloc` (`task-3326` & `task-3339`):
1. `evaluate_tactical_impact` (warm): **`126.0 ms`**
2. `explain_simulation_state` (warm): **`187.1 ms`**
3. `build_lineup_intelligence` (warm): **`1,093.0 ms`** — recomputed full `build_bowler_vs_lineup` + batter matchup summaries despite immutable player/format/phase parameters.
4. `build_alternative_matchups` (warm): **`4,399.1 ms`** (`1,190.2 ms` standalone without `candidate_team_id`, **`8,425.1 ms`** standalone when `candidate_team_id='male_intl_australia'` triggered `resolve_team_active_players` + separate batch context scan across ODI team bowlers).
5. **Root Cause Confirmed:** `build_alternative_matchups` and `build_lineup_intelligence` in Module 4 had no warm read-through cache across repeated calls or live scoreboard tweaks (e.g., adjusting `overs_completed`, `allocated_overs`, `current_score`, or `wickets_lost`), causing `10,351.6 ms` warm latency under `tracemalloc` in H.3.

### 3.2 Explainer-Owned Optimization & Before/After Benchmarks
Without modifying Modules 2–5, bounded `@lru_cache` wrappers were added inside `src/services/explainer_decisions.py` for immutable historical read-only sub-lookups (`_cached_lineup_intelligence`, `_cached_alternative_matchups`, `_cached_venue_stats`, `_cached_team_exploitation`, `_cached_team_venue_exploitation`, `_cached_team_name_map`), plus optional `include_alternatives: bool = True` on `MatchDecisionExplainRequest`.

Measured under the exact same `tracemalloc` benchmark setup:

| Scenario (`bowling_selection`, ODI `14f96089` vs `ba607b88`) | Before (H.3) | After (H.4) | Improvement |
|---|---|---|---|
| **Cold request** | `12,284.1 ms` | **`4,535.7 ms`** | `2.7×` faster |
| **Warm identical request** | `10,351.6 ms` | **`313.5 ms`** | **`33.0×` faster** |
| **Warm scoreboard/overs tweak** | `~10,351.6 ms` | **`257.1 ms`** | **`40.3×` faster** |
| **Peak `tracemalloc` Python RAM** | `80.53 MB` (7-route run) | **`44.26 MB`** | Within laptop budget |

---

## 4. Verification Results

### 4.1 Frontend Tests & Production Build (`task-3438`)
- **TypeScript + Vite Production Build (`npm.cmd run build` -> `tsc -b && vite build`):** **PASSED** in `11.84s` (`2,091` modules; `dist/assets/index-CWTKGMR2.js` `631.30 kB`).
- **Vitest Suite (`npm.cmd test -- --maxWorkers=2`):** **8 / 8 test files passed, 32 / 32 tests passed** (`40.02s`), including `decisionExplainer.test.tsx` (`3/3`, `1893 ms`), `dashboard.test.tsx` (`5/5`, `2930 ms`), `whatIfSimulator.test.tsx`, `matchupFinder.test.tsx`, `exploitation.test.tsx`, `playerIntelligence.test.tsx`, `matchCentre.test.tsx`, and `matchCentreLive.test.tsx`. *(Note: default unconstrained 8-worker execution hit 5000ms timeouts on full-router renders due to i3-1215U worker contention; bounding to `--maxWorkers=2` runs all 32 tests deterministically with 0 skips/failures.)*

### 4.2 Backend Explainer Regression After Final Service Edit (`task-3472`)
- **Command:** `python -m pytest tests/test_phase_h3_explainer_api.py tests/test_phase_h2_model_explainer.py tests/test_api_explainer.py tests/test_api_cross_module.py -v`
- **Result:** **`16 passed, 0 failed, 0 skipped`** in `56.87s`.

### 4.3 Live Desktop & Mobile Browser E2E Verification (`browser` subagent `dde5eebb-c962-4b55-9a45-5ec69e673c5a`)
- **Origin Verified:** `http://127.0.0.1:5173` backed by FastAPI `127.0.0.1:8000` (`blocked_origins: none`).
- **Console Errors & HTTP Errors:** `0` console errors and `0` HTTP `>= 400` responses across Home Dashboard and all 8 `/ai-predictions` workflows.
- **UI & Cohort Checks Observed Live:**
  - Home Dashboard rendered **Recent Insights** and **Quick Tools** intact.
  - **Prediction:** T20 (`62.8%`), Women's Hundred (`5-ball overs` pill, `63.7%`), blocked Women's Test (`UNSUPPORTED_MODEL_COHORT` card), and T20I (`52.1%`, `+40.34 pp` counterfactual) rendered cleanly with `ContributionWaterfallChart` & `CounterfactualDeltaCard`.
  - **Match Decision:** `Toss & Venue Choice` (`70.0%` vs `69.5%`), `Bowling Selection (Proxy)` (`Heuristic Proxy · Not Native Player ML`, `JR Hazlewood`/`GJ Maxwell`/`MA Starc` alternatives, `unavailable_signals`), and `Batting Order Shift (Proxy)` (`BL Mooney` `734` runs / `570b` in Women's Hundred `5-ball overs`) rendered cleanly. *(Live inspection caught `TeamRecordMetrics.matches_played` printing Pydantic repr in one bullet; immediately fixed via `int(t_prof.record_summary.matches_played.value or 0)` in `src/services/explainer_decisions.py` and re-verified via `task-3472`.)*
  - **Historical Review:** Match `995469` loaded cleanly separating **Pre-Outcome Checkpoint State** (`Australia 99/3 at 10.0 ov`) from **Observed Post-Hoc Outcome** (`Australia won by 4 wickets`).
  - **Player, Matchup, Team, Venue & Strategy:** All 5 rendered cleanly (`Strategy` surfaced the graceful empty-state notice when `data/app.db` had no saved plans).
- **Responsive Overflow Checks:**
  - Desktop (`1280px` / `1273.6px` rendered width): `0px` horizontal overflow via bounding-box & `mouse.wheel(600, 0)` checks.
  - Mobile (`390×844`): sidebar collapsed cleanly to hamburger button, all 8 tabs wrapped within `384px` (`max right 317.7px`), `0px` horizontal overflow (`final_step_49.png`).

---

## 5. Known Limitations & Phase H.5 Handoff

- Strategy Explanation relies on user-created tactical plans in `/tactical-lab` (`strategy_plans` SQLite table); when none exist, the UI renders an explicit empty state linking to `/tactical-lab` without fabricating sample plans.
- Unsupported Cricsheet telemetry (pace vs. spin, batter handedness, field placements, pitch wear/dew, captaincy intent) and Women's `Test` / `First-Class` predictive ML remain explicitly surfaced across backend and UI.
- **Next Step:** Phase **H.5 (Final Module 6 Integration & Validation)** will independently reconcile model weights, raw Parquet values, API responses, and UI renders across all universal cohorts.
