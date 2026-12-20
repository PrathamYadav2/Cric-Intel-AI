# CricIntel AI — Live Cricket Data Readiness Audit

**Audit Date:** 2026-12-09  
**Audit Scope:** Read-only technical assessment of the existing CricIntel AI backend, storage layer, data pipelines, and Match Centre frontend to determine exact requirements for adding **free live cricket scores, recently completed matches, and upcoming fixtures** without disturbing historical Cricsheet data, trained models, or existing APIs.  
**Live Support Status Today:** **Not implemented.** All match data currently served by CricIntel AI originates from validated offline Cricsheet batch Parquet archives (`data/processed/` and `data/universal/`).

---

## 1. Existing Architecture & Relevant File Paths

### 1.1 Frontend (React + TypeScript + Vite)
- **Routing & Navigation Shell:**
  - `frontend/src/App.tsx` — Mounts `/match-centre` (`MatchCentrePage`) and `/match-centre/:matchId` (`MatchDetailPage`) inside `AppShell` and `FiltersProvider`.
  - `frontend/src/config/navigation.ts` & `frontend/src/components/layout/Sidebar.tsx` — Defines all 12 navigation routes (`Home` and `Match Centre` marked `isReady: true`).
- **API Client & Types:**
  - `frontend/src/api/client.ts` — Thin `fetch()` wrapper (`apiGet`, `apiPost`, `ApiClientError`) targeting `VITE_API_BASE_URL` or `/api/v1` (proxied to `http://127.0.0.1:8000` in `frontend/vite.config.ts`).
  - `frontend/src/api/dashboardApi.ts` — Discovery (`/formats`, `/genders`, `/competitions`, `/seasons`), match detail (`/matches/{match_id}`), scorecard (`/matches/{match_id}/scorecard`), and simulation (`POST /simulations/what-if`).
  - `frontend/src/api/matchCentreApi.ts` — `fetchMatchCentreMatches()` implements newest-first pagination by probing `page=1` to read `meta.total`, then fetching tail pages and reversing locally; also provides `fetchTeamsCatalog` and `fetchVenuesCatalog`.
  - `frontend/src/types/api.ts` — TypeScript mirrors of backend Pydantic schemas (`MatchSummary`, `MatchDetail`, `MatchScorecard`, `InningsScorecard`, `ExtrasSummary`, `FallOfWicketEntry`).
- **Match Centre UI Components:**
  - `frontend/src/pages/MatchCentrePage.tsx` — Discovery page with legacy `?match=` redirect, pagination (`PAGE_SIZE = 12`), and loading/empty/error states.
  - `frontend/src/components/matchCentre/MatchFiltersPanel.tsx` — Filters for format (`T20`, `T20I`, `ODI`, `Test`, `Hundred`, `List-A`, `First-Class`), gender (`male`, `female`), tier (`international`, `major_franchise`, `domestic`), competition, season, team, venue, outcome method (`D/L`), date range, `includeDomestic`, sort (`newest`/`oldest`), and entity-resolved search.
  - `frontend/src/components/matchCentre/MatchListCard.tsx` — Displays format/gender/tier badges, completed/draw/tie/no-result/Super Over status, team badges (`TeamBadge`), venue, date, and winner.
  - `frontend/src/pages/MatchDetailPage.tsx` — Fetches `MatchDetail` + `MatchScorecard`, provides innings switcher (`Inn 1..4` & `Super Over`) and tabs (`Scorecard`, `Ball-by-Ball & FOW`, `Match Analytics`).
  - `frontend/src/components/matchCentre/MatchHeaderBanner.tsx` — Displays `"Historical · Completed"` badge, team innings summaries, toss, outcome, and Player of the Match.
  - `frontend/src/components/matchCentre/InningsScorecardView.tsx`, `BallByBallCentre.tsx`, `MatchAnalyticsPanel.tsx` — Reconciled batting/bowling/extras/FOW tables, ordered wicket events (`delivery_seq`), FOW-derived progression charts, and Phase 5 `POST /simulations/what-if` checkpoint win-probability charts.

