# Phase 1 Dataset Validation & Inventory Report

**Generated:** 2026-12-03
**Project:** CricIntel AI (Academic & Personal Learning Project)
**Inspection Mode:** 100% Read-Only (No ZIPs extracted, no source files modified, moved, or deleted)

---

## 1. Local Hardware & Environment Baseline

- **OS:** Microsoft Windows 11 Home Single Language (64-bit, Build 22631)
- **CPU:** 12th Gen Intel(R) Core(TM) i3-1215U (6 Cores, 8 Logical Processors)
- **RAM:** 7.73 GB total (~0.25 GB free during idle desktop load — batch/streaming processing required)
- **GPU:** Intel(R) UHD Graphics (integrated; no NVIDIA/CUDA GPU; `nvidia-smi` not found)
- **Storage:** C: drive 474.72 GB total, 384.79 GB used, **89.92 GB free**
- **Current Dataset Footprint (`CRIC INTEL/`):** 4.50 GB (4,605.31 MB)
- **Installed CLI Tools:** `Python 3.12.4`, `pip 26.2.1`, `Git 2.55.0`
- **Not Installed:** `node`, `npm`, `docker`, `Rscript`, `psql`

---

## 2. Archive Integrity, Sizes, Checksums & Formats

| File / Folder | Size (Bytes) | Human Size | SHA-256 | CRC Check | Internal File Breakdown |
|---|---:|---|---|---|---|
| `ipl_json.zip` | 5,214,168 | 4.97 MB | `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495` | PASS | 1,243 `.json`, 2 `.txt` (100.82 MB uncomp.) |
| `ipl_json (1).zip` | 5,214,168 | 4.97 MB | `46ff2f5e41147510a55502e52ea8761b216a319974cad907d6ff2d8c2d4be495` | PASS | Exact duplicate of `ipl_json.zip` |
| `all_male_json.zip` | 127,481,082 | 121.58 MB | `943d58dc08779995201a9d76b8635ea5150490e69b2173dbfc7eb76067b28d82` | PASS | 18,527 `.json`, 2 `.txt` (3.30 GB uncomp.) |
| `all_female_json.zip` | 21,562,032 | 20.56 MB | `a1cf4deeaed8dcfd5717f189a3647b11ba6ef3e55e13d520b12a4f96806d219a` | PASS | 4,714 `.json`, 2 `.txt` (468.68 MB uncomp.) |
| `icc_mens_cricket_world_cup_csv.zip` | 1,411,483 | 1.35 MB | `5ae515c6bfba16a98c83d60fdab103a0b6649076978fea956cf4614648c3f6d3` | PASS | 265 `.csv`, 2 `.txt` (11.48 MB uncomp.) |
| `people.csv` | 1,187,398 | 1.13 MB | `3926fec53340ed8539ba98b420f907ab5e8aced21e8a61138d313adc1ed8a42b` | N/A | 18,698 data rows |
| `names.csv` | 162,471 | 158.66 KB | `cde5292c15be1cf03e0b366875b5aa2e23c29283ca9d368bb0f768ea85761fb1` | N/A | 7,551 data rows |
| `venues.csv` | 48,722 | 47.58 KB | `e0d4ec19b3789c16d99a24ec743ab7e4a1f839bb7f62a7c9678a13e30de8066e` | N/A | 591 data rows |
| `venue_names.csv` | 12,501 | 12.21 KB | `01e3b9d059f86ba6ee086cdb08d612b96a45f301912e3302e2edb6f79fa11cfd` | N/A | 297 data rows |
| `cricketdata-master.zip` | 3,567,605 | 3.40 MB | `41d5d738c6334acf89f49ed47d29d79041eb230abac7b326309a3124162008e2` | PASS | 67 files (`.r`, `.rda`, `.rds`, docs) |
| `archive (6).zip` | 3,056,420,199 | 2.85 GB | `163568122106d9fa86c1d41711284ce22ae61da45a07c2d30e66482be7a2529d` | PASS | 40 `.mp4` (40/40 valid), 26 `.json`, 1 `.csv` |
| `Videos.zip` | 23,424,048 | 22.34 MB | `c1cada78cc7585812e5b4b60f1e46fde273a6d0ba0246bd4f1b22ffa50098685` | PASS (ZIP only) | 203 `.mp4` (**0/203 valid `ftyp`; zero-filled**; 22.41 GB uncomp.) |
| `JSON.zip` | 1,769,495 | 1.69 MB | `fb0ff8bc6ccfe59f4804c16efeb1e13127730c7b00f628fcb5087c0394dd58f8` | PASS | 203 VIA `.json` files |
| `Ball-Player.v2i.yolov8.zip` | 138,682,233 | 132.26 MB | `5cdc667e83140e978b4d8dd7c05122df01174a0abfd0b7f192e16174605e1910` | PASS | 1,001 `.jpg`, 1,003 `.txt`, 1 `.yaml` |
| `CRICKET_VISION_AI.v1-d1_version.yolov8.zip` | 546,772,657 | 521.44 MB | `69adcc11dc83c9b0c49fb9a530d907da1be765a547321bc7a66b10c18e416d5c` | PASS | 7,849 `.jpg`, 7,851 `.txt`, 1 `.yaml` |
| `Cric360-Dataset-main.zip` | 579,897 | 566.31 KB | `8f7f77e4fbdf56e1db7864dd1c8086ebf7f044143f65526a38de107d15849139` | PASS | Repo + CSV metadata + 3 sample images only |
| `CricShot10k-main.zip` | 25,421 | 24.83 KB | `039e4dbc2f07905363369705dc983bfc21ed9e337624f3dac4633b1f2f0b30c1` | PASS | 6 `.ipynb`, 1 `.md` (code only) |
| `Cricket-Bowling-Biomechanics-main.zip` | 12,802 | 12.50 KB | `eb69f408b2b6a2f52a7e5f2b5d079a499087fb634af7c78d40d85554764be48a` | PASS | 7 `.py`, `requirements.txt`, `.md` (code only) |
| `Cricket-Excited-Actions-Benchmark-main.zip` | 1,958 | 1.91 KB | `0d8f3a57ef3186d59188163229c614954ac02d8d4280c87eb96fa739ff0ae247` | PASS | `README.md` only |
| `CricBench/` | 895,444,490 | 853.96 MB | Folder | Verified | 287 valid `.mp4` (287/287 `ftyp`), `dev.jsonl` (217), `test.jsonl` (46), `metadata.csv`, `.cache/` |
| `Dataset Attributes.md` & `README (1).md` | 4,718 & 2,741 | 4.61 KB & 2.68 KB | `22f19806...` & `44fcfaf1...` | N/A | UJ-AQA docs (claim 8,182 / 8,540 clips) |
| **AICrix (Parquet)** | — | — | — | **MISSING** | Not found anywhere in workspace |

