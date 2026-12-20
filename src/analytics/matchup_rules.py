"""Phase F.3 Matchup Confidence Engine, Tactical Assessments, and Alternative Matchup Finder."""

from __future__ import annotations

from typing import Iterable, Literal, Optional

import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.data_loader import is_universal_scope, load_players_lookup
from src.analytics.dna_profiles import DataStatus, UnsupportedMetricNotice
from src.analytics.exploitation import CORRELATION_NOTE
from src.analytics.exploitation_rules import (
    ConfidenceBreakdown,
    EvidenceStrength,
    FORMAT_HIGH_TARGETS,
    RecommendationStatus,
    UnsupportedGapEntry,
    compute_confidence_score,
)
from src.analytics.matchup_context import (
    MAX_MATRIX_PLAYERS,
    check_matchup_cohort_isolation,
    load_matchup_batch_context,
    resolve_team_active_players,
    verify_player_exists,
    verify_team_exists,
)
from src.analytics.matchup_finder import (
    BatterVsAttackProfile,
    BatterVsBowlerDuelProfile,
    BowlerVsLineupProfile,
    MatchupCandidateItem,
    MatchupMatrixCell,
    MatchupMatrixProfile,
    SHRINKAGE_VALIDATION_POLICY,
    UNSUPPORTED_MATCHUP_NOTICES,
    _summarize_slice,
    build_batter_vs_attack,
    build_batter_vs_bowler_duel,
    build_bowler_vs_lineup,
    build_lineup_vs_attack_matrix,
    compute_empirical_bayes_matchup_estimate,
)
from src.analytics.metrics_config import get_format_thresholds
from src.analytics.player_dna import load_player_dna_context
from src.api.schemas import AppHTTPException

TacticalEdge = Literal["batter_advantage", "bowler_advantage", "balanced", "insufficient_sample"]
AlternativeRole = Literal["find_bowlers_for_batter", "find_batters_vs_bowler"]


class MatchupVerdictSummary(BaseModel):
    """Sample-gated head-to-head verdict strictly separating observed metrics from shrunk estimates."""

    status: RecommendationStatus
    evidence_strength: EvidenceStrength
    tactical_edge: TacticalEdge
    headline: str
    tactical_suggestion: str
    confidence_score: float
    confidence_breakdown: ConfidenceBreakdown
    observed_sr: Optional[float] = None
    observed_economy: Optional[float] = None
    observed_dismissal_pct: Optional[float] = None
    cohort_sr_baseline: float
    prior_sr_estimate: Optional[float] = None
    shrunk_sr_estimate: Optional[float] = None
    shrunk_estimate_is_enabled: bool
    is_observed_basis: bool = True
    sample_size_balls: int
    denominator_label: str = "balls faced in H2H matchup"
    data_freshness: str
    limitations: list[str]
    correlation_disclaimer: str = CORRELATION_NOTE


class MatchupRuleAssessment(BaseModel):
    """Evidence-backed matchup assessment across phases, innings, dismissal modes, and venue splits."""

    assessment_id: str
    category: str
    title: str
    tactical_suggestion: str
    supporting_metric: str
    observed_value: Optional[float] = None
    observed_unit: str
    is_estimate: bool = False
    baseline_name: str
    baseline_value: Optional[float] = None
    sample_size: int
    denominator_label: str
    confidence_score: float
    confidence_breakdown: ConfidenceBreakdown
    evidence_strength: EvidenceStrength
    status: RecommendationStatus
    rationale: str
    limitations: list[str]
    correlation_disclaimer: str = CORRELATION_NOTE


class DuelIntelligenceResponse(BatterVsBowlerDuelProfile):
    """Full Phase F.3 Direct Duel API payload wrapping F.2 metrics + confidence & verdict engine."""

    verdict: MatchupVerdictSummary
    assessments: list[MatchupRuleAssessment]
    suppressed_assessments: list[MatchupRuleAssessment]
    unsupported_gaps: list[UnsupportedGapEntry]


class LineupIntelligenceResponse(BowlerVsLineupProfile):
    """Bowler vs Batting Lineup API payload with sample-gated target ranking & tactical notes."""

    confidence_score: float
    evidence_strength: EvidenceStrength
    status: RecommendationStatus
    tactical_summary: str
    assessments: list[MatchupRuleAssessment]
    suppressed_assessments: list[MatchupRuleAssessment]
    unsupported_gaps: list[UnsupportedGapEntry]


class AttackIntelligenceResponse(BatterVsAttackProfile):
    """Batter vs Bowling Attack API payload with sample-gated tactical breakdown."""

    confidence_score: float
    evidence_strength: EvidenceStrength
    status: RecommendationStatus
    tactical_summary: str
    assessments: list[MatchupRuleAssessment]
    suppressed_assessments: list[MatchupRuleAssessment]
    unsupported_gaps: list[UnsupportedGapEntry]


