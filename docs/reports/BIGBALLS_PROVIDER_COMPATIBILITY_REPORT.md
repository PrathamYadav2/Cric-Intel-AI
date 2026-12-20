# CricIntel AI — Phase B.1: Big Balls Sports Data Provider Compatibility Report

**Audit Date:** 2026-12-09
**Candidate Plan Evaluated:** Big Balls Sports Data — **Free Tier** (`1,000 req/day`, `100 req/min`, 1 selected sport, current season scope)
**Audit Status:** Documentation + OpenAPI 3.1 + Live Public Discovery (`/v1/sports`, `/v1/coverage`) verified; **Authenticated cricket endpoints NOT executed yet** because `BBS_API_KEY` is unconfigured.

---

## 1. Documentation & Discovery Verification

Inspected official provider sources directly:
- `https://bigballsdata.com/cricket-api`
- `https://bigballsdata.com/docs/authentication`
- `https://bigballsdata.com/docs/rate-limits`
- `https://bigballsdata.com/docs/sports`
- `https://bigballsdata.com/openapi.json` (OpenAPI 3.1 spec)
- Live unauthenticated gateway probes (`GET https://api.bigballsdata.com/v1/sports` and `GET https://api.bigballsdata.com/v1/coverage`, both **HTTP 200 OK**).

### Verified Authentication & Security Contract
- **No anonymous cricket access:** Every `/v1/cricket/*`, `/v1/games`, and `/v1/matches` request requires an issued key prefixed `bbs_live_...`. Only `GET /v1/sports` and `GET /v1/coverage` work without a key (shared `30 req/min` IP limit).
- **Auth headers:** `Authorization: Bearer <BBS_API_KEY>` (recommended) or `x-api-key: <BBS_API_KEY>`.
- **Local configuration prepared:**
  - Created gitignored [.env](../../.env) containing empty placeholder `BBS_API_KEY=` (verified `.gitignore` line 5 excludes `.env`).
  - Added secure reader [src/config/env.py](../../src/config/env.py) (`get_bbs_api_key()`, `has_bbs_api_key()`).
  - Created bounded read-only probe [scripts/audit_bigballs_provider.py](../../scripts/audit_bigballs_provider.py) (`MAX_REQUESTS = 8`, explicit secret redaction, halts immediately on `401`/`403`/`429`, writes nothing to `data/app.db` or Parquet).
- **Security & refusal test executed:**
  - Ran `.\.venv\Scripts\python.exe scripts/audit_bigballs_provider.py` without `BBS_API_KEY` -> exited cleanly with code `2` and refused all authenticated requests.

---

## 2. Verified Endpoints & Free-Tier Availability

