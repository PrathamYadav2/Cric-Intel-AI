# Project Decisions Log

| ID | Decision | Status | Notes |
|---|---|---|---|
| D-001 | Product name: CricIntel AI | Confirmed | Owner selected |
| D-002 | Initial focus: IPL | Confirmed | Other formats later |
| D-003 | Dark interface | Confirmed | Maintain contrast/accessibility |
| D-004 | Cloud deployment direction | Deferred (Future Extension) | Kept as possible future extension; not required for local academic project |
| D-005 | Nine core modules | Confirmed | See module specifications |
| D-006 | Architecture before coding | Confirmed | Phase-wise development |
| D-007 | Preserve original datasets | Confirmed | Never silently alter/delete; Phase 1 completed read-only |
| D-008 | Python backend, React frontend | Confirmed | FastAPI + Python 3.12.4 for Phase 4; React/TypeScript (Node.js) in Phase 6 |
| D-009 | SQLite (local) plus Parquet | Confirmed | Initial local relational DB is SQLite (`data/app.db`) for 8 GB RAM efficiency; PostgreSQL remains an option for future cloud deployment |
| D-010 | Historical analytics first | Confirmed | Live feeds require licensed source |
| D-011 | Academic & personal learning scope | Confirmed | Not planned as public/commercial app; still respect every dataset's actual licence & attribution |
| D-012 | Verified local hardware baseline | Confirmed | Windows 11 (64-bit), Intel Core i3-1215U (6C/8T), 7.73 GB RAM, Intel UHD Graphics (no NVIDIA GPU), 89.92 GB free on C:, Python 3.12.4, Git 2.55.0 |
| D-013 | Revised 6-phase academic roadmap | Confirmed | Phase 4 = Backend & Core Services, Phase 5 = Predictive Intelligence & Optional Narrow AI/CV, Phase 6 = Frontend UI & Integration |

## Open questions
1. ~~CPU, RAM, GPU/VRAM and free disk space?~~ *(Resolved in D-012; cloud GPU like Colab needed if heavy CV training is attempted later.)*
2. ~~Exact dataset paths and filenames?~~ *(Resolved in Phase 1; see `docs/data/DATASET_INVENTORY.md` and `data/reports/phase1_dataset_validation_report.md`.)*
3. Dataset licences and permitted use? *(Partially resolved: `ODC-By`, `Apache 2.0`, `CC BY 4.0`, `GPL-3` verified; standalone licences missing for `archive (6).zip`, `JSON.zip`, loose Cricsheet CSVs, and code-only repos.)*
4. Cloud budget? *(Not required now; personal/academic local-first project.)*
5. ~~First release: personal, academic demo or public?~~ *(Resolved in D-011: strictly academic and personal learning project.)*
6. Authentication and privacy requirements? *(Minimal/local-only for personal Phase 1–2; review before any multi-user or Practice Tracker UI.)*
