"""End-to-end streaming Universal Multi-Format Cricket Ingestion Pipeline."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import gc
import hashlib
import importlib.metadata
import json
from pathlib import Path
from typing import Any, Optional
import zipfile

from src.config.paths import (
    SOURCE_ALL_FEMALE_ZIP,
    SOURCE_ALL_MALE_ZIP,
    UNIVERSAL_INGESTION_MANIFEST_JSON,
    UNIVERSAL_INGESTION_REPORT,
    UNIVERSAL_TABLES,
    verify_universal_sources,
)
from src.config.universal_mappings import UniversalCanonicalTeam
from src.ingestion.registry_loader import RegistryBundle, load_registries, optional_csv_field
from src.ingestion.universal_parquet_writer import (
    PartitionedDeliveryParquetWriter,
    UniversalParquetTableWriter,
    write_universal_single_table,
)
from src.ingestion.universal_parser import parse_universal_match_json
from src.validation.universal_schemas import (
    UNIVERSAL_PIPELINE_VERSION,
    UniversalPlayerAliasRecord,
    UniversalPlayerRecord,
    UniversalTeamRecord,
    UniversalVenueRecord,
)

DEFAULT_UNIVERSAL_BATCH_SIZE = 200


def _sha256_streaming(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    """Compute SHA-256 digest without loading large archives into RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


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


def _build_universal_team_records(
    team_meta_by_id: dict[str, UniversalCanonicalTeam],
    raw_names_by_id: dict[str, set[str]],
) -> list[UniversalTeamRecord]:
    """Build canonical gender-aware team records preserving all raw team names."""
    return [
        UniversalTeamRecord(
            team_id=tid,
            canonical_team_name=meta.canonical_name,
            raw_team_names=sorted(raw_names_by_id[tid]),
            gender=meta.gender,
            team_type=meta.team_type,
            is_active=meta.is_active,
        )
        for tid, meta in sorted(team_meta_by_id.items())
    ]


def _build_universal_player_records(
    registries: RegistryBundle,
    ipl_player_ids: set[str],
    male_player_ids: set[str],
    female_player_ids: set[str],
    intl_player_ids: set[str],
) -> list[UniversalPlayerRecord]:
    """Build canonical player table from people.csv with format/gender participation flags."""
    records: list[UniversalPlayerRecord] = []
    for row in registries.people_rows:
        pid = row["identifier"]
        records.append(
            UniversalPlayerRecord(
                player_id=pid,
                name=row["name"],
                unique_name=row["unique_name"],
                key_cricinfo=optional_csv_field(row, "key_cricinfo"),
                key_bcci=optional_csv_field(row, "key_bcci"),
                key_cricbuzz=optional_csv_field(row, "key_cricbuzz"),
                is_ipl_player=(pid in ipl_player_ids),
                has_male_matches=(pid in male_player_ids),
                has_female_matches=(pid in female_player_ids),
                has_international_matches=(pid in intl_player_ids),
            )
        )
    return records


def _build_universal_player_alias_records(
    registries: RegistryBundle,
    json_aliases: set[tuple[str, str]],
) -> list[UniversalPlayerAliasRecord]:
    """Combine aliases from names.csv and universal match registry.people dictionaries."""
    seen: set[tuple[str, str, str]] = set()
    records: list[UniversalPlayerAliasRecord] = []

    for pid, alias_name in registries.names_aliases:
        key = (pid, alias_name, "names_csv")
        if key not in seen:
            seen.add(key)
            records.append(
                UniversalPlayerAliasRecord(player_id=pid, alias_name=alias_name, source="names_csv")
            )

    for pid, alias_name in sorted(json_aliases):
        key = (pid, alias_name, "universal_json_registry")
        if key not in seen:
            seen.add(key)
            records.append(
                UniversalPlayerAliasRecord(
                    player_id=pid,
                    alias_name=alias_name,
                    source="universal_json_registry",
                )
            )
    return records


