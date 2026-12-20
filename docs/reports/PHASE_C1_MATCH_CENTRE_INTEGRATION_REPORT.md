# CricIntel AI — Phase C.1: Match Centre Real Data Integration Report

**Date:** 2026-12-09
**Scope:** Connect the React + TypeScript Match Centre frontend to the Phase B.2 `BigBallsProvider` backend (`/api/v1/live/*`) across `LIVE`, `RECENT`, `UPCOMING`, and `HISTORICAL` views while preserving the existing Home Dashboard, Historical Cricsheet archive, ML models, and design system.

---

## 1. Files Created & Modified

| File | Change |
|---|---|
| `frontend/src/types/api.ts` | **Modified (additive).** Added typed contracts for `/api/v1/live/*`: `LiveMatchStatus`, `MatchCentreTab`, `LiveTeamInfo`, `LiveInningsScoreSummary`, `LiveCreaseState`, `LiveFreshnessInfo`, `LiveMatchSummary`, `LiveMatchDetail`, `LiveScorecardInnings`, `LiveScorecardData`, `LiveStatusData`, and `LiveListMeta`. |
| `frontend/src/api/liveApi.ts` | **Created.** Typed client functions `fetchLiveStatus()`, `fetchLiveMatches()`, `fetchLiveMatchDetail()`, `fetchLiveMatchScorecard()`, plus `isLiveProviderMatchId()` to route provider-prefixed IDs (`bigballs:...`, `mock:...`) cleanly without disturbing Cricsheet archive IDs. |
| `frontend/src/hooks/useLivePolling.ts` | **Created.** Visibility-aware `useLivePolling()` hook (`DEFAULT_LIVE_POLL_INTERVAL_MS = 300_000`) aligned with backend's 300s SQLite cache TTL; pauses automatically when `document.visibilityState === 'hidden'` and runs only when `enabled === true` (`LIVE` tab or active live match detail). |
| `frontend/src/utils/formatters.ts` | **Modified (additive).** Added `formatUtcTimestamp()` and `formatLiveInningsCompact()` (renders optional wickets/overs honestly without fabricating `/0` or `(0.0 ov)`). |
| `frontend/src/components/matchCentre/LiveMatchListCard.tsx` | **Created.** Match card for `LIVE`, `RECENT`, and `UPCOMING` feeds with pulsing `LIVE` badge, format/gender/tier pills (deduplicated), unmistakable `MOCK DATA` pill when `is_mock=true`, team abbreviations & badges, actual scores/wickets/overs when available, schedule/target summary, and freshness timestamp. |
| `frontend/src/components/matchCentre/LiveFiltersBar.tsx` | **Created.** Universal dynamic filter bar (`search`, `All / Men's / Women's`, `Test / ODI / T20I / T20 / Hundred / List-A / First-Class` format pills with live counts, `Tier`, dynamically populated `Competition`, `Venue`, `Season`, `Date`, `Refresh`, `Reset`). |
| `frontend/src/components/matchCentre/LiveMatchDetailView.tsx` | **Created.** Detail & multi-innings scorecard view for live/recent/upcoming matches displaying stale/mock alerts, match header, team cards, live CRR/RRR/target chase strip, individual crease availability disclosure, multi-innings tabs, batting & bowling tables, conditional Extras/FOW (only when supplied), and honest no-deliveries disclosure. |
| `frontend/src/components/matchCentre/MatchHeaderBanner.tsx` | **Modified (1 line).** Updated `Back to Match Centre` link to `/match-centre?tab=historical` so historical match detail views return directly to the `HISTORICAL` tab. |
| `frontend/src/pages/MatchCentrePage.tsx` | **Modified.** Implemented 4 tabs (`LIVE`, `RECENT`, `UPCOMING`, `HISTORICAL`) synced with `?tab=`, in-memory client tab caching across switches, visibility-aware 300s `LIVE` polling, freshness/quota/stale/mock banners, and lazy-loading historical discovery catalogs only when `HISTORICAL` tab is open. |
| `frontend/src/pages/MatchDetailPage.tsx` | **Modified.** Routed `isLiveProviderMatchId(matchId)` cleanly to `/api/v1/live/matches/{id}` + `/scorecard` (`LiveMatchDetailView`) with conditional 300s polling while live/innings-break, preserving historical Cricsheet detail & analytics tabs unchanged. |
| `frontend/src/test/matchCentre.test.tsx` | **Modified (1 line).** Updated historical discovery test entry route to `/match-centre?tab=historical`. |
| `frontend/src/test/matchCentreLive.test.tsx` | **Created.** Vitest suite verifying 4-tab datasets, Men's/Women's & franchise/international filters, tab cache reuse, live scorecard without fake deliveries, `MOCK DATA` separation, `503` error handling without silent mock fallback, and polling pause when browser tab is hidden. |

---

## 2. Verified Real API Data & Live Browser Evidence (`1440×900`)

Tested live against `uvicorn src.api.main:app --port 8000` (`BigBallsProvider`, `is_mock: false`) and Vite dev server (`http://localhost:5173`):

