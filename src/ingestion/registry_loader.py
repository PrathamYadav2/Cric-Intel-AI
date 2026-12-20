"""Read-only loader for Cricsheet CSV player and venue registries."""

import csv
from dataclasses import dataclass
from pathlib import Path

from src.config.mappings import VENUE_ALIAS_OVERRIDES, resolve_venue_id
from src.config.paths import (
    SOURCE_NAMES_CSV,
    SOURCE_PEOPLE_CSV,
    SOURCE_VENUE_NAMES_CSV,
    SOURCE_VENUES_CSV,
)


@dataclass
class RegistryBundle:
    """In-memory lookup structures built from Cricsheet registry CSVs."""

    people_rows: list[dict[str, str]]
    people_by_id: dict[str, dict[str, str]]
    names_aliases: list[tuple[str, str]]
    venues_rows: list[dict[str, str]]
    venue_aliases_by_id: dict[str, list[str]]
    venue_name_to_id: dict[str, str]


def _clean_optional(value: str) -> str | None:
    """Convert empty CSV string values to None without stripping meaningful text."""
    return value if value != "" else None


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read a UTF-8 CSV file as a list of string dictionaries."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_registries(
    people_path: Path = SOURCE_PEOPLE_CSV,
    names_path: Path = SOURCE_NAMES_CSV,
    venues_path: Path = SOURCE_VENUES_CSV,
    venue_names_path: Path = SOURCE_VENUE_NAMES_CSV,
) -> RegistryBundle:
    """Load all four Cricsheet CSV registries in read-only mode."""
    people_rows = _read_csv_rows(people_path)
    people_by_id: dict[str, dict[str, str]] = {}
    for row in people_rows:
        pid = row["identifier"]
        if pid in people_by_id:
            raise ValueError(f"Duplicate player identifier in people.csv: {pid}")
        people_by_id[pid] = row

    names_rows = _read_csv_rows(names_path)
    names_aliases = [(row["identifier"], row["name"]) for row in names_rows]

    venues_rows = _read_csv_rows(venues_path)
    venue_name_to_id: dict[str, str] = {}
    venue_aliases_by_id: dict[str, list[str]] = {}

    for row in venues_rows:
        vid = row["identifier"]
        venue_aliases_by_id.setdefault(vid, [])
        for col in ("name", "unique_name"):
            vname = row[col]
            if vname:
                venue_name_to_id[vname] = vid
                if vname not in venue_aliases_by_id[vid]:
                    venue_aliases_by_id[vid].append(vname)

    for row in _read_csv_rows(venue_names_path):
        vid = row["identifier"]
        alias = row["name"]
        venue_name_to_id[alias] = vid
        venue_aliases_by_id.setdefault(vid, [])
        if alias not in venue_aliases_by_id[vid]:
            venue_aliases_by_id[vid].append(alias)

    for raw_alias, vid in VENUE_ALIAS_OVERRIDES.items():
        if vid not in venue_aliases_by_id:
            raise ValueError(f"Venue override points to unknown venue_id: {vid}")
        if raw_alias not in venue_aliases_by_id[vid]:
            venue_aliases_by_id[vid].append(raw_alias)

    return RegistryBundle(
        people_rows=people_rows,
        people_by_id=people_by_id,
        names_aliases=names_aliases,
        venues_rows=venues_rows,
        venue_aliases_by_id=venue_aliases_by_id,
        venue_name_to_id=venue_name_to_id,
    )


def resolve_match_venue(raw_venue_name: str, registries: RegistryBundle) -> str:
    """Resolve an IPL JSON venue string to canonical Cricsheet venue_id."""
    return resolve_venue_id(raw_venue_name, registries.venue_name_to_id)


def optional_csv_field(row: dict[str, str], key: str) -> str | None:
    """Return an optional field from a CSV row as None when empty."""
    return _clean_optional(row.get(key, ""))
