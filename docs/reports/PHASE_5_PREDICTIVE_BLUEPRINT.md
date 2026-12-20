# Phase 5, Step 1 — Predictive Intelligence: Data Audit & Modelling Blueprint

**Status:** Read-Only Audit & Blueprint Completed (No models implemented yet)  
**Target Environment:** Windows 11, Python 3.12.4 (`.venv`), Intel Core i3-1215U, 8 GB RAM (7.73 GB usable), Intel UHD integrated graphics (CPU-only, no NVIDIA GPU)  
**Data Sources:** 8 canonical Parquet tables in `data/processed/` (`5.13 MB` total on disk; `112.73 MB` full uncompressed Pandas RAM)

---

## 1. Dataset Audit (All 8 Canonical Parquet Tables)

All 8 processed Parquet datasets in `data/processed/` were audited in read-only mode. Total footprint is `5.13 MB` on disk and `112.73 MB` when every column across all 8 tables is loaded into Pandas simultaneously.

### 1.1 Table Inventory & Resource Footprint

| Table | Rows | Columns | Disk Size | Pandas RAM (All Cols) | Primary Role in Phase 5 |
|---|---:|---:|---:|---:|---|
| `deliveries.parquet` | 295,732 | 32 | 3.87 MB | 109.57 MB | Ball-by-ball match states, phase progression, causal player/team rolling stats |
| `innings.parquet` | 2,514 | 20 | 0.10 MB | 0.41 MB | Innings totals, wickets, legal balls, targets, shortened-innings flags |
| `matches.parquet` | 1,243 | 32 | 0.14 MB | 0.50 MB | Match outcomes, season/date ordering, venue, toss, D/L & tie flags |
| `match_teams.parquet` | 2,486 | 6 | 0.03 MB | 0.14 MB | Exactly 2 team rows per match (`team_order`, `is_toss_winner`, `is_match_winner`) |
| `players.parquet` | 18,698 | 7 | 0.78 MB | 1.55 MB | Player lookup (`964` IPL players via `is_ipl_player == True`) |
| `player_aliases.parquet` | 8,518 | 3 | 0.16 MB | 0.43 MB | Name-to-ID resolution (`5,918` distinct players mapped) |
| `venues.parquet` | 591 | 6 | 0.05 MB | 0.13 MB | Venue lookup (`36` IPL venues via `is_ipl_venue == True`) |
| `teams.parquet` | 15 | 4 | < 0.01 MB | < 0.01 MB | Canonical franchise IDs (`10` active, `5` historical/defunct) |
| **Total** | — | — | **5.13 MB** | **112.73 MB** | Entire dataset fits comfortably inside 8 GB RAM (column-pruned < 50 MB) |

### 1.2 Detailed Schema, Types & Missingness Audit

1. **`matches.parquet` (`1,243` rows, `32` columns, `2008-04-18` to `2026-05-31`, `19` seasons):**
   - **Zero-null core fields:** `match_id`, `data_version`, `created_date`, `revision`, `season`, `competition` (1 value), `match_date`, `end_date`, `date_count`, `venue_id` (`36`), `raw_venue_name` (`41`), `balls_per_over` (always `6`), `overs_limit` (always `20`), `gender` (always 1 value), `match_type` (always 1 value), `toss_winner_team_id` (`15`), `raw_toss_winner` (`19`), `toss_decision` (`field`: `825`, `bat`: `418`), `innings_count`.
   - **Expected nullable fields:**
     - `match_number` (`74` nulls — playoff/final or unnumbered fixtures), `stage` (`1,169` nulls — populated only for playoffs/knockouts), `city` (`51` nulls — e.g. neutral/UAE venues where city was omitted in feed).
     - `winner_team_id` & `raw_winner` (`25` nulls = `16` tied matches + `9` no-result/abandoned matches).
     - `win_by_runs` (`685` nulls), `win_by_wickets` (`583` nulls).
     - `outcome_result` (`1,218` nulls; non-null: `tie`: `16`, `no result`: `9`).
     - `outcome_method` (`1,220` nulls; non-null: `D/L`: `23`).
     - `eliminator_team_id` & `raw_eliminator` (`1,227` nulls; non-null: `16` Super Over winners).
     - `player_of_match_id` & `raw_player_of_match` (`9` nulls — matches the `9` no-result matches).

