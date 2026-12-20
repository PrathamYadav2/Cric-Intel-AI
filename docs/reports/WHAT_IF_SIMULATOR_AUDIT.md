# CricIntel AI — Module 5: What-If Match Simulator
## Phase G.1 Read-Only Technical Audit & Model Compatibility Report

**Date:** 2026-12-13  
**Audit Scope:** Existing What-If Match Simulator (`src/services/simulator.py`, `src/api/routers/simulations.py`), Phase 5 ML pipeline (`src/ml/*`, `data/models/registry.json`, `data/models/priors_snapshot.json`), Universal Parquet foundation (`23,241` matches / `11,739,488` deliveries), and frontend references (`frontend/src/`). Zero production files, datasets, models, or SQLite records were modified.

---

## 1. Existing Implementation Inventory

| Layer | File / Artifact | Verified Current Behavior |
|---|---|---|
| **Simulation Service** | [simulator.py](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/src/services/simulator.py) (`572` lines) | Validates format/gender/overs/wickets/target, loads `priors_snapshot.json` (`lru_cache=4`) & cached JSON models (`lru_cache=32`), builds runtime feature rows, evaluates 1 baseline + at most 1 optional `WhatIfScenarioOverrides`, returns `WhatIfSimulationResponse` with `"is_estimate": true` & 50% residual intervals. |
| **API Router** | [simulations.py](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/src/api/routers/simulations.py) (`93` lines) | Exposes `GET /api/v1/models`, `GET /api/v1/models/{model_id}`, and `POST /api/v1/simulations/what-if` wrapped in `ApiResponse` + `ProvenanceInfo`. |
| **Feature Definitions** | [universal_features.py](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/src/ml/universal_features.py) (`789` lines) | Defines strict causal `< match_date` priors and 5 feature schemas: `LIMITED_SCORE_FEATURES` (`21`), `LIMITED_CHASE_FEATURES` (`24`), `LIMITED_INN1_WIN_FEATURES` (`19`), `TEST_SCORE_FEATURES` (`13`), `TEST_OUTCOME_FEATURES` (`18`). |
| **Model Artifacts & Registry** | [registry.json](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/data/models/registry.json) + SQLite `model_runs` | `15` tracked entries (`14` approved active models + `1` blocked `test_fc_female_insufficient_v1`), plus `priors_snapshot.json` across all 6 `(format_group, gender)` cohorts (`Test_FC/male`: 180 venues / 69 teams; `T20/male`: 340 venues / 353 teams; `T20/female`: 295 venues / 162 teams; `ODI_LA/male`: 288 venues / 109 teams; `ODI_LA/female`: 157 venues / 40 teams; `Test_FC/female`: 19 venues / 4 teams). |
| **Frontend State** | [navigation.ts](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/frontend/src/config/navigation.ts), [dashboardApi.ts](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/frontend/src/api/dashboardApi.ts) | Route `/what-if-simulator` currently renders `ModulePlaceholderPage`. Only Home Dashboard's `ScoreProjectionCard` calls `POST /api/v1/simulations/what-if` today. |

---

## 2. Complete Model Compatibility Audit (All 14 Approved Models + 1 Blocked Entry)

All models are pure NumPy CPU-only estimators (`StandardizedRidgeRegressor`, `CalibratedLogisticClassifier` with Platt scaling, `MultinomialSoftmaxClassifier` with temperature scaling) evaluated strictly out-of-time on `Validation = 2024` and `Held-Out Test = 2025–2026`:

