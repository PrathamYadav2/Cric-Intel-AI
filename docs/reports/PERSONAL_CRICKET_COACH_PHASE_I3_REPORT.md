# CricIntel AI — Module 7: Personal Cricket Coach — Phase I.3 Completion Report

**Date:** 2026-12-18  
**Phase:** I.3 — Personal Coach API Integration, SQLite Extensions & Module 8 Bridge  
**Scope:** Backend FastAPI routes, additive SQLite migrations, and Module 8 Practice Tracker bridge (no frontend changes, no modifications to Modules 2–6).

---

## 1. Changed Files

- [sqlite_store.py](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/src/services/sqlite_store.py) — Added additive idempotent tables (`coaching_profiles`, `coaching_roadmaps`), optional nullable columns on `practice_entries` and `user_goals`, partial unique duplicate-prevention indexes, profile/roadmap CRUD with cascade rules, and atomic `commit_coach_goals_transaction`.
- [coaching.py](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/src/services/coaching.py) — Added Phase I.3 Pydantic request/response contracts, player registry validation (`_validate_universal_player_exists`), `save_coaching_profile_service`, `get_assessment_with_practice_bridge`, `create_or_persist_roadmap_service`, `list_saved_roadmaps_service`, `update_saved_roadmap_service`, and `commit_coaching_goals_service`.
- [coaching.py (router)](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/src/api/routers/coaching.py) — Preserved all 5 legacy endpoints and added Phase I.3 routes (`/assessment/{player_id}`, `/roadmap`, `/roadmaps` CRUD, `/profile` / `/profiles` CRUD, and `/goals/commit`), plus expanded optional drill filtering on `/drills` (`fielding`, `wicketkeeping`, `pressure`, `role`, `difficulty`).
- [test_phase_i3_coach_api_sqlite.py](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/tests/test_phase_i3_coach_api_sqlite.py) — Dedicated integration, SQLite migration, cascade, deduplication, rollback, universal format, and Module 8 bridge tests.
- [FEATURE_COVERAGE_MATRIX.md](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/docs/reports/FEATURE_COVERAGE_MATRIX.md) & [DEVELOPMENT_ROADMAP.md](file:///c:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/docs/development/DEVELOPMENT_ROADMAP.md) — Updated Module 7 status through Phase I.3.

---

## 2. Additive SQLite Schema & Migrations (`src/services/sqlite_store.py`)

Applied safely inside `init_db(db_path)` using `CREATE TABLE IF NOT EXISTS` and `_ensure_column(...)`:
1. **`coaching_profiles` (New Table):**
   - Columns: `id`, `profile_name`, `linked_player_id`, `preferred_format`, `gender`, `self_reported_role`, `batting_hand`, `bowling_style`, `weekly_practice_hours` (`0..60`), `constraints_notes`, `profile_fingerprint UNIQUE`, `created_at`, `updated_at`.
   - Index: `idx_coaching_profiles_player` on `(linked_player_id)`.
2. **`coaching_roadmaps` (New Table):**
   - Columns: `id`, `profile_id` (`REFERENCES coaching_profiles(id) ON DELETE CASCADE`), `linked_player_id`, `title`, `scope`, `canonical_format`, `format_group`, `gender`, `focus_role`, `roadmap_fingerprint`, `roadmap_data`, `status` (`active|completed|archived`), `created_at`, `updated_at`.
   - Indexes: `idx_coaching_roadmaps_player`, `idx_coaching_roadmaps_profile`, `idx_coaching_roadmaps_status`, plus partial unique `idx_coaching_roadmaps_active_fp` (`WHERE status = 'active'`) preventing duplicate active roadmaps.
3. **Additive Nullable Columns on Module 8 Tables:**
   - `practice_entries`: `drill_id TEXT`, `goal_id INTEGER REFERENCES user_goals(id) ON DELETE SET NULL`.
   - `user_goals`: `linked_player_id TEXT`, `baseline_value REAL`, `horizon TEXT`, `roadmap_id INTEGER REFERENCES coaching_roadmaps(id) ON DELETE SET NULL`, `source_goal_key TEXT`.
   - Partial unique index `idx_user_goals_active_coach_key` on `user_goals(linked_player_id, source_goal_key) WHERE status = 'active' AND source_goal_key IS NOT NULL` prevents duplicate active coach goal commits.

### Existing Database Preservation
- Production `data/app.db` (`503,808` bytes) was never mutated by test runs (`test_*` uses isolated `tmp_path` overrides) and retains its pre-existing tables (`practice_sessions`, `practice_entries`, `user_goals`, `tactical_plans`, `model_runs` `15` rows, `live_matches` `204` rows, `live_scorecards`, `external_entity_mappings`, `provider_sync_state` `8` rows).
- Dedicated migration test verified both a pre-I.3 legacy database and an isolated copy of `data/app.db` preserve all pre-existing user, live-match, and model-registry rows after repeated `init_db()` runs.

---

## 3. Coaching API Coverage & Module 8 Integration (`/api/v1/coaching`)

### Preserved Endpoints
- `GET /api/v1/coaching/drills` (backward compatible; added `fielding`, `wicketkeeping`, `pressure`, `role`, `difficulty` filters while preserving `skill_category=medical -> 422`)
- `GET /api/v1/coaching/progress` (`PracticeProgressSummary` consumed by Home Dashboard `RecentInsightsCard`)
- `GET /api/v1/coaching/player/{player_id}`, `/player/{player_id}/batting`, `/player/{player_id}/bowling` (`PlayerCoachingPlan` powered by single-scan `PlayerDNAContext`)

### New Phase I.3 Endpoints
- `GET /api/v1/coaching/assessment/{player_id}` — Universal single-scan assessment + `linked_profile` + `practice_reassessment` (`total_sessions`, `sessions_in_cohort_format`, `active_player_goals_count`, `recommended_reassessment_due`).
- `POST /api/v1/coaching/roadmap` — Generates `DevelopmentRoadmap` and optionally persists cleanly into `coaching_roadmaps` with fingerprint deduplication (`duplicate_prevented`).
- `GET /api/v1/coaching/roadmaps`, `PATCH /api/v1/coaching/roadmaps/{roadmap_id}`, `DELETE /api/v1/coaching/roadmaps/{roadmap_id}` — Filtered listing, milestone/status updates, and deletion.
- `POST /api/v1/coaching/profile`, `GET /api/v1/coaching/profiles`, `GET /api/v1/coaching/profile/{profile_id}`, `DELETE /api/v1/coaching/profile/{profile_id}` — Validated manual profile CRUD (`linked_player_id` checked against player registry; profile delete cascades to owned `coaching_roadmaps`).
- `POST /api/v1/coaching/goals/commit` — Atomically commits validated goals into Module 8 `user_goals` with duplicate protection and optional starter `practice_sessions`/`practice_entries` linked via `drill_id` & `goal_id`. Committed goals remain `'active'` (drill recommendations never auto-complete goals); `insufficient_data` cohorts return `400 INSUFFICIENT_COACHING_DATA`.

---

## 4. Test Results

Ran `python -m pytest tests/test_phase_i3_coach_api_sqlite.py tests/test_phase_i2_personal_coach.py tests/test_api_coaching.py tests/test_api_practice.py tests/test_api_cross_module.py tests/test_api_universal.py -v --tb=short`:
- **Result:** **`30 passed`**, `0 failed`, `0 skipped` in `194.78s` (`0:03:14`).
- Covered: legacy/production SQLite migration idempotency and row preservation, profile CRUD + validation (`404` bad player) + cascade delete, Women's Hundred `5`-ball overs & Men's Test `/assessment`, format-group isolation (`400 MIXED_INCOMPATIBLE_FORMATS`), roadmap persistence & deduplication, milestone `PATCH` updates, atomic `/goals/commit` into `user_goals` + starter `practice_entries`, duplicate goal skip logic, `insufficient_data` commit block (`400`), SQLite FK rollback integrity, and all existing Coaching, Practice, Cross-Module, and Universal API suites.
