# CricIntel AI — Module 5: What-If Match Simulator
## Phase G.1 System Architecture & Implementation Roadmap

**Date:** 2026-12-13  
**Target Stack:** FastAPI (`/api/v1`) + Existing Phase 5 NumPy JSON Models (`data/models/`) + Module 4 Matchup Finder & Cricket DNA Overlays + SQLite (`data/app.db`) + React 18 / TypeScript / Vite (`1440×900` & `390×844`)  
**Design Invariant:** Preserve existing `POST /api/v1/simulations/what-if`, `GET /api/v1/models`, Home Dashboard `ScoreProjectionCard`, Match Centre, Cricket DNA (`D.1–D.5`), Opponent Exploitation (`E.1–E.5`), and Tactical Matchup Finder (`F.1–F.5`) completely intact.

---

## 1. End-to-End Architecture Diagram

```text
  React UI (/what-if-simulator)
    ├── A. Universal Cohort & State Configurator (Format/Gender/Innings/Match Preset Hydrator)
    ├── B. Match Situation & Multi-Scenario Comparator (Baseline vs <= 5 Named Scenarios)
    ├── C. Target & Chase Probability Grid (Interactive Target × Remaining Overs/Balls Heatmap)
    ├── D. Test / First-Class Multi-Innings Simulator (Lead/Deficit, Wkts, Win/Draw/Loss Gauge)
    ├── E. Hundred 100-Ball / 5-Ball Mode (Direct Balls or X.Y [0..4] Over Stepper)
    ├── F. Tactical Strategy Overlay (Hybrid Bowler Matchup / Batting Tempo Proxy w/ Warnings)
    └── G. Model Card, Confidence & Provenance Inspector (Exact Held-Out Metrics & Disclosures)
            │  HTTP JSON + Bounded Client Cache (max 32 entries)
            ▼
  FastAPI Router (src/api/routers/simulations.py)
    ├── GET  /api/v1/models                         [Existing]
    ├── GET  /api/v1/models/{model_id}              [Existing]
    ├── POST /api/v1/simulations/what-if            [Preserved + Ball-Accurate Over Math Fixes]
    ├── POST /api/v1/simulations/compare            [New Multi-Scenario <= 5 Comparator]
    ├── POST /api/v1/simulations/chase-grid         [New Vectorized Chase Sensitivity Surface]
    ├── POST /api/v1/simulations/tactical-impact    [New Hybrid Matchup + State-Delta Proxy]
    └── GET  /api/v1/simulations/presets/{match_id} [New Real Match/Innings Checkpoint Loader]
            │
            ▼
  Simulation Engine (src/services/simulator.py + src/services/simulation_scenarios.py)
    ├── Cohort & Rule Validator (Format/Gender/Innings/5-Ball Hundred/Reduced Overs/Test_FC guard)
    ├── Legal-Ball Arithmetic Engine (_overs_to_legal_balls <-> _legal_balls_to_overs)
    ├── Causal Prior Hydrator (priors_snapshot.json + Team/Venue lookup, neutral warnings)
    ├── Vectorized Batch Scorer (StandardizedRidge, CalibratedLogistic, MultinomialSoftmax LRU=32)
    ├── Hybrid Tactical Adapter (Reuses Module 4 `build_bowler_vs_lineup` / DNA rates strictly as labeled proxy)
    └── Provenance & UncertaintyPackager ([p25, p75], Test MAE/Brier/ECE, Explicit Unsupported Gaps)
```

---

## 2. Core Simulation Engine & Compatibility Layer (`src/services/simulator.py` + `simulation_scenarios.py`)

### 2.1 Fixing Identified G.1 Bugs Without Breaking `POST /simulations/what-if`
1. **Legal-Ball Arithmetic for Overs Deltas & Shortened Matches:**
   - Replace float `req.overs_completed + sc.overs_delta` with exact integer ball arithmetic:
     `new_balls = clamp(baseline_balls + delta_balls, 0, max_legal_balls - 1)` where `delta_balls` converts `overs_delta` or accepts explicit `balls_delta: Optional[int]` directly (critical for `Hundred` 5-ball overs).
   - Add optional `scheduled_overs: Optional[float]` (validated cleanly against format maximums: `<= 20.0` for T20/T20I, `<= 20.0` (100 balls) for Hundred, `<= 50.0` for ODI/List-A) so rain-shortened fixtures compute accurate `balls_remaining` and `progress_frac`.
   - Add optional `balls_completed_override: Optional[int]` so Hundred inputs can specify exact balls (`0..99`) cleanly without decimal confusion.
