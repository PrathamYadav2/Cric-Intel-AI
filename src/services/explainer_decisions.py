"""Phase H.3 Decision Explainer endpoints: Prediction, Match-Decision & Historical Review."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Optional

import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.dna_profiles import build_batting_dna_profile
from src.analytics.exploitation import (
    build_team_exploitation_profile,
    build_team_venue_exploitation,
)
from src.analytics.exploitation_rules import _default_unsupported_gaps
from src.analytics.matchup_finder import UNSUPPORTED_MATCHUP_NOTICES
from src.analytics.matchup_rules import build_alternative_matchups, build_lineup_intelligence
from src.analytics.model_explainer import (
    ASSOCIATION_DISCLAIMER,
    MatchPredictionExplanationResponse,
    explain_simulation_state,
)
from src.analytics.venues import compute_venue_stats
from src.api.filters import FORMAT_TO_GROUP
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.config.paths import DATA_MODELS_DIR, MODEL_REGISTRY_JSON, UNIVERSAL_TABLES
from src.ml.registry import get_model_run
from src.services.simulation_scenarios import (
    HEURISTIC_TACTICAL_DISCLAIMER,
    TacticalImpactRequest,
    TacticalImpactResponse,
    evaluate_tactical_impact,
    load_match_simulation_preset,
)
from src.services.simulator import (
    SIMULATION_DISCLAIMER,
    WhatIfScenarioOverrides,
    WhatIfSimulationRequest,
    WhatIfSimulationResponse,
    balls_per_over_for,
    run_what_if_simulation,
    validate_base_simulation_request,
)
from src.services.sqlite_store import DEFAULT_DB_PATH

CAPTAINCY_INTENT_UNAVAILABLE = (
    "Captaincy intent, dressing-room strategy, player fatigue/injury status, pitch moisture/wear, "
    "weather/dew, field placements, pace/spin classification, and batter handedness are not recorded "
    "in Cricsheet feeds and cannot be directly observed."
)

HISTORICAL_COUNTERFACTUAL_DISCLAIMER = (
    "Counterfactual historical review estimates how calibrated Phase 5 models would evaluate an "
    "alternative state strictly at the pre-outcome checkpoint; it shows statistical associations only "
    "and never proves or guarantees that an alternative decision would have changed the match result."
)


# ---------------------------------------------------------------------------
# Explainer-Owned Bounded LRU Evidence Caches (Pure Read-Only Historical Data)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=2)
def _cached_team_name_map() -> dict[str, str]:
    t_df = pd.read_parquet(UNIVERSAL_TABLES["teams"], columns=["team_id", "canonical_team_name"])
    return dict(zip(t_df["team_id"], t_df["canonical_team_name"]))


@lru_cache(maxsize=32)
def _cached_venue_stats(
    season: Optional[str],
    venue_id: str,
    canonical_format: str,
    gender: str,
    include_domestic: bool,
) -> Optional[dict[str, Any]]:
    v_df = compute_venue_stats(
        season=season,
        venue_id=venue_id,
        scope="universal",
        canonical_format=canonical_format,
        gender=gender,
        include_domestic=include_domestic,
    )
    if v_df.empty:
        return None
    vr = v_df.iloc[0]
    chase_pct = float(vr["chase_win_pct"]) if pd.notna(vr.get("chase_win_pct")) else None
    avg_1st = float(vr["avg_1st_innings_score"]) if pd.notna(vr.get("avg_1st_innings_score")) else None
    return {
        "venue_id": venue_id,
        "venue_name": str(vr["canonical_venue_name"]),
        "matches_played": int(vr["total_matches"]),
        "avg_1st_innings_score": round(avg_1st, 2) if avg_1st is not None else None,
        "chase_win_pct": round(chase_pct, 2) if chase_pct is not None else None,
        "is_low_sample": bool(vr["is_low_sample"]),
    }


@lru_cache(maxsize=32)
def _cached_team_exploitation(
    team_id: str,
    canonical_format: str,
    gender: str,
    include_domestic: bool,
    season: Optional[str],
) -> Any:
    return build_team_exploitation_profile(
        team_id,
        scope="universal",
        canonical_format=canonical_format,
        gender=gender,
        include_domestic=include_domestic,
        season=season,
    )


@lru_cache(maxsize=32)
def _cached_team_venue_exploitation(
    team_id: str,
    venue_id: str,
    canonical_format: str,
    gender: str,
    include_domestic: bool,
    season: Optional[str],
) -> Any:
    return build_team_venue_exploitation(
        team_id,
        venue_id,
        scope="universal",
        canonical_format=canonical_format,
        gender=gender,
        include_domestic=include_domestic,
        season=season,
    )


@lru_cache(maxsize=32)
def _cached_lineup_intelligence(
    bowler_id: str,
    batter_ids_tuple: tuple[str, ...],
    batting_team_id: Optional[str],
    canonical_format: str,
    gender: str,
    phase: Optional[str],
    include_domestic: bool,
    venue_id: Optional[str],
) -> Any:
    return build_lineup_intelligence(
        bowler_id,
        batter_ids=list(batter_ids_tuple) if batter_ids_tuple else None,
        batting_team_id=None if batter_ids_tuple else batting_team_id,
        scope="universal",
        canonical_format=canonical_format,
        gender=gender,
        phase=phase,
        include_domestic=include_domestic,
        venue_id=venue_id,
    )


@lru_cache(maxsize=32)
def _cached_alternative_matchups(
    target_player_id: str,
    candidate_team_id: Optional[str],
    exclude_player_id: Optional[str],
    canonical_format: str,
    gender: str,
    phase: Optional[str],
    include_domestic: bool,
) -> Any:
    return build_alternative_matchups(
        target_player_id,
        role="find_bowlers_for_batter",
        candidate_team_id=candidate_team_id,
        exclude_player_id=exclude_player_id,
        limit=3,
        scope="universal",
        canonical_format=canonical_format,
        gender=gender,
        phase=phase,
        include_domestic=include_domestic,
    )


# ---------------------------------------------------------------------------
# Shared Helpers
# ---------------------------------------------------------------------------


def _collect_model_metadata(
    models_used: list[dict[str, Any]],
    *,
    db_path: Path = DEFAULT_DB_PATH,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in models_used:
        mid = str(item.get("model_id", ""))
        if not mid or mid in seen:
            continue
        seen.add(mid)
        rec = get_model_run(mid, db_path=db_path, registry_json_path=registry_json_path)
        if rec is not None:
            records.append(
                {
                    "model_id": rec["model_id"],
                    "model_name": rec["model_name"],
                    "model_version": rec["model_version"],
                    "task_type": rec["task_type"],
                    "format_group": rec["format_group"],
                    "gender": rec["gender"],
                    "supported_formats": rec["supported_formats"],
                    "train_period": rec["train_period"],
                    "val_period": rec["val_period"],
                    "test_period": rec["test_period"],
                    "evaluation_metrics": rec["evaluation_metrics"],
                    "baseline_metrics": rec["baseline_metrics"],
                    "limitations": rec["limitations"],
                }
            )
        else:
            records.append(dict(item))
    return records


def _format_prob_summary(sim_res: WhatIfSimulationResponse, req: WhatIfSimulationRequest) -> str:
    pred = sim_res.baseline_prediction
    if pred.team1_win_probability is not None:
        return (
            f"{req.canonical_format} ({req.gender}) innings {req.innings_number} state "
            f"({req.current_score}/{req.wickets_lost} after {req.overs_completed} ov): "
            f"estimated Team 1 win {pred.team1_win_probability * 100:.1f}%, "
            f"Team 2 win {(pred.team2_win_probability or 0.0) * 100:.1f}%, "
            f"draw {(pred.draw_probability or 0.0) * 100:.1f}%."
        )
    win_pct = (pred.batting_team_win_probability or 0.0) * 100.0
    score_part = (
        f"; projected innings total {pred.projected_score_mean:.1f} "
        f"(P25 {pred.projected_score_p25:.1f} – P75 {pred.projected_score_p75:.1f})"
        if pred.projected_score_mean is not None
        and pred.projected_score_p25 is not None
        and pred.projected_score_p75 is not None
        else ""
    )
    return (
        f"{req.canonical_format} ({req.gender}) innings {req.innings_number} state "
        f"({req.current_score}/{req.wickets_lost} after {req.overs_completed} ov): "
        f"estimated batting-team win probability {win_pct:.1f}%{score_part}."
    )


def _driver_bullets(attr_res: MatchPredictionExplanationResponse) -> list[str]:
    bullets: list[str] = []
    for me in attr_res.model_explanations:
        unit_lbl = "runs" if me.contribution_unit == "runs" else me.contribution_unit
        pos = ", ".join(
            f"{d.label} ({d.contribution:+.3f} {unit_lbl})"
            for d in me.top_positive_drivers[:2]
        ) or "none"
        neg = ", ".join(
            f"{d.label} ({d.contribution:+.3f} {unit_lbl})"
            for d in me.top_negative_drivers[:2]
        ) or "none"
        cls_txt = f" [{me.target_class}]" if me.target_class else ""
        bullets.append(
            f"{me.model_id}{cls_txt} exact attributions ({me.methodology}): "
            f"top upward drivers [{pos}]; top downward drivers [{neg}]."
        )
    for cf in attr_res.counterfactual_explanations:
        unit_lbl = "runs" if cf.contribution_unit == "runs" else cf.contribution_unit
        top_chg = ", ".join(
            f"{d.label} ({d.delta_contribution:+.3f} {unit_lbl})"
            for d in cf.feature_deltas[:3]
        ) or "no changed inputs"
        prob_part = (
            f" (probability delta {cf.probability_delta * 100:+.2f} pp)"
            if cf.probability_delta is not None
            else ""
        )
        bullets.append(
            f"Counterfactual {cf.model_id} change ({cf.raw_delta:+.3f} {unit_lbl}{prob_part}): "
            f"driven by {top_chg}."
        )
    return bullets


def _decision_unsupported_gaps(fmt: str) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = [
        {
            "metric_key": "captaincy_intent_and_field_placements",
            "title": "Captaincy Intent, Match Plans & Field Placements",
            "status": "unsupported",
            "reason": CAPTAINCY_INTENT_UNAVAILABLE,
        }
    ]
    seen.add("captaincy_intent_and_field_placements")
    for u in UNSUPPORTED_MATCHUP_NOTICES:
        if u.metric_key not in seen:
            seen.add(u.metric_key)
            out.append({"metric_key": u.metric_key, "title": u.label, "status": "unsupported", "reason": u.reason})
    for g in _default_unsupported_gaps(fmt):
        if g.metric_key not in seen:
            seen.add(g.metric_key)
            out.append({"metric_key": g.metric_key, "title": g.title, "status": "unsupported", "reason": g.reason})
    return out


# ---------------------------------------------------------------------------
# 1. POST /api/v1/explainer/prediction
# ---------------------------------------------------------------------------


class PredictionExplainRequest(BaseModel):
    """Explain calibrated Phase 5 predictions using exact H.2 linear/logistic/softmax attributions."""

    simulation: WhatIfSimulationRequest
    target_class: Optional[str] = Field(default=None, max_length=32)
    question: Optional[str] = Field(default=None, max_length=300)


class PredictionExplainResponse(BaseModel):
    """Prediction explanation pairing simulated probabilities/scores with exact H.2 attributions."""

    topic: Literal["prediction"] = "prediction"
    question_or_decision: str
    is_estimate: Literal[True] = True
    proves_causation: Literal[False] = False
    uses_external_shap_or_lime: Literal[False] = False
    methodology: Literal["exact_linear_additive"] = "exact_linear_additive"
    summary: str
    bullet_points: list[str]
    simulation_result: WhatIfSimulationResponse
    attribution_result: MatchPredictionExplanationResponse
    model_metadata: list[dict[str, Any]]
    limitations: list[str]
    unsupported_gaps: list[dict[str, Any]]
    provenance: ProvenanceInfo


def explain_prediction_decision(
    req: PredictionExplainRequest,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> PredictionExplainResponse:
    """Synthesize What-If simulation output with exact closed-form H.2 feature attributions."""
    sim_res = run_what_if_simulation(
        req.simulation,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
    )
    attr_res = explain_simulation_state(
        req.simulation,
        target_class=req.target_class,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
    )
    meta = _collect_model_metadata(
        sim_res.models_used, db_path=db_path, registry_json_path=registry_json_path
    )

    bullets = [_format_prob_summary(sim_res, req.simulation)]
    if sim_res.scenario_comparison is not None:
        sc = sim_res.scenario_comparison
        if sc.batting_team_win_prob_delta is not None:
            bullets.append(
                f"What-If scenario ({sc.scenario_description}) shifts estimated win probability by "
                f"{sc.batting_team_win_prob_delta * 100:+.2f} percentage points."
            )
        elif sc.projected_score_delta is not None:
            bullets.append(
                f"What-If scenario ({sc.scenario_description}) shifts projected innings total by "
                f"{sc.projected_score_delta:+.1f} runs."
            )
    bullets.extend(_driver_bullets(attr_res))
    if attr_res.feature_fallbacks:
        bullets.append(
            f"Causal prior fallbacks triggered ({len(attr_res.feature_fallbacks)}): "
            + "; ".join(attr_res.feature_fallbacks[:3])
        )

    summary = bullets[0]
    if len(bullets) > 1:
        summary = f"{bullets[0]} {bullets[1]}"

    limitations = [
        SIMULATION_DISCLAIMER,
        ASSOCIATION_DISCLAIMER,
        CAPTAINCY_INTENT_UNAVAILABLE,
    ]
    for m in meta:
        lim = m.get("limitations")
        if lim:
            limitations.append(f"{m['model_id']}: {lim}")

    return PredictionExplainResponse(
        question_or_decision=req.question
        or f"Explain Phase 5 prediction for {req.simulation.canonical_format} ({req.simulation.gender}) innings {req.simulation.innings_number}",
        summary=summary,
        bullet_points=bullets,
        simulation_result=sim_res,
        attribution_result=attr_res,
        model_metadata=meta,
        limitations=list(dict.fromkeys(limitations)),
        unsupported_gaps=[g.model_dump() for g in attr_res.unsupported_gaps],
        provenance=sim_res.provenance,
    )


# ---------------------------------------------------------------------------
# 2. POST /api/v1/explainer/match-decision
# ---------------------------------------------------------------------------


class MatchDecisionExplainRequest(BaseModel):
    """Explain a match tactical decision synthesizing Modules 2–4 evidence and Module 5 / H.2."""

    decision_type: Literal["toss_venue_choice", "bowling_selection", "batting_order_shift"]
    simulation: WhatIfSimulationRequest
    question: Optional[str] = Field(default=None, max_length=300)
    season: Optional[str] = None
    # Bowling selection fields
    bowler_id: Optional[str] = None
    batter_ids: Optional[list[str]] = None
    allocated_overs: float = Field(default=2.0, gt=0.0, le=10.0)
    phase: Optional[str] = None
    # Batting order shift fields
    promoted_batter_id: Optional[str] = None
    replaced_batter_id: Optional[str] = None
    horizon_overs: float = Field(default=4.0, gt=0.0, le=20.0)
    include_alternatives: bool = True


class MatchDecisionExplainResponse(BaseModel):
    """Evidence-backed tactical decision explanation with explicit proxy and missing-signal labels."""

    topic: Literal["match_decision"] = "match_decision"
    decision_type: Literal["toss_venue_choice", "bowling_selection", "batting_order_shift"]
    question_or_decision: str
    is_heuristic_proxy: bool
    uses_native_player_ml: Literal[False] = False
    is_estimate: Literal[True] = True
    proves_causation: Literal[False] = False
    canonical_format: str
    format_group: str
    gender: str
    balls_per_over: int
    summary: str
    bullet_points: list[str]
    evidence_modules_used: list[str]
    statistical_evidence: dict[str, Any]
    tactical_proxy_result: Optional[TacticalImpactResponse] = None
    attribution_result: Optional[MatchPredictionExplanationResponse] = None
    confidence: Optional[dict[str, Any]] = None
    unavailable_signals: list[str]
    limitations: list[str]
    unsupported_gaps: list[dict[str, Any]]
    provenance: ProvenanceInfo


def explain_match_decision(
    req: MatchDecisionExplainRequest,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> MatchDecisionExplainResponse:
    """Synthesize Module 2/3/4/5 evidence and H.2 attributions for tactical cricket decisions."""
    base = req.simulation
    fg, bpo, _ = validate_base_simulation_request(base)
    if fg == "Test_FC" and base.gender == "female":
        raise AppHTTPException(
            status_code=400,
            code="UNSUPPORTED_MODEL_COHORT",
            message=(
                "Women's Test / First-Class predictive simulation and match-decision evaluation are "
                "blocked because only 24 historical matches exist in the validated registry."
            ),
        )

    bullets: list[str] = []
    evidence: dict[str, Any] = {}
    modules_used: list[str] = ["module_6_model_explainer"]
    proxy_res: Optional[TacticalImpactResponse] = None
    attr_res: Optional[MatchPredictionExplanationResponse] = None
    confidence: Optional[dict[str, Any]] = None
    limitations: list[str] = [
        CAPTAINCY_INTENT_UNAVAILABLE,
        ASSOCIATION_DISCLAIMER,
        SIMULATION_DISCLAIMER,
    ]
    is_proxy = req.decision_type in ("bowling_selection", "batting_order_shift")

    if req.decision_type == "toss_venue_choice":
        bat_req = base.model_copy(update={"toss_decision": "bat", "scenario": None})
        field_req = base.model_copy(update={"toss_decision": "field", "scenario": None})
        bat_sim = run_what_if_simulation(
            bat_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
        )
        field_sim = run_what_if_simulation(
            field_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
        )
        attr_res = explain_simulation_state(
            base.model_copy(update={"scenario": None}),
            db_path=db_path,
            models_dir=models_dir,
            registry_json_path=registry_json_path,
        )
        modules_used.append("module_5_what_if_simulator")

        p_bat = bat_sim.baseline_prediction.batting_team_win_probability
        p_field = field_sim.baseline_prediction.batting_team_win_probability
        diff_pp = round((p_bat - p_field) * 100.0, 2) if (p_bat is not None and p_field is not None) else None
        evidence["model_toss_comparison"] = {
            "chosen_toss_decision": base.toss_decision,
            "bat_first_win_prob": p_bat,
            "field_first_win_prob": p_field,
            "bat_vs_field_delta_pp": diff_pp,
            "bat_projected_score": bat_sim.baseline_prediction.projected_score_mean,
            "field_projected_score": field_sim.baseline_prediction.projected_score_mean,
        }
        if diff_pp is not None:
            bullets.append(
                f"Model toss sensitivity ({base.canonical_format}, {base.gender}): batting-first win estimate "
                f"{p_bat * 100:.1f}% vs fielding-first {p_field * 100:.1f}% ({diff_pp:+.2f} pp for bat vs field)."
            )
        elif bat_sim.baseline_prediction.team1_win_probability is not None:
            bullets.append(
                f"Test/FC toss model check ({base.toss_decision}): Team 1 win "
                f"{bat_sim.baseline_prediction.team1_win_probability * 100:.1f}% (bat) vs "
                f"{(field_sim.baseline_prediction.team1_win_probability or 0.0) * 100:.1f}% (field)."
            )

        if base.venue_id:
            v_hist = _cached_venue_stats(
                req.season,
                base.venue_id,
                base.canonical_format,
                base.gender,
                bool(base.competition_tier == "domestic"),
            )
            if v_hist is not None:
                evidence["venue_history"] = dict(v_hist)
                bullets.append(
                    f"Venue baseline ({v_hist['venue_name']}, {v_hist['matches_played']} matches): "
                    f"avg 1st-innings score {v_hist['avg_1st_innings_score']}, "
                    f"chase win rate {v_hist['chase_win_pct']}%."
                )

        if base.batting_team_id:
            try:
                t_prof = _cached_team_exploitation(
                    base.batting_team_id,
                    base.canonical_format,
                    base.gender,
                    bool(base.competition_tier == "domestic"),
                    req.season,
                )
                modules_used.append("module_3_opponent_exploitation")
                splits_map = {sp.split_key: sp for sp in t_prof.chasing_vs_setting.splits}
                bf_sp = splits_map.get("batting_first")
                ch_sp = splits_map.get("chasing")
                bf_win = bf_sp.win_pct if bf_sp is not None else None
                ch_win = ch_sp.win_pct if ch_sp is not None else None
                evidence["team_chasing_vs_setting"] = {
                    "team_id": t_prof.team_id,
                    "team_name": t_prof.team_name,
                    "batting_first_win_pct": bf_win,
                    "chasing_win_pct": ch_win,
                    "chase_minus_set_win_pct": t_prof.chasing_vs_setting.chase_minus_set_win_pct,
                    "data_status": t_prof.data_status,
                }
                matches_n = int(t_prof.record_summary.matches_played.value or 0)
                bullets.append(
                    f"{t_prof.team_name} split ({matches_n} matches): batting first win "
                    f"{bf_win}% vs chasing win {ch_win}%."
                )
                if base.venue_id:
                    tv = _cached_team_venue_exploitation(
                        base.batting_team_id,
                        base.venue_id,
                        base.canonical_format,
                        base.gender,
                        bool(base.competition_tier == "domestic"),
                        req.season,
                    )
                    evidence["team_venue_record"] = {
                        "matches_played": tv.team_matches_at_venue,
                        "win_pct": tv.team_win_pct_at_venue,
                        "data_status": tv.team_data_status,
                    }
            except AppHTTPException:
                pass

    elif req.decision_type == "bowling_selection":
        if not req.bowler_id:
            raise AppHTTPException(
                status_code=400,
                code="MISSING_DECISION_CONTEXT",
                message="bowler_id is required when decision_type='bowling_selection'.",
            )
        if not req.batter_ids and not base.batting_team_id:
            raise AppHTTPException(
                status_code=400,
                code="MISSING_DECISION_CONTEXT",
                message="Provide batter_ids or simulation.batting_team_id for bowling_selection evaluation.",
            )
        tac_req = TacticalImpactRequest(
            baseline=base,
            mode="bowling_strategy",
            bowler_id=req.bowler_id,
            batter_ids=req.batter_ids,
            batting_team_id=base.batting_team_id,
            allocated_overs=req.allocated_overs,
            phase=req.phase,
        )
        proxy_res = evaluate_tactical_impact(
            tac_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
        )
        modules_used.extend(["module_4_matchup_finder", "module_5_tactical_proxy"])
        limitations.insert(0, HEURISTIC_TACTICAL_DISCLAIMER)

        # Hydrate Module 4 lineup evidence + bounded-cached alternatives
        lineup = _cached_lineup_intelligence(
            req.bowler_id,
            tuple(req.batter_ids or ()),
            base.batting_team_id,
            base.canonical_format,
            base.gender,
            req.phase,
            bool(base.competition_tier == "domestic"),
            base.venue_id,
        )
        conf_dict = {
            "score": lineup.confidence_score,
            "strength": lineup.evidence_strength,
            "status": lineup.status,
        }
        evidence["lineup_matchup"] = {
            "bowler_id": lineup.bowler_id,
            "bowler_name": lineup.bowler_name,
            "total_balls_faced": lineup.total_balls_faced,
            "total_bowler_wickets": lineup.total_bowler_wickets,
            "overall_economy_vs_lineup": lineup.overall_economy_vs_lineup,
            "data_status": lineup.data_status,
            "confidence": conf_dict,
        }
        confidence = conf_dict
        bullets.append(
            f"Heuristic Proxy Notice: Approved Phase 5 models lack player IDs; translating "
            f"{lineup.bowler_name} historical rate ({proxy_res.supporting_evidence.observed_rate} "
            f"RPO over {proxy_res.supporting_evidence.sample_balls} balls, status={lineup.data_status}) "
            f"into counterfactual delta ({proxy_res.proxy_overrides_applied.additional_runs:+d} runs, "
            f"{proxy_res.proxy_overrides_applied.wickets_lost_delta:+d} wkts over {req.allocated_overs} ov)."
        )
        if proxy_res.batting_team_win_prob_delta is not None:
            bullets.append(
                f"Estimated scoreboard proxy shift: batting-team win probability "
                f"{proxy_res.batting_team_win_prob_delta * 100:+.2f} pp (defending side "
                f"{-proxy_res.batting_team_win_prob_delta * 100:+.2f} pp)."
            )
        if req.batter_ids and req.include_alternatives:
            try:
                alts = _cached_alternative_matchups(
                    req.batter_ids[0],
                    base.bowling_team_id,
                    req.bowler_id,
                    base.canonical_format,
                    base.gender,
                    req.phase,
                    bool(base.competition_tier == "domestic"),
                )
                evidence["alternative_bowlers"] = [
                    {
                        "player_id": a.player_id,
                        "player_name": a.player_name,
                        "balls_faced": a.balls_faced,
                        "economy_rate": a.observed_economy_rate,
                        "confidence_score": a.confidence_score,
                        "rationale": a.rationale,
                    }
                    for a in alts.alternatives
                ]
            except AppHTTPException:
                pass

        proxy_sim_req = base.model_copy(update={"scenario": proxy_res.proxy_overrides_applied})
        attr_res = explain_simulation_state(
            proxy_sim_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
        )
        bullets.extend(_driver_bullets(attr_res))

    else:  # batting_order_shift
        if not req.promoted_batter_id:
            raise AppHTTPException(
                status_code=400,
                code="MISSING_DECISION_CONTEXT",
                message="promoted_batter_id is required when decision_type='batting_order_shift'.",
            )
        tac_req = TacticalImpactRequest(
            baseline=base,
            mode="batting_order",
            promoted_batter_id=req.promoted_batter_id,
            replaced_batter_id=req.replaced_batter_id,
            horizon_overs=req.horizon_overs,
        )
        proxy_res = evaluate_tactical_impact(
            tac_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
        )
        modules_used.extend(["module_2_cricket_dna", "module_5_tactical_proxy"])
        limitations.insert(0, HEURISTIC_TACTICAL_DISCLAIMER)

        prom_dna, _, _ = build_batting_dna_profile(
            req.promoted_batter_id,
            scope="universal",
            canonical_format=base.canonical_format,
            gender=base.gender,
            include_domestic=(base.competition_tier == "domestic"),
        )
        evidence["promoted_batter_dna"] = {
            "player_id": prom_dna.player_id,
            "name": prom_dna.name,
            "runs": prom_dna.scoring_profile.total_runs.value,
            "balls_faced": prom_dna.scoring_profile.balls_faced.value,
            "strike_rate": prom_dna.scoring_profile.strike_rate.value,
            "boundary_pct": prom_dna.scoring_profile.boundary_pct.value,
            "data_status": prom_dna.data_status,
        }
        bullets.append(
            f"Heuristic Proxy Notice: Approved Phase 5 models lack batting-position features; "
            f"{prom_dna.name} historical DNA ({prom_dna.scoring_profile.strike_rate.value} SR over "
            f"{prom_dna.scoring_profile.balls_faced.value} balls, status={prom_dna.data_status}) "
            f"is translated over {req.horizon_overs} ov into counterfactual proxy "
            f"({proxy_res.proxy_overrides_applied.additional_runs:+d} runs)."
        )
        if proxy_res.batting_team_win_prob_delta is not None:
            bullets.append(
                f"Estimated scoreboard proxy shift: batting-team win probability "
                f"{proxy_res.batting_team_win_prob_delta * 100:+.2f} pp."
            )
        proxy_sim_req = base.model_copy(update={"scenario": proxy_res.proxy_overrides_applied})
        attr_res = explain_simulation_state(
            proxy_sim_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
        )
        bullets.extend(_driver_bullets(attr_res))

    return MatchDecisionExplainResponse(
        decision_type=req.decision_type,
        question_or_decision=req.question
        or f"Explain {req.decision_type.replace('_', ' ')} decision in {base.canonical_format} ({base.gender})",
        is_heuristic_proxy=is_proxy,
        canonical_format=base.canonical_format,
        format_group=fg,
        gender=base.gender,
        balls_per_over=bpo,
        summary=" ".join(bullets[:2]),
        bullet_points=bullets,
        evidence_modules_used=list(dict.fromkeys(modules_used)),
        statistical_evidence=evidence,
        tactical_proxy_result=proxy_res,
        attribution_result=attr_res,
        confidence=confidence,
        unavailable_signals=[
            "captaincy_intent_and_dressing_room_plans",
            "bowling_style_pace_vs_spin",
            "batter_handedness",
            "field_placement_coordinates",
            "pitch_wear_moisture_and_weather_dew",
        ],
        limitations=list(dict.fromkeys(limitations)),
        unsupported_gaps=_decision_unsupported_gaps(base.canonical_format),
        provenance=load_provenance("universal"),
    )


# ---------------------------------------------------------------------------
# 3. POST /api/v1/explainer/historical-review
# ---------------------------------------------------------------------------


class HistoricalReviewRequest(BaseModel):
    """Review a completed historical match strictly from a leak-free pre-outcome checkpoint."""

    match_id: str = Field(..., min_length=1, max_length=64)
    innings_number: Optional[int] = Field(default=None, ge=1, le=4)
    overs_checkpoint: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    alternative_scenario: Optional[WhatIfScenarioOverrides] = None
    target_class: Optional[str] = Field(default=None, max_length=32)
    question: Optional[str] = Field(default=None, max_length=300)


class HistoricalReviewResponse(BaseModel):
    """Checkpoint-isolated historical review separating causal prediction from post-hoc result."""

    topic: Literal["historical_review"] = "historical_review"
    match_id: str
    match_date: str
    competition: Optional[str] = None
    canonical_format: str
    format_group: str
    gender: str
    balls_per_over: int
    question_or_decision: str
    is_estimate: Literal[True] = True
    proves_causation: Literal[False] = False
    summary: str
    bullet_points: list[str]
    checkpoint_state: dict[str, Any]
    observed_match_outcome: dict[str, Any]
    causal_guard: dict[str, Any]
    simulation_result: WhatIfSimulationResponse
    attribution_result: MatchPredictionExplanationResponse
    model_metadata: list[dict[str, Any]]
    counterfactual_disclaimer: str = HISTORICAL_COUNTERFACTUAL_DISCLAIMER
    limitations: list[str]
    unsupported_gaps: list[dict[str, Any]]
    provenance: ProvenanceInfo


def explain_historical_review(
    req: HistoricalReviewRequest,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    models_dir: Path = DATA_MODELS_DIR,
    registry_json_path: Path = MODEL_REGISTRY_JSON,
) -> HistoricalReviewResponse:
    """Audit a historical match at an in-play checkpoint with strict zero-leakage isolation."""
    preset = load_match_simulation_preset(
        req.match_id,
        innings_number=req.innings_number,
        overs_checkpoint=req.overs_checkpoint,
    )
    sim_req = preset.simulation_request.model_copy(
        update={"scenario": req.alternative_scenario}
    )

    sim_res = run_what_if_simulation(
        sim_req, db_path=db_path, models_dir=models_dir, registry_json_path=registry_json_path
    )
    attr_res = explain_simulation_state(
        sim_req,
        target_class=req.target_class,
        db_path=db_path,
        models_dir=models_dir,
        registry_json_path=registry_json_path,
    )
    meta = _collect_model_metadata(
        sim_res.models_used, db_path=db_path, registry_json_path=registry_json_path
    )

    # Read actual match outcome ONLY for post-hoc comparison display (never passed into simulation/priors)
    m_df = pd.read_parquet(
        UNIVERSAL_TABLES["matches"],
        filters=[("match_id", "==", preset.match_id)],
    )
    m_row = m_df.iloc[0]
    t_map = _cached_team_name_map()
    w_id = str(m_row["winner_team_id"]) if pd.notna(m_row.get("winner_team_id")) else None
    tw_id = str(m_row["toss_winner_team_id"]) if pd.notna(m_row.get("toss_winner_team_id")) else None

    observed_outcome = {
        "note": "Observed post-hoc match outcome — strictly excluded from causal checkpoint inputs and model features.",
        "outcome_result": str(m_row["outcome_result"]) if pd.notna(m_row.get("outcome_result")) else None,
        "winner_team_id": w_id,
        "winner_team_name": t_map.get(w_id, m_row.get("raw_winner")) if w_id else None,
        "win_by_runs": int(m_row["win_by_runs"]) if pd.notna(m_row.get("win_by_runs")) else None,
        "win_by_wickets": int(m_row["win_by_wickets"]) if pd.notna(m_row.get("win_by_wickets")) else None,
        "win_by_innings": bool(m_row["win_by_innings"]) if pd.notna(m_row.get("win_by_innings")) else None,
        "toss_winner_team_name": t_map.get(tw_id, m_row.get("raw_toss_winner")) if tw_id else None,
        "toss_decision": str(m_row["toss_decision"]) if pd.notna(m_row.get("toss_decision")) else None,
    }

    checkpoint_state = {
        "innings_number": sim_req.innings_number,
        "batting_team_id": sim_req.batting_team_id,
        "batting_team_name": preset.batting_team_name,
        "bowling_team_id": sim_req.bowling_team_id,
        "bowling_team_name": preset.bowling_team_name,
        "venue_id": sim_req.venue_id,
        "venue_name": preset.venue_name,
        "current_score": sim_req.current_score,
        "wickets_lost": sim_req.wickets_lost,
        "checkpoint_overs": preset.checkpoint_overs,
        "checkpoint_balls": preset.checkpoint_balls,
        "total_innings_legal_balls": preset.total_innings_legal_balls,
        "target_runs": sim_req.target_runs,
    }

    causal_guard = {
        "reference_date_cutoff": preset.match_date,
        "excluded_match_id": preset.match_id,
        "checkpoint_balls": preset.checkpoint_balls,
        "total_innings_legal_balls": preset.total_innings_legal_balls,
        "strict_no_future_leakage": True,
        "observed_outcome_excluded_from_model_inputs": True,
        "note": preset.causal_guard_note,
    }

    bullets = [
        (
            f"Pre-outcome checkpoint ({preset.match_id}, {preset.match_date}, {preset.canonical_format}): "
            f"{preset.batting_team_name or 'Batting team'} at {sim_req.current_score}/{sim_req.wickets_lost} "
            f"after {preset.checkpoint_overs} ov (cutoff {preset.checkpoint_balls} legal balls < match total)."
        ),
        _format_prob_summary(sim_res, sim_req),
        (
            f"Observed post-hoc match outcome: "
            f"{observed_outcome['winner_team_name'] or observed_outcome['outcome_result'] or 'undecided'}"
            + (
                f" won by {observed_outcome['win_by_runs']} runs."
                if observed_outcome["win_by_runs"] is not None
                else (
                    f" won by {observed_outcome['win_by_wickets']} wickets."
                    if observed_outcome["win_by_wickets"] is not None
                    else "."
                )
            )
        ),
    ]
    if sim_res.scenario_comparison is not None:
        sc = sim_res.scenario_comparison
        delta_txt = (
            f"{sc.batting_team_win_prob_delta * 100:+.2f} pp win prob"
            if sc.batting_team_win_prob_delta is not None
            else (
                f"{sc.projected_score_delta:+.1f} projected runs"
                if sc.projected_score_delta is not None
                else "evaluated"
            )
        )
        bullets.append(
            f"Counterfactual comparison ({sc.scenario_description}): {delta_txt}; "
            "this statistical delta does not prove the alternative would certainly have changed the outcome."
        )
    bullets.extend(_driver_bullets(attr_res))

    limitations = [
        HISTORICAL_COUNTERFACTUAL_DISCLAIMER,
        ASSOCIATION_DISCLAIMER,
        CAPTAINCY_INTENT_UNAVAILABLE,
    ]
    return HistoricalReviewResponse(
        match_id=preset.match_id,
        match_date=preset.match_date,
        competition=preset.competition,
        canonical_format=preset.canonical_format,
        format_group=preset.format_group,
        gender=preset.gender,
        balls_per_over=preset.balls_per_over,
        question_or_decision=req.question
        or f"Historical checkpoint review for {preset.match_id} at {preset.checkpoint_overs} ov",
        summary=f"{bullets[0]} {bullets[1]}",
        bullet_points=bullets,
        checkpoint_state=checkpoint_state,
        observed_match_outcome=observed_outcome,
        causal_guard=causal_guard,
        simulation_result=sim_res,
        attribution_result=attr_res,
        model_metadata=meta,
        limitations=list(dict.fromkeys(limitations)),
        unsupported_gaps=[g.model_dump() for g in attr_res.unsupported_gaps],
        provenance=preset.provenance,
    )
