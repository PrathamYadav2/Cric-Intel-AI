# CricIntel AI — Module 7: Personal Cricket Coach
## Technical Architecture & Phased Blueprint (Phases I.2–I.5)

**Date:** 2026-12-18  
**Target Hardware:** Windows 11, Intel i3-1215U, 8 GB RAM (CPU-only, zero paid APIs/LLMs/scraping)  
**Design Principle:** Reuse validated single-scan caches in **Modules 2–6** (`PlayerDNAContext`, `dna_profiles`, `dna_splits`, `dna_archetypes`, `exploitation`, `matchup_rules`, `explainer`) and connect cleanly with **Module 8 (Practice & Progress Tracker)** SQLite workflows (`user_goals`, `practice_sessions`, `practice_entries`) without disturbing existing API or Home Dashboard contracts.

---

## 1. Epistemic Layering & Data Integrity Contract

Every Personal Coach response and UI card enforces a strict four-way visual & schema boundary:

| Classification Tag | Meaning | Examples | Allowed in Metrics? |
|---|---|---|---|
| `measured_performance` | Directly observed Parquet counts & rates | Runs, balls, SR, average, boundary %, dot %, overs, wickets, extras, unambiguous catches/stumpings | Yes (with sample count & low-sample gates) |
| `statistical_inference` | Computed cohort Z-scores, heuristic roles & trend deltas | Format/gender Z-score vs cohort, `is_heuristic: true` role label (`batter`/`bowler`/`all_rounder`/`wicketkeeper_batter`), pressure split delta | Yes (labelled estimate/heuristic + confidence score) |
| `training_recommendation` | Curated skill drills & actionable focus plans | Phase/weakness-matched technical drills (`bat_strike_rotation`, `wk_standing_up_stumpings`, `field_catching_reaction`) | Yes (mapped cleanly to measured gaps; tagged non-medical, non-biomechanical) |
| `manual_player_input` | User-entered training traits in SQLite | Self-reported handedness, pace/spin style, primary role, weekly sessions target, training focus notes, linked reference Cricsheet player | Yes (strictly user-authored; never inferred from Cricsheet) |

---

## 2. Backend Service & Analytics Architecture

### 2.1 New Analytics Assessment Core (`src/analytics/coaching_assessment.py`)
Pure CPU-friendly, single-scan assessment module reusing Modules 2–4:
1. **Format & Gender Cohort Isolation:** Resolves `(scope, canonical_format, format_group, gender, competition, season, venue_id)` identically to Module 2 (`PlayerDNAContext`), rejecting cross-gender or cross-format-group mixing cleanly (`COHORT_ISOLATION_VIOLATION` / `MIXED_GENDERS`), while allowing explicit `canonical_format` or `format_group` views across Test, First-Class, ODI, List-A, T20I, T20, and 5-ball Hundred.
2. **Evidence-Backed Role Inference (`infer_player_coaching_role`):**
   - Supported roles: `batter`, `bowler`, `all_rounder`, `wicketkeeper_batter`, `insufficient_data` (plus explicit `user_override_role` when provided from manual profile!).
   - Deterministic rule transparency:
     - Batting & bowling thresholds scale per `format_group` (`innings_batted`, `balls_faced`, `legal_balls_bowled`, innings ratio).
     - **Wicketkeeper Detection (Conservative & Verifiable):** Uses pre-filtered unambiguous alias lookup (`player_aliases` where `alias -> unique player_id` in same gender) over `wicket_kind == "stumped"` (`stumpings_count >= 2` or verified WK catches) + `stumped_deliveries` check. If player aliases are ambiguous (`426` shared aliases in dataset), reports `fielding_data_status: "ambiguous_alias"` instead of guessing!
     - Never claims specialist pace vs. spin, opening vs. middle order beyond `dna_archetypes.py` batting-phase heuristic, or handedness without manual input.
3. **Personal Assessment Engine (`build_personal_player_assessment`):**
   - **Strengths & Weaknesses Matrix:** Evaluates Batting DNA (`scoring_profile`, phase progression, consistency, Pressure DNA chasing/defending), Bowling DNA (`bowling_profile`, extras discipline, phase economy/wickets, consistency), and Unambiguous Fielding/WK participation (`catches`, `stumpings`, `run_outs` where resolvable — explicitly disclosing `dropped_catches_unavailable`).
   - Computes format- and gender-specific cohort comparisons using normalized peer distributions (`dna_archetypes` cohort baselines + `metrics_config` thresholds) so Women's T20 / Men's Test / 5-ball Hundred are benchmarked against their own cohort rather than IPL constants!
   - Integrates top **Module 4** matchup vulnerabilities (e.g., high dismissal-rate opponents when sufficient sample exists) and **Module 2** Venue/Opposition variance (`dna_splits`).