---

## 3. Overlap, Registry Matching & Data Leakage Findings

1. **Cricsheet Overlap:**
   - `ipl_json.zip` and `ipl_json (1).zip` are 100% SHA-256 identical.
   - `1,243 / 1,243` (100.00%) IPL matches exist inside `all_male_json.zip` with exact CRC-32 and byte-size match.
   - `265 / 265` (100.00%) World Cup CSV matches exist inside `all_male_json.zip`.
   - `all_male_json.zip` and `all_female_json.zip` have `0` overlap.
2. **IPL Entity Matching (`1,243` matches, seasons `2007/08`–`2026`):**
   - **Players:** `964` unique player IDs (`966` display names; `3` IDs have 2 names: `21d4e29b`, `12314277`, `d7423da1`). **`964 / 964` (100.00%)** match `people.csv`; `629 / 964` (65.25%) appear in `names.csv`.
   - **Venues:** `41` unique venue strings. **`40 / 41` (97.56%)** match `venues.csv` + `venue_names.csv` (`1,169 / 1,243` matches, 94.05%). `1` unmatched: `'Feroz Shah Kotla, Delhi'` (74 matches).
   - **Teams:** `19` unique team names requiring canonical mapping (e.g., Delhi Daredevils/Capitals, Kings XI/Punjab Kings, RCB Bangalore/Bengaluru, Rising Pune Supergiant/Supergiants).
3. **Roboflow Duplicates & Split Leakage:**
   - `Ball-Player`: `1,001` images, `1,001` unique SHA-256 hashes (`0` internal duplicates; `train/` split only).
   - `CRICKET_VISION_AI`: `7,849` images, **`5,869` unique SHA-256 hashes** (`1,980` internal exact duplicate groups), including **`74` cross-split exact SHA-256 duplicate groups** and **`314` cross-split filename-prefix groups**.
   - Cross-dataset (`Ball-Player` vs `CRICKET_VISION_AI`): `0` exact SHA-256 overlap, `0` filename-prefix overlap.
4. **CricBench Leakage Risk:**
   - `0` `clip_id` overlap between `dev.jsonl` (`217`) and `test.jsonl` (`46`); `24` clips in `videos/` are unannotated.
   - All `287` clips come from **one single T20 match**, with **`75` consecutive frame-boundary pairs** directly adjacent between `dev` and `test` chunks (`chunk_start_end.mp4`). Cannot be used to claim cross-match generalization.
5. **`archive (6).zip` Completeness:**
   - `40` videos and `40` rows in `data_split.csv`, but only `26` JSON files (`14` videos lack JSON annotations). Second filename token `4142385` appears in both `train` (`20221105_4142385_2overs`) and `test` (`20221112_4142385_2overs`) — flagged as uncertain overlap.

---

## 4. Licence Compliance Summary

- **Verified Safe for Academic/Personal Use (with Attribution):**
  - `ipl_json.zip`, `all_male_json.zip`, `all_female_json.zip`, `icc_mens_cricket_world_cup_csv.zip`: `ODC-By`
  - `CricBench`: `Apache 2.0`
  - `Ball-Player`, `CRICKET_VISION_AI`: `CC BY 4.0`
- **Restricted / Conditional:**
  - `cricketdata-master.zip`: `GPL-3` (copyleft; data sourced from ESPNCricinfo/Cricsheet).
  - `Cric360-Dataset-main.zip`: `Apache 2.0` for `grounds`/metadata/code; `games` subset is non-commercial research only (third-party game assets).
  - DeepSportradar (`CC BY-NC-ND 4.0`, if applicable to `archive (6).zip`): Non-commercial and **No Derivatives** (do not redistribute modified/cropped/re-annotated data).
- **LICENCE NOT VERIFIED Locally:** `archive (6).zip`, `JSON.zip` & `Videos.zip` (UJ-AQA), loose CSVs (`people.csv`, `names.csv`, `venues.csv`, `venue_names.csv`), `CricShot10k-main.zip`, `Cricket-Bowling-Biomechanics-main.zip`, `Cricket-Excited-Actions-Benchmark-main.zip`.
- **Missing:** `AICrix` (pending).