### 1.2 Backend (FastAPI + Pydantic + Pandas/PyArrow + SQLite)
- **Application Entry & Config:**
  - `src/api/main.py` — Mounts 10 routers under `API_V1_PREFIX = "/api/v1"` (`health`, `discovery`, `matches`, `players`, `analytics`, `practice`, `strategy_lab`, `explainer`, `coaching`, `simulations`), CORS origins (`localhost:5173`, `127.0.0.1:5173`, `localhost:3000`, `127.0.0.1:3000`), and standardized `{error: {code, message, details}}` handlers.
  - `src/api/schemas.py` — Standardized `ApiResponse[T]` (`{data, meta, provenance}`), `PaginationMeta`, `AppHTTPException`, and `load_provenance()` reading `ingestion_manifest.json` / `universal_ingestion_manifest.json`.
  - `src/api/filters.py` — Validates `scope`, `canonical_format`, `format_group`, `gender`, `competition`, `competition_tier`, `team_type`, `include_domestic`, `phase`.
  - `requirements.txt` — Includes `fastapi==0.165.1`, `uvicorn==0.55.0`, `pydantic==2.14.4`, `pandas==3.1.2`, `pyarrow==26.0.1`, and **`httpx==0.29.0`** (already installed).
- **Match & Scorecard Endpoints:**
  - `src/api/routers/matches.py` — Exposes:
    - `GET /api/v1/matches` (`list_matches`): Reads `matches.parquet` + `match_teams.parquet` + `venues.parquet` + `teams.parquet`, sorts ascending by `["match_date", "match_id"]`, paginates (`page`, `page_size` 1–100).
    - `GET /api/v1/matches/{match_id}` (`get_match_detail`): Looks up a single match in IPL or universal Parquet.
    - `GET /api/v1/matches/{match_id}/scorecard` (`get_match_scorecard`) -> `src/services/scorecard.py` (`build_match_scorecard`): Reads `matches`, `innings`, Hive-partitioned `deliveries`, `players`, and `teams` Parquet tables, computing batting, bowling, extras, and `fall_of_wickets` on demand.
- **Storage & Caching Layer:**
  - `src/config/paths.py` — Defines `PROCESSED_TABLES` (`data/processed/`, 8 Parquet files) and `UNIVERSAL_TABLES` (`data/universal/`, 7 Parquet files + partitioned `deliveries/`).
  - `src/analytics/data_loader.py` — Column-pruned, partition-pruned PyArrow Parquet readers (`load_matches`, `load_innings`, `load_deliveries`, `load_players_lookup`, `load_teams_lookup`, `load_venues_lookup`, `load_match_teams`) with **no `@lru_cache`** on data tables.
  - `src/services/sqlite_store.py` — Thread-safe SQLite helper (`data/app.db`, `PRAGMA foreign_keys = ON`, `timeout=10.0`) managing mutable user tables (`practice_sessions`, `practice_entries`, `user_goals`, `tactical_plans`).
  - `src/ml/registry.py` — Manages `model_runs` table in `data/app.db` alongside `data/models/registry.json`. `src/services/simulator.py` uses `@lru_cache` only for static `priors_snapshot.json` and model `.json` artifacts.
- **Ingestion & Canonical Identity Rules:**
  - `src/ingestion/universal_parser.py` & `src/validation/universal_schemas.py` — Cricsheet JSON v1.3.0 parser using Cricsheet file stem as `match_id` and `info.registry.people` for `player_id`.
  - `src/config/universal_mappings.py` — `normalize_format()` maps Cricsheet `match_type` + `balls_per_over` (`5` -> `Hundred`); `classify_competition()` maps `competition_tier`; `resolve_universal_team()` generates deterministic IDs (`{gender}_{intl|club}_{slug}` or preserved IPL codes like `mi`, `csk`, `dc`).
  - `people.csv` (in workspace root) — Contains cross-provider ID columns (`identifier`, `key_cricinfo`, `key_cricbuzz`, `key_bcci`, `key_bigbash`, `key_opta`, `key_pulse`).
