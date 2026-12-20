"""Predictive Model Registry and What-If Match Simulator API endpoints (`/api/v1/models`, `/simulations`)."""

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query

from src.api.filters import FormatGroupParam, GenderParam
from src.api.routers.practice import get_db_path
from src.api.schemas import ApiResponse, AppHTTPException, load_provenance
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON
from src.ml.registry import get_model_run, list_model_runs
from src.services.simulation_scenarios import (
    ChaseGridRequest,
    ChaseGridResponse,
    CompareScenariosRequest,
    CompareScenariosResponse,
    MatchSimulationPresetResponse,
    TacticalImpactRequest,
    TacticalImpactResponse,
    compare_what_if_scenarios,
    compute_chase_sensitivity_grid,
    evaluate_tactical_impact,
    load_match_simulation_preset,
)
from src.services.simulator import (
    WhatIfSimulationRequest,
    WhatIfSimulationResponse,
    run_what_if_simulation,
)

router = APIRouter(tags=["predictive_intelligence"])


@router.get("/models", response_model=ApiResponse[list[dict[str, Any]]])
def get_models(
    format_group: Optional[FormatGroupParam] = Query(default=None),
    gender: Optional[GenderParam] = Query(default=None),
    task_type: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    active_only: bool = Query(default=False),
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[list[dict[str, Any]]]:
    """List tracked predictive models, chronological evaluation metrics, and availability status."""
    items = list_model_runs(
        db_path=db_path,
        registry_json_path=MODEL_REGISTRY_JSON,
        format_group=format_group,
        gender=gender,
        task_type=task_type,
        status=status,
        active_only=active_only,
    )
    return ApiResponse(
        data=items,
        meta={"total": len(items), "active_only": active_only},
        provenance=load_provenance("universal"),
    )


@router.get("/models/{model_id}", response_model=ApiResponse[dict[str, Any]])
def get_model_detail(
    model_id: str,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[dict[str, Any]]:
    """Retrieve full metadata, features, metrics, and limitations for a tracked model run."""
    item = get_model_run(
        model_id=model_id,
        db_path=db_path,
        registry_json_path=MODEL_REGISTRY_JSON,
    )
    if item is None:
        raise AppHTTPException(
            status_code=404,
            code="MODEL_NOT_FOUND",
            message=f"Model '{model_id}' was not found in the model registry.",
        )
    return ApiResponse(
        data=item,
        meta={"model_id": model_id, "status": item["status"]},
        provenance=load_provenance("universal"),
    )


@router.post("/simulations/what-if", response_model=ApiResponse[WhatIfSimulationResponse])
def post_what_if_simulation(
    payload: WhatIfSimulationRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[WhatIfSimulationResponse]:
    """Run format-aware What-If score and match outcome simulation using approved models."""
    res = run_what_if_simulation(
        req=payload,
        db_path=db_path,
        models_dir=DATA_MODELS_DIR,
        registry_json_path=MODEL_REGISTRY_JSON,
    )
    return ApiResponse(
        data=res,
        meta={
            "canonical_format": res.canonical_format,
            "format_group": res.format_group,
            "gender": res.gender,
            "competition_tier": res.competition_tier,
            "balls_per_over": res.balls_per_over,
            "is_estimate": True,
        },
        provenance=res.provenance,
    )


@router.post("/simulations/compare", response_model=ApiResponse[CompareScenariosResponse])
def post_compare_scenarios(
    payload: CompareScenariosRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[CompareScenariosResponse]:
    """Compare baseline match state against up to 5 counterfactual What-If scenarios."""
    res = compare_what_if_scenarios(
        payload=payload,
        db_path=db_path,
        models_dir=DATA_MODELS_DIR,
        registry_json_path=MODEL_REGISTRY_JSON,
    )
    return ApiResponse(
        data=res,
        meta={
            "canonical_format": res.canonical_format,
            "format_group": res.format_group,
            "gender": res.gender,
            "scenarios_count": len(res.scenarios),
            "is_estimate": True,
        },
        provenance=res.provenance,
    )


@router.post("/simulations/chase-grid", response_model=ApiResponse[ChaseGridResponse])
def post_chase_grid(
    payload: ChaseGridRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[ChaseGridResponse]:
    """Return vectorized Target x Remaining Balls chase sensitivity surface (max 36 cells)."""
    res = compute_chase_sensitivity_grid(
        payload=payload,
        db_path=db_path,
        models_dir=DATA_MODELS_DIR,
        registry_json_path=MODEL_REGISTRY_JSON,
    )
    return ApiResponse(
        data=res,
        meta={
            "canonical_format": res.canonical_format,
            "format_group": res.format_group,
            "gender": res.gender,
            "cells_count": len(res.cells),
            "balls_per_over": res.balls_per_over,
            "is_estimate": True,
        },
        provenance=res.provenance,
    )


@router.post("/simulations/tactical-impact", response_model=ApiResponse[TacticalImpactResponse])
def post_tactical_impact(
    payload: TacticalImpactRequest,
    db_path: Path = Depends(get_db_path),
) -> ApiResponse[TacticalImpactResponse]:
    """Evaluate a heuristic tactical strategy proxy backed by Module 4 Matchups or Cricket DNA."""
    res = evaluate_tactical_impact(
        payload=payload,
        db_path=db_path,
        models_dir=DATA_MODELS_DIR,
        registry_json_path=MODEL_REGISTRY_JSON,
    )
    return ApiResponse(
        data=res,
        meta={
            "mode": res.mode,
            "is_heuristic_proxy": True,
            "uses_native_player_ml": False,
            "is_estimate": True,
        },
        provenance=res.provenance,
    )


@router.get("/simulations/presets/{match_id}", response_model=ApiResponse[MatchSimulationPresetResponse])
def get_simulation_preset(
    match_id: str,
    innings_number: Optional[int] = Query(default=None, ge=1, le=4),
    overs_checkpoint: Optional[float] = Query(default=None, ge=0.0),
) -> ApiResponse[MatchSimulationPresetResponse]:
    """Load a leakage-safe historical match checkpoint ready for simulation."""
    res = load_match_simulation_preset(
        match_id=match_id,
        innings_number=innings_number,
        overs_checkpoint=overs_checkpoint,
    )
    return ApiResponse(
        data=res,
        meta={
            "match_id": res.match_id,
            "canonical_format": res.canonical_format,
            "checkpoint_balls": res.checkpoint_balls,
            "balls_per_over": res.balls_per_over,
        },
        provenance=res.provenance,
    )
