# Phase 2 IPL Canonical Ingestion Report

- **Generated (UTC):** 2026-12-03T15:43:38.694457+00:00
- **Pipeline Version:** 0.2.0-phase2
- **Batch Size:** 100 matches per flush

## Table Row Counts

| Table | Output File | Row Count |
|---|---|---:|
| `matches` | `data/processed/matches.parquet` | 1,243 |
| `teams` | `data/processed/teams.parquet` | 15 |
| `match_teams` | `data/processed/match_teams.parquet` | 2,486 |
| `players` | `data/processed/players.parquet` | 18,698 |
| `player_aliases` | `data/processed/player_aliases.parquet` | 8,518 |
| `venues` | `data/processed/venues.parquet` | 591 |
| `innings` | `data/processed/innings.parquet` | 2,514 |
| `deliveries` | `data/processed/deliveries.parquet` | 295,732 |

## Totals & Edge-Case Summary

- **Total IPL Matches Processed:** 1,243
- **Total Innings:** 2,514
- **Total Deliveries:** 295,732
- **IPL Players Matched in `people.csv`:** 964 (unmatched: 0)
- **Total Runs Across All Deliveries:** 401,738
- **Total Extras Across All Deliveries:** 20,209
- **Total Wickets Across All Deliveries:** 14,705
- **Super Over Innings:** 34
- **D/L Matches:** 23

Source hashes and package versions are stored in `data/reports/ingestion_manifest.json`.