2. **`innings.parquet` (`2,514` rows = `2,480` normal innings + `34` Super Over innings, `20` columns):**
   - Normal innings breakdown: `1,243` first innings + `1,237` second innings (`6` matches had only 1 innings due to abandonment/no result).
   - Zero-null keys/totals: `innings_id`, `match_id`, `innings_number` (`1..6`), `batting_team_id`, `bowling_team_id`, `is_super_over`, `has_powerplay_meta`, `has_miscounted_overs`, `absent_hurt_count`, `total_runs`, `total_extras`, `total_wickets`, `total_deliveries`, `legal_deliveries`.
   - Nullable metadata: `target_runs` & `target_overs` (`1,277` nulls = first innings + Super Over 1st innings; populated on normal 2nd innings), `powerplay_from` & `powerplay_to` (`34` nulls = the `34` Super Over innings).

3. **`deliveries.parquet` (`295,732` rows = `295,557` normal + `175` Super Over, `32` columns):**
   - Legal deliveries in normal innings: `284,465` (`11,092` wides/no-balls in normal innings).
   - Zero-null columns (29 of 32): IDs (`delivery_id`, `match_id`, `innings_id`), ball coordinates (`innings_number`, `over_number`, `ball_in_over`, `delivery_seq`, `actual_delivery`, `phase`, `is_super_over`, `is_legal_delivery`), player IDs/names (`batter_id`, `bowler_id`, `non_striker_id`), run splits (`runs_batter`, `runs_extras`, `runs_total`, `extras_*`), flags (`is_wicket`, `has_review`, `has_replacement`), and `fielder_names` (Arrow `list<string>`).
   - Nullable wicket columns (`281,027` nulls = non-wicket balls; `14,705` wickets total): `wicket_kind` (`caught`: 9,321; `bowled`: 2,460; `run out`: 1,194; `lbw`: 883; `caught and bowled`: 410; `stumped`: 388; `hit wicket`: 20; `retired hurt`: 19; `retired out`: 6; `obstructing the field`: 4), `player_out_id`, `raw_player_out_name`.
   - Phase breakdown: `middle` (`134,012`), `powerplay` (`92,182`), `death` (`67,006`), `shortened_post_powerplay` (`2,357`), `super_over` (`175`).

4. **Lookup & Bridge Tables (`match_teams`, `teams`, `venues`, `players`, `player_aliases`):**
   - Complete referential integrity: `match_teams` links every `match_id` to `2` teams (`2,486 = 2 * 1,243`).
   - `teams.parquet`: `15` canonical franchises (`10` active: `csk`, `dc`, `gt`, `kkr`, `lsg`, `mi`, `pbks`, `rcb`, `rr`, `srh`; `5` inactive: `dc_deccan`, `gl`, `ktk`, `pw`, `rps`).
   - `venues.parquet`: `36` IPL venues appear in `matches.parquet` (`31` with `>= 5` matches, `22` with `>= 10` matches, `16` with `>= 20` matches, `5` with `< 5` matches).
   - `players.parquet`: `964` IPL players (`736` unique batters and `576` unique bowlers appear in `deliveries.parquet`). `key_bcci` and `key_cricbuzz` are mostly null and are external identifiers only (not predictive features).

### 1.3 Key Structural Findings & Data Limitations

1. **Strong Era / Regime Shift (Impact Player Rule from 2023+):**
   - Using `has_replacement` in `deliveries.parquet`: matches with replacements jumped from `1–5` per season (`2007/08–2022`) to `74` (`2023`), `71` (`2024`), `73` (`2025`), and `73` (`2026`).
   - Clean full/all-out 1st-innings mean scores shifted upward accordingly:
     - `2007/08–2022`: seasonal means ranged from `150.33` (`2009`) to `172.07` (`2018`) and `171.12` (`2022`).
     - `2023`: `182.99` (`median 182.0`, `std 30.50`)
     - `2024`: `190.06` (`median 186.0`, `std 38.62`)
     - `2025`: `191.58` (`median 196.0`, `std 36.01`)
     - `2026`: `195.77` (`median 201.0`, `std 36.71`)
   - **Implication:** Unweighted all-time averages (`2008–2022`) systematically under-predict `2024–2026` IPL scoring unless era regime (`season >= 2023`) and recency decay are modelled explicitly.
2. **Outcome Anomalies & Filtering Rules (Reusing Phase 3 `classify_venue_matches`):**
   - Out of `1,243` matches: `9` are abandoned/no-result (`innings_count < 2` or `outcome_result == 'no result'`), `23` are `D/L` matches, `14` are shortened non-D/L matches, and `16` are tied normal matches decided by Super Over (`37` total shortened/D/L matches).
   - Exactly **`1,201`** matches are `is_completed_normal_match` (`20`-over structure, non-D/L, non-shortened, non-abandoned). Excluding ties leaves **`1,185`** clean completed normal 20-over decided matches (`147,114` 1st-innings deliveries + `137,887` 2nd-innings deliveries = `285,001` deliveries).
   - Including non-tie D/L matches gives `1,195` decided matches (`616` toss winners won = `51.55%`; chasing team won `650 / 1,195 = 54.39%`, or `646 / 1,185 = 54.51%` in clean 20-over matches).
