# CricIntel AI — Phase B: Live Cricket API Endpoints Report

**Date:** 2026-12-09
**Scope:** Phase B of `docs/reports/LIVE_DATA_READINESS_AUDIT.md` (Expose Phase A SQLite TTL cache and `MockFixtureProvider` via FastAPI `/api/v1/live/*` endpoints with explicit `MOCK DATA` indicators)

---

## 1. Files Created & Modified

| File | Change |
|---|---|
| `src/api/routers/live.py` | **Created.** Implements FastAPI `/api/v1/live/status`, `/api/v1/live/matches`, `/api/v1/live/matches/{live_match_id}`, and `/api/v1/live/matches/{live_match_id}/scorecard` with `ApiResponse` + `AppHTTPException`, SQLite caching via `LiveCacheService`, filtering/search/pagination, and explicit `MOCK DATA` badges/disclaimers. |
| `src/api/main.py` | **Modified.** Registered `live_router` under `API_V1_PREFIX = "/api/v1"`. |
| `src/services/live_store.py` | **Modified (additive).** Added `get_live_status_snapshot()` returning cache counts per status group, scorecard/mapping counts, daily quota state, backoff status, and latest sync timestamps/error without exposing credentials. |
| `tests/test_phase_b_live_api.py` | **Created.** Integration and error-handling suite covering all four endpoints, status/format/gender/competition/search filters, pagination, 5-ball Hundred handling, scheduled fixtures, 404/400/422/503 responses, stale-cache fallback, and mock-data labeling. |

---

## 2. Implemented Endpoints & Examples

All endpoints use CricIntel AI's standard `ApiResponse` envelope (`{data, meta, provenance}`) and `ErrorResponse` (`{error: {code, message, details}}`) on errors. All mock responses carry explicit `is_mock: true`, `mock_label: "MOCK DATA"`, and `mock_notice`.

### 2.1 `GET /api/v1/live/status`
Reports provider readiness, `data_mode`, SQLite cache counts, daily quota guardrails, active backoff window, and last sync error. Never reads or exposes API key strings (`api_key_configured: false`).

Example response excerpt (`200 OK`):
```json
{
  "data": {
    "configured": true,
    "provider_name": "mock",
    "is_mock": true,
    "data_mode": "MOCK DATA",
    "disclaimer": "MOCK DATA: Responses originate from deterministic MockFixtureProvider fixtures for local development and testing; not real-time match telemetry.",
    "api_key_configured": false,
    "cache_counts": {
      "live": 3,
      "upcoming": 2,
      "recent": 1,
      "total_matches": 6,
      "scorecards": 1,
      "entity_mappings": 0
    },
    "quota_guard": {
      "daily_limit": 100,
      "calls_used_today": 4,
      "calls_remaining_today": 96,
      "quota_exhausted": false,
      "backoff_active": false,
      "backoff_until_utc": null
    },
    "last_error": null
  },
  "meta": {
    "provider": "mock",
    "is_mock": true,
    "mock_label": "MOCK DATA"
  }
}
```

### 2.2 `GET /api/v1/live/matches`
Supports:
- `status`: `all` (default), `live`, `recent`, `upcoming`, `innings_break`, `completed`, `scheduled`, `abandoned`, `no_result`
- `format` / `canonical_format`: `Test`, `First-Class`, `ODI`, `List-A`, `T20I`, `T20`, `Hundred`
- `gender`: `male`, `female`, `unknown`
- `competition`: case-insensitive substring filter
- `q` / `search`: case-insensitive search across teams, short codes, competition, venue, city, status/result text, and match IDs
- `force_refresh`, `page`, `page_size`

Example query:
`GET /api/v1/live/matches?format=Hundred&gender=female`
Returns `mock:mock_hundred_w_done_004` with `balls_per_over: 5`, `innings_scores`, `is_mock: true`, `mock_label: "MOCK DATA"`, and `meta.freshness`.

