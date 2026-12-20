# CricIntel AI — Phase B.2: BigBallsProvider Integration Report

**Date:** 2026-12-09
**Scope:** Implement real Free-tier Big Balls Sports Data adapter (`BigBallsProvider`) behind existing Phase A (`LiveCricketProvider`, `LiveCacheService`, `live_normalizer.py`) and Phase B (`/api/v1/live/*`) interfaces without altering historical data, ML models, existing historical APIs, or the frontend.

---

## 1. Files Created & Modified

| File | Change |
|---|---|
| `src/services/live_providers/bigballs_provider.py` | **Created.** Implements `BigBallsProvider` conforming to `LiveCricketProvider` using `BBS_API_KEY` via `Authorization: Bearer` header, batch `/v1/cricket/matches?date=...` + `/v1/games?sport=cricket`, bounded `/v1/cricket/matches/{id}/state`, `/v1/cricket/matches/{id}`, and `/v1/cricket/matches/{id}/scorecard`. Intentionally excludes Pro-only `/deliveries`. |
| `src/services/live_providers/base.py` | **Modified (backward-compatible).** Made `wickets` and `overs` optional (`Optional`) on `RawProviderInningsScore` so list/recent `linescore` rows carry innings runs without fabricating `"0 wickets"` or `"0.0 overs"`. |
| `src/services/live_providers/__init__.py` | **Modified.** Re-exports `BigBallsProvider`. |
| `src/api/routers/live.py` | **Modified.** Updated `get_live_provider()` and `get_ttl_config()` to select `BigBallsProvider` when `BBS_API_KEY` is configured (`CRICINTEL_LIVE_PROVIDER=auto\|bigballs`), retain `MockFixtureProvider` as explicit developer fallback (`CRICINTEL_LIVE_PROVIDER=mock` or unconfigured `auto`), and enforce `503 LIVE_PROVIDER_NOT_CONFIGURED` / `503 LIVE_PROVIDER_UNAVAILABLE` rather than silently substituting mock data when the real provider fails or lacks credentials. |
| `tests/test_phase_b2_bigballs_provider.py` | **Created.** Unit & FastAPI integration suite using sanitized Big Balls response fixtures (`httpx.MockTransport`) verifying Men's/Women's & Test/ODI/T20I/WBBL/5-ball Hundred normalization, unknown team preservation, missing scorecard/field handling, rate-limit `429 Retry-After` backoff, quota exhaustion, stale Big Balls cache fallback, zero `/deliveries` calls, and no silent mock fallback. |
| `docs/reports/FEATURE_COVERAGE_MATRIX.md` | **Modified.** Added live & upcoming feed coverage table explicitly distinguishing Free-tier Big Balls coverage from unavailable capabilities (Pro deliveries, active batter/bowler crease lines, pre-2026 live history, pending Phase C UI). |

---

## 2. Observed Real Big Balls Payloads & Adapter Mapping

Verified directly against live authenticated Big Balls Free-tier endpoints during Phase B.2:

- **`GET /v1/cricket/matches?date=START:END&limit=100`**
  - Free plan enforces `history_window_floor: 2026-01-01T00:00:00.000Z` (`4,970` matches in window). Bare calls without `?date=` sort future 2027 World Cup placeholders first, so `BigBallsProvider` queries bounded windows (`-5d..+1d` for active live window, `0d..+30d` for upcoming fixtures, `-14d..0d` for recent completed/abandoned matches).
  - Maps Big Balls status values: `live`/`in_progress -> live`, `finished -> completed`, `scheduled -> scheduled`, `cancelled -> abandoned`, `postponed`/`suspended -> scheduled` (with `status_detail` preserved).
- **`GET /v1/games?sport=cricket`**
  - Returns `data.games[]` carrying live score updates and `venue` strings (e.g. `"Perth Stadium, Perth"`), merged by UUID into live match summaries.
- **`GET /v1/cricket/matches/{id}/state`**
  - Enriched conservatively only for currently `live`/`in_progress` matches (`max_live_state_enrich = 3`), mapping `innings_number`, `batting_team`, `overs_bowled`, `runs_scored`, `wickets_fallen`, `current_run_rate`, `target`/`dls_target`, `required_run_rate`, and `recorded_at`.
