# Universal Multi-Format Cricket Ingestion Report

- **Generated (UTC):** 2026-12-07T13:54:11.300340+00:00
- **Pipeline Version:** 0.3.0-universal
- **Batch Size:** 200 matches per flush
- **Include Domestic:** True

## Table Row Counts

| Table | Output Path | Row Count |
|---|---|---:|
| `matches` | `data/universal/matches.parquet` | 23,241 |
| `teams` | `data/universal/teams.parquet` | 527 |
| `match_teams` | `data/universal/match_teams.parquet` | 46,482 |
| `players` | `data/universal/players.parquet` | 18,698 |
| `player_aliases` | `data/universal/player_aliases.parquet` | 22,920 |
| `venues` | `data/universal/venues.parquet` | 591 |
| `innings` | `data/universal/innings.parquet` | 51,428 |
| `deliveries` | `data/universal/deliveries/ (partitioned)` | 11,739,488 |

## Match Coverage Breakdown

- **Formats:** {"First-Class": 2242, "Hundred": 389, "List-A": 2094, "ODI": 3237, "T20": 8187, "T20I": 6169, "Test": 923}
- **Genders:** {"female": 4714, "male": 18527}
- **Competition Tiers:** {"domestic": 7350, "international": 10852, "major_franchise": 5039}
- **Delivery Partitions (`format_group/gender`):** {"ODI_LA/female": 512271, "ODI_LA/male": 2278918, "T20/female": 840627, "T20/male": 2517554, "Test_FC/female": 46751, "Test_FC/male": 5543367}

## Reconciliation Summary

- **Total Unique Matches Ingested:** 23,241 (duplicates skipped: 0)
- **Total Innings:** 51,428
- **Total Deliveries:** 11,739,488
- **Active Players Seen:** 15,318 (unmatched in `people.csv`: 0)
- **Venues Used:** 543
- **Total Delivery Runs:** 9,481,460
- **Total Penalty Runs (Pre+Post):** 164
- **Total Innings Runs (Reconciled):** 9,481,624
- **Total Extras:** 565,675
- **Total Wickets (incl. multi-wicket deliveries):** 358,978
- **Super Over Innings:** 228
- **D/L Matches:** 1,027

Source hashes and package versions are stored in `data/reports/universal_ingestion_manifest.json`.
