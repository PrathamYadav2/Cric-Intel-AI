# CricIntel AI — Project Pause & Resume Continuity Guide

**Pause Timestamp (Local):** 2026-12-03 22:38 IST  
**Pause Type:** Controlled Temporary Pause (NOT cancellation or final completion)  
**Last Completed Step:** Phase 5, Step 5.2 (Causal Feature Pipeline & Chronological Split Builder)  
**Next Planned Task on Resume:** **Universal Data Pipeline Expansion** (Multi-format cricket ingestion using existing downloaded men's & women's datasets)

---

## 1. Current Project Status

Development on **CricIntel AI** has been safely paused at a clean, verified checkpoint:
- Zero active background tasks, servers, training jobs, ingestion scripts, or migrations are running.
- All completed **Phase 1–4** code, **Phase 5 Steps 5.1–5.2** ML infrastructure, canonical IPL Parquet tables (`data/processed/`), local SQLite database (`data/app.db`), downloaded source archives (`../`), virtual environment (`.venv`), and project reports remain completely intact and unmodified.
- Full test suite status at pause time: **`82 passed, 1 warning in 43.19s`** (`0` failed, `0` skipped via `.\.venv\Scripts\python.exe -m pytest -v`).

---

## 2. Completed Phases & Verified Achievements

| Phase / Step | Status | Verified Deliverables |
|---|---|---|
| **Phase 0** — Architecture Approval | Completed | Project scope, 9 core modules (`docs/modules/MODULE_SPECIFICATIONS.md`), architectural docs, decision log (`PROJECT_DECISIONS.md`). |
| **Phase 1** — Foundation & Dataset Validation | Completed | Machine & disk audit, CRC/licence/overlap verification across local datasets (`docs/data/DATASET_INVENTORY.md`, `data/reports/phase1_dataset_validation_report.md`). |
| **Phase 2** — IPL Data Engineering | Completed | Repeatable Cricsheet IPL ingestion pipeline (`src/ingestion/`, `src/validation/`, `src/config/`) producing 8 canonical Parquet tables + `data/reports/ingestion_manifest.json` (`pipeline_version: 0.2.0-phase2`), `12` tests passing. |
| **Phase 3** — IPL Analytics Engine | Completed | Column-pruned batting, bowling, matchup, team, and venue metrics with explicit Super Over, D/L, shortened-match, and sample-size guards (`src/analytics/`), `6` tests passing. |
| **Phase 4** — FastAPI Backend & Core Services | Completed | Versioned `/api/v1` REST API (`47` OpenAPI 3.1.0 endpoints across `8` routers), Match Scorecard service, Decision Explainer, Personal Coaching rules, SQLite `data/app.db` Practice Tracker + Tactical Strategy Lab (`4` tables, `7` indexes, `0` leftover rows), CORS & error handlers, `55` API/integration tests passing (`docs/reports/PHASE_4_BACKEND_COMPLETION_REPORT.md`). |
| **Phase 5, Step 5.1** — Predictive Data Audit & Blueprint | Completed | Read-only audit of all 8 Parquet tables, Impact Player (`2023+`) regime shift analysis, split & What-If simulator architecture (`docs/reports/PHASE_5_PREDICTIVE_BLUEPRINT.md`). |
| **Phase 5, Step 5.2** — Splits & Causal Features | Completed | Match-grouped chronological splitter (`src/ml/splits.py`: `977` train / `70` val / `138` test clean IPL matches) and strictly causal `< match_date` feature builder (`src/ml/features.py`: `285,001` deliveries), `9` ML tests passing (`docs/reports/PHASE_5_STEP_5_2_REPORT.md`). |

---

## 3. Current Project Architecture