3. **Missing Real-World Cricket Signals in Cricsheet:**
   - No pitch report, soil/boundary dimensions, weather/dew/humidity, or floodlight timing.
   - No pre-toss playing XI / Impact Sub nomination list before ball 1 (lineups are only observable implicitly as batters/bowlers appear during play).
   - No bowling style (`pace`/`spin`), batter handedness, release speed, swing/seam, or ball-tracking coordinates.
   - Five active/inactive franchises have `<= 77` matches (`gt: 77`, `dc_deccan: 75`, `lsg: 72`, `pw: 46`, `gl: 30`, `rps: 30`, `ktk: 14`), and `5` venues have `< 5` matches.

---

## 2. Prediction Target Definitions

### Target A: First-Innings Total Score Prediction
- **Prediction Unit:**
  - *Sub-task A1 (Pre-match / Start-of-innings):* 1 row per clean 1st innings (`1,202` normal full/all-out non-D/L 1st innings, or `1,185` clean completed normal 20-over matches).
  - *Sub-task A2 (Live In-Innings Projection):* 1 row per legal-ball/over snapshot in 1st innings (`~147,114` clean 1st-innings deliveries, or end-of-over checkpoints `~23,800` snapshots).
- **Target Variable:** `total_runs` of `innings_number == 1` (`is_super_over == False`), continuous integer (`min=67`, `mean=169.75`, `median=168.0`, `std=33.14`, `max=287` across `1,202` clean 1st innings).
- **Required Input Features:**
  - Pre-match: `venue_id` (causal shrinking historical 1st-innings par score & scoring rate), `batting_team_id` & `bowling_team_id` causal rolling 1st-innings run rate / wickets-lost rate / bowling economy, `toss_winner_team_id`, `toss_decision`, `is_impact_player_era` (`season >= 2023`), seasonal global baseline.
  - Live (for A2): `current_score`, `legal_balls_completed` (or `overs_completed`), `wickets_lost`, current `phase`, recent 3-over / 5-over run rate & wickets lost (`rolling_last_18_balls`, `rolling_last_30_balls`), active crease batter/bowler causal priors (only once observed in innings).
- **Historical Sample Size:** `1,202` clean 1st innings (`1,243` total; `29` shortened `<120` balls and `<10` wickets, `11` of which are `D/L` and `5` `no result`, excluded from full-20-over target training).
- **Known Limitations:** Cannot observe unrecorded pitch conditions, dew forecast, or exact pre-match batting order / Impact Sub choice prior to play; `std` expanded from `~28–30` pre-2023 to `36–38.6` in `2024–2026`.
- **Evaluation Metrics:** `MAE` (runs), `RMSE` (runs), `R²`, `Within-±10 runs (%)`, `Within-±15 runs (%)`, plus interval coverage (`[p25, p75]` 50% empirical coverage).

### Target B: Match Winner / Win Probability Prediction
- **Prediction Unit:**
  - *Sub-task B1 (Pre-match):* 1 row per decided match (`1,185` clean completed normal 20-over decided matches; sensitivity check on `1,195` incl. D/L), evaluated from Team 1 (`team_order == 1`) or Batting-First team perspective.
  - *Sub-task B2 (Live In-Match Win Probability):* Match-state snapshots across both innings (`~285,001` clean normal 20-over deliveries, or over-end checkpoints `~46,000` states).
- **Target Variable:** Binary `y in {0, 1}` indicating whether the reference team (`batting_first_team` or `team_order == 1`) won (`winner_team_id == reference_team_id`), excluding `9` no-result and `16` tied Super Over matches (or treating Super Over winner separately only as robustness check).
- **Required Input Features:**
  - Pre-match: Team A vs Team B causal rolling win rate / net run rate proxy (past matches only), causal H2H win rate (with strong Bayesian prior due to small H2H samples), venue chase win bias (`chase_win_pct` shrunk toward global prior), `toss_decision`, `toss_winner_team_id`, `is_impact_player_era`.
  - Live 1st innings: `innings_number == 1`, `current_score`, `balls_remaining`, `wickets_in_hand`, projected 1st-innings score delta over causal venue par score.
  - Live 2nd innings: delegates seamlessly to Target C chase state (`runs_needed`, `balls_remaining`, `wickets_in_hand`, `required_run_rate`, `current_run_rate`, team/venue priors).
