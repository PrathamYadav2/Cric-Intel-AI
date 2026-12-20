# CricIntel AI: Local Academic Release Report

**Date:** 2026-12-18 (UTC)  
**Project Root:** `C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI`  
**Target Environment:** Windows 11, Intel Core i3-1215U, 8 GB RAM, CPU-only (Localhost Academic Use)  
**Release Status:** **READY FOR LOCAL ACADEMIC USE**

---

## 1. Files Changed During Local Release Preparation

| File | Change Summary |
| :--- | :--- |
| [`.gitignore`](file:///C:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/.gitignore) | Preserved all existing lines (`1–17`) and appended `data/app.db`, `data/app.db-wal`, `data/app.db-shm`, `data/app.db-journal`, `*.db-wal`, `*.db-shm`, and `*.db-journal` (`18–24`). |
| [`docs/deployment/DEPLOYMENT_GUIDE.md`](file:///C:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/docs/deployment/DEPLOYMENT_GUIDE.md) | Updated local operations runbook with Windows PowerShell commands for `.venv` activation (and direct `.venv\Scripts\python.exe` fallback without altering execution policies), duplicate listener checks on ports `8000`/`5173`, FastAPI/Vite startup, health/connectivity verification, safe PID-based shutdown, backups, and offline regression commands. |
| [`docs/reports/CRICINTEL_LOCAL_RELEASE_REPORT.md`](file:///C:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/docs/reports/CRICINTEL_LOCAL_RELEASE_REPORT.md) | Created final local release preparation report. |

No Python application code, TypeScript frontend source files, `.env`, `data/app.db`, Parquet datasets, or trained model artifacts were modified.

---

## 2. Database Safety, Secret Protection & `.gitignore` Verification

### `.gitignore` Rules Verified
- `git check-ignore -v .env data/app.db data/app.db-wal data/app.db-shm data/app.db-journal` matched:
  - `.gitignore:5:.env` → `.env`
  - `.gitignore:18:data/app.db` → `data/app.db`
  - `.gitignore:22:*.db-wal` → `data/app.db-wal`
  - `.gitignore:23:*.db-shm` → `data/app.db-shm`
  - `.gitignore:24:*.db-journal` → `data/app.db-journal`
- `git ls-files .env data/app.db` returned empty (`0` tracked files).
- Note: `CricIntel-AI` is currently inside a user-home parent workspace directory rather than its own standalone Git root; `git check-ignore` confirmed the local `CricIntel-AI/.gitignore` rules apply cleanly.

### Frontend Bundle Secret Scan
- Built `frontend/dist/` cleanly with `npm.cmd run build`.
- Scanned all `4` compiled JavaScript bundles under `frontend/dist/assets/*.js`:
  - Pattern check (`BBS_API_KEY`, `AIza...`, `sk-...`, `ghp_...`, `PRIVATE KEY`): **CLEAN (`0` matches)**.
  - Exact `.env` secret value check (read in-memory without logging any key): **CLEAN (`0` matches in `dist/assets/*.js`)**.

---

## 3. Deployment Guide Verification (`docs/deployment/DEPLOYMENT_GUIDE.md`)

Verified exact PowerShell commands in [`docs/deployment/DEPLOYMENT_GUIDE.md`](file:///C:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/docs/deployment/DEPLOYMENT_GUIDE.md) cover:
1. Duplicate process prevention before startup: `netstat -ano | Select-String ":8000 |:5173 "` (confirmed empty before release checks).
2. Activating `.venv` (`.\.venv\Scripts\Activate.ps1`) and starting FastAPI on `127.0.0.1:8000` (`python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000`), plus direct `.venv\Scripts\python.exe` fallback without modifying system execution policy.
3. Starting the Vite/React frontend (`npm.cmd run dev -- --host 127.0.0.1 --port 5173`).
4. Checking backend health (`/api/v1/health`), live provider status (`/api/v1/live/status`, boolean `api_key_configured` only), and frontend HTTP `200` connectivity via PowerShell (`Invoke-RestMethod` / `Invoke-WebRequest`).
5. Safely stopping only listeners on ports `8000` and `5173` by PID (`Stop-Process -Id ... -Force`) and confirming clear ports.

---

## 4. Local Release Checks & Regression Results

| Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **Virtual Env Check** | `.\.venv\Scripts\python.exe` (`uvicorn`, `fastapi`, `pytest`) | **PASS** — `uvicorn 0.55.0`, `fastapi 0.165.1`, `pytest 9.2.0` |
| **Backend Health** | `GET /api/v1/health` (`TestClient(create_app())`) | **200 OK** — `status: "ok"`, `datasets_available: true` (`8/8` IPL tables), `universal_datasets_available: true` (`8/8` universal tables), `sqlite_driver_version: "3.45.3"`, `sqlite_db_initialized: true` |
| **Live Provider Status** | `GET /api/v1/live/status` (`TestClient(create_app())`) | **200 OK** — `provider_name: "bigballs"`, `configured: true`, `is_mock: false`, `data_mode: "LIVE"`, `api_key_configured: true`, `quota_guard: 4/900 calls_used_today` (`896` remaining), `cache_counts: {live: 22, upcoming: 100, recent: 87, total_matches: 209}`, zero API keys exposed |
| **Frontend Build** | `npm.cmd run build` (`tsc -b && vite build`) | **PASS** (`9.41s`, `2112` modules transformed; `4` JS assets + CSS + `index.html`) |
| **Backend Regression** | `.\.venv\Scripts\python.exe -m pytest tests/ --tb=short` | **221 passed, 0 failed, 0 skipped** in `530.50s` (`1` warning: Starlette `TestClient` `httpx2` deprecation notice) |
| **Frontend Regression** | `npm.cmd run test -- --maxWorkers=2` | **11 test files passed, 39 tests passed, 0 failed** in `54.84s` |

---

## 5. Data Protection Verification

Verified read-only after all release checks and test suites completed:

- **SQLite Database (`data/app.db`):**
  - Pre-check & post-check size unchanged: **`512,000` bytes** (`mtime` unchanged at `1797613891.618`).
  - Zero synthetic/test user rows created:
    - `practice_sessions`: `0`
    - `practice_entries`: `0`
    - `user_goals`: `0`
    - `tactical_plans`: `0`
    - `external_entity_mappings`: `0`
    - `live_scorecards`: `0`
  - Existing live metadata/model run records preserved intact:
    - `live_matches`: `209`
    - `provider_sync_state`: `8`
    - `model_runs`: `15`
    - `sqlite_sequence`: `1`
- **Environment Secrets (`.env`):** Unchanged (`132` bytes, `mtime` unchanged at `1796834997.316`); key value never printed or bundled.
- **Historical Parquet Datasets:**
  - `data/processed/` intact (`8` Parquet files: `deliveries.parquet`, `innings.parquet`, `match_teams.parquet`, `matches.parquet`, `player_aliases.parquet`, `players.parquet`, `teams.parquet`, `venues.parquet`).
  - `data/universal/` intact (`innings.parquet`, `match_teams.parquet`, `matches.parquet`, `player_aliases.parquet`, `players.parquet`, `teams.parquet`, `venues.parquet`, plus `6` `deliveries/` partitions).
- **Phase 5 Models (`data/models/`):**
  - `data/models/registry.json` (`15` model entries: `14` trained active cohort entries + `test_fc_female_insufficient_v1` blocked cohort) and `15` model `.json` files intact and unmodified.

---

## 6. Remaining Observations & Launch Notes

1. **Duplicate Server Check:** Ports `8000` and `5173` are currently free (`netstat -ano` returned zero matching listeners). Start both servers in separate PowerShell terminals using the commands in [`DEPLOYMENT_GUIDE.md`](file:///C:/Users/pratham/Downloads/CRIC%20INTEL/CricIntel-AI/docs/deployment/DEPLOYMENT_GUIDE.md) and open `http://127.0.0.1:5173`.
2. **Non-Blocking Build/Runtime Notes:**
   - Vite reports a chunk-size advisory for `dist/assets/index-D-GaR7iP.js` (`814.88 kB`) and `charts-vendor` (`458.07 kB`); this does not affect local academic use.
   - `pytest` logs `1` `StarletteDeprecationWarning` (`httpx2` with `starlette.testclient`), and Vitest logs React Router v7 future-flag / JSDOM `width(0)` Recharts container advisories during component unit tests.
3. **Free-Tier Live API Guardrail:** `BBS_API_KEY` is active on the Big Balls Sports Data Free tier (`900/day` internal cap; `4/900` used today), with `300s` live cache TTL and automatic stale-cache fallback.
