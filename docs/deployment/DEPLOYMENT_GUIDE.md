# CricIntel AI: Local Deployment & Operations Guide

**Target Environment:** Local student/academic Windows 11 laptop (Intel Core i3-1215U, 8 GB RAM, CPU-only) — **Zero paid infrastructure required**
**Stack:** Python 3.12 + FastAPI + DuckDB/PyArrow Parquet + SQLite + React 18 / TypeScript / Vite 6

---

## 1. Prerequisites & Directory Paths

Ensure the following local assets exist before startup:
1. **Python `.venv` (`3.12`):** Project virtual environment at `.venv\Scripts\python.exe` containing FastAPI, Uvicorn, Pandas, PyArrow, NumPy, Pydantic, HTTPX, and Pytest.
2. **Node.js & `npm`:** Installed locally (`npm.cmd` works in Windows PowerShell without altering script execution policies).
3. **Processed Parquet Data:**
   - IPL Baseline: `data/processed/` (`matches.parquet`, `innings.parquet`, `deliveries/`, `players.parquet`, `player_aliases.parquet`, `teams.parquet`, `match_teams.parquet`, `venues.parquet`, plus manifest).
   - Universal Multi-Format Archive: `data/universal/` (`23,241` matches / `11,739,488` deliveries across Men's & Women's `Test`, `ODI`, `T20I`, `T20`, `Hundred`, `First-Class`, and `List-A`).
4. **Trained Phase 5 Models:** `data/models/registry.json` and the `14` active `.json` estimator artifacts (`test_fc_female_insufficient_v1` remains inactive by design).
5. **SQLite Database (`data/app.db`):** Automatically initialized/migrated safely by `sqlite_store.init_db` and `live_store.init_live_db` on startup without deleting user rows.

---

## 2. Environment Variables & Git Hygiene (`.env` & `data/app.db`)

- Secrets stay strictly in the gitignored root `.env` file (`BBS_API_KEY` is excluded from Git by `.gitignore` and never bundled into `frontend/dist/`).
- Database and SQLite sidecar files (`data/app.db`, `data/app.db-wal`, `data/app.db-shm`, `data/app.db-journal`, `*.db-wal`, `*.db-shm`, `*.db-journal`) are excluded by `.gitignore` alongside `.env`, `data/raw/`, `data/staging/`, `data/processed/`, and `models/`.
- Supported live provider variables:
  - `BBS_API_KEY=<your_free_tier_key>` — Enables live, recent, and upcoming matches via Big Balls Sports Data Free tier (`900 req/day` internal guardrail under `1,000/day` Free cap; `300s` live cache TTL). Never commit `.env` or share keys in logs/chat.
  - `CRICINTEL_LIVE_PROVIDER=auto` *(default)* — Uses `BigBallsProvider` when `BBS_API_KEY` is present (`mock` uses synthetic `MockFixtureProvider` clearly badged `MOCK DATA` for offline demos).

---

## 3. Running Locally in Windows PowerShell

### Step 0 — Check for Already-Running Servers (Avoid Duplicate Processes)
Run this before starting either server:
```powershell
netstat -ano | Select-String ":8000 |:5173 "
```
- If `LISTENING` rows already appear for `127.0.0.1:8000` or `127.0.0.1:5173`, verify health/connectivity below rather than starting a second copy, or stop the old PID first (Section 4).

### Step 1 — Terminal 1: Activate `.venv` & Start FastAPI (`http://127.0.0.1:8000`)
```powershell
cd "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI"
.\.venv\Scripts\Activate.ps1
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```
*(If your existing Windows PowerShell policy skips `Activate.ps1`, start directly without changing system execution policy using:)*
```powershell
cd "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

### Step 2 — Terminal 2: Start React / Vite Frontend (`http://127.0.0.1:5173`)
```powershell
cd "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI\frontend"
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```
*(Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000`.)*

### Step 3 — Verify Backend Health, Live Provider Status & Frontend Connectivity
Open a third PowerShell window (or check before opening your browser):
```powershell
# Backend Health
(Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health").data | Select-Object status, datasets_available, universal_datasets_available, sqlite_db_initialized

# Live Feed Status (never exposes BBS_API_KEY)
(Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/live/status").data | Select-Object provider_name, data_mode, api_key_configured, quota_guard

# Frontend Connectivity
(Invoke-WebRequest -Uri "http://127.0.0.1:5173" -UseBasicParsing).StatusCode
```
Then open **http://127.0.0.1:5173** in Chrome/Edge (Swagger UI is also available at `http://127.0.0.1:8000/docs`).

---

## 4. Stopping Servers Safely

Either press `Ctrl+C` in both Uvicorn and Vite terminals, **or** cleanly stop only the listeners on ports `8000` and `5173` from PowerShell:
```powershell
$pids = (netstat -ano | Select-String "127\.0\.0\.1:(8000|5173)\s+.*LISTENING") |
  ForEach-Object { ($_ -split "\s+")[-1] } |
  Sort-Object -Unique
foreach ($procId in $pids) {
  if ($procId -match "^\d+$") { Stop-Process -Id ([int]$procId) -Force }
}
```
Confirm both ports are clear:
```powershell
netstat -ano | Select-String ":8000 |:5173 "
```

---

## 5. Production Build Check & Backup / Recovery

### Production Frontend Build
```powershell
cd "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI\frontend"
npm.cmd run build
```
*Note on CORS:* `src/api/main.py` permits `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, and `http://127.0.0.1:3000`. Use port `5173` (or `3000`) when previewing compiled assets directly against the backend.

### Backup & Recovery (`data/app.db`)
All user-created sessions, goals, progress logs, schedules, coaching profiles/roadmaps, tactical plans/revisions, and live cache tables live in `data/app.db`.
```powershell
# Backup (stop FastAPI cleanly first so zero open writes occur)
Copy-Item "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI\data\app.db" "C:\Users\pratham\Downloads\CRIC INTEL\app_backup_$(Get-Date -Format 'yyyyMMdd_HHmm').db"

# Restore if ever needed (stop FastAPI first)
Copy-Item "C:\Users\pratham\Downloads\CRIC INTEL\<backup_file>.db" "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI\data\app.db" -Force
```

---

## 6. Offline Verification Commands (Before Releases)

```powershell
# Backend Regression Suite (isolated tmp_path SQLite DBs)
cd "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI"
.\.venv\Scripts\python.exe -m pytest tests/ --tb=short

# Frontend Production Build & Vitest Suite (maxWorkers=2 recommended on 8 GB RAM)
cd "C:\Users\pratham\Downloads\CRIC INTEL\CricIntel-AI\frontend"
npm.cmd run build
npm.cmd run test -- --maxWorkers=2
```
