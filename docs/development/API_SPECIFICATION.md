# API Specification

Base path: `/api/v1`. OpenAPI 3.1.0, JSON responses (`{data, meta, provenance}`), standardized errors (`{error: {code, message, details}}`), pagination, validated format/gender/competition filters, stable canonical IDs, and zero local path leakage.

## Scope & Universal Filters

All analytical, explorer, explainer, and coaching endpoints preserve backward-compatible IPL defaults (`scope="ipl"`) when no universal filter is passed, and query the partitioned multi-format universal store (`data/universal/`, `0.3.0-universal`) when `scope="universal"` or any universal filter is provided:

- `scope`: `"ipl"` | `"universal"`
- `canonical_format`: `"Test"` | `"First-Class"` | `"ODI"` | `"List-A"` | `"T20I"` | `"T20"` | `"Hundred"`
- `format_group`: `"T20"` | `"ODI_LA"` | `"Test_FC"`
- `gender`: `"male"` | `"female"`
- `competition`: Exact competition/league/tournament name (discovered via `/competitions`)
- `competition_tier`: `"international"` | `"major_franchise"` | `"domestic"`
- `team_type`: `"international"` | `"club"`
- `include_domestic`: `true` | `false`
- `phase`: `"powerplay"`, `"middle"`, `"death"`, `"shortened_post_powerplay"`, `"super_over"`, `"new_ball"`, `"middle_overs"`, `"late_innings"`

Conflicting filter combinations (e.g., `scope="ipl"` with `canonical_format="Test"`, or `canonical_format="Test"` with `phase="death"`) return `HTTP 400` with explicit error codes.

## Endpoint Summary

| Group | Method | Endpoint | Purpose |
|---|---|---|---|
| **Health** | `GET` | `/health` | IPL & Universal Parquet + SQLite health status |
| **Discovery** | `GET` | `/formats` | Discover formats, genders, and match counts |
| | `GET` | `/genders` | Discover men's & women's cricket coverage |
| | `GET` | `/competitions` | Discover all leagues, World Cups & tournaments |
| | `GET` | `/seasons` | Discover seasons under IPL or universal scope |
| **Matches & Scorecards** | `GET` | `/matches` | Search & paginate matches with format/competition filters |
| | `GET` | `/matches/{match_id}` | Match metadata (auto-resolves IPL & universal) |
| | `GET` | `/matches/{match_id}/scorecard` | Reconciled multi-innings scorecard (supports 5-ball Hundred, Test penalty runs, multi-wickets) |
| **Players (Cricket DNA)** | `GET` | `/players` | Search players by name/alias, gender, IPL & international flags |
| | `GET` | `/players/{player_id}` | Cricket DNA profile with optional per-format `format_breakdown` (`venue_id` & `opponent_team_id` supported) |
| | `GET` | `/players/{player_id}/batting` | Format/competition/phase/venue/opponent-filtered batting analytics |
| | `GET` | `/players/{player_id}/bowling` | Format/competition/phase/venue/opponent-filtered bowling analytics (5-ball Hundred aware) |
| | `GET` | `/players/{player_id}/dna/batting` | Phase D.2 structured Batting DNA (scoring profile, shot distribution, boundary vs running, format-aware phases & start-to-finish pacing, dispersion/consistency/streaks, unsupported disclosures) |
| | `GET` | `/players/{player_id}/dna/bowling` | Phase D.2 structured Bowling DNA (extras separation, 5-ball Hundred overs/maidens, boundary concession, format phases, spell economy dispersion, haul frequencies, best figures, Test/FC multi-innings splits) |
| | `GET` | `/players/{player_id}/dna/pressure` | Phase D.3 Pressure DNA (chasing vs batting first, target defense, high asking RRR, close matches, knockouts/later innings, final overs, sample-gated heuristic pressure tags) |
| | `GET` | `/players/{player_id}/dna/opposition` | Phase D.3 Opposition DNA (format-isolated batting/bowling/consistency splits grouped strictly by canonical `team_id`, preserving rebrands like `dc`) |
| | `GET` | `/players/{player_id}/dna/venues` | Phase D.3 Venue DNA (format-isolated batting/bowling/consistency splits grouped strictly by canonical `venue_id`) |
| | `GET` | `/players/{player_id}/dna/evolution` | Phase D.3 Career Evolution (chronological year-wise & season-wise batting/bowling progression and recent-vs-career deltas per format) |
| | `GET` | `/players/{player_id}/dna/archetypes` | Phase D.3 Player Archetypes (transparent format-aware heuristic role classifications with supporting metrics and sample thresholds) |
| | `GET` | `/players/{player_id}/dna/similarity` | Phase D.3 Player Similarity (Z-score normalized peer similarity within same format, gender, and role with per-feature match contributions) |
| **Teams, Venues & Matchups** | `GET` | `/teams` | Team records with explicit win/draw/Super Over denominators |
| | `GET` | `/teams/head-to-head` | Team H2H across IPL or universal formats |
| | `GET` | `/teams/{team_id}` | Single team record |
| | `GET` | `/teams/{team_id}/phases` | Team phase batting RR & bowling economy |
| | `GET` | `/venues` | Format-aware venue scoring & chasing/draw bias |
| | `GET` | `/venues/{venue_id}` | Single venue stats |
| | `GET` | `/venues/{venue_id}/phases` | Venue phase scoring & wicket rates |
| | `GET` | `/matchups` | Batter-vs-bowler H2H with format-aware sample warnings |
| **Decision Explainer** | `POST` | `/explainer/player` | Format-aware rule-based player explanation |
| | `POST` | `/explainer/matchup` | Format-aware matchup explanation |
| | `POST` | `/explainer/team` | Format-aware team/draw/phase explanation |
| | `POST` | `/explainer/venue` | Format-aware venue conditions explanation |
| | `POST` | `/explainer/strategy` | Strategy plan explanation linked to IPL/universal context |
| **Personal Coach** | `GET` | `/coaching/drills` | Curated drills (`skill_category`, `phase`, `format_focus`) |
| | `GET` | `/coaching/progress` | SQLite practice & goal summary (`sessions_by_format`) |
| | `GET` | `/coaching/player/{player_id}` | Format-aware batting & bowling skill recommendations |
| | `GET` | `/coaching/player/{player_id}/batting` | Format-aware batting coaching |
| | `GET` | `/coaching/player/{player_id}/bowling` | Format-aware bowling coaching |
| **Practice Tracker** | `POST/GET/PUT/DELETE` | `/practice/sessions`, `/entries`, `/goals`, `/export` | SQLite CRUD with optional `match_format` tag |
| **Strategy Lab** | `POST/GET/PUT/DELETE` | `/strategy/plans`, `/export` | SQLite tactical plans filterable by `match_format` |
| **Predictive & Simulator** | `POST` | `/simulations/what-if` | Format-aware What-If match simulator (T20, ODI/List-A, 5-ball Hundred, Test/FC 3-class win/loss/draw; statistical estimate + baseline vs counterfactual delta) |
| | `GET` | `/models` | Registered `model_runs` list filterable by `format_group`, `gender`, `task_type`, `status`, `active_only` |
| | `GET` | `/models/{model_id}` | Detailed model provenance, hyperparameters, held-out backtest metrics & limitations |
