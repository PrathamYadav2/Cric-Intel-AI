# CricIntel AI — Module 4: Tactical Matchup Finder
## Phase F.2 Core Analytics & Empirical Bayes Shrinkage Validation Report

**Status:** COMPLETE (Backend Core Analytics & Shrinkage Validation Only)  
**Date:** 2026-12-13  
**Scope:** Phase F.2 analytics core (`matchup_context.py`, `matchup_finder.py`) and chronological holdout validation of Empirical Bayes shrinkage. No FastAPI router (`F.3`) or frontend implementation (`F.4`) started yet.

---

## 1. Files Created

- `src/analytics/matchup_context.py` — Single-scan, Hive-partition-pruned context loaders (`load_matchup_duel_context`, `load_matchup_batch_context`, `resolve_team_active_players`), bounded LRU caches (`_DUEL_CTX_CACHE` max `32`, `_BATCH_CTX_CACHE` max `12`), strict `11 × 11` matrix cap (`MAX_MATRIX_PLAYERS = 11`), cohort isolation (`MIXED_INCOMPATIBLE_FORMATS`, `MIXED_GENDERS`), and format-aware overs helpers.
- `src/analytics/matchup_finder.py` — Complete matchup analytics DTOs & builders (`build_batter_vs_bowler_duel`, `build_bowler_vs_lineup`, `build_batter_vs_attack`, `build_lineup_vs_attack_matrix`, `compute_empirical_bayes_matchup_estimate`, `evaluate_chronological_shrinkage_split`), calibrated `SHRINKAGE_VALIDATION_POLICY`, and `UNSUPPORTED_MATCHUP_NOTICES`.
- `tests/test_phase_f2_matchup_finder.py` — 5 dedicated unit, raw-Parquet parity, 5-ball Hundred, Test multi-innings, matrix bounds, chronological leakage prevention, and `< 60 MB` peak RAM tests.
- `docs/reports/TACTICAL_MATCHUP_FINDER_PHASE_F2_REPORT.md` — This validation report.

---

## 2. Implemented Analytics & Metric Rules

1. **Exact Attribution (`_summarize_slice` in `matchup_finder.py`):**
   - `balls_faced`: `extras_wides == 0` (no-balls included; wides excluded).
   - `legal_balls`: `is_legal_delivery == True` (excludes wides & no-balls).
   - `overs`: `format_overs_count(legal_balls, bpo)` with `bpo = 5` for `Hundred`, `6` otherwise, and decimal overs sum `sum(1.0 / bpo)` for legal deliveries.
   - `batter_runs`: `sum(runs_batter)` (byes/leg-byes/penalty extras excluded).
   - `bowler_runs_conceded`: `sum(runs_batter + extras_wides + extras_noballs)` (byes/leg-byes/penalty runs excluded).
   - `economy_rate`: `bowler_runs_conceded / decimal_overs`.
   - `bowler_credited_wickets`: `is_wicket & (player_out_id == batter_id) & wicket_kind in BOWLER_CREDITED_WICKET_KINDS` (`caught`, `bowled`, `lbw`, `caught and bowled`, `stumped`, `hit wicket`).
   - `non_bowler_team_outs`: `is_wicket & (player_out_id == batter_id)` outside `BOWLER_CREDITED_WICKET_KINDS | NON_DISMISSAL_WICKET_KINDS` (e.g., striker run-out), stored separately and never credited to the bowler. Non-striker run-outs (`player_out_id != batter_id`) are cleanly ignored for the facing batter.
   - `non_dismissals`: `retired hurt`, `retired not out`.
2. **Multi-Dimensional Matchup Splits:**
   - Format-aware phase splits (`powerplay`, `middle`, `death`, `shortened_post_powerplay` for White-Ball; `new_ball`, `middle_overs`, `late_innings` for Red-Ball).
   - Dismissal mode breakdown reusing `build_dismissal_mode_breakdown()`.
   - Chasing vs. Setting (`Batting First` innings 1 vs `Chasing` innings 2 on limited-overs cricket) + Red-Ball `1st–4th Innings` splits (`innings_number_splits`).
   - Venue-contextualized comparison (`MatchupVenueSplitSummary` comparing duel stats at `venue_id` vs overall duel + `compute_venue_stats`).
   - Chronological newest-first match-by-match timeline (`MatchupHistoryRow`) and trailing 24-month recency snapshot (`MatchupRecencySnapshot`).
   - Lineup vs. Bowler (`build_bowler_vs_lineup`), Batter vs. Attack (`build_batter_vs_attack`), and `<= 11 × 11` Matrix (`build_lineup_vs_attack_matrix`) computed in a single partition-pruned Parquet pass.

---

## 3. Chronological Empirical Bayes Shrinkage Validation Results

Tested strictly without match-level leakage (`match_date <= cutoff_date` training vs. `match_date > cutoff_date` holdout; evaluated on pairs with sufficient holdout balls and `>= 1` training ball) directly on `data/universal/`:

