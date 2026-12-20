"""Persistent model artifact and SQLite `model_runs` registry for CricIntel AI Phase 5."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON, PROJECT_ROOT
from src.ml.models import (
    CalibratedLogisticClassifier,
    MultinomialSoftmaxClassifier,
    StandardizedRidgeRegressor,
)
from src.services.sqlite_store import DEFAULT_DB_PATH, get_connection

MODEL_RUNS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS model_runs (
    model_id TEXT PRIMARY KEY,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    task_type TEXT NOT NULL,
    format_group TEXT NOT NULL,
    gender TEXT NOT NULL,
    supported_formats_json TEXT NOT NULL,
    supported_competitions TEXT NOT NULL,
    training_date_utc TEXT NOT NULL,
    dataset_provenance_json TEXT NOT NULL,
    feature_list_json TEXT NOT NULL,
    train_period TEXT NOT NULL,
    val_period TEXT NOT NULL,
    test_period TEXT NOT NULL,
    evaluation_metrics_json TEXT NOT NULL,
    baseline_metrics_json TEXT NOT NULL,
    status TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 0,
    limitations TEXT NOT NULL,
    artifact_path TEXT
);
"""


def init_model_runs_table(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Create the `model_runs` SQLite table idempotently."""
    with get_connection(db_path) as conn:
        conn.executescript(MODEL_RUNS_SCHEMA_SQL)


def save_model_artifact(
    model_id: str,
    model_obj: Any,
    metadata: dict[str, Any],
    models_dir: Path = DATA_MODELS_DIR,
) -> Path:
    """Persist trained model weights and metadata to `data/models/<model_id>.json`."""
    models_dir.mkdir(parents=True, exist_ok=True)
    out_path = models_dir / f"{model_id}.json"
    payload = {
        "metadata": metadata,
        "artifact": model_obj.to_dict(),
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def load_model_artifact(artifact_rel_path: str, models_dir: Path = DATA_MODELS_DIR) -> tuple[Any, dict[str, Any]]:
    """Deserialize a saved model artifact from relative path or model directory."""
    path = Path(artifact_rel_path)
    if not path.is_absolute():
        candidate = PROJECT_ROOT / path
        path = candidate if candidate.is_file() else (models_dir / path.name)
    payload = json.loads(path.read_text(encoding="utf-8"))
    art = payload["artifact"]
    cls_name = art["model_class"]
    if cls_name == "StandardizedRidgeRegressor":
        model: Any = StandardizedRidgeRegressor.from_dict(art)
    elif cls_name == "CalibratedLogisticClassifier":
        model = CalibratedLogisticClassifier.from_dict(art)
    elif cls_name == "MultinomialSoftmaxClassifier":
        model = MultinomialSoftmaxClassifier.from_dict(art)
    else:
        raise ValueError(f"Unknown saved model_class: {cls_name}")
    return model, payload["metadata"]


def register_model_run(
    record: dict[str, Any],
    db_path: Path = DEFAULT_DB_PATH,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> None:
    """Persist a model run record in both SQLite `model_runs` and `data/models/registry.json`."""
    init_model_runs_table(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO model_runs (
                model_id, model_name, model_version, task_type, format_group, gender,
                supported_formats_json, supported_competitions, training_date_utc,
                dataset_provenance_json, feature_list_json, train_period, val_period, test_period,
                evaluation_metrics_json, baseline_metrics_json, status, is_active, limitations, artifact_path
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(model_id) DO UPDATE SET
                model_name=excluded.model_name,
                model_version=excluded.model_version,
                task_type=excluded.task_type,
                format_group=excluded.format_group,
                gender=excluded.gender,
                supported_formats_json=excluded.supported_formats_json,
                supported_competitions=excluded.supported_competitions,
                training_date_utc=excluded.training_date_utc,
                dataset_provenance_json=excluded.dataset_provenance_json,
                feature_list_json=excluded.feature_list_json,
                train_period=excluded.train_period,
                val_period=excluded.val_period,
                test_period=excluded.test_period,
                evaluation_metrics_json=excluded.evaluation_metrics_json,
                baseline_metrics_json=excluded.baseline_metrics_json,
                status=excluded.status,
                is_active=excluded.is_active,
                limitations=excluded.limitations,
                artifact_path=excluded.artifact_path
            """,
            (
                record["model_id"],
                record["model_name"],
                record["model_version"],
                record["task_type"],
                record["format_group"],
                record["gender"],
                json.dumps(record["supported_formats"]),
                record["supported_competitions"],
                record["training_date_utc"],
                json.dumps(record["dataset_provenance"]),
                json.dumps(record["feature_list"]),
                record["train_period"],
                record["val_period"],
                record["test_period"],
                json.dumps(record["evaluation_metrics"]),
                json.dumps(record["baseline_metrics"]),
                record["status"],
                1 if record["is_active"] else 0,
                record["limitations"],
                record.get("artifact_path"),
            ),
        )

    # Also update reproducible JSON registry index
    registry_json_path.parent.mkdir(parents=True, exist_ok=True)
    if registry_json_path.is_file():
        try:
            existing = json.loads(registry_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {"models": {}}
    else:
        existing = {"models": {}}
    existing.setdefault("models", {})[record["model_id"]] = record
    existing["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    registry_json_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def _row_to_model_record(row: Any) -> dict[str, Any]:
    return {
        "model_id": row["model_id"],
        "model_name": row["model_name"],
        "model_version": row["model_version"],
        "task_type": row["task_type"],
        "format_group": row["format_group"],
        "gender": row["gender"],
        "supported_formats": json.loads(row["supported_formats_json"]),
        "supported_competitions": row["supported_competitions"],
        "training_date_utc": row["training_date_utc"],
        "dataset_provenance": json.loads(row["dataset_provenance_json"]),
        "feature_list": json.loads(row["feature_list_json"]),
        "train_period": row["train_period"],
        "val_period": row["val_period"],
        "test_period": row["test_period"],
        "evaluation_metrics": json.loads(row["evaluation_metrics_json"]),
        "baseline_metrics": json.loads(row["baseline_metrics_json"]),
        "status": row["status"],
        "is_active": bool(row["is_active"]),
        "limitations": row["limitations"],
        "artifact_path": row["artifact_path"],
    }


def list_model_runs(
    db_path: Path = DEFAULT_DB_PATH,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    task_type: Optional[str] = None,
    status: Optional[str] = None,
    active_only: bool = False,
) -> list[dict[str, Any]]:
    """List tracked model runs from SQLite (falling back to registry.json if DB uninitialized)."""
    if db_path.is_file():
        init_model_runs_table(db_path)
        clauses: list[str] = []
        params: list[Any] = []
        if format_group is not None:
            clauses.append("format_group = ?")
            params.append(format_group)
        if gender is not None:
            clauses.append("gender = ?")
            params.append(gender)
        if task_type is not None:
            clauses.append("task_type = ?")
            params.append(task_type)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if active_only:
            clauses.append("is_active = 1")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with get_connection(db_path) as conn:
            rows = conn.execute(
                f"SELECT * FROM model_runs {where_sql} ORDER BY format_group, gender, task_type",
                params,
            ).fetchall()
        if rows:
            return [_row_to_model_record(r) for r in rows]

    if not registry_json_path.is_file():
        return []
    raw = json.loads(registry_json_path.read_text(encoding="utf-8")).get("models", {})
    items = list(raw.values())
    if format_group is not None:
        items = [m for m in items if m["format_group"] == format_group]
    if gender is not None:
        items = [m for m in items if m["gender"] == gender]
    if task_type is not None:
        items = [m for m in items if m["task_type"] == task_type]
    if status is not None:
        items = [m for m in items if m["status"] == status]
    if active_only:
        items = [m for m in items if m["is_active"]]
    items.sort(key=lambda m: (m["format_group"], m["gender"], m["task_type"]))
    return items


def get_model_run(
    model_id: str,
    db_path: Path = DEFAULT_DB_PATH,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> Optional[dict[str, Any]]:
    """Retrieve a single model run by `model_id`."""
    for rec in list_model_runs(db_path=db_path, registry_json_path=registry_json_path):
        if rec["model_id"] == model_id:
            return rec
    return None
