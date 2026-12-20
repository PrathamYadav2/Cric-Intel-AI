# CricIntel AI — Universal Cricket Intelligence Platform

**CricIntel AI** is a local-first, multi-format cricket analytics, tactical intelligence, simulation, explainability, and player-coaching platform spanning Men's and Women's international, franchise, and domestic cricket.

> **Core Loop:** Analyse → Discover → Recommend → Practise → Track → Improve

---

## Key Capabilities & Supported Cricket Formats

CricIntel AI supports **7 canonical cricket formats** across Men's and Women's cricket (validated locally against **23,241 matches** / **11,739,488 deliveries** spanning **1,125 competitions** from `2001/02` to `2026/27`):

| Canonical Format | Men's Coverage | Women's Coverage | Format-Specific Behavior |
| :--- | :---: | :---: | :--- |
| **T20** *(Franchise & Domestic)* | 6,942 matches | 1,245 matches | IPL, WPL, BBL, WBBL, PSL, BPL, CPL, SA20, ILT20, MLC, Vitality Blast, SMAT |
| **T20I** | 3,889 matches | 2,280 matches | International bilaterals & ICC T20 World Cups |
| **ODI** | 2,617 matches | 620 matches | 300-ball innings, shortened-over chase handling |
| **The Hundred** | 201 matches | 188 matches | Strict **5-ball overs** (100 legal balls/innings) enforced end-to-end |
| **Test** | 899 matches | 24 matches | Multi-innings (1st–4th) & 3-way `win/loss/draw` (Women's Test ML explicitly blocked for low sample) |
| **First-Class** | 2,242 matches | 0 matches | County Championship, Plunket Shield, domestic red-ball (`include_domestic=true`) |
| **List-A** | 1,737 matches | 357 matches | Domestic 50-over competitions (`include_domestic=true`) |

---

## Nine Core Modules

1. **Cricket Data Intelligence Hub (`/`, `/match-centre`):** Locked executive Home Dashboard + universal Match Centre separating live, recent, upcoming (Big Balls Sports Data Free-tier feed), and historical Cricsheet archive tabs.
2. **Cricket DNA Engine (`/player-intelligence`):** Single-scan multi-format batting, bowling, fielding, pressure, opposition, venue, career evolution, archetype, and player similarity analytics with strict cohort-isolation guards.
3. **Opponent Exploitation Engine (`/team-intelligence`):** Team weakness profiling, phase vulnerabilities, dismissal analysis, head-to-head trends, and evidence-scored (`50/30/20`) tactical recommendations.
4. **Tactical Matchup Finder (`/matchup-finder`):** Batter-vs-bowler duels, bowler-vs-lineup, batter-vs-attack, up to `11 × 11` matrices, and Empirical Bayes shrinkage (enabled for `T20` & `Test_FC` strike rates; disabled for `ODI_LA` and dismissal probabilities).
5. **What-If Match Simulator (`/what-if-simulator`):** Multi-scenario counterfactuals, chase sensitivity grids (max 36 cells), exact ball-level arithmetic (including 5-ball Hundred overs), and 14 active NumPy/linear predictive models (`test_fc_female_insufficient_v1` explicitly blocked).
6. **AI Cricket Decision Explainer (`/ai-predictions`, `/decision-explainer`):** Closed-form additive feature attributions for Ridge (`runs`), Logistic (`log-odds`), and Multinomial Softmax (`logits`) models, plus chronological historical checkpoint review without future leakage.
7. **Personal Cricket Coach (`/personal-coach`):** Single-scan player assessments, conservative role classification, 22 curated non-medical drills, 4-week/12-week goals, and persistent development roadmaps bridged to Module 8.
8. **Practice & Progress Tracker (`/practice-tracker`):** Practice session & drill logging, goal progress checkpoints/history, user-authored training calendars & rest days, and progress analytics stored in SQLite.
9. **Cricket Tactical Intelligence & Strategy Lab (`/tactical-lab`):** Unified workspace combining Modules 3–6 intelligence, pinned tactical insights, format-aware white-ball & Test multi-innings plans, revision history/restore, and plan comparison.

*(Three secondary navigation items—`/tournament-explorer`, `/saved-analysis`, and `/settings`—remain planned UI placeholders.)*

---

## Architecture Overview

```text
React 18 + TypeScript + Vite 6 + Tailwind CSS + Recharts  (http://127.0.0.1:5173)
                         │  /api/* proxy
                         ▼
FastAPI + Uvicorn (Python 3.12)                           (http://127.0.0.1:8000)
  ├── src/analytics/   Single-scan Parquet analytics, DNA, Exploitation, Matchups, Explainer, Coach
  ├── src/services/    Simulator, Strategy Lab, Live Store, BigBallsProvider / MockFixtureProvider
  ├── src/ml/          Feature engineering, chronological splits, NumPy model runner (14 active models)
  ├── src/api/         Versioned REST routers (/api/v1/*) & global error normalization
  └── Storage          Parquet (data/processed/, data/universal/) + Model JSONs (data/models/) + SQLite (data/app.db)
```

### Technology Stack

- **Backend:** Python 3.12, FastAPI (`0.165.1`), Uvicorn (`0.55.0`), Pandas (`3.1.2`), PyArrow (`26.0.1`), NumPy (`2.5.5`), Pydantic (`2.14.4`), HTTPX (`0.29.0`), SQLite
- **Frontend:** React (`18.3.1`), TypeScript (`5.7.3`), Vite (`6.1.0`), Tailwind CSS (`3.4.17`), React Router (`6.29.0`), Recharts (`2.15.1`), Lucide Icons (`0.475.0`)
- **Testing:** Pytest (`9.2.0`), Vitest (`3.0.5`), Testing Library, JSDOM

---

## Screenshots

*Screenshot placeholders — capture local screenshots from `http://127.0.0.1:5173` into `docs/screenshots/` if needed for documentation or academic presentation:*

- `[Screenshot Placeholder: Home Dashboard — Hero, Featured Match, Win Probability & Score Projection]`
- `[Screenshot Placeholder: Universal Multi-Format Match Centre — LIVE / RECENT / UPCOMING / HISTORICAL]`
- `[Screenshot Placeholder: Cricket DNA Engine & Tactical Matchup Finder]`
- `[Screenshot Placeholder: What-If Match Simulator, AI Decision Explainer & Strategy Lab]`
- `[Screenshot Placeholder: Personal Cricket Coach & Practice Progress Tracker]`

---

## Windows Installation & Setup

Designed and verified for local execution on Windows 11 (8 GB RAM, CPU-only, zero paid cloud infrastructure).

### 1. Prerequisites
- **Python 3.12**
- **Node.js 20+** and `npm`

### 2. Backend Setup
```powershell
git clone https://github.com/PrathamYadav2/Cric-Intel-AI.git
cd Cric-Intel-AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Frontend Setup
```powershell
cd frontend
npm.cmd install
cd ..
```

### 4. Environment Variables (`.env.example`)
Copy `.env.example` to `.env` in the repository root and configure optional live feed credentials:
```powershell
Copy-Item .env.example .env
```
Variables in [`.env.example`](.env.example):
- `BBS_API_KEY`: Optional Free-tier key from Big Balls Sports Data (`900 req/day` internal guardrail, `300s` live cache TTL). Never commit `.env`.
- `CRICINTEL_LIVE_PROVIDER`: `auto` (default), `bigballs`, or `mock` (synthetic `MOCK DATA` fixtures for offline demos).

### 5. Dataset Setup (Required for Full Historical & Analytical Endpoints)
Processed Parquet datasets (`data/processed/` and `data/universal/`) and personal SQLite state (`data/app.db`) are **excluded from Git** due to size and privacy. Small trained model artifacts (`data/models/*.json` and `data/models/registry.json`) are included in the repository.

- Without local Parquet datasets under `data/processed/` and `data/universal/`, analytics, player DNA, matchup, exploitation, and historical match endpoints cannot serve historical Cricsheet records (`/api/v1/health` will report missing dataset tables).
- Prepare raw cricket match data locally and run the ingestion pipelines in [`src/ingestion/`](src/ingestion/) to generate:
  - `data/processed/` (`matches.parquet`, `innings.parquet`, `deliveries.parquet`, `players.parquet`, `player_aliases.parquet`, `teams.parquet`, `match_teams.parquet`, `venues.parquet`)
  - `data/universal/` (`matches.parquet`, `innings.parquet`, `players.parquet`, `player_aliases.parquet`, `teams.parquet`, `match_teams.parquet`, `venues.parquet`, and partitioned `deliveries/`)
- `data/app.db` is created and migrated automatically by the backend on first startup.

See [`docs/data/DATASET_INVENTORY.md`](docs/data/DATASET_INVENTORY.md) and [`docs/deployment/DEPLOYMENT_GUIDE.md`](docs/deployment/DEPLOYMENT_GUIDE.md) for full details.

---

## Local Startup (Windows PowerShell)

Check that ports `8000` and `5173` are free:
```powershell
netstat -ano | Select-String ":8000 |:5173 "
```

**Terminal 1 — FastAPI Backend (`http://127.0.0.1:8000`):**
```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Vite Frontend (`http://127.0.0.1:5173`):**
```powershell
cd frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173** in your browser (API docs at `http://127.0.0.1:8000/docs`).

---

## Testing

```powershell
# Backend test suite (runs with isolated temporary SQLite databases)
.\.venv\Scripts\python.exe -m pytest tests/ --tb=short

# Frontend production build & Vitest suite
cd frontend
npm.cmd run build
npm.cmd run test -- --maxWorkers=2
```

Verified baseline in [`docs/reports/CRICINTEL_LOCAL_RELEASE_REPORT.md`](docs/reports/CRICINTEL_LOCAL_RELEASE_REPORT.md):
- Backend: `221 passed, 0 failed`
- Frontend: `11 test files / 39 passed, 0 failed`

---

## Known Limitations

- **Telemetry Gaps (Never Fabricated):** Historical Cricsheet ball-by-ball records do not contain pace-vs-spin classifications, bowler arm, batter handedness (LHB/RHB), ball-tracking speeds/pitch maps/wagon wheels, dropped catches, ground-fielding saves, pitch moisture, weather/dew, or captaincy tactical intent.
- **Free-Tier Live Feed Bounds:** Big Balls Sports Data Free tier updates live match state on a ~5-minute cadence (`300s` local SQLite cache TTL) and excludes paid `/deliveries` ball-by-ball endpoints.
- **Blocked Predictive Cohort:** Women's Test / First-Class predictive modeling (`test_fc_female_insufficient_v1`) is intentionally blocked (`UNSUPPORTED_MODEL_COHORT`) due to insufficient training sample size (`24` Test / `0` First-Class matches).
- **Auxiliary Placeholders:** `/tournament-explorer`, `/saved-analysis`, and `/settings` remain placeholder routes.

---

## Documentation & Licensing Notes

- Detailed architecture, module specs, deployment runbooks, and phase reports are available under [`docs/`](docs/).
- No open-source license file has been selected yet for this project repository. All third-party datasets and live API feeds remain subject to their respective providers' terms of service.
