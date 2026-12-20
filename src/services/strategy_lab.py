"""Module 9: Cricket Tactical Intelligence & Strategy Lab orchestration service.

Composes validated analytics and predictive outputs from Modules 3–6 without
duplicating domain calculations or mutating historical Parquet / model assets.
"""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from src.analytics.exploitation_rules import build_tactical_matchup_brief
from src.analytics.matchup_finder import build_batter_vs_bowler_duel
from src.api.filters import FORMAT_TO_GROUP
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.services.explainer import explain_team, explain_venue
from src.services.explainer_decisions import (
    PredictionExplainRequest,
    explain_prediction_decision,
)
from src.services.simulation_scenarios import (
    CompareScenariosRequest,
    NamedScenarioInput,
    compare_what_if_scenarios,
)
from src.services.simulator import (
    WhatIfScenarioOverrides,
    WhatIfSimulationRequest,
    balls_per_over_for,
)
from src.services.sqlite_store import (
    DEFAULT_DB_PATH,
    get_tactical_plan,
    list_tactical_plan_revisions,
)

_STRATEGY_WORKSPACE_LOCK = Lock()
_STRATEGY_WORKSPACE_CACHE: OrderedDict[tuple[Any, ...], "StrategyWorkspaceAssembleResponse"] = OrderedDict()


def clear_strategy_workspace_cache() -> None:
    """Clear bounded Strategy Lab workspace bundle cache."""
    with _STRATEGY_WORKSPACE_LOCK:
        _STRATEGY_WORKSPACE_CACHE.clear()

EPISTEMIC_STRATEGY_DISCLAIMER = (
    "Tactical plans combine observed historical Cricsheet evidence (Modules 3–4), calibrated "
    "model estimates (Module 5), and rule/proxy explanations (Module 6). Observed metrics are kept "
    "distinct from predictions and heuristics; statistical association never guarantees future match outcomes."
)


class FormatTacticalCapabilities(BaseModel):
    """Format- and gender-specific rules governing tactical planning."""

    canonical_format: str
    format_group: str
    gender: str
    balls_per_over: int
    is_multi_innings: bool
    supports_white_ball_phases: bool
    phases: list[str]
    innings_slots: list[str]
    predictive_model_supported: bool
    predictive_block_reason: Optional[str] = None
    notes: list[str] = Field(default_factory=list)


def compute_format_capabilities(canonical_format: str, gender: str = "male") -> FormatTacticalCapabilities:
    """Resolve format rules, phase definitions, Hundred 5-ball overs, and Test/FC multi-innings flags."""
    fmt_raw = str(canonical_format or "T20I").strip()
    fmt = next((k for k in FORMAT_TO_GROUP if k.lower() == fmt_raw.lower()), "T20I")
    grp = FORMAT_TO_GROUP.get(fmt, "T20")
    norm_gender = "female" if str(gender).lower() == "female" else "male"
    bpo = balls_per_over_for(fmt)
    is_multi = grp == "Test_FC"
    predictive_ok = not (is_multi and norm_gender == "female")
    block_reason = (
        f"Women's {fmt} predictive models remain intentionally blocked (UNSUPPORTED_MODEL_COHORT: "
        "only 24 historical matches available); historical rules and matchup/team evidence remain active."
        if not predictive_ok
        else None
    )
    notes: list[str] = []
    if fmt == "Hundred":
        notes.append("Hundred uses 5-ball overs (100 legal balls per innings).")
    if is_multi:
        notes.append("Multi-innings red-ball structure (1st–4th innings, declaration/follow-on, draw probability).")
    if grp == "ODI_LA":
        notes.append("Matchup SR and dismissal Empirical Bayes shrinkage is disabled for ODI/List-A per holdout backtest.")
    return FormatTacticalCapabilities(
        canonical_format=fmt,
        format_group=grp,
        gender=norm_gender,
        balls_per_over=bpo,
        is_multi_innings=is_multi,
        supports_white_ball_phases=not is_multi,
        phases=["new_ball", "middle_overs", "late_innings"] if is_multi else ["powerplay", "middle", "death"],
        innings_slots=["1st_innings", "2nd_innings", "3rd_innings", "4th_innings"]
        if is_multi
        else ["1st_innings", "2nd_innings"],
        predictive_model_supported=predictive_ok,
        predictive_block_reason=block_reason,
        notes=notes,
    )


