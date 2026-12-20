"""Single-scan coaching assessment, conservative role/fielding inference, and cohort Z-score engine."""

from __future__ import annotations

from collections import OrderedDict
import threading
from typing import Any, Literal, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.dna_archetypes import (
    PlayerArchetypesProfile,
    _get_or_build_peer_cohort_df,
    build_player_archetypes_profile,
)
from src.analytics.dna_profiles import (
    BattingDNAProfile,
    BowlingDNAProfile,
    UnsupportedMetricNotice,
    _resolve_cohort_or_raise,
    build_batting_dna_profile,
    build_bowling_dna_profile,
)
from src.analytics.dna_splits import PressureDNAProfile, build_pressure_dna_profile
from src.analytics.exploitation import (
    BatterVsBowlerExploitationItem,
    PlayerExploitationProfile,
    build_player_exploitation_profile,
)
from src.analytics.exploitation_rules import compute_confidence_score
from src.analytics.data_loader import load_matches
from src.analytics.player_dna import PlayerDNAContext, load_player_dna_context
from src.api.filters import resolve_scope_and_validate
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.config.paths import UNIVERSAL_TABLES

PlayerRoleLiteral = Literal[
    "batter",
    "bowler",
    "all_rounder",
    "wicketkeeper_batter",
    "insufficient_data",
]
ConfidenceLabel = Literal["high", "moderate", "low", "insufficient"]
AssessmentCategory = Literal[
    "batting",
    "bowling",
    "fielding",
    "wicketkeeping",
    "pressure",
    "matchup",
    "discipline",
]

_ALIAS_INDEX_LOCK = threading.Lock()
_ALIAS_INDEX_CACHE: Optional[dict[str, dict[str, Any]]] = None

_FIELDING_CACHE_LOCK = threading.Lock()
_FIELDING_CACHE: OrderedDict[tuple[Any, ...], pd.DataFrame] = OrderedDict()
_FIELDING_CACHE_MAX_SIZE = 16

_ASSESSMENT_CACHE_LOCK = threading.Lock()
_ASSESSMENT_CACHE: OrderedDict[tuple[Any, ...], "PersonalPlayerAssessment"] = OrderedDict()
_ASSESSMENT_CACHE_MAX_SIZE = 32

_COACHING_UNSUPPORTED_TELEMETRY: tuple[UnsupportedMetricNotice, ...] = (
    UnsupportedMetricNotice(
        metric_key="ball_speed_tracking",
        label="Delivery Pace / Release Speed (km/h)",
        reason="Hawk-Eye/ball-tracking velocity is absent from Cricsheet delivery logs.",
    ),
    UnsupportedMetricNotice(
        metric_key="pitch_map_line_length",
        label="Ball-Tracking Pitch Map (Line & Length Coordinates)",
        reason="Coordinate pitch-map and swing/seam/spin RPM telemetry are not stored in historical Parquet tables.",
    ),
    UnsupportedMetricNotice(
        metric_key="player_handedness_bowling_style",
        label="Batter Handedness & Bowler Arm/Type Metadata",
        reason="Validated universal player metadata does not store LHB/RHB or pace/spin classification without external lookup.",
    ),
    UnsupportedMetricNotice(
        metric_key="wagon_wheel_shot_types",
        label="Wagon-Wheel Scoring Zones & Shot-Selection Labels",
        reason="Shot-type tags and boundary trajectory angles are unavailable in delivery records.",
    ),
    UnsupportedMetricNotice(
        metric_key="dropped_catches_missed_stumpings",
        label="Dropped Catches, Missed Stumpings & Ground-Fielding Saves",
        reason="Only completed dismissal events with fielder_names exist; missed chances and runs saved require manual match/video logging.",
    ),
    UnsupportedMetricNotice(
        metric_key="biomechanics_medical_readiness",
        label="Biomechanics, Video Technique & Medical/Fitness Clearance",
        reason="Ball-by-ball match telemetry cannot inspect grip, backlift, landing load, soreness, or injury status.",
    ),
)

_MANUAL_INPUT_PROMPTS: tuple[dict[str, Any], ...] = (
    {
        "input_key": "dominant_hand_and_style",
        "label": "Batting handedness & bowling arm/style (LHB/RHB, seam/spin)",
        "why_needed": "Historical metadata lacks player handedness and bowling style; manual input tailors crease/matchup cues.",
        "example_values": ["Right-hand batter", "Left-arm orthodox spinner", "Right-arm fast-medium"],
    },
    {
        "input_key": "dismissal_trigger_video_notes",
        "label": "Recent dismissal visual trigger (e.g., late movement, pull/sweep execution)",
        "why_needed": "Delivery logs record dismissal mode (e.g., bowled/caught) without pitch-line coordinates or footwork context.",
        "example_values": ["Caught behind probing 4th-stump outswinger", "LBW playing across straight ball"],
    },
    {
        "input_key": "match_role_and_entry_spot",
        "label": "Planned batting position / bowling phase assignment",
        "why_needed": "Coach/captain role plans determine whether powerplay aggression, anchor rotation, or death-over execution is top priority.",
        "example_values": ["Top-order powerplay opener", "No. 5 finisher", "Middle-overs defensive spinner"],
    },
    {
        "input_key": "practice_workload_self_check",
        "label": "Self-reported energy and session execution comfort (1-5 readiness, non-medical)",
        "why_needed": "Helps pace drill volume and intensity responsibly alongside Practice Tracker execution ratings.",
        "example_values": ["4/5 sharp rhythm", "2/5 heavy match schedule — focus on light skill touch"],
    },
)


class FieldingAliasStatus(BaseModel):
    """Conservative alias resolution and observed wicketkeeping/fielding dismissal counts."""

    alias_status: Literal[
        "unique_resolved",
        "ambiguous_alias",
        "no_alias_found",
        "unavailable_in_ipl_scope",
    ]
    unique_aliases: list[str] = Field(default_factory=list)
    ambiguous_aliases: list[str] = Field(default_factory=list)
    catches: Optional[int] = None
    stumpings: Optional[int] = None
    run_outs: Optional[int] = None
    caught_and_bowled: Optional[int] = None
    matches_with_events: int = 0
    disclosure: str


class PlayerRoleClassification(BaseModel):
    """Transparent heuristic cricket role classification with sample gates and triggers."""

    role: PlayerRoleLiteral
    is_heuristic: bool = True
    confidence_score: float
    confidence_label: ConfidenceLabel
    rules_triggered: list[str]
    evidence_summary: dict[str, Any]
    warning: Optional[str] = None


class CohortMetricComparison(BaseModel):
    """Measured player metric compared against format/gender peer cohort mean and std."""

    metric_key: str
    label: str
    domain: Literal["batting", "bowling"]
    player_value: Optional[float] = None
    unit: str
    cohort_mean: Optional[float] = None
    cohort_std: Optional[float] = None
    cohort_peer_count: int = 0
    z_score: Optional[float] = None
    higher_is_better: bool = True
    performance_band: Literal["strength", "neutral", "improvement_area", "insufficient_data"]
    sample_size: int
    sample_unit: str
    is_statistical_inference: bool = True