1. **`LIVE` Tab (`/match-centre`, 7 real live fixtures verified):**
   - Rendered Men's & Women's & International & Franchise matches simultaneously:
     - `International League T20`: `Sharjah Warriorz` vs `Abu Dhabi Knight Riders` (`76/1 (6.5 ov)`, `Target 184`)
     - `India Women tour of South Africa`: `South Africa Women` (`276`) vs `India Women`
     - `T20I Cricket`: `Uzbekistan` vs `Singapore`
     - `Test Cricket`: `New Zealand` vs `Australia` (`Australia 294`)
   - Verified `Auto-poll: 5m (active)`, `Served from SQLite cache (300s TTL)`, `Quota today: 9/900`, zero `MOCK DATA` banners.
2. **`RECENT` Tab (87 completed matches verified):**
   - Rendered completed international/franchise results (`Punjab Titans 123` vs `Eldoret Tigers 101`, `Uganda 291` vs `Jersey 259`, `Armed Police Force Women 79` vs `Gandaki Province Women 78`).
3. **`UPCOMING` Tab (100 scheduled fixtures verified):**
   - Rendered scheduled fixtures across `Test` (`27`), `ODI` (`60`), `T20` (`27`), `T20I` (`2`) (`Titans vs Knights · Scheduled 27 Dec, 13:30`, `Rajasthan vs Chhattisgarh`, `Odisha vs Kerala`) with clean `Yet to play` labels.
4. **`HISTORICAL` Tab (4,650+ Cricsheet fixtures verified):**
   - Preserved Cricsheet archive filters (`All Tiers`, `Seasons`, `Teams`, `Venues`, `D/L`, `Include Domestic`), showing e.g. `Nepal Premier League · Season 2026/27` and working `Scorecard →` navigation.
5. **Live Match Details (`/match-centre/bigballs:1ae1e4e7-681a-45b3-bc8d-984587ab081c?tab=live`):**
   - Rendered `International League T20`, `Sharjah Warriorz (Target 184 set)` vs `Abu Dhabi Knight Riders 76/1 (6.5 ov)`, `CRR 11.69 · RRR 8.00 · Need 108`, explicit Free-tier individual crease disclosure, and honest `Detailed Scorecard Unavailable` notice (never fabricating batting/bowling rows or deliveries).

### Captured `1440×900` Screenshots (Artifact Directory)
- `C:\Users\pratham\.gemini\antigravity\brain\205f8932-030d-42b2-a8ce-7ceada614b41\match_centre_live.png`
- `C:\Users\pratham\.gemini\antigravity\brain\205f8932-030d-42b2-a8ce-7ceada614b41\match_centre_recent.png`
- `C:\Users\pratham\.gemini\antigravity\brain\205f8932-030d-42b2-a8ce-7ceada614b41\match_centre_upcoming.png`
- `C:\Users\pratham\.gemini\antigravity\brain\205f8932-030d-42b2-a8ce-7ceada614b41\match_centre_historical.png`
- `C:\Users\pratham\.gemini\antigravity\brain\205f8932-030d-42b2-a8ce-7ceada614b41\match_detail_live.png`

---

## 3. Build, Automated Test & Browser Console Results

### Frontend Production Build (`tsc -b && vite build`)
- **Result:** Passed (`6.78s`, zero TypeScript or bundler errors).

### Frontend Unit & Integration Tests (`vitest run`)
- **Result:** **3 test files, 10/10 tests passed** (`11.71s`):
  - `src/test/matchCentreLive.test.tsx`: **3/3 passed**
  - `src/test/matchCentre.test.tsx`: **2/2 passed**
  - `src/test/dashboard.test.tsx`: **5/5 passed**

### Backend Regression Tests (`pytest`)
- **Result:** **41/41 passed, 1 warning in 35.77s** (`0` failed, `0` skipped):
  - `tests/test_phase_b2_bigballs_provider.py` (3 passed)
  - `tests/test_phase_b_live_api.py` (6 passed)
  - `tests/test_phase_a_live_backend.py` (6 passed)
  - `tests/test_api_matches.py` (12 passed)
  - `tests/test_api_scorecard.py` (9 passed)
  - `tests/test_api_universal.py` (5 passed)

### Headless Chrome Console & Network Audit
- **API / App network failures (`NON-FAVICON FAILED REQUESTS`):** `[]` (0 API or JS failures across `LIVE`, `RECENT`, `UPCOMING`, `HISTORICAL`, `Live Match Detail`, and Home `/`).
- **Uncaught JS exceptions:** `[]` (0 exceptions).
- **Note:** Browser logged one `404` for `http://localhost:5173/favicon.ico` (no static favicon asset configured in Vite `public/`).

---

## 4. Known Limitations & Notes

1. **Free-tier scorecard availability on ongoing matches:** Big Balls populates innings scorecards mainly after match completion (and selectively across leagues); ongoing live/recent matches without published scorecards display `Detailed Scorecard Unavailable` cleanly rather than synthetic tables.
2. **Individual batter/bowler crease lines & live ball-by-ball:** Unavailable on Big Balls Free tier (`Pro $299/mo` `/deliveries` excluded); disclosed cleanly on the match detail view.
3. **Batch list cap (100 items):** `RECENT` (14d) and `UPCOMING` (30d) load the newest 100 fixtures per batch to conserve the `1,000 req/day` Free quota; earlier Cricsheet history remains complete under the `HISTORICAL` tab.
4. **Home Dashboard & Other Modules:** Left completely untouched per Phase C.1 constraints.