class PlanDiffField(BaseModel):
    """Field-level difference between two tactical plans."""

    field: str
    left_value: Any
    right_value: Any
    changed: bool


class PlanComparisonResponse(BaseModel):
    """Structured side-by-side comparison of two saved tactical plans."""

    left_plan: dict[str, Any]
    right_plan: dict[str, Any]
    metadata_diffs: list[PlanDiffField]
    section_diffs: list[PlanDiffField]
    identical_sections: list[str]
    changed_sections: list[str]
    provenance: ProvenanceInfo


def compare_tactical_plans(db_path: Path, left_id: int, right_id: int) -> PlanComparisonResponse:
    """Compare two tactical plans across metadata, phase/innings structures, and pinned evidence."""
    left = get_tactical_plan(db_path, left_id)
    if left is None:
        raise AppHTTPException(status_code=404, code="PLAN_NOT_FOUND", message=f"Tactical plan '{left_id}' was not found.")
    right = get_tactical_plan(db_path, right_id)
    if right is None:
        raise AppHTTPException(status_code=404, code="PLAN_NOT_FOUND", message=f"Tactical plan '{right_id}' was not found.")

    left_revs = list_tactical_plan_revisions(db_path, left_id) or []
    right_revs = list_tactical_plan_revisions(db_path, right_id) or []
    left_enriched = {**left, "revisions_count": len(left_revs)}
    right_enriched = {**right, "revisions_count": len(right_revs)}

    meta_fields = [
        "title",
        "status",
        "plan_type",
        "match_format",
        "gender",
        "competition",
        "team_id",
        "opponent_team_id",
        "venue_id",
        "season",
        "revision_number",
    ]
    metadata_diffs = [
        PlanDiffField(
            field=f,
            left_value=left.get(f),
            right_value=right.get(f),
            changed=left.get(f) != right.get(f),
        )
        for f in meta_fields
    ]

    ldata = left.get("plan_data") or {}
    rdata = right.get("plan_data") or {}
    section_keys = sorted(
        {
            "notes",
            "match_objectives",
            "batting_strategy",
            "bowling_strategy",
            "phase_wise_plans",
            "innings_plans",
            "assumptions",
            "evidence_sources",
            "attached_recommendations",
            "pinned_matchups",
            "pinned_simulations",
            "pinned_explanations",
            *list(ldata.keys()),
            *list(rdata.keys()),
        }
    )
    section_diffs: list[PlanDiffField] = []
    identical: list[str] = []
    changed: list[str] = []
    for key in section_keys:
        lv = ldata.get(key)
        rv = rdata.get(key)
        is_changed = lv != rv
        section_diffs.append(PlanDiffField(field=key, left_value=lv, right_value=rv, changed=is_changed))
        if is_changed:
            changed.append(key)
        else:
            identical.append(key)

    return PlanComparisonResponse(
        left_plan=left_enriched,
        right_plan=right_enriched,
        metadata_diffs=metadata_diffs,
        section_diffs=section_diffs,
        identical_sections=identical,
        changed_sections=changed,
        provenance=load_provenance(),
    )


