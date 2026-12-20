# CricIntel AI — Module 4: Tactical Matchup Finder
## Phase F.1 Technical Architecture & Implementation Roadmap

**Date:** 2026-12-13  
**Target Platform:** FastAPI + Universal Parquet (`11.74M` deliveries) + SQLite + React 18 / TypeScript / Vite (Windows 11, Intel i3-1215U, 8 GB RAM, CPU-only)  
**Design Invariant:** Preserve existing `/api/v1/matchups`, `/api/v1/explainer/matchup`, Home Dashboard, Match Centre, Cricket DNA (`D.1–D.5`), and Opponent Exploitation (`E.1–E.5`) intact.

---

## 1. System Architecture & Data Flow

Module 4 sits cleanly alongside `player_dna.py` (Module 2) and `exploitation.py` (Module 3), reusing `load_player_dna_context()`, `load_cohort_baseline()`, `compute_confidence_score()`, and Hive-partitioned Parquet predicate pushdown:

```text
  React UI (/matchup-finder)
    ├── Direct Duel (Batter vs Bowler)
    ├── Bowler vs Batting Lineup
    ├── Batter vs Bowling Attack
    ├── Squad Lineup vs Attack Matrix (<= 11x11)
    └── Alternative Matchup Explorer
            │  HTTP JSON + Bounded Client Cache (max 32 entries)
            ▼
  FastAPI Router (src/api/routers/matchup_finder.py -> /api/v1/matchup-finder/*)
            │
            ├── Context & Cohort Guard (_prepare_matchup_filters)
            ├── Analytics Engine (src/analytics/matchup_finder.py)
            │     ├── Single-Scan Batch Delivery Reader (batter_ids & bowler_ids in Parquet pushdown)
            │     ├── Exact Metrics + 5-Ball Hundred + Red-Ball Multi-Innings Splits
            │     ├── Empirical Bayes Shrinkage Layer (explicitly labelled is_estimate=True)
            │     ├── Format-Aware Confidence & Recommendation Engine (50/30/20 weights)
            │     └── Alternative Candidate Finder (cohort / squad peer ranking)
            └── Reused Caches (PlayerDNAContext LRU=12, CohortBaseline LRU=16, MatchupDuel LRU=32)
```

---

## 2. Exact Metric Formulas & Scoring Conventions

### 2.1 Core Measured & Derived Matchup Metrics

| Metric | Exact Formula / Rule | Denominator | Attribution & Notes |
|---|---|---|---|
| **Balls Faced** | $\sum \mathbb{1}[\text{extras\_wides} = 0]$ | Deliveries in matchup | No-balls count as balls faced; wides excluded. |
| **Legal Balls Bowled** | $\sum \mathbb{1}[\text{is\_legal\_delivery}]$ | Legal deliveries | Excludes wides and no-balls. |
| **Overs (Format-Safe)** | `format_overs_count(legal_balls, bpo)` | `bpo = 5` (Hundred) / `6` (all others) | Decimal overs $O = \sum (\mathbb{1}[\text{legal}] / \text{bpo}_m)$. |
| **Batter Runs** | $\sum \text{runs\_batter}$ | `balls_faced` | Excludes wides, byes, leg-byes, no-ball penalty extras. |
| **Bowler Runs Conceded** | $\sum (\text{runs\_batter} + \text{extras\_wides} + \text{extras\_noballs})$ | `legal_balls` | Byes, leg-byes, and team penalty runs excluded. |
| **Strike Rate** | $100 \times \text{Batter Runs} / \text{Balls Faced}$ | `balls_faced` | `None` if `balls_faced == 0`. |
| **Economy Rate** | $\text{Bowler Runs Conceded} / O$ | Decimal overs $O$ | Uses 5-ball decimal overs for Hundred. |
| **Bowler Dismissals** | $\sum \mathbb{1}[\text{is\_wicket} \land \text{player\_out\_id}=\text{batter\_id} \land \text{wicket\_kind} \in \text{BOWLER\_CREDITED}]$ | `balls_faced` | Excludes run-outs, retired hurt/not out/out, obstructing. |
| **Non-Bowler Outs (Contextual)** | $\sum \mathbb{1}[\text{is\_wicket} \land \text{player\_out\_id}=\text{batter\_id} \land \text{wicket\_kind} \notin \text{BOWLER\_CREDITED} \cup \text{NON\_DISMISSAL}]$ | Informational count | Displayed separately (e.g., run-outs occurring while facing bowler); never credited to bowler. |
| **Batter Average / Bowl SR** | $\text{Batter Runs} / \text{Dismissals}$ and $\text{Legal Balls} / \text{Dismissals}$ | `dismissals` | `None` if `dismissals == 0`. |
| **Dismissal Rate %** | $100 \times \text{Dismissals} / \text{Balls Faced}$ | `balls_faced` | Probability per ball faced of bowler-credited dismissal. |
| **Batter Dot %** | $100 \times \sum \mathbb{1}[\text{wides}=0 \land \text{runs\_batter}=0] / \text{Balls Faced}$ | `balls_faced` | Matches `matchups.py` & `batting.py` convention. |
| **Bowler Dot %** | $100 \times \sum \mathbb{1}[\text{legal} \land \text{runs\_batter}=0 \land \text{extras\_wides}=0 \land \text{extras\_noballs}=0] / \text{Legal Balls}$ | `legal_balls` | Exact legal dot balls conceded off bat/extras attribution. |
| **Boundary % & Counts** | `fours`, `sixes`, $100 \times (\text{fours}+\text{sixes}) / \text{Balls Faced}$, `boundary_runs_pct` | `balls_faced` / `batter_runs` | Directly counted from `runs_batter == 4` and `6`. |