| Method & Path | Plan Required | Purpose & OpenAPI Behavior | Verified Live Status |
|---|---|---|---|
| `GET /v1/sports` | Public (30/min IP) | Lists 9 sports including `cricket` | **HTTP 200** (actual output verified) |
| `GET /v1/coverage` | Public (30/min IP) | Coverage inventory across leagues, counts, freshness | **HTTP 200** (actual output verified) |
| `GET /v1/cricket/series` | Free | Complete competition list (`id`, `name`, `match_count`, `first_match`, `latest_match`). Rejects `?page=`, `?offset=`, `?country=`, `?format=` with **400** | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/cricket/matches` | Free | Match list filtered by `?series=`, `?date=YYYY-MM-DD[:END]`, `?tz=`, `?limit=`, `?offset=`/`?page=`. **Rejects `?status=` with 400** | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/cricket/matches/{id}` | Free | Returns `data.stats` (`FieldResult` envelope or null) | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/cricket/matches/{id}/scorecard` | Free | OpenAPI notes this currently returns the **identical** payload (`data.stats`) as `/v1/cricket/matches/{id}` | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/cricket/matches/{id}/state` | Free | Current innings summary (`innings_number`, `batting_team`, `overs_bowled`, `runs_scored`, `wickets_fallen`, `current_run_rate`, `target`, `required_run_rate`, `dls_target`, `result_method`, `recorded_at`). **Live ingest runs every 5 minutes (`*/5 * * * *`) while in progress** | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/cricket/players/{id}` | Free | Career + `by_format` batting & bowling totals | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/games?sport=cricket` | Free | Top-of-page live/today/upcoming ribbon (~15–20 games/sport/day cap, 30s Redis cache). Accepts `?status=upcoming\|live\|final`, `?date=` | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/matches?sport=cricket` | Free | Upcoming & recent cross-sport match list | Not executed (requires `BBS_API_KEY`) |
| `GET /v1/cricket/matches/{id}/deliveries` | **Pro ($299/mo)** | Ball-by-ball delivery stream (**excluded under Free plan rule**) | Blocked by tier policy |

---

## 3. Actual Test Results & Observed Public Discovery Data

### Live Unauthenticated Probe Evidence (2026-12-09)
- **`GET https://api.bigballsdata.com/v1/sports` -> `200 OK`**
  - Rate headers observed: `x-ratelimit-limit: 30`, `x-ratelimit-remaining: 29`, `x-ratelimit-reset: 1796834571`.
  - Confirmed `{"slug": "cricket", "name": "Cricket", "aliases": []}` in `data`.
- **`GET https://api.bigballsdata.com/v1/coverage` -> `200 OK`**
  - Snapshot timestamp: `2026-12-05T12:40:03.247Z`.
  - Cricket totals reported in `/v1/coverage`: **`790` leagues/series**, **`25,770` total matches** (`24,556` finished, `1,183` scheduled ahead).

### Coverage Breakdown (Observed in `/v1/coverage` + `/docs/sports`)

| Evaluation Area | Evidence Observed | Gaps / Caveats |
|---|---|---|
| **A. Live Matches & Updates** | `/v1/cricket/matches/{id}/state` and `/v1/games?sport=cricket&status=live` documented on Free tier. | `/state` OpenAPI spec states live ingest runs **every 5 minutes** (`*/5 * * * *`), NOT second-by-second; does **not** include batter/bowler crease state; `/cricket-api` telemetry banner still showed `Last ingested 2026-09-16` on several summary blocks — **must be tested live with `BBS_API_KEY`**. |
| **B. Upcoming International Fixtures** | **26 leagues** in `/v1/coverage` carry `scheduled > 0` (`1,183` scheduled total), including `T20 Internationals` (`321`), `One Day Internationals` (`312`), `Test Cricket` (`40`), and bilateral Men's & Women's tours through **Apr 2027**. | Free tier coverage note (`"Free covers the current season"`) and freshness currency must be confirmed with authenticated calls. |
| **C. Latest Completed & Recent Results** | `24,556` finished matches indexed across international, franchise, and domestic series (`data_through` up to `2026-12-05` in `/v1/coverage` for ODI, T20I, WBBL, SMAT, Sheffield Shield). | Unverified whether Free tier filters recent bilateral series beyond current season cutoff. |
| **D. Men's & Women's Cricket** | **291 leagues** matching `women`, including `WBBL` (`545`), `The Hundred (Women's)` (`188`), `Women's Super Smash` (`148`), `ECB Women's One-Day Cup` (`129`), `ICC Women's T20 World Cup` (`122`), `Vitality Blast Women` (`112`), `WPL` (`88`), `WCPL` (`33`), and women's bilateral tours (`scheduled > 0`). | `/v1/cricket/matches` unified `Match` object has **no `gender` field**; gender must be inferred from league/team names. |
| **E. Formats** | **Test** (`990` total, `40` scheduled), **ODI** (`3,620` total, `312` scheduled), **T20I** (`1,534` total, `321` scheduled), **Domestic/Franchise T20** (`IPL`, `SMAT`, `Vitality Blast`, etc.), **The Hundred** (`Men's` 201 + `Women's` 188), **First-Class** (`County Championship`, `Ranji Trophy`, `Sheffield Shield`, `Plunket Shield`), **List-A** (`One-Day Cup`, `Vijay Hazare Trophy`, `Rachael Heyhoe Flint Trophy`). | `Match` list schema omits `canonical_format` and `balls_per_over`; bilateral tour series (`"Australia Women tour of South Africa"`) bundle Test/ODI/T20I under one tour string. |
| **F. Target Competitions** | Verified present in `/v1/coverage`: **IPL** (`1,260`), **WPL** (`88`), **BBL** (`702`, `40` scheduled), **WBBL** (`545`), **PSL** (`357`), **BPL** (`469`), **CPL** (`457`), **WCPL** (`33`), **SA20** (`160`, `30` scheduled), **ILT20 / International League T20** (`173`, `12` scheduled), **MLC** (`143`), **The Hundred** (`389` combined), **ICC tournaments** (`77` series matches incl. World Cups & Qualifiers). | `/docs/sports` flags T20I scorecards at **42.1%** (`320/760` in archive), whereas Test/ODI/franchises are `98.8%–100%`. |
| **G. Scorecards & Deliveries** | `scorecard` endpoint on Free tier (`22,539` finished matches documented on `/cricket-api`). **Deliveries (`pbp`) is `none` across leagues in `/v1/coverage` and requires Pro ($299/mo).** | `stats.value` internal JSON shape of `/v1/cricket/matches/{id}/scorecard` cannot be inspected from OpenAPI (`value` is untyped) without a real `BBS_API_KEY`. |