class CoachingInsightItem(BaseModel):
    """Single strength or weakness insight backed by sample size and optional cohort Z-score."""

    insight_id: str
    category: AssessmentCategory
    kind: Literal["strength", "weakness"]
    title: str
    summary: str
    metric_key: str
    observed_value: Optional[float] = None
    unit: str
    cohort_mean: Optional[float] = None
    z_score: Optional[float] = None
    sample_size: int
    sample_unit: str
    confidence_score: float
    evidence_strength: str
    is_low_sample: bool


class MatchupVulnerabilitySummary(BaseModel):
    """Batter-vs-bowler or bowler-vs-batter matchup insight reused from PlayerExploitationProfile."""

    opponent_player_id: str
    opponent_name: str
    duel_role: Literal["vs_bowler", "vs_batter"]
    balls: int
    runs: int
    dismissals: int
    strike_rate_or_economy: Optional[float] = None
    dot_pct: Optional[float] = None
    confidence_score: float
    evidence_strength: str
    is_low_sample: bool
    summary: str


class ManualCoachingInputPrompt(BaseModel):
    """Explicit non-Parquet manual context prompt for the player or human coach."""

    input_key: str
    label: str
    why_needed: str
    example_values: list[str]


class CoachingEpistemicDisclaimer(BaseModel):
    """Explicit guardrails distinguishing telemetry evidence from heuristics and medical advice."""

    is_heuristic: bool = True
    uses_native_video_or_biomechanics: bool = False
    proves_causation: bool = False
    no_medical_advice: bool = True
    statement: str = (
        "Heuristic cricket coaching assessment grounded in observed historical delivery metrics and "
        "format/gender cohort Z-scores. Does not infer video biomechanics, prove causation, or provide "
        "medical, injury, or rehabilitation advice."
    )


class PersonalPlayerAssessment(BaseModel):
    """Structured single-scan Personal Cricket Coach assessment dossier."""

    player_id: str
    player_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    formats_included: list[str]
    gender: Optional[str] = None
    balls_per_over: Optional[int] = None
    data_status: Literal["available", "low_sample", "insufficient_data"]
    role_classification: PlayerRoleClassification
    measured_performance: dict[str, Any]
    statistical_inference: dict[str, Any]
    strengths: list[CoachingInsightItem]
    weaknesses: list[CoachingInsightItem]
    matchup_vulnerabilities: list[MatchupVulnerabilitySummary]
    fielding_assessment: FieldingAliasStatus
    manual_inputs_needed: list[ManualCoachingInputPrompt]
    unsupported_telemetry: list[UnsupportedMetricNotice]
    confidence_summary: dict[str, Any]
    scans_executed: int
    cache_hit: bool
    disclaimer: CoachingEpistemicDisclaimer = Field(default_factory=CoachingEpistemicDisclaimer)
    provenance: ProvenanceInfo


def clear_coaching_assessment_cache() -> None:
    """Clear bounded caches used by Phase I.2 coaching assessment."""
    with _FIELDING_CACHE_LOCK:
        _FIELDING_CACHE.clear()
    with _ASSESSMENT_CACHE_LOCK:
        _ASSESSMENT_CACHE.clear()


def _format_gates(format_group: str) -> dict[str, int]:
    if format_group == "Test_FC":
        return {
            "min_bat_active": 60,
            "min_bowl_active": 60,
            "all_rounder_bat": 150,
            "all_rounder_bowl": 180,
            "high_bat_target": 600,
            "high_bowl_target": 600,
            "min_inns_for_phase": 4,
            "matchup_min_balls": 30,
            "matchup_high_balls": 90,
        }
    if format_group == "ODI_LA":
        return {
            "min_bat_active": 45,
            "min_bowl_active": 48,
            "all_rounder_bat": 100,
            "all_rounder_bowl": 120,
            "high_bat_target": 400,
            "high_bowl_target": 450,
            "min_inns_for_phase": 4,
            "matchup_min_balls": 24,
            "matchup_high_balls": 60,
        }
    return {
        "min_bat_active": 30,
        "min_bowl_active": 24,
        "all_rounder_bat": 60,
        "all_rounder_bowl": 60,
        "high_bat_target": 240,
        "high_bowl_target": 240,
        "min_inns_for_phase": 4,
        "matchup_min_balls": 18,
        "matchup_high_balls": 42,
    }


def _get_alias_index() -> dict[str, dict[str, Any]]:
    """Build and cache global alias uniqueness map from universal player_aliases.parquet."""
    global _ALIAS_INDEX_CACHE
    with _ALIAS_INDEX_LOCK:
        if _ALIAS_INDEX_CACHE is not None:
            return _ALIAS_INDEX_CACHE

        pa_df = pd.read_parquet(
            UNIVERSAL_TABLES["player_aliases"],
            columns=["player_id", "alias_name"],
        )
        pa_df = pa_df.dropna(subset=["player_id", "alias_name"]).copy()
        pa_df["player_id"] = pa_df["player_id"].astype(str)
        pa_df["alias_name"] = pa_df["alias_name"].astype(str).str.strip()
        pa_df = pa_df[pa_df["alias_name"] != ""].drop_duplicates()

        alias_pid_counts = pa_df.groupby("alias_name")["player_id"].nunique()
        unique_set = set(alias_pid_counts[alias_pid_counts == 1].index.tolist())

        index: dict[str, dict[str, Any]] = {}
        for pid, grp in pa_df.groupby("player_id"):
            aliases = sorted(grp["alias_name"].unique().tolist())
            index[str(pid)] = {
                "unique": tuple(a for a in aliases if a in unique_set),
                "ambiguous": tuple(a for a in aliases if a not in unique_set),
            }
        _ALIAS_INDEX_CACHE = index
        return _ALIAS_INDEX_CACHE


def resolve_player_fielding_aliases(player_id: str, use_uni: bool) -> tuple[list[str], list[str], str]:
    """Return (unique_aliases, ambiguous_aliases, alias_status) without guessing shared aliases."""
    if not use_uni:
        return [], [], "unavailable_in_ipl_scope"
    idx = _get_alias_index()
    entry = idx.get(str(player_id))
    if entry is None:
        return [], [], "no_alias_found"
    uniq = list(entry["unique"])
    amb = list(entry["ambiguous"])
    if uniq:
        return uniq, amb, "unique_resolved"
    if amb:
        return [], amb, "ambiguous_alias"
    return [], [], "no_alias_found"