### 2.2 Multi-Dimensional Matchup Splits
- **Phase-Wise Matchup Splits:** Format-aware partition (`powerplay`, `middle`, `death`, `shortened_post_powerplay` for White-Ball; `new_ball` 1–20 ov, `middle_overs` 20–80 ov, `late_innings` 80+ ov for Red-Ball).
- **Dismissal Mode Breakdown:** Exact distribution of bowler-credited kinds (`caught`, `bowled`, `lbw`, `caught and bowled`, `stumped`, `hit wicket`) + separate `non_bowler_run_outs`.
- **Innings & Chasing vs. Setting Splits:**
  - White-Ball (`T20`, `T20I`, `Hundred`, `ODI`, `List-A`): `Batting First` (`innings_number == 1`) vs. `Chasing` (`innings_number == 2`, further tagged `Won Chase` vs `Lost Chase` outcome context clearly marked retrospective!).
  - Red-Ball (`Test`, `First-Class`): Per `innings_number` (`1st` through `4th Innings`) preserving multi-innings performance differences (new pitch vs. 4th-innings wear proxy).
- **Venue-Contextualized Comparison:** Compares `(Batter A vs Bowler B at Venue V)` alongside `(Batter A vs Bowler B overall)` and `Venue V` cohort baseline (`run_rate`, `balls_per_wicket`).
- **Chronological Match-by-Match History:** Joins matched deliveries back to `matches.parquet` (`match_date`, `competition`, `season`, `venue_name`, `canonical_format`) ordered newest-first, capped cleanly (e.g., `limit=50`) with pagination.

---

## 3. Small-Sample Shrinkage & Confidence Framework

### 3.1 Sample Thresholds (Aligned with `metrics_config.py` & E.1)
| Format Group | Minimum Matchup Gate (`is_low_sample` below) | High-Confidence Target |
|---|---:|---:|
| **`T20`** (`T20`, `T20I`, `Hundred`) | `12` balls (`~2` overs; `2.2` Hundred overs) | `30` balls |
| **`ODI_LA`** (`ODI`, `List-A`) | `24` balls (`4` overs) | `60` balls |
| **`Test_FC`** (`Test`, `First-Class`) | `30` balls (`5` overs) | `90` balls |

### 3.2 Empirical Bayes Conjugate Shrinkage (Explicitly Separate Estimated Layer)
Raw H2H metrics over tiny samples ($n < \text{minimum gate}$) exhibit high binomial/rate variance. Module 4 introduces an **optional, explicitly tagged Empirical Bayes estimate** (`AdjustedEstimate`, `is_estimate = True`) that **never replaces raw observed values**:

1. **Additive Player-vs-Cohort Prior ($\mu_{ij}^{\text{prior}}$):**
   Reusing cached `PlayerDNAContext` baselines ($B_i$ for Batter $i$, $W_j$ for Bowler $j$) and `CohortBaselineSummary` ($C$ for `(format, gender)`):
   $$\mu_{\text{SR}, ij}^{\text{prior}} = \text{clip}\Big(B_{\text{SR}, i} + W_{\text{ER\_equiv\_SR}, j} - C_{\text{SR}},\ \text{min}_{\text{fmt}},\ \text{max}_{\text{fmt}}\Big)$$
   $$\mu_{p_{\text{out}}, ij}^{\text{prior}} = \text{clip}\Big(B_{\text{out/ball}, i} + W_{\text{wkt/ball}, j} - C_{\text{out/ball}},\ 0.005,\ 0.25\Big)$$
   where $W_{\text{ER\_equiv\_SR}, j} = \text{Economy}_j / \text{bpo} \times 100$.
2. **Shrunk Posterior Expectations with Format Prior Weight $k$** ($k=36$ balls for `T20`, $60$ for `ODI_LA`, $90$ for `Test_FC`):
   $$\widehat{\text{SR}}_{ij}^{\text{shrunk}} = \frac{n \cdot \text{SR}_{ij}^{\text{obs}} + k \cdot \mu_{\text{SR}, ij}^{\text{prior}}}{n + k}, \qquad \widehat{p}_{\text{out}, ij}^{\text{shrunk}} = \frac{d_{ij} + k \cdot \mu_{p_{\text{out}}, ij}^{\text{prior}}}{n + k}$$
3. **Validation Gate Before F.2/F.3 Merge:** Backtest this shrinkage estimator chronologically on universal splits (`train <= 2022` predicting `test >= 2023` for matchups with `>= 30` total balls) confirming lower RMSE on $\text{SR}$ and Brier/log-loss on dismissal rate than unshrunk small-sample rates.

### 3.3 Deterministic Confidence Score (0–100) & Verdict Status
Reuses `compute_confidence_score()` (`src/analytics/exploitation_rules.py`):
$$\text{Confidence} = 100 \times \big(0.50 \cdot S + 0.30 \cdot M + 0.20 \cdot R\big)$$
- **$S$ (50%):** $\min(1.0, n / \text{high\_target})$.
- **$M$ (30%):** Normalized absolute rate delta between observed H2H and prior baseline $\mu^{\text{prior}}$.
- **$R$ (20%):** Share of matchup balls occurring in trailing 24 months (floored at `0.20` for older rivalries with `n > 0`).
- **Tactical Verdict Gate:** Any matchup with $n < \text{minimum\_gate}$ sets `verdict_status = "suppressed"` (`confidence_score <= 39.0`) and `verdict_summary = "Insufficient direct head-to-head sample for a high-confidence verdict — consult prior baseline and alternatives."`

---

## 4. Proposed Backend API Contracts (`/api/v1/matchup-finder`)

All endpoints return `ApiResponse<T>` with `ProvenanceInfo`, `correlation_disclaimer`, explicit `unsupported_metrics`, and support consistent filters (`scope`, `canonical_format`, `format_group`, `gender`, `competition`, `competition_tier`, `team_type`, `include_domestic`, `season`, `venue_id`, `phase`, `include_super_over`):

