# CricIntel AI — Module 4: Tactical Matchup Finder
## Phase F.1 Implementation Audit & Feasibility Assessment

**Audit Date:** 2026-12-13  
**Scope:** Read-only code, API, Parquet schema, statistical methodology, and frontend audit establishing the exact foundation and constraints for **Module 4: Tactical Matchup Finder**.  
**Preservation Status:** Audit and architecture only (`F.1`). Zero production code, datasets, trained models, SQLite tables, or completed frontend modules were modified.

---

## 1. Executive Summary

CricIntel AI already computes basic batter-vs-bowler aggregates and team head-to-head series summaries inside `src/analytics/matchups.py` and exposes them via `GET /api/v1/matchups`, `GET /api/v1/teams/head-to-head`, `GET /api/v1/explainer/matchup`, and `/api/v1/exploitation/*` across **`23,241` universal matches**, **`11,739,488` deliveries**, and **`18,698` canonical players** (`7` canonical formats × men's & women's cricket).

Inspecting the actual backend and frontend codebase identifies **five concrete capability gaps** and **four hard dataset boundaries** that shape Module 4:

1. **Aggregate-Only Matchup Analytics (`src/analytics/matchups.py`)**: `compute_batter_vs_bowler()` produces a single lifetime aggregate row (`innings_faced`, `balls_faced`, `legal_balls`, `runs_scored`, `dismissals`, `fours`, `sixes`, `dot_balls`, `strike_rate`, `average`, `boundary_ball_pct`, `dot_pct`). It omits **`economy_rate`**, **bowler-credited runs conceded** (`runs_batter + extras_wides + extras_noballs`), **five-ball Hundred overs formatting**, **dismissal-mode distributions**, **phase-wise duel splits**, **chasing vs. setting / 1st–4th innings splits**, **venue comparison context**, **chronological match-by-match timeline**, and **multi-batter / multi-bowler lineup vs. attack matrix scanning**.
2. **Silent Cohort Mixing Risk on `GET /api/v1/matchups`**: Unlike Cricket DNA (`D.1–D.5`) and Opponent Exploitation (`E.2–E.5`), `GET /api/v1/matchups` in `src/api/routers/analytics.py` allows calling `scope=universal` without `canonical_format` or `gender`, which combines `Test`, `ODI`, `T20I`, `T20`, and 5-ball `Hundred` deliveries into a single `MatchupItem` while applying T20's `12`-ball threshold by default. Module 4 endpoints must enforce strict format/gender isolation (`MIXED_INCOMPATIBLE_FORMATS` / `MIXED_GENDERS`) while preserving existing `/api/v1/matchups` backwards compatibility.
3. **Minor Query Pushdown Omission (`matchups.py`)**: `compute_batter_vs_bowler()` only passes `batter_id`/`bowler_id` pushdown hints to `load_deliveries()` when `universal=True`, even though `load_deliveries()` (`src/analytics/data_loader.py`) supports `batter_id`/`bowler_id` PyArrow filters on IPL processed tables as well.
4. **No Empirical Bayes / Shrinkage Layer or Alternative Matchup Search**: Small head-to-head samples (`1–11` balls in T20, or `0` balls when two players have never met) either look artificially extreme (e.g., `SR 300.0` off `4` balls) or return empty results with no fallback alternatives or player-vs-baseline prior adjustment.
5. **No Dedicated Matchup Finder UI Route**: `/tactical-lab` (Module 3) focuses on team-vs-team briefs & SQLite strategy plans, and `/player-intelligence` (Module 2) focuses on a single player's career profile. There is no dedicated interactive Batter-vs-Bowler Dual Explorer, Bowler-vs-Batting-Lineup Selector, Batter-vs-Bowling-Attack Selector, Phase Matchup Heatmap, Match-by-Match History Table, or Alternative Matchup Suggester in `frontend/src/`.

---

## 2. Existing Codebase Inventory (Verified)

### 2.1 Backend Modules Available for Direct Reuse

