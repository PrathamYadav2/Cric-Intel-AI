# CricIntel AI — Module 6: AI Cricket Decision Explainer
## Read-Only Technical Audit & Capability Assessment

**Date:** 2026-12-18  
**Audit Scope:** `src/api/routers/explainer.py`, `src/services/explainer.py` (`861` lines), `tests/test_api_explainer.py` (`3` test functions), `src/ml/models.py` (`StandardizedRidgeRegressor`, `CalibratedLogisticClassifier`, `MultinomialSoftmaxClassifier`), completed Modules 2–5 (`player_dna.py`, `dna_profiles.py`, `exploitation.py`, `exploitation_rules.py`, `matchup_finder.py`, `matchup_rules.py`, `simulator.py`, `simulation_scenarios.py`), and `frontend/src/`. Zero production code, datasets, models, or SQLite databases were modified.

---

## 1. Existing Implementation Inventory

| Layer | File / Component | Verified Current State | Verified Limitations / Gaps |
|---|---|---|---|
| **API Router** | `src/api/routers/explainer.py` (`127` lines) | Exposes 5 `POST` endpoints: `/api/v1/explainer/player`, `/matchup`, `/team`, `/venue`, and `/strategy`, wrapped in `ApiResponse[DecisionExplanation]`. | No `/prediction`, `/match-decision`, `/historical-review`, or counterfactual driver endpoints. |
| **Explainer Service** | `src/services/explainer.py` (`861` lines) | Deterministic rule-based templates backed by **Phase 3 analytics only** (`compute_batting_stats`, `compute_bowling_stats`, `compute_batting_phase_stats`, `compute_bowling_phase_stats`, `compute_batter_vs_bowler`, `compute_team_records`, `compute_team_phase_stats`, `compute_team_head_to_head`, `compute_venue_stats`, `compute_venue_phase_stats`) + SQLite `tactical_plans`. | Zero integration with Modules 2 (`Cricket DNA`), 3 (`Opponent Exploitation`), 4 (`Tactical Matchup Finder`), or 5 (`What-If Simulator` / Phase 5 models). Multi-scan Phase 3 calls in `explain_player` are uncached. `explain_strategy` checks IPL `PROCESSED_TABLES["venues"]` only (misses universal non-IPL venue links). |
| **Predictive Models** | `src/ml/models.py` & `data/models/*.json` | `14` active closed-form standardized linear/logistic/softmax models (`5` Ridge, `8` Platt Logistic, `1` Temp-Scaled Softmax) + `test_fc_female_insufficient_v1`. | Currently expose scalar scores/probabilities & `model_id` only; zero feature contribution / log-odds attribution layer exists. Zero `shap` or `lime` code installed or implemented. |
| **Frontend Usage** | `frontend/src/api/dashboardApi.ts`, `RecentInsightsCard.tsx` | Calls `/explainer/team` and `/explainer/venue` passively on the Home Dashboard; `/ai-predictions` in `App.tsx` renders `ModulePlaceholderPage`. | Zero interactive Decision Explainer UI for player diagnoses, prediction water-falls, matchup briefings, or historical decision review. |
| **Automated Tests** | `tests/test_api_explainer.py` (`134` lines) | `3` integration tests covering player/matchup/team/venue/strategy endpoints, low-sample flags, 404, 400 (`INVALID_MATCHUP_PLAYERS`), and 422. | Covers IPL/Phase 3 baseline paths only; no tests for predictive feature attributions, Module 2–5 synthesis, universal Test/ODI/Hundred/Women's explainers, or historical review. |

---

## 2. Capability Audit Across Required Decision Domains (A–E)

### A. Match Decisions
- **Batting First vs. Chasing:** **Partially Supported** — `explain_venue()` returns venue `avg_1st_innings_score`, `bat_first_win_pct`, `chase_win_pct`, `toss_field_pct`, and phase splits (excluding shortened/abandoned innings), and Module 3 (`build_team_exploitation_profile`) compares a team's chasing vs. setting win rate/NRR against format cohort baselines. Gap: No unified `/explainer/match-decision` combining Team A + Team B chasing/setting splits, venue bias, and pre-match Win Probability simulation (`innings=1`).
- **Batting Order Choices:** **Partially Supported (Heuristic Evidence Only)** — Module 2 (`dna_profiles.py`) gives batting phase splits, strike rotation, boundary %, Pressure DNA, and archetypes; Module 5 (`/simulations/tactical-impact`, `batting_order`) converts Strike Rate delta into an explicitly tagged `is_heuristic_proxy: true` shift (`uses_native_player_ml: false`). Gap: No unified explainer narrative synthesizing why promoting Batter A over Batter B improves/hurts a phase (using observed phase SR, boundary %, pressure split, and explicit proxy caveats).
- **Bowling Changes:** **Partially Supported (Heuristic Evidence Only)** — Module 4 (`build_bowler_vs_lineup`, `build_lineup_vs_attack_matrix`, `build_alternative_matchups`) gives exact observed + validated EB-shrunk (`T20` `k=36`, `Test_FC` `k=90`) economy/wickets against the batting lineup, plus Hundred 5-ball economies. Gap: Not exposed via `/explainer` with phase-specific alternative explanations and `Pace/Spin` / `LHB/RHB` gap notices.
- **Fielding & Real-Time Tactical Choices:** **Unsupported** — Source Cricsheet Parquet tables contain zero fielding positions, catcher zones, captaincy field spread changes, or tactical signals.

