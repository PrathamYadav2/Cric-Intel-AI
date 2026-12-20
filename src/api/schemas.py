"""Common Pydantic response, error, and provenance schemas for `/api/v1`."""

import json
from typing import Any, Generic, Optional, TypeVar
from pydantic import BaseModel, ConfigDict, Field

from src.config.paths import INGESTION_MANIFEST_JSON, UNIVERSAL_INGESTION_MANIFEST_JSON

T = TypeVar("T")


class ProvenanceInfo(BaseModel):
    """Dataset and pipeline version metadata loaded from ingestion manifest."""

    dataset_version: str
    pipeline_version: str
    generated_at_utc: Optional[str] = None


class PaginationMeta(BaseModel):
    """Standard pagination metadata for list responses."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)


class ApiResponse(BaseModel, Generic[T]):
    """Standard success response envelope across all `/api/v1` endpoints."""

    data: T
    meta: Optional[PaginationMeta | dict[str, Any]] = None
    provenance: ProvenanceInfo


class ErrorDetail(BaseModel):
    """Structured error payload without leaking filesystem paths or secrets."""

    code: str
    message: str
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    """Standard error response envelope for 4xx and 5xx HTTP errors."""

    error: ErrorDetail


class AppHTTPException(Exception):
    """Application-level HTTP exception with an explicit machine-readable code."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def load_provenance(scope: str = "ipl") -> ProvenanceInfo:
    """Read provenance strictly from the active manifest JSON without inventing versions."""
    is_universal = scope.strip().lower() == "universal"
    manifest_path = UNIVERSAL_INGESTION_MANIFEST_JSON if is_universal else INGESTION_MANIFEST_JSON
    if not manifest_path.is_file():
        return ProvenanceInfo(
            dataset_version="unavailable",
            pipeline_version="unavailable",
            generated_at_utc=None,
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ProvenanceInfo(
            dataset_version="unavailable",
            pipeline_version="unavailable",
            generated_at_utc=None,
        )

    pipeline_version = str(manifest.get("pipeline_version") or "unavailable")
    generated_at = manifest.get("generated_at_utc")
    hashes = manifest.get("source_hashes_sha256") or {}
    if is_universal:
        male_h = hashes.get("all_male_json_zip")
        female_h = hashes.get("all_female_json_zip")
        if male_h and female_h:
            dataset_version = f"universal-sha256:{str(male_h)[:8]}+{str(female_h)[:8]}"
        elif male_h:
            dataset_version = f"universal-sha256:{str(male_h)[:12]}"
        else:
            dataset_version = "unavailable"
    else:
        ipl_hash = hashes.get("ipl_json_zip")
        dataset_version = f"ipl-sha256:{str(ipl_hash)[:12]}" if ipl_hash else "unavailable"

    return ProvenanceInfo(
        dataset_version=dataset_version,
        pipeline_version=pipeline_version,
        generated_at_utc=str(generated_at) if generated_at else None,
    )