def _build_universal_venue_records(
    registries: RegistryBundle,
    ipl_venue_ids: set[str],
    venue_match_counts: Counter[str],
) -> list[UniversalVenueRecord]:
    """Build canonical venue records preserving all aliases and match counts."""
    records: list[UniversalVenueRecord] = []
    for row in registries.venues_rows:
        vid = row["identifier"]
        records.append(
            UniversalVenueRecord(
                venue_id=vid,
                canonical_venue_name=row["name"],
                unique_name=row["unique_name"],
                key_cricinfo=optional_csv_field(row, "key_cricinfo"),
                raw_aliases=sorted(registries.venue_aliases_by_id.get(vid, [])),
                is_ipl_venue=(vid in ipl_venue_ids),
                match_count=int(venue_match_counts.get(vid, 0)),
            )
        )
    return records


def _write_universal_reports(
    manifest: dict[str, Any],
    manifest_path: Path,
    report_path: Path,
) -> None:
    """Write machine-readable universal manifest JSON and markdown summary report."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    counts = manifest["row_counts"]
    stats = manifest["reconciliation_summary"]
    fmt_counts = manifest["format_counts"]
    gender_counts = manifest["gender_counts"]
    tier_counts = manifest["competition_tier_counts"]
    part_counts = manifest["delivery_partition_counts"]

    lines = [
        "# Universal Multi-Format Cricket Ingestion Report",
        "",
        f"- **Generated (UTC):** {manifest['generated_at_utc']}",
        f"- **Pipeline Version:** {manifest['pipeline_version']}",
        f"- **Batch Size:** {manifest['batch_size']} matches per flush",
        f"- **Include Domestic:** {manifest['include_domestic']}",
        "",
        "## Table Row Counts",
        "",
        "| Table | Output Path | Row Count |",
        "|---|---|---:|",
    ]
    for name, cnt in counts.items():
        loc = "data/universal/deliveries/ (partitioned)" if name == "deliveries" else f"data/universal/{name}.parquet"
        lines.append(f"| `{name}` | `{loc}` | {cnt:,} |")

    lines.extend([
        "",
        "## Match Coverage Breakdown",
        "",
        f"- **Formats:** {json.dumps(fmt_counts)}",
        f"- **Genders:** {json.dumps(gender_counts)}",
        f"- **Competition Tiers:** {json.dumps(tier_counts)}",
        f"- **Delivery Partitions (`format_group/gender`):** {json.dumps(part_counts)}",
        "",
        "## Reconciliation Summary",
        "",
        f"- **Total Unique Matches Ingested:** {counts['matches']:,} (duplicates skipped: {stats['duplicates_skipped']:,})",
        f"- **Total Innings:** {counts['innings']:,}",
        f"- **Total Deliveries:** {counts['deliveries']:,}",
        f"- **Active Players Seen:** {stats['active_players_count']:,} (unmatched in `people.csv`: {stats['unmatched_players']})",
        f"- **Venues Used:** {stats['active_venues_count']:,}",
        f"- **Total Delivery Runs:** {stats['total_delivery_runs']:,}",
        f"- **Total Penalty Runs (Pre+Post):** {stats['total_penalty_runs']:,}",
        f"- **Total Innings Runs (Reconciled):** {stats['total_innings_runs']:,}",
        f"- **Total Extras:** {stats['total_extras']:,}",
        f"- **Total Wickets (incl. multi-wicket deliveries):** {stats['total_wickets']:,}",
        f"- **Super Over Innings:** {stats['super_over_innings']:,}",
        f"- **D/L Matches:** {stats['dl_matches']:,}",
        "",
        "Source hashes and package versions are stored in `data/reports/universal_ingestion_manifest.json`.",
    ])
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_universal_ingestion(
    batch_size: int = DEFAULT_UNIVERSAL_BATCH_SIZE,
    allow_overwrite: bool = False,
    include_domestic: bool = True,
    zip_paths: Optional[list[Path]] = None,
    output_tables: Optional[dict[str, Path]] = None,
    manifest_path: Optional[Path] = None,
    report_path: Optional[Path] = None,
    registries: Optional[RegistryBundle] = None,
) -> dict[str, Any]:
    """Stream men's & women's multi-format Cricsheet archives into `data/universal/`."""
    sources = verify_universal_sources() if zip_paths is None else {p.stem: p for p in zip_paths}
    archives = zip_paths if zip_paths is not None else [SOURCE_ALL_MALE_ZIP, SOURCE_ALL_FEMALE_ZIP]
    tables = output_tables or UNIVERSAL_TABLES
    out_manifest = manifest_path or UNIVERSAL_INGESTION_MANIFEST_JSON
    out_report = report_path or UNIVERSAL_INGESTION_REPORT

    if not allow_overwrite:
        existing = [
            str(p)
            for name, p in tables.items()
            if (any(p.rglob("*.parquet")) if name == "deliveries" and p.exists() else p.exists())
        ]
        if existing:
            raise FileExistsError(
                f"Existing universal Parquet outputs found (allow_overwrite=False): {existing}"
            )
    else:
        deliv_dir = tables["deliveries"]
        if deliv_dir.exists():
            for old_file in deliv_dir.rglob("*.parquet"):
                old_file.unlink()

    reg_bundle = registries if registries is not None else load_registries()

    seen_match_ids: set[str] = set()
    duplicates_skipped = 0
    domestic_skipped = 0

    team_meta_by_id: dict[str, UniversalCanonicalTeam] = {}
    raw_team_names_by_id: dict[str, set[str]] = defaultdict(set)

    active_player_ids: set[str] = set()
    ipl_player_ids: set[str] = set()
    male_player_ids: set[str] = set()
    female_player_ids: set[str] = set()
    intl_player_ids: set[str] = set()
    json_aliases: set[tuple[str, str]] = set()

    ipl_venue_ids: set[str] = set()
    venue_match_counts: Counter[str] = Counter()

    format_counts: Counter[str] = Counter()
    gender_counts: Counter[str] = Counter()
    tier_counts: Counter[str] = Counter()
    stats: dict[str, int] = defaultdict(int)

    matches_buf = []
    match_teams_buf = []
    innings_buf = []
    deliveries_buf: list[dict[str, Any]] = []

    with (
        UniversalParquetTableWriter("matches", tables["matches"], allow_overwrite) as w_matches,
        UniversalParquetTableWriter("match_teams", tables["match_teams"], allow_overwrite) as w_mt,
        UniversalParquetTableWriter("innings", tables["innings"], allow_overwrite) as w_inn,
        PartitionedDeliveryParquetWriter(tables["deliveries"], allow_overwrite) as w_del,
    ):
        processed_in_batch = 0

        def _flush() -> None:
            if not matches_buf:
                return
            w_matches.write_records(matches_buf)
            w_mt.write_records(match_teams_buf)
            w_inn.write_records(innings_buf)
            w_del.write_delivery_dicts(deliveries_buf)
            matches_buf.clear()
            match_teams_buf.clear()
            innings_buf.clear()
            deliveries_buf.clear()
            gc.collect()

        for archive_path in archives:
            with zipfile.ZipFile(archive_path, "r") as zf:
                json_names = sorted(n for n in zf.namelist() if n.endswith(".json"))
                for member_name in json_names:
                    match_id = Path(member_name).stem
                    if match_id in seen_match_ids:
                        duplicates_skipped += 1
                        continue

                    payload = json.loads(zf.read(member_name))
                    parsed = parse_universal_match_json(
                        match_id,
                        payload,
                        reg_bundle,
                        validate_deliveries=False,
                    )

                    if not include_domestic and parsed.match.is_domestic:
                        seen_match_ids.add(match_id)
                        domestic_skipped += 1
                        continue

                    seen_match_ids.add(match_id)
                    matches_buf.append(parsed.match)
                    match_teams_buf.extend(parsed.match_teams)
                    innings_buf.extend(parsed.innings)
                    deliveries_buf.extend(parsed.deliveries)

                    for t_obj in parsed.teams_resolved:
                        team_meta_by_id[t_obj.team_id] = t_obj
                        raw_team_names_by_id[t_obj.team_id].add(parsed.raw_teams_by_id[t_obj.team_id])

                    venue_match_counts[parsed.venue_id] += 1
                    is_ipl = (
                        parsed.match.gender == "male"
                        and parsed.match.competition == "Indian Premier League"
                    )
                    if is_ipl:
                        ipl_venue_ids.add(parsed.venue_id)

                    for pname, pid in parsed.player_registry.items():
                        active_player_ids.add(pid)
                        json_aliases.add((pid, pname))
                        if is_ipl:
                            ipl_player_ids.add(pid)
                        if parsed.match.gender == "male":
                            male_player_ids.add(pid)
                        elif parsed.match.gender == "female":
                            female_player_ids.add(pid)
                        if parsed.match.is_international:
                            intl_player_ids.add(pid)

                    format_counts[parsed.match.canonical_format] += 1
                    gender_counts[parsed.match.gender] += 1
                    tier_counts[parsed.match.competition_tier] += 1

                    if parsed.match.outcome_method == "D/L":
                        stats["dl_matches"] += 1
                    for inn in parsed.innings:
                        stats["total_delivery_runs"] += inn.delivery_runs
                        stats["total_penalty_runs"] += inn.penalty_runs_pre + inn.penalty_runs_post
                        stats["total_innings_runs"] += inn.total_runs
                        stats["total_extras"] += inn.total_extras
                        stats["total_wickets"] += inn.total_wickets
                        if inn.is_super_over:
                            stats["super_over_innings"] += 1

                    processed_in_batch += 1
                    if processed_in_batch >= batch_size:
                        _flush()
                        processed_in_batch = 0

        _flush()

    unmatched_players = sorted(active_player_ids - set(reg_bundle.people_by_id))
    if unmatched_players:
        raise ValueError(f"Universal player IDs missing from people.csv: {unmatched_players[:10]}")

    team_records = _build_universal_team_records(team_meta_by_id, raw_team_names_by_id)
    player_records = _build_universal_player_records(
        reg_bundle, ipl_player_ids, male_player_ids, female_player_ids, intl_player_ids
    )
    player_alias_records = _build_universal_player_alias_records(reg_bundle, json_aliases)
    venue_records = _build_universal_venue_records(reg_bundle, ipl_venue_ids, venue_match_counts)

    row_counts = {
        "matches": w_matches.row_count,
        "teams": write_universal_single_table(
            "teams", team_records, tables["teams"], allow_overwrite
        ),
        "match_teams": w_mt.row_count,
        "players": write_universal_single_table(
            "players", player_records, tables["players"], allow_overwrite
        ),
        "player_aliases": write_universal_single_table(
            "player_aliases", player_alias_records, tables["player_aliases"], allow_overwrite
        ),
        "venues": write_universal_single_table(
            "venues", venue_records, tables["venues"], allow_overwrite
        ),
        "innings": w_inn.row_count,
        "deliveries": w_del.row_count,
    }

    manifest: dict[str, Any] = {
        "pipeline_version": UNIVERSAL_PIPELINE_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "batch_size": batch_size,
        "include_domestic": include_domestic,
        "source_files": {k: str(v) for k, v in sources.items()},
        "source_hashes_sha256": {k: _sha256_streaming(v) for k, v in sources.items()},
        "package_versions": _collect_package_versions(),
        "row_counts": row_counts,
        "format_counts": dict(sorted(format_counts.items())),
        "gender_counts": dict(sorted(gender_counts.items())),
        "competition_tier_counts": dict(sorted(tier_counts.items())),
        "delivery_partition_counts": dict(sorted(w_del.partition_counts.items())),
        "reconciliation_summary": {
            "active_players_count": len(active_player_ids),
            "ipl_players_count": len(ipl_player_ids),
            "male_players_count": len(male_player_ids),
            "female_players_count": len(female_player_ids),
            "international_players_count": len(intl_player_ids),
            "unmatched_players": len(unmatched_players),
            "active_venues_count": len(venue_match_counts),
            "ipl_venues_count": len(ipl_venue_ids),
            "duplicates_skipped": duplicates_skipped,
            "domestic_skipped": domestic_skipped,
            "total_delivery_runs": stats["total_delivery_runs"],
            "total_penalty_runs": stats["total_penalty_runs"],
            "total_innings_runs": stats["total_innings_runs"],
            "total_extras": stats["total_extras"],
            "total_wickets": stats["total_wickets"],
            "super_over_innings": stats["super_over_innings"],
            "dl_matches": stats["dl_matches"],
        },
    }
    _write_universal_reports(manifest, out_manifest, out_report)
    return manifest


if __name__ == "__main__":
    result = run_universal_ingestion()
    print(json.dumps(result["row_counts"], indent=2))