### B. Player Decisions
- **Why a Batter Is Performing Well or Poorly:** **Partially Supported** — `explain_player()` reports basic career SR, Avg, dot%, boundary%, and single highest phase. However, it misses Module 2 `Cricket DNA` drivers already computed elsewhere: `boundary_runs_pct` vs running-between-wickets (`singles/twos/threes`), phase progression (`powerplay`/`middle`/`death` or red-ball `new_ball`/`middle_overs`/`late_innings`), innings consistency (`median`, `std`, `30+/50+/100+`, `duck_pct`), dismissal modes (`caught`, `bowled`, `lbw`), `Pressure DNA` (`chasing` vs `setting`, high RRR pressure), and `Career Evolution` trend.
- **Why a Bowler Is Effective or Ineffective:** **Partially Supported** — Current `explain_player()` omits Module 2 bowling consistency (`3W/4W/5W` & maiden % in red-ball), boundary concession %, phase economy splits, and Module 3/4 dismissal-mode breakdowns.
- **Matchup Advantages & Weaknesses:** **Partially Supported** — `explain_matchup()` reports raw Phase 3 H2H only; it omits Module 4 `build_duel_intelligence` (Hundred 5-ball overs, Test 4-innings splits, validated EB shrinkage vs unshrunk ODI/List-A rules, sample confidence gating, and ranked alternative bowlers/batters).

### C. Team Decisions
- **Opponent Exploitation & Strategy Comparisons:** **Partially Supported** — Module 3 (`src/analytics/exploitation_rules.py`) already produces evidence-backed recommendations (`50/30/20` weighted confidence, cohort Z-scores, `suppressed` gating, `build_tactical_matchup_brief`) for both Team Intelligence and Tactical Lab, while `/explainer/strategy` only wraps crude Phase 3 H2H + IPL-only venues! Gap: Unifying Module 3 team/venue recommendations + Module 4 lineup matchups under `/explainer/team-decision`.
- **Venue-Specific Decisions:** **Supported / Needs Synthesis** — Both `explain_venue()` and `build_team_venue_exploitation()` exist and handle Test draws, exclusions (`DL`, shortened, abandoned), and Hundred 5-ball metrics cleanly.

