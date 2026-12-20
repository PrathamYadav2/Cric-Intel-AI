# CricIntel AI — Module 7: Personal Cricket Coach
## Phase I.1: Read-Only System Audit

**Date:** 2026-12-18  
**Audit Mode:** Strictly Read-Only (zero modifications to Modules 1–6, datasets, trained models, SQLite user data, frontend code, or `.env`)  
**Target Hardware:** Windows 11, Intel i3-1215U, 8 GB RAM (CPU-only, zero paid APIs/LLMs/scraping)  

---

## 1. Executive Summary

An existing MVP coaching layer already lives in [`src/services/coaching.py`](../../src/services/coaching.py) and [`src/api/routers/coaching.py`](../../src/api/routers/coaching.py), backed by a SQLite Practice & Goals tracker ([`src/services/sqlite_store.py`](../../src/services/sqlite_store.py), [`src/api/routers/practice.py`](../../src/api/routers/practice.py)). However, it currently relies on legacy Phase 3 multi-scan analytics, only 10 curated batting/bowling drills, simple threshold rules, zero role classification or fielding/wicketkeeping checks, zero integration with Modules 2–6 (Cricket DNA, Opponent Exploitation, Tactical Matchup Finder, What-If Simulator, AI Decision Explainer), no structured player development roadmap, no bidirectional goal generation into Module 8, and renders a placeholder UI ([`ModulePlaceholderPage.tsx`](../../frontend/src/pages/ModulePlaceholderPage.tsx)) on `/personal-coach`.

---

## 2. Inventory of Existing Capabilities

### 2.1 Existing Backend Coaching & Practice Endpoints
1. **Coaching Router (`src/api/routers/coaching.py`, `157` lines):**
   - `GET /api/v1/coaching/drills` — filters `CURATED_DRILLS` (`10` hardcoded drills: `6` batting, `4` bowling; `skill_category` restricted via FastAPI Query `Literal["batting", "bowling"]`).
   - `GET /api/v1/coaching/progress` — calls `build_practice_progress(db_path)` summarizing `practice_sessions`, `practice_entries`, and `user_goals` from SQLite (`data/app.db`). Actively consumed by Home Dashboard's `RecentInsightsCard` via [`fetchCoachingProgress`](../../frontend/src/api/dashboardApi.ts#L269).
   - `GET /api/v1/coaching/player/{player_id}` — universal filter support (`scope`, `canonical_format`, `format_group`, `gender`, `competition`, `competition_tier`, `team_type`, `include_domestic`, `season`); builds rule-based `PlayerCoachingPlan` with `is_low_sample` warnings & `COACHING_DISCLAIMER`.
   - `GET /api/v1/coaching/player/{player_id}/batting` & `/bowling` — role-filtered views of the same engine.
2. **Practice & Goals SQLite Store (`src/services/sqlite_store.py`, `691` lines; `src/api/routers/practice.py`, `505` lines):**
   - Full CRUD & cascade deletion for `practice_sessions` (9 cols, includes `match_format`), `practice_entries` (10 cols: `skill_category`, `drill_name`, `target`, `actual`, `unit`, `rating`, `notes`), `user_goals` (12 cols: `title`, `description`, `goal_category`, `target_value`, `current_value`, `unit`, `start_date`, `target_date`, `status`), and JSON export (`GET /api/v1/practice/export`).
   - Live `data/app.db` inspection verified empty user tables (`practice_sessions=0`, `practice_entries=0`, `user_goals=0`, `tactical_plans=0`) alongside active `live_matches=204`, `provider_sync_state=8`, `model_runs=15`.
3. **Reusable Analytics & Intelligence Across Modules 2–6:**
   - **Module 2 (Cricket DNA):** Single-scan cached `PlayerDNAContext` ([`player_dna.py`](../../src/analytics/player_dna.py)); `build_batting_dna_profile` / `build_bowling_dna_profile` ([`dna_profiles.py`](../../src/analytics/dna_profiles.py)) with scoring distribution, boundary runs % vs running runs %, format-aware phases (`powerplay`/`middle`/`death` vs `new_ball`/`middle_overs`/`late_innings`), Hundred 5-ball overs, and consistency metrics (`30+`, `50+`, `100+`, `3W/4W/5W`, std dev); Pressure DNA, Opposition DNA, Venue DNA, Career Evolution ([`dna_splits.py`](../../src/analytics/dna_splits.py)); heuristic `build_player_archetypes_profile` & peer similarity ([`dna_archetypes.py`](../../src/analytics/dna_archetypes.py)).
   - **Module 3 (Opponent Exploitation):** `build_player_exploitation` / cohort Z-score baselines (`exploitation.py`, `exploitation_rules.py`).
   - **Module 4 (Tactical Matchup Finder):** `build_batter_vs_attack` & `build_bowler_vs_lineup` (`matchup_finder.py`, `matchup_rules.py`) identifying matchup vulnerabilities & top opponent bowlers/batters with empirical Bayes shrinkage where validated (`T20` & `Test_FC`).
   - **Module 5 (What-If Simulator):** Ball-accurate overs math & `evaluate_tactical_impact` proxies (`simulator.py`, `simulation_scenarios.py`).
   - **Module 6 (AI Decision Explainer):** Deterministic narrative synthesis & epistemic labeling (`explainer.py`, `explainer_decisions.py`).