2. **Smart Format-Aware `competition_tier` Defaulting & Validation:**
   - When callers omit `competition_tier` on `T20I`, `ODI`, or `Test`, infer `"international"`; on `Hundred`, default to `"major_franchise"`; on `First-Class`/`List-A`, accept `"domestic"` or `"international"` matching `src/api/filters.py` validation rules (`CONFLICTING_FORMAT_FILTERS` on impossible combos like `T20I + domestic`).
3. **Optional `wickets_last_5_overs` & Accurate H2H/Venue Priors:**
   - Allow callers (and match checkpoint presets) to pass observed `wickets_last_5_overs`, falling back to bounded state logic only when omitted.
   - Enrich `priors_snapshot.json` runtime lookup safely without altering trained feature schemas (e.g., flag explicit warnings when teams/venues have `< 5` historical matches in that `(format_group, gender)` cohort).

### 2.2 Model Selection & Compatibility Layer
| Cohort | Score Model (`Innings 1`) | Win Model (`Innings 1`) | Chase Model (`Innings 2`) | Multi-Innings Test Outcome | Unavailable / Blocked Behavior |
|---|---|---|---|---|---|
| `(T20, male)` (`T20I`, `T20`, `Hundred` Men) | `t20_male_score_inn1_v1` | `t20_male_win_prob_inn1_v1` | `t20_male_chase_win_v1` | Not applicable | `innings_number > 2` -> `400 INVALID_INNINGS_FOR_FORMAT` |
| `(T20, female)` (`T20I`, `T20`, `Hundred` Women) | `t20_female_score_inn1_v1` | `t20_female_win_prob_inn1_v1` | `t20_female_chase_win_v1` | Not applicable | `innings_number > 2` -> `400 INVALID_INNINGS_FOR_FORMAT` |
| `(ODI_LA, male)` (`ODI`, `List-A` Men) | `odi_la_male_score_inn1_v1` | `odi_la_male_win_prob_inn1_v1` | `odi_la_male_chase_win_v1` | Not applicable | `overs > 50.0` -> `400 INNINGS_ALREADY_COMPLETE` |
| `(ODI_LA, female)` (`ODI`, `List-A` Women) | `odi_la_female_score_inn1_v1` | `odi_la_female_win_prob_inn1_v1` | `odi_la_female_chase_win_v1` | Not applicable | Honest test coverage note (no female franchise ODIs) |
| `(Test_FC, male)` (`Test`, `First-Class` Men) | `test_fc_male_score_inn1_v1` (Inn 1 only) | Covered by 3-class outcome | Covered by 3-class outcome | `test_fc_male_outcome_3class_v1` (Inn 1–4 win/loss/draw) | Clear rain/time-lost disclosure |
| `(Test_FC, female)` (`Test`, `First-Class` Women) | Blocked | Blocked | Blocked | Blocked (`test_fc_female_insufficient_v1`) | **`400 UNSUPPORTED_MODEL_COHORT`** (never fabricates predictions) |

---

## 3. Proposed API Contracts & Schemas (`/api/v1/simulations/*`)

1. **`POST /api/v1/simulations/what-if`** *(Existing — Strictly Backward-Compatible)*:
   - Preserves current request/response keys (`WhatIfSimulationRequest`, `WhatIfSimulationResponse`), upgraded internally with ball-safe over arithmetic, optional `scheduled_overs` / `balls_completed_override` / `wickets_last_5_overs`, and stage-calibrated uncertainty descriptors.
