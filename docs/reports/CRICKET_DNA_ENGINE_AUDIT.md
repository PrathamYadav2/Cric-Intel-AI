# CricIntel AI — Cricket DNA Engine: Existing Implementation Audit

**Audit Date:** 2026-12-12  
**Audit Scope:** Read-only assessment of existing backend services, API endpoints, frontend components, universal dataset coverage, technical limitations, and feature feasibility for the multi-format Cricket DNA Engine.  
**Preservation Status:** Zero source files, datasets, databases, or configs were modified during the initial audit. *(Updates 2026-12-12: **Phase D.1 Completed** — [CRICKET_DNA_PHASE_D1_REPORT.md](CRICKET_DNA_PHASE_D1_REPORT.md); **Phase D.2 Completed** — [CRICKET_DNA_PHASE_D2_REPORT.md](CRICKET_DNA_PHASE_D2_REPORT.md); **Phase D.3 Completed** — [CRICKET_DNA_PHASE_D3_REPORT.md](CRICKET_DNA_PHASE_D3_REPORT.md); **Phase D.4 Completed** — [CRICKET_DNA_PHASE_D4_REPORT.md](CRICKET_DNA_PHASE_D4_REPORT.md); **Phase D.5 Final Integration & Validation Completed** — [CRICKET_DNA_PHASE_D5_REPORT.md](CRICKET_DNA_PHASE_D5_REPORT.md).)*

---

## 1. Executive Summary

CricIntel AI **already possesses a production-grade universal backend analytics foundation** for player intelligence — covering **23,241 matches**, **18,698 players**, **1,125 competitions**, **51 seasons** (`2001-12-19` to `2026-11-03`), **51,428 innings**, and **11,739,488 ball-by-ball deliveries** across all seven canonical formats (`Test`, `First-Class`, `ODI`, `List-A`, `T20I`, `T20`, `Hundred`) and both `male` and `female` cricket. It is **not** IPL-only.

However, two major gaps separate the current system from a full **Cricket DNA Engine**:

1. **Frontend Gap (Critical):** Player Intelligence has no functional UI yet. In `frontend/src/App.tsx` and `frontend/src/config/navigation.ts`, `/player-intelligence` renders `ModulePlaceholderPage` with a `"SOON"` badge, and `frontend/src/api/dashboardApi.ts` / `frontend/src/types/api.ts` only consume `GET /api/v1/players` (Topbar search autocomplete), with **zero** frontend calls to player profile, batting, bowling, matchup, explainer, or coaching endpoints.
2. **Backend DNA Depth & Performance Gap:** While core career totals, phase splits (`powerplay`/`middle`/`death` for white-ball; `new_ball`/`middle_overs`/`late_innings` for red-ball), batter-vs-bowler H2H matchups, rule-based explainers, and coaching drills exist, **7 of the 9 target Cricket DNA dimensions** (scoring zones/wagon wheels, venue splits, opposition splits, chase/pressure DNA, season-by-season career evolution, data-driven player archetypes, and comparable-player similarity) are either **unbuilt** or **partially infeasible without external/spatial ball-tracking data**. In addition, the current `GET /api/v1/players/{player_id}` format breakdown executes up to **14 separate Parquet scans**, which is non-optimal for an 8 GB RAM / Intel i3-1215U local environment.

---

## 2. Existing Implementation Inventory

### 2.1 Backend Modules

| Layer | File | Responsibility | Audit Notes |
|---|---|---|---|
| **API Router — Players** | `src/api/routers/players.py` | `/api/v1/players` discovery & player DNA profile/batting/bowling endpoints | Supports universal + IPL scopes, gender auto-narrowing, competition/tier/season/format filters, super-over toggle, provenance metadata |
| **API Router — Analytics** | `src/api/routers/analytics.py` | `/api/v1/matchups`, `/api/v1/teams*`, `/api/v1/venues*` | Exposes `compute_batter_vs_bowler` for head-to-head matchups (`batter_id`, `bowler_id`, `phase`, `venue_id`, etc.) |
| **API Router — Explainer** | `src/api/routers/explainer.py` | `POST /api/v1/explainer/player`, `POST /api/v1/explainer/matchup` | Rule-based natural-language summaries backed by `src/services/explainer.py` |
| **API Router — Coaching** | `src/api/routers/coaching.py` | `GET /api/v1/coaching/player/{player_id}` (+ `/batting`, `/bowling`, `/drills`) | Rule-based weaknesses & training drills derived from batting/bowling & phase metrics (`src/services/coaching.py`) |
| **API Router — Discovery** | `src/api/routers/discovery.py` | `/api/v1/formats`, `/api/v1/genders`, `/api/v1/competitions`, `/api/v1/seasons` | Dynamic filter metadata from `data/universal/` |
| **Batting Analytics** | `src/analytics/batting.py` | `compute_batting_stats`, `compute_batting_phase_stats` | Vectorized Pandas aggregation; handles non-dismissals (`retired hurt`, `retired not out`), excludes wides from `balls_faced`, applies format-specific low-sample thresholds |
| **Bowling Analytics** | `src/analytics/bowling.py` | `compute_bowling_stats`, `compute_bowling_phase_stats` | Vectorized Pandas aggregation; handles bowler-credited dismissals, maidens, 5WI, and `balls_per_over=5` when `canonical_format == "Hundred"` |
| **Matchup Analytics** | `src/analytics/matchups.py` | `compute_batter_vs_bowler` | Batter-vs-bowler H2H metrics (runs, balls, dismissals, SR, avg, boundaries, dots, low-sample warning) |
| **Parquet Data Loader** | `src/analytics/data_loader.py` | `load_matches`, `load_innings`, `load_deliveries`, `load_players_lookup`, `load_venues_lookup`, `load_teams_lookup` | Column-pruned & Hive partition-pruned PyArrow Parquet scans (`format_group` & `gender` partitions) |
| **Metrics Config** | `src/analytics/metrics_config.py` | Format thresholds, phase sets, dismissal rules | `FORMAT_SAMPLE_THRESHOLDS` for `T20`, `ODI_LA`, `Test_FC`; `VALID_PHASES`; `BOWLER_CREDITED_WICKET_KINDS`; `NON_DISMISSAL_WICKET_KINDS` |