def _load_filtered_wicket_events(
    *,
    canonical_format: Optional[str],
    format_group: Optional[str],
    gender: Optional[str],
    competition: Optional[str],
    competition_tier: Optional[str],
    team_type: Optional[str],
    include_domestic: Optional[bool],
    season: Optional[str],
    include_super_over: bool,
    use_cache: bool,
) -> tuple[pd.DataFrame, int]:
    """Load strictly filtered wicket rows for unambiguous fielder alias counting (bounded LRU cached)."""
    cache_key = (
        str(UNIVERSAL_TABLES["deliveries"]),
        canonical_format,
        format_group,
        gender,
        competition,
        competition_tier,
        team_type,
        include_domestic,
        season,
        include_super_over,
    )
    if use_cache:
        with _FIELDING_CACHE_LOCK:
            cached = _FIELDING_CACHE.get(cache_key)
            if cached is not None:
                _FIELDING_CACHE.move_to_end(cache_key)
                return cached, 0

    m_df = load_matches(
        columns=["match_id", "format_group", "gender"],
        season=season,
        scope="universal",
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if m_df.empty:
        return pd.DataFrame(columns=["match_id", "wicket_kind", "fielder_names", "bowler_id"]), 0

    and_filters: list[tuple[str, str, object]] = [("is_wicket", "==", True)]
    if not include_super_over:
        and_filters.append(("is_super_over", "==", False))
    fg_vals = sorted(m_df["format_group"].dropna().unique().tolist())
    g_vals = sorted(m_df["gender"].dropna().unique().tolist())
    if fg_vals:
        and_filters.append(("format_group", "in", fg_vals))
    if g_vals:
        and_filters.append(("gender", "in", g_vals))

    match_ids = m_df["match_id"].tolist()
    post_filter_mids: Optional[set[str]] = None
    if len(match_ids) <= 5000:
        and_filters.append(("match_id", "in", match_ids))
    else:
        post_filter_mids = set(match_ids)

    df = pd.read_parquet(
        UNIVERSAL_TABLES["deliveries"],
        columns=["match_id", "wicket_kind", "fielder_names", "bowler_id"],
        filters=and_filters,
    )
    if post_filter_mids is not None and not df.empty:
        df = df[df["match_id"].isin(post_filter_mids)].reset_index(drop=True)
    if use_cache:
        with _FIELDING_CACHE_LOCK:
            _FIELDING_CACHE[cache_key] = df
            _FIELDING_CACHE.move_to_end(cache_key)
            while len(_FIELDING_CACHE) > _FIELDING_CACHE_MAX_SIZE:
                _FIELDING_CACHE.popitem(last=False)
    return df, 1


def assess_player_fielding_and_keeping(
    *,
    player_id: str,
    use_uni: bool,
    canonical_format: Optional[str],
    format_group: Optional[str],
    gender: Optional[str],
    competition: Optional[str],
    competition_tier: Optional[str],
    team_type: Optional[str],
    include_domestic: Optional[bool],
    season: Optional[str],
    include_super_over: bool = False,
    use_cache: bool = True,
) -> tuple[FieldingAliasStatus, int]:
    """Conservatively count verified catches/stumpings/run-outs; block ambiguous alias attribution."""
    uniq, amb, status = resolve_player_fielding_aliases(player_id, use_uni=use_uni)

    if status == "unavailable_in_ipl_scope":
        return (
            FieldingAliasStatus(
                alias_status="unavailable_in_ipl_scope",
                disclosure=(
                    "IPL scope tables do not provide universal player_aliases/fielder_names resolution; "
                    "pass universal format/gender filters to inspect fielding dismissal counts."
                ),
            ),
            0,
        )
    if status == "ambiguous_alias":
        return (
            FieldingAliasStatus(
                alias_status="ambiguous_alias",
                unique_aliases=[],
                ambiguous_aliases=amb,
                disclosure=(
                    f"Fielder attribution suppressed: alias(es) {amb} map to multiple distinct canonical players in "
                    "player_aliases.parquet, and deliveries.parquet stores fielder_names without canonical fielder_id."
                ),
            ),
            0,
        )
    if status == "no_alias_found":
        return (
            FieldingAliasStatus(
                alias_status="no_alias_found",
                disclosure="No fielder alias entry exists for this player in player_aliases.parquet.",
            ),
            0,
        )

    w_df, extra_scans = _load_filtered_wicket_events(
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    if w_df.empty:
        return (
            FieldingAliasStatus(
                alias_status="unique_resolved",
                unique_aliases=uniq,
                ambiguous_aliases=amb,
                catches=0,
                stumpings=0,
                run_outs=0,
                caught_and_bowled=0,
                matches_with_events=0,
                disclosure="No wicket events matched the selected universal cohort filters.",
            ),
            extra_scans,
        )

    uniq_set = set(uniq)
    c_and_b_mask = (w_df["wicket_kind"] == "caught and bowled") & (w_df["bowler_id"] == player_id)
    caught_and_bowled = int(c_and_b_mask.sum())

    def _has_unique_alias(val: Any) -> bool:
        if val is None:
            return False
        if isinstance(val, (list, tuple, np.ndarray)):
            return any(str(item).strip() in uniq_set for item in val)
        return str(val).strip() in uniq_set

    matched_mask = w_df["fielder_names"].map(_has_unique_alias)
    matched = w_df[matched_mask]

    catches = int((matched["wicket_kind"] == "caught").sum())
    stumpings = int((matched["wicket_kind"] == "stumped").sum())
    run_outs = int((matched["wicket_kind"] == "run out").sum())
    match_ids = set(matched["match_id"].astype(str).tolist()) | set(
        w_df.loc[c_and_b_mask, "match_id"].astype(str).tolist()
    )

    amb_note = (
        f" Excluded ambiguous alias(es) {amb} to avoid false attribution."
        if amb
        else ""
    )
    return (
        FieldingAliasStatus(
            alias_status="unique_resolved",
            unique_aliases=uniq,
            ambiguous_aliases=amb,
            catches=catches,
            stumpings=stumpings,
            run_outs=run_outs,
            caught_and_bowled=caught_and_bowled,
            matches_with_events=len(match_ids),
            disclosure=(
                "Counts strictly reflect deliveries matched via unique fielder alias(es) and canonical "
                "caught-and-bowled bowler_id. Dropped catches, missed stumpings, and outfield vs "
                "wicketkeeper catch splits are unavailable in Cricsheet data." + amb_note
            ),
        ),
        extra_scans,
    )


def infer_player_coaching_role(
    *,
    format_group: str,
    bat_profile: BattingDNAProfile,
    bowl_profile: BowlingDNAProfile,
    fielding_status: FieldingAliasStatus,
) -> PlayerRoleClassification:
    """Classify batter/bowler/all_rounder/wicketkeeper_batter/insufficient_data using conservative rules."""
    gates = _format_gates(format_group)
    bat_balls = int(bat_profile.scoring_profile.balls_faced.value or 0)
    bat_inns = int(bat_profile.scoring_profile.innings_batted.value or 0)
    bowl_balls = int(bowl_profile.bowling_profile.legal_balls.value or 0)
    bowl_inns = int(bowl_profile.consistency_profile.innings_bowled or 0)
    stumpings = fielding_status.stumpings
    catches = fielding_status.catches

    rules: list[str] = []
    evidence = {
        "format_group": format_group,
        "batting_innings": bat_inns,
        "batting_balls_faced": bat_balls,
        "bowling_innings": bowl_inns,
        "bowling_legal_balls": bowl_balls,
        "fielding_alias_status": fielding_status.alias_status,
        "observed_stumpings": stumpings,
        "observed_catches": catches,
    }

    bat_active = bat_balls >= gates["min_bat_active"]
    bowl_active = bowl_balls >= gates["min_bowl_active"]

    if not bat_active and not bowl_active:
        rules.append(
            f"below_active_sample_gate(bat_balls={bat_balls}<{gates['min_bat_active']}, "
            f"bowl_balls={bowl_balls}<{gates['min_bowl_active']})"
        )
        conf_score, _, _, _ = compute_confidence_score(
            observed_sample=max(bat_balls, bowl_balls),
            minimum_gate=min(gates["min_bat_active"], gates["min_bowl_active"]),
            high_target=gates["high_bat_target"],
            effect_magnitude_norm=0.25,
            recency_share=0.5,
        )
        return PlayerRoleClassification(
            role="insufficient_data",
            confidence_score=round(min(conf_score, 39.0), 1),
            confidence_label="insufficient",
            rules_triggered=rules,
            evidence_summary=evidence,
            warning=(
                f"Observed participation ({bat_balls} batting balls, {bowl_balls} bowling legal balls) "
                f"is below the {format_group} coaching role classification gate."
            ),
        )

    # Conservative wicketkeeper rule: never from ambiguous aliases or 1-2 freak stumpings alone.
    is_keeper = False
    if fielding_status.alias_status != "unique_resolved":
        rules.append(f"wicketkeeper_check_skipped(fielding_status={fielding_status.alias_status})")
    elif stumpings is not None and stumpings > 0:
        low_bowl_share = bowl_inns <= max(2, int(0.25 * max(1, bat_inns)))
        if stumpings >= 5 and bat_active:
            is_keeper = True
            rules.append(f"wicketkeeper_verified_stumpings(stumpings={stumpings}>=5, bat_balls={bat_balls})")
        elif stumpings >= 3 and bat_inns >= 3 and bat_active and low_bowl_share:
            is_keeper = True
            rules.append(
                f"wicketkeeper_stumpings_and_low_bowling(stumpings={stumpings}>=3, bowl_inns={bowl_inns}, bat_inns={bat_inns})"
            )
        else:
            rules.append(
                f"stumping_count_below_wicketkeeper_gate(stumpings={stumpings}, bowl_inns={bowl_inns}, bat_balls={bat_balls})"
            )

    if is_keeper:
        conf_score, strength, _, _ = compute_confidence_score(
            observed_sample=bat_balls + int(stumpings or 0) * 15,
            minimum_gate=gates["min_bat_active"],
            high_target=gates["high_bat_target"],
            effect_magnitude_norm=0.75 if (stumpings or 0) >= 10 else 0.55,
            recency_share=0.75,
        )
        return PlayerRoleClassification(
            role="wicketkeeper_batter",
            confidence_score=conf_score,
            confidence_label="high" if strength == "strong" else ("moderate" if strength == "moderate" else "low"),
            rules_triggered=rules,
            evidence_summary=evidence,
        )

    is_dual_workload = (
        bat_balls >= gates["all_rounder_bat"]
        and bowl_balls >= gates["all_rounder_bowl"]
        and bat_inns >= 4
        and bowl_inns >= 4
        and (bowl_inns / max(1, bat_inns)) >= 0.30
        and (bat_inns / max(1, bowl_inns)) >= 0.30
        and (bowl_balls / max(1, bat_balls)) >= 0.15
        and (bat_balls / max(1, bowl_balls)) >= 0.15
    )
    if is_dual_workload:
        rules.append(
            f"all_rounder_dual_volume(bat_balls={bat_balls}>={gates['all_rounder_bat']}, "
            f"bowl_balls={bowl_balls}>={gates['all_rounder_bowl']}, bat_inns={bat_inns}, bowl_inns={bowl_inns})"
        )
        conf_score, strength, _, _ = compute_confidence_score(
            observed_sample=min(bat_balls, bowl_balls),
            minimum_gate=min(gates["all_rounder_bat"], gates["all_rounder_bowl"]),
            high_target=min(gates["high_bat_target"], gates["high_bowl_target"]),
            effect_magnitude_norm=0.70,
            recency_share=0.75,
        )
        return PlayerRoleClassification(
            role="all_rounder",
            confidence_score=conf_score,
            confidence_label="high" if strength == "strong" else ("moderate" if strength == "moderate" else "low"),
            rules_triggered=rules,
            evidence_summary=evidence,
        )

    if bowl_active and (
        not bat_active
        or (bowl_balls >= int(bat_balls * 1.15) and bowl_inns >= max(3, int(bat_inns * 0.70)))
    ):
        rules.append(
            f"primary_bowling_workload(bowl_balls={bowl_balls}, bowl_inns={bowl_inns}, bat_balls={bat_balls})"
        )
        conf_score, strength, _, _ = compute_confidence_score(
            observed_sample=bowl_balls,
            minimum_gate=gates["min_bowl_active"],
            high_target=gates["high_bowl_target"],
            effect_magnitude_norm=0.68,
            recency_share=0.75,
        )
        return PlayerRoleClassification(
            role="bowler",
            confidence_score=conf_score,
            confidence_label="high" if strength == "strong" else ("moderate" if strength == "moderate" else "low"),
            rules_triggered=rules,
            evidence_summary=evidence,
        )

    rules.append(
        f"primary_batting_workload(bat_balls={bat_balls}, bat_inns={bat_inns}, bowl_balls={bowl_balls})"
    )
    conf_score, strength, _, _ = compute_confidence_score(
        observed_sample=bat_balls,
        minimum_gate=gates["min_bat_active"],
        high_target=gates["high_bat_target"],
        effect_magnitude_norm=0.68,
        recency_share=0.75,
    )
    return PlayerRoleClassification(
        role="batter",
        confidence_score=conf_score,
        confidence_label="high" if strength == "strong" else ("moderate" if strength == "moderate" else "low"),
        rules_triggered=rules,
        evidence_summary=evidence,
    )


def _compare_metric_to_cohort(
    *,
    metric_key: str,
    label: str,
    domain: Literal["batting", "bowling"],
    player_val: Optional[float],
    unit: str,
    peer_df: pd.DataFrame,
    peer_col: str,
    higher_is_better: bool,
    sample_size: int,
    sample_unit: str,
    min_sample_gate: int,
) -> CohortMetricComparison:
    """Compare a player's observed metric strictly against peers in the same format/gender cohort."""
    if player_val is None or sample_size < min_sample_gate or peer_df.empty or peer_col not in peer_df.columns:
        return CohortMetricComparison(
            metric_key=metric_key,
            label=label,
            domain=domain,
            player_value=None if player_val is None else round(float(player_val), 2),
            unit=unit,
            cohort_mean=None,
            cohort_std=None,
            cohort_peer_count=0 if peer_df.empty else int(peer_df[peer_col].dropna().shape[0]) if peer_col in peer_df.columns else 0,
            z_score=None,
            higher_is_better=higher_is_better,
            performance_band="insufficient_data",
            sample_size=sample_size,
            sample_unit=sample_unit,
        )

    series = pd.to_numeric(peer_df[peer_col], errors="coerce").dropna()
    n_peers = int(len(series))
    if n_peers < 5:
        return CohortMetricComparison(
            metric_key=metric_key,
            label=label,
            domain=domain,
            player_value=round(float(player_val), 2),
            unit=unit,
            cohort_peer_count=n_peers,
            higher_is_better=higher_is_better,
            performance_band="insufficient_data",
            sample_size=sample_size,
            sample_unit=sample_unit,
        )

    mean_val = float(series.mean())
    std_val = float(series.std(ddof=0))
    if std_val <= 1e-9:
        z_raw = 0.0
    else:
        z_raw = (float(player_val) - mean_val) / std_val

    directional_z = z_raw if higher_is_better else -z_raw
    if directional_z >= 0.45:
        band: Literal["strength", "neutral", "improvement_area", "insufficient_data"] = "strength"
    elif directional_z <= -0.45:
        band = "improvement_area"
    else:
        band = "neutral"

    return CohortMetricComparison(
        metric_key=metric_key,
        label=label,
        domain=domain,
        player_value=round(float(player_val), 2),
        unit=unit,
        cohort_mean=round(mean_val, 2),
        cohort_std=round(std_val, 2),
        cohort_peer_count=n_peers,
        z_score=round(z_raw, 2),
        higher_is_better=higher_is_better,
        performance_band=band,
        sample_size=sample_size,
        sample_unit=sample_unit,
    )


def _extract_strengths_and_weaknesses(
    *,
    format_group: str,
    bat_dna: BattingDNAProfile,
    bowl_dna: BowlingDNAProfile,
    exploit_profile: Optional[PlayerExploitationProfile],
    comparisons: list[CohortMetricComparison],
) -> tuple[list[CoachingInsightItem], list[CoachingInsightItem]]:
    """Derive grounded strengths and improvement areas from Z-scores, phases, and extras."""
    gates = _format_gates(format_group)
    strengths: list[CoachingInsightItem] = []
    weaknesses: list[CoachingInsightItem] = []

    for comp in comparisons:
        if comp.performance_band in ("insufficient_data", "neutral") or comp.z_score is None:
            continue
        is_strength = comp.performance_band == "strength"
        mag = min(1.0, abs(comp.z_score) / 2.0)
        high_t = gates["high_bat_target"] if comp.domain == "batting" else gates["high_bowl_target"]
        min_g = gates["min_bat_active"] if comp.domain == "batting" else gates["min_bowl_active"]
        conf, ev_strength, _, _ = compute_confidence_score(
            observed_sample=comp.sample_size,
            minimum_gate=min_g,
            high_target=high_t,
            effect_magnitude_norm=mag,
            recency_share=0.75,
        )
        direction_word = "above" if comp.z_score > 0 else "below"
        quality_word = "favorable" if is_strength else "lags peer cohort benchmark"
        item = CoachingInsightItem(
            insight_id=f"cohort_{comp.metric_key}",
            category=comp.domain,
            kind="strength" if is_strength else "weakness",
            title=f"{comp.label} ({'Above Cohort Benchmark' if is_strength else 'Below Cohort Benchmark'})",
            summary=(
                f"Observed {comp.label.lower()} is {comp.player_value} {comp.unit} across {comp.sample_size} "
                f"{comp.sample_unit}, compared with peer cohort mean {comp.cohort_mean} "
                f"(Z = {comp.z_score:+.2f}, {abs(comp.z_score):.2f} SD {direction_word} cohort average — {quality_word})."
            ),
            metric_key=comp.metric_key,
            observed_value=comp.player_value,
            unit=comp.unit,
            cohort_mean=comp.cohort_mean,
            z_score=comp.z_score,
            sample_size=comp.sample_size,
            sample_unit=comp.sample_unit,
            confidence_score=conf,
            evidence_strength=ev_strength,
            is_low_sample=comp.sample_size < min_g,
        )
        (strengths if is_strength else weaknesses).append(item)

    # Phase-specific batting bottlenecks
    for ph in bat_dna.scoring_progression.phases:
        if ph.data_status == "insufficient_data" or ph.balls_faced < gates["min_bat_active"]:
            continue
        sr_floor = 38.0 if format_group == "Test_FC" else (82.0 if ph.phase == "middle" and format_group == "ODI_LA" else (112.0 if format_group == "ODI_LA" else (142.0 if ph.phase == "death" else 122.0)))
        dot_ceiling = 72.0 if format_group == "Test_FC" else (55.0 if format_group == "ODI_LA" else 39.0)
        if ph.strike_rate is not None and ph.strike_rate < sr_floor:
            conf, ev_s, _, _ = compute_confidence_score(
                observed_sample=ph.balls_faced,
                minimum_gate=gates["min_bat_active"],
                high_target=max(120, gates["min_bat_active"] * 4),
                effect_magnitude_norm=min(1.0, (sr_floor - ph.strike_rate) / max(10.0, sr_floor * 0.35)),
                recency_share=0.75,
            )
            weaknesses.append(
                CoachingInsightItem(
                    insight_id=f"bat_phase_{ph.phase}_sr",
                    category="batting",
                    kind="weakness",
                    title=f"{ph.phase.replace('_', ' ').title()} Scoring Tempo Below Benchmark",
                    summary=(
                        f"In the {ph.phase.replace('_', ' ')} phase, observed batting strike rate is "
                        f"{ph.strike_rate:.2f} (dot rate {ph.dot_pct or 0:.1f}%) across {ph.balls_faced} balls."
                    ),
                    metric_key=f"batting_{ph.phase}_strike_rate",
                    observed_value=round(float(ph.strike_rate), 2),
                    unit="runs/100 balls",
                    sample_size=ph.balls_faced,
                    sample_unit="balls faced",
                    confidence_score=conf,
                    evidence_strength=ev_s,
                    is_low_sample=ph.is_low_sample,
                )
            )
        elif ph.dot_pct is not None and ph.dot_pct > dot_ceiling:
            conf, ev_s, _, _ = compute_confidence_score(
                observed_sample=ph.balls_faced,
                minimum_gate=gates["min_bat_active"],
                high_target=max(120, gates["min_bat_active"] * 4),
                effect_magnitude_norm=min(1.0, (ph.dot_pct - dot_ceiling) / 20.0),
                recency_share=0.75,
            )
            weaknesses.append(
                CoachingInsightItem(
                    insight_id=f"bat_phase_{ph.phase}_dot",
                    category="batting",
                    kind="weakness",
                    title=f"High {ph.phase.replace('_', ' ').title()} Dot-Ball Pressure",
                    summary=(
                        f"Observed dot-ball percentage is {ph.dot_pct:.1f}% across {ph.balls_faced} balls in the "
                        f"{ph.phase.replace('_', ' ')} phase."
                    ),
                    metric_key=f"batting_{ph.phase}_dot_pct",
                    observed_value=round(float(ph.dot_pct), 2),
                    unit="pct",
                    sample_size=ph.balls_faced,
                    sample_unit="balls faced",
                    confidence_score=conf,
                    evidence_strength=ev_s,
                    is_low_sample=ph.is_low_sample,
                )
            )

    # Early-entry dismissal rate
    early_pct = exploit_profile.early_entry_dismissal_pct.value if exploit_profile is not None else None
    early_den = int(exploit_profile.early_entry_dismissal_pct.denominator or 0) if exploit_profile is not None else 0
    if early_pct is not None and early_den >= 6 and float(early_pct) >= 28.0:
        conf, ev_s, _, _ = compute_confidence_score(
            observed_sample=early_den,
            minimum_gate=6,
            high_target=30,
            effect_magnitude_norm=min(1.0, (float(early_pct) - 20.0) / 30.0),
            recency_share=0.75,
        )
        weaknesses.append(
            CoachingInsightItem(
                insight_id="bat_early_entry_risk",
                category="batting",
                kind="weakness",
                title="Early-Innings Settling Vulnerability",
                summary=(
                    f"Dismissed early in {float(early_pct):.1f}% of {early_den} innings batted, pointing to "
                    "initial ball-judgment and soft-hand defense gains."
                ),
                metric_key="early_entry_dismissal_pct",
                observed_value=round(float(early_pct), 2),
                unit="pct",
                sample_size=early_den,
                sample_unit="innings batted",
                confidence_score=conf,
                evidence_strength=ev_s,
                is_low_sample=early_den < 10,
            )
        )

    # Phase-specific bowling leaks + extras discipline
    for ph in bowl_dna.phase_analysis:
        if ph.data_status == "insufficient_data" or ph.legal_balls < gates["min_bowl_active"]:
            continue
        econ_ceil = 3.8 if format_group == "Test_FC" else (6.5 if format_group == "ODI_LA" else (9.6 if ph.phase == "death" else 8.4))
        if ph.economy is not None and ph.economy > econ_ceil:
            conf, ev_s, _, _ = compute_confidence_score(
                observed_sample=ph.legal_balls,
                minimum_gate=gates["min_bowl_active"],
                high_target=max(120, gates["min_bowl_active"] * 4),
                effect_magnitude_norm=min(1.0, (ph.economy - econ_ceil) / max(1.0, econ_ceil * 0.35)),
                recency_share=0.75,
            )
            weaknesses.append(
                CoachingInsightItem(
                    insight_id=f"bowl_phase_{ph.phase}_econ",
                    category="bowling",
                    kind="weakness",
                    title=f"{ph.phase.replace('_', ' ').title()} Bowling Economy Elevated",
                    summary=(
                        f"Observed economy is {ph.economy:.2f} RPO across {ph.overs} overs in the "
                        f"{ph.phase.replace('_', ' ')} phase."
                    ),
                    metric_key=f"bowling_{ph.phase}_economy",
                    observed_value=round(float(ph.economy), 2),
                    unit="runs/over",
                    sample_size=ph.legal_balls,
                    sample_unit="legal balls",
                    confidence_score=conf,
                    evidence_strength=ev_s,
                    is_low_sample=ph.is_low_sample,
                )
            )

    bowl_lb = int(bowl_dna.bowling_profile.legal_balls.value or 0)
    if bowl_lb >= gates["min_bowl_active"]:
        ex = bowl_dna.bowling_profile.extras_breakdown
        extras_pct = round(((ex.wides + ex.noballs) / float(bowl_lb)) * 100.0, 2)
        extras_thresh = 3.0 if format_group == "Test_FC" else 4.5
        if extras_pct >= extras_thresh:
            conf, ev_s, _, _ = compute_confidence_score(
                observed_sample=bowl_lb,
                minimum_gate=gates["min_bowl_active"],
                high_target=gates["high_bowl_target"],
                effect_magnitude_norm=min(1.0, (extras_pct - extras_thresh) / 4.0 + 0.25),
                recency_share=0.75,
            )
            weaknesses.append(
                CoachingInsightItem(
                    insight_id="bowl_extras_discipline",
                    category="discipline",
                    kind="weakness",
                    title="Wides & No-Balls Extras Rate Elevated",
                    summary=(
                        f"Conceded {ex.wides} wides and {ex.noballs} no-balls ({extras_pct:.2f} per 100 legal balls) "
                        f"across {bowl_lb} legal balls."
                    ),
                    metric_key="extras_per_100_legal_balls",
                    observed_value=extras_pct,
                    unit="pct",
                    sample_size=bowl_lb,
                    sample_unit="legal balls",
                    confidence_score=conf,
                    evidence_strength=ev_s,
                    is_low_sample=False,
                )
            )

    strengths.sort(key=lambda x: x.confidence_score, reverse=True)
    weaknesses.sort(key=lambda x: x.confidence_score, reverse=True)
    return strengths[:6], weaknesses[:8]


def _extract_matchup_vulnerabilities(
    *,
    format_group: str,
    balls_per_over: int,
    exploit_profile: Optional[PlayerExploitationProfile],
) -> list[MatchupVulnerabilitySummary]:
    if exploit_profile is None:
        return []
    gates = _format_gates(format_group)
    out: list[MatchupVulnerabilitySummary] = []

    def _from_item(
        item: BatterVsBowlerExploitationItem,
        duel_role: Literal["vs_bowler", "vs_batter"],
    ) -> Optional[MatchupVulnerabilitySummary]:
        if duel_role == "vs_bowler":
            balls = int(item.balls_faced)
            if balls < gates["matchup_min_balls"]:
                return None
            opp_id = item.bowler_id
            opp_name = item.bowler_name
            rate_val = item.strike_rate
            is_vuln = item.dismissals >= 2 or (
                item.strike_rate is not None and item.strike_rate < (50.0 if format_group == "Test_FC" else 112.0)
            )
            if not is_vuln:
                return None
            mag = min(1.0, (item.dismissals / 4.0) * 0.7 + 0.25)
            txt = (
                f"Struggles vs {opp_name}: {item.runs_scored} runs off {balls} balls, "
                f"{item.dismissals} dismissals (SR {rate_val if rate_val is not None else 'N/A'})."
            )
        else:
            balls = int(item.legal_balls)
            if balls < gates["matchup_min_balls"]:
                return None
            opp_id = item.batter_id
            opp_name = item.batter_name
            econ_val = round((item.runs_scored * balls_per_over) / float(balls), 2) if balls > 0 else None
            rate_val = econ_val
            if econ_val is None or econ_val < (4.2 if format_group == "Test_FC" else 9.0) or item.dismissals > 1:
                return None
            mag = min(1.0, ((econ_val - (4.0 if format_group == "Test_FC" else 8.0)) / 4.0) + 0.25)
            txt = (
                f"Expensive matchup vs {opp_name}: conceded {item.runs_scored} runs in {balls} legal balls "
                f"(Econ {econ_val}, {item.dismissals} dismissals)."
            )
        conf, ev_s, _, _ = compute_confidence_score(
            observed_sample=balls,
            minimum_gate=gates["matchup_min_balls"],
            high_target=gates["matchup_high_balls"],
            effect_magnitude_norm=mag,
            recency_share=0.70,
        )
        return MatchupVulnerabilitySummary(
            opponent_player_id=opp_id,
            opponent_name=opp_name,
            duel_role=duel_role,
            balls=balls,
            runs=item.runs_scored,
            dismissals=item.dismissals,
            strike_rate_or_economy=rate_val,
            dot_pct=item.dot_pct,
            confidence_score=conf,
            evidence_strength=ev_s,
            is_low_sample=item.is_low_sample,
            summary=txt,
        )

    for nm in exploit_profile.top_nemesis_bowlers:
        converted = _from_item(nm, "vs_bowler")
        if converted is not None:
            out.append(converted)
    for tg in exploit_profile.top_target_batters:
        converted = _from_item(tg, "vs_batter")
        if converted is not None:
            out.append(converted)
    out.sort(key=lambda x: x.confidence_score, reverse=True)
    return out[:6]


def build_personal_player_assessment(
    player_id: str,
    *,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
    season: Optional[str] = None,
    venue_id: Optional[str] = None,
    opponent_team_id: Optional[str] = None,
    include_super_over: bool = False,
    include_cohort_comparison: bool = True,
    use_cache: bool = True,
) -> PersonalPlayerAssessment:
    """Build single-scan Personal Cricket Coach assessment reusing Modules 2, 3, and 4."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    cache_key = (
        prov_scope,
        player_id,
        canonical_format,
        format_group,
        gender,
        competition,
        competition_tier,
        team_type,
        include_domestic,
        season,
        venue_id,
        opponent_team_id,
        include_super_over,
        include_cohort_comparison,
    )
    if use_cache:
        with _ASSESSMENT_CACHE_LOCK:
            cached = _ASSESSMENT_CACHE.get(cache_key)
            if cached is not None:
                _ASSESSMENT_CACHE.move_to_end(cache_key)
                return cached.model_copy(update={"scans_executed": 0, "cache_hit": True})

    ctx: PlayerDNAContext = load_player_dna_context(
        player_id=player_id,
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
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    if ctx.players_lookup.empty:
        raise AppHTTPException(
            status_code=404,
            code="PLAYER_NOT_FOUND",
            message=f"Player '{player_id}' was not found in scope '{ctx.prov_scope}'.",
        )
    combined_role = (
        pd.concat([ctx.bat_df, ctx.bowl_df], ignore_index=True)
        if (not ctx.bat_df.empty or not ctx.bowl_df.empty)
        else pd.DataFrame()
    )
    eff_fmt, eff_fg, formats_included, eff_gender, eff_bpo, _ = _resolve_cohort_or_raise(
        combined_role, canonical_format, format_group, gender
    )

    bat_dna, s_bat, _ = build_batting_dna_profile(
        player_id=player_id,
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
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    bowl_dna, s_bowl, _ = build_bowling_dna_profile(
        player_id=player_id,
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
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    pres_dna, s_pres, _ = build_pressure_dna_profile(
        player_id=player_id,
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
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    arch_dna, s_arch, _ = build_player_archetypes_profile(
        player_id=player_id,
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
        opponent_team_id=opponent_team_id,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )
    exploit_prof: Optional[PlayerExploitationProfile] = None
    if not ctx.bat_df.empty:
        exploit_prof = build_player_exploitation_profile(
            player_id=player_id,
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
            opponent_team_id=opponent_team_id,
            use_cache=use_cache,
        )

    fielding_status, s_field = assess_player_fielding_and_keeping(
        player_id=player_id,
        use_uni=ctx.use_uni,
        canonical_format=eff_fmt,
        format_group=eff_fg if eff_fmt is None else None,
        gender=eff_gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        season=season,
        include_super_over=include_super_over,
        use_cache=use_cache,
    )

    role_cls = infer_player_coaching_role(
        format_group=eff_fg,
        bat_profile=bat_dna,
        bowl_profile=bowl_dna,
        fielding_status=fielding_status,
    )

    gates = _format_gates(eff_fg)
    bat_balls = int(bat_dna.scoring_profile.balls_faced.value or 0)
    bowl_lb = int(bowl_dna.bowling_profile.legal_balls.value or 0)

    comparisons: list[CohortMetricComparison] = []
    if include_cohort_comparison:
        if bat_balls >= gates["min_bat_active"]:
            bat_peers = _get_or_build_peer_cohort_df(
                role="batting",
                use_uni=ctx.use_uni,
                prov_scope=ctx.prov_scope,
                eff_fmt=eff_fmt,
                eff_fg=eff_fg,
                eff_gender=eff_gender,
                competition=competition,
                competition_tier=competition_tier,
                team_type=team_type,
                include_domestic=include_domestic,
                season=season,
                include_super_over=include_super_over,
                use_cache=use_cache,
            )
            comparisons.extend(
                [
                    _compare_metric_to_cohort(
                        metric_key="batting_average",
                        label="Batting Average",
                        domain="batting",
                        player_val=bat_dna.scoring_profile.batting_average.value,
                        unit="runs/dismissal",
                        peer_df=bat_peers,
                        peer_col="average",
                        higher_is_better=True,
                        sample_size=int(bat_dna.scoring_profile.dismissals.value or 0),
                        sample_unit="dismissals",
                        min_sample_gate=5,
                    ),
                    _compare_metric_to_cohort(
                        metric_key="batting_strike_rate",
                        label="Batting Strike Rate",
                        domain="batting",
                        player_val=bat_dna.scoring_profile.strike_rate.value,
                        unit="runs/100 balls",
                        peer_df=bat_peers,
                        peer_col="strike_rate",
                        higher_is_better=True,
                        sample_size=bat_balls,
                        sample_unit="balls faced",
                        min_sample_gate=gates["min_bat_active"],
                    ),
                    _compare_metric_to_cohort(
                        metric_key="batting_dot_pct",
                        label="Batting Dot-Ball Percentage",
                        domain="batting",
                        player_val=bat_dna.scoring_profile.dot_ball_pct.value,
                        unit="pct",
                        peer_df=bat_peers,
                        peer_col="dot_pct",
                        higher_is_better=False,
                        sample_size=bat_balls,
                        sample_unit="balls faced",
                        min_sample_gate=gates["min_bat_active"],
                    ),
                    _compare_metric_to_cohort(
                        metric_key="batting_boundary_pct",
                        label="Batting Boundary Percentage",
                        domain="batting",
                        player_val=bat_dna.scoring_profile.boundary_pct.value,
                        unit="pct",
                        peer_df=bat_peers,
                        peer_col="boundary_ball_pct",
                        higher_is_better=True,
                        sample_size=bat_balls,
                        sample_unit="balls faced",
                        min_sample_gate=gates["min_bat_active"],
                    ),
                ]
            )
        if bowl_lb >= gates["min_bowl_active"]:
            bowl_peers = _get_or_build_peer_cohort_df(
                role="bowling",
                use_uni=ctx.use_uni,
                prov_scope=ctx.prov_scope,
                eff_fmt=eff_fmt,
                eff_fg=eff_fg,
                eff_gender=eff_gender,
                competition=competition,
                competition_tier=competition_tier,
                team_type=team_type,
                include_domestic=include_domestic,
                season=season,
                include_super_over=include_super_over,
                use_cache=use_cache,
            )
            comparisons.extend(
                [
                    _compare_metric_to_cohort(
                        metric_key="bowling_economy",
                        label="Bowling Economy Rate",
                        domain="bowling",
                        player_val=bowl_dna.bowling_profile.economy_rate.value,
                        unit="runs/over",
                        peer_df=bowl_peers,
                        peer_col="economy",
                        higher_is_better=False,
                        sample_size=bowl_lb,
                        sample_unit="legal balls",
                        min_sample_gate=gates["min_bowl_active"],
                    ),
                    _compare_metric_to_cohort(
                        metric_key="bowling_strike_rate",
                        label="Bowling Strike Rate",
                        domain="bowling",
                        player_val=bowl_dna.bowling_profile.bowling_strike_rate.value,
                        unit="balls/wicket",
                        peer_df=bowl_peers,
                        peer_col="bowling_strike_rate",
                        higher_is_better=False,
                        sample_size=int(bowl_dna.bowling_profile.wickets.value or 0),
                        sample_unit="wickets",
                        min_sample_gate=5,
                    ),
                    _compare_metric_to_cohort(
                        metric_key="bowling_dot_pct",
                        label="Bowling Dot-Ball Percentage",
                        domain="bowling",
                        player_val=bowl_dna.bowling_profile.dot_ball_pct.value,
                        unit="pct",
                        peer_df=bowl_peers,
                        peer_col="dot_pct",
                        higher_is_better=True,
                        sample_size=bowl_lb,
                        sample_unit="legal balls",
                        min_sample_gate=gates["min_bowl_active"],
                    ),
                ]
            )

    strengths, weaknesses = _extract_strengths_and_weaknesses(
        format_group=eff_fg,
        bat_dna=bat_dna,
        bowl_dna=bowl_dna,
        exploit_profile=exploit_prof,
        comparisons=comparisons,
    )
    matchup_vulns = _extract_matchup_vulnerabilities(
        format_group=eff_fg,
        balls_per_over=eff_bpo or (5 if eff_fmt == "Hundred" else 6),
        exploit_profile=exploit_prof,
    )

    # Pressure splits summary (strictly factual, no outcome claims)
    bat_pressure = {
        s.situation_key: {
            "innings": s.innings_count,
            "balls": s.balls_or_legal_balls,
            "average": s.average,
            "strike_rate": s.strike_rate_or_economy,
            "data_status": s.data_status,
        }
        for s in pres_dna.batting_situations
    }
    bowl_pressure = {
        s.situation_key: {
            "innings": s.innings_count,
            "legal_balls": s.balls_or_legal_balls,
            "economy": s.strike_rate_or_economy,
            "average": s.average,
            "data_status": s.data_status,
        }
        for s in pres_dna.bowling_situations
    }

    measured_performance = {
        "data_kind": "observed_historical_telemetry",
        "batting": {
            "innings": int(bat_dna.scoring_profile.innings_batted.value or 0),
            "runs": int(bat_dna.scoring_profile.total_runs.value or 0),
            "balls_faced": bat_balls,
            "dismissals": int(bat_dna.scoring_profile.dismissals.value or 0),
            "average": bat_dna.scoring_profile.batting_average.value,
            "strike_rate": bat_dna.scoring_profile.strike_rate.value,
            "dot_pct": bat_dna.scoring_profile.dot_ball_pct.value,
            "boundary_pct": bat_dna.scoring_profile.boundary_pct.value,
            "early_entry_dismissal_pct": (
                exploit_prof.early_entry_dismissal_pct.value if exploit_prof is not None else None
            ),
            "phases": [
                {
                    "phase": ph.phase,
                    "balls_faced": ph.balls_faced,
                    "runs": ph.runs,
                    "strike_rate": ph.strike_rate,
                    "dot_pct": ph.dot_pct,
                    "data_status": ph.data_status,
                }
                for ph in bat_dna.scoring_progression.phases
            ],
            "consistency": {
                "median_runs": bat_dna.consistency_profile.median_runs_per_innings.value,
                "duck_pct": bat_dna.consistency_profile.duck_frequency_pct.value,
                "thirty_plus_pct": bat_dna.consistency_profile.thirty_plus_frequency_pct.value,
                "fifty_plus_pct": bat_dna.consistency_profile.fifty_plus_frequency_pct.value,
            },
            "pressure_splits": bat_pressure,
            "data_status": bat_dna.data_status,
        },
        "bowling": {
            "innings": int(bowl_dna.consistency_profile.innings_bowled or 0),
            "overs": bowl_dna.bowling_profile.overs.value,
            "legal_balls": bowl_lb,
            "balls_per_over": eff_bpo,
            "runs_conceded": int(bowl_dna.bowling_profile.runs_conceded.value or 0),
            "wickets": int(bowl_dna.bowling_profile.wickets.value or 0),
            "economy": bowl_dna.bowling_profile.economy_rate.value,
            "bowling_average": bowl_dna.bowling_profile.bowling_average.value,
            "bowling_strike_rate": bowl_dna.bowling_profile.bowling_strike_rate.value,
            "dot_pct": bowl_dna.bowling_profile.dot_ball_pct.value,
            "wides": bowl_dna.bowling_profile.extras_breakdown.wides,
            "noballs": bowl_dna.bowling_profile.extras_breakdown.noballs,
            "phases": [
                {
                    "phase": ph.phase,
                    "overs": ph.overs,
                    "legal_balls": ph.legal_balls,
                    "economy": ph.economy,
                    "dot_pct": ph.dot_pct,
                    "wickets": ph.wickets,
                    "data_status": ph.data_status,
                }
                for ph in bowl_dna.phase_analysis
            ],
            "pressure_splits": bowl_pressure,
            "data_status": bowl_dna.data_status,
        },
        "fielding": fielding_status.model_dump(),
    }

    statistical_inference = {
        "data_kind": "heuristic_and_cohort_zscore_inference",
        "z_score_cohort": {
            "scope": ctx.prov_scope,
            "canonical_format": eff_fmt,
            "format_group": eff_fg,
            "gender": eff_gender,
        },
        "cohort_comparisons": [c.model_dump() for c in comparisons],
        "archetypes": [
            {
                "archetype_id": a.archetype_id,
                "label": a.label,
                "role": a.role,
                "confidence": a.confidence,
                "rules_triggered": a.rules_triggered,
            }
            for a in arch_dna.archetypes
        ],
    }

    overall_status: Literal["available", "low_sample", "insufficient_data"]
    if role_cls.role == "insufficient_data" or (
        bat_dna.data_status == "insufficient_data" and bowl_dna.data_status == "insufficient_data"
    ):
        overall_status = "insufficient_data"
    elif bat_dna.data_status == "low_sample" or bowl_dna.data_status == "low_sample":
        overall_status = "low_sample"
    else:
        overall_status = "available"

    total_scans = int(ctx.scans_executed + s_bat + s_bowl + s_pres + s_arch + s_field)
    assessment = PersonalPlayerAssessment(
        player_id=player_id,
        player_name=bat_dna.name,
        scope=ctx.prov_scope,
        canonical_format=eff_fmt,
        format_group=eff_fg,
        formats_included=formats_included,
        gender=eff_gender,
        balls_per_over=eff_bpo,
        data_status=overall_status,
        role_classification=role_cls,
        measured_performance=measured_performance,
        statistical_inference=statistical_inference,
        strengths=strengths,
        weaknesses=weaknesses,
        matchup_vulnerabilities=matchup_vulns,
        fielding_assessment=fielding_status,
        manual_inputs_needed=[ManualCoachingInputPrompt(**item) for item in _MANUAL_INPUT_PROMPTS],
        unsupported_telemetry=list(_COACHING_UNSUPPORTED_TELEMETRY),
        confidence_summary={
            "overall_confidence_score": role_cls.confidence_score,
            "evidence_strength": role_cls.confidence_label,
            "batting_balls_faced": bat_balls,
            "bowling_legal_balls": bowl_lb,
            "fielding_alias_status": fielding_status.alias_status,
            "cohort_comparisons_computed": sum(1 for c in comparisons if c.z_score is not None),
        },
        scans_executed=total_scans,
        cache_hit=ctx.cache_hit and s_field == 0,
        provenance=load_provenance(ctx.prov_scope),
    )

    if use_cache:
        with _ASSESSMENT_CACHE_LOCK:
            _ASSESSMENT_CACHE[cache_key] = assessment
            _ASSESSMENT_CACHE.move_to_end(cache_key)
            while len(_ASSESSMENT_CACHE) > _ASSESSMENT_CACHE_MAX_SIZE:
                _ASSESSMENT_CACHE.popitem(last=False)

    return assessment