```text
c:\Users\pratham\Downloads\CRIC INTEL\        <-- Downloaded read-only source archives & CSVs
└── CricIntel-AI\                             <-- Project root
    ├── .venv\                                <-- Python 3.12.4 virtual environment
    ├── data\
    │   ├── app.db                            <-- SQLite DB (53,248 B; 4 tables, 7 indexes, 0 rows)
    │   ├── processed\                        <-- 8 canonical IPL Parquet tables (5.13 MB)
    │   └── reports\                          <-- ingestion_manifest.json, phase1/phase2 reports
    ├── docs\
    │   ├── architecture\                     <-- DATABASE_SCHEMA.md, DATA_PIPELINE.md, SYSTEM_ARCHITECTURE.md
    │   ├── data\                             <-- DATASET_INVENTORY.md
    │   ├── development\                      <-- PROJECT_DECISIONS.md, DEVELOPMENT_ROADMAP.md, API_SPECIFICATION.md, PROJECT_PAUSE_AND_RESUME.md
    │   ├── modules\                          <-- MODULE_SPECIFICATIONS.md
    │   └── reports\                          <-- PHASE_4_BACKEND_COMPLETION_REPORT.md, PHASE_5_PREDICTIVE_BLUEPRINT.md, PHASE_5_STEP_5_2_REPORT.md
    ├── src\
    │   ├── config\                           <-- paths.py, mappings.py
    │   ├── ingestion\                        <-- ipl_parser.py, parquet_writer.py, pipeline.py, registry_loader.py
    │   ├── validation\                       <-- schemas.py
    │   ├── analytics\                        <-- data_loader.py, metrics_config.py, batting.py, bowling.py, matchups.py, teams.py, venues.py
    │   ├── services\                         <-- scorecard.py, sqlite_store.py, explainer.py, coaching.py
    │   ├── api\                              <-- main.py, schemas.py, routers/{health,matches,players,analytics,practice,strategy_lab,explainer,coaching}.py
    │   └── ml\                               <-- splits.py, features.py (no models trained yet)
    └── tests\                                <-- 12 test modules (82 passing tests total)
```

- **Storage Pattern:** Analytical cricket data is stored in column-pruned Apache Parquet (`data/processed/`); user & strategy operational data lives in local SQLite (`data/app.db`).
- **API Pattern:** FastAPI (`/api/v1`) serving standardized `{data, meta, provenance}` success envelopes and `{error, code, message, details}` error envelopes.

---

## 4. Dataset Inventory & Known Coverage

### 4.1 Currently Ingested (`data/processed/`, IPL Only)
- **Source:** `../ipl_json.zip` (`4.97 MB`, `ODC-By`, `sha256` prefix `46ff2f5e4114`, `pipeline_version: 0.2.0-phase2`).
- **Coverage:** `19` IPL seasons (`2008-04-18` to `2026-05-31`).
- **Row Counts:** `matches`: `1,243`; `innings`: `2,514` (`2,480` normal + `34` Super Over); `deliveries`: `295,732`; `match_teams`: `2,486`; `teams`: `15`; `players`: `18,698` (`964` IPL); `player_aliases`: `8,518`; `venues`: `591` (`36` IPL).

### 4.2 Downloaded & Preserved Datasets Ready for Expansion (`../`)
| File | Size | Verified Content & Licence | Overlap / Notes |
|---|---:|---|---|
| `all_male_json.zip` | 121.58 MB | `18,527` match JSONs (`ODC-By`) | Contains all `1,243` IPL matches + `265` Men's CWC matches; covers Test, ODI, T20I, men's franchise & domestic competitions. |
| `all_female_json.zip` | 20.56 MB | `4,714` match JSONs (`ODC-By`) | `0` overlap with male/IPL; covers Women's Test, ODI, T20I, women's franchise & domestic competitions. |
| `ipl_json.zip` & `ipl_json (1).zip` | 4.97 MB each | `1,243` IPL JSONs (`ODC-By`) | Exact SHA-256 duplicates of each other; already ingested. |
| `icc_mens_cricket_world_cup_csv.zip` | 1.35 MB | `265` CSV matches (`ODC-By`) | 100% overlap with `all_male_json.zip`. |
| `people.csv`, `names.csv`, `venues.csv`, `venue_names.csv` | ~1.34 MB total | Entity & alias registries | Standalone CSV licence unverified (`DATASET_INVENTORY.md`). |
| CV / Video / Secondary Archives | Various | `Ball-Player.v2i.yolov8.zip` (132.26 MB), `CRICKET_VISION_AI.v1-d1_version.yolov8.zip` (521.44 MB), `CricBench/`, `cricketdata-master.zip` (3.4 MB), `archive (6).zip` (2,914.83 MB) | Preserved untouched; see `docs/data/DATASET_INVENTORY.md` for licence & `Videos.zip` unusable media cautions. |