### D. Predictive Explanations (Model Interpretability)
- **Why Win Probability / Projected Score Changed:** **Requires Explanation Layer on Existing Models** — Currently NOT implemented in `/explainer`. Crucially, inspecting `src/ml/models.py` proves all `14` active Phase 5 models are transparent **closed-form standardized linear/logistic/softmax estimators** storing `feature_names`, `medians`, `means`, `stds`, `weights`, `intercept`/`bias`, `platt_scale`/`platt_shift`, `temperature`, and `residual_q25`/`residual_q75`.
- **Which Available Features Influenced a Prediction & Counterfactual Deltas:** **Requires Explanation Layer** — We can compute **exact mathematical feature contributions** ($\phi_j = w_j \cdot \frac{\tilde{x}_j - \mu_j}{\sigma_j}$ in runs for Ridge; $\text{platt\_scale} \cdot w_j \cdot z_j$ in log-odds for Logistic; $(W_{j,c} \cdot z_j)/T$ for 3-class Softmax) AND exact Baseline vs. Counterfactual attributions ($\Delta \phi_j = \phi_j(x') - \phi_j(x)$ summing identically to $\Delta \hat{y}$ or $\Delta \text{logit}$) in `< 1 ms` with zero external libraries!
- **Confidence & Uncertainty:** **Partially Supported** — Score models already output calibrated validation `[residual_q25, residual_q75]` intervals, registry stores held-out test metrics (`MAE`, `R²`, `Brier`, `AUC`, `ECE`), and `simulator.py` emits `feature_fallbacks` and `warnings`. Not yet surfaced through `/explainer/prediction`.

### E. Historical Decision Review
- **Compare Actual Match Decisions With Historical Evidence & Alternatives:** **Partially Supported** — Module 5 `GET /api/v1/simulations/presets/{match_id}` already extracts strict leakage-free historical checkpoints (`<= checkpoint_balls`, `< match_date` priors, `toss_decision`, `target_overs`), and `/simulations/compare` evaluates counterfactual states. Gap: No `/explainer/historical-review` endpoint combining toss/innings checkpoint extraction, observed post-decision match record, counterfactual alternative comparison (e.g., batting vs bowling first prior or phase acceleration delta), exact feature attributions, and strict non-guarantee caveats (`is_estimate: true`).

---

## 3. Explainability Methodology Audit

1. **Exact Closed-Form Feature Attribution (No Unimplemented SHAP/LIME Claims):**
   - Zero `shap` or `lime` libraries are installed or implemented in CricIntel AI.
   - Because all `14` active models in `data/models/*.json` are additive standardized linear (`StandardizedRidgeRegressor`), Platt-calibrated logistic (`CalibratedLogisticClassifier`), or temperature-scaled softmax (`MultinomialSoftmaxClassifier`) models with zero nonlinear trees or interaction terms, **exact linear/log-odds attribution** ($\phi_j = w_j z_j$ relative to training cohort mean $\mu_j$) equals exact independent-feature Linear SHAP without Monte Carlo variance or extra RAM overhead.
2. **Counterfactual Explanations via Vectorized Simulator:**
   - Reuses `simulator.py::predict_states_batch()` and `build_counterfactual_request()` (exact 6-ball and 5-ball Hundred legal-ball math) plus exact $\Delta \phi_j = w_j (z'_j - z_j)$ driver ranking.
3. **Strict Attribution Boundaries:**
   - Attributions are **only** computed over the `13..24` features actually consumed by each active model (`feature_names`). Unmodeled concepts (`pace_vs_spin`, `batter_handedness`, `field_placements`, `pitch_deterioration`, `weather_dew`, `captain_intent`) are NEVER given fabricated weights and are always listed in `unsupported_gaps`.
   - `Test_FC / female` remains blocked (`UNSUPPORTED_MODEL_COHORT`, `24` historical matches) with historical descriptive context only if explicitly requested.

---

## 4. Data Limitations: Unsupported Attributes vs. Insufficient Sample Size

| Category | Specific Attributes | Classification | Handling Policy in Module 6 |
|---|---|---|---|
| **Missing Feed Telemetry** | Field placements, pace vs spin bowling type, bowling arm (LA/RA), batter handedness (LHB/RHB), pitch wear/moisture/soil, weather/dew/swing, shot/line-length coordinates, real-time tactical intent | **`unsupported`** (Absent in Cricsheet Parquet schema) | Never inferred or fabricated; always enumerated in structured `unsupported_gaps`. |
| **Sparse Cohort Volume** | Women's `Test` / `First-Class` (`24` matches total: `18` Train, `3` Val, `3` Test) | **`insufficient_data`** (Statistical sample gate) | Predictive model attribution blocked (`UNSUPPORTED_MODEL_COHORT`); descriptive stats flagged `is_low_sample: true`. |
| **Small Sample Players / Matchups / Venues** | Matchups `< 12`–`24` balls (`ODI`/`Test`), batters `< 30`–`50` balls, venues `< 5` matches | **`low_sample` / `suppressed`** | Explicitly marked via `data_status` + `is_low_sample: true`; Module 3 confidence score suppresses weak claims cleanly. |
| **Imputed Runtime Inputs** | Omitted `wickets_last_5_overs`, unknown teams/venues (`0.50` / global baseline fallback) | **`imputed_fallback`** | Disclosed via `feature_fallbacks` and zero-deviation or median-imputed contribution tagging (`is_imputed: true`). |

---

## 5. Module 6 Feature Feasibility Matrix

| Capability | Classification | Backend Reuse Foundation | Missing Work in Implementation Phase |
|---|---|---|---|
| **1. Predictive Score & Win-Prob Attribution** (baseline drivers + counterfactual $\Delta \phi_j$ waterfall) | **Supported now (models ready)** | `src/ml/models.py` weights/means/stds + `src/services/simulator.py` | Build closed-form `src/analytics/model_explainer.py` + `POST /api/v1/explainer/prediction` |
| **2. Enhanced Player Diagnosis ("Why performing well/poorly")** | **Supported now** | Module 2 (`dna_profiles.py`, `player_dna.py`) + Module 3 (`exploitation.py`) | Replace multi-scan Phase 3 calls in `explain_player` with cached Module 2 + 3 evidence synthesis |
| **3. Matchup & Bowling/Batting Strategy Explanation** | **Supported now *(Heuristic Proxy for State Delta)*** | Module 4 (`matchup_finder.py`, `matchup_rules.py`) + Module 5 `tactical-impact` | Unify via `POST /api/v1/explainer/matchup` upgrade & `POST /api/v1/explainer/match-decision` |
| **4. Team & Venue Bat-vs-Field Decision Brief** | **Supported now** | Module 3 (`exploitation_rules.py`) + `explain_team`/`explain_venue` | Add universal venue lookup fix in `explain_strategy` + unified `/explainer/match-decision` |
| **5. Historical Match Decision Review** | **Supported now *(Non-Deterministic Replay)*** | `presets/{match_id}` + `compare` + universal `matches`/`innings` tables | Build `POST /api/v1/explainer/historical-review` (toss/chase/checkpoint attribution + caveats) |
| **6. Dedicated AI Decision Explainer Frontend Workspace** | **Requires Frontend Build** | Existing design system + `simulationApi` / `matchupFinderApi` / `exploitationApi` | Build React workspace (e.g. upgrade `/ai-predictions` or `/decision-explainer`) + Vitest + browser E2E |
| **7. Field Placements, Pace/Spin, Handedness, Pitch/Weather Causes** | **Unsupported** | None in Cricsheet Parquet | Explicitly blocked/disclosed in `unsupported_gaps` |