- **Historical Sample Size:** `1,185` clean completed normal matches (`1,218` total matches with non-null `winner_team_id`); `~285,001` clean ball states.
- **Known Limitations:** Pre-match signal is inherently noisy in T20 (`toss` alone gives only `51.55%` win rate); squad turnover between IPL mega-auctions (`2011`, `2014`, `2018`, `2022`, `2025`) weakens multi-year franchise averages unless decayed by recency.
- **Evaluation Metrics:** `Brier Score` (primary proper scoring rule), `Log Loss` (cross-entropy), `ROC-AUC`, `Expected Calibration Error (ECE)` across 10 probability decile bins, and `Accuracy` (secondary).

### Target C: Second-Innings Chase Outcome Prediction
- **Prediction Unit:** 1 row per 2nd-innings ball/over state in clean completed 20-over decided matches (`1,185` chases, `137,887` deliveries; ~`22,500` over-end states).
- **Target Variable:** Binary `chase_won in {0, 1}` (`batting_team_id == winner_team_id`). Historical base rate in dataset: `646 / 1,185 = 54.51%`.
- **Required Input Features:**
  - `target_runs` (`target_runs` non-null in all `1,185` clean chases; `target_overs == 20.0` in all `1,185`), `runs_scored`, `runs_remaining = target_runs - current_score`, `balls_completed`, `balls_remaining = 120 - legal_balls_completed`, `wickets_lost`, `wickets_in_hand = 10 - wickets_lost`, `current_run_rate`, `required_run_rate = runs_remaining * 6 / max(balls_remaining, 1)`, `run_rate_diff = current_rr - required_rr`, `dls_par_resource_proxy` (remaining scoring capacity by overs & wickets), causal venue `chase_win_pct`, causal team chase/defend strengths, `is_impact_player_era`.
- **Historical Sample Size:** `1,185` clean 2nd innings (`137,887` deliveries). *Note:* This is by far the **strongest, highest-signal predictive problem** in the dataset because scoreboard pressure (`runs_remaining`, `balls_remaining`, `wickets_in_hand`) dominates outcomes.
- **Known Limitations:** `23` D/L shortened chases and `16` tied chases excluded from clean training (`target_overs < 20.0` alters RRR dynamics); Impact Sub extra batter depth (`2023+`) shifts wicket-in-hand value slightly in late chases.
- **Evaluation Metrics:** `Brier Score`, `Log Loss`, `ROC-AUC`, `ECE` (calibration), plus stage-stratified metrics (Overs `1–6`, `7–15`, `16–20`, and "close chases" where `RRR` is between `6.0` and `14.0`).

### Target D: What-If Match-State Simulation
- **Prediction Unit:** Synthetic or live single match-state query supplied by a user (`1` request -> projected score distribution + win probability + scenario sensitivity grid).
- **Required Input Features:**
  - Required core inputs: `innings_number` (`1` or `2`), `current_score`, `overs_completed` (validated to legal `0.0..19.5` / `0..120` legal balls), `wickets_lost` (`0..9`), `target_runs` (required when `innings_number == 2`, forbidden or ignored when `1`).
  - Optional context inputs: `batting_team_id`, `bowling_team_id`, `venue_id`, `era` (defaulting to modern `2023+` Impact Player regime).
- **Target Variable:** Joint prediction bundle derived from Targets A, B, and C:
  1. Projected final innings score (`mean`, `p25`, `p50`, `p75` range) for 1st innings (or projected final total / chase completion margin for 2nd innings).
  2. Chasing/batting team win probability (`p_win`, calibrated `[0, 1]`).
  3. Resource / required-run-rate diagnostics (`runs_needed`, `balls_remaining`, `required_rr`, `venue_par_score`, `sample_warnings`).
- **Historical Sample Size:** Backed by all `1,185–1,202` clean historical matches and `285,001` normal deliveries, constrained where `venue_id` has `< 5` historical matches (`5` of `36` IPL venues).
- **Known Limitations:** User-entered arbitrary states (e.g., `180/1 in 6 overs` or `MI vs CSK at a low-sample venue`) may lie outside dense training support and require smooth statistical extrapolation plus explicit UI warnings.
- **Evaluation Metrics:** Inherited from Targets A & C on real historical checkpoints held out chronologically (`MAE` on projected 1st-innings score at Overs `6, 10, 15`; `Brier Score` / `Log Loss` / `ECE` on win probability at Overs `6, 10, 15, 18`), plus monotonicity checks (more runs / fewer wickets / more balls remaining must never decrease win probability).

