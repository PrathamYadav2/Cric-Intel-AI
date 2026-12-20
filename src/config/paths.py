"""Canonical filesystem paths for CricIntel AI data engineering pipelines."""

from pathlib import Path

# Project root: CricIntel-AI/
PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
# Parent workspace containing original read-only downloaded datasets
WORKSPACE_ROOT: Path = PROJECT_ROOT.parent

# Original read-only source files (never modified, moved, or deleted)
SOURCE_IPL_ZIP: Path = WORKSPACE_ROOT / "ipl_json.zip"
SOURCE_ALL_MALE_ZIP: Path = WORKSPACE_ROOT / "all_male_json.zip"
SOURCE_ALL_FEMALE_ZIP: Path = WORKSPACE_ROOT / "all_female_json.zip"
SOURCE_PEOPLE_CSV: Path = WORKSPACE_ROOT / "people.csv"
SOURCE_NAMES_CSV: Path = WORKSPACE_ROOT / "names.csv"
SOURCE_VENUES_CSV: Path = WORKSPACE_ROOT / "venues.csv"
SOURCE_VENUE_NAMES_CSV: Path = WORKSPACE_ROOT / "venue_names.csv"

REQUIRED_SOURCE_FILES: dict[str, Path] = {
    "ipl_json_zip": SOURCE_IPL_ZIP,
    "people_csv": SOURCE_PEOPLE_CSV,
    "names_csv": SOURCE_NAMES_CSV,
    "venues_csv": SOURCE_VENUES_CSV,
    "venue_names_csv": SOURCE_VENUE_NAMES_CSV,
}

UNIVERSAL_SOURCE_FILES: dict[str, Path] = {
    "all_male_json_zip": SOURCE_ALL_MALE_ZIP,
    "all_female_json_zip": SOURCE_ALL_FEMALE_ZIP,
    "people_csv": SOURCE_PEOPLE_CSV,
    "names_csv": SOURCE_NAMES_CSV,
    "venues_csv": SOURCE_VENUES_CSV,
    "venue_names_csv": SOURCE_VENUE_NAMES_CSV,
}

# Project internal data zones
DATA_DIR: Path = PROJECT_ROOT / "data"
DATA_RAW_DIR: Path = DATA_DIR / "raw"
DATA_STAGING_DIR: Path = DATA_DIR / "staging"
DATA_PROCESSED_DIR: Path = DATA_DIR / "processed"
DATA_UNIVERSAL_DIR: Path = DATA_DIR / "universal"
DATA_FEATURES_DIR: Path = DATA_DIR / "features"
DATA_MODELS_DIR: Path = DATA_DIR / "models"
DATA_QUARANTINE_DIR: Path = DATA_DIR / "quarantine"
DATA_REPORTS_DIR: Path = DATA_DIR / "reports"
MODEL_REGISTRY_JSON: Path = DATA_MODELS_DIR / "registry.json"

# Eight canonical processed Parquet outputs (IPL Phase 2 baseline — preserved)
PROCESSED_TABLES: dict[str, Path] = {
    "matches": DATA_PROCESSED_DIR / "matches.parquet",
    "teams": DATA_PROCESSED_DIR / "teams.parquet",
    "match_teams": DATA_PROCESSED_DIR / "match_teams.parquet",
    "players": DATA_PROCESSED_DIR / "players.parquet",
    "player_aliases": DATA_PROCESSED_DIR / "player_aliases.parquet",
    "venues": DATA_PROCESSED_DIR / "venues.parquet",
    "innings": DATA_PROCESSED_DIR / "innings.parquet",
    "deliveries": DATA_PROCESSED_DIR / "deliveries.parquet",
}

# Universal multi-format Parquet outputs (`deliveries` is a partitioned directory)
UNIVERSAL_TABLES: dict[str, Path] = {
    "matches": DATA_UNIVERSAL_DIR / "matches.parquet",
    "teams": DATA_UNIVERSAL_DIR / "teams.parquet",
    "match_teams": DATA_UNIVERSAL_DIR / "match_teams.parquet",
    "players": DATA_UNIVERSAL_DIR / "players.parquet",
    "player_aliases": DATA_UNIVERSAL_DIR / "player_aliases.parquet",
    "venues": DATA_UNIVERSAL_DIR / "venues.parquet",
    "innings": DATA_UNIVERSAL_DIR / "innings.parquet",
    "deliveries": DATA_UNIVERSAL_DIR / "deliveries",
}

# Phase 2 ingestion outputs
PHASE2_INGESTION_REPORT: Path = DATA_REPORTS_DIR / "phase2_ingestion_report.md"
INGESTION_MANIFEST_JSON: Path = DATA_REPORTS_DIR / "ingestion_manifest.json"

# Universal ingestion outputs
UNIVERSAL_INGESTION_REPORT: Path = DATA_REPORTS_DIR / "universal_ingestion_report.md"
UNIVERSAL_INGESTION_MANIFEST_JSON: Path = DATA_REPORTS_DIR / "universal_ingestion_manifest.json"


def verify_required_sources() -> dict[str, Path]:
    """Verify all required read-only source files exist before IPL ingestion."""
    missing = [name for name, path in REQUIRED_SOURCE_FILES.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required source files: {missing}")
    return dict(REQUIRED_SOURCE_FILES)


def verify_universal_sources() -> dict[str, Path]:
    """Verify all required read-only source files exist before universal ingestion."""
    missing = [name for name, path in UNIVERSAL_SOURCE_FILES.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing universal source files: {missing}")
    return dict(UNIVERSAL_SOURCE_FILES)
