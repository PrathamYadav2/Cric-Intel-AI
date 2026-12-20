# CricIntel AI — Cricket DNA Engine — Phase D.2 Report

**Completion Date:** 2026-12-12  
**Scope:** Backend structured **Batting DNA** & **Bowling DNA** analytics (`src/analytics/dna_profiles.py`), single-scan context sharing (`src/analytics/player_dna.py`), API endpoints (`/api/v1/players/{player_id}/dna/batting` and `/dna/bowling`), strict format/gender cohort isolation, and data quality transparency. Frontend components remain out of scope for Phase D.2.

---

## 1. Files Created & Modified

| File | Summary of Changes |
|---|---|
| `src/analytics/player_dna.py` | Extended `PLAYER_DNA_COLUMNS` with `innings_number`, `delivery_seq`, `extras_byes`, `extras_legbyes`, and `extras_penalty`; extracted shared `PlayerDNAContext` and `load_player_dna_context()` with bounded context cache (`_CTX_CACHE_MAX_SIZE = 12`) so `/dna/batting` and `/dna/bowling` reuse the exact D.1 single Parquet scan. |
| `src/analytics/dna_profiles.py` *(new)* | Implemented `build_batting_dna_profile()` and `build_bowling_dna_profile()` with `DNAMetricValue` metadata, `UnsupportedMetricNotice` disclosures, bounded result caches (`_PROFILE_CACHE_MAX_SIZE = 64`), format-aware phases, start-to-finish pacing buckets, dispersion/consistency/streaks, extras handling, and Test/FC 1st–4th innings splits. |
| `src/api/routers/players.py` | Added `GET /api/v1/players/{player_id}/dna/batting` and `GET /api/v1/players/{player_id}/dna/bowling` using shared `_prepare_dna_filters()` (`resolve_scope_and_validate`, `validate_venue_filter`, `validate_opponent_filter`, `_load_player_or_404`) while preserving 100% backward compatibility on all existing routes. |
| `tests/test_phase_d2_dna_profiles.py` *(new)* | Added 7 comprehensive tests verifying batting/bowling math, extras exclusions, 5-ball Hundred, Test multi-innings, women's cricket, incompatible format guards, insufficient data statuses, and single-scan caching. |
| `docs/development/API_SPECIFICATION.md` | Documented `/players/{player_id}/dna/batting`, `/players/{player_id}/dna/bowling`, and Phase D.1/D.2 parameters. |
| `docs/reports/CRICKET_DNA_ENGINE_AUDIT.md` & `FEATURE_COVERAGE_MATRIX.md` | Updated Cricket DNA Phase D.2 completion status and coverage matrix. |

---

## 2. Exact Metric Definitions & Provenance Classification

Every metric returned under `/dna/batting` and `/dna/bowling` wraps `{value, unit, denominator, denominator_label, metric_kind ("measured" | "derived"), data_status ("available" | "low_sample" | "insufficient_data" | "not_applicable"), definition}`:

### 2.1 Batting DNA (`/api/v1/players/{player_id}/dna/batting`)
- **Scoring Profile (`scoring_profile`):**
  - `total_runs`, `balls_faced` (excl. wides), `innings_batted`, `dismissals` (excl. `retired hurt` / `retired not out`), `not_outs`, `highest_score`, `boundary_runs` (`4s + 6s`), `running_runs` (`total_runs - boundary_runs`) -> **`measured`**.
  - `batting_average` (`runs / dismissals`), `strike_rate` (`runs / balls_faced * 100`), `boundary_pct` (`(4s + 6s) / balls_faced * 100`), `dot_ball_pct` (`dots / balls_faced * 100`), `boundary_runs_pct`, `running_runs_pct`, `strike_rotation_pct` (`(1s + 2s + 3s) / non_boundary_balls * 100`) -> **`derived`**.
  - `run_distribution`: exact counts and shares of `0s`, `1s`, `2s`, `3s`, `4s`, `6s`, and `Other (5s/7s)` summing to `balls_faced` and `total_runs`.
- **Scoring Progression (`scoring_progression`):**
  - **Format-aware phases** (`phase_framework`): `"red_ball_overs"` (`new_ball`, `middle_overs`, `late_innings`) for `Test`/`First-Class`, and `"white_ball_overs"` (`powerplay`, `middle`, `death`, plus `shortened_post_powerplay`/`super_over` when present) for limited-overs. Never forces T20 phases onto Test matches.
  - **Start-to-finish innings pacing (`innings_entry_progression`):** Within-innings balls-faced progression sorted by `delivery_seq`:
    - `T20` / `Hundred`: `1-10`, `11-20`, `21-35`, `36+` balls
    - `ODI` / `List-A`: `1-15`, `16-40`, `41-75`, `76+` balls
    - `Test` / `First-Class`: `1-25`, `26-60`, `61-120`, `121+` balls
  - **Multi-innings (`innings_number_splits`):** Populated for `Test`/`First-Class` (`Match Innings 1..4`).
- **Consistency Profile (`consistency_profile`):**
  - Denominator: `innings_denominator = innings_batted` (also reports `active_batted_innings` and `zero_ball_non_striker_innings` transparently).
  - `median_runs_per_innings`, `std_dev_runs_per_innings` (`ddof=1`, requires `>= 2` innings), `iqr_runs_per_innings` (`>= 2` innings), `30+` / `50+` (plus exclusive `fifties_50_to_99_count`) / `100+` frequencies, `duck_frequency_pct` (dismissed `0`s only; excludes `0*` not out), `not_out_frequency_pct`, plus chronological `consecutive_scoring_trends` (`max_consecutive_30_plus`, `max_consecutive_50_plus`, `current_30_plus_streak`, `last_5` & `last_10` runs/avg/SR, `recent_form_status`).