class StrategyWorkspaceAssembleRequest(BaseModel):
    """Unified tactical workspace bundle request reusing Modules 3–6."""

    our_team_id: Optional[str] = None
    opponent_team_id: str
    canonical_format: str = "T20I"
    gender: Literal["male", "female"] = "male"
    competition: Optional[str] = None
    venue_id: Optional[str] = None
    season: Optional[str] = None
    include_domestic: Optional[bool] = None
    include_super_over: bool = False
    batter_id: Optional[str] = None
    bowler_id: Optional[str] = None
    run_simulation: bool = True
    run_decision_explanation: bool = True
    innings_number: Optional[int] = Field(default=None, ge=1, le=4)
    current_score: Optional[int] = Field(default=None, ge=0, le=1500)
    overs_completed: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    wickets_lost: Optional[int] = Field(default=None, ge=0, le=9)
    target_runs: Optional[int] = Field(default=None, ge=1, le=1500)


class StrategyWorkspaceAssembleResponse(BaseModel):
    """Integrated multi-module tactical briefing payload for Strategy Lab."""

    disclaimer: str = EPISTEMIC_STRATEGY_DISCLAIMER
    capabilities: FormatTacticalCapabilities
    opponent_brief: Optional[dict[str, Any]] = None
    opponent_notice: Optional[str] = None
    matchup_duel: Optional[dict[str, Any]] = None
    matchup_notice: Optional[str] = None
    scenario_comparison: Optional[dict[str, Any]] = None
    scenario_notice: Optional[str] = None
    decision_explanation: Optional[dict[str, Any]] = None
    decision_notice: Optional[str] = None
    team_explanation: Optional[dict[str, Any]] = None
    venue_explanation: Optional[dict[str, Any]] = None
    provenance: ProvenanceInfo


def _default_simulation_state(caps: FormatTacticalCapabilities, req: StrategyWorkspaceAssembleRequest) -> WhatIfSimulationRequest:
    fmt = caps.canonical_format
    grp = caps.format_group
    if fmt == "Hundred":
        inn = req.innings_number or 2
        overs = req.overs_completed if req.overs_completed is not None else 10.0
        score = req.current_score if req.current_score is not None else 78
        wkts = req.wickets_lost if req.wickets_lost is not None else 3
        target = req.target_runs if req.target_runs is not None else (155 if inn == 2 else None)
    elif grp == "ODI_LA":
        inn = req.innings_number or 2
        overs = req.overs_completed if req.overs_completed is not None else 25.0
        score = req.current_score if req.current_score is not None else 135
        wkts = req.wickets_lost if req.wickets_lost is not None else 3
        target = req.target_runs if req.target_runs is not None else (275 if inn == 2 else None)
    elif grp == "Test_FC":
        inn = req.innings_number or 3
        overs = req.overs_completed if req.overs_completed is not None else 40.0
        score = req.current_score if req.current_score is not None else 130
        wkts = req.wickets_lost if req.wickets_lost is not None else 4
        target = req.target_runs
    else:
        inn = req.innings_number or 2
        overs = req.overs_completed if req.overs_completed is not None else 10.0
        score = req.current_score if req.current_score is not None else 85
        wkts = req.wickets_lost if req.wickets_lost is not None else 3
        target = req.target_runs if req.target_runs is not None else (175 if inn == 2 else None)

    return WhatIfSimulationRequest(
        scope="universal",
        canonical_format=fmt,  # type: ignore[arg-type]
        gender=caps.gender,  # type: ignore[arg-type]
        innings_number=inn,
        current_score=score,
        overs_completed=overs,
        wickets_lost=wkts,
        target_runs=target,
        batting_team_id=req.our_team_id,
        bowling_team_id=req.opponent_team_id,
        venue_id=req.venue_id,
        competition=req.competition,
        prior_team1_runs=290 if grp == "Test_FC" and inn >= 3 else 0,
        prior_team2_runs=265 if grp == "Test_FC" and inn >= 3 else 0,
        prior_match_overs=170.0 if grp == "Test_FC" and inn >= 3 else 0.0,
    )