- **Existing Tests:**
  - Backend: `tests/test_api_matches.py` (asserts exact `total == 1243`, ascending sort, and `pipeline_version == "0.2.0-phase2"` for default IPL `GET /api/v1/matches`), `tests/test_api_scorecard.py` (6 edge-case reconciliation matches), `tests/test_api_universal.py`, `tests/test_api_health_and_errors.py`.
  - Frontend: `frontend/src/test/matchCentre.test.tsx` (2 tests: 4-innings Test match + 5-ball Hundred match), `frontend/src/test/dashboard.test.tsx` (5 tests).

---

## 2. Current Capabilities vs. Missing Capabilities

| Capability | Current State | Gap / Missing Requirement |
|---|---|---|
| **Live match scores & overs** | **Unsupported.** Only completed Parquet matches exist; `MatchSummary` has no score/overs fields. | Need live match summary model (`current_innings`, score/wickets/overs, CRR/RRR, chase equation) + SQLite/provider ingestion. |
| **Current batting & bowling info** | **Partial (historical only).** `InningsScorecard` has full innings batting/bowling derived from `deliveries.parquet`, not active crease state. | Need live crease state (`striker`, `non_striker`, `current_bowler`, recent balls / last over) without requiring full historical delivery Parquet rows. |
| **Recent completed matches** | **Historical archive only.** Latest match depends on the last Cricsheet ZIP ingestion date (`2026-11-03` in current archive). | Need recent completed feed (last ~7–30 days) bridging the gap before Cricsheet publishes JSON archives. |
| **Upcoming fixtures & schedules** | **Unsupported.** `MatchDetail.toss` requires non-null `winner_team_id: str` and `decision: str`; `UniversalMatchRecord` requires toss fields. | Need nullable `toss` / `outcome` on scheduled fixtures + `scheduled_start_utc` timestamp and `status = "scheduled"`. |
| **Match status handling** | **Completed/outcome-only.** Only `outcome_result` (`win`, `tie`, `draw`, `no result`) and `outcome_method` (`D/L`) exist; frontend hardcodes `"Completed"` / `"Historical · Completed"`. | Need explicit canonical `match_status` enum (`live`, `innings_break`, `completed`, `scheduled`, `abandoned`, `no_result`) and backend `status` filter. |
| **Live refresh without page reload** | **Unsupported.** All frontend fetches are one-shot on mount/filter change. | Need controlled polling hook (`useLiveMatchPolling`) with `document.visibilityState` pause, manual refresh button, and ETag/timestamp diffing. |
| **Freshness & provider timestamps** | **Dataset manifest only.** `ProvenanceInfo` returns batch ingestion `generated_at_utc` (`ipl` / `universal` manifest), not live fetch timestamps. | Need `fetched_at_utc`, `provider_updated_at_utc`, `cache_ttl_seconds`, and `data_source` (`cricsheet_archive` vs `live_provider`) metadata. |
| **Provider failure & unavailable handling** | **Generic HTTP error cards.** No degraded/stale-cache fallback or rate-limit awareness. | Need stale-while-revalidate SQLite cache + explicit `"Live provider unavailable / showing cached snapshot"` banner. |
| **Duplicate prevention & ID mapping** | **Not implemented for external providers.** Parquet `match_id` is strictly Cricsheet's ID; `MatchListCard` and `matches.py` do not deduplicate against external feeds. | Need `external_match_mappings` + match signature deduplication (`date + format + gender + sorted(team_ids)`) and precedence rules. |
| **Sorting & search on `/matches`** | **Limited.** `GET /matches` sorts ascending only (`newest` requires 2–3 round trips in frontend) and has no `q` or `status` query parameter. | Add `sort` (`asc`/`desc`) and `status` filter on new/extended endpoints while preserving default IPL `/matches` behavior for tests. |

---

## 3. Required Frontend Changes

To support live scores, recent matches, and upcoming fixtures without breaking the Home Dashboard or historical Match Centre:

1. **Extend TypeScript Contracts (`frontend/src/types/api.ts`)**:
   - Add `MatchStatus = 'live' | 'innings_break' | 'completed' | 'scheduled' | 'abandoned' | 'no_result'`.
   - Add `DataSourceKind = 'historical_archive' | 'live_provider' | 'merged'`.
   - Add `LiveMatchSnapshot` / `LiveInningsHeader` (scores, overs, run rate, required run rate, target, chase equation, active batters/bowler, last N balls if available) and `LiveFreshnessMeta` (`provider_name`, `fetched_at_utc`, `is_stale`, `unavailable_reason`).
   - Make `MatchDetail.toss` optional (`toss?: MatchTossDetail | null`) for scheduled matches.