### 2.2 Upgraded Coaching & Roadmap Service (`src/services/coaching.py`)
Preserve all existing models (`CuratedDrill`, `CoachingRecommendation`, `PlayerCoachingPlan`, `PracticeProgressSummary`) and behavior for existing tests (`test_api_coaching.py`) and Home Dashboard `RecentInsightsCard`, while adding:
1. **Expanded Curated Drill Catalog (`CURATED_DRILLS`, `20+` non-medical skill drills):**
   - Adds `fielding` drills (reaction slip/infield catching, direct-hit throwing accuracy), `wicketkeeping` drills (standing-up footwork, glove-to-stumps stumping timing), and `pressure_scenario` drills alongside existing format-aware `batting` and `bowling` drills (`Test_FC`, `ODI_LA`, `T20`, `Hundred` 5-ball variants).
2. **Measurable Goal Generator (`generate_coach_goals`):**
   - Converts top measured weaknesses into structured short-term (2–4 weeks) and long-term (season/quarter) targets (`title`, `goal_category`, `baseline_value`, `target_value`, `unit`, `rationale`, `suggested_duration_days`).
   - Explicitly prevents fabricating baselines: every goal stores `baseline_metric_key`, `baseline_value`, and `target_value`.
3. **Player Development Roadmap Builder (`build_development_roadmap`):**
   - Ranks **Skill Priorities** (`P1` high impact, `P2` secondary, `P3` maintenance), **Recommended Drill Sequence**, **Measurable Milestones**, **Periodic Reassessment Cadence** (linked to `practice_sessions` + next benchmark review date), and **Module 8 Readiness** (matches completed SQLite logs against target drill categories).

---

## 3. SQLite Persistence Extensions & Module 8 Contract (`src/services/sqlite_store.py`)

Additive, idempotent migrations (`CREATE TABLE IF NOT EXISTS` + column-presence checks before `ALTER TABLE`) preserving **100% of existing SQLite tables and user rows**:

1. **New Table `coaching_profiles` (Manual Player Self-Inputs + Linked Reference Player):**
   - `id`, `profile_name`, `linked_player_id` (optional Cricsheet ID), `preferred_format`, `gender`, `self_reported_role` (`batter`|`bowler`|`all_rounder`|`wicketkeeper_batter`|`null`), `batting_hand` (`right`|`left`|`null`), `bowling_style` (free text e.g. `right-arm leg-spin`|`left-arm pace`|`null`), `weekly_practice_hours`, `constraints_notes` (non-medical manual training preferences), `created_at`, `updated_at`.
2. **New Table `coaching_roadmaps` (Saved Development Roadmaps & Milestones):**
   - `id`, `profile_id` (FK optional -> `coaching_profiles.id`), `linked_player_id`, `canonical_format`, `gender`, `focus_role`, `roadmap_json` (priorities, milestones, reassessment schedule, baseline provenance), `status` (`active`|`completed`|`archived`), `created_at`, `updated_at`.
3. **Additive Optional Metadata Columns on Existing Module 8 Tables (Safe Backward Compatibility):**
   - `practice_entries`: additive nullable `drill_id TEXT` linking logged practice drills back to `CURATED_DRILLS` (preserving all existing `/practice/sessions` & `/practice/entries` API payloads unchanged when omitted).
   - `user_goals`: additive nullable `linked_player_id TEXT`, `baseline_value REAL`, `horizon TEXT CHECK (horizon IN ('short_term','long_term') OR horizon IS NULL)` so Coach-generated goals commit cleanly into **Module 8** `/api/v1/practice/goals` with zero duplication of goal CRUD tables!

### 3.1 Explicit Module 7 ↔ Module 8 Integration Contract
- **Coach → Practice Tracker (Write-Through):**
  - `POST /api/v1/coaching/goals/commit` validates a generated recommendation goal and calls `sqlite_store.create_goal(...)` directly into `user_goals`, returning the standard Module 8 `GoalOut` row!
  - Users can click **"Log Drill Session"** in Personal Coach, pre-filling a Module 8 `POST /api/v1/practice/sessions` payload (`skill_category`, `drill_name`, `drill_id`, `target`, `unit`, `match_format`)!
- **Practice Tracker → Coach (Read-Back):**
  - Coach Roadmap & Reassessment reads `build_practice_progress(db_path)` + session/entry completion by `skill_category` and `match_format`, highlighting completed drills, active goal progress %, and recommending reassessment after target sessions/days complete.

---

## 4. FastAPI Endpoint Contracts (`src/api/routers/coaching.py`)

### 4.1 Preserved Backward-Compatible Routes
- `GET /api/v1/coaching/drills` — Keeps `skill_category`, `phase`, `format_focus` query parameters (`Literal["batting", "bowling"]` preserved or optionally expanded safely alongside `fielding`/`wicketkeeping`/`pressure` if non-breaking — tests check `skill_category=medical -> 422`).
- `GET /api/v1/coaching/progress` — Preserves `PracticeProgressSummary` schema consumed by Home Dashboard `RecentInsightsCard`.
- `GET /api/v1/coaching/player/{player_id}`, `/batting`, `/bowling` — Preserves `PlayerCoachingPlan` schema verified by `test_api_coaching.py` while switching internals to single-scan `PlayerDNAContext` caching!