### 2.2 Backend Tests

| Test File | Coverage |
|---|---|
| `tests/test_api_players.py` | 6 integration tests: exact/alias player search, 404 on unknown player, IPL profile vs analytics reconciliation, phase/venue/Super Over filtering, invalid phase & low-sample warnings |
| `tests/test_api_universal.py` | Multi-format player DNA verification: Women's international player search (`Perry`), Virat Kohli universal format breakdown (`Test`, `ODI`, `T20I`, `T20`), Test `new_ball` batting, Test H2H matchups, `/explainer/player`, `/coaching/player/{player_id}` |

### 2.3 Frontend Modules & Wiring

| Layer | File | Current State |
|---|---|---|
| **Navigation Config** | `frontend/src/config/navigation.ts` | Defines `player-intelligence` (`path: '/player-intelligence'`, subtitle `'Cricket DNA & profiles'`) **without** `isReady: true`, displaying `"SOON"` in sidebar |
| **App Routing** | `frontend/src/App.tsx` | Maps `/player-intelligence` to `<ModulePlaceholderPage route={route} />` |
| **Topbar Global Search** | `frontend/src/components/layout/Topbar.tsx` | **Already calls** `fetchPlayers({ q, scope: 'universal', pageSize: 5 })` and navigates on selection to `/player-intelligence?player=${encodeURIComponent(p.player_id)}` |
| **Dashboard API Client** | `frontend/src/api/dashboardApi.ts` | Implements `fetchPlayers` only; **no** API client exists for `/players/{id}`, `/batting`, `/bowling`, `/matchups`, `/explainer/player`, or `/coaching/player/{id}` |
| **TypeScript API Types** | `frontend/src/types/api.ts` | Contains `PlayerSummary`, `TeamRecordItem`, `VenueStatsItem`, `ModelRunItem`, `DecisionExplanation`, etc., but **no** `PlayerDNAProfile`, `BattingMetrics`, `BowlingMetrics`, `FormatBreakdownItem`, or `MatchupItem` interfaces |
| **Player Visual Assets** | `frontend/src/components/common/PlayerAvatar.tsx` & `frontend/src/utils/playerAssets.ts` | Deterministic monogram initials fallback (`VERIFIED_PLAYER_PHOTOS` map is currently empty `{}` with zero bundled player photos — prevents mismatched photos safely) |

---

## 3. Existing API Endpoints & Contracts

### 3.1 Player Discovery & DNA Endpoints (`src/api/routers/players.py`)

| Method & Path | Query Parameters | Response Data Schema | Notes & Gaps |
|---|---|---|---|
| `GET /api/v1/players` | `q`, `scope`, `is_ipl_player`, `gender`, `is_international_player`, `page`, `page_size` | `ApiResponse<list[PlayerSummary]>` | Searches `name`, `unique_name`, and `player_aliases.parquet`. Returns `has_male_matches`, `has_female_matches`, `has_international_matches`, `aliases`. |
| `GET /api/v1/players/{player_id}` | `scope`, `canonical_format`, `format_group`, `gender`, `competition`, `competition_tier`, `team_type`, `include_domestic`, `season`, `include_super_over` | `ApiResponse<PlayerDNAProfile>` | Returns overall `batting`, `batting_phases`, `bowling`, `bowling_phases`, and `format_breakdown` (`canonical_format`, `gender`, `batting`, `bowling`). **Omits `venue_id` filter**, venue splits, opposition splits, career timeline, pressure splits, archetypes, and similar players. |
| `GET /api/v1/players/{player_id}/batting` | Same as above + `venue_id`, `phase` | `ApiResponse<Optional[BattingMetrics]>` | Validates `phase` against `canonical_format` / `format_group`. |
| `GET /api/v1/players/{player_id}/bowling` | Same as above + `venue_id`, `phase` | `ApiResponse<Optional[BowlingMetrics]>` | Applies `balls_per_over = 5` if `canonical_format == "Hundred"` else `6`. |