def assemble_tactical_workspace(
    payload: StrategyWorkspaceAssembleRequest,
    db_path: Path = DEFAULT_DB_PATH,
    *,
    use_cache: bool = True,
) -> StrategyWorkspaceAssembleResponse:
    """Assemble integrated Modules 3–6 intelligence cleanly for Strategy Lab."""
    caps = compute_format_capabilities(payload.canonical_format, payload.gender)
    inc_dom = (
        payload.include_domestic
        if payload.include_domestic is not None
        else caps.canonical_format in {"First-Class", "List-A"}
    )
    ws_key = (
        payload.our_team_id,
        payload.opponent_team_id,
        caps.canonical_format,
        caps.gender,
        payload.competition,
        payload.venue_id,
        payload.season,
        inc_dom,
        payload.include_super_over,
        payload.batter_id,
        payload.bowler_id,
        payload.run_simulation,
        payload.run_decision_explanation,
        payload.innings_number,
        payload.current_score,
        payload.overs_completed,
        payload.wickets_lost,
        payload.target_runs,
    )
    if use_cache:
        with _STRATEGY_WORKSPACE_LOCK:
            hit = _STRATEGY_WORKSPACE_CACHE.get(ws_key)
            if hit is not None:
                _STRATEGY_WORKSPACE_CACHE.move_to_end(ws_key)
                return hit

    opponent_brief_dict: Optional[dict[str, Any]] = None
    opponent_notice: Optional[str] = None
    try:
        brief = build_tactical_matchup_brief(
            opponent_team_id=payload.opponent_team_id,
            our_team_id=payload.our_team_id,
            venue_id=payload.venue_id,
            scope="universal",
            canonical_format=caps.canonical_format,
            gender=caps.gender,
            competition=payload.competition,
            include_domestic=inc_dom,
            season=payload.season,
            include_super_over=payload.include_super_over,
        )
        opponent_brief_dict = brief.model_dump()
        if getattr(brief.opponent_profile, "data_status", "available") != "available":
            opponent_notice = f"Opponent profile status: {brief.opponent_profile.data_status}."
    except AppHTTPException as exc:
        opponent_notice = f"{exc.code}: {exc.message}"

    matchup_dict: Optional[dict[str, Any]] = None
    matchup_notice: Optional[str] = None
    if payload.batter_id and payload.bowler_id:
        try:
            duel = build_batter_vs_bowler_duel(
                batter_id=payload.batter_id,
                bowler_id=payload.bowler_id,
                scope="universal",
                canonical_format=caps.canonical_format,
                gender=caps.gender,
                competition=payload.competition,
                include_domestic=inc_dom,
                season=payload.season,
                venue_id=payload.venue_id,
                include_super_over=payload.include_super_over,
            )
            matchup_dict = duel.model_dump()
            if duel.data_status != "available":
                matchup_notice = f"Matchup sample gate: {duel.data_status} ({duel.summary.legal_balls} legal balls)."
        except AppHTTPException as exc:
            matchup_notice = f"{exc.code}: {exc.message}"

    scenario_dict: Optional[dict[str, Any]] = None
    scenario_notice: Optional[str] = None
    decision_dict: Optional[dict[str, Any]] = None
    decision_notice: Optional[str] = None

    base_req = _default_simulation_state(caps, payload)
    if not caps.predictive_model_supported:
        scenario_notice = caps.predictive_block_reason
        decision_notice = caps.predictive_block_reason
    else:
        if payload.run_simulation:
            try:
                scenarios = [
                    NamedScenarioInput(
                        name="Aggressive Tempo (+15 runs / +1 wkt)",
                        overrides=WhatIfScenarioOverrides(additional_runs=15, wickets_lost_delta=1),
                    ),
                    NamedScenarioInput(
                        name="Bowling Squeeze (+0 runs / +2 wkts)",
                        overrides=WhatIfScenarioOverrides(additional_runs=0, wickets_lost_delta=2),
                    ),
                ]
                cmp_res = compare_what_if_scenarios(
                    CompareScenariosRequest(baseline=base_req, scenarios=scenarios),
                    db_path=db_path,
                )
                scenario_dict = cmp_res.model_dump()
            except AppHTTPException as exc:
                scenario_notice = f"{exc.code}: {exc.message}"

        if payload.run_decision_explanation:
            try:
                sim_with_cf = base_req.model_copy(
                    update={"scenario": WhatIfScenarioOverrides(additional_runs=15, wickets_lost_delta=0)}
                )
                exp_res = explain_prediction_decision(
                    PredictionExplainRequest(simulation=sim_with_cf),
                    db_path=db_path,
                )
                decision_dict = exp_res.model_dump()
            except AppHTTPException as exc:
                decision_notice = f"{exc.code}: {exc.message}"

    team_exp_dict: Optional[dict[str, Any]] = None
    if opponent_brief_dict is not None:
        # Derive team summary directly from cached Module 3 profile to avoid redundant Parquet scans.
        prof = opponent_brief_dict.get("opponent_profile") or {}
        rec = prof.get("record_summary") or {}
        bat = prof.get("batting_profile") or {}
        bowl = prof.get("bowling_profile") or {}
        team_exp_dict = {
            "topic": "team",
            "team_id": opponent_brief_dict.get("opponent_team_id"),
            "team_name": opponent_brief_dict.get("opponent_team_name"),
            "summary": (
                f"{opponent_brief_dict.get('opponent_team_name')} ({caps.canonical_format} {caps.gender}): "
                f"Win% {(rec.get('normal_win_pct') or {}).get('display', 'N/A')}, "
                f"Bat RR {(bat.get('run_rate') or {}).get('display', 'N/A')}, "
                f"Bowl Econ {(bowl.get('economy_rate') or {}).get('display', 'N/A')}."
            ),
            "source_module": "opponent_exploitation_reuse",
            "provenance": opponent_brief_dict.get("provenance") or load_provenance("universal").model_dump(),
        }
    else:
        try:
            t_exp = explain_team(
                team_id=payload.opponent_team_id,
                scope="universal",
                canonical_format=caps.canonical_format,
                gender=caps.gender,
                season=payload.season,
            )
            team_exp_dict = t_exp.model_dump()
        except AppHTTPException:
            team_exp_dict = None

    venue_exp_dict: Optional[dict[str, Any]] = None
    if payload.venue_id:
        if opponent_brief_dict is not None and opponent_brief_dict.get("venue_exploitation"):
            vx = opponent_brief_dict["venue_exploitation"]
            venue_exp_dict = {
                "topic": "venue",
                "venue_id": vx.get("venue_id"),
                "venue_name": vx.get("venue_name"),
                "summary": f"{vx.get('venue_name')} venue priors derived from {opponent_brief_dict.get('opponent_team_name')} exploitation profile.",
                "source_module": "opponent_exploitation_reuse",
            }
        else:
            try:
                v_exp = explain_venue(
                    venue_id=payload.venue_id,
                    scope="universal",
                    canonical_format=caps.canonical_format,
                    gender=caps.gender,
                    season=payload.season,
                )
                venue_exp_dict = v_exp.model_dump()
            except AppHTTPException:
                venue_exp_dict = None

    ws_out = StrategyWorkspaceAssembleResponse(
        capabilities=caps,
        opponent_brief=opponent_brief_dict,
        opponent_notice=opponent_notice,
        matchup_duel=matchup_dict,
        matchup_notice=matchup_notice,
        scenario_comparison=scenario_dict,
        scenario_notice=scenario_notice,
        decision_explanation=decision_dict,
        decision_notice=decision_notice,
        team_explanation=team_exp_dict,
        venue_explanation=venue_exp_dict,
        provenance=load_provenance("universal"),
    )
    if use_cache:
        with _STRATEGY_WORKSPACE_LOCK:
            _STRATEGY_WORKSPACE_CACHE[ws_key] = ws_out
            if len(_STRATEGY_WORKSPACE_CACHE) > 16:
                _STRATEGY_WORKSPACE_CACHE.popitem(last=False)
    return ws_out