### 2.3 `GET /api/v1/live/matches/{live_match_id}`
Returns normalized match metadata, venue/schedule info, toss, `innings_scores`, active `crease_state` (striker, non-striker, bowler, CRR/RRR, chase target equation, `recent_balls`), and `freshness`.
- Cold cache requests automatically populate from `MockFixtureProvider` into SQLite.
- Missing match IDs return `404` (`LIVE_MATCH_NOT_FOUND`).

Example query:
`GET /api/v1/live/matches/mock:mock_ipl_t20_live_001`

### 2.4 `GET /api/v1/live/matches/{live_match_id}/scorecard`
Returns innings batting/bowling/extras/fall-of-wickets scorecards, `recent_deliveries`, `balls_per_over`, `over_notation_note`, and `freshness`:
- Five-ball Hundred match (`mock:mock_hundred_w_done_004`): `balls_per_over: 5`, `over_notation_note: "5-ball overs (The Hundred)"`, preserving 5-ball over strings such as `"5.4"` in `fall_of_wickets`.
- Scheduled match (`mock:mock_t20i_sched_005`): returns `200 OK` with `available: false`, `innings: []`, and `unavailable_reason: "Scorecard not yet available because match is scheduled."` without inventing scores.
- Missing match IDs return `404` (`LIVE_MATCH_NOT_FOUND`).

---

## 3. Error & Degradation Behaviour

- **`422 VALIDATION_ERROR`**: invalid `status`, `format`, `gender`, or out-of-range pagination (`page`, `page_size`).
- **`400 CONFLICTING_FILTERS`**: mismatched `format` vs `canonical_format` or `q` vs `search`.
- **`404 LIVE_MATCH_NOT_FOUND`**: unknown `live_match_id` on detail or scorecard endpoints.
- **`200` Stale Fallback**: if upstream raises `LiveProviderError` after cache expiration while cached fixtures exist in SQLite, returns cached items with `meta.freshness.is_stale: true` and `warning`.
- **`503 LIVE_PROVIDER_UNAVAILABLE`**: if upstream raises `LiveProviderError` with an empty SQLite cache (records error + `backoff_until_utc` visible in `/api/v1/live/status`).

---

## 4. Verification & Test Results

Executed via the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_phase_b_live_api.py tests/test_phase_a_live_backend.py tests/test_api_analytics.py tests/test_api_coaching.py tests/test_api_cross_module.py tests/test_api_explainer.py tests/test_api_health_and_errors.py tests/test_api_matches.py tests/test_api_players.py tests/test_api_practice.py tests/test_api_scorecard.py tests/test_api_strategy_lab.py tests/test_api_universal.py tests/test_phase5_predictive_and_simulator.py -v
```

**Result:** `76 passed, 1 warning in 60.09s` (`0` failed, `0` skipped)

- `tests/test_phase_b_live_api.py`: **6/6 passed**
  - `test_live_status_cold_and_after_requests_never_exposes_secrets`
  - `test_list_live_matches_statuses_and_mock_labels`
  - `test_list_live_matches_filters_search_and_pagination`
  - `test_live_match_detail_and_missing_id_404`
  - `test_live_scorecard_t20_five_ball_hundred_scheduled_and_404`
  - `test_validation_and_upstream_provider_error_handling`
- `tests/test_phase_a_live_backend.py`: **6/6 passed**
- Existing API & Phase 5 regression suites: **64/64 passed**

---

## 5. Preservation & Known Limitations

1. **Mock provider active:** `get_live_provider()` currently returns `MockFixtureProvider()` only; no free external HTTP provider or scraper is connected.
2. **Historical endpoints unchanged:** `GET /api/v1/matches`, `GET /api/v1/matches/{match_id}`, and `GET /api/v1/matches/{match_id}/scorecard`, along with all historical Parquet files, ML models, and existing `data/app.db` records, remain untouched.
3. **Frontend untouched:** Match Centre UI / polling integration is deferred to Phase C.
4. **Partial mock scorecards:** In `MockFixtureProvider`, full innings scorecards exist for `mock_ipl_t20_live_001` and `mock_hundred_w_done_004`; other fixtures return `available: false` cleanly rather than synthetic tables.