1. **`GET /api/v1/matchup-finder/duel`** (`batter_id`, `bowler_id`, + filters)
   - Enforces single-format & single-gender isolation (`MIXED_INCOMPATIBLE_FORMATS`, `MIXED_GENDERS`) unless `canonical_format` is specified or cohort is pure.
   - Returns:
     - `summary`: measured counts (`innings_faced`, `balls_faced`, `legal_balls`, `overs`, `runs_scored`, `bowler_runs_conceded`, `dismissals`, `non_bowler_outs`, `fours`, `sixes`, `dot_balls`, `strike_rate`, `economy_rate`, `average`, `bowling_strike_rate`, `dismissal_rate_pct`, `boundary_ball_pct`, `dot_pct`).
     - `prior_and_shrunk_estimate`: `EmpiricalBayesEstimate` (`prior_sr`, `shrunk_sr`, `prior_dismissal_pct`, `shrunk_dismissal_pct`, `prior_weight_balls`, `is_estimate: true`).
     - `confidence`: `ConfidenceBreakdown` + `tactical_edge` (`"batter_advantage" | "bowler_advantage" | "balanced" | "insufficient_sample"`).
     - `phase_splits`: format-appropriate list of `MatchupPhaseSplitItem`.
     - `dismissal_modes`: `DismissalModeProfile` + `non_bowler_dismissal_counts`.
     - `chasing_vs_setting`: `Batting First` vs `Chasing` splits + Red-Ball `innings_number_splits`.
     - `venue_context`: optional `MatchupVenueComparison` when `venue_id` is passed.
     - `match_history`: chronological list (`limit <= 50`) with `match_id`, `match_date`, `competition`, `venue_name`, `innings_number`, `runs`, `balls`, `dismissals`, `dismissal_kind`, `phase_summary`.
     - `tactical_suggestions`: sample-gated tactical notes.
     - `unsupported_metrics`: explicit notices (`pace_vs_spin_splits`, `handedness_and_bowling_arm_splits`, `delivery_tracking_and_conditions`).

2. **`GET /api/v1/matchup-finder/bowler-vs-lineup`** (`bowler_id`, `batter_ids` CSV or `batting_team_id`, + filters)
   - Single Parquet pass over deliveries where `bowler_id == X` and `batter_id in lineup`.
   - Returns per-batter duel metrics + Empirical Bayes shrunk threat/control ranking + recommended phase deployment for Bowler `X` against that batting lineup.

3. **`GET /api/v1/matchup-finder/batter-vs-attack`** (`batter_id`, `bowler_ids` CSV or `bowling_team_id`, + filters)
   - Single Parquet pass over deliveries where `batter_id == X` and `bowler_id in attack`.
   - Returns per-bowler vulnerability/scoring ranking + recommended tempo windows for Batter `X`.

4. **`GET /api/v1/matchup-finder/alternatives`** (`target_player_id`, `role: "find_bowlers_for_batter" | "find_batters_vs_bowler"`, optional `candidate_team_id` / `candidate_ids`, `exclude_player_id`, `limit=8`, + filters)
   - Ranks alternative bowlers against a batter (or batters against a bowler) ranked by Empirical Bayes matchup score + sample confidence, enabling instant pivot suggestions when a matchup fails or lacks sample size.

5. **`GET /api/v1/matchup-finder/matrix`** (`batting_team_id` or `batter_ids`, `bowling_team_id` or `bowler_ids`, + filters; capped at `11 × 11` active players)
   - Single partition-pruned delivery scan computing compact cell summaries (`balls_faced`, `runs`, `dismissals`, `strike_rate`, `economy_rate`, `shrunk_sr`, `is_low_sample`) for interactive squad-vs-squad heatmap rendering.

---

## 5. Frontend Architecture (`/matchup-finder`)

- **New Files Planned (F.4):**
  - `frontend/src/api/matchupFinderApi.ts` (typed interfaces, query builder, bounded LRU cache `max 32`)
  - `frontend/src/pages/TacticalMatchupFinderPage.tsx` (URL-synced state `?batter=...&bowler=...&mode=duel|lineup|attack|matrix&format=...&gender=...`)
  - `frontend/src/components/matchupFinder/`:
    - `MatchupSelectorsAndFilters.tsx` (dual Batter/Bowler autocomplete pickers with `PlayerAvatar`, Swap/Invert toggle, Format/Gender/Competition/Season/Venue/Super-Over controls)
    - `DirectDuelPanel.tsx` (Comparison KPIs, Observed vs Empirical Bayes Shrunk card, Phase-wise Recharts bar chart + table, Dismissal modes, Chasing/Setting & 1st–4th Innings splits, Venue Context, Confidence Meter & Tooltip)
    - `MatchHistoryTimeline.tsx` (chronological match-by-match matchup history with links to `/match-centre/:matchId`)
    - `LineupAndAttackPanel.tsx` (Bowler vs Batting Lineup & Batter vs Bowling Attack ranked selector views + `11×11` Matrix Heatmap)
    - `AlternativeMatchupsDrawer.tsx` (Alternative suggestions panel when sample < gate or edge is unfavorable)