| Model ID | Format Group (`Canonical`) | Gender | Task Target (`Type`) | Features | Train Period (Matches) | Held-Out Test (`2025–2026`, `N`) | Status & Verified Limitations |
|---|---|---|---|---:|---|---|---|
| `t20_male_score_inn1_v1` | `T20` (`T20I`, `T20`, `Hundred`) | `male` | Innings 1 remaining/total runs (`Ridge`, `[p25, p75]`) | 21 | `2005-02-17`–`2023-12-27` (`6,683`) | `N=40,404`, **MAE `18.333`**, RMSE `24.722`, **$R^2$ `0.6459`**, 50% Cov `50.06%` | Approved. Excludes pitch/dew/lineups. |
| `t20_male_chase_win_v1` | `T20` (`T20I`, `T20`, `Hundred`) | `male` | Chase win probability (`CalibratedLogistic`) | 24 | `2005-02-17`–`2023-12-27` (`5,999`) | `N=35,025`, **Brier `0.11038`**, LogLoss `0.34288`, **AUC `0.9270`**, ECE `0.02258` | Approved. Assumes non-D/L completed structure. |
| `t20_male_win_prob_inn1_v1` | `T20` (`T20I`, `T20`, `Hundred`) | `male` | Innings 1 match win probability (`CalibratedLogistic`) | 19 | `2005-02-17`–`2023-12-27` (`6,616`) | `N=40,106`, **Brier `0.19775`**, LogLoss `0.57774`, **AUC `0.7672`**, ECE `0.04519` | Approved. Higher uncertainty before 2nd innings chase state exists. |
| `t20_female_score_inn1_v1` | `T20` (`T20I`, `T20`, `Hundred`) | `female` | Innings 1 total runs (`Ridge`) | 21 | `2009-06-18`–`2023-12-28` (`1,735`) | `N=20,011`, **MAE `16.139`**, RMSE `21.873`, **$R^2$ `0.6865`**, 50% Cov `48.39%` | Approved. Clean separation from Men's priors. |
| `t20_female_chase_win_v1` | `T20` (`T20I`, `T20`, `Hundred`) | `female` | Chase win probability (`CalibratedLogistic`) | 24 | `2009-06-18`–`2023-12-28` (`1,708`) | `N=17,006`, **Brier `0.10465`**, LogLoss `0.32143`, **AUC `0.9338`**, ECE `0.01834` | Approved. Excludes dew/pitch wear/remaining XI. |
| `t20_female_win_prob_inn1_v1` | `T20` (`T20I`, `T20`, `Hundred`) | `female` | Innings 1 match win probability (`CalibratedLogistic`) | 19 | `2009-06-18`–`2023-12-28` (`1,728`) | `N=19,894`, **Brier `0.17750`**, LogLoss `0.52529`, **AUC `0.8096`**, ECE `0.01212` | Approved. Assumes standard completed match rules. |
| `odi_la_male_score_inn1_v1` | `ODI_LA` (`ODI`, `List-A`) | `male` | Innings 1 total runs (`Ridge`) | 21 | `2002-06-27`–`2023-12-23` (`2,849`) | `N=11,666`, **MAE `33.355`**, RMSE `44.222`, **$R^2$ `0.5827`**, 50% Cov `52.42%` | Approved. Uses 300-ball schedule normalization. |
| `odi_la_male_chase_win_v1` | `ODI_LA` (`ODI`, `List-A`) | `male` | Chase win probability (`CalibratedLogistic`) | 24 | `2002-06-27`–`2023-12-23` (`2,827`) | `N=7,420`, **Brier `0.14408`**, LogLoss `0.44051`, **AUC `0.8772`**, ECE `0.03565` | Approved. Reduced-over DLS targets not explicitly parameterized in `simulator.py`. |
| `odi_la_male_win_prob_inn1_v1` | `ODI_LA` (`ODI`, `List-A`) | `male` | Innings 1 match win probability (`CalibratedLogistic`) | 19 | `2002-06-27`–`2023-12-23` (`2,844`) | `N=11,566`, **Brier `0.22239`**, LogLoss `0.63409`, **AUC `0.6920`**, ECE `0.03780` | Approved. Assumes non-D/L 50-over structure. |
| `odi_la_female_score_inn1_v1` | `ODI_LA` (`ODI`, `List-A`) | `female` | Innings 1 total runs (`Ridge`) | 21 | `2007-01-22`–`2023-12-30` (`489`) | `N=5,318`, **MAE `30.916`**, RMSE `41.900`, **$R^2$ `0.5452`**, 50% Cov `51.39%` | Approved. No Women's franchise ODIs in test split (international only). |
| `odi_la_female_chase_win_v1` | `ODI_LA` (`ODI`, `List-A`) | `female` | Chase win probability (`CalibratedLogistic`) | 24 | `2007-01-22`–`2023-12-30` (`479`) | `N=2,521`, **Brier `0.10700`**, LogLoss `0.33044`, **AUC `0.9326`**, ECE `0.04960` | Approved. Smaller test sample (`119` matches). |
| `odi_la_female_win_prob_inn1_v1` | `ODI_LA` (`ODI`, `List-A`) | `female` | Innings 1 match win probability (`CalibratedLogistic`) | 19 | `2007-01-22`–`2023-12-30` (`484`) | `N=5,283`, **Brier `0.18379`**, LogLoss `0.54318`, **AUC `0.7962`**, ECE `0.03076` | Approved. International coverage in test split. |
| `test_fc_male_score_inn1_v1` | `Test_FC` (`Test`, `First-Class`) | `male` | Innings 1 total runs (`Ridge`) | 13 | `2001-12-19`–`2023-12-26` (`2,353`) | `N=5,054`, **MAE `70.157`**, RMSE `93.855`, **$R^2$ `0.5281`**, 50% Cov `48.00%` | Approved. Only fires when `innings_number == 1`. |
| `test_fc_male_outcome_3class_v1` | `Test_FC` (`Test`, `First-Class`) | `male` | 3-class `[team1_win, team2_win, draw]` (`MultinomialSoftmax`) | 18 | `2001-12-19`–`2023-12-26` (`2,373`) | `N=15,963`, **Brier `0.55233`**, LogLoss `0.92233`, Acc `56.27%`, Draw AUC `0.7512` | Approved. Time lost to rain/bad light and pitch Day 1–5 soil telemetry are unobserved. |
| `test_fc_female_insufficient_v1` | `Test_FC` (`Test`, `First-Class`) | `female` | None (`insufficient_data` blocker) | 0 | `2003-02-22`–`2023-12-31` (`18`) | Blocked (`3` val, `3` test matches; total `24`) | **Blocked (`HTTP 400 UNSUPPORTED_MODEL_COHORT`)**; descriptive stats only. |

