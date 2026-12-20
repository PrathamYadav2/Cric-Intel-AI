# Database Schema

Logical proposal only. Final fields must follow inspection of actual source schemas.

```mermaid
erDiagram
 TEAM ||--o{ MATCH_TEAM : participates
 MATCH ||--o{ MATCH_TEAM : has
 MATCH ||--o{ INNINGS : contains
 INNINGS ||--o{ DELIVERY : contains
 PLAYER ||--o{ DELIVERY : batter
 PLAYER ||--o{ DELIVERY : bowler
 VENUE ||--o{ MATCH : hosts
 USER ||--o{ PRACTICE_SESSION : records
```

## Proposed tables
- `matches`: match ID, source ID, competition, season, date, venue, format, result.
- `teams`: canonical team ID/name; aliases stored separately.
- `match_teams`: match/team participation.
- `players`: canonical player ID/name and metadata references.
- `player_aliases`: source-specific IDs and names.
- `venues`: canonical venue identity and verified location.
- `innings`: match, innings number and batting team.
- `deliveries`: innings, sequence, batter, bowler, runs, extras, dismissal and raw source reference.
- `video_assets`: source, relative path, duration, frame rate and licence reference.
- `annotations`: asset, task, label, frame/time range and annotation source.
- `model_runs`: model version, dataset manifest, code revision, parameters and metrics.
- `practice_sessions` / `practice_entries`: user-owned training records.

Use PostgreSQL for relational application data and Parquet for analytical tables. Keep large media in file/object storage, not database blobs. Preserve source lineage and apply user-level access controls.