- **Navigation & Integration:** Add route `/matchup-finder` cleanly in `App.tsx`, link `QuickToolsCard` `"Matchups"` (or add sub-navigation link from `TacticalLabPage`, `TeamIntelligencePage`, and `PlayerIntelligencePage`), following the established black + midnight navy + electric-blue aesthetic and responsive `1440×900` / `390×844` layout guarantees.

---

## 6. Performance Budget (8 GB RAM, CPU-Only)

- **Single-Scan Principle:**
  - `duel`: `batter_id == B AND bowler_id == W` PyArrow pushdown reads `< 2 MB` peak RAM and executes in **< 150 ms** cold!
  - `bowler-vs-lineup` / `batter-vs-attack` / `matrix`: `batter_id.isin(<=11)` and/or `bowler_id.isin(<=11)` inside one partition-pruned (`format_group`, `gender`) Parquet pass keeps peak Python `tracemalloc` **< 50 MB**.
  - Reuse cached `_COHORT_BASELINE_CACHE` and `_CTX_CACHE` (`PlayerDNAContext`) for priors rather than re-scanning deliveries.
- **Strict Memory Bounds:** Client LRU cache capped at `32` entries; backend duel result cache bounded at `32` entries and matrix cache at `12` entries.

---

## 7. Phased Implementation Roadmap (F.2 Onward)

| Phase | Scope | Exit Criteria |
|---|---|---|
| **Phase F.2: Matchup Finder Core Analytics & Shrinkage Validation** | Implement `src/analytics/matchup_finder.py`, single-scan batch duel/lineup/attack/matrix/alternatives aggregators, fix `matchups.py` `scope=ipl` pushdown bug cleanly without breaking contracts, validate Empirical Bayes shrinkage via chronological backtest (`<= 2022` vs `>= 2023`), add raw Parquet parity & 5-ball Hundred / Test multi-innings tests. | Zero calculation discrepancies vs raw Parquet; shrinkage backtest documented; full `pytest` passes. |
| **Phase F.3: Tactical Matchup Finder FastAPI Router & Tests** | Implement `src/api/routers/matchup_finder.py` (`/api/v1/matchup-finder/{duel,bowler-vs-lineup,batter-vs-attack,alternatives,matrix}`), cohort guards (`MIXED_INCOMPATIBLE_FORMATS`, `MIXED_GENDERS`), confidence/verdict rules, and full API schema + determinism + 400/404 test suite. | All 5 endpoints pass schema, cohort isolation, and performance tests; `pytest` passes cleanly. |
| **Phase F.4: Tactical Matchup Finder Frontend (`/matchup-finder`)** | Build `exploitation`/reused-style `matchupFinderApi.ts`, `TacticalMatchupFinderPage`, Dual Selector, Direct Duel + Phase Charts + Match History + Bowler-vs-Lineup + Batter-vs-Attack + Matrix + Alternatives UI, plus Vitest suite and live browser check (`1440×900` & `390×844`). | Production Vite build + complete Vitest + live browser pass with 0 console/HTTP errors. |
| **Phase F.5: Final Module 4 Integration & Validation** | End-to-end raw Parquet parity cross-check, latency/memory benchmark on i3-1215U 8 GB laptop, full `pytest` + Vitest + live browser regression across Modules 1–4, finalize `FEATURE_COVERAGE_MATRIX.md`, `DEVELOPMENT_ROADMAP.md`, and `TACTICAL_MATCHUP_FINDER_PHASE_F5_REPORT.md`. | Full PASS sign-off across all 7 formats & both genders. |