4. **Existing Frontend Navigation & Dashboard Hooks:**
   - [`navigation.ts`](../../frontend/src/config/navigation.ts#L110-L116) registers `/personal-coach` (`Personal Coach`); `App.tsx` currently routes `/personal-coach` to `ModulePlaceholderPage.tsx`.
   - [`QuickToolsCard.tsx`](../../frontend/src/components/dashboard/QuickToolsCard.tsx#L47-L53) already links to `/personal-coach` (`isReady` not set yet).
   - [`RecentInsightsCard.tsx`](../../frontend/src/components/dashboard/RecentInsightsCard.tsx#L170-L220) reads `/api/v1/coaching/progress` (`has_history`, `total_sessions`, `total_duration_minutes`, `goals_summary`, `sessions_by_format`).

---

## 3. Empirical Audit of Data Coverage, Fielding & Missing Capabilities

### 3.1 Fielding & Wicketkeeper Signal Audit (`data/universal/`)
Inspected `UNIVERSAL_TABLES` schemas directly (`8` Parquet tables: `matches`, `teams`, `match_teams`, `players`, `player_aliases`, `venues`, `innings`, `deliveries`):
- **Total Wicket Deliveries Inspected:** `358,953` rows (`is_wicket=True`), including:
  - `caught`: `203,608` (`203,608` non-empty `fielder_names`)
  - `stumped`: `9,798` (`9,798` non-empty `fielder_names`, e.g., `MS Dhoni` `235`, `BL Mooney` `66`)
  - `run out`: `23,227` (`19,211` non-empty `fielder_names`)
  - `caught and bowled`: `10,407` (attributed via `bowler_id`)
- **Critical Identifier Constraint Found:**
  1. `deliveries.parquet` stores `fielder_names: list<string>` (raw string names) — **no `fielder_id` foreign keys** and **no `match_players` playing-XI table** exists in `data/universal/`.
  2. `player_aliases.parquet` contains `22,920` rows mapping `22,386` unique `alias_name` strings, of which **`426` alias names map to multiple distinct `player_id`s** (`ambiguous aliases`).
  3. **Implication for Personal Coach:** Direct string matching without ambiguity checks would misattribute catches/stumpings across identically named players. Catch/stumping/run-out metrics MUST resolve `player_id` strictly via unambiguous aliases (`alias_counts == 1`, verified with `name`/`unique_name` & gender cohort) OR surface `"ambiguous_alias_cannot_verify_fielding"` cleanly, and **dropped catches / missed stumpings / fielding saves / ground fielding errors do NOT exist** anywhere in Cricsheet!

### 3.2 Structural Gaps in Current `src/services/coaching.py`
1. **Multiple Legacy Parquet Scans:** `_batting_recommendations` & `_bowling_recommendations` call Phase 3 `compute_batting_stats`, `compute_batting_phase_stats`, `compute_bowling_stats`, and `compute_bowling_phase_stats` separately (4+ redundant scans) instead of cached single-scan `PlayerDNAContext`.
2. **Shallow Rules & Hundred/Red-Ball Gaps:** Only 10 drills exist (`0` fielding, `0` wicketkeeping, `0` high-pressure chasing/defending drills). Death-phase lookup queries `phase == "death"` blindly and misses Hundred 5-ball nuance, Pressure DNA splits, Consistency metrics, and Matchup patterns.
3. **No Role-Aware Coaching (`batter`, `bowler`, `all-rounder`, `wicketkeeper-batter`):** Does not classify roles from innings batted vs legal balls bowled + stumping evidence, nor allow user-declared self-profiles when historical role telemetry is inconclusive or user is coaching themselves!
4. **No Cohort Z-Score Personal Assessment:** Thresholds (`avg < 32`, `sr < 125`, `econ >= 8.5`) are static constants rather than format/gender cohort Z-score percentiles from Modules 2–3, treating men's and women's T20 / Test / ODI identically in several heuristics.
5. **No Goal-Setting Engine or Development Roadmap:** No baseline -> measurable target generator linking weak stats directly into SQLite `user_goals`, no multi-milestone development roadmap (`short_term` / `long_term`), and no SQLite schema storing user self-declared traits (`handedness`, `bowling_style`, `self_role`, injury/training constraints, linked benchmark `player_id`).
6. **Frontend Unimplemented:** `/personal-coach` displays `ModulePlaceholderPage.tsx` (`Phase 6 Navigation Shell`).

### 3.3 Explicit Source-Data & Telemetry Limitations
Cricsheet Parquet datasets **do not contain**:
- Batting technique video, grip, backlift, head position, bat path, or shot-type classification (pull, sweep, cover drive, leave).
- Bowling action biomechanics, release point, seam angle, speed (`km/h`), revolutions (`RPM`), or pace vs. spin classification.
- Batter handedness (LHB vs RHB) or bowler arm/type (LAFM, leg-spin, off-spin).
- Fielding athleticism, position maps (slip, point, boundary), dropped catches, misfields, or throwing velocity.
- Player fitness, workload stress, soreness, or injury status.

Every Phase I.2–I.5 output must strictly separate **Measured Performance**, **Statistical Inference**, **Training Recommendations**, and **Manual Player Input Required**, while preserving the medical/video disclaimer (`COACHING_DISCLAIMER`).