| Format Group (`gender=male`) | Cutoff | Prior Weight $k$ | Train / Holdout Matches | Eval Pairs (Small-Sample) | Strike Rate WRMSE: Raw H2H / Cohort / **Shrinkage** | Strike Rate WMAE: Raw H2H / Cohort / **Shrinkage** | Dismissal Brier / Log-Loss: Raw H2H vs Cohort vs Shrinkage | Policy Decision |
|---|---|---:|---:|---:|---:|---:|---|---|
| **`T20`** | `2023-06-01` | `36` | `6,916` / `4,116` | `5,895` (`3,391`) | `76.997` / `48.767` / **`46.575`** *(Small: `90.431` / `50.013` / **`47.847`**)* | `58.929` / `37.632` / **`35.952`** | Raw `0.05925 / 0.56229`, **Cohort `0.03821 / 0.16824`**, Shrink `0.03846 / 0.17015` | **SR Shrinkage ENABLED** (`shrunk_sr` beats both Raw & Cohort); **Dismissal Shrinkage DISABLED** |
| **`ODI_LA`** | `2022-06-01` | `60` | `2,951` / `1,403` | `1,587` (`1,090`) | `52.945` / **`30.302`** / `31.039` *(Small: `60.392` / **`30.209`** / `31.905`)* | `38.565` / **`23.169`** / `23.808` | Raw `0.03580 / 0.35628`, **Cohort `0.01843 / 0.09419`**, Shrink `0.01854 / 0.09559` | **BOTH SR & Dismissal Shrinkage DISABLED** (`disabled_unvalidated`; Cohort outperformed on held-out error) |
| **`Test_FC`** | `2022-06-01` | `90` | `2,037` / `1,104` | `6,945` (`2,961`) | `31.411` / `19.572` / **`19.315`** *(Small: `41.466` / `20.752` / **`20.335`**)* | `23.072` / `14.915` / **`14.656`** | Raw `0.01967 / 0.17690`, **Cohort `0.01406 / 0.07493`**, Shrink `0.01409 / 0.07582` | **SR Shrinkage ENABLED** (`shrunk_sr` beats both Raw & Cohort); **Dismissal Shrinkage DISABLED** |

**Key Takeaways Enforced in `SHRINKAGE_VALIDATION_POLICY`:**
1. Raw observed H2H statistics and explicit `is_low_sample` warnings are **never replaced** by model estimates.
2. Strike Rate Empirical Bayes (`is_estimate=True`, `shrunk_sr`) is enabled strictly for **`T20` ($k=36$)** and **`Test_FC` ($k=90$)** where it improved held-out accuracy over both Raw H2H and the Cohort Baseline.
3. For **`ODI_LA` ($k=60$)** (`31.039 > 30.302`) and for **all dismissal-probability estimates** across all 3 format groups (where the calibrated cohort base rate slightly beat shrinkage on Brier and Log-Loss), shrinkage stays **disabled** (`shrunk_sr=None` on `ODI_LA`, `shrunk_dismissal_pct=None` everywhere), surfacing cohort baselines alongside raw counts instead.

---

## 4. Measured Performance & Peak RAM (`tracemalloc`, Windows 11 i3-1215U 8 GB RAM)

| Operation | Cold Latency | Warm Latency | Peak Traced Memory | Notes |
|---|---:|---:|---:|---|
| `duel_t20i_vk_zampa` (first cold `T20I` baseline + 2 DNA contexts + duel) | `10,820.2 ms` | `0.02 ms` | `19.02 MB` | Subsequent duels in `T20I` reuse cached cohort baseline |
| `duel_hundred_women` (Women's `Hundred` TT Beaumont vs LK Bell) | `1,480.6 ms` | `0.02 ms` | `7.61 MB` | Clean 5-ball overs + cohort isolation |
| `bowler_vs_lineup_zampa_ind` (`1 × 11` India T20I lineup) | `1,178.9 ms` | `118.34 ms` | `19.52 MB` | Single batch scan over active lineup |
| `batter_vs_attack_vk_aus` (`1 × 11` Australia T20I attack) | `1,360.2 ms` | `97.35 ms` | `16.36 MB` | Single batch scan over active attack |
| `matrix_ind_vs_aus_11x11` (`11 × 11` full India vs Australia T20I grid) | `941.9 ms` | `196.08 ms` | `5.82 MB` | Bounded to max `11 × 11` (`MATRIX_LIMIT_EXCEEDED` above 11) |

---

## 5. Test Results (Run After Final Code Edit)

1. **Targeted Phase F.2 Suite:**
   ```powershell
   python -m pytest tests/test_phase_f2_matchup_finder.py -v
   ```
   - Result: **5 passed, 0 failed, 0 skipped** in **44.64s**.
2. **Complete Backend Regression Suite:**
   ```powershell
   python -m pytest -v
   ```
   - Result: **157 passed, 0 failed, 0 skipped** in **192.93s (0:03:12)** (1 pre-existing Starlette/AnyIO deprecation warning).

---

## 6. Limitations & Next Step

- **Explicit Unsupported Data:** Pace vs. spin, bowling arm, batter handedness, delivery speeds, pitch map coordinates, dew, and soil remain unsupported in source Parquet tables (`UNSUPPORTED_MATCHUP_NOTICES`).
- **Next Phase:** **Phase F.3: Tactical Matchup Finder FastAPI Router (`/api/v1/matchup-finder/*`) & Alternatives/Confidence Rules** — awaiting user review before starting.
