# Data Pipeline

## Principles
Preserve raw sources, validate before transforming, keep raw/staging/processed/features separate, retain lineage, and make ingestion repeatable.

```mermaid
flowchart TD
 A[Downloaded file] --> B[Register source and checksum]
 B --> C[Archive integrity check]
 C --> D[Schema and content profiling]
 D --> E{Pass?}
 E -- No --> F[Quarantine and issue report]
 E -- Yes --> G[Parse and standardise]
 G --> H[Canonical entities]
 H --> I[Quality checks]
 I --> J[Curated tables]
 J --> K[Feature generation]
 K --> L[Analytics and model datasets]
```

## Storage zones
- `data/raw/`: original archives, preserved.
- `data/staging/`: extracted/intermediate files.
- `data/processed/`: validated canonical tables.
- `data/features/`: derived features.
- `data/reports/`: profiling and validation reports.
- `data/quarantine/`: failed or uncertain files/records.

## Source handling
- **Cricsheet:** inspect JSON structure, innings, deliveries, extras, dismissals, identifiers and dates before building canonical tables.
- **Player metadata RDA:** inspect object names and structure; preserve RDA original before conversion.
- **UJ-AQA / CricShot10k / CricBench:** inspect media formats, labels, splits, clip IDs, frame rates and overlap; avoid match-level leakage.
- **DeepSportradar Bowl Release:** inspect exact licence and annotations. Previously reported CC BY-NC-ND 4.0; verify downloaded copy and do not assume derivatives/commercial use are allowed.
- **Roboflow exports:** inspect `data.yaml`, class names, split counts, bounding boxes and duplicate images.
- **AICrix:** inspect Parquet schemas and compare match IDs/content with Cricsheet; may overlap.
- **Cric-360 GitHub ZIP:** inspect README, actual files and licence. Do not assume it is the same as a gated Hugging Face release.

## Quality checks
Required fields/types, duplicate IDs, valid event ordering, player/team references, plausible values, missingness, annotation references, bounding-box bounds and split leakage.

Each run should emit a source manifest, validation report, counts, rejected-item report, output tables and transformation version.
