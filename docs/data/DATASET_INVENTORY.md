# Dataset Inventory

**Status legend:**
- `Verified (Usable)` = Archive CRC, file formats, schemas, and licence checked locally.
- `Verified (Code/Metadata Only)` = Repo contains code/metadata only; actual media dataset not present locally.
- `Verified (Unusable Media)` = ZIP container passes CRC, but media payload is invalid/placeholder.
- `Verified (Licence Unverified)` = Content/schema inspected locally, but no licence file found inside local archive/files.
- `Missing` = Listed in initial inventory, not found in local workspace.

All source files remain untouched in the parent workspace (`../`). Exact checksums and overlap details are recorded in [phase1_dataset_validation_report.md](../../data/reports/phase1_dataset_validation_report.md).

| # | Resource | Local Path / Filename | Verified Content / Format | Licence | Potential Use | Status |
|---|---|---|---|---|---|---|
| 1a | Cricsheet IPL | `../ipl_json.zip` | 1,243 IPL match JSONs (v1.3.0, seasons 2007/08–2026) | `ODC-By` | Core IPL ball-by-ball analytics (Phase 2–4) | Verified (Usable) |
| 1b | Cricsheet IPL (Duplicate) | `../ipl_json (1).zip` | Exact SHA-256 duplicate of `ipl_json.zip` | `ODC-By` | Do not double-ingest | Verified (Duplicate) |
| 1c | Cricsheet All Male | `../all_male_json.zip` | 18,527 match JSONs (includes all 1,243 IPL matches) | `ODC-By` | Future multi-format expansion | Verified (Usable) |
| 1d | Cricsheet All Female | `../all_female_json.zip` | 4,714 match JSONs (0 overlap with male/IPL) | `ODC-By` | Future women's cricket expansion | Verified (Usable) |
| 1e | Cricsheet ICC Men's WC CSV | `../icc_mens_cricket_world_cup_csv.zip` | 265 CSV matches (100% overlap with `all_male_json.zip`) | `ODC-By` | Future comparison only | Verified (Usable) |
| 1f | Cricsheet Registries | `../people.csv`, `../names.csv`, `../venues.csv`, `../venue_names.csv` | 18,698 people, 7,551 aliases, 591 venues, 297 venue aliases | `LICENCE NOT VERIFIED` (standalone) | Player/venue entity resolution | Verified (Licence Unverified) |
| 2 | Player Metadata (R pkg) | `../cricketdata-master.zip` | R source + `player_meta.rda` (16,101 rows), `cricsheet_codes.rda`, `.rds` samples | `GPL-3` | Optional player enrichment (requires R/.rda reader) | Verified (Usable with GPL-3/R note) |
| 3 | UJ-AQA CricketVision | `../Videos.zip`, `../JSON.zip`, `../Dataset Attributes.md`, `../README (1).md` | `JSON.zip`: 203 VIA JSONs; `Videos.zip`: 203 zero-filled non-MP4 files (`0/203` valid `ftyp`) | `LICENCE NOT VERIFIED` | `Videos.zip` unusable; subset (203 vs 8,182 claimed) | Verified (Unusable Media) |
| 4 | Bowling Clips Archive | `../archive (6).zip` | 40 valid `.mp4` (`*_2overs.mp4`), 26 `.json`, `data_split.csv` (suspected DeepSportradar schema) | `LICENCE NOT VERIFIED` (possible `CC BY-NC-ND 4.0`) | Hold until exact source/licence confirmed | Verified (Licence Unverified) |
| 5 | CricBench | `../CricBench/` | 287 valid `.mp4` (1 T20 match), `dev.jsonl` (217), `test.jsonl` (46 gold), `metadata.csv` | `Apache 2.0` | Narrow Phase 5 video experiments (mind same-match leakage) | Verified (Usable with Caution) |
| 6 | CricShot10k (Repo Only) | `../CricShot10k-main.zip` | 6 `.ipynb` notebooks + `README.md` (no video clips inside) | `LICENCE NOT VERIFIED` | Reference pipeline code only; not an actual dataset locally | Verified (Code/Metadata Only) |
| 7 | Ball-Player Detection | `../Ball-Player.v2i.yolov8.zip` | 1,001 `.jpg` + 1,001 `.txt` (`train/` split only; 4 classes) | `CC BY 4.0` | Phase 5 object detection | Verified (Usable) |
| 8 | AICrix | — | Not found in local workspace | `PENDING` | Pending availability check | Missing |
| 9 | CRICKET_VISION_AI | `../CRICKET_VISION_AI.v1-d1_version.yolov8.zip` | 7,849 `.jpg` + 7,849 `.txt` (5,869 unique hashes; 74 cross-split exact dup groups) | `CC BY 4.0` | Phase 5 object detection (must deduplicate & re-split) | Verified (Usable with Deduplication) |
| 10 | Cric-360 (Repo Only) | `../Cric360-Dataset-main.zip` | Metadata CSVs (`13,545` + `6,418` rows), `dataset_stats.json`, 3 sample images, notebook | `Apache 2.0` (`grounds`/code); `Non-Commercial` (`games`) | Metadata only; full images hosted on Hugging Face | Verified (Code/Metadata Only) |
| 11 | Cricket Bowling Biomechanics | `../Cricket-Bowling-Biomechanics-main.zip` | 7 `.py` scripts, `requirements.txt`, `README.md` (no videos) | `LICENCE NOT VERIFIED` (README mentions MIT) | Reference MediaPipe pose pipeline only | Verified (Code/Metadata Only) |
| 12 | Cricket Excited Actions | `../Cricket-Excited-Actions-Benchmark-main.zip` | `README.md` only (no videos; academic access via email) | `LICENCE NOT VERIFIED` | Reference only | Verified (Code/Metadata Only) |