2. **New Live API Service (`frontend/src/api/liveApi.ts`) & Polling Hook (`frontend/src/hooks/useLivePolling.ts`)**:
   - Query new `/api/v1/live/*` endpoints (or unified feed) separately from historical queries so historical Match Centre continues working even if the live provider is offline.
   - Implement visibility-aware polling (e.g., 20–30s interval **only** when a `live` match is visible or on `/match-centre` Live view; `0` background polling when viewing historical archives or hidden browser tabs).
   - Update only live score/status state slices—never reload the full page or unmount filter panels.
3. **Match Centre Discovery (`MatchCentrePage.tsx`, `MatchFiltersPanel.tsx`, `MatchListCard.tsx`)**:
   - Add a **Status Segmented Switcher**: `All` | `Live Now` | `Recent` | `Upcoming` | `Historical Archive`.
   - Upgrade `MatchListCard.tsx` to render:
     - Distinct status badges: pulsing `"LIVE"` indicator (sky/emerald pulse) for `live`, `"Scheduled · <local time>"` for `scheduled`, `"Recent · Completed"` for recent external results, `"Historical · Completed"` for Cricsheet archive matches.
     - Inline live/recent innings scores and overs when provided on the summary DTO (keeping historical archive cards clean when `innings_scores` are absent).
     - Subtle freshness footer (`Updated Xs ago · Cached`) and a clean non-blocking warning banner when the external provider is rate-limited or unreachable.
4. **Match Detail Page (`MatchDetailPage.tsx`, `MatchHeaderBanner.tsx`, `InningsScorecardView.tsx`, `BallByBallCentre.tsx`)**:
   - Conditionally route `live:` / external match IDs (or `source=live` query param) to live detail/scorecard endpoints, while historical Cricsheet IDs continue using `/matches/{id}` and `/matches/{id}/scorecard`.
   - Add a **Live Crease & Chase Banner** (striker, non-striker, current bowler, target, runs needed off balls remaining) visible only for `status === 'live'`.
   - Show explicit `"Scheduled Fixture — Scorecard available after toss/play begins"` empty state for `upcoming` matches instead of an error screen.
   - Respect `BallByBallCentre` honesty rules: show live recent balls only when the provider supplies them; otherwise display the existing unavailable notice.

---

## 4. Required Backend Changes

**Critical Constraint:** Existing `GET /api/v1/matches`, `GET /api/v1/matches/{match_id}`, and `GET /api/v1/matches/{match_id}/scorecard` behaviors (especially default `scope="ipl"` `total == 1243`, ascending date sort, and `0.2.0-phase2` provenance verified by `tests/test_api_matches.py` and `tests/test_api_scorecard.py`) **must remain unchanged**.

### 4.1 SQLite Schema Additions (`data/app.db` or `data/live_cache.db`)
Because Parquet files are batch-generated immutable analytics artifacts, mutable live/upcoming match state belongs in SQLite (`UPSERT`-friendly, low-memory, zero impact on Parquet hashes):
- `live_matches`: `live_match_id` (PK), `provider` (e.g. `cricapi`), `external_match_id`, `canonical_historical_match_id` (nullable FK/link when matched to Parquet), `match_signature`, `status` (`live`/`innings_break`/`scheduled`/`completed`/`abandoned`/`no_result`), `canonical_format`, `format_group`, `gender`, `competition`, `competition_tier`, `team1_id`, `team1_name`, `team2_id`, `team2_name`, `venue_id`, `venue_name`, `scheduled_start_utc`, `match_date`, `balls_per_over`, `overs_limit`, `toss_winner_name`, `toss_decision`, `result_text`, `winner_team_name`, `summary_json` (live scores/overs/chase state), `provider_updated_at_utc`, `fetched_at_utc`, `expires_at_utc`.
- `live_scorecards`: `live_match_id` (PK/FK), `innings_json` (normalized `InningsScorecard`-compatible payload + optional crease/recent-overs JSON), `fetched_at_utc`, `expires_at_utc`.
- `external_entity_mappings`: `(provider, entity_type, external_id_or_name)` -> `canonical_id` (`team_id`, `venue_id`, `player_id`) for deterministic deduplication.
- `provider_sync_state`: `provider`, `endpoint_key`, `last_fetch_utc`, `daily_calls_used`, `last_error`, `backoff_until_utc` (enforces free-tier quota protection across restarts).