| Layer & File | Existing Functions / DTOs | Verified Capabilities | Reusable Value vs. Identified Gaps for Module 4 |
|---|---|---|---|
| **Matchup Engine** (`src/analytics/matchups.py`) | `compute_batter_vs_bowler`, `compute_team_head_to_head` | Exact batter balls faced (`extras_wides == 0`), bowler-credited dismissal attribution (`BOWLER_CREDITED_WICKET_KINDS` + `player_out_id == batter_id`), `fours`, `sixes`, `dot_balls`, `strike_rate`, `average`, format thresholds (`12` / `24` / `30` balls). | Reuse attribution logic & `MATCHUP_COLUMNS`; extend via new single-scan matchup service (do not break `/api/v1/matchups` schema). |
| **Exploitation Context** (`src/analytics/exploitation_context.py`) | `load_team_exploitation_context`, `load_cohort_baseline` | Single-flight, bounded-LRU (`maxsize=16`) partition-pruned delivery scanner & format-gender baseline stats (`mean`, `std`, phase rates, qualified counts). | Reuse `load_cohort_baseline` directly for Empirical Bayes cohort priors & Z-score comparison baselines without extra Parquet scans. |
| **Exploitation Rules** (`src/analytics/exploitation_rules.py`) | `compute_confidence_score`, `TacticalRecommendation`, `ConfidenceBreakdown` | `50%` sample + `30%` effect + `20%` 24m recency formula, strict sample gates (`suppressed` capped at `<= 39.0`), correlation disclaimers. | Reuse `compute_confidence_score` and recommendation DTO pattern so confidence scores match Module 3 scales cleanly. |
| **Cricket DNA Context** (`src/analytics/player_dna.py`, `dna_profiles.py`) | `load_player_dna_context`, `build_batting_dna_profile`, `build_bowling_dna_profile` | Single-scan bounded LRU (`12` contexts / `64` bundles) player delivery slices with 5-ball Hundred & Test 1st–4th innings support. | Reuse `load_player_dna_context` to compute Batter $B_i$ and Bowler $W_j$ priors + alternative candidate pools without duplicating scans. |
| **Metrics & Loaders** (`src/analytics/metrics_config.py`, `data_loader.py`) | `BOWLER_CREDITED_WICKET_KINDS`, `NON_DISMISSAL_WICKET_KINDS`, `FORMAT_SAMPLE_THRESHOLDS`, `format_overs_count`, `load_deliveries`, `load_innings`, `load_matches` | Five-ball Hundred over formatting, non-striker run-out exclusion, Super Over filtering, canonical lookups (`players`, `teams`, `venues`). | Ready to reuse directly; note missing `economy_rate` and missing `bowler_runs_conceded` helper in `matchups.py`. |
| **Explainer & Analytics Routers** (`src/api/routers/analytics.py`, `src/services/explainer.py`) | `GET /api/v1/matchups`, `GET /api/v1/teams/head-to-head`, `GET /api/v1/explainer/matchup` | Paginated flat matchup list (`page_size <= 100`), H2H match counts, rule-based prose bullets + `CORRELATION_LIMITATION`. | Preserve intact; mount new Module 4 router under `/api/v1/matchup-finder/*`. |
| **Exploitation API** (`src/api/routers/exploitation.py`) | `/api/v1/exploitation/players/{id}`, `/matchup-brief` | Career top nemeses / target batters (`BatterVsBowlerExploitationItem`), team H2H top player matchups. | Provides team-level H2H context; lacks arbitrary two-player pairing explorer, lineup vs bowler ranking, or alternatives search. |

### 2.2 Frontend Modules Available for Reuse
- **Routing & Navigation (`frontend/src/App.tsx`, `frontend/src/config/navigation.ts`):** `AppShell`, `Sidebar`, `Topbar` (with live player search), and `/tactical-lab` + `/team-intelligence` + `/player-intelligence` active modules.
- **Design Primitives (`frontend/src/components/common/`, `components/dna/`, `components/exploitation/`):** `PlayerAvatar`, `TeamBadge`, `CardSkeleton`, `EmptyStateCard`, `ErrorStateCard`, `RecommendationCard`, `UnsupportedNoticesPanel`, `ExploitationErrorCard`, `HeadToHeadPanel`, and `VenueExploitationCard`.
- **Utility & API Helpers (`frontend/src/api/client.ts`, `dashboardApi.ts`, `utils/formatters.ts`):** Bounded LRU caching patterns, `fetchPlayers` search endpoint, `fetchCompetitions`, `fetchSeasons`, `fetchVenuesCatalog`, `fetchTeamsCatalog`, `formatPct`, `formatCompactNumber`, `formatMatchDate`.

---

## 3. Universal Dataset Schema & Unsupported Attribute Verification

Inspected directly against `data/universal/*.parquet` (`23,241` matches, `11,739,488` deliveries, `18,698` players, `591` venues):