2. **`POST /api/v1/simulations/compare`** *(New — Capability G)*:
   - Request: `{ baseline: WhatIfSimulationRequest, scenarios: list[NamedScenarioOverride] (1..5 items) }`.
   - Response: Baseline prediction + list of `{ name, description, scenario_prediction, projected_score_delta, batting_team_win_prob_delta, bowling_team_win_prob_delta, draw_prob_delta, diagnostics_delta }`, `models_used` (with held-out test `mae`/`brier_score`/`ece`), `uncertainty_summary`, and `provenance`.
   - CPU cost: Single vectorized `.predict()` / `.predict_proba()` batch over `<= 6` rows (**< 15 ms**).
3. **`POST /api/v1/simulations/chase-grid`** *(New — Capability D)*:
   - Request: Base limited-overs Innings 2 chase state + optional `target_offsets` (e.g., `[-20, -10, 0, +10, +20]`) and `overs_offsets` (or `wickets_offsets`), capped at `max_cells <= 36` (`6 × 6`).
   - Response: 2D grid of `{ target_runs, overs_completed, balls_remaining, required_run_rate, batting_team_win_probability, is_estimate: true }` computed via 1 vectorized NumPy Logistic call (**< 10 ms**).
4. **`POST /api/v1/simulations/tactical-impact`** *(New — Hybrid Capabilities B & C)*:
   - Request: Match situation baseline + EITHER `bowling_plan` (`bowler_id`, `batter_ids` / `batting_team_id`, `allocated_overs`, `phase`) OR `batting_order_shift` (`promoted_batter_id`, `replaced_batter_id`, `horizon_overs`).
   - Behavior:
     - Calls **Module 4 (`build_bowler_vs_lineup`)** or **Module 2 (`load_player_dna_context` batting summary)** strictly under matching `(canonical_format, gender)` cohort rules.
     - Computes historical matchup rate vs cohort baseline (showing sample size, `observed` vs `shrunk_sr` where validated, and explicit low-sample gating).
     - Translates the user's selected tactical horizon into an **explicitly labeled counterfactual proxy** (`additional_runs`, `wickets_lost_delta`) fed through the approved Phase 5 model, returning `is_heuristic_proxy = true`, `proxy_assumptions`, and explicit `unsupported_gaps` (`pace_vs_spin_splits`, `handedness_and_bowling_arm_splits`, `no_player_level_ml_features`).
5. **`GET /api/v1/simulations/presets/{match_id}`** *(New — Match Checkpoint Hydrator)*:
   - Query param `innings_number` + `overs_checkpoint` (or current state for live/completed historical match) returning a valid pre-populated `WhatIfSimulationRequest` using strictly pre-match causal priors (`< match_date`) and zero future result leakage so users can replay real historical or live match moments in 1 click!

---

## 4. Confidence, Uncertainty, Caching & Provenance Design

- **Uncertainty Reporting:** Every score prediction emits calibrated `[projected_score_p25, projected_score_p75]` empirical residual bounds (`~48–52%` coverage), plus stage-specific held-out error context (`stage_early` vs `stage_middle` vs `stage_late` MAE/Brier extracted directly from `registry.json` metadata) and out-of-distribution warnings (`rrr > 24.0`, `proj_mean > 1.75 × venue_par`, `< 5` venue matches).
- **Result Caching:** Stateless pure scoring functions take `< 15 ms`, while loaded model artifacts (`_load_cached_model`, `max=32`), priors snapshot (`max=4`), and match-checkpoint hydration (`max=32`) reuse bounded `lru_cache` / `OrderedDict` caches suitable for 8 GB RAM.
- **Provenance:** Every payload returns `is_estimate: true`, `disclaimer`, `models_used` (with exact `model_id`, `model_version`, `task_type`, `test_metrics`), `dataset_provenance`, and explicit `unsupported_gaps`.

---

## 5. Frontend Architecture (`/what-if-simulator`)