**Key Feature Reality:** None of the 14 approved models accept **individual player IDs**, **batting order position**, **bowler identity / remaining overs per bowler**, **pace vs. spin**, **batter handedness**, **DLS / reduced scheduled overs input**, or **pitch/weather telemetry**. All ML features operate strictly on scoreboard match state + causal team/venue historical priors.

---

## 3. Code-Level Audit of Current `POST /api/v1/simulations/what-if`

Inspecting `src/services/simulator.py` revealed **six concrete technical limitations & bugs** that Module 5 Phase G.2 should resolve while preserving backward compatibility:

1. **Decimal `overs_delta` Cricket Notation Bug (`simulator.py` line 505):**
   - `new_overs = max(0.0, req.overs_completed + sc.overs_delta)` adds raw floating-point numbers instead of converting to legal balls first.
   - Example: `overs_completed = 10.3` + `overs_delta = 0.3` yields `10.6`, which immediately crashes with `400 INVALID_OVERS` (`frac_balls = 6 >= 6`)! Similarly, `Hundred` `10.4 + 0.1 = 10.5` fails instead of rolling cleanly to `11.0`, and negative deltas like `10.0 - 0.2 = 9.8` crash.
2. **Hardcoded Neutral Priors & Heuristic Proxy Inside `_predict_single_state` (`lines 245, 253–255, 303–305`):**
   - `h2h_team_win_rate` and `h2h_team1_win_rate` are hardcoded to `0.5` rather than reading actual team-vs-team causal H2H prior.
   - `batting_team_recent5_win_rate` and `bowling_team_recent5_win_rate` copy all-time shrunk `win_rate`.
   - `wickets_last_5_overs` is stubbed as `float(min(req.wickets_lost, 2))` rather than allowing an optional request override.
3. **Missing Shortened-Match `scheduled_overs` / `target_overs` & `balls_completed` Support (`line 445`):**
   - Limited-overs innings always assume full `120` (T20/T20I), `100` (Hundred), or `300` (ODI/List-A) legal balls. Rain-shortened chases (e.g., 12-over T20 or 35-over ODI) cannot specify reduced scheduled overs cleanly, nor can Hundred analysts enter raw `balls_completed` (`0..99`) directly without over-notation conversion.
4. **`competition_tier` Default Mismatch (`line 59`):**
   - `WhatIfSimulationRequest.competition_tier` defaults to `"major_franchise"` even if `canonical_format` is `"Test"`, `"ODI"`, or `"T20I"` (whereas `is_international` is a direct trained feature in every model!). Format-aware tier inference should default international formats to `"international"`, `First-Class`/`List-A` to `"domestic"` or `"international"` as specified, and reject invalid combinations cleanly.
5. **Single-Scenario Limit (`line 61`):**
   - Only 1 `scenario` can be evaluated per `POST /api/v1/simulations/what-if` call; comparing Baseline vs 3–5 tactical alternatives (and generating Target vs Remaining Balls sweep grids) currently requires separate HTTP round-trips with duplicated validation & prior loading.
6. **Zero Strategy / Lineup / Matchup Integration:**
   - Existing endpoint provides no bridge to Module 4 (`matchup_finder.py`) for Bowling Strategy evaluation, nor to Cricket DNA (`player_dna.py`) for transparent heuristic Batting Order proxies, nor preset loading from completed/live matches.

---

## 4. Feature Feasibility Matrix (Capabilities A–G)