### 3.1 Exact Supported Format × Gender Coverage
| Format | Men's Matches | Women's Matches | Overs Convention | Matchup Coverage Status |
|---|---:|---:|---|---|
| **T20I** | `3,889` | `2,280` | 6-ball overs | Full delivery-level matchup support |
| **T20** *(Franchise + Domestic)* | `6,942` | `1,245` | 6-ball overs | Full delivery-level matchup support (IPL `1,243` matches) |
| **ODI** | `2,617` | `620` | 6-ball overs | Full delivery-level matchup support |
| **Test** | `899` | `24` | 6-ball, multi-innings | Full support; Women's Test flagged `low_sample` where volume < gate |
| **Hundred** | `201` | `188` | **5-ball overs** (`balls_per_over = 5`, `389` matches) | Full support; 5-ball overs & economy mandatory |
| **First-Class** | `2,242` | `0` | 6-ball, multi-innings | Men's supported (`include_domestic=true`); Women's returns clean `insufficient_data` |
| **List-A** | `1,737` | `357` | 6-ball overs | Full support (`include_domestic=true`) |

### 3.2 Empirically Verified `wicket_kind` Attribution Across `11,739,488` Deliveries
- **Bowler-Credited (`BOWLER_CREDITED_WICKET_KINDS`, matched on `player_out_id == batter_id`):**
  `caught` (`203,608`), `bowled` (`70,761`), `lbw` (`40,207`), `caught and bowled` (`10,407`), `stumped` (`9,798`), `hit wicket` (`284`).
- **Team / Non-Bowler Dismissals (excluded from bowler wicket credit & matchup batting average):**
  `run out` (`23,227`), `retired out` (`114`), `obstructing the field` (`34`), `handled the ball` (`8`), `hit the ball twice` (`1`).
- **Non-Dismissals (`NON_DISMISSAL_WICKET_KINDS`):**
  `retired hurt` (`460`), `retired not out` (`44`).

### 3.3 Hard Source-Data Constraints (Verified Absent — Must Mark Unsupported)
Inspection of all Parquet schemas (`players` `10` cols, `matches` `42` cols, `innings` `26` cols, `deliveries` `36` cols, `venues` `7` cols) proves the following attributes **do NOT exist** anywhere in the datasets:
1. **Pace vs. Spin & Bowling Type:** No `pace`/`medium`/`off-spin`/`leg-spin`/`chinaman` column on `players.parquet` or `deliveries/`.
2. **Bowling Arm & Batter Handedness:** No left/right-arm bowling or left/right-hand batting columns (`RHB`/`LHB`/`LAO`/`RAF`).
3. **Delivery-Level Tracking & Conditions:** No release speed (km/h), pitch map (`x, y`), wagon-wheel coordinates, swing/seam movement, pitch soil, grass cover, dew, weather, or day/night telemetry.

**Policy for Module 4:** Module 4 will **never** infer or guess bowling type or handedness from player names, dismissed-mode ratios, or external lookups. These dimensions must always emit explicit `unsupported` notices (`pace_vs_spin_splits`, `handedness_and_bowling_arm_splits`, `delivery_tracking_and_conditions`), while providing every valid measurable proxy (phase splits, economy, dot%, boundary%, dismissal kinds, chasing/setting, venue splits, and empirical alternatives).

---

## 4. Audit Conclusions & Risk Register

| Risk / Limitation | Impact | Mitigation Strategy in Module 4 Architecture |
|---|---|---|
| **Extreme Tiny-Sample Artifacts** (`1–11` balls) | Raw SR `300.0` or Avg `0.0` misleads users into strong claims. | Strict sample gating (`12` / `24` / `30` balls) + explicit `suppressed` confidence cap + optional clearly-labelled Empirical Bayes shrunk estimates validated on historical split backtesting. |
| **Incompatible Format Mixing** | Mixing `Test` (SR ~50) with `T20I` (SR ~140) corrupts tactical rates. | Require `canonical_format` (or single `format_group`) and isolated `gender` via `resolve_scope_and_validate` + cohort checks on single-pair analysis endpoints. |
| **Multi-Player Lineup MatrixLatency on 8 GB RAM** | Scanning 11 batters × 8 bowlers individually would execute 88 Parquet passes (~30–60 s). | Implement **single-scan batch delivery filtering** (`batter_id.isin(...)` / `bowler_id.isin(...)` on `deliveries/` partitioned by `format_group`, `gender`) keeping peak RAM `< 60 MB`. |
| **Non-Striker Run-Outs & Wides/No-Balls** | Miscalculated Strike Rate, Economy, or Dismissals. | Strictly enforce `extras_wides == 0` for `balls_faced`, `is_legal_delivery` for overs, `runs_batter + extras_wides + extras_noballs` for runs conceded, and `player_out_id == batter_id` + `BOWLER_CREDITED_WICKET_KINDS`. |
| **Hundred Five-Ball Overs** | Using `/6.0` inflates Hundred economy by `20%`. | Always compute `decimal_overs = legal_balls / balls_per_over` per match (`5` for Hundred, `6` otherwise) and format with `format_overs_count(legal_balls, bpo)`. |
