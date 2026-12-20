# CricIntel AI — Phase A: Provider-Independent Live Data Backend Core Report

**Date:** 2026-12-09
**Scope:** Phase A of `docs/reports/LIVE_DATA_READINESS_AUDIT.md` (SQLite persistence & TTL cache core, provider interface, deterministic mock provider, normalization & collision-resistant signatures)

---

## 1. Summary of Implemented Modules

| Artifact | Purpose |
|---|---|
| `src/services/live_providers/__init__.py` | Public package exports for provider protocol, raw DTOs, error type, and `MockFixtureProvider` / `MOCK_DATA_NOTICE` |
| `src/services/live_providers/base.py` | Provider-independent `LiveCricketProvider` protocol, `LiveProviderError` (status code & `retry_after_seconds` backoff metadata), and raw DTO contracts (`RawProviderMatch`, `RawProviderScorecard`, `RawProviderTeam`, `RawProviderInningsScore`, `RawProviderCreaseState`, etc.) |
| `src/services/live_providers/mock_provider.py` | Deterministic `MockFixtureProvider` supplying 6 explicitly flagged synthetic fixtures (`is_mock=True`, `MOCK_DATA_NOTICE`) across men's & women's cricket, international & franchise competitions, `Test`, `ODI`, `T20I`, `T20`, and `Hundred` (`balls_per_over=5`), covering `live`, `innings_break`, `completed`, and `scheduled` states plus sample scorecards & recent deliveries |
| `src/services/live_normalizer.py` | Canonical format/gender/team normalization reusing existing mappings (`TEAM_CANONICAL_MAP`, `UNIVERSAL_TEAM_NAME_ALIASES`, `MAJOR_FRANCHISE_COMPETITIONS`, `classify_competition`), preserving unknown teams with `canonical_team_id=None`, supporting external entity mappings (`external_team_id`, `external_venue_id`, `external_match_id`), and building order-independent collision-resistant SHA-256 `match_signature` values |
| `src/services/live_store.py` | Idempotent SQLite initialization (`init_live_db`), atomic `UPSERT` operations across `live_matches`, `live_scorecards`, `external_entity_mappings`, and `provider_sync_state`, plus `LiveCacheService` supporting category TTLs (`live_match_ttl_seconds=30`, `live_scorecard_ttl_seconds=25`, `upcoming_ttl_seconds=1800`, `completed_ttl_seconds=86400`), stale-cache fallback, backoff enforcement, and daily quota tracking (`daily_quota_limit=100`) |
| `tests/test_phase_a_live_backend.py` | Isolated `tmp_path` unit tests covering SQLite persistence, repeat idempotent init, preservation of legacy tables/records, mock fixtures/scorecards, normalization, duplicate/collision detection, TTL cache hit/miss, stale fallback, backoff, and daily quota limits |

---

## 2. Database Tables Added (Additive, Non-Destructive)

`init_live_db()` uses `CREATE TABLE IF NOT EXISTS` in SQLite without altering existing tables (`practice_sessions`, `practice_entries`, `user_goals`, `tactical_plans`, `model_runs`) or existing rows:

1. `live_matches` — Normalized live/recent/scheduled match summaries, `match_signature`, `status`, `status_group`, `is_mock`, `mock_notice`, JSON score/crease summary, and cache expiry metadata (`fetched_at_utc`, `expires_at_utc`), keyed on `live_match_id` with `UNIQUE(provider, external_match_id)`.
2. `live_scorecards` — Innings batting/bowling/extras/FOW JSON, `recent_deliveries_json`, `balls_per_over`, `fetched_at_utc`, and `expires_at_utc`, referencing `live_matches(live_match_id)`.
3. `external_entity_mappings` — Provider-scoped lookup overrides (`team`, `venue`, `player`, `match`) preserving external keys and canonical mappings via `UNIQUE(provider, entity_type, external_key)`.
4. `provider_sync_state` — Per-provider, per-endpoint daily quota counter (`quota_date_utc`, `daily_calls_used`), `last_fetch_utc`, `last_success_utc`, `last_error`, and `backoff_until_utc`.

---

## 3. Verification & Test Results

Command executed using project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_phase_a_live_backend.py tests/test_api_practice.py tests/test_api_strategy_lab.py tests/test_api_matches.py tests/test_api_scorecard.py tests/test_api_health_and_errors.py tests/test_api_universal.py -v
```

**Result:** `44 passed, 1 warning in 21.54s` (0 failed, 0 skipped)

- `tests/test_phase_a_live_backend.py`: **6/6 passed**
  - `test_sqlite_creation_persistence_and_repeat_init`
  - `test_existing_sqlite_tables_and_records_remain_intact`
  - `test_mock_provider_fixtures_and_scorecards`
  - `test_format_gender_and_team_normalization`
  - `test_duplicate_detection_and_signature_collisions`
  - `test_ttl_cache_hit_miss_stale_fallback_backoff_and_quota`
- Existing regression suites: **38/38 passed**
  - `tests/test_api_practice.py` (5 passed)
  - `tests/test_api_strategy_lab.py` (3 passed)
  - `tests/test_api_matches.py` (12 passed)
  - `tests/test_api_scorecard.py` (9 passed)
  - `tests/test_api_health_and_errors.py` (4 passed)
  - `tests/test_api_universal.py` (5 passed)

Note: The single emitted warning is a third-party `StarletteDeprecationWarning` from `fastapi/testclient.py`.

---

## 4. Preservation & Scope Compliance

- No real external cricket data provider or scraper was connected.
- No historical Parquet datasets, ML models, existing `/api/v1/matches` endpoints, or frontend files were modified.
- No production SQLite database (`data/app.db`) was modified during Phase A test runs (all tests used pytest `tmp_path` isolation).
- No additional Python dependencies were installed.

---

## 5. Known Limitations & Phase B Handoff

1. **No HTTP API exposure yet:** Phase A covers the internal service/persistence layer only. FastAPI endpoints (`/api/v1/live/*`) are deferred to Phase B.
2. **Real provider adapter pending:** Only `MockFixtureProvider` is implemented; any free upstream HTTP adapter using `httpx` will be added in a subsequent phase behind `LiveCricketProvider`.
3. **Scorecard cache foreign key requirement:** `LiveCacheService.get_scorecard()` inserts into `live_scorecards` when the parent `live_matches` row is already cached via `get_matches()` (or `upsert_live_match()`), preventing orphan scorecard rows in SQLite.
4. **Backoff check scope:** `LiveCacheService.get_matches()` short-circuits requests during an active `backoff_until_utc` window and serves stale cached items; `get_scorecard()` records backoff metadata on upstream failure and serves stale cached scorecards on quota exhaustion or failure.