### 4.2 New Additive Endpoints (`/api/v1/live/*`)
Add a new router `src/api/routers/live.py` registered in `src/api/main.py`:
- `GET /api/v1/live/matches` — Accepts `status` (`live`, `recent`, `upcoming`, `all`), `canonical_format`, `gender`, `competition`, `q`, `force_refresh` (rate-limited). Returns normalized `LiveMatchItem[]` + `freshness` (`fetched_at_utc`, `is_stale`, `provider`, `quota_remaining`) inside standard `ApiResponse`. Automatically deduplicates any match whose `match_signature` or `external_match_id` already exists in `data/universal/matches.parquet` (returning a link to the authoritative historical `match_id` for completed Cricsheet matches).
- `GET /api/v1/live/matches/{live_match_id}` — Returns `MatchDetail`-compatible metadata (with nullable `toss`/`outcome`) + live crease/chase status + freshness metadata.
- `GET /api/v1/live/matches/{live_match_id}/scorecard` — Returns `MatchScorecard`-compatible innings, batting, bowling, extras, and available FOW/recent-ball summaries (from SQLite TTL cache, refreshing from provider only if expired).
- `GET /api/v1/live/status` — Reports provider configuration readiness (`configured: bool`, `provider_name`, `cache_counts`, `quota_guard_active`, `last_error`) without exposing API keys.