### 3.2 Supporting Endpoints Usable by Cricket DNA

- **`GET /api/v1/matchups`**: `batter_id`, `bowler_id`, `season`, `venue_id`, `phase`, `include_super_over`, plus all universal format/gender/competition filters -> batter-vs-bowler H2H records sorted by volume/runs.
- **`POST /api/v1/explainer/player`**: `player_id`, `role` (`batting`/`bowling`), and universal filters -> rule-based narrative bullets, statistical evidence, and built-in `CORRELATION_LIMITATION` / `MISSING_CONTEXT_LIMITATION` caveats.
- **`GET /api/v1/coaching/player/{player_id}`**: Optional `role`, `venue_id`, universal filters -> data-driven technical skill recommendations mapped to drills (`GET /api/v1/coaching/drills`).
- **`GET /api/v1/formats`**, **`/api/v1/genders`**, **`/api/v1/competitions`**, **`/api/v1/seasons`**, **`GET /api/v1/venues`**: Dynamic filter dropdown sources.

---

## 4. Universal Dataset Coverage Verification (`data/universal/`)

All counts below were verified directly against `CricIntel-AI/data/universal/` Parquet tables.

### 4.1 Match Coverage by Format × Gender (23,241 Matches)

| Canonical Format | `male` Matches | `female` Matches | Total Matches | Competition Tiers Represented |
|---|---|---|---|---|
| **T20** | 6,942 | 1,245 | 8,187 | Franchise (`major_franchise`) & Domestic leagues |
| **T20I** | 3,889 | 2,280 | 6,169 | International |
| **ODI** | 2,617 | 620 | 3,237 | International |
| **First-Class** | 2,242 | 0 | 2,242 | Domestic (zero female First-Class matches in dataset) |
| **List-A** | 1,737 | 357 | 2,094 | Domestic |
| **Test** | 899 | 24 | 923 | International (women's Tests are small-sample: 24 matches) |
| **Hundred** | 201 | 188 | 389 | Major Franchise (`balls_per_over = 5`) |
| **Total** | **18,527** | **4,714** | **23,241** | `international`: 10,852 · `domestic`: 7,350 · `major_franchise`: 5,039 |

- **Competitions:** **1,125** unique competitions across international bilaterals, ICC World Cups, IPL, WPL, BBL, WBBL, PSL, CPL, BPL, SA20, ILT20, MLC, The Hundred (Men's & Women's), and regional domestic tournaments.
- **Venues & Seasons:** **543** unique venues used in `matches.parquet` (**591** rows in `venues.parquet`), spanning **51** distinct seasons (`2001/02` to `2026/27`) and dates from `2001-12-19` to `2026-11-03`.
- **Innings Context (`innings.parquet`):** **51,428** innings total, including **18,547** innings with non-null `target_runs` (recorded run chases), **1,744** declared innings (`is_declared=True`), and **228** super-over innings (`is_super_over=True`).

### 4.2 Player Registry & Identity Coverage

- **`players.parquet`:** **18,698** player rows (`key_cricinfo`: 18,653; `key_bcci`: 1,321; `key_cricbuzz`: 50; `is_ipl_player`: 964; `has_international_matches`: 10,525).
- **`player_aliases.parquet`:** **22,920** alias rows (`player_id`, `alias_name`, `source`).
- **Gender Flag Breakdown & Caveats:**
  - `has_male_matches=True`: **11,530** players
  - `has_female_matches=True`: **4,517** players
  - **Registry-only players (neither male nor female flag = 3,380 players):** Sample verification confirms players such as historical pre-ball-by-ball figures or non-playing Cricsheet `people.csv` entries have **0 delivery rows** (`bat_hits=0, bowl_hits=0` in tested sample). Searching `/api/v1/players` surfaces these rows with `batting=null, bowling=null`.
  - **Dual-flagged players (both `has_male_matches` & `has_female_matches` = 729 players):** Requires explicit `gender` selection or clear disambiguation in the UI rather than silent merging across men's and women's cricket.
- **Missing Biographical/Physical Metadata:** `players.parquet` does **not** contain `batting_style` (LHB/RHB), `bowling_style` (pace/spin, off-break/leg-break/left-arm orthodox), `playing_role`, `country`/nationality, `date_of_birth`, or verified `image_url`.

### 4.3 Delivery-Level Schema Coverage (`deliveries/`, 11,739,488 Rows, 36 Columns)

Verified available delivery columns:
- **Match/Over Location:** `delivery_id`, `match_id`, `innings_id`, `innings_number`, `over_number`, `ball_in_over`, `delivery_seq`, `actual_delivery`, `phase`, `is_super_over`
- **Participants:** `batter_id`, `raw_batter_name`, `bowler_id`, `raw_bowler_name`, `non_striker_id`, `raw_non_striker_name`, `player_out_id`, `raw_player_out_name`
- **Scoring & Extras:** `runs_batter`, `runs_extras`, `runs_total`, `extras_wides`, `extras_noballs`, `extras_byes`, `extras_legbyes`, `extras_penalty`, `is_legal_delivery`
- **Wickets & Events:** `is_wicket`, `wicket_count`, `wicket_kind`, `fielder_names`, `additional_wickets_json`, `has_review`, `has_replacement`

**Observed Delivery Values & Caveats:**
- **Phases Present:**
  - `T20`: `middle` (1,460,327), `powerplay` (1,067,949), `death` (681,455), `shortened_post_powerplay` (147,298), `super_over` (1,152)
  - `ODI_LA`: `middle` (1,629,771), `powerplay` (642,431), `death` (374,883), `shortened_post_powerplay` (143,992), `super_over` (112)
  - `Test_FC`: `middle_overs` (3,204,000), `new_ball` (1,355,997), `late_innings` (1,030,121)
- **Wicket Kinds (`T20 male` sample check):** `caught`, `bowled`, `run out`, `lbw`, `caught and bowled`, `stumped`, `retired hurt`, `hit wicket`, `retired out`, `obstructing the field`, `retired not out`, `hit the ball twice`, `handled the ball`.
- **Fielding Caveat:** `fielder_names` exists (e.g., 95,617 populated dismissal rows in `T20 male`), **but as free-text names rather than canonical `fielder_id` foreign keys**, and non-dismissal fielding events (drops, misfields, catches missed, runs saved) do not exist in Cricsheet data.
- **The Hundred Overs:** `ball_in_over` spans `1..8` when wides/no-balls occur inside a 5-legal-ball set; `balls_per_over = 5` is stored on `matches.parquet`.

---

## 5. Cricket DNA Feature Feasibility Matrix

Each requested Cricket DNA capability is classified into **Directly Measurable Statistics**, **Derived Metrics**, **Model-Based / Heuristic Estimates**, and **Unavailable / Unsupported Fields**.

| # | DNA Module | Directly Measurable Stats (Available Now) | Derived Metrics (Computable from Existing Parquet) | Model-Based / Heuristic Estimates | Unavailable / Unsupported (Do Not Fabricate) |
|---|---|---|---|---|---|
| **1** | **Batting DNA** | Runs, balls faced (excl. wides), 4s, 6s, dots, `0/1/2/3/4/5/6/7` scoring distribution, dismissals (by `wicket_kind`), not-outs, 50s/100s, highest score, phase runs/SR/dots (`powerplay`, `middle`, `death`, `new_ball`, `middle_overs`, `late_innings`) | **Non-boundary strike rotation %** (1s/2s/3s % of non-dot legal balls), boundary %, dot %, dismissals per innings by type (`bowled`/`lbw`/`caught`/`run out`), **innings progression curve** (SR by balls faced `1-10`, `11-20`, `21-35`, `36+`), **batting consistency** (IQR, MAD, coefficient of variation, % of innings ≥20 or ≥30 runs), **inferred entry order / role** from delivery appearance rank in innings | **Heuristic Scoring Profile** (e.g., Aggressor vs Anchor vs Rotator derived from SR/dot%/boundary% percentiles within format & era) | **Spatial scoring zones / wagon wheels** (no shot coordinates, angles, or boundary distance), **pitch map / shot type** (sweep, pull, cover drive), **strike rate vs pace vs spin** (no bowler style in `players.parquet`), **handedness splits (LHB/RHB)** |
| **2** | **Bowling DNA** | Innings bowled, legal balls, overs, runs conceded (`runs_batter + wides + noballs`), wickets (credited `wicket_kind`s), maidens, 5WI, wides, no-balls, dots, phase stats (`powerplay`/`middle`/`death` or `new_ball`/`middle_overs`/`late_innings`) | **Bowling consistency** (economy std dev / IQR across spells, % sub-6 / sub-7 economy spells), **wicket-taking mode shares** (`% bowled+lbw`, `% caught`, `% stumped`), **conceded boundary %**, **multi-wicket innings %** (2W+/3W+), **match innings-number split** (1st vs 2nd vs 3rd/4th innings in Test/FC) | **Heuristic Bowling Role** (e.g., Powerplay Strike vs Middle-Over Controller vs Death Specialist derived from phase ball share & phase economy/SR percentiles) | **Release speeds**, **pitch length/line**, **swing/seam/spin degrees**, **bowler arm/variation metadata** (fast/medium/off-spin/leg-spin not present in `players.parquet`), **chances created / dropped catches** |
| **3** | **Format DNA** | Per-format splits across `Test`, `First-Class`, `ODI`, `List-A`, `T20I`, `T20`, `Hundred` + `male`/`female` separation | Format-specific low-sample warnings (using `FORMAT_SAMPLE_THRESHOLDS` for `T20`, `ODI_LA`, `Test_FC`), **multi-format versatility index** | Normalized cross-format percentile radar (requires minimum sample gate to avoid misleading comparisons) | Women's First-Class (`0` matches in dataset); large-sample Women's Test baselines (`24` matches total — must carry explicit low-sample warning) |
| **4** | **Venue DNA** | Venue name, city, match count, player batting & bowling metrics per `venue_id` (via `load_deliveries(..., venue_id=...)`) | **Top venues & struggling venues** (sortable by runs/wickets/avg/SR/econ with sample guard), **home vs away country inference** (partial — international team name vs venue country, incomplete for franchise/domestic), **player vs venue baseline delta** (comparing player SR/economy at venue against `venues.parquet` average scoring rate) | Venue-suitability score using existing venue phase scoring baselines | **Pitch soil type / grass cover / weather / dew / boundary dimensions** (none exist in `venues.parquet`) |
| **5** | **Opposition DNA** | Player batting & bowling totals against each `bowling_team_id` / `batting_team_id`, plus existing **batter-vs-bowler H2H** (`/api/v1/matchups`) | **Performance by opposition tier** (`international` vs `major_franchise` vs `domestic`) & **opponent team leaderboard**, **head-to-headnemesis / bunnies** (filtered by min balls faced/bowled) | — | Splits by opposition bowling *style* (e.g., "vs Left-Arm Pace") unless curated external style metadata is added |
| **6** | **Pressure DNA** | Chasing (`innings.target_runs IS NOT NULL`) vs setting a target (`innings_number == 1` in white-ball), 3rd/4th innings in Test/FC, super overs (`is_super_over`), death overs (`phase == 'death'`), knockout/playoff `stage` (`Final`, `Semi Final`, `Qualifier`, etc.) | **Required run-rate (RRR) bucket splits** (e.g., chasing with RRR `<7`, `7–9`, `9–12`, `12+` computed from running team score & `target_runs`/`target_overs`), **collapse/rescue entry state** (runs & SR when team wickets lost `>= 3` at batter entry), **clutch bowling defense** (defending `<10` runs/over or final 2 overs), **knockout vs group stage delta** | **Pre-delivery Win Probability Added (WPA) / Leverage Index** using existing trained win-probability CatBoost/scikit-learn models (`src/analytics/` / `models/`) — strictly marked **`is_estimate = True`** | Crowd context, injury pressure, contractual pressure, DRS tactical intent beyond `has_review` |
| **7** | **Career Evolution** | Match dates (`2001-12-19` to `2026-11-03`) & 51 `season` values on `matches.parquet` | **Year-by-year and season-by-season** runs, average, SR, boundary %, wickets, economy, rolling 10/20-innings moving averages, peak-season callouts | Phase-shift / form-trend classification (ascending, peak plateau, declining trend over rolling window) | Fitness/injury layoff reasons, captaincy periods (captaincy flag not normalized on `matches.parquet`) |
| **8** | **Player Archetypes** | Directly observable multi-dimensional feature vector per `(player_id, format_group, gender)`: SR, boundary%, dot%, batting avg, balls/dismissal, bowling balls/match, economy, bowling SR, phase ball shares | **Unsupervised Clustering / Rule-Engine Archetype Labels** (e.g., *Powerplay Enforcer*, *Middle-Overs Anchor*, *Finisher*, *Batting All-Rounder*, *Strike Pacers/Controller* inferred by ball distribution across phases) — strictly derived, not true biological/technical style | K-Means / GMM / percentile-tier archetype assignment (`is_estimate = True` with transparent feature weights & sample thresholds) | Physical technical labels like *Right-Arm Leg-Spin* or *Left-Handed Aggressive Opener* unless verified external bio metadata is imported cleanly |
| **9** | **Player Comparison** | Side-by-side raw Career, Format, Phase, Venue, and Opposition tables for any 2–4 players | **Same-format & same-gender peer percentile ranks** (normalized within `format_group × gender`), **Cosine / Euclidean Similarity Search** ("Most Comparable Players" within minimum-qualification pool) | Model-based similarity index (`0–100% match`) with explicit feature distances (`SR`, `boundary%`, `dot%`, `phase shares`, `economy`) | Direct comparison of players with mismatched formats/genders without explicit warning (`Test` vs `T20` or `male` vs `female` normalization distortion) |

---

## 6. Technical Limitations & Hardware Constraints

### 6.1 Critical Backend Limitations Identified

1. **Multi-Scan Latency on 8 GB RAM / Intel i3-1215U (`src/api/routers/players.py`):**
   - When `GET /api/v1/players/{player_id}` is invoked without `canonical_format`, `_build_format_breakdown()` iterates over 7 candidate formats and invokes `compute_batting_stats()` + `compute_bowling_stats()` **separately for each format** — up to **14 independent Parquet filter scans** per profile page load.
   - Expanding Cricket DNA to also fetch Career Evolution, Venue Splits, Opposition Splits, Innings Progression, and Pressure DNA using the same pattern would cause severe latency (>3–5 s per click) and memory pressure.
2. **Five-Ball Overs Edge Case (`src/analytics/bowling.py`):**
   - `bowling.py` sets `bpo = 5 if canonical_format == "Hundred" else 6`.
   - If a user queries a Hundred competition (e.g., `competition="The Hundred Men's Competition"`) or `format_group="T20"` **without** setting `canonical_format="Hundred"`, overs and economy denominators default to `6` balls/over instead of `5` (or combine 5-ball Hundred overs with 6-ball T20 overs using a 6-ball divisor).
3. **`GET /api/v1/players/{player_id}` Missing `venue_id` & Fielder Identity:**
   - `/batting` and `/bowling` accept `venue_id`, whereas the main `GET /api/v1/players/{player_id}` DNA summary endpoint omits `venue_id`.
   - Fielding contributions cannot be cleanly attributed to `player_id` because `deliveries.fielder_names` stores raw display strings without canonical player ID mapping, and non-wicket fielding metrics (drops/saves) do not exist in Cricsheet.
4. **Empty Biographical Metadata & Registry Noise:**
   - **3,380** of **18,698** players in `players.parquet` have neither `has_male_matches` nor `has_female_matches` and appear to have zero ball-by-ball participation (`bat_hits=0, bowl_hits=0` in tested sample). Typeahead/directory searches without an activity indicator can confuse users when clicking legacy registry records yields empty analytics.
   - **729** players carry both `has_male_matches=True` and `has_female_matches=True`.
   - Zero shot-location (`x, y`), ball-tracking, or handedness/style fields exist in `data/universal/`. Any "Scoring Zones" UI claiming pitch/wagon-wheel geometry would be fabricated and **must not** be built as spatial field maps; instead, represent **Run Scoring Distribution** (`0s / 1s / 2s / 3s / 4s / 6s`) + **Phase Scoring Profile**.
5. **Real-Time Live Score Separation:**
   - The `BigBallsProvider` live backend (`src/services/live_providers/bigballs_provider.py`) supplies live/recent match summaries and scorecards on the free plan (no deliveries endpoint). Historical ball-by-ball Cricket DNA analytics strictly reflect the validated `data/universal/` Cricsheet archive (through `2026-11-03`), and UI provenance badges must state this clearly.

### 6.2 Frontend Limitations Identified

1. `frontend/src/pages/PlayerIntelligencePage.tsx` does not exist; `/player-intelligence` renders `ModulePlaceholderPage`.
2. `frontend/src/types/api.ts` and `frontend/src/api/` have no TypeScript types or fetch wrappers for any player DNA, matchup, explainer, or coaching routes.
3. Topbar search already navigates to `/player-intelligence?player=<player_id>`, so any new module must honor the `?player=` query parameter alongside `/player-intelligence/:playerId` routing.
4. `VERIFIED_PLAYER_PHOTOS` in `frontend/src/utils/playerAssets.ts` is `{}` — the UI must continue showing clean deterministic monogram avatars (`PlayerAvatar`) unless verified player-to-image mappings are added later without external paid APIs.

---

## 7. Recommended Module Architecture

To stay responsive on **8 GB RAM / Intel i3-1215U** while keeping existing Phase 4 endpoints and Match Centre/Dashboard stable, adopt a **Single-Scan Player Aggregator + Lazy Tab Fetch** architecture.

### 7.1 Backend Architecture (`src/analytics/dna.py` + `src/services/dna_service.py` + `src/api/routers/players.py`)

```
[GET /api/v1/players/{player_id}/dna/*]
        │
        ▼
  PlayerDNAService (In-memory LRU cache keyed by player_id + filter hash, bounded size e.g. 64 entries)
        │
        ├─► Single PyArrow Delivery Scan (batter_id == pid OR non_striker_id == pid OR player_out_id == pid OR bowler_id == pid)
        │       joined ONCE to filtered matches.parquet + innings.parquet
        │
        ├─► Reuses existing core calculators: batting.py, bowling.py, matchups.py
        │
        └─► Modular DNA Builders (vectorized Pandas/NumPy on player-only DataFrame, typically 50–15,000 rows!):
              ├── Format DNA Builder (also fixes Hundred 5-ball per-match normalization using matches.balls_per_over)
              ├── Batting & Bowling DNA Builder (boundary/rotation splits, consistency IQR/MAD, innings pacing buckets, dismissal mix)
              ├── Venue & Opposition DNA Builder (aggregations by venue_id and opposing team_id + top H2H batters/bowlers)
              ├── Career Evolution Builder (season & calendar-year trend series + rolling form windows)
              ├── Pressure DNA Builder (chase RRR buckets, collapse-entry batting, clutch overs, knockout stage, optional model WPA flagged is_estimate=True)
              └── Archetype & Similarity Engine (precomputed/cached format×gender peer feature matrix for <5ms cosine similarity + percentile ranks)
```

**Why this fits 8 GB RAM / i3-1215U:**
- A single cricketer rarely exceeds ~15,000–25,000 career deliveries (~2–4 MB in Pandas). Once loaded in one partition-pruned PyArrow read, **all 9 DNA dimensions compute in <150 ms** without scanning 11.74M deliveries repeatedly.
- Precomputing a compact **Peer Archetype & Percentile Feature Table** (e.g., ~5,000 qualified player-format-gender rows as a small cached Parquet/DataFrame) avoids scanning all players on every "Find Similar Players" query.
- **Backward Compatibility:** Keep existing `GET /api/v1/players/{player_id}`, `/batting`, and `/bowling` response schemas untouched; expose richer DNA sections via clean additive endpoints:
  - `GET /api/v1/players/{player_id}/dna/overview` (Format DNA + Scoring/Bowling DNA + Consistency + Archetype + Provenance)
  - `GET /api/v1/players/{player_id}/dna/splits` (`dimension=venue|opposition|season|pressure|progression`)
  - `GET /api/v1/players/{player_id}/dna/similar` (Format×Gender peer percentiles + comparable players)
  - `GET /api/v1/players/compare` (`player_ids=...`, `canonical_format`, `gender`, shared filters)

### 7.2 Frontend Architecture (`frontend/src/pages/PlayerIntelligencePage.tsx` + `frontend/src/components/dna/*`)

Preserve the approved **black + midnight navy + electric-blue** design system (`Panel`, `Badge`, `PlayerAvatar`, existing `FilterContext` / local DNA filter bar) and lazy-load tab data so memory stays minimal:

- **Route Support:** `/player-intelligence` (Directory + Search + Featured/Compare launch) and `/player-intelligence/:playerId` (synced bidirectionally with `/player-intelligence?player=<id>` from Topbar search).
- **Focused Sub-Components (no giant monolith files):**
  1. `PlayerDirectoryView`: Search by name/alias, filters (Format, Gender, Competition Tier, International/Franchise/Domestic, Hide zero-match legacy records toggle), quick "Compare Players" selector.
  2. `PlayerHeroHeader`: `PlayerAvatar` (clean monogram when no verified photo), canonical name, aliases, active format pills, archetype badge (`Derived` / `Estimate` pill), data freshness & dataset span badge.
  3. `DnaSubNavTabs`: Overview & Format DNA · Batting & Bowling DNA · Venue & Opposition DNA · Pressure & Evolution · Compare & Archetypes · AI Explainer & Coaching (reuses existing `/explainer/player` & `/coaching/player/{id}`).
  4. `ScoringDistributionChart` & `CareerEvolutionChart` & `PhaseRadarOrBarChart` (Recharts, responsive, explicit `Measured` vs `Estimated` badges).
  5. `PlayerComparisonView`: Side-by-side 2-player (up to 3-player) comparison locked to comparable format & gender or clearly warned if mixed.

---

## 8. Prioritized Implementation Roadmap

| Phase | Scope | Key Deliverables | Complexity / Dependencies |
|---|---|---|---|
| **Phase D.1: Backend DNA Core & Performance Optimization** | **Completed (2026-12-12)** — Single-scan player loader (`src/analytics/player_dna.py`); per-match Hundred 5-ball normalization (`bowling.py`, `venues.py`, `teams.py`); registry-validated `venue_id` & `opponent_team_id` filters (`filters.py`, `players.py`); 6 new D.1 tests + 127 total passing backend tests | `src/analytics/player_dna.py`, `bowling.py`, `batting.py`, `data_loader.py`, `filters.py`, `players.py` | Complete · See `CRICKET_DNA_PHASE_D1_REPORT.md` |
| **Phase D.2: Batting DNA & Bowling DNA Analytics** | **Completed (2026-12-12)** — Structured `BattingDNAProfile` & `BowlingDNAProfile` (`src/analytics/dna_profiles.py`), `/api/v1/players/{id}/dna/batting` & `/dna/bowling`, scoring shot distributions, start-to-finish innings pacing, dispersion/consistency/streaks, extras/legal-ball/partial-spell rigor, Test/FC multi-innings splits, 5-ball Hundred normalization, incompatible format guard (`MIXED_INCOMPATIBLE_FORMATS`), and unsupported-metric disclosures | `src/analytics/dna_profiles.py`, `src/analytics/player_dna.py`, `src/api/routers/players.py`, `tests/test_phase_d2_dna_profiles.py` | Complete · See `CRICKET_DNA_PHASE_D2_REPORT.md` |
| **Phase D.3: Advanced Cricket Intelligence (Pressure, Opposition, Venue, Evolution, Archetypes & Similarity)** | **Completed (2026-12-12)** — Single-scan vectorized Pressure DNA (`dna/pressure`), canonical Opposition DNA (`dna/opposition`), canonical Venue DNA (`dna/venues`), chronological Career Evolution (`dna/evolution`), transparent heuristic Archetypes (`dna/archetypes`), and normalized Peer Similarity (`dna/similarity`) across all 7 formats & both genders | `src/analytics/dna_splits.py`, `src/analytics/dna_archetypes.py`, `src/analytics/player_dna.py`, `src/api/routers/players.py`, `tests/test_phase_d3_advanced_dna.py` | Complete · See `CRICKET_DNA_PHASE_D3_REPORT.md` |
| **Phase D.4: Frontend Cricket DNA Workspace (Directory, Profile & 7-Tab UI)** | **Completed & Verified (2026-12-12)** — Created `playerDnaApi.ts`, extended `types/api.ts`, built `PlayerIntelligencePage.tsx` (Topbar `?player=` + `:playerId`, Directory, Hero, Filter Bar, Overview, Batting DNA, Bowling DNA, Pressure, Opposition/Venues, Evolution, Archetypes & Similarity), activated `isReady: true` in `navigation.ts` | `PlayerIntelligencePage.tsx`, `playerDnaApi.ts`, `src/components/dna/*`, `tests` | Complete · See `CRICKET_DNA_PHASE_D4_REPORT.md` |
| **Phase D.5: Final Integration, Parquet Cross-Check & Full Regression** | **Completed & Verified (2026-12-12)** — Verified all 9 API endpoints, 12 universal format × gender cohorts, raw Parquet exact calculation parity, cold/warm latency + catalog optimization, live desktop (`1440×900`) & mobile (`390×844`) E2E checks, `17/17` Vitest, `140/140` Pytest | `CRICKET_DNA_PHASE_D5_REPORT.md`, `FEATURE_COVERAGE_MATRIX.md`, `DEVELOPMENT_ROADMAP.md` | Complete · See `CRICKET_DNA_PHASE_D5_REPORT.md` |

---

## 9. Required Testing Plan

### 9.1 Backend Unit & Integration Tests
1. **Single-Scan Parity Test:** Verify `dna.py` totals across batting, bowling, and format splits match existing `compute_batting_stats()` and `compute_bowling_stats()` **exactly** across `T20`, `ODI`, `Test`, `First-Class`, `List-A`, and `Hundred`.
2. **Hundred 5-Ball Overs Integrity:** Test a player with both `T20` (6-ball) and `Hundred` (5-ball) matches under mixed-format queries and isolated `canonical_format="Hundred"` queries to verify overs and economy rates never distort.
3. **Gender & Identity Disambiguation:** Verify `male`-only, `female`-only (e.g., Ellyse Perry / WPL / WBBL / Women's Test), dual-flagged (729 players), and zero-match registry players (3,380 players) return accurate empty/warning payloads without crashing or silently merging incompatible baselines.
4. **Edge-Case Cricket Rules:** Verify `retired hurt`/`retired not out` do not inflate dismissals, `super_over` is excluded by default and toggleable, Test declared innings (`is_declared`) & multi-innings bowling splits work, and chase RRR calculations handle shortened `target_overs` / DLS matches safely.
5. **Sample Guard & Estimate Provenance:** Verify low-sample gates (`is_low_sample=True`, `sample_warning`) trigger cleanly on sparse filters (e.g., Women's Tests) and all Archetype/WPA outputs emit `is_estimate=True` + disclaimers.
6. **Memory & Latency Budget Check:** Benchmark `GET /api/v1/players/{id}/dna/overview` cold and warm response times & peak RSS on long-career players (e.g., 500+ international/franchise matches) to stay comfortable within 8 GB RAM.

### 9.2 Frontend & End-to-End Verification
1. **TypeScript & Vite Build:** `npm run typecheck` and `npm run build` with zero errors.
2. **Vitest Component & API Client Tests:** Unit tests for metric/badge separation (`Measured` vs `Estimated`), empty/low-sample states, 5-ball Hundred label formatting, and `PlayerAvatar` fallback behavior.
3. **Browser E2E & Visual Verification (Desktop 1440×900 + Mobile):**
   - Topbar global search -> `/player-intelligence?player=<id>` navigation.
   - Multi-format switching (Men's Test vs T20 vs Women's ODI/Hundred).
   - Venue, Opposition, Career Evolution, Pressure/Chase tabs without console errors or duplicate API floods.
   - Side-by-side Player Comparison flow.
   - Regression check confirming Home Dashboard and Match Centre remain completely unaffected.

---

*End of Read-Only Audit Report.*
