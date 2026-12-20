"""Health check endpoint verifying dataset and SQLite readiness safely."""

import sqlite3
from fastapi import APIRouter
from pydantic import BaseModel

from src.api.schemas import ApiResponse, load_provenance
from src.config.paths import (
    DATA_DIR,
    INGESTION_MANIFEST_JSON,
    PROCESSED_TABLES,
    UNIVERSAL_INGESTION_MANIFEST_JSON,
    UNIVERSAL_TABLES,
)

router = APIRouter(tags=["health"])


class HealthPayload(BaseModel):
    """Sanitized health status payload exposing no local filesystem paths."""

    status: str
    api_version: str
    datasets_available: bool
    available_tables: list[str]
    missing_tables: list[str]
    manifest_available: bool
    universal_datasets_available: bool = False
    universal_available_tables: list[str] = []
    universal_missing_tables: list[str] = []
    universal_manifest_available: bool = False
    sqlite_driver_version: str
    sqlite_db_initialized: bool


@router.get("/health", response_model=ApiResponse[HealthPayload])
def get_health() -> ApiResponse[HealthPayload]:
    """Report service health, IPL + Universal Parquet availability, and SQLite status."""
    available: list[str] = []
    missing: list[str] = []
    for table_name, table_path in PROCESSED_TABLES.items():
        if table_path.is_file():
            available.append(table_name)
        else:
            missing.append(table_name)

    uni_available: list[str] = []
    uni_missing: list[str] = []
    for table_name, table_path in UNIVERSAL_TABLES.items():
        exists = (
            table_path.is_dir() and any(table_path.rglob("*.parquet"))
            if table_name == "deliveries"
            else table_path.is_file()
        )
        if exists:
            uni_available.append(table_name)
        else:
            uni_missing.append(table_name)

    manifest_ok = INGESTION_MANIFEST_JSON.is_file()
    uni_manifest_ok = UNIVERSAL_INGESTION_MANIFEST_JSON.is_file()
    sqlite_exists = (DATA_DIR / "app.db").is_file()
    overall_status = "ok" if (not missing and manifest_ok) else "degraded"

    payload = HealthPayload(
        status=overall_status,
        api_version="v1",
        datasets_available=(len(missing) == 0),
        available_tables=sorted(available),
        missing_tables=sorted(missing),
        manifest_available=manifest_ok,
        universal_datasets_available=(len(uni_missing) == 0),
        universal_available_tables=sorted(uni_available),
        universal_missing_tables=sorted(uni_missing),
        universal_manifest_available=uni_manifest_ok,
        sqlite_driver_version=sqlite3.sqlite_version,
        sqlite_db_initialized=sqlite_exists,
    )
    return ApiResponse(
        data=payload,
        meta={
            "checked_tables": len(PROCESSED_TABLES),
            "checked_universal_tables": len(UNIVERSAL_TABLES),
        },
        provenance=load_provenance(),
    )