| Capability | Classification | Evidence & Rationale | Implementation Path in G.2–G.4 |
|---|---|---|---|
| **A. Match Situation Simulator** (score, wickets, overs, target, remaining balls, RRR, win prob & projected score) | **Supported now** *(needs G.2 fixes)* | Directly backed by all 14 approved Phase 5 models across Men's & Women's T20I, T20, Hundred, ODI, List-A, and Men's Test/First-Class. | Fix `overs_delta` ball-unit math, fix `competition_tier` inference, add optional `wickets_last_5_overs`, optional `scheduled_overs`, and preset hydration from historical/live matches. |
| **B. Batting Order What-If** (change lineup order & compare outcomes) | **Partially supported *(Heuristic Proxy Only)*** / **Requires new model for native ML** | **Gap:** All 14 Phase 5 models lack batter IDs, batting position, handedness, or remaining-XI strength features (`LIMITED_SCORE_FEATURES` has scoreboard + team/venue priors only). LHB/RHB handedness does not exist in Cricsheet Parquet. | Provide an **explicitly labeled Cricket DNA Heuristic Sensitivity Mode**: inspect promoted/demoted batters' career/phase SR & dismissal rate from `player_dna`, map into user-visible assumed scoring/wicket delta overrides (`is_heuristic_proxy: true`), and disclose that native lineup-ML requires a future model phase. Never fabricate handedness. |
| **C. Bowling Strategy What-If** (bowl Bowler A vs Bowler B, compare strategies) | **Partially supported *(Hybrid Module 4 + Proxy)***; **Pace/Spin & Bowling Arm = Unsupported** | **Existing strength:** Module 4 (`build_bowler_vs_lineup`, `build_lineup_vs_attack_matrix`) already delivers exact observed & `T20`/`Test_FC` Empirical Bayes shrunk matchup rates (`k=36`/`k=90`, sample-gated). **Gap:** Phase 5 ML models take team-level `bowling_team_hist_econ` only, and Cricsheet lacks pace/spin & arm metadata. | Combine **verified Module 4 Matchup Finder evidence** (for user-selected bowler + batter lineup, showing `observed` vs `shrunk_sr` & confidence gate) with **transparent state-delta sensitivity** in the simulator (`overs_allocation` -> expected run/wicket delta proxy), while blocking pace/spin claims as `Unsupported`. |
| **D. Target & Chase Simulator** (vary target, remaining balls, wickets) | **Supported now** | Directly backed by all 4 `chase_win` models (`AUC 0.877–0.934`, `ECE 0.018–0.050`). | Add `POST /simulations/chase-grid` (fast deterministic vectorized sweep across target × remaining balls/wickets on the 8 GB CPU laptop in `< 15 ms`, zero Monte Carlo needed) plus `scheduled_overs` support. |
| **E. Test Match Scenario Simulator** (multi-innings state, lead/deficit, win/draw/loss) | **Supported now (Men's `Test` & `First-Class`)**; **Blocked (Women's `Test` & `First-Class`)** | `test_fc_male_outcome_3class_v1` & `test_fc_male_score_inn1_v1` directly support 1st–4th innings, `team1_lead`, `match_balls_elapsed`, and calibrated `team1_win / team2_win / draw`. Women's Test has only `24` matches (`test_fc_female_insufficient_v1`). | Add clear lead/deficit summary helpers, innings-4 remaining-target awareness, and strict `UNSUPPORTED_MODEL_COHORT` block for `Test_FC female`. |
| **F. Hundred Simulator** (5-ball overs, 100-ball innings) | **Supported now** *(needs G.2 `overs_delta` fix)* | `simulator.py` enforces `balls_per_over=5`, `max_legal_balls=100`, `is_hundred=1.0`, rejects `.5–.9` overs, and runs across Men's & Women's Hundred (`(T20, male/female)`). | Fix 5-ball `overs_delta` conversion via legal balls and allow optional `balls_completed` (`0..99`) input for Hundred analysts. |
| **G. Scenario Comparison** (Baseline vs multiple counterfactuals) | **Partially supported now** -> **Full in G.2** | Currently capped at 1 `scenario` object inside `WhatIfSimulationRequest`. | Support batch comparison (`scenarios` list up to `5` named counterfactuals in `POST /simulations/compare`) returning unified win/draw/score deltas, sensitivity drivers, and uncertainty bands. |
| **H. Pace/Spin, LHB/RHB, Weather/Dew & Toss Future Outcomes** | **Unsupported** | Absent in Cricsheet Parquet tables (`UNSUPPORTED_MATCHUP_NOTICES`). | Surface explicit `unsupported` disclosures; never fabricate inputs or outputs. |

---

## 5. CPU / 8 GB RAM Performance & Architecture Constraint Check

- **Deterministic CPU Scoring Beats Heavy Monte Carlo:** All 14 JSON models are closed-form linear/logistic/softmax models running vectorized NumPy operations in **< 25 ms per request** (`phase5` baseline verified `24.33 ms` including HTTP handling). Evaluating 5 counterfactual scenarios or a `6 × 6` Target-vs-Balls chase sensitivity grid requires only 1 vectorized matrix multiplication (~36 rows -> **< 5 ms**), avoiding noisy, slow 10,000-trial ball-by-ball Monte Carlo loops on the Intel i3-1215U 8 GB laptop.
- **Zero-Leakage Guarantee:** Every simulation strictly reads trained `data/models/*.json` artifacts + `< match_date` priors from `priors_snapshot.json` (and historical presets only load states strictly at the selected historical checkpoint without peeking at future match result features).
