"""Phase G.2 Expanded What-If Simulation Workflows: Multi-Scenario, Chase Grid, Tactical Impact Proxy & Checkpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, Optional

import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.dna_profiles import build_batting_dna_profile
from src.analytics.exploitation_rules import UnsupportedGapEntry
from src.analytics.matchup_finder import UNSUPPORTED_MATCHUP_NOTICES, build_bowler_vs_lineup
from src.analytics.matchup_rules import MatchupRuleAssessment
from src.api.filters import FORMAT_TO_GROUP
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON, UNIVERSAL_TABLES
from src.services.simulator import (
    SIMULATION_DISCLAIMER,
    SingleStatePrediction,
    WhatIfScenarioOverrides,
    WhatIfSimulationRequest,
    _legal_balls_to_overs,
    _load_priors_snapshot,
    _overs_to_legal_balls,
    balls_per_over_for,
    build_counterfactual_request,
    compute_causal_runtime_priors,
    describe_scenario_overrides,
    predict_states_batch,
    resolve_balls_completed,
    resolve_competition_tier,
    resolve_max_legal_balls,
    validate_base_simulation_request,
)
from src.services.sqlite_store import DEFAULT_DB_PATH

MAX_COMPARE_SCENARIOS = 5
MAX_CHASE_GRID_CELLS = 36

HEURISTIC_TACTICAL_DISCLAIMER = (
    "HEURISTIC PROXY NOTICE: Approved Phase 5 predictive models operate on scoreboard state and causal "
    "team/venue priors only — they do not natively accept player IDs, batting position, or bowler "
    "over allocations. This tactical projection translates verified historical Cricket DNA / Matchup Finder "
    "rates into a transparent counterfactual state delta proxy (`is_heuristic_proxy: true`)."
)


# ---------------------------------------------------------------------------
# 1. Multi-Scenario Comparison (`POST /simulations/compare`)
# ---------------------------------------------------------------------------


class NamedScenarioInput(BaseModel):
    """Named counterfactual scenario item for batch comparison (max 5)."""

    name: str = Field(..., min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=240)
    overrides: WhatIfScenarioOverrides


class CompareScenariosRequest(BaseModel):
    """Baseline match state plus 1..5 counterfactual scenarios to evaluate together."""

    baseline: WhatIfSimulationRequest
    scenarios: list[NamedScenarioInput]


class ComparedScenarioResult(BaseModel):
    """Outcome comparison for one named scenario (`supported` or explicit `unsupported` error)."""

    name: str
    description: str
    status: Literal["supported", "unsupported"]
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    is_estimate: bool = True
    scenario_prediction: Optional[SingleStatePrediction] = None
    projected_score_delta: Optional[float] = None
    batting_team_win_prob_delta: Optional[float] = None
    bowling_team_win_prob_delta: Optional[float] = None
    draw_prob_delta: Optional[float] = None


class CompareScenariosResponse(BaseModel):
    """Side-by-side multi-scenario comparison reusing approved Phase 5 models."""

    is_estimate: bool = True
    disclaimer: str = SIMULATION_DISCLAIMER
    canonical_format: str
    format_group: str
    gender: str
    innings_number: int
    competition_tier: str
    balls_per_over: int
    baseline_prediction: SingleStatePrediction
    scenarios: list[ComparedScenarioResult]
    models_used: list[dict[str, Any]]
    feature_fallbacks: list[str]
    assumptions: list[str]
    warnings: list[str]
    provenance: ProvenanceInfo


def compare_what_if_scenarios(
    payload: CompareScenariosRequest,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> CompareScenariosResponse:
    """Evaluate baseline + up to 5 counterfactual scenarios in one vectorized scoring pass."""
    if not payload.scenarios:
        raise AppHTTPException(
            status_code=400,
            code="EMPTY_SCENARIOS",
            message="Provide at least one counterfactual scenario to compare against the baseline.",
        )
    if len(payload.scenarios) > MAX_COMPARE_SCENARIOS:
        raise AppHTTPException(
            status_code=400,
            code="SCENARIO_LIMIT_EXCEEDED",
            message=f"At most {MAX_COMPARE_SCENARIOS} counterfactual scenarios can be compared per request (received {len(payload.scenarios)}).",
        )

    seen_names: set[str] = set()
    seen_overrides: dict[tuple[Any, ...], str] = {}
    dup_override_warnings: list[str] = []
    for sc in payload.scenarios:
        norm_name = sc.name.strip().lower()
        if not norm_name:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_SCENARIO_NAME",
                message="Scenario name cannot be blank.",
            )
        if norm_name in seen_names:
            raise AppHTTPException(
                status_code=400,
                code="DUPLICATE_SCENARIO",
                message=f"Duplicate scenario name '{sc.name.strip()}'. Provide unique names per scenario.",
            )
        seen_names.add(norm_name)

        ov = sc.overrides
        ov_key = (
            ov.wickets_lost_delta,
            ov.additional_runs,
            ov.overs_delta,
            ov.balls_delta,
            ov.target_runs_override,
            ov.scoring_approach,
        )
        if ov_key in seen_overrides:
            dup_override_warnings.append(
                f"Scenario '{sc.name.strip()}' duplicates the overrides of '{seen_overrides[ov_key]}'."
            )
        else:
            seen_overrides[ov_key] = sc.name.strip()

    base = payload.baseline
    format_group, bpo, max_balls = validate_base_simulation_request(base)
    warnings: list[str] = list(dup_override_warnings)
    fallbacks: list[str] = []
    resolved_tier = resolve_competition_tier(
        base.canonical_format, base.competition, base.competition_tier, fallbacks
    )

    snapshot = _load_priors_snapshot(str(models_dir / "priors_snapshot.json"))
    priors_cohort = snapshot.get(f"{format_group}/{base.gender}", {})
    priors = compute_causal_runtime_priors(
        format_group=format_group,
        gender=base.gender,
        batting_team_id=base.batting_team_id,
        bowling_team_id=base.bowling_team_id,
        venue_id=base.venue_id,
        is_test_fc=(format_group == "Test_FC"),
        is_team1_batting=base.is_team1_batting,
        reference_date=base.reference_date,
        exclude_match_id=base.exclude_match_id,
        priors_cohort=priors_cohort,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    # Validate baseline & each scenario independently so unsupported scenarios are clearly surfaced
    valid_reqs: list[WhatIfSimulationRequest] = [base]
    valid_indices: list[int] = []
    invalid_map: dict[int, tuple[str, str]] = {}

    for idx, sc in enumerate(payload.scenarios):
        try:
            cf_req = build_counterfactual_request(base, sc.overrides, bpo, max_balls)
            valid_indices.append(idx)
            valid_reqs.append(cf_req)
        except AppHTTPException as exc:
            invalid_map[idx] = (exc.code, exc.message)

    preds, models_used = predict_states_batch(
        valid_reqs,
        format_group=format_group,
        gender=base.gender,
        balls_per_over=bpo,
        max_legal_balls=max_balls,
        resolved_tier=resolved_tier,
        priors=priors,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )
    base_pred = preds[0]

    pred_by_sc_idx: dict[int, SingleStatePrediction] = {}
    for pos, sc_idx in enumerate(valid_indices, start=1):
        pred_by_sc_idx[sc_idx] = preds[pos]

    results: list[ComparedScenarioResult] = []
    for idx, sc in enumerate(payload.scenarios):
        desc = sc.description or describe_scenario_overrides(sc.overrides)
        if idx in invalid_map:
            code, msg = invalid_map[idx]
            results.append(
                ComparedScenarioResult(
                    name=sc.name,
                    description=desc,
                    status="unsupported",
                    error_code=code,
                    error_message=msg,
                )
            )
            continue

        sp = pred_by_sc_idx[idx]
        s_delta = (
            round(sp.projected_score_mean - base_pred.projected_score_mean, 1)
            if sp.projected_score_mean is not None and base_pred.projected_score_mean is not None
            else None
        )
        bat_delta = (
            round(sp.batting_team_win_probability - base_pred.batting_team_win_probability, 4)
            if sp.batting_team_win_probability is not None and base_pred.batting_team_win_probability is not None
            else None
        )
        bowl_delta = (
            round(sp.bowling_team_win_probability - base_pred.bowling_team_win_probability, 4)
            if sp.bowling_team_win_probability is not None and base_pred.bowling_team_win_probability is not None
            else None
        )
        d_delta = (
            round(sp.draw_probability - base_pred.draw_probability, 4)
            if sp.draw_probability is not None and base_pred.draw_probability is not None
            else None
        )
        results.append(
            ComparedScenarioResult(
                name=sc.name,
                description=desc,
                status="supported",
                scenario_prediction=sp,
                projected_score_delta=s_delta,
                batting_team_win_prob_delta=bat_delta,
                bowling_team_win_prob_delta=bowl_delta,
                draw_prob_delta=d_delta,
            )
        )

    return CompareScenariosResponse(
        canonical_format=base.canonical_format,
        format_group=format_group,
        gender=base.gender,
        innings_number=base.innings_number,
        competition_tier=resolved_tier,
        balls_per_over=bpo,
        baseline_prediction=base_pred,
        scenarios=results,
        models_used=models_used,
        feature_fallbacks=list(dict.fromkeys(fallbacks)),
        assumptions=[
            f"Evaluated baseline + {len(valid_indices)} valid counterfactual(s) in {base.canonical_format} ({bpo} balls/over).",
            "Observed input scoreboard values remain strictly distinct from estimated predictions.",
        ],
        warnings=list(dict.fromkeys(warnings)),
        provenance=load_provenance("universal"),
    )


# ---------------------------------------------------------------------------
# 2. Chase Sensitivity Grid (`POST /simulations/chase-grid`, max 36 cells)
# ---------------------------------------------------------------------------


class ChaseGridRequest(BaseModel):
    """Input for vectorized Target x Remaining Balls chase probability grid."""

    baseline: WhatIfSimulationRequest
    target_values: Optional[list[int]] = None
    remaining_balls_values: Optional[list[int]] = None
    wickets_lost_override: Optional[int] = Field(default=None, ge=0, le=9)


class ChaseGridCell(BaseModel):
    """Single cell inside a <= 36-cell limited-overs chase sensitivity grid."""

    target_runs: int
    remaining_balls: int
    overs_completed: float
    overs_remaining_display: str
    runs_remaining: int
    required_run_rate: float
    batting_team_win_probability: float
    bowling_team_win_probability: float
    is_estimate: bool = True


class ChaseGridResponse(BaseModel):
    """Vectorized Target x Remaining Balls chase probability surface."""

    is_estimate: bool = True
    disclaimer: str = SIMULATION_DISCLAIMER
    canonical_format: str
    format_group: str
    gender: str
    balls_per_over: int
    scheduled_max_balls: int
    current_score: int
    wickets_lost: int
    target_axis: list[int]
    remaining_balls_axis: list[int]
    cells: list[ChaseGridCell]
    models_used: list[dict[str, Any]]
    feature_fallbacks: list[str]
    warnings: list[str]
    provenance: ProvenanceInfo


def compute_chase_sensitivity_grid(
    payload: ChaseGridRequest,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> ChaseGridResponse:
    """Compute <= 36-cell Target x Remaining-Balls chase probabilities in one vectorized pass."""
    base = payload.baseline
    format_group, bpo, max_balls = validate_base_simulation_request(base)
    if format_group == "Test_FC" or max_balls is None:
        raise AppHTTPException(
            status_code=400,
            code="CHASE_GRID_UNSUPPORTED_FORMAT",
            message=f"Chase sensitivity grid is only valid for limited-overs cricket, not {base.canonical_format}.",
        )
    if base.innings_number != 2 or base.target_runs is None:
        raise AppHTTPException(
            status_code=400,
            code="CHASE_GRID_REQUIRES_INNINGS_2",
            message="Chase sensitivity grid requires innings_number=2 and target_runs.",
        )

    base_balls = resolve_balls_completed(base, bpo, max_balls)
    base_rem = max(1, max_balls - base_balls)
    wickets = payload.wickets_lost_override if payload.wickets_lost_override is not None else base.wickets_lost

    if payload.target_values is not None:
        if not payload.target_values:
            raise AppHTTPException(status_code=400, code="EMPTY_CHASE_GRID_AXIS", message="target_values cannot be empty.")
        targets = sorted(set(int(t) for t in payload.target_values))
        if any(t < 1 or t > 1500 for t in targets):
            raise AppHTTPException(
                status_code=400,
                code="INVALID_CHASE_GRID_TARGET",
                message="All target_values must be between 1 and 1500.",
            )
    else:
        offsets = (-20, -10, 0, 10, 20)
        targets = sorted(set(max(base.current_score + 1, base.target_runs + off) for off in offsets))

    if payload.remaining_balls_values is not None:
        if not payload.remaining_balls_values:
            raise AppHTTPException(
                status_code=400,
                code="EMPTY_CHASE_GRID_AXIS",
                message="remaining_balls_values cannot be empty.",
            )
        rem_balls_axis = sorted(set(int(rb) for rb in payload.remaining_balls_values), reverse=True)
        if any(rb < 1 or rb > max_balls for rb in rem_balls_axis):
            raise AppHTTPException(
                status_code=400,
                code="INVALID_CHASE_GRID_BALLS",
                message=f"All remaining_balls_values must be between 1 and {max_balls} for {base.canonical_format}.",
            )
    else:
        step = bpo * 2
        candidates = [
            min(max_balls, base_rem + 2 * step),
            min(max_balls, base_rem + step),
            base_rem,
            max(1, base_rem - step),
            max(1, base_rem - 2 * step),
        ]
        rem_balls_axis = sorted(set(candidates), reverse=True)

    cell_count = len(targets) * len(rem_balls_axis)
    if cell_count > MAX_CHASE_GRID_CELLS:
        raise AppHTTPException(
            status_code=400,
            code="CHASE_GRID_LIMIT_EXCEEDED",
            message=f"Chase grid supports at most {MAX_CHASE_GRID_CELLS} cells (received {len(targets)} targets x {len(rem_balls_axis)} ball states = {cell_count}).",
        )

    warnings: list[str] = []
    if payload.target_values is not None and len(targets) < len(payload.target_values):
        warnings.append("Duplicate entries in target_values were collapsed.")
    if payload.remaining_balls_values is not None and len(rem_balls_axis) < len(payload.remaining_balls_values):
        warnings.append("Duplicate entries in remaining_balls_values were collapsed.")
    fallbacks: list[str] = []
    resolved_tier = resolve_competition_tier(
        base.canonical_format, base.competition, base.competition_tier, fallbacks
    )
    snapshot = _load_priors_snapshot(str(models_dir / "priors_snapshot.json"))
    priors_cohort = snapshot.get(f"{format_group}/{base.gender}", {})
    priors = compute_causal_runtime_priors(
        format_group=format_group,
        gender=base.gender,
        batting_team_id=base.batting_team_id,
        bowling_team_id=base.bowling_team_id,
        venue_id=base.venue_id,
        is_test_fc=False,
        is_team1_batting=False,
        reference_date=base.reference_date,
        exclude_match_id=base.exclude_match_id,
        priors_cohort=priors_cohort,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    grid_reqs: list[WhatIfSimulationRequest] = []
    meta_pairs: list[tuple[int, int, int, float]] = []
    for tgt in targets:
        for rb in rem_balls_axis:
            completed_b = max_balls - rb
            completed_ov = _legal_balls_to_overs(completed_b, bpo)
            grid_reqs.append(
                base.model_copy(
                    update={
                        "target_runs": tgt,
                        "wickets_lost": wickets,
                        "overs_completed": completed_ov,
                        "balls_completed_override": completed_b,
                        "scenario": None,
                    }
                )
            )
            meta_pairs.append((tgt, rb, completed_b, completed_ov))

    preds, models_used = predict_states_batch(
        grid_reqs,
        format_group=format_group,
        gender=base.gender,
        balls_per_over=bpo,
        max_legal_balls=max_balls,
        resolved_tier=resolved_tier,
        priors=priors,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    cells: list[ChaseGridCell] = []
    for idx, (tgt, rb, _cb, cov) in enumerate(meta_pairs):
        pr = preds[idx]
        diag = pr.diagnostics
        rem_ov_str = f"{rb // bpo}.{rb % bpo}"
        cells.append(
            ChaseGridCell(
                target_runs=tgt,
                remaining_balls=rb,
                overs_completed=cov,
                overs_remaining_display=rem_ov_str,
                runs_remaining=int(diag["runs_remaining"]),
                required_run_rate=float(diag["required_run_rate"]),
                batting_team_win_probability=float(pr.batting_team_win_probability or 0.0),
                bowling_team_win_probability=float(pr.bowling_team_win_probability or 0.0),
            )
        )

    return ChaseGridResponse(
        canonical_format=base.canonical_format,
        format_group=format_group,
        gender=base.gender,
        balls_per_over=bpo,
        scheduled_max_balls=max_balls,
        current_score=base.current_score,
        wickets_lost=wickets,
        target_axis=targets,
        remaining_balls_axis=rem_balls_axis,
        cells=cells,
        models_used=models_used,
        feature_fallbacks=list(dict.fromkeys(fallbacks)),
        warnings=list(dict.fromkeys(warnings)),
        provenance=load_provenance("universal"),
    )


# ---------------------------------------------------------------------------
# 3. Hybrid Tactical Impact Proxy (`POST /simulations/tactical-impact`)
# ---------------------------------------------------------------------------


class TacticalImpactRequest(BaseModel):
    """Evaluate a bowling-allocation or batting-order heuristic proxy grounded in Module 4 / Cricket DNA."""

    baseline: WhatIfSimulationRequest
    mode: Literal["bowling_strategy", "batting_order"]
    # Bowling strategy fields (Module 4 evidence)
    bowler_id: Optional[str] = None
    batter_ids: Optional[list[str]] = None
    batting_team_id: Optional[str] = None
    allocated_overs: float = Field(default=2.0, gt=0.0, le=10.0)
    phase: Optional[str] = None
    # Batting order shift fields (Cricket DNA evidence)
    promoted_batter_id: Optional[str] = None
    replaced_batter_id: Optional[str] = None
    horizon_overs: float = Field(default=4.0, gt=0.0, le=20.0)


class TacticalEvidenceItem(BaseModel):
    """Observed historical evidence driving the tactical heuristic proxy."""

    source_module: Literal["tactical_matchup_finder", "cricket_dna"]
    subject_label: str
    sample_balls: int
    observed_rate: Optional[float] = None
    observed_rate_unit: str
    baseline_rate: Optional[float] = None
    observed_wickets: Optional[int] = None
    shrunk_estimate_rate: Optional[float] = None
    data_status: str
    is_low_sample: bool


class TacticalImpactResponse(BaseModel):
    """Explicitly tagged heuristic tactical simulation wrapping calibrated match-state predictions."""

    is_heuristic_proxy: Literal[True] = True
    uses_native_player_ml: Literal[False] = False
    is_estimate: Literal[True] = True
    mode: Literal["bowling_strategy", "batting_order"]
    heuristic_notice: str = HEURISTIC_TACTICAL_DISCLAIMER
    disclaimer: str = SIMULATION_DISCLAIMER
    canonical_format: str
    format_group: str
    gender: str
    balls_per_over: int
    proxy_overrides_applied: WhatIfScenarioOverrides
    supporting_evidence: TacticalEvidenceItem
    proxy_assumptions: list[str]
    baseline_prediction: SingleStatePrediction
    tactical_prediction: SingleStatePrediction
    projected_score_delta: Optional[float] = None
    batting_team_win_prob_delta: Optional[float] = None
    draw_prob_delta: Optional[float] = None
    models_used: list[dict[str, Any]]
    unsupported_gaps: list[UnsupportedGapEntry]
    warnings: list[str]
    provenance: ProvenanceInfo


def _tactical_unsupported_gaps(fmt: str) -> list[UnsupportedGapEntry]:
    gaps = [
        UnsupportedGapEntry(
            recommendation_id=f"sim_gap_no_player_ml_{fmt}",
            metric_key="native_player_ml_features",
            title="No Native Player / Batting-Order / Bowling-Allocation ML Features",
            reason=(
                "Approved Phase 5 models use scoreboard state and team/venue priors without batter IDs, "
                "batting order position, or bowler over allocations; state deltas shown are transparent heuristic proxies."
            ),
        )
    ]
    for u in UNSUPPORTED_MATCHUP_NOTICES:
        gaps.append(
            UnsupportedGapEntry(
                recommendation_id=f"sim_gap_{u.metric_key}_{fmt}",
                metric_key=u.metric_key,
                title=u.label,
                reason=u.reason,
            )
        )
    return gaps


def evaluate_tactical_impact(
    payload: TacticalImpactRequest,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> TacticalImpactResponse:
    """Evaluate a bowling or batting-order what-if via Module 4 / Cricket DNA + explicit proxy label."""
    base = payload.baseline
    format_group, bpo, max_balls = validate_base_simulation_request(base)
    warnings: list[str] = []
    fallbacks: list[str] = []
    resolved_tier = resolve_competition_tier(
        base.canonical_format, base.competition, base.competition_tier, fallbacks
    )

    snapshot = _load_priors_snapshot(str(models_dir / "priors_snapshot.json"))
    priors_cohort = snapshot.get(f"{format_group}/{base.gender}", {})
    priors = compute_causal_runtime_priors(
        format_group=format_group,
        gender=base.gender,
        batting_team_id=base.batting_team_id,
        bowling_team_id=base.bowling_team_id,
        venue_id=base.venue_id,
        is_test_fc=(format_group == "Test_FC"),
        is_team1_batting=base.is_team1_batting,
        reference_date=base.reference_date,
        exclude_match_id=base.exclude_match_id,
        priors_cohort=priors_cohort,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )

    proxy_assumptions: list[str] = []
    if payload.mode == "bowling_strategy":
        if not payload.bowler_id:
            raise AppHTTPException(
                status_code=400,
                code="BOWLER_ID_REQUIRED",
                message="bowler_id is required when mode='bowling_strategy'.",
            )
        target_team = payload.batting_team_id or base.batting_team_id
        if not payload.batter_ids and not target_team:
            raise AppHTTPException(
                status_code=400,
                code="LINEUP_OR_TEAM_REQUIRED",
                message="Provide batter_ids or batting_team_id for bowling_strategy evaluation.",
            )

        alloc_balls = _overs_to_legal_balls(payload.allocated_overs, bpo)
        base_balls = resolve_balls_completed(base, bpo, max_balls)
        if max_balls is not None and base_balls + alloc_balls >= max_balls:
            alloc_balls = max(1, (max_balls - 1) - base_balls)
            warnings.append(
                f"Allocated bowling window clamped to {alloc_balls} legal balls to remain before innings end."
            )

        lineup = build_bowler_vs_lineup(
            payload.bowler_id,
            batter_ids=payload.batter_ids,
            batting_team_id=None if payload.batter_ids else target_team,
            scope="universal",
            canonical_format=base.canonical_format,
            gender=base.gender,
            phase=payload.phase,
            include_domestic=resolved_tier == "domestic",
        )
        cohort_econ = priors["bowling_team_hist_econ"] * (float(bpo) / 6.0)
        obs_econ = lineup.overall_economy_vs_lineup
        # Shrinkage-blended or fallback rate when sample is zero/tiny
        sample_b = lineup.total_balls_faced
        eff_econ = (
            (sample_b * obs_econ + 24.0 * cohort_econ) / (sample_b + 24.0)
            if (obs_econ is not None and sample_b > 0)
            else cohort_econ
        )
        # Delta runs over the allocated window relative to baseline team economy
        alloc_ov_dec = alloc_balls / float(bpo)
        runs_delta = int(round((eff_econ - cohort_econ) * alloc_ov_dec))
        expected_wkts = (
            int(round((lineup.total_bowler_wickets / float(sample_b)) * alloc_balls))
            if sample_b >= 24
            else 0
        )
        capped_wkts_delta = max(0, min(9 - base.wickets_lost, expected_wkts))
        overrides = WhatIfScenarioOverrides(
            additional_runs=runs_delta,
            wickets_lost_delta=capped_wkts_delta,
            balls_delta=alloc_balls,
            scoring_approach="defensive" if eff_econ < cohort_econ - 0.5 else "balanced",
        )
        evidence = TacticalEvidenceItem(
            source_module="tactical_matchup_finder",
            subject_label=f"{lineup.bowler_name} vs {lineup.batting_team_name or 'Custom Lineup'}",
            sample_balls=sample_b,
            observed_rate=obs_econ,
            observed_rate_unit="RPO",
            baseline_rate=round(cohort_econ, 2),
            observed_wickets=lineup.total_bowler_wickets,
            shrunk_estimate_rate=round(eff_econ, 2),
            data_status=lineup.data_status,
            is_low_sample=(lineup.data_status != "available"),
        )
        proxy_assumptions.extend([
            f"Evaluated {lineup.bowler_name} over {alloc_balls} legal balls using Module 4 historical economy ({obs_econ if obs_econ is not None else 'no data'} RPO vs baseline {cohort_econ:.2f} RPO, shrunk weight k=24b).",
            f"Mapped into heuristic state override: additional_runs={runs_delta:+d}, wickets_lost_delta={capped_wkts_delta:+d}, balls_delta={alloc_balls:+d}.",
        ])
    else:
        if not payload.promoted_batter_id:
            raise AppHTTPException(
                status_code=400,
                code="PROMOTED_BATTER_REQUIRED",
                message="promoted_batter_id is required when mode='batting_order'.",
            )
        hor_balls = _overs_to_legal_balls(payload.horizon_overs, bpo)
        base_balls = resolve_balls_completed(base, bpo, max_balls)
        if max_balls is not None and base_balls + hor_balls >= max_balls:
            hor_balls = max(1, (max_balls - 1) - base_balls)
            warnings.append(
                f"Batting horizon clamped to {hor_balls} legal balls to remain before innings end."
            )

        prom_dna, _, _ = build_batting_dna_profile(
            payload.promoted_batter_id,
            scope="universal",
            canonical_format=base.canonical_format,
            gender=base.gender,
            include_domestic=resolved_tier == "domestic",
        )
        prom_sr = prom_dna.scoring_profile.strike_rate.value
        prom_balls = int(prom_dna.scoring_profile.balls_faced.value or 0)
        cohort_sr = (priors["batting_team_hist_rr"] / 6.0) * 100.0

        comp_sr = cohort_sr
        if payload.replaced_batter_id:
            rep_dna, _, _ = build_batting_dna_profile(
                payload.replaced_batter_id,
                scope="universal",
                canonical_format=base.canonical_format,
                gender=base.gender,
                include_domestic=resolved_tier == "domestic",
            )
            if rep_dna.scoring_profile.strike_rate.value is not None and (
                rep_dna.scoring_profile.balls_faced.value or 0
            ) > 0:
                comp_sr = float(rep_dna.scoring_profile.strike_rate.value)

        eff_sr = (
            (prom_balls * float(prom_sr) + 60.0 * cohort_sr) / (prom_balls + 60.0)
            if (prom_sr is not None and prom_balls > 0)
            else cohort_sr
        )
        runs_delta = int(round(((eff_sr - comp_sr) / 100.0) * hor_balls))
        overrides = WhatIfScenarioOverrides(
            additional_runs=runs_delta,
            balls_delta=hor_balls,
            scoring_approach="aggressive" if eff_sr > comp_sr + 10.0 else ("defensive" if eff_sr < comp_sr - 10.0 else "balanced"),
        )
        evidence = TacticalEvidenceItem(
            source_module="cricket_dna",
            subject_label=prom_dna.name,
            sample_balls=prom_balls,
            observed_rate=float(prom_sr) if prom_sr is not None else None,
            observed_rate_unit="SR",
            baseline_rate=round(comp_sr, 2),
            observed_wickets=int(prom_dna.scoring_profile.dismissals.value or 0),
            shrunk_estimate_rate=round(eff_sr, 2),
            data_status=prom_dna.data_status,
            is_low_sample=(prom_dna.data_status != "available"),
        )
        proxy_assumptions.extend([
            f"Compared {prom_dna.name} historical {base.canonical_format} SR ({prom_sr if prom_sr is not None else 'no data'}) vs comparator baseline ({comp_sr:.1f}) over {hor_balls} balls (shrunk k=60b).",
            f"Mapped into heuristic state override: additional_runs={runs_delta:+d}, balls_delta={hor_balls:+d}.",
        ])

    cf_req = build_counterfactual_request(base, overrides, bpo, max_balls)
    preds, models_used = predict_states_batch(
        [base, cf_req],
        format_group=format_group,
        gender=base.gender,
        balls_per_over=bpo,
        max_legal_balls=max_balls,
        resolved_tier=resolved_tier,
        priors=priors,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
        fallbacks_out=fallbacks,
        warnings_out=warnings,
    )
    base_pred, tac_pred = preds[0], preds[1]
    s_delta = (
        round(tac_pred.projected_score_mean - base_pred.projected_score_mean, 1)
        if tac_pred.projected_score_mean is not None and base_pred.projected_score_mean is not None
        else None
    )
    w_delta = (
        round(tac_pred.batting_team_win_probability - base_pred.batting_team_win_probability, 4)
        if tac_pred.batting_team_win_probability is not None and base_pred.batting_team_win_probability is not None
        else None
    )
    d_delta = (
        round(tac_pred.draw_probability - base_pred.draw_probability, 4)
        if tac_pred.draw_probability is not None and base_pred.draw_probability is not None
        else None
    )

    return TacticalImpactResponse(
        mode=payload.mode,
        canonical_format=base.canonical_format,
        format_group=format_group,
        gender=base.gender,
        balls_per_over=bpo,
        proxy_overrides_applied=overrides,
        supporting_evidence=evidence,
        proxy_assumptions=proxy_assumptions,
        baseline_prediction=base_pred,
        tactical_prediction=tac_pred,
        projected_score_delta=s_delta,
        batting_team_win_prob_delta=w_delta,
        draw_prob_delta=d_delta,
        models_used=models_used,
        unsupported_gaps=_tactical_unsupported_gaps(base.canonical_format),
        warnings=list(dict.fromkeys(warnings + fallbacks)),
        provenance=load_provenance("universal"),
    )


# ---------------------------------------------------------------------------
# 4. Historical Match Checkpoint Presets (`GET /simulations/presets/{match_id}`)
# ---------------------------------------------------------------------------


class MatchSimulationPresetResponse(BaseModel):
    """Causal mid-match checkpoint extracted strictly without post-checkpoint leakage."""

    match_id: str
    match_date: str
    competition: Optional[str] = None
    canonical_format: str
    format_group: str
    gender: str
    balls_per_over: int
    checkpoint_overs: float
    checkpoint_balls: int
    total_innings_legal_balls: int
    batting_team_name: Optional[str] = None
    bowling_team_name: Optional[str] = None
    venue_name: Optional[str] = None
    simulation_request: WhatIfSimulationRequest
    causal_guard_note: str = (
        "Extracted strictly from deliveries <= checkpoint_balls and historical matches < match_date; "
        "zero future deliveries or post-match outcomes included."
    )
    provenance: ProvenanceInfo


def load_match_simulation_preset(
    match_id: str,
    *,
    innings_number: Optional[int] = None,
    overs_checkpoint: Optional[float] = None,
) -> MatchSimulationPresetResponse:
    """Hydrate a non-leaky mid-match simulation request from universal Parquet tables."""
    clean_mid = match_id.strip()
    m_df = pd.read_parquet(
        UNIVERSAL_TABLES["matches"],
        filters=[("match_id", "==", clean_mid)],
    )
    if m_df.empty:
        raise AppHTTPException(
            status_code=404,
            code="MATCH_NOT_FOUND",
            message=f"Match '{clean_mid}' was not found.",
        )

    m_row = m_df.iloc[0]
    canon_fmt = str(m_row["canonical_format"])
    fg = str(m_row["format_group"])
    gender = str(m_row["gender"])
    bpo = balls_per_over_for(canon_fmt)
    if fg == "Test_FC" and gender == "female":
        raise AppHTTPException(
            status_code=400,
            code="UNSUPPORTED_MODEL_COHORT",
            message="Women's Test / First-Class predictive simulation is blocked (only 24 historical matches available).",
        )

    inn_df = pd.read_parquet(
        UNIVERSAL_TABLES["innings"],
        filters=[("match_id", "==", clean_mid)],
    )
    inn_df = inn_df[inn_df["is_super_over"] == False].sort_values("innings_number")
    if inn_df.empty:
        raise AppHTTPException(
            status_code=400,
            code="PRESET_DATA_UNAVAILABLE",
            message=f"Match '{clean_mid}' has no standard innings records.",
        )

    if innings_number is not None:
        sel_inn = inn_df[inn_df["innings_number"] == innings_number]
        if sel_inn.empty:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_INNINGS_FOR_MATCH",
                message=f"Match '{clean_mid}' does not have innings_number={innings_number}.",
            )
        target_inn_no = innings_number
    else:
        avail_nos = [int(x) for x in inn_df["innings_number"].tolist()]
        target_inn_no = 2 if (fg != "Test_FC" and 2 in avail_nos) else avail_nos[0]

    inn_row = inn_df[inn_df["innings_number"] == target_inn_no].iloc[0]

    deliv_df = pd.read_parquet(
        UNIVERSAL_TABLES["deliveries"],
        columns=["innings_number", "delivery_seq", "runs_total", "is_legal_delivery", "wicket_count"],
        filters=[("format_group", "==", fg), ("gender", "==", gender), ("match_id", "==", clean_mid)],
    )
    deliv_inn = deliv_df[deliv_df["innings_number"] == target_inn_no].sort_values("delivery_seq").copy()
    if deliv_inn.empty:
        raise AppHTTPException(
            status_code=400,
            code="PRESET_DATA_UNAVAILABLE",
            message=f"No delivery timeline available for match '{clean_mid}' innings {target_inn_no}.",
        )

    is_legal_arr = deliv_inn["is_legal_delivery"].astype(bool)
    total_inn_legal = int(is_legal_arr.sum())
    sched_ov_val: Optional[float] = None
    if fg != "Test_FC" and pd.notna(inn_row.get("target_overs")):
        t_ov = float(inn_row["target_overs"])
        std_ov = 50.0 if fg == "ODI_LA" else 20.0
        if 1.0 <= t_ov < std_ov:
            sched_ov_val = t_ov
    max_balls = resolve_max_legal_balls(canon_fmt, fg, bpo, sched_ov_val)

    upper_bound = min(total_inn_legal, max_balls) if max_balls is not None else total_inn_legal
    if upper_bound < 2:
        raise AppHTTPException(
            status_code=400,
            code="PRESET_DATA_UNAVAILABLE",
            message=f"Innings {target_inn_no} of '{clean_mid}' has fewer than 2 legal deliveries.",
        )

    if overs_checkpoint is not None:
        cp_balls = _overs_to_legal_balls(overs_checkpoint, bpo)
        if cp_balls < 1 or cp_balls >= upper_bound:
            raise AppHTTPException(
                status_code=400,
                code="INVALID_CHECKPOINT_OVERS",
                message=f"overs_checkpoint must resolve between 1 and {upper_bound - 1} legal balls for this innings.",
            )
    else:
        cp_balls = max(1, min(upper_bound - 1, upper_bound // 2))

    # Strict prefix slice: exclude any delivery occurring AFTER legal ball cp_balls
    def _slice_strict_prefix(target_balls: int) -> pd.DataFrame:
        legal_cum = is_legal_arr.cumsum()
        chunk = deliv_inn[legal_cum <= target_balls].copy()
        hit_idx = chunk.index[chunk["is_legal_delivery"].astype(bool) & (legal_cum.loc[chunk.index] == target_balls)]
        if len(hit_idx) > 0:
            cutoff_pos = chunk.index.get_loc(hit_idx[0])
            chunk = chunk.iloc[: cutoff_pos + 1]
        return chunk

    prefix = _slice_strict_prefix(cp_balls)
    wickets_lost = int(prefix["wicket_count"].sum())
    # Ensure wickets <= 9 for live innings simulation (walk back prefix if all-out occurred at cp_balls)
    while wickets_lost >= 10 and cp_balls > 1:
        cp_balls -= 1
        prefix = _slice_strict_prefix(cp_balls)
        wickets_lost = int(prefix["wicket_count"].sum())
    if wickets_lost >= 10:
        raise AppHTTPException(
            status_code=400,
            code="PRESET_INNINGS_ALL_OUT",
            message="Unable to extract an active live (< 10 wickets) checkpoint for this innings.",
        )

    cur_score = int(prefix["runs_total"].sum())
    pref_legal_cum = prefix["is_legal_delivery"].astype(bool).cumsum()

    r3_runs = (
        int(prefix.loc[pref_legal_cum > (cp_balls - 3 * bpo), "runs_total"].sum())
        if cp_balls >= 3 * bpo
        else None
    )
    r5_runs = (
        int(prefix.loc[pref_legal_cum > (cp_balls - 5 * bpo), "runs_total"].sum())
        if cp_balls >= 5 * bpo
        else None
    )
    w5 = int(prefix.loc[pref_legal_cum > max(0, cp_balls - 5 * bpo), "wicket_count"].sum())

    target_runs: Optional[int] = None
    if fg != "Test_FC" and target_inn_no == 2:
        if pd.notna(inn_row.get("target_runs")):
            target_runs = int(inn_row["target_runs"])
        else:
            inn1 = inn_df[inn_df["innings_number"] == 1]
            if not inn1.empty:
                target_runs = int(inn1.iloc[0]["total_runs"]) + 1

    # Multi-innings Test context strictly from completed innings BEFORE target_inn_no
    mt_df = pd.read_parquet(UNIVERSAL_TABLES["match_teams"], filters=[("match_id", "==", clean_mid)]).sort_values("team_order")
    team1_id = str(mt_df.iloc[0]["team_id"]) if len(mt_df) >= 1 else None
    bat_team_id = str(inn_row["batting_team_id"]) if pd.notna(inn_row["batting_team_id"]) else None
    bowl_team_id = str(inn_row["bowling_team_id"]) if pd.notna(inn_row["bowling_team_id"]) else None
    is_t1_bat = (bat_team_id == team1_id) if (team1_id and bat_team_id) else (target_inn_no % 2 == 1)

    p_t1_runs = p_t2_runs = p_balls = 0
    if fg == "Test_FC" and target_inn_no > 1:
        prior_inns = inn_df[inn_df["innings_number"] < target_inn_no]
        p_balls = int(prior_inns["legal_deliveries"].sum())
        if team1_id:
            p_t1_runs = int(prior_inns.loc[prior_inns["batting_team_id"] == team1_id, "total_runs"].sum())
            p_t2_runs = int(prior_inns.loc[prior_inns["batting_team_id"] != team1_id, "total_runs"].sum())

    cp_ov = _legal_balls_to_overs(cp_balls, bpo)
    sim_req = WhatIfSimulationRequest(
        canonical_format=canon_fmt,  # type: ignore[arg-type]
        gender=gender,  # type: ignore[arg-type]
        innings_number=target_inn_no,
        current_score=cur_score,
        overs_completed=cp_ov,
        wickets_lost=wickets_lost,
        target_runs=target_runs,
        scheduled_overs=sched_ov_val,
        balls_completed_override=cp_balls if canon_fmt == "Hundred" else None,
        wickets_last_5_overs=w5,
        is_team1_batting=is_t1_bat,
        prior_team1_runs=p_t1_runs,
        prior_team2_runs=p_t2_runs,
        prior_match_overs=_legal_balls_to_overs(p_balls, bpo),
        recent_3ov_runs=r3_runs,
        recent_5ov_runs=r5_runs,
        batting_team_id=bat_team_id,
        bowling_team_id=bowl_team_id,
        venue_id=str(m_row["venue_id"]) if pd.notna(m_row["venue_id"]) else None,
        competition=str(m_row["competition"]) if pd.notna(m_row["competition"]) else None,
        competition_tier=str(m_row["competition_tier"]) if pd.notna(m_row["competition_tier"]) else None,  # type: ignore[arg-type]
        toss_decision="bat" if str(m_row.get("toss_decision")) == "bat" else "field",
        reference_date=str(m_row["match_date"]),
        exclude_match_id=clean_mid,
    )

    # Human-readable venue & team labels
    t_lookup = pd.read_parquet(UNIVERSAL_TABLES["teams"], columns=["team_id", "canonical_team_name"])
    t_map = dict(zip(t_lookup["team_id"], t_lookup["canonical_team_name"]))
    v_name: Optional[str] = None
    if sim_req.venue_id:
        v_df = pd.read_parquet(
            UNIVERSAL_TABLES["venues"],
            columns=["canonical_venue_name"],
            filters=[("venue_id", "==", sim_req.venue_id)],
        )
        if not v_df.empty:
            v_name = str(v_df.iloc[0]["canonical_venue_name"])

    return MatchSimulationPresetResponse(
        match_id=clean_mid,
        match_date=str(m_row["match_date"]),
        competition=sim_req.competition,
        canonical_format=canon_fmt,
        format_group=fg,
        gender=gender,
        balls_per_over=bpo,
        checkpoint_overs=cp_ov,
        checkpoint_balls=cp_balls,
        total_innings_legal_balls=total_inn_legal,
        batting_team_name=t_map.get(bat_team_id or "", bat_team_id),
        bowling_team_name=t_map.get(bowl_team_id or "", bowl_team_id),
        venue_name=v_name,
        simulation_request=sim_req,
        provenance=load_provenance("universal"),
    )