### 4.2 New Phase I.3 Endpoints
1. `GET /api/v1/coaching/assessment/{player_id}` — Returns `PersonalAssessmentResponse` (observed Batting/Bowling/unambiguous Fielding/WK metrics, heuristic role + confidence, cohort strengths/weaknesses, pressure/venue/matchup context from Modules 2–4, `manual_inputs_needed`, `unsupported_telemetry`).
2. `POST /api/v1/coaching/roadmap` — Generates (and optionally persists to `coaching_roadmaps`) structured `DevelopmentRoadmapResponse` (skill priorities, format-aware drill plan, short/long-term goal targets with real baselines, reassessment milestones, Module 8 progress sync).
3. `GET /api/v1/coaching/roadmaps` & `PATCH /api/v1/coaching/roadmaps/{roadmap_id}` — List and update saved milestone status / reassessment check-ins.
4. `GET / PUT /api/v1/coaching/profile` — Read/update manual player profile (`coaching_profiles` in SQLite: handedness, bowling style, self-role, linked reference player, weekly hours).
5. `POST /api/v1/coaching/goals/commit` — Commits one or more Coach-suggested measurable goals straight into SQLite `user_goals` (Module 8 store).

---

## 5. Frontend Architecture (`/personal-coach`)

Replace `ModulePlaceholderPage` for `/personal-coach` ONLY (Home Dashboard & `QuickToolsCard` remain locked and untouched; mark `id: 'personal-coach'` `isReady: true` in `navigation.ts`):
- **API Client (`frontend/src/api/coachingApi.ts`):** Bounded 32-entry LRU cache for `/assessment/{id}`, `/drills`, `/progress`, `/player/{id}`, plus CRUD mutations for `/profile`, `/roadmaps`, and `/goals/commit` + Module 8 session logging (`POST /practice/sessions`).
- **Page & Modular Components (`frontend/src/pages/PersonalCoachPage.tsx`, `frontend/src/components/coaching/`):**
  1. `CoachProfileAndSelectorBar.tsx` — Search any Cricsheet player + select universal filters (`Format`, `Gender`, `Competition`, `Season`) OR edit manual self-profile drawer (`Right/Left Hand`, `Bowling Style`, `Self Role`, `Weekly Hours`).
  2. `PlayerAssessmentPanel.tsx` — Format-aware Strengths & Weaknesses radar/bars, batting/bowling/unambiguous fielding cards, heuristic role indicator vs manual role override, and explicit `Unsupported Telemetry` banner.
  3. `SkillDevelopmentAndDrillsPanel.tsx` — Phase-wise improvement targets paired with curated drills, measurable benchmarks, and **"Log Drill in Practice Tracker"** modal/quick-post to Module 8!
  4. `GoalSettingAndRoadmapPanel.tsx` — Short-term & long-term goal cards (real baseline → target metric → live SQLite Module 8 % bar) with one-click **"Save to My Goals"**, milestone checklist, and periodic reassessment countdown.
- Matches CricIntel AI's dark obsidian/navy + electric-blue design tokens (`cric-card`, `cric-panel`, `cric-pill`, `tabular-nums-mono`) and passes `1440×900` desktop & `390×844` mobile zero-overflow checks.

---

## 6. Performance, Memory & Phased Implementation Roadmap (Phases I.2–I.5)

- **CPU & RAM Guardrails:** Reuse `load_player_dna_context` (`PlayerDNAContext` single-scan cache) + bounded `@lru_cache(maxsize=16..32)` for fielding/stumping ambiguity resolution (`player_aliases` uniqueness built once per scope) keeping peak working RAM cleanly below `100 MB`.
- **Execution Phases:**

| Phase | Scope | Key Exit Criteria |
|---|---|---|
| **I.1 (Current)** | Read-only Audit & Architecture | Approved `PERSONAL_CRICKET_COACH_AUDIT.md`, `PERSONAL_CRICKET_COACH_ARCHITECTURE.md`, and updated matrix/roadmap |
| **I.2** | Core Coaching Assessment Engine & Drill/Goal Logic | `src/analytics/coaching_assessment.py`, single-scan refactor of `coaching.py`, unambiguous fielding/WK rules, cohort-aware strengths/weaknesses, Unit & raw Parquet parity tests (`100%` pass) |
| **I.3** | API Integration, SQLite Extensions & Module 8 Bridge | Additive SQLite migrations (`coaching_profiles`, `coaching_roadmaps`, safe `practice_entries`/`user_goals` cols), new `/coaching/*` endpoints, full API + SQLite + backward-compatibility regression tests |
| **I.4** | `/personal-coach` React Frontend | `coachingApi.ts`, `PersonalCoachPage.tsx`, all 6 capabilities + Module 8 goal/session commit flows, Vitest + Vite build + live `1440×900` & `390×844` browser validation |
| **I.5** | Final Module 7 Integration & Production Validation | End-to-end Module 7 + Module 8 round-trip audit, universal Men's/Women's 7-format parity verification, full backend + frontend suites, and sign-off report |