class AlternativeMatchupCandidate(BaseModel):
    """Ranked alternative bowler or batter suggestion with strict observed/estimated separation."""

    player_id: str
    player_name: str
    role: Literal["bowler", "batter"]
    innings_faced: int
    balls_faced: int
    legal_balls: int
    overs: str
    batter_runs: int
    bowler_runs_conceded: int
    bowler_wickets: int
    observed_strike_rate: Optional[float] = None
    observed_economy_rate: Optional[float] = None
    observed_dismissal_rate_pct: Optional[float] = None
    prior_sr_estimate: Optional[float] = None
    shrunk_sr_estimate: Optional[float] = None
    shrunk_estimate_is_enabled: bool
    is_estimate_fallback: bool
    confidence_score: float
    confidence_breakdown: ConfidenceBreakdown
    evidence_strength: EvidenceStrength
    status: RecommendationStatus
    rationale: str
    correlation_disclaimer: str = CORRELATION_NOTE


class AlternativeMatchupsResponse(BaseModel):
    """Alternative bowler/batter suggestions when a primary matchup is missing, small, or unfavorable."""

    target_player_id: str
    target_player_name: str
    role: AlternativeRole
    exclude_player_id: Optional[str] = None
    candidate_team_id: Optional[str] = None
    candidate_team_name: Optional[str] = None
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    data_status: DataStatus
    shrinkage_policy_status: str
    correlation_disclaimer: str = CORRELATION_NOTE
    alternatives: list[AlternativeMatchupCandidate]
    suppressed_alternatives: list[AlternativeMatchupCandidate]
    unsupported_metrics: list[UnsupportedMetricNotice] = Field(
        default_factory=lambda: list(UNSUPPORTED_MATCHUP_NOTICES)
    )
    unsupported_gaps: list[UnsupportedGapEntry]


class MatrixIntelligenceResponse(MatchupMatrixProfile):
    """Squad Lineup vs Bowling Attack Matrix API response highlighting top favorable cells."""

    cell_confidence_threshold_balls: int
    top_bowler_favorable_cells: list[MatchupMatrixCell]
    top_batter_favorable_cells: list[MatchupMatrixCell]
    unsupported_gaps: list[UnsupportedGapEntry]


def _default_matchup_unsupported_gaps(eff_format: str) -> list[UnsupportedGapEntry]:
    return [
        UnsupportedGapEntry(
            recommendation_id=f"matchup_gap_pace_spin_{eff_format}",
            metric_key="pace_vs_spin_splits",
            title="Pace vs. Spin Matchup Splits Unavailable",
            reason=UNSUPPORTED_MATCHUP_NOTICES[0].reason,
        ),
        UnsupportedGapEntry(
            recommendation_id=f"matchup_gap_handedness_{eff_format}",
            metric_key="handedness_and_bowling_arm_splits",
            title="Batter Handedness & Bowling Arm Splits Unavailable",
            reason=UNSUPPORTED_MATCHUP_NOTICES[1].reason,
        ),
        UnsupportedGapEntry(
            recommendation_id=f"matchup_gap_tracking_{eff_format}",
            metric_key="delivery_tracking_and_conditions",
            title="Delivery Tracking, Speed & Pitch/Weather Context Unavailable",
            reason=UNSUPPORTED_MATCHUP_NOTICES[2].reason,
        ),
    ]


def _duel_targets(format_group: str) -> tuple[int, int]:
    gate = int(get_format_thresholds(format_group)["matchup_balls"])
    high = int(FORMAT_HIGH_TARGETS.get(format_group, FORMAT_HIGH_TARGETS["T20"])["matchup_balls"])
    return gate, high


def _recency_share_for_duel(duel: BatterVsBowlerDuelProfile) -> float:
    tot_bf = duel.summary.balls_faced
    rec_bf = duel.recent_24m_snapshot.balls_faced
    if tot_bf <= 0:
        return 0.0
    return round(min(1.0, max(0.2, rec_bf / float(tot_bf))), 3)


def _classify_tactical_edge(
    *,
    observed_sr: Optional[float],
    baseline_sr: float,
    dismissals: int,
    balls_faced: int,
    min_gate: int,
    format_group: str,
) -> tuple[TacticalEdge, float]:
    if balls_faced < min_gate or observed_sr is None:
        return "insufficient_sample", 0.25 if balls_faced > 0 else 0.0

    sr_spread = 28.0 if format_group == "T20" else (18.0 if format_group == "ODI_LA" else 14.0)
    sr_delta = observed_sr - baseline_sr
    dism_rate = (dismissals * 100.0) / float(max(1, balls_faced))
    expected_out_rate = SHRINKAGE_VALIDATION_POLICY.get(format_group, SHRINKAGE_VALIDATION_POLICY["T20"])["default_cohort_out_rate"] * 100.0

    # Positive batter signal vs wicket threat
    if dismissals >= 2 and (sr_delta <= 0.0 or dism_rate >= expected_out_rate * 1.4):
        edge: TacticalEdge = "bowler_advantage"
    elif sr_delta >= sr_spread * 0.45 and dism_rate <= expected_out_rate * 1.1:
        edge = "batter_advantage"
    elif sr_delta <= -sr_spread * 0.45:
        edge = "bowler_advantage"
    else:
        edge = "balanced"

    mag_sr = abs(sr_delta) / sr_spread
    mag_wkt = min(1.0, dismissals * 0.22) if dismissals > 0 else 0.0
    effect_norm = round(min(1.0, max(mag_sr, mag_wkt)), 3)
    return edge, effect_norm