### 4.3 Optional Non-Breaking Enhancement to Existing `/matches`
- Optionally add `sort: Literal["asc", "desc"] = "asc"` to `GET /api/v1/matches` (default `"asc"` preserves `test_list_matches_returns_200_and_envelope` 100%, while `"desc"` eliminates the frontend's multi-request tail pagination workaround).

---

## 5. Recommended Provider-Independent Integration Architecture

```mermaid
flowchart LR
    UI["Match Centre UI<br/>(Live / Recent / Upcoming / Archive)"] -->|"Poll 25s (live only)"| API["FastAPI /api/v1/live/*"]
    UI -->|"Static queries"| HIST["FastAPI /api/v1/matches/*"]
    HIST --> PQ["Immutable Cricsheet Parquet<br/>(data/processed & data/universal)"]
    API --> SVC["LiveMatchService<br/>(TTL Cache + Quota Guard)"]
    SVC --> SQL["SQLite Cache & ID Links<br/>(live_matches, live_scorecards, external_entity_mappings)"]
    SVC --> NORM["Canonical Normalizer & Deduplicator<br/>(resolve_universal_team, people.csv keys, match_signature)"]
    NORM --> PQ
    SVC -->|"Cache miss / TTL expired"| PORT["LiveCricketProvider Protocol"]
    PORT --> P1["Adapter A: Free Cricket API<br/>(e.g. CricAPI / RapidAPI free tier)"]
    PORT --> P2["Adapter B: Local JSON / Mock Fixture Adapter<br/>(Dev & CI Testing)"]
```

### Core Architectural Layers
1. **Provider Port (`src/services/live_providers/base.py`):** Python `Protocol` defining `fetch_current_matches()`, `fetch_upcoming_schedule()`, and `fetch_match_scorecard(external_id)` returning raw provider-specific payloads, isolating HTTP details (`httpx.AsyncClient` / `httpx.Client` with 5s connect/8s read timeouts).
2. **Canonical Normalizer (`src/services/live_normalizer.py`):**
   - Maps provider format strings (`t20`, `t20i`, `odi`, `test`, `hundred`, `firstclass`, `list_a`) to CricIntel's exact `canonical_format` & `format_group`.
   - Resolves team names via `resolve_universal_team()` and `UNIVERSAL_TEAM_NAME_ALIASES` so `"Royal Challengers Bangalore"` / `"Delhi Daredevils"` / `"India"` map cleanly to existing `team_id` values (`rcb`, `dc`, `male_intl_india`, `female_intl_india`).
   - Resolves players via `people.csv` keys (`key_cricinfo`, `key_cricbuzz`) or exact canonical name match when available; otherwise uses deterministic `ext:<provider>:<id>` fallback (never fabricating a Cricsheet `player_id`).
3. **Deduplication & Historical Reconciliation Engine:**
   - Computes `match_signature = f"{match_date}|{canonical_format}|{gender}|{sorted([team1_id, team2_id])}"`.
   - Checks `matches.parquet` (only dates >= recent cutoff, e.g., last 45 days) and `external_match_mappings`.
   - **Rule of Authority:** If a recently completed match is now present in `data/universal/matches.parquet`, mark `canonical_historical_match_id` and prefer the Cricsheet Parquet scorecard & Phase 5 analytics; otherwise serve the SQLite live/recent snapshot without inserting duplicate rows into Parquet.
4. **TTL Cache & Stale-While-Revalidate Policy:**
   - **Live match summary:** TTL `25–45s`
   - **Live scorecard:** TTL `20–30s`
   - **Upcoming fixtures schedule:** TTL `30–60 min`
   - **Recently completed match (no longer changing):** TTL `24 hours` (or permanent until Cricsheet supersedes it)
   - If the upstream provider errors (`429 Rate Limited`, `5xx`, timeout) or daily quota is reached, serve the last SQLite snapshot with `is_stale = True` and an explicit warning string—never crashing the UI.

---

## 6. Free API Integration Requirements

1. **Credentials & Environment Configuration:**
   - Store keys strictly in `.env` (already listed in `.gitignore` line 5) — e.g. `CRICINTEL_LIVE_PROVIDER=none|cricapi|mock`, `CRICINTEL_LIVE_API_KEY=...`, `CRICINTEL_LIVE_DAILY_LIMIT=100`.
   - Never expose API keys to the Vite frontend (`VITE_*` variables are bundled into browser JS); **all external requests must originate from FastAPI**.
   - When `CRICINTEL_LIVE_PROVIDER` is unset or `none`, `/api/v1/live/*` must return a clean `configured: false` status (`200` empty list with informational `meta`, or `503 LIVE_PROVIDER_NOT_CONFIGURED`) so local offline setups continue working seamlessly.
2. **Quota & Hardware Constraints (8 GB RAM / Intel i3-1215U):**
   - Free cricket APIs typically allow **100 requests/day** (e.g., CricAPI free tier) or **100–500 requests/month** (free RapidAPI tiers) and may omit Women's, Domestic, or The Hundred ball-by-ball details.
   - Server-side SQLite TTL caching is mandatory so 10 UI tabs or frequent polling share **one** upstream call per TTL window.
   - Never run background daemon threads on FastAPI startup that burn free quota while idle; fetch lazily on user request (with `backoff_until_utc` circuit breaking).
3. **Attribution & Licensing:**
   - Respect provider terms of service (no scraping HTML pages, no CAPTCHA bypass, display provider attribution in the Match Centre freshness footer when active).

---

## 7. Risks, Limitations & Testing Plan

### 7.1 Technical Risks & Limitations
- **Free API Coverage Gaps:** Free tiers frequently drop women's matches, domestic First-Class/List-A, and The Hundred (`balls_per_over = 5`), or omit `fall_of_wickets` / `maidens` / `economy`. The normalizer must allow nullable fields and avoid dividing by 6 when `balls_per_over == 5`.
- **Quota Exhaustion:** Polling a live match every 15s for 3 hours = 720 calls, exhausting a 100-call/day free tier in 25 minutes. Mitigate via **45s–60s server TTL + tab-visibility pause + hard daily budget cap (`provider_sync_state`)**.
- **Team / Player Name Drift:** External feeds use abbreviations (`IND`, `MI`, `RCB`) or spelling variants (`Bengaluru` vs `Bangalore`). Unmatched entities must gracefully retain `raw_team_name` without corrupting canonical `teams.parquet` records.
- **Duplicate Collision:** Same match appearing in both live SQLite cache and updated Cricsheet Parquet after a future batch ingestion run. Mitigate via `match_signature` matching at read time.
- **ML Simulator Compatibility:** `POST /api/v1/simulations/what-if` expects valid `overs_completed` and `canonical_format` + `gender` with an active model. Live matches with `innings_break`, rain delays, or `Test_FC/female` must cleanly handle `400` responses without breaking the live scorecard.

### 7.2 Verification & Testing Plan
1. **Backend Unit Tests (`pytest`, mocked `httpx` transport — zero live network calls):**
   - Provider adapter parsing for `live`, `innings_break`, `completed`, `scheduled`, `abandoned`, and `5-ball Hundred` payloads.
   - Normalizer & deduplication tests verifying: (a) external `match_id` matching a Cricsheet `match_signature` reconciles without creating duplicates, (b) `resolve_universal_team` preserves existing `team_id`s, (c) Women's vs Men's teams never collide.
   - SQLite TTL cache hit/miss, `429` rate-limit backoff, stale-cache fallback, and unconfigured provider (`CRICINTEL_LIVE_PROVIDER=none`) behavior.
   - Regression verification: all existing tests (`tests/test_api_matches.py`, `tests/test_api_scorecard.py`, `tests/test_api_universal.py`) continue passing 100%.
2. **Frontend Unit & Component Tests (`vitest`):**
   - `MatchCentrePage` switching across `Live`, `Recent`, `Upcoming`, and `Historical Archive` tabs.
   - `MatchDetailPage` rendering live chase banner, scheduled fixture empty state, stale-data warning banner, and 5-ball Hundred overs.
   - Polling pause on `visibilitychange` (`hidden`) and no full-page reload on background score update.
3. **Manual Smoke Test with Mock & Free Sandbox Key:**
   - Verify on `127.0.0.1:8000` + `127.0.0.1:5173` with zero console errors and low RAM footprint.

---

## 8. Phased Implementation Roadmap

### Phase A — Provider-Independent Backend Core & SQLite Cache
1. Add SQLite tables (`live_matches`, `live_scorecards`, `external_entity_mappings`, `provider_sync_state`) in a dedicated `src/services/live_store.py` (preserving `sqlite_store.py` tables).
2. Implement `LiveCricketProvider` protocol, `MockFixtureProvider` (for deterministic tests/offline demos), and `LiveNormalizer` + `match_signature` deduplicator.
3. Add `httpx`-based free-tier adapter (configured solely via `.env`) with strict timeouts, TTL caching, and daily quota guardrails.

### Phase B — Non-Breaking FastAPI Endpoints (`/api/v1/live/*`)
1. Create `src/api/routers/live.py` (`/live/status`, `/live/matches`, `/live/matches/{id}`, `/live/matches/{id}/scorecard`) and mount in `src/api/main.py`.
2. Optionally add non-breaking `sort=asc|desc` query param to existing `GET /api/v1/matches` (default `"asc"`).
3. Add comprehensive `pytest` integration tests using mocked `httpx` responses and verify all existing backend tests pass untouched.

### Phase C — Match Centre Frontend Integration
1. Add `frontend/src/api/liveApi.ts`, `useLivePolling` hook (visibility-aware), and extended `MatchStatus` / `LiveFreshnessMeta` types.
2. Add `Live / Recent / Upcoming / Historical` status filter tabs, live score/overs display on `MatchListCard`, freshness pill, and provider-unavailable banner in `MatchCentrePage`.
3. Update `MatchDetailPage` + `MatchHeaderBanner` for live chase/crease strips, scheduled fixture states, and incremental score updates without page reloads.

### Phase D — Live Simulation Bridge & End-to-End Verification
1. Optionally pass live 1st/2nd innings state into existing `POST /api/v1/simulations/what-if` for live Win Probability & Score Projection (respecting `UNSUPPORTED_MODEL_COHORT` and `Statistical Estimate` labeling).
2. Run `tsc -b && vite build`, `vitest run`, full backend `pytest`, and live browser `1440×900` verification.
