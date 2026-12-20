# CricIntel AI — Cricket DNA Engine — Phase D.1 Report

**Completion Date:** 2026-12-12  
**Scope:** Backend single-scan player aggregation optimization, Hundred 5-ball overs accuracy across all query shapes, and registry-validated `venue_id` & `opponent_team_id` filtering on Player DNA endpoints.

---

## 1. Architecture & Changes Implemented

### 1.1 Files Created & Modified

| File | Change Summary |
|---|---|
| `src/analytics/player_dna.py` *(new)* | Implemented `build_player_dna_bundle` using a single PyArrow DNF delivery scan (`player_any_id`) across filtered partitions, single-row player lookup injection, in-memory career/phase/7-format aggregation, zero-scan short-circuiting for registry-only players, and a thread-safe bounded LRU cache (`_DNA_CACHE_MAX_SIZE = 64`). |
| `src/analytics/data_loader.py` | Added `load_match_balls_per_over()` helper and extended `load_deliveries()` with `player_any_id` (4-clause DNF across batter/non-striker/player_out/bowler) and `opponent_team_id` (early match pruning via `match_teams.parquet`). |
| `src/analytics/batting.py` | Added optional `opponent_team_id` innings-level filtering (`bowling_team_id == opponent_team_id`) and optional `players_df` injection to eliminate repeated 18k-row `players.parquet` reads. |
| `src/analytics/bowling.py` | Fixed Hundred 5-ball overs calculation across single-format, competition-only, and mixed `format_group="T20"` queries by resolving per-delivery `balls_per_over`, accumulating exact fractional overs (`1.0 / bpo`), checking per-over `ov_legal == ov_bpo` for maidens, and formatting pure 5-ball / mixed overs accurately. Added `opponent_team_id` & `players_df` support. |
| `src/analytics/venues.py` & `src/analytics/teams.py` | Replaced hardcoded `/ 6.0` denominator in `compute_venue_phase_stats` and `compute_team_phase_stats` with per-match `1.0 / balls_per_over` summation so Hundred competition/mixed queries compute exact 5-ball run rates and economies. |
| `src/api/filters.py` | Added `validate_venue_filter()` (verifying against the 36 `is_ipl_venue` IPL venues vs all 591 universal venues) and `validate_opponent_filter()` (verifying against `teams.parquet`), raising clear structured `400`/`404` `AppHTTPException` errors. |
| `src/api/routers/players.py` | Switched `GET /api/v1/players/{player_id}` from 14–18 separate Parquet scans to `build_player_dna_bundle()`, added `venue_id` and `opponent_team_id` query parameters to `/{player_id}`, `/{player_id}/batting`, and `/{player_id}/bowling`, and removed obsolete `_build_format_breakdown`. |
| `tests/test_phase_d1_cricket_dna.py` *(new)* | Added 6 integration/unit tests covering single-scan guarantees, zero-scan registry short-circuit, career/phase/format numerical parity, Hundred 5-ball & mixed T20 edge cases, venue/opponent filtering + errors, and performance/memory budgets. |

---

## 2. Measured Performance Before vs. After (Local Laptop Benchmark)

Measured on Windows with `TestClient(create_app())` against real `data/universal/` Parquet tables (11,739,488 deliveries):

| Player & Workload | Before (14–18 Parquet Scans) | After Cold (`scans_executed = 1`) | After Warm (LRU Hit, `scans = 0`) | Peak Python Memory (`tracemalloc`) |
|---|---|---|---|---|
| **Virat Kohli (`ba607b88`)** — 86,772 deliveries, 4 formats | 6,930.2 ms (cold) / 6,489.1 ms (warm) | **1,706.4 ms** (**4.06× faster**) | **84.1 ms** (**77.2× faster**) | **52.57 MB** |
| **Sam Curran (`e94915e6`)** — 41,361 deliveries, all 7 formats (incl. Hundred) | N/A | **1,845.9 ms** | **69.5 ms** | **18.20 MB** |
| **Ellyse Perry (`be150fc8`)** — Women's 6 formats (incl. Test, ODI, Hundred) | N/A | **1,078.4 ms** | **28.9 ms** | **21.03 MB** |

Memory remains tightly bounded (`< 55 MB` peak traced allocation, bounded cache of `64` lightweight profile bundles) well within 8 GB RAM constraints.

---

## 3. Hundred 5-Ball Over Accuracy Verification

- **Competition-only query without `canonical_format`:** `GET /api/v1/players/63e3b6b3/bowling?competition=The+Hundred+Women%27s+Competition&gender=female` (Marizanne Kapp) produces exact 5-ball output (`legal_balls = 738`, `overs = "147.3"`, `maidens = 8`, `economy = 5.09`), identical to passing `canonical_format=Hundred`.
- **Mixed T20-group calculation:** Verified with synthetic mixed 5-ball Hundred (`10` balls = `2.0` overs, 1 maiden) + 6-ball T20 (`12` balls = `2.0` overs, 1 maiden) returning `4.0` overs, `2` maidens, and `5.5` economy instead of applying 6-ball assumptions.
- **Innings & Venue/Team phase parity:** Verified real Hundred match scorecards (`balls_per_over == 5`, remainder strictly `< 5`) and verified `compute_venue_phase_stats` & `compute_team_phase_stats` compute exact `runs / (legal_balls / 5.0)` for Hundred competitions.

---

## 4. Test Execution Results

Command executed after final code edit:
```powershell
python -m pytest -v
```
Result:
- **127 passed, 0 failed** in `59.55s` (1 unrelated Starlette `anyio.abc.BlockingPortal` deprecation warning).
- Coverage spans all 6 new Phase D.1 tests (`tests/test_phase_d1_cricket_dna.py`), `tests/test_api_players.py`, `tests/test_universal_analytics.py`, `tests/test_api_universal.py`, IPL canonical pipeline tests, ML split/simulator tests, and Phase A/B/B.2 live backend tests.

---

## 5. Preservation & Next Steps

- **Untouched Areas:** Frontend UI (Home Dashboard, Match Centre), historical Parquet files, trained ML models, and SQLite user tables remain completely unmodified.
- **Remaining Roadmap:** Phase D.2 (Venue/Opposition/Season/Pressure DNA splits), Phase D.3 (Peer Percentiles, Archetypes & Comparison), and Phases D.4–D.5 (Frontend Player Intelligence UI).