def build_duel_intelligence(
    batter_id: str,
    bowler_id: str,
    *,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    history_limit: int = 50,
    use_cache: bool = True,
) -> DuelIntelligenceResponse:
    """Wrap F.2 Batter vs Bowler Duel Profile with confidence verdict, rule assessments, and disclaimers."""
    if batter_id == bowler_id:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_MATCHUP_PLAYERS",
            message="batter_id and bowler_id must be different canonical players.",
        )

    duel = build_batter_vs_bowler_duel(
        batter_id=batter_id,
        bowler_id=bowler_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        phase=phase,
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        history_limit=history_limit,
        use_cache=use_cache,
    )

    fg = duel.format_group
    eff_fmt = duel.canonical_format or fg
    min_gate, high_target = _duel_targets(fg)
    policy = SHRINKAGE_VALIDATION_POLICY.get(fg, SHRINKAGE_VALIDATION_POLICY["T20"])
    eb = duel.shrinkage_estimate
    baseline_sr = eb.cohort_sr_baseline if eb else float(policy["default_cohort_sr"])
    recency = _recency_share_for_duel(duel)

    edge, eff_norm = _classify_tactical_edge(
        observed_sr=duel.summary.strike_rate,
        baseline_sr=baseline_sr,
        dismissals=duel.summary.bowler_credited_wickets,
        balls_faced=duel.summary.balls_faced,
        min_gate=min_gate,
        format_group=fg,
    )
    score, strength, status, breakdown = compute_confidence_score(
        observed_sample=duel.summary.balls_faced,
        minimum_gate=min_gate,
        high_target=high_target,
        effect_magnitude_norm=eff_norm,
        recency_share=recency,
    )

    limitations = [
        CORRELATION_NOTE,
        "Cricsheet records omit pace/spin type, handedness, release speed, and physical pitch/weather state.",
    ]
    if duel.summary.balls_faced == 0:
        headline = f"No Direct {eff_fmt} History: {duel.batter_name} vs {duel.bowler_name}"
        suggestion = (
            "No observed head-to-head balls recorded under these filters. "
            "Consult career priors and alternative matchup options instead of assuming a matchup outcome."
        )
    elif status == "suppressed":
        headline = f"Low-Sample History ({duel.summary.balls_faced}/{min_gate} balls): {duel.batter_name} vs {duel.bowler_name}"
        suggestion = (
            f"Only {duel.summary.balls_faced} balls observed (< {min_gate}-ball {eff_fmt} gate). "
            "Avoid strong tactical claims; weigh player format priors or test alternative pairings."
        )
        limitations.insert(0, f"Sample below {min_gate}-ball {eff_fmt} reliability gate.")
    elif edge == "bowler_advantage":
        headline = (
            f"Bowler Edge ({duel.bowler_name}): {duel.summary.bowler_credited_wickets} wkts in "
            f"{duel.summary.balls_faced} balls (SR {duel.summary.strike_rate})"
        )
        suggestion = (
            f"Historical evidence favors deploying {duel.bowler_name} against {duel.batter_name} "
            f"(conceding {duel.summary.economy_rate} RPO across {duel.summary.overs} ov)."
        )
    elif edge == "batter_advantage":
        headline = (
            f"Batter Edge ({duel.batter_name}): SR {duel.summary.strike_rate} vs {duel.bowler_name} "
            f"({duel.summary.balls_faced} balls)"
        )
        suggestion = (
            f"{duel.batter_name} has scored proactively off {duel.bowler_name} ({duel.summary.fours}x4, "
            f"{duel.summary.sixes}x6); bowling side should explore alternative matchups."
        )
    else:
        headline = f"Balanced Historical Duel: {duel.batter_name} vs {duel.bowler_name} (SR {duel.summary.strike_rate})"
        suggestion = "Observed scoring and wicket rates sit near format baselines; prioritize phase and venue context."

    verdict = MatchupVerdictSummary(
        status=status,
        evidence_strength=strength,
        tactical_edge=edge,
        headline=headline,
        tactical_suggestion=suggestion,
        confidence_score=score,
        confidence_breakdown=breakdown,
        observed_sr=duel.summary.strike_rate,
        observed_economy=duel.summary.economy_rate,
        observed_dismissal_pct=duel.summary.dismissal_rate_pct,
        cohort_sr_baseline=baseline_sr,
        prior_sr_estimate=eb.prior_sr if eb else None,
        shrunk_sr_estimate=eb.shrunk_sr if eb else None,
        shrunk_estimate_is_enabled=bool(policy["sr_shrinkage_enabled"]),
        sample_size_balls=duel.summary.balls_faced,
        data_freshness=duel.recent_24m_snapshot.window_label,
        limitations=limitations,
    )

    # Generate secondary phase, dismissal, chasing/setting, and venue assessments
    assessments: list[MatchupRuleAssessment] = []
    suppressed: list[MatchupRuleAssessment] = []
    min_phase_gate = max(6, min_gate // 2)
    high_phase = max(12, high_target // 2)

    for ph in duel.phase_splits:
        if ph.balls_faced <= 0:
            continue
        p_norm = min(1.0, abs((ph.strike_rate or baseline_sr) - baseline_sr) / 30.0) if ph.strike_rate is not None else 0.0
        p_score, p_str, p_stat, p_bd = compute_confidence_score(
            observed_sample=ph.balls_faced,
            minimum_gate=min_phase_gate,
            high_target=high_phase,
            effect_magnitude_norm=p_norm,
            recency_share=recency or 0.5,
        )
        item = MatchupRuleAssessment(
            assessment_id=f"phase_{ph.phase}_{batter_id}_{bowler_id}",
            category="phase_window",
            title=f"{ph.phase.replace('_', ' ').title()}: SR {ph.strike_rate if ph.strike_rate is not None else '—'} · Econ {ph.economy_rate if ph.economy_rate is not None else '—'}",
            tactical_suggestion=(
                f"{duel.bowler_name} took {ph.bowler_wickets} wkts in {ph.overs} ov during {ph.phase.replace('_', ' ')}."
                if ph.bowler_wickets > 0
                else f"{duel.batter_name} scored {ph.batter_runs} runs ({ph.balls_faced} balls) in {ph.phase.replace('_', ' ')}."
            ),
            supporting_metric="phase_strike_rate",
            observed_value=ph.strike_rate,
            observed_unit="SR",
            is_estimate=False,
            baseline_name=f"{eff_fmt} Cohort SR",
            baseline_value=baseline_sr,
            sample_size=ph.balls_faced,
            denominator_label="balls faced in phase",
            confidence_score=p_score,
            confidence_breakdown=p_bd,
            evidence_strength=p_str,
            status=p_stat,
            rationale=f"Observed {ph.batter_runs} runs and {ph.bowler_wickets} bowler-credited wickets across {ph.overs} overs.",
            limitations=[CORRELATION_NOTE],
        )
        (assessments if p_stat == "supported" else suppressed).append(item)

    if duel.venue_comparison is not None and duel.venue_comparison.duel_balls_faced > 0:
        vc = duel.venue_comparison
        v_norm = min(1.0, abs((vc.duel_sr or baseline_sr) - (vc.overall_duel_sr or baseline_sr)) / 25.0)
        v_score, v_str, v_stat, v_bd = compute_confidence_score(
            observed_sample=vc.duel_balls_faced,
            minimum_gate=min_phase_gate,
            high_target=high_phase,
            effect_magnitude_norm=v_norm,
            recency_share=recency or 0.5,
        )
        v_item = MatchupRuleAssessment(
            assessment_id=f"venue_{vc.venue_id}_{batter_id}_{bowler_id}",
            category="venue_split",
            title=f"At {vc.venue_name}: SR {vc.duel_sr} vs Career Duel SR {vc.overall_duel_sr}",
            tactical_suggestion=(
                f"Ground chase win rate is {vc.venue_chase_win_pct}% across {vc.venue_completed_normal_matches} matches; factor venue tempo alongside duel history."
            ),
            supporting_metric="venue_duel_strike_rate",
            observed_value=vc.duel_sr,
            observed_unit="SR",
            is_estimate=False,
            baseline_name="Career Duel SR",
            baseline_value=vc.overall_duel_sr,
            sample_size=vc.duel_balls_faced,
            denominator_label="balls faced at venue",
            confidence_score=v_score,
            confidence_breakdown=v_bd,
            evidence_strength=v_str,
            status=v_stat,
            rationale=f"Recorded {vc.duel_batter_runs} runs and {vc.duel_wickets} wickets in {vc.duel_balls_faced} balls at {vc.venue_name}.",
            limitations=["Venue physical conditions and dew remain unsupported in source data."],
        )
        (assessments if v_stat == "supported" else suppressed).append(v_item)

    assessments.sort(key=lambda a: (-a.confidence_score, -a.sample_size))
    suppressed.sort(key=lambda a: (-a.confidence_score, -a.sample_size))

    payload_dict = duel.model_dump()
    return DuelIntelligenceResponse(
        **payload_dict,
        verdict=verdict,
        assessments=assessments,
        suppressed_assessments=suppressed,
        unsupported_gaps=_default_matchup_unsupported_gaps(eff_fmt),
    )


def _assess_candidate_list(
    matchups: list[MatchupCandidateItem],
    *,
    role_mode: Literal["bowler_targets", "batter_targets"],
    format_group: str,
    eff_fmt: str,
    baseline_sr: float,
) -> tuple[list[MatchupRuleAssessment], list[MatchupRuleAssessment]]:
    min_gate, high_target = _duel_targets(format_group)
    assessments: list[MatchupRuleAssessment] = []
    suppressed: list[MatchupRuleAssessment] = []

    for m in matchups:
        if m.balls_faced <= 0:
            continue
        edge, eff_norm = _classify_tactical_edge(
            observed_sr=m.strike_rate,
            baseline_sr=baseline_sr,
            dismissals=m.bowler_wickets,
            balls_faced=m.balls_faced,
            min_gate=min_gate,
            format_group=format_group,
        )
        score, strength, status, bd = compute_confidence_score(
            observed_sample=m.balls_faced,
            minimum_gate=min_gate,
            high_target=high_target,
            effect_magnitude_norm=eff_norm,
            recency_share=0.5,
        )
        title = (
            f"{m.bowler_name} vs {m.batter_name}: {m.bowler_wickets} wkts · Econ {m.economy_rate}"
            if role_mode == "bowler_targets"
            else f"{m.batter_name} vs {m.bowler_name}: SR {m.strike_rate} ({m.balls_faced}b)"
        )
        sugg = (
            f"Best bowling window observed: {m.best_phase_for_bowler.replace('_', ' ')}."
            if (role_mode == "bowler_targets" and m.best_phase_for_bowler)
            else f"Observed {m.batter_runs} runs and {m.bowler_wickets} dismissal(s) across {m.overs} ov."
        )
        item = MatchupRuleAssessment(
            assessment_id=f"{role_mode}_{m.batter_id}_{m.bowler_id}",
            category=role_mode,
            title=title,
            tactical_suggestion=sugg,
            supporting_metric="matchup_strike_rate",
            observed_value=m.strike_rate,
            observed_unit="SR",
            is_estimate=False,
            baseline_name=f"{eff_fmt} Cohort SR",
            baseline_value=baseline_sr,
            sample_size=m.balls_faced,
            denominator_label="balls faced",
            confidence_score=score,
            confidence_breakdown=bd,
            evidence_strength=strength,
            status=status,
            rationale=f"Sample: {m.balls_faced} balls across {m.innings_faced} innings ({edge.replace('_', ' ')}).",
            limitations=[CORRELATION_NOTE],
        )
        (assessments if status == "supported" else suppressed).append(item)

    assessments.sort(key=lambda a: (-a.confidence_score, -a.sample_size))
    suppressed.sort(key=lambda a: (-a.confidence_score, -a.sample_size))
    return assessments, suppressed


def build_lineup_intelligence(
    bowler_id: str,
    *,
    batter_ids: Optional[list[str]] = None,
    batting_team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> LineupIntelligenceResponse:
    """Wrap F.2 Bowler-vs-Lineup with tactical summary, confidence scores, and unsupported gaps."""
    profile = build_bowler_vs_lineup(
        bowler_id=bowler_id,
        batter_ids=batter_ids,
        batting_team_id=batting_team_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
    )
    fg = profile.format_group
    eff_fmt = profile.canonical_format or fg
    min_gate, high_target = _duel_targets(fg)
    policy = SHRINKAGE_VALIDATION_POLICY.get(fg, SHRINKAGE_VALIDATION_POLICY["T20"])
    baseline_sr = float(policy["default_cohort_sr"])

    assessments, suppressed = _assess_candidate_list(
        profile.matchups,
        role_mode="bowler_targets",
        format_group=fg,
        eff_fmt=eff_fmt,
        baseline_sr=baseline_sr,
    )
    score, strength, status, _ = compute_confidence_score(
        observed_sample=profile.total_balls_faced,
        minimum_gate=min_gate,
        high_target=high_target * 2,
        effect_magnitude_norm=0.55 if profile.total_bowler_wickets > 0 else 0.35,
        recency_share=0.5,
    )
    tactical_summary = (
        f"{profile.bowler_name} bowled {profile.total_balls_faced} balls against {profile.batters_evaluated} lineup batters "
        f"({profile.total_bowler_wickets} wickets, Econ {profile.overall_economy_vs_lineup if profile.overall_economy_vs_lineup is not None else '—'})."
        if profile.total_balls_faced > 0
        else f"Insufficient delivery history for {profile.bowler_name} against the selected batting lineup."
    )
    return LineupIntelligenceResponse(
        **profile.model_dump(),
        confidence_score=score,
        evidence_strength=strength,
        status=status,
        tactical_summary=tactical_summary,
        assessments=assessments,
        suppressed_assessments=suppressed,
        unsupported_gaps=_default_matchup_unsupported_gaps(eff_fmt),
    )


def build_attack_intelligence(
    batter_id: str,
    *,
    bowler_ids: Optional[list[str]] = None,
    bowling_team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> AttackIntelligenceResponse:
    """Wrap F.2 Batter-vs-Attack with tactical summary, confidence scores, and unsupported gaps."""
    profile = build_batter_vs_attack(
        batter_id=batter_id,
        bowler_ids=bowler_ids,
        bowling_team_id=bowling_team_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
    )
    fg = profile.format_group
    eff_fmt = profile.canonical_format or fg
    min_gate, high_target = _duel_targets(fg)
    policy = SHRINKAGE_VALIDATION_POLICY.get(fg, SHRINKAGE_VALIDATION_POLICY["T20"])
    baseline_sr = float(policy["default_cohort_sr"])

    assessments, suppressed = _assess_candidate_list(
        profile.matchups,
        role_mode="batter_targets",
        format_group=fg,
        eff_fmt=eff_fmt,
        baseline_sr=baseline_sr,
    )
    score, strength, status, _ = compute_confidence_score(
        observed_sample=profile.total_balls_faced,
        minimum_gate=min_gate,
        high_target=high_target * 2,
        effect_magnitude_norm=0.55 if (profile.overall_sr_vs_attack or 0.0) >= baseline_sr else 0.4,
        recency_share=0.5,
    )
    tactical_summary = (
        f"{profile.batter_name} scored {profile.total_runs_scored} runs off {profile.total_balls_faced} balls "
        f"against {profile.bowlers_evaluated} opposing bowlers (SR {profile.overall_sr_vs_attack if profile.overall_sr_vs_attack is not None else '—'})."
        if profile.total_balls_faced > 0
        else f"Insufficient delivery history for {profile.batter_name} against the selected bowling attack."
    )
    return AttackIntelligenceResponse(
        **profile.model_dump(),
        confidence_score=score,
        evidence_strength=strength,
        status=status,
        tactical_summary=tactical_summary,
        assessments=assessments,
        suppressed_assessments=suppressed,
        unsupported_gaps=_default_matchup_unsupported_gaps(eff_fmt),
    )


def build_alternative_matchups(
    target_player_id: str,
    *,
    role: AlternativeRole = "find_bowlers_for_batter",
    candidate_team_id: Optional[str] = None,
    candidate_ids: Optional[list[str]] = None,
    exclude_player_id: Optional[str] = None,
    limit: int = 8,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> AlternativeMatchupsResponse:
    """Rank alternative bowlers or batters via squad batch scan or cached PlayerDNAContext."""
    use_uni = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    prov_scope = "universal" if use_uni else "ipl"
    target_name = verify_player_exists(target_player_id, universal=use_uni)
    cand_team_name: Optional[str] = None

    clean_cands = [c for c in (candidate_ids or []) if c != exclude_player_id and c != target_player_id]
    if not clean_cands and candidate_team_id:
        cand_team_name = verify_team_exists(candidate_team_id, universal=use_uni)
        clean_cands = resolve_team_active_players(
            candidate_team_id,
            role="bowlers" if role == "find_bowlers_for_batter" else "batters",
            limit=MAX_MATRIX_PLAYERS,
            season=season,
            venue_id=venue_id,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
        )
        clean_cands = [c for c in clean_cands if c != exclude_player_id and c != target_player_id]

    supported: list[AlternativeMatchupCandidate] = []
    suppressed: list[AlternativeMatchupCandidate] = []

    if clean_cands:
        ctx = load_matchup_batch_context(
            batter_ids=[target_player_id] if role == "find_bowlers_for_batter" else clean_cands,
            bowler_ids=clean_cands if role == "find_bowlers_for_batter" else [target_player_id],
            season=season,
            venue_id=venue_id,
            phase=phase,
            include_super_over=include_super_over,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
        )
        eff_canon, eff_group, eff_gender = check_matchup_cohort_isolation(
            ctx, canonical_format=canonical_format, format_group=format_group, gender=gender
        )
        bpo = 5 if eff_canon == "Hundred" else 6
        min_gate, high_target = _duel_targets(eff_group)
        policy = SHRINKAGE_VALIDATION_POLICY.get(eff_group, SHRINKAGE_VALIDATION_POLICY["T20"])
        baseline_sr = float(policy["default_cohort_sr"])
        sr_enabled = bool(policy["sr_shrinkage_enabled"])
        p_map = dict(zip(ctx.players_lookup["player_id"], ctx.players_lookup["name"]))
        id_col = "bowler_id" if role == "find_bowlers_for_batter" else "batter_id"

        for cid in clean_cands:
            sub = ctx.deliv_df[ctx.deliv_df[id_col] == cid] if not ctx.deliv_df.empty else pd.DataFrame()
            ms = _summarize_slice(sub, bpo=bpo, min_balls=min_gate)
            eb = compute_empirical_bayes_matchup_estimate(
                batter_id=target_player_id if role == "find_bowlers_for_batter" else cid,
                bowler_id=cid if role == "find_bowlers_for_batter" else target_player_id,
                observed_balls=ms.balls_faced,
                observed_runs=ms.batter_runs,
                observed_bowler_wickets=ms.bowler_credited_wickets,
                scope=ctx.prov_scope,
                canonical_format=eff_canon,
                format_group=eff_group,
                gender=eff_gender,
                include_domestic=include_domestic,
            )
            _, eff_norm = _classify_tactical_edge(
                observed_sr=ms.strike_rate,
                baseline_sr=baseline_sr,
                dismissals=ms.bowler_credited_wickets,
                balls_faced=ms.balls_faced,
                min_gate=min_gate,
                format_group=eff_group,
            )
            score, strength, status, bd = compute_confidence_score(
                observed_sample=ms.balls_faced,
                minimum_gate=min_gate,
                high_target=high_target,
                effect_magnitude_norm=eff_norm if ms.balls_faced > 0 else 0.0,
                recency_share=0.5 if ms.balls_faced > 0 else 0.0,
            )
            cname = str(p_map.get(cid, cid))
            is_fb = ms.balls_faced == 0
            rationale = (
                f"Zero H2H sample against {target_name}; prior-estimated SR baseline is {eb.prior_sr}."
                if is_fb
                else f"Observed {ms.balls_faced} balls ({ms.bowler_credited_wickets} wkts, SR {ms.strike_rate}, Econ {ms.economy_rate})."
            )
            entry = AlternativeMatchupCandidate(
                player_id=cid,
                player_name=cname,
                role="bowler" if role == "find_bowlers_for_batter" else "batter",
                innings_faced=ms.innings_faced,
                balls_faced=ms.balls_faced,
                legal_balls=ms.legal_balls,
                overs=ms.overs,
                batter_runs=ms.batter_runs,
                bowler_runs_conceded=ms.bowler_runs_conceded,
                bowler_wickets=ms.bowler_credited_wickets,
                observed_strike_rate=ms.strike_rate,
                observed_economy_rate=ms.economy_rate,
                observed_dismissal_rate_pct=ms.dismissal_rate_pct,
                prior_sr_estimate=eb.prior_sr,
                shrunk_sr_estimate=eb.shrunk_sr if sr_enabled else None,
                shrunk_estimate_is_enabled=sr_enabled,
                is_estimate_fallback=is_fb,
                confidence_score=score,
                confidence_breakdown=bd,
                evidence_strength=strength,
                status=status,
                rationale=rationale,
            )
            (supported if status == "supported" else suppressed).append(entry)
    else:
        # Cohort-wide discovery via single cached PlayerDNAContext scan (zero full-dataset scans)
        p_ctx = load_player_dna_context(
            player_id=target_player_id,
            scope=scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            season=season,
            venue_id=venue_id,
        )
        eff_canon = (
            canonical_format
            if isinstance(canonical_format, str)
            else (p_ctx.present_formats[0] if len(p_ctx.present_formats) == 1 else None)
        )
        eff_group = (
            format_group
            if isinstance(format_group, str)
            else (p_ctx.present_format_groups[0] if len(p_ctx.present_format_groups) == 1 else "T20")
        )
        eff_gender = (
            gender
            if isinstance(gender, str)
            else (p_ctx.present_genders[0] if len(p_ctx.present_genders) == 1 else None)
        )
        if canonical_format is None and format_group is None and len(p_ctx.present_format_groups) > 1:
            raise AppHTTPException(
                status_code=400,
                code="MIXED_INCOMPATIBLE_FORMATS",
                message=(
                    f"Target player has history across incompatible format groups ({list(p_ctx.present_formats)}). "
                    "Specify `canonical_format` or `format_group`."
                ),
            )
        if gender is None and len(p_ctx.present_genders) > 1:
            raise AppHTTPException(
                status_code=400,
                code="MIXED_GENDERS",
                message="Specify `gender=male` or `gender=female`.",
            )

        bpo = 5 if eff_canon == "Hundred" else 6
        min_gate, high_target = _duel_targets(eff_group)
        policy = SHRINKAGE_VALIDATION_POLICY.get(eff_group, SHRINKAGE_VALIDATION_POLICY["T20"])
        baseline_sr = float(policy["default_cohort_sr"])
        sr_enabled = bool(policy["sr_shrinkage_enabled"])
        k_balls = int(policy["k_balls"])
        src_df = p_ctx.bat_df if role == "find_bowlers_for_batter" else p_ctx.bowl_df
        if phase is not None and not src_df.empty and "phase" in src_df.columns:
            src_df = src_df[src_df["phase"].astype(str) == str(phase)]
        id_col = "bowler_id" if role == "find_bowlers_for_batter" else "batter_id"
        p_lookup = load_players_lookup(universal=p_ctx.use_uni)
        p_map = dict(zip(p_lookup["player_id"], p_lookup["name"]))

        if not src_df.empty:
            work = src_df.copy()
            if "balls_per_over" not in work.columns:
                work["balls_per_over"] = bpo
            for pid, sub in work.groupby(id_col, sort=False):
                spid = str(pid)
                if spid == exclude_player_id or spid == target_player_id:
                    continue
                ms = _summarize_slice(sub, bpo=bpo, min_balls=min_gate)
                if ms.balls_faced <= 0:
                    continue
                _, eff_norm = _classify_tactical_edge(
                    observed_sr=ms.strike_rate,
                    baseline_sr=baseline_sr,
                    dismissals=ms.bowler_credited_wickets,
                    balls_faced=ms.balls_faced,
                    min_gate=min_gate,
                    format_group=eff_group,
                )
                score, strength, status, bd = compute_confidence_score(
                    observed_sample=ms.balls_faced,
                    minimum_gate=min_gate,
                    high_target=high_target,
                    effect_magnitude_norm=eff_norm,
                    recency_share=0.5,
                )
                obs_sr = ms.strike_rate if ms.strike_rate is not None else baseline_sr
                shrunk_sr = (
                    round((ms.balls_faced * obs_sr + k_balls * baseline_sr) / (ms.balls_faced + k_balls), 2)
                    if sr_enabled
                    else None
                )
                entry = AlternativeMatchupCandidate(
                    player_id=spid,
                    player_name=str(p_map.get(spid, spid)),
                    role="bowler" if role == "find_bowlers_for_batter" else "batter",
                    innings_faced=ms.innings_faced,
                    balls_faced=ms.balls_faced,
                    legal_balls=ms.legal_balls,
                    overs=ms.overs,
                    batter_runs=ms.batter_runs,
                    bowler_runs_conceded=ms.bowler_runs_conceded,
                    bowler_wickets=ms.bowler_credited_wickets,
                    observed_strike_rate=ms.strike_rate,
                    observed_economy_rate=ms.economy_rate,
                    observed_dismissal_rate_pct=ms.dismissal_rate_pct,
                    prior_sr_estimate=round(baseline_sr, 2),
                    shrunk_sr_estimate=shrunk_sr,
                    shrunk_estimate_is_enabled=sr_enabled,
                    is_estimate_fallback=False,
                    confidence_score=score,
                    confidence_breakdown=bd,
                    evidence_strength=strength,
                    status=status,
                    rationale=f"Observed {ms.balls_faced} balls ({ms.bowler_credited_wickets} wkts, SR {ms.strike_rate}, Econ {ms.economy_rate}).",
                )
                (supported if status == "supported" else suppressed).append(entry)

    if role == "find_bowlers_for_batter":
        sort_key = lambda a: (
            -a.bowler_wickets,
            a.observed_strike_rate if a.observed_strike_rate is not None else 999.0,
            -a.confidence_score,
            -a.balls_faced,
        )
    else:
        sort_key = lambda a: (
            -(a.observed_strike_rate if a.observed_strike_rate is not None else -1.0),
            a.bowler_wickets,
            -a.confidence_score,
            -a.balls_faced,
        )

    supported.sort(key=sort_key)
    suppressed.sort(key=lambda a: (-a.confidence_score, -a.balls_faced))
    supported = supported[:limit]
    suppressed = suppressed[:limit]

    policy = SHRINKAGE_VALIDATION_POLICY.get(eff_group, SHRINKAGE_VALIDATION_POLICY["T20"])
    policy_status = "sr_enabled_dismissal_disabled" if policy["sr_shrinkage_enabled"] else "disabled_unvalidated"
    eff_fmt = eff_canon or eff_group
    return AlternativeMatchupsResponse(
        target_player_id=target_player_id,
        target_player_name=target_name,
        role=role,
        exclude_player_id=exclude_player_id,
        candidate_team_id=candidate_team_id,
        candidate_team_name=cand_team_name,
        scope=prov_scope,
        canonical_format=eff_canon,
        format_group=eff_group,
        gender=eff_gender,
        balls_per_over=bpo,
        data_status="available" if supported else ("low_sample" if suppressed else "insufficient_data"),
        shrinkage_policy_status=policy_status,
        alternatives=supported,
        suppressed_alternatives=suppressed,
        unsupported_gaps=_default_matchup_unsupported_gaps(eff_fmt),
    )


def build_matrix_intelligence(
    *,
    batter_ids: Optional[list[str]] = None,
    bowler_ids: Optional[list[str]] = None,
    batting_team_id: Optional[str] = None,
    bowling_team_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str | Iterable[str]] = None,
    include_super_over: bool = False,
) -> MatrixIntelligenceResponse:
    """Wrap F.2 <= 11x11 Matchup Matrix with sample-gated top favorable bowler & batter highlights."""
    mat = build_lineup_vs_attack_matrix(
        batter_ids=batter_ids,
        bowler_ids=bowler_ids,
        batting_team_id=batting_team_id,
        bowling_team_id=bowling_team_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        venue_id=venue_id,
        phase=phase,
        include_super_over=include_super_over,
    )
    min_gate = int(get_format_thresholds(mat.format_group)["matchup_balls"])
    eff_fmt = mat.canonical_format or mat.format_group
    qualified = [c for c in mat.cells if not c.is_low_sample and c.balls_faced >= min_gate]
    top_bowl = sorted(
        qualified,
        key=lambda c: (-c.bowler_wickets, c.strike_rate if c.strike_rate is not None else 999.0, -c.balls_faced),
    )[:5]
    top_bat = sorted(
        qualified,
        key=lambda c: (-(c.strike_rate if c.strike_rate is not None else -1.0), c.bowler_wickets, -c.balls_faced),
    )[:5]
    return MatrixIntelligenceResponse(
        **mat.model_dump(),
        cell_confidence_threshold_balls=min_gate,
        top_bowler_favorable_cells=top_bowl,
        top_batter_favorable_cells=top_bat,
        unsupported_gaps=_default_matchup_unsupported_gaps(eff_fmt),
    )