### 2.2 Bowling DNA (`/api/v1/players/{player_id}/dna/bowling`)
- **Bowling Core (`bowling_profile`):**
  - `legal_balls`, `deliveries_bowled`, `runs_conceded` (`runs_batter + wides + noballs`, strictly excluding `byes`, `legbyes`, and `penalty`), `wickets` (strictly `BOWLER_CREDITED_WICKET_KINDS`, excluding run-outs & retired), `extras_breakdown` (`wides`, `wide_runs`, `noballs`, `noball_runs`, `byes_in_overs`, `legbyes_in_overs`, `penalty_in_overs`, `fours_conceded`, `sixes_conceded`) -> **`measured`**.
  - `overs` (5-ball Hundred / 6-ball format aware), `bowling_average`, `economy_rate` (`runs_conceded / decimal_overs`), `bowling_strike_rate`, `dot_ball_pct`, `boundary_conceded_pct` (bat 4s+6s per legal ball; excludes boundary byes/leg-byes), `boundary_runs_conceded_pct`, `wicket_frequency_pct` (`wickets / legal_balls * 100`), `wickets_per_innings` -> **`derived`**.
- **Phase Analysis (`phase_analysis`):** Strictly format-appropriate phases with economy, average, SR, dot %, boundary conceded %, `wicket_share_pct`, `ball_share_pct`, and per-phase `data_status`.
- **Consistency (`consistency_profile`) & Multi-Innings Splits:**
  - `economy_std_dev` & `median_economy` strictly exclude incomplete `< 1` full-over spells (`full_over_spells` vs `excluded_partial_spells`).
  - `wicket_taking_innings_pct`, `maiden_overs_pct` (5-ball aware in Hundred), `best_bowling_figures` (`W/R`), `3W+`, `4W+`, `5W+` frequencies, trailing `last_5`/`last_10` windows, and `innings_number_splits` for `Test`/`First-Class`.

---

## 3. Format Isolation, Unsupported Metrics & Verified Coverage

- **Incompatible Format Guard:** Requesting `/dna/batting` or `/dna/bowling` on multi-format data without `canonical_format` or `format_group` (e.g., `scope="universal"` on `ba607b88`) returns structured `HTTP 400 MIXED_INCOMPATIBLE_FORMATS` with `available_formats` and `available_format_groups`.
- **Mixed Gender Guard:** Dual-gender queries without `gender` return structured `HTTP 400 MIXED_GENDERS`.
- **Zero Matches / Insufficient Data:** Matching 0 deliveries returns `HTTP 200` with `data_status = "insufficient_data"` and `None` ratios rather than synthetic defaults.
- **Explicit `unsupported_metrics`:** Explicitly marks wagon-wheel scoring zones, pitch map / shot type, LHB/RHB handedness, bowler pace/spin style, release speed, and fielding drops/saves as `status = "unsupported"`.

---

## 4. Observed Endpoint Examples & Measured Performance

Measured on Windows with `TestClient(create_app())` against real `data/universal/` and `data/processed/` tables:

| Request | Key Observed Outputs | Cold Latency | Warm Latency | Peak Traced Memory |
|---|---|---|---|---|
| `GET /api/v1/players/ba607b88/dna/batting` (IPL default) | Runs `9336`, White-ball `powerplay`/`middle`/`death`, `9` 100s, `max_consecutive_50_plus = 4` | **486.0 ms** | **9.5 ms** | **12.14 MB** |
| `GET /api/v1/players/ba607b88/dna/batting?canonical_format=Test&gender=male` | Runs `9230`, Avg `46.85`, Boundary runs `46.5%`, Median `23.0`, StdDev `51.51`, 30+ `95`, 100+ `30`, Ducks `15`, Innings `1..4` | **1,152.1 ms** | **82.5 ms** | **23.66 MB** |
| `GET /api/v1/players/e94915e6/dna/bowling?canonical_format=Test&gender=male` | Overs `515.1`, Wickets `47`, Econ `3.24`, Best `4/58`, Full-spell Econ StdDev `1.15`, Innings `1..4` | **894.0 ms** | **7.4 ms** | **3.19 MB** |
| `GET /api/v1/players/63e3b6b3/dna/bowling?competition=The+Hundred+Women%27s+Competition&gender=female` | `balls_per_over = 5`, Overs `147.3` (738 balls), Econ `5.09`, Maidens `8` | **291.5 ms** | **40.5 ms** | **1.43 MB** |

---

## 5. Full Backend Regression Test Results

Verified after all code and documentation updates via `python -m pytest -v`:
- **`tests/test_phase_d2_dna_profiles.py`:** **7 passed** (batting math + distribution reconciliation, Hundred bowling + consistency, extras/byes/leg-byes/run-outs/partial-spell unit test, Test multi-innings + phase isolation, Women's ODI + incompatible format guard, season/venue/opponent + insufficient-data handling, single-scan context reuse + cache isolation + performance).
- **Full Backend Regression Suite:** **134 passed, 0 failed**.
