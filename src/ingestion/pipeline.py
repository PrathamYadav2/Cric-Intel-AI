"""End-to-end streaming IPL canonical data pipeline orchestrator."""

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import zipfile

from src.config.mappings import TEAM_CANONICAL_MAP
from src.config.paths import (
    INGESTION_MANIFEST_JSON,
    PHASE2_INGESTION_REPORT,
    PROCESSED_TABLES,
    SOURCE_IPL_ZIP,
    verify_required_sources,
)
from src.ingestion.ipl_parser import parse_match_json
from src.ingestion.parquet_writer import StreamingParquetTableWriter, write_single_table
from src.ingestion.registry_loader import RegistryBundle, load_registries, optional_csv_field
from src.validation.schemas import (
    PIPELINE_VERSION,
    PlayerAliasRecord,
    PlayerRecord,
    TeamRecord,
    VenueRecord,
)

DEFAULT_BATCH_SIZE = 100


def _sha256_streaming(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    """Compute SHA-256 digest without loading large archives into RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _build_team_records() -> list[TeamRecord]:
    """Build canonical franchise records preserving all historical raw team names."""
    grouped: dict[str, dict[str, object]] = {}
    for raw_name, canonical in TEAM_CANONICAL_MAP.items():
        entry = grouped.setdefault(
            canonical.team_id,
            {
                "canonical_team_name": canonical.canonical_name,
                "raw_team_names": [],
                "is_active": canonical.is_active,
            },
        )
        raw_list: list[str] = entry["raw_team_names"]  # type: ignore[assignment]
        raw_list.append(raw_name)

    return [
        TeamRecord(
            team_id=team_id,
            canonical_team_name=str(meta["canonical_team_name"]),
            raw_team_names=sorted(meta["raw_team_names"]),  # type: ignore[arg-type]
            is_active=bool(meta["is_active"]),
        )
        for team_id, meta in sorted(grouped.items())
    ]


def _build_player_records(
    registries: RegistryBundle,
    ipl_player_ids: set[str],
) -> list[PlayerRecord]:
    """Build canonical player table from people.csv with IPL participation flag."""
    records: list[PlayerRecord] = []
    for row in registries.people_rows:
        pid = row["identifier"]
        records.append(
            PlayerRecord(
                player_id=pid,
                name=row["name"],
                unique_name=row["unique_name"],
                key_cricinfo=optional_csv_field(row, "key_cricinfo"),
                key_bcci=optional_csv_field(row, "key_bcci"),
                key_cricbuzz=optional_csv_field(row, "key_cricbuzz"),
                is_ipl_player=(pid in ipl_player_ids),
            )
        )
    return records


def _build_player_alias_records(
    registries: RegistryBundle,
    ipl_aliases: set[tuple[str, str]],
) -> list[PlayerAliasRecord]:
    """Combine aliases from names.csv and IPL match registry.people dictionaries."""
    seen: set[tuple[str, str, str]] = set()
    records: list[PlayerAliasRecord] = []

    for pid, alias_name in registries.names_aliases:
        key = (pid, alias_name, "names_csv")
        if key not in seen:
            seen.add(key)
            records.append(PlayerAliasRecord(player_id=pid, alias_name=alias_name, source="names_csv"))

    for pid, alias_name in sorted(ipl_aliases):
        key = (pid, alias_name, "ipl_json_registry")
        if key not in seen:
            seen.add(key)
            records.append(
                PlayerAliasRecord(player_id=pid, alias_name=alias_name, source="ipl_json_registry")
            )
    return records


def _build_venue_records(
    registries: RegistryBundle,
    ipl_venue_ids: set[str],
) -> list[VenueRecord]:
    """Build canonical venue records preserving all known stadium aliases."""
    records: list[VenueRecord] = []
    for row in registries.venues_rows:
        vid = row["identifier"]
        records.append(
            VenueRecord(
                venue_id=vid,
                canonical_venue_name=row["name"],
                unique_name=row["unique_name"],
                key_cricinfo=optional_csv_field(row, "key_cricinfo"),
                raw_aliases=sorted(registries.venue_aliases_by_id.get(vid, [])),
                is_ipl_venue=(vid in ipl_venue_ids),
            )
        )
    return records


def _collect_package_versions() -> dict[str, str]:
    """Record installed versions of core packages for provenance."""
    packages = ["pandas", "numpy", "pyarrow", "pydantic", "pytest"]
    versions: dict[str, str] = {}
    for pkg in packages:
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = "not_installed"
    return versions


def _write_reports(
    manifest: dict[str, object],
    manifest_path: Path,
    report_path: Path,
) -> None:
    """Write machine-readable ingestion manifest JSON and human-readable markdown report."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    counts = manifest["row_counts"]  # type: ignore[assignment]
    stats = manifest["reconciliation_summary"]  # type: ignore[assignment]
    lines = [
        "# Phase 2 IPL Canonical Ingestion Report",
        "",
        f"- **Generated (UTC):** {manifest['generated_at_utc']}",
        f"- **Pipeline Version:** {manifest['pipeline_version']}",
        f"- **Batch Size:** {manifest['batch_size']} matches per flush",
        "",
        "## Table Row Counts",
        "",
        "| Table | Output File | Row Count |",
        "|---|---|---:|",
    ]
    for name, cnt in counts.items():  # type: ignore[union-attr]
        lines.append(f"| `{name}` | `data/processed/{name}.parquet` | {cnt:,} |")

    lines.extend([
        "",
        "## Totals & Edge-Case Summary",
        "",
        f"- **Total IPL Matches Processed:** {counts['matches']:,}",
        f"- **Total Innings:** {counts['innings']:,}",
        f"- **Total Deliveries:** {counts['deliveries']:,}",
        f"- **IPL Players Matched in `people.csv`:** {stats['ipl_players_count']:,} (unmatched: {stats['unmatched_ipl_players']})",
        f"- **Total Runs Across All Deliveries:** {stats['total_runs']:,}",
        f"- **Total Extras Across All Deliveries:** {stats['total_extras']:,}",
        f"- **Total Wickets Across All Deliveries:** {stats['total_wickets']:,}",
        f"- **Super Over Innings:** {stats['super_over_innings']:,}",
        f"- **D/L Matches:** {stats['dl_matches']:,}",
        "",
        "Source hashes and package versions are stored in `data/reports/ingestion_manifest.json`.",
    ])
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_ipl_ingestion(
    batch_size: int = DEFAULT_BATCH_SIZE,
    allow_overwrite: bool = False,
) -> dict[str, object]:
    """Execute the streaming IPL canonical pipeline and return the ingestion manifest."""
    sources = verify_required_sources()

    if not allow_overwrite:
        existing = [str(p) for p in PROCESSED_TABLES.values() if p.exists()]
        if existing:
            raise FileExistsError(
                f"Existing processed Parquet files found (allow_overwrite=False): {existing}"
            )

    registries = load_registries()
    ipl_player_ids: set[str] = set()
    ipl_aliases: set[tuple[str, str]] = set()
    ipl_venue_ids: set[str] = set()
    stats: dict[str, int] = defaultdict(int)

    matches_buf = []
    match_teams_buf = []
    innings_buf = []
    deliveries_buf = []

    with (
        StreamingParquetTableWriter("matches", PROCESSED_TABLES["matches"], allow_overwrite) as w_matches,
        StreamingParquetTableWriter("match_teams", PROCESSED_TABLES["match_teams"], allow_overwrite) as w_mt,
        StreamingParquetTableWriter("innings", PROCESSED_TABLES["innings"], allow_overwrite) as w_inn,
        StreamingParquetTableWriter("deliveries", PROCESSED_TABLES["deliveries"], allow_overwrite) as w_del,
        zipfile.ZipFile(SOURCE_IPL_ZIP, "r") as zf,
    ):
        json_names = sorted(n for n in zf.namelist() if n.endswith(".json"))
        for idx, member_name in enumerate(json_names, start=1):
            match_id = Path(member_name).stem
            payload = json.loads(zf.read(member_name))
            parsed = parse_match_json(match_id, payload, registries)

            matches_buf.append(parsed.match)
            match_teams_buf.extend(parsed.match_teams)
            innings_buf.extend(parsed.innings)
            deliveries_buf.extend(parsed.deliveries)

            ipl_venue_ids.add(parsed.venue_id)
            for pname, pid in parsed.player_registry.items():
                ipl_player_ids.add(pid)
                ipl_aliases.add((pid, pname))

            if parsed.match.outcome_method == "D/L":
                stats["dl_matches"] += 1
            for inn in parsed.innings:
                stats["total_runs"] += inn.total_runs
                stats["total_extras"] += inn.total_extras
                stats["total_wickets"] += inn.total_wickets
                if inn.is_super_over:
                    stats["super_over_innings"] += 1

            if idx % batch_size == 0:
                w_matches.write_records(matches_buf)
                w_mt.write_records(match_teams_buf)
                w_inn.write_records(innings_buf)
                w_del.write_records(deliveries_buf)
                matches_buf.clear()
                match_teams_buf.clear()
                innings_buf.clear()
                deliveries_buf.clear()

        if matches_buf:
            w_matches.write_records(matches_buf)
            w_mt.write_records(match_teams_buf)
            w_inn.write_records(innings_buf)
            w_del.write_records(deliveries_buf)

    unmatched_players = sorted(ipl_player_ids - set(registries.people_by_id))
    if unmatched_players:
        raise ValueError(f"IPL player IDs missing from people.csv: {unmatched_players[:10]}")

    team_records = _build_team_records()
    player_records = _build_player_records(registries, ipl_player_ids)
    player_alias_records = _build_player_alias_records(registries, ipl_aliases)
    venue_records = _build_venue_records(registries, ipl_venue_ids)

    row_counts = {
        "matches": w_matches.row_count,
        "teams": write_single_table("teams", team_records, PROCESSED_TABLES["teams"], allow_overwrite),
        "match_teams": w_mt.row_count,
        "players": write_single_table("players", player_records, PROCESSED_TABLES["players"], allow_overwrite),
        "player_aliases": write_single_table(
            "player_aliases", player_alias_records, PROCESSED_TABLES["player_aliases"], allow_overwrite
        ),
        "venues": write_single_table("venues", venue_records, PROCESSED_TABLES["venues"], allow_overwrite),
        "innings": w_inn.row_count,
        "deliveries": w_del.row_count,
    }

    manifest: dict[str, object] = {
        "pipeline_version": PIPELINE_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "batch_size": batch_size,
        "source_files": {k: str(v) for k, v in sources.items()},
        "source_hashes_sha256": {k: _sha256_streaming(v) for k, v in sources.items()},
        "package_versions": _collect_package_versions(),
        "row_counts": row_counts,
        "reconciliation_summary": {
            "ipl_players_count": len(ipl_player_ids),
            "unmatched_ipl_players": len(unmatched_players),
            "ipl_venues_count": len(ipl_venue_ids),
            "total_runs": stats["total_runs"],
            "total_extras": stats["total_extras"],
            "total_wickets": stats["total_wickets"],
            "super_over_innings": stats["super_over_innings"],
            "dl_matches": stats["dl_matches"],
        },
    }
    _write_reports(manifest, INGESTION_MANIFEST_JSON, PHASE2_INGESTION_REPORT)
    return manifest


if __name__ == "__main__":
    result = run_ipl_ingestion()
    print(json.dumps(result["row_counts"], indent=2))
