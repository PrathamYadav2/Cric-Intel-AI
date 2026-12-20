"""Focused tests for FastAPI entry point, `/api/v1/health`, and error envelopes."""

import json
from pathlib import Path

from fastapi import APIRouter, Query
from fastapi.testclient import TestClient

from src.api import schemas as schemas_module
from src.api.main import API_V1_PREFIX, create_app
from src.api.routers import health as health_module
from src.config.paths import DATA_DIR, PROCESSED_TABLES


def test_health_returns_200_and_expected_structure() -> None:
    app = create_app()
    client = TestClient(app)
    resp = client.get(f"{API_V1_PREFIX}/health")
    assert resp.status_code == 200

    body = resp.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    data = body["data"]
    assert data["status"] == "ok"
    assert data["api_version"] == "v1"
    assert data["datasets_available"] is True
    assert set(data["available_tables"]) == set(PROCESSED_TABLES.keys())
    assert data["missing_tables"] == []
    assert data["manifest_available"] is True
    assert data["sqlite_db_initialized"] == (DATA_DIR / "app.db").is_file()

    # Ensure provenance is loaded directly from ingestion_manifest.json
    prov = body["provenance"]
    assert prov["pipeline_version"] == "0.2.0-phase2"
    assert prov["dataset_version"].startswith("ipl-sha256:")

    # Ensure no local Windows path or sensitive info is exposed
    raw_text = json.dumps(body)
    assert "C:\\" not in raw_text and "c:\\" not in raw_text
    assert "pratham" not in raw_text.lower()


def test_health_handles_missing_datasets_safely(monkeypatch, tmp_path: Path) -> None:
    fake_tables = {
        "matches": PROCESSED_TABLES["matches"],
        "deliveries": tmp_path / "missing_deliveries.parquet",
    }
    monkeypatch.setattr(health_module, "PROCESSED_TABLES", fake_tables)
    monkeypatch.setattr(health_module, "INGESTION_MANIFEST_JSON", tmp_path / "missing_manifest.json")
    monkeypatch.setattr(schemas_module, "INGESTION_MANIFEST_JSON", tmp_path / "missing_manifest.json")

    app = create_app()
    client = TestClient(app)
    resp = client.get(f"{API_V1_PREFIX}/health")
    assert resp.status_code == 200

    body = resp.json()
    assert body["data"]["status"] == "degraded"
    assert body["data"]["datasets_available"] is False
    assert body["data"]["available_tables"] == ["matches"]
    assert body["data"]["missing_tables"] == ["deliveries"]
    assert body["data"]["manifest_available"] is False
    assert body["provenance"]["pipeline_version"] == "unavailable"
    assert body["provenance"]["dataset_version"] == "unavailable"
    assert str(tmp_path) not in resp.text


def test_404_follows_standard_error_format() -> None:
    client = TestClient(create_app())
    resp = client.get(f"{API_V1_PREFIX}/nonexistent-route")
    assert resp.status_code == 404
    body = resp.json()
    assert set(body.keys()) == {"error"}
    assert body["error"]["code"] == "NOT_FOUND"
    assert isinstance(body["error"]["message"], str)


def test_422_and_500_follow_standard_error_format_without_leaks() -> None:
    app = create_app()
    test_router = APIRouter()

    @test_router.get("/_test/validate")
    def _val(limit: int = Query(..., ge=1, le=10)) -> dict[str, int]:
        return {"limit": limit}

    @test_router.get("/_test/boom")
    def _boom() -> dict[str, str]:
        raise RuntimeError(r"Secret internal path C:\Users\pratham\secret.db failed")

    app.include_router(test_router, prefix=API_V1_PREFIX)
    client = TestClient(app, raise_server_exceptions=False)

    resp_422 = client.get(f"{API_V1_PREFIX}/_test/validate?limit=999")
    assert resp_422.status_code == 422
    b422 = resp_422.json()
    assert b422["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(b422["error"]["details"], list)

    resp_500 = client.get(f"{API_V1_PREFIX}/_test/boom")
    assert resp_500.status_code == 500
    b500 = resp_500.json()
    assert b500 == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected internal server error occurred.",
            "details": None,
        }
    }
    assert "Secret internal path" not in resp_500.text
    assert "RuntimeError" not in resp_500.text
    assert "C:\\" not in resp_500.text