---

## 4. Compatibility Assessment Against Phase A & Phase B Architecture

| CricIntel Component | Compatibility Finding | Required Adaptation (When Implementing Adapter) |
|---|---|---|
| [`LiveCricketProvider`](../../src/services/live_providers/base.py) | Fits `fetch_live_matches`, `fetch_upcoming_fixtures`, `fetch_recent_matches`, and `fetch_match_scorecard` cleanly. | Note `fetch_live_matches()` cannot use `?status=live` on `/v1/cricket/matches` (returns `400`); must query `/v1/games?sport=cricket` or filter `/v1/cricket/matches?date=...` locally. |
| [`live_normalizer.py`](../../src/services/live_normalizer.py) | `MatchStatus` enum mismatch (`in_progress`, `finished`, `postponed`, `cancelled`, `suspended` vs CricIntel's `live`, `innings_break`, `completed`, `scheduled`, `abandoned`, `no_result`). | Map `in_progress -> live`, `finished -> completed`, `cancelled -> abandoned`, `postponed/suspended -> scheduled` (preserve raw in `status_detail`). Infer `gender`, `canonical_format`, and `balls_per_over=5` for Hundred from league/team strings; check historical Cricsheet `match_signature` dedup. |
| [`LiveCacheService`](../../src/services/live_store.py) & Quota Guard | Compatible with `LiveTTLConfig` + `provider_sync_state` + `429 Retry-After` circuit breaker (`500 4xx / 1h` or `80% >= 200 req` trips Big Balls' key cooldown). | Treat Big Balls `429` headers (`X-RateLimit-Remaining`, `X-RateLimit-Reset`, `X-RateLimit-4xx-Cooldown`) strictly; never spin on `4xx` responses (would trigger 4xx cooldown!). |
| **Missing Data Risks** | 1. **Active crease state (`RawProviderCreaseState`):** `/state` has overs/runs/wickets/rates/target, **no batter/bowler crease lines**.<br>2. **Scorecard JSON:** Unverified exact keys inside `data.stats.value`.<br>3. **No live ball-by-ball on Free:** `/deliveries` is Pro-only (`$299/mo`).<br>4. **ID collision:** Big Balls uses internal UUIDs (`Match.id`) with no Cricsheet IDs — relies on `match_signature` + `external_entity_mappings`. | Populate `crease_state` only with team/run-rate fields available from `/state`; leave batter/bowler fields `None` unless supplied in `stats.value`. Never emit synthetic balls when `recent_deliveries` is unavailable. |

---

## 5. Conservative Quota & Polling Strategy (Within 1,000 req/day)

Because `/v1/cricket/matches/{id}/state` only ingests upstream updates **every 5 minutes** (`*/5 * * * *`) and `/v1/games` uses a 30s cache, rapid per-match polling wastes quota with zero freshness gain:

- **Recommended Free-Tier TTL & Batch Strategy:**
  1. **Match strip (`live` + `today`):** Batch query `/v1/games?sport=cricket` (or `/v1/cricket/matches?date=TODAY:TODAY+2`) at **`300s` (5-min) TTL** ONLY when UI users actively request `/api/v1/live/matches` -> `~12 req/hr` -> **`~96–144 req/day`** during live match hours (0 when idle).
  2. **Upcoming fixtures (`upcoming`):** Batch query `/v1/matches?sport=cricket` / `/v1/cricket/matches?date=TODAY:TODAY+14` at **`3,600s` (1-hr) TTL** -> **`<= 24 req/day`**.
  3. **Live `/state` & `/scorecard`:** Fetch **only on explicit user click** on `/api/v1/live/matches/{id}` or `/scorecard` (never poll every live match automatically in background!):
     - Live match `/state`: cache TTL **`300s` (5 min)**.
     - Completed match `/scorecard`: cache TTL **`86,400s` (24 hr)** or permanent once `finished`.
     - Typical usage: `~50–100 req/day`.
- **Total expected daily usage:** **`~150–270 requests/day`** (< 30% of the `1,000/day` Free cap), safely preventing both daily quota exhaustion and 4xx circuit-breaker trips.

---

## 6. Security Checks

- `.env` added with empty `BBS_API_KEY=`; verified `.gitignore` ignores `.env`.
- `src/config/env.py` never prints, logs, or serializes secret values.
- `scripts/audit_bigballs_provider.py` refuses execution without `BBS_API_KEY`, redacts key values from errors, never logs `Authorization` headers, caps requests (`<= 8`), and touches zero production files/DBs.
- `MockFixtureProvider` and all Phase A/B contracts remain intact and untouched.

---

## 7. Go / No-Go Recommendation & Next Step

**Recommendation: CONDITIONAL GO (Pending 1 Authenticated Probe Run)**

- **Strong fit on Free Tier for:** multi-format & Men's/Women's **upcoming schedules** (`1,183` scheduled matches across 26 leagues/tours through 2027), **recent finished matches**, and **completed match scorecards** within 1,000 req/day.
- **Confirmed limitations on Free Tier:**
  1. In-progress live updates run on a **5-minute backend ingest cadence** (suitable for 5-minute scorecard/score refresh, not real-time ball-by-ball streaming).
  2. **Ball-by-ball deliveries (`/deliveries`) require Pro ($299/mo)** and cannot be used under Free-plan rules.
  3. Exact `stats.value` scorecard schema, active crease fields (if any), and Free-tier current-season cutoff have **not** been verified live because no `BBS_API_KEY` is present yet.

### What Remains Before Implementing a Real `BigBallsProvider` Adapter
1. Obtain a free key (`bbs_live_...`) from Big Balls Sports Data (`https://bigballsdata.com/signup`), select **Cricket** as your free-tier sport, and add `BBS_API_KEY=your_key` to local `.env`.
2. Run the read-only probe once locally:
   ```powershell
   .\.venv\Scripts\python.exe scripts/audit_bigballs_provider.py
   ```
3. Review the returned `/v1/cricket/matches`, `/scorecard`, `/state`, and `/v1/games` payloads (confirming live freshness dates, exact scorecard field keys, and free-tier coverage) before writing a `BigBallsProvider` adapter in Phase B.2.