---

## 5. Current Implementation Status

- **Complete & Verified:** IPL ingestion, schema validation, IPL analytics engine, 47-endpoint FastAPI backend, SQLite operational storage (`practice_sessions`, `practice_entries`, `user_goals`, `tactical_plans`), and IPL chronological split + causal feature pipeline (`src/ml/`).
- **In Progress (Paused Cleanly):** Phase 5 predictive modelling (blueprint and causal feature pipeline finished; Steps 5.3+ model training, backtesting, and `/simulations` + `/models` endpoints not started yet).
- **Pending / Not Started:**
  - **Universal Data Pipeline expansion** (multi-format Test, ODI, T20I, men's & women's franchise leagues & international tournaments).
  - Phase 5 baseline/predictive models, `model_runs` SQLite tracking, What-If Simulator API (plus optional narrow CV experiment if approved).
  - Phase 6 Frontend UI (React + TypeScript dark app — **must remain paused until user gives explicit instructions**).

---

## 6. Exact Pending Task: Universal Data Pipeline Expansion

When work resumes, the immediate priority is expanding CricIntel AI from IPL-only (`1,243` matches) to a **multi-format cricket intelligence platform**:
- **Target Formats & Competitions:** Test, ODI, T20I, and major men's and women's franchise leagues and international tournaments (domestic first-class/List-A/local matches optional — filterable by competition/tier policy).
- **Source Inputs Already Available Locally:** `../all_male_json.zip` (`18,527` matches) and `../all_female_json.zip` (`4,714` matches) + Cricsheet registries (`people.csv`, `names.csv`, `venues.csv`, `venue_names.csv`).
- **Key Engineering Requirements to Address on Resume:**
  1. **Deduplication:** `all_male_json.zip` already contains all `1,243` matches from `ipl_json.zip` — never double-ingest matches.
  2. **Format-Aware Schema Extension:** Support `match_type` (`Test`, `MDM`, `ODI`, `ODM`, `T20`, `IT20`), `gender` (`male`/`female`), `competition` / tier classification, multi-innings Tests (`innings_number` 1–4, declarations/follow-ons), variable `overs_limit` (`50`, `20`, `None`/Test, `100`-ball if present in Cricsheet), and `balls_per_over`.
  3. **Memory-Safe Streaming Ingestion (8 GB RAM Limit):** `23,241` total matches (`18,527 + 4,714`) produce vastly more deliveries than IPL (`295k`). Ingestion must stream ZIP entries in chunks and partition/write Parquet efficiently (e.g., partitioned by `match_type` / `gender` / `season` or chunked PyArrow writers) without exhausting 7.73 GB usable RAM.
  4. **Backward Compatibility:** Preserve existing IPL analytics & `/api/v1` endpoints cleanly without regressions.

---

## 7. Last Completed Step & Exact Next Action

- **Last Completed Step:** **Phase 5, Step 5.2** — built `src/ml/splits.py`, `src/ml/features.py`, `tests/test_ml_splits.py`, `tests/test_ml_features.py`, and `docs/reports/PHASE_5_STEP_5_2_REPORT.md` (`82 passed, 1 warning`).
- **Exact Next Action on Resume:**
  1. Perform a read-only profile/audit of `../all_male_json.zip` and `../all_female_json.zip` (match types, competitions, genders, seasons, teams, missing fields, and overlap with `ipl_json.zip`) alongside existing `src/ingestion/`, `src/validation/`, and `src/config/`.
  2. Design the **Universal Data Pipeline Architecture** (including competition/domestic filtering policy, Parquet partitioning layout, entity mapping strategy, and memory budget for 8 GB RAM) and get alignment before writing ingestion code.
  3. **Important Dependency Note:** After Universal Data Pipeline expands the canonical dataset, revisit Phase 3 analytics filters & Phase 5 predictive Step 5.3+ so models and APIs support format/gender scoping cleanly.