### Files Planned (Phase G.4)
- `frontend/src/api/whatIfSimulatorApi.ts`: Typed request/response interfaces + API wrappers (`/models`, `/simulations/what-if`, `/simulations/compare`, `/simulations/chase-grid`, `/simulations/tactical-impact`, `/simulations/presets/{match_id}`), bounded `32`-entry LRU cache, and `UNSUPPORTED_MODEL_COHORT` / `INVALID_OVERS` handlers.
- `frontend/src/pages/WhatIfSimulatorPage.tsx`: Black + midnight navy + electric-blue workspace syncing cohort/state in URL query params, with dynamic Team/Venue/Match preset selectors (fetched from existing `/teams`, `/venues`, `/matches`, `/models`).
- `frontend/src/components/simulator/`:
  - `CohortAndStatePanel.tsx`: Format (`Test`, `ODI`, `T20I`, `T20`, `Hundred`, `First-Class`, `List-A`), Gender (`male`/`female` with explicit disabled/blocked notice for Women's Test/First-Class), Innings (`1–2` white-ball, `1–4` red-ball), Score/Wickets/Overs (`5-ball` stepper `.0–.4` for Hundred!), Target, Reduced-Over field, and Real Match Preset picker.
  - `ScenarioComparatorPanel.tsx`: Baseline vs up to 5 named counterfactual scenarios (interactive preset chips like `+2 Wickets Collapse`, `Counterattack +18 Runs / 2 Ov`, `Target +20`, or custom sliders) + Recharts probability/score delta bar comparison.
  - `ChaseProbabilityGridPanel.tsx`: Interactive `Target × Remaining Overs/Balls` probability matrix for limited-overs chases showing exact win % contours and required run rate.
  - `TestMatchScenarioPanel.tsx`: Lead/deficit breakdown, `match_balls_elapsed`, and Recharts 3-class `Team 1 Win / Draw / Team 2 Win` stacked comparison across scenarios.
  - `TacticalStrategyProxyPanel.tsx`: Hybrid **Bowling Allocation** (powered by Module 4 Matchup Finder) and **Batting Order Shift** (powered by Cricket DNA) sensitivity explorer with prominent `Heuristic Proxy · Not Native Lineup ML` & `Pace/Spin & LHB/RHB Unsupported` disclosures.
  - `ModelProvenanceCard.tsx`: Live held-out test metrics (`MAE`, `R²`, `Brier`, `AUC`, `ECE`, `residual_q25/q75`) pulled from `/api/v1/models` alongside assumptions and warnings.

---

## 6. Phased Implementation Roadmap (G.2 Onward)

| Phase | Scope | Exit Criteria |
|---|---|---|
| **Phase G.2: Simulator Engine Refinements & Multi-Scenario Core** | Fix ball-unit `overs_delta`, add `scheduled_overs`, `balls_completed_override`, format-aware `competition_tier`, batch `compare` & `chase_grid`, `tactical_impact` hybrid proxy, and historical `preset` builder (`src/services/simulation_scenarios.py`). | Unit tests for 5-ball Hundred deltas, Test 4-innings lead, reduced-over chases, `UNSUPPORTED_MODEL_COHORT`, zero leakage presets, and `< 20 ms` latency; full `pytest` passes. |
| **Phase G.3: FastAPI Endpoints & Error Contracts** | Add `/simulations/compare`, `/simulations/chase-grid`, `/simulations/tactical-impact`, `/simulations/presets/{match_id}` in `src/api/routers/simulations.py` while keeping `/simulations/what-if` 100% backward compatible. | Full endpoint contract, validation (`400`/`404`), schema & regression pytest passes. |
| **Phase G.4: `/what-if-simulator` React Frontend** | Build `whatIfSimulatorApi.ts`, `WhatIfSimulatorPage.tsx`, and modular components matching CricIntel design system + Vitest suite + live desktop (`1440×900`) & mobile (`390×844`) browser verification. | `tsc`, Vite build, Vitest, and live browser pass with 0 console/HTTP errors. |
| **Phase G.5: Final Module 5 Integration & Validation** | Independent reconciliation against `data/models/` & `data/universal/`, latency/memory benchmarks on 8 GB i3 laptop, complete `pytest` + Vitest + live cross-module regression, and final docs (`FEATURE_COVERAGE_MATRIX.md`, `DEVELOPMENT_ROADMAP.md`, `WHAT_IF_SIMULATOR_PHASE_G5_REPORT.md`). | Full **PASS** sign-off across supported formats and explicit unsupported boundaries. |