---

## 3. Feature Availability & Leakage Classification

| Category | Exact Columns / Constructed Features | Safe to Use? | Notes |
|---|---|---|---|
| **Pre-Match Match Metadata** | `match_date`, `season`, `venue_id`, `team_id` (`match_teams`), `toss_winner_team_id`, `toss_decision`, `is_impact_player_era` (`season >= 2023`) | **YES** | Known before ball 1. Map `season` strictly chronologically. |
| **Live Scoreboard State** | `innings_number`, `legal_balls_completed`, `overs_completed`, `runs_total` (cumulative), `wickets_lost` (cumulative), `phase`, `target_runs` (inn 2 only) | **YES (at state `t`)** | Must be computed strictly using deliveries `<= seq_t` within the innings. |
| **In-Innings Rolling State** | Cumulative boundaries (`4s`/`6s`), dot-ball %, runs/wickets in last `18` and `30` legal balls | **YES (at state `t`)** | Strictly causal prefix within the current innings (`<= seq_t`). |
| **Causal Historical Priors** | Venue avg 1st-innings score, venue chase win %, team rolling win rate / batting RR / bowling economy, batter/bowler historical SR & Econ | **YES (only `< match_date`)** | Must compute strictly on matches with `match_date < current_match_date` and apply empirical Bayes shrinkage toward global/era prior. |
| **Post-Match Leakage Fields** | `winner_team_id`, `win_by_runs`, `win_by_wickets`, `outcome_result`, `outcome_method`, `eliminator_team_id`, `player_of_match_id`, `innings.total_runs` (for inn 1 live prediction), `innings.total_wickets`, `innings.legal_deliveries` | **NO (Target / Exclude)** | Only `target` labels or post-hoc filters; never enter feature vectors `X`. |
| **External / Non-Data Fields** | `data_version`, `created_date`, `revision`, `key_cricinfo`, `key_bcci`, `key_cricbuzz`, `raw_*` names | **NO** | Ingestion metadata or unnormalized aliases; use canonical IDs only. |
| **Missing Real-World Signals** | Pitch report, dew, weather, pre-match Playing XI, bowling style (`pace`/`spin`), batter handedness | **UNAVAILABLE** | Absent from Cricsheet; handle via uncertainty intervals and explicit simulator caveats. |

---

## 4. Data Leakage Prevention Strategy

1. **Strict Match-Level Grouping:**
   - Never split deliveries randomly. Every delivery and snapshot belonging to a `match_id` **must** reside in the exact same split (`train`, `validation`, or `test`).
2. **Causal Point-in-Time Feature Store (Strict `< match_date`):**
   - For any match played on `D`, all historical venue, team, H2H, and player priors must aggregate only matches with `match_date < D` (with `match_id` tie-breaking sorted deterministically on same-day doubleheaders so match 2 never leaks match 1 if same-day, or strictly `match_date < D` for complete daily isolation).
   - **No full-season Phase 3 API leakage:** Phase 3 endpoints/functions (`compute_venue_stats()`, `compute_team_records()`, `compute_batting_stats()`) aggregate across entire seasons or all time. Predictive training pipelines **must NOT** call season-total aggregates as features; they must use causal expanding/exponentially-decayed historical windows computed strictly prior to `match_date`.
3. **Bayesian / Empirical Shrinkage for Low-Sample Entities:**
   - Shrunk estimate:
     $$\hat{\mu}_{\text{entity}} = \frac{n \cdot \bar{x}_{\text{entity}} + m \cdot \bar{x}_{\text{global\_era}}}{n + m}$$
     where $n$ is prior historical matches/balls (`< match_date`) and $m$ is prior weight (e.g., $m = 5$ matches for venues per `MIN_VENUE_COMPLETED_MATCHES`, $m = 10$ matches for teams). New teams (`gt`, `lsg` in `2022`) or rare venues (`< 5` matches) gracefully fall back to the era baseline without zero-division or extreme variance.
4. **No Intra-Innings Future Peeking:**
   - Features at ball `k` (`delivery_seq == k`) only see cumulative stats from deliveries `1..k`. `innings.total_runs` is only a regression target (in 1st innings) or a known constant in 2nd innings (`target_runs` from completed 1st innings).
   - `has_miscounted_overs` / `outcome_method == 'D/L'` / shortened matches are flagged before training; pre-match/full-20-over target training excludes D/L and shortened matches so post-hoc rain truncation does not corrupt run-rate targets.

---

## 5. Lightweight CPU-Friendly Model Comparison