---

## 8. Known Limitations & Unresolved Issues

1. **Hardware Constraints (`D-012`):** Windows 11, Intel Core i3-1215U (6C/8T), `7.73 GB` usable RAM, Intel UHD Graphics (no NVIDIA GPU), `~90 GB` free disk baseline. Avoid holding multi-format full delivery tables uncompressed in memory simultaneously; use Colab only if heavy CV is attempted later.
2. **Cricsheet Missing Fields:** Pitch reports, dew/weather, boundary sizes, pre-match Playing XI, bowling style (`pace`/`spin`), batter handedness, and ball-tracking coordinates are absent in Cricsheet feeds.
3. **Entity Mapping at Multi-Format Scale:** Existing `src/config/mappings.py` maps IPL teams/venues (`15` franchises, `'Feroz Shah Kotla, Delhi'`). Universal ingestion will encounter hundreds of international/franchise/domestic teams and non-IPL venues requiring general canonicalization rules.
4. **External & Licence Items (`PROJECT_DECISIONS.md` / `DATASET_INVENTORY.md`):**
   - `AICrix` comparison remains pending external availability.
   - `Videos.zip` (`203` zero-filled files) is unusable; `archive (6).zip` is held pending licence verification; `CRICKET_VISION_AI` has `74` cross-split duplicate groups requiring deduplication before any CV use.
5. **Non-Blocking Test Warning:** `StarletteDeprecationWarning` for `httpx==0.29.0` with `starlette.testclient` (`scikit-learn` and `httpx2` are intentionally not installed).

---

## 9. Important Project Paths & Environment Details

- **Project Root:** `c:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI`
- **Source Archives Root:** `c:\Users\pratham\Downloads\CRIC INTEL`
- **Virtual Environment Python:** `c:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI\.venv\Scripts\python.exe` (Python `3.12.4`)
  - *Windows PowerShell Note:* Execution policy may block `.venv\Scripts\Activate.ps1`; run commands directly via `.\.venv\Scripts\python.exe`.
- **Installed Packages (`pip list` / `requirements.txt`):** `fastapi==0.165.1`, `uvicorn==0.55.0`, `httpx==0.29.0`, `pydantic==2.14.4`, `pandas==3.1.2`, `numpy==2.5.5`, `pyarrow==26.0.1`, `pytest==9.2.0` (`scikit-learn` not installed).
- **Data Artifacts:**
  - `data/processed/*.parquet` (`5.13 MB`)
  - `data/reports/ingestion_manifest.json` (`dataset_version: ipl-sha256:46ff2f5e4114`, `pipeline_version: 0.2.0-phase2`)
  - `data/app.db` (`53,248` bytes; SQLite `3.45.3`; `practice_sessions`, `practice_entries`, `user_goals`, `tactical_plans`)

---

## 10. Instructions for Safely Resuming Development

When the user resumes CricIntel AI:
1. **Read First:**
   - `docs/development/PROJECT_PAUSE_AND_RESUME.md` (this file)
   - `docs/development/DEVELOPMENT_ROADMAP.md`
   - `docs/development/PROJECT_DECISIONS.md`
2. **Verify Current State (Read-Only):**
   - Confirm working directory (`c:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI`), `.venv` presence, and optionally run `.\.venv\Scripts\python.exe -m pytest -v` to verify baseline health (`82 passed`).
   - Do **not** recreate or overwrite existing IPL Parquet outputs (`data/processed/`) or `data/app.db` blindly.
3. **Continue Without Repeating Work:**
   - Do **not** re-implement Phases 1–4 or Phase 5 Steps 5.1–5.2, and do **not** ask the user to re-explain the multi-format vision.
   - Start directly with the **Universal Data Pipeline expansion** using the already downloaded `../all_male_json.zip` and `../all_female_json.zip` (covering Test, ODI, T20I, men's & women's major leagues and international tournaments; domestic cricket optional).
4. **Hold Frontend:**
   - Keep **Phase 6 (Frontend UI)** paused until the user explicitly instructs to start it.
