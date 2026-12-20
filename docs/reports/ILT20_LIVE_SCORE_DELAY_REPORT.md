# CricIntel AI — ILT20 Live Score Update Delay Investigation Report

**Investigation Date:** 2026-12-09
**Target Match:** `bigballs:1ae1e4e7-681a-45b3-bc8d-984587ab081c` — `Sharjah Warriorz` vs `Abu Dhabi Knight Riders` (*International League T20*)

---

## 1. End-to-End Timestamp Measurements

### A. Before Changes (Observed at `17:34–17:35 UTC` / `23:04–23:05 IST`)

| Pipeline Stage | Observed Timestamp (UTC) | Observed Score / State | Measured Stage Delay |
|---|---|---|---|
| **Big Balls Provider Ingest (`data.state.recorded_at`)** | `2026-12-09T17:30:34.192Z` | `105/2 (12 ov)`, Target `184` | **0–300s** behind live play (`*/5 * * * *` cron; `280.9s` old at `17:35:15Z` probe) |
| **Big Balls `/v1/games` Edge Cache (`meta.cache_age_ms`)** | `17:35:14Z` (`cache_age_ms = 24722`) | Home `183`, Away `105` | `+24.7s` Redis edge cache (capped at `30s`) |
| **Big Balls `/v1/cricket/matches/{id}` (`linescore`)** | `17:35:15Z` (`meta.cached: false`) | `home: [183]`, `away: [105]` | Mirrors latest ingested state (`105`) |
| **Backend SQLite Cache Write (`fetched_at_utc`)** | `2026-12-09T17:34:27.652Z` | `105/2 (12 ov)` | `+233.5s` after `recorded_at`; `expires_at_utc = 17:39:27.652Z` (**`300.0s` TTL**) |
| **Local API / Frontend Poll Cycle** | `300s` SQLite TTL + `300s` frontend interval | `105/2 (12 ov)` (1st innings `183` omitted) | Up to **`300s–600s` total added local delay** on top of upstream |

### B. Verification of Big Balls' 5-Minute Cron Cadence (Three Consecutive Ticks Measured)

| Probe Time (UTC) | `data.state.recorded_at` | Score / Overs | Delta from Previous `recorded_at` |
|---|---|---|---|
| `17:35:15.11Z` | `2026-12-09T17:30:34.192Z` | `105/2 (12.0 ov)` | Baseline (`280.9s` old when read) |
| `17:35:51.77Z` | `2026-12-09T17:35:34.230Z` | `111/2 (13.2 ov)` | **`+300.04s` (`5m 00s`)** |
| `17:40:45.59Z` | `2026-12-09T17:40:33.428Z` | `113/3 (14.3 ov)` | **`+299.20s` (`4m 59s`)** |

---

## 2. Confirmed Root Causes

1. **Primary Hard Bottleneck (Upstream Provider — Cannot Be Eliminated by Our Code):**
   Big Balls Sports Data's live cricket worker (`ingest-cricket-live` cron `*/5 * * * *`) writes new `/v1/cricket/matches/{id}/state` snapshots **only once every 5 minutes** (observed cleanly at `17:30:34Z`, `17:35:34Z`, and `17:40:33Z`), with up to `+30s` gateway Redis cache on `/v1/games`. Because this is Big Balls' own upstream ingestion frequency on their Free tier, polling Big Balls more frequently cannot make Big Balls produce newer ball-by-ball updates.
2. **Secondary System Lag (Our Previous `300s` TTL + `300s` Poll Stacking):**
   Because CricIntel also cached `live` matches for `300s` from `fetched_at_utc` AND frontend `useLivePolling` polled every `300s`, a snapshot fetched right before a Big Balls `:x5` cron write (e.g. `17:34:27Z`) stayed frozen in local SQLite until `17:39:27Z` — adding up to **`+300s` (or up to `~600s` worst-case frontend misalignment)** on top of Big Balls' `300s` delay.
3. **Innings Presentation & Enrichment Priority Gaps Found:**
   - When `/state` was present for 2nd innings (`Abu Dhabi Knight Riders`), `BigBallsProvider._map_match_row()` skipped `linescore` (`if not innings_scores:`), hiding `Sharjah Warriorz`'s completed 1st innings (`183`).
   - With `max_live_state_enrich = 3` and unordered UUID iteration, generic `"T20I Cricket"` rows could consume the `/state` budget before flagship competitions (ILT20, Test Cricket).
   - Also observed a duplicate upstream record (`bigballs:3bc4d808-fe5b-4683-b340-f1e0623ef05a` under `"T20I Cricket"`) in Big Balls' own database lagging at `106` without overs/wickets alongside the canonical `1ae1e4e7` ILT20 record.