Current `.venv` contains `numpy==2.5.5`, `pandas==3.1.2`, `pyarrow==26.0.1`, `pydantic==2.14.4`, `fastapi==0.165.1`, and `pytest==9.2.0` (`scikit-learn` is **not** installed). Model selection evaluates both a **zero-new-dependency track (`numpy`/`pandas`)** and an **optional `scikit-learn` track** (only if justified and explicitly approved in Step 2):

| Model Family | Suitable Targets | Compute Cost (i3 / 8 GB RAM) | Pros for CricIntel AI | Cons / Risks | Verdict |
|---|---|---|---|---|---|
| **1. Empirical Par-Score & Resource Table Baseline** | A, B, C, D | < 50 ms fit, < 1 ms inference (`numpy`/`pandas`) | Zero new deps; domain-faithful (overs × wickets remaining); guaranteed monotonic; fully interpretable | Linear/additive limits if team/era interactions grow complex | **Mandatory Baseline** (Benchmark #1 for all targets) |
| **2. Ridge / ElasticNet Linear Regression (with Splines/Interactions)** | A1, A2 (Score) | < 100 ms fit, < 1 ms inference (closed-form `numpy.linalg.solve` or `sklearn`) | Handles correlated features (`score`, `balls`, `wickets`); tiny memory; can run purely in `numpy` without `sklearn` | Cannot natively enforce non-linear ceiling effects unless feature-engineered | **Recommended Primary for Target A** |
| **3. L2-Regularized Logistic Regression + Calibration (Platt / Isotonic)** | B1, B2, C (Win / Chase Prob) | 0.5–3s fit on ~46k over-states or ~285k balls (`numpy` IRLS/L-BFGS or `sklearn`) | Naturally outputs well-calibrated probabilities; fast; interpretable coefficients (`run_rate_diff`, `wickets_in_hand`, `balls_left`); trivial JSON serialization | Requires explicit interaction features (e.g., `wickets_in_hand * balls_remaining`, `RRR * sqrt(balls_remaining)`) | **Recommended Primary for Targets B & C** |
| **4. Poisson / Negative Binomial GLM** | A2 (Remaining runs count) | 0.5–2s fit (`numpy` IRLS) | Models non-negative discrete count data (`remaining_runs`) and heteroscedastic variance naturally | Overdispersion in T20 (`std ~36` in 2024–2026) requires Negative Binomial or empirical residual quantiles | **Optional Comparison vs Ridge** |
| **5. Random Forest / HistGradientBoosting** | A2, B2, C | 5–25s fit on CPU (`sklearn`); larger artifact size & higher overfitting risk on ~1,185 matches | Captures non-linear interactions (`RRR × wickets × death overs`) automatically | Requires adding `scikit-learn`; risks probability miscalibration & non-monotonic What-If curves without monotonic constraints; prone to overfit `1,185` matches' venue/team IDs | **Secondary Challenger Only** — adopt only if chronological CV proves meaningful `Brier` / `MAE` gain over calibrated Logistic/Ridge |

---

## 6. Chronological Split Design

Matches are strictly ordered by `(match_date, match_id)` across all `19` IPL seasons (`2008-04-18` to `2026-05-31`).

### 6.1 Fixed Chronological Hold-Out Splits

| Split | Seasons Covered | Date Range | Total Matches | Clean 20-Over Decided Matches | Normal Deliveries | Purpose |
|---|---|---|---:|---:|---:|---|
| **Train** | `2007/08` – `2023` (16 seasons) | `2008-04-18` to `2023-05-29` | 1,024 | 977 | 243,656 | Fit model parameters & historical priors (includes 1 Impact Player season: `2023`) |
| **Validation** | `2024` (1 season) | `2024-03-22` to `2024-05-26` | 71 | 70 | 17,103 | Hyperparameter tuning (L2 penalty, recency half-life, shrinkage $m$), feature selection, calibration fit |
| **Hold-Out Test** | `2025` – `2026` (2 seasons) | `2025-03-22` to `2026-05-31` | 148 | 138 | 34,798 | Strictly untouched final generalization evaluation (`2` full modern seasons!) |
| **Total** | `19` seasons | `2008-04-18` to `2026-05-31` | **1,243** | **1,185** | **295,557** | — |

### 6.2 Expanding-Window Walk-Forward Cross-Validation (Tuning)
Because `2024` alone has only `70` clean matches, hyperparameter and recency-weighting selection will additionally use **expanding-window seasonal walk-forward CV** inside `Train + Val`:
- Fold 1: Train `<= 2019` -> Evaluate `2020/21`
- Fold 2: Train `<= 2020/21` -> Evaluate `2021`
- Fold 3: Train `<= 2021` -> Evaluate `2022`
- Fold 4: Train `<= 2022` -> Evaluate `2023`
- Fold 5: Train `<= 2023` -> Evaluate `2024`

All causal rolling priors reset/advance strictly chronologically; **no future season ever enters earlier folds**. Note that Fold 4 (`2023`) specifically stress-tests adaptation to the Impact Player scoring jump (`171.12 -> 182.99`), validating whether recency decay (e.g., half-life of `3–5` seasons or era indicator `season >= 2023`) improves out-of-time accuracy.

---

## 7. Backtesting Methodology

1. **Snapshot Granularity for Fair In-Match Evaluation:**
   - Ball-by-ball training (`~285k` rows) risks weighting long innings more heavily. Backtesting will compute **match-balanced metrics** (equal weight per match at standardized checkpoints: Overs `0, 3, 6, 10, 12, 15, 18, 19`) in addition to all-ball averages.
2. **Baseline Benchmarks Every Model Must Beat:**
   - *Score Baseline:* Causal era-adjusted venue par score + remaining-overs resource projection (`current_score + venue_par * (1 - resource_used)`).
   - *Pre-Match Win Baseline:* Historical chasing win bias (`~54.5%`) / toss-conditional base rate (`~51.6%`).
   - *Chase Win Baseline:* Simple `Required Run Rate vs Par` heuristic / uncalibrated resource curve.
3. **Target-Specific Metric Suite:**
   - **Target A (Score):** `MAE`, `RMSE`, `R²`, `±10 runs hit rate`, `±15 runs hit rate`, and `[p25, p75]` empirical coverage.
   - **Targets B & C (Win & Chase Probability):** `Brier Score`, `Log Loss`, `ROC-AUC`, `ECE` (10 bins `[0.0–0.1, ..., 0.9–1.0]`), and calibration slope/intercept.
4. **Stratified Error Reporting:**
   - Every backtest report will slice results by:
     - **Season** (`2024` validation, `2025` and `2026` held-out separately).
     - **Innings & Phase / Over Bucket** (`Powerplay 1–6`, `Middle 7–15`, `Death 16–20`).
     - **Match Closeness** (e.g., `|RRR - CRR| <= 2.5` vs run-away chases) and **High- vs Low-Sample Venues** (`>= 10` matches vs `< 5` matches).

---

## 8. What-If Match Simulator Architecture (Module 5 Blueprint)

### 8.1 Planned Backend & Persistence Integration
Consistent with `DEVELOPMENT_ROADMAP.md` and Phase 4 conventions (`src/api/`, `src/services/sqlite_store.py`):
- **New Service:** `src/services/simulator.py` (loads frozen, lightweight JSON/NPZ model artifacts from a local `data/models/` registry at startup or lazily cached in memory).
- **New SQLite Table (`data/app.db`):** `model_runs` (tracking `run_id`, `model_name`, `model_version`, `target_type`, `train_seasons`, `val_seasons`, `test_seasons`, `metrics_json`, `artifact_path`, `created_at` UTC, `is_active`).
- **New API Router (`src/api/routers/simulations.py`):**
  - `POST /api/v1/simulations/what-if` — stateless What-If match-state prediction using the active calibrated models.
  - `GET /api/v1/models` — lists trained `model_runs`, chronological split metadata, and backtest metrics (read-only transparency).
  - Standard `{data, meta, provenance}` envelope and standard `{error, code, message, details}` validation (`422` for impossible states like `wickets_lost == 10` or `overs_completed > 20.0`).

### 8.2 What-If Input & Output Contract
- **Inputs:**
  - `innings_number`: `1` or `2`
  - `current_score`: integer `>= 0`
  - `overs_completed`: float/string valid cricket overs (`0.0` to `19.5`, convertible cleanly to `0..119` legal balls; `20.0` terminal state handled edge-safely)
  - `wickets_lost`: integer `0..9`
  - `target_runs`: integer `>= 1` (required if `innings_number == 2`, rejected/null if `innings_number == 1`)
  - `batting_team_id`, `bowling_team_id`, `venue_id`: optional canonical IDs (validated against `teams.parquet` / `venues.parquet`; falls back to shrunk era priors if omitted or `< MIN_VENUE_COMPLETED_MATCHES`)
- **What Can Be Predicted Directly From Data vs Explicit Assumptions:**
  - *Directly Data-Backed:*
    - Score trajectory expectations given `(overs_completed, wickets_lost, current_score)` in T20 IPL cricket.
    - Calibrated 2nd-innings chase win probability given `(runs_needed, balls_remaining, wickets_in_hand, RRR)` and 1st-innings win probability from projected score vs venue par.
    - Causal shrunk team (`batting_team_id`, `bowling_team_id`) and venue (`venue_id`) scoring adjustments where historical sample size meets `MIN_VENUE_COMPLETED_MATCHES = 5` / `MIN_TEAM_DECIDED_MATCHES = 3`.
  - *Explicit Modelling Assumptions (Always Surfaced in API `assumptions` / `warnings`):*
    - Assumes a standard `20`-over non-D/L IPL match under modern (`2023+` Impact Player) scoring conditions unless specified otherwise.
    - Assumes average remaining playing XI quality (since Cricsheet lacks pre-match lineups, crease batter skills for hypothetical future overs, and Impact Sub intent).
    - Assumes neutral weather/dew and pitch deterioration (unobserved in dataset).
    - Clamps extreme synthetic combinations (e.g., `target_runs = 350`) with a clear `out_of_distribution_warning` flag.

---

## 9. Hardware & Dependency Requirements

- **Memory Budget (8 GB RAM Limit):**
  - Full canonical dataset on disk is `5.13 MB`; full Pandas load of all 8 tables is `112.73 MB`.
  - Column-pruned feature matrices (`~285k` normal deliveries with ~`15` numeric columns in `float32`/`int32`) occupy **`< 25 MB` RAM** (`< 150 MB` peak during causal feature joins).
  - Pre-aggregated over-level training snapshots (`~46k` rows) occupy **`< 5 MB` RAM**.
  - Fits comfortably within the 7.73 GB usable RAM alongside FastAPI, SQLite, and OS overhead.
- **Compute Budget (Intel Core i3-1215U, CPU-Only):**
  - Ridge Regression, Logistic Regression, and Poisson/Resource models train on `~46k–243k` rows in **`< 5` seconds** on CPU and serve single What-If requests in **`< 5` milliseconds**.
  - No GPU, PyTorch, TensorFlow, external LLM calls, or paid cloud APIs are required.
- **Python Dependencies Strategy:**
  - **Already installed in `.venv`:** `numpy==2.5.5`, `pandas==3.1.2`, `pyarrow==26.0.1`, `fastapi==0.165.1`, `pydantic==2.14.4`, `pytest==9.2.0`.
  - **Option A (Zero New Packages):** Pure `numpy` + `pandas` implementation of Empirical Resource Baselines, Ridge Regression (`numpy.linalg.solve` with Cholesky/SVD), L2 Logistic Regression (vectorized Newton-IRLS / L-BFGS-like Newton step), and isotonic/binned calibration — **zero package additions required**.
  - **Option B (Optional `scikit-learn` if GBDT/RF Challengers Requested):** Currently **not** installed. Should only be added in a later step if explicit user approval is granted and benchmark testing shows non-linear models justify the extra dependency.

---

## 10. Recommended Implementation Sequence (For Upcoming Phase 5 Steps)

1. **Step 5.2 — Causal Feature Pipeline & Chronological Split Builder (`src/ml/features.py`, `src/ml/splits.py`):**
   - Build match-grouped chronological splitter (`<=2023` Train, `2024` Val, `2025–2026` Test) and strictly causal `< match_date` shrunk venue/team/era rolling feature generator, with leakage unit tests proving future matches cannot alter past features.
2. **Step 5.3 — Baseline Models & Chronological Backtest Harness (`src/ml/baselines.py`, `src/ml/backtest.py`):**
   - Implement empirical resource/par-score baseline + uncalibrated heuristic win baseline; generate first benchmark report across `2024` Val and `2025–2026` Test.
3. **Step 5.4 — Target C (2nd-Innings Chase Win Probability) & Target A (1st-Innings Score) Models (`src/ml/models.py`):**
   - Prioritize **2nd-Innings Chase Win Probability** and **1st-Innings Score Projection** first (highest signal-to-noise ratio in T20 data), using L2 Logistic Regression + Calibration and Ridge Regression (optionally comparing a challenger model if approved), evaluated against Step 5.3 baselines.
4. **Step 5.5 — Target B (Unified Live + Pre-Match Win Probability) & Target D (What-If Simulator) + Persistence & API:**
   - Add `model_runs` table to `src/services/sqlite_store.py`, create `src/services/simulator.py`, and expose `POST /api/v1/simulations/what-if` and `GET /api/v1/models` with contract, monotonicity, and provenance tests.
5. **Step 5.6 (Optional / Only If Scoped & Licensed) — Narrow CV Prototype:**
   - Only explore Colab-compatible narrow CV experiment if verified open labels and licences support it; keep strictly decoupled from core tabular simulator.