- **`GET /v1/cricket/matches/{id}/scorecard`**
  - Returns `data.innings[]` with `batting[]` (parsing string `strike_rate`, null `dismissal_type -> "not out"`) and `bowling[]` (`overs`, `maidens`, `runs`, `wickets`, string `economy`, `wides`, `no_balls -> noballs`). When `innings` is empty (`meta.available: false`, e.g. scheduled matches or unpopulated qualifiers), returns `None` cleanly so `/api/v1/live/matches/{id}/scorecard` serves `available: false`.

---

## 3. Quota, Caching & Error Handling

- **Quota-safe TTL configuration (`get_ttl_config()` when `bigballs` active):**
  - Live matches & live scorecards: `300s` (5 minutes, aligned with Big Balls' `*/5 * * * *` live ingest cron).
  - Upcoming schedules: `3600s` (1 hour).
  - Completed scorecards/results: `86400s` (24 hours).
  - Daily SQLite quota guardrail: `900 req/day` (preserving a 100-request buffer under the `1,000/day` Free cap).
- **Rate limits & failures:**
  - `429` honors `Retry-After` (or `X-RateLimit-Reset` delta) and flags `CIRCUIT_BREAKER_4XX` if `X-RateLimit-4xx-Cooldown` is present.
  - `401`/`403` enter immediate `300s` backoff so broken auth/plan calls never spin into Big Balls' 4xx circuit breaker.
  - Cached Big Balls data falls back cleanly with `is_stale: true` and explicit warning; uncached failures return `503 LIVE_PROVIDER_UNAVAILABLE` and never substitute `MockFixtureProvider`.
- **Security:** `BBS_API_KEY` is read via `src/config/env.py`, sanitized from error strings (`[REDACTED]`), and never exposed (`status` exposes boolean `api_key_configured` only).

---

## 4. Verification & Test Results

Executed using project virtual environment after final edits:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_phase_b2_bigballs_provider.py tests/test_phase_b_live_api.py tests/test_phase_a_live_backend.py tests/test_api_analytics.py tests/test_api_coaching.py tests/test_api_cross_module.py tests/test_api_explainer.py tests/test_api_health_and_errors.py tests/test_api_matches.py tests/test_api_players.py tests/test_api_practice.py tests/test_api_scorecard.py tests/test_api_strategy_lab.py tests/test_api_universal.py tests/test_phase5_predictive_and_simulator.py -v
```

**Result:** `79 passed, 1 warning in 83.59s` (`0` failed, `0` skipped; single warning is the pre-existing `StarletteDeprecationWarning` from `fastapi/testclient.py`).

- `tests/test_phase_b2_bigballs_provider.py`: **3/3 passed**
  - `test_bigballs_provider_normalization_formats_gender_and_unknown_teams`
  - `test_bigballs_scorecard_and_missing_fields_handling`
  - `test_bigballs_api_endpoints_quota_stale_and_no_silent_mock_fallback`
- `tests/test_phase_b_live_api.py`: **6/6 passed**
- `tests/test_phase_a_live_backend.py`: **6/6 passed**
- Existing backend API & Phase 5 regression suites: **64/64 passed**

---

## 5. Known Limitations

1. **No live ball-by-ball deliveries on Free tier:** `/v1/cricket/matches/{id}/deliveries` requires the Pro plan (`$299/mo`); `recent_deliveries` is always `[]` on `BigBallsProvider`.
2. **No active batter/bowler crease lines:** `/v1/cricket/matches/{id}/state` reports innings score/wickets/overs/rates/target on a 5-minute ingest interval without striker, non-striker, or current bowler figures.
3. **Innings header derivation on scorecards:** Big Balls scorecard `innings[]` entries omit explicit `batting_team_name`, `extras`, and `fall_of_wickets`; overs and runs are derived cleanly from bowling/state totals and ambiguous team labels remain `Innings N` rather than guessing.
4. **League/format quirks in upstream feed:** Some domestic competitions appear under `"T20I Cricket"` in Big Balls' feed, and Free tier enforces `history_window_floor: 2026-01-01`.
5. **Frontend untouched:** Match Centre UI integration and auto-polling remain deferred to Phase C.