## Record for each dataset
Exact filename/path, source URL, download date if known, size, file count, archive integrity, formats, schema, labels/splits, provenance, licence, overlap findings and validation status. (Completed in Phase 1 validation report for all local files.)

## Verified cautions
- **Cricsheet overlap:** `ipl_json.zip` (1,243 matches) and `icc_mens_cricket_world_cup_csv.zip` (265 matches) are 100% contained inside `all_male_json.zip` (18,527 matches). `ipl_json (1).zip` is an exact SHA-256 duplicate of `ipl_json.zip`.
- **Entity matching:** 964/964 (100%) IPL player IDs match `people.csv`; 40/41 (97.56%) IPL venue strings match `venues.csv` + `venue_names.csv` (1 unmatched: `'Feroz Shah Kotla, Delhi'`). 19 IPL team name strings require canonical mapping.
- **Roboflow datasets:** Class names differ (`Batsman`/`Player`/`Umpire` vs `Batsmen`/`Bowler`/`bat`). `CRICKET_VISION_AI` has 1,980 internal duplicate image groups and 74 cross-split exact SHA-256 duplicates (`train`/`valid`/`test` leakage).
- **CricBench leakage:** All 287 clips are from one T20 match with 75 consecutive frame-boundary pairs between `dev` and `test`.
- **UJ-AQA `Videos.zip`:** All 203 `.mp4` entries are zero-filled non-MP4 files (`0/203` valid `ftyp` headers). Do not extract (`22.41 GB` uncompressed waste).
- **Licence restrictions:** `archive (6).zip`, `JSON.zip`, `people.csv`/`venues.csv`, `CricShot10k`, `Bowling-Biomechanics`, and `CEAB` have no standalone `LICENSE` files locally. DeepSportradar (if `archive (6).zip`) carries `CC BY-NC-ND 4.0` (no derivatives/redistribution). `Cric-360` `games` subset is non-commercial third-party game screenshots. Do not redistribute data without verifying exact licence terms.

Next action: Phase 2 will ingest `ipl_json.zip` and Cricsheet CSV registries into canonical tables after environment approval. Do not move or delete source files during inspection.