---

## 3. Safe Changes Implemented

| File | Change |
|---|---|
| `src/api/routers/live.py` | Lowered `BigBallsProvider` `live_match_ttl_seconds` and `live_scorecard_ttl_seconds` from `300s` to **`120s`** (keeping `upcoming=3600s`, `completed=86400s`, `daily_quota_limit=900`). |
| `frontend/src/hooks/useLivePolling.ts` & `frontend/src/pages/MatchCentrePage.tsx` | Aligned `DEFAULT_LIVE_POLL_INTERVAL_MS` and client tab cache TTL from `300_000ms` to **`120_000ms` (`2m`)**, keeping visibility pause (`document.visibilityState === 'hidden'`) and `120s TTL` UI indicator. |
| `src/services/live_providers/bigballs_provider.py` | (a) For limited-overs 2nd innings (`inn_no == 2`, non-Test/FC), safely prepends the opposing team's completed 1st innings run total from `linescore` without ever mixing `linescore` with the active batting innings `/state`. (b) Sorts flagship leagues/Tests/ODIs/tours ahead of generic `"T20I Cricket"` before applying `max_live_state_enrich = 4`. |
| `tests/test_phase_b2_bigballs_provider.py` | Added `test_bigballs_second_innings_preserves_first_innings_without_mixing_snapshots` asserting 1st+2nd innings accuracy, priority enrichment, no snapshot mixing when `linescore` lags `/state`, and `120s` TTL config. |

---

## 4. Before vs. After Delay & API Quota Impact

| Metric | Before | After | Notes |
|---|---|---|---|
| **Upstream Big Balls `recorded_at` Cadence** | **~300s (`5m`)** | **~300s (`5m`)** | **Unchanged — Big Balls Free-tier upstream cron limit** |
| **Backend Local SQLite Cache TTL (`live`)** | `300.0s` | **`120.0s`** (`expires_at - fetched_at = 120.00s` verified) | **-180s max backend staleness** |
| **Warm Backend API Response Time** | Fast (`< 350ms`) | **`338.7 ms`** (`cache_hit: True`) | Zero upstream calls |
| **Cold Refresh API Response Time** | `~4.10s` (`4099.6ms`) | **`4.86s` (`4860.6ms`)** | Includes upstream HTTP round-trips |
| **Frontend Display Latency (`localhost:5173`)** | `300s` poll interval | **`120s` poll interval** (`1.70s` initial DOM render) | Verified `183` & `113/3 (14.3 ov)` + `120s TTL` + `Auto-poll: 2m` |
| **Combined Worst-Case End-to-End Lag** | `~300s` upstream + up to `~300–600s` local | **`~300s` upstream + `<= 120s` local (`~12s` right after tick)** | Best-case `~14s`, bounded by Big Balls' `5m` cron |

### Free-Tier Quota Impact (`1,000 req/day` Limit, `900 req/day` Guardrail)
- Calls per `LIVE` cache miss: `2` batch calls (`/v1/cricket/matches`, `/v1/games`) + up to `4` `/state` calls = **`<= 6` requests per 2 minutes** (typically `3–6`).
- Hourly burn when actively watching visible `LIVE` tab: `30 * 5 = ~150 req/hr` -> **`~450 req/day`** over 3 hours of continuous live viewing (safely within `900/1,000` daily limit; **`0` requests** when tab is hidden or inactive).

---

## 5. Verification & Test Results

- **Backend `pytest` (42/42 passed, 1 third-party Starlette deprecation warning, `46.39s`):**
  `.\.venv\Scripts\python.exe -m pytest tests/test_phase_b2_bigballs_provider.py tests/test_phase_b_live_api.py tests/test_phase_a_live_backend.py tests/test_api_matches.py tests/test_api_scorecard.py tests/test_api_universal.py -v`
  - Includes new test `test_bigballs_second_innings_preserves_first_innings_without_mixing_snapshots` (passed).
- **Frontend Production Build (`tsc -b && vite build`):** Passed (`15.24s`).
- **Frontend `vitest run`:** **3 test files, 10/10 passed** (`17.56s`: `matchCentreLive.test.tsx`, `matchCentre.test.tsx`, `dashboard.test.tsx`).
- **Live Browser & SQLite Check:** Verified `183` (`Sharjah Warriorz`) + `113/3 (14.3 ov)` (`Abu Dhabi Knight Riders`) + `120s TTL` + `Auto-poll: 2m (active)` on `http://localhost:5173/match-centre` in `1700ms` (`1440×900`).
