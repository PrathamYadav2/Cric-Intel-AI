"""Phase D.3 explainable Player Archetypes and normalized Peer Similarity engine."""

from collections import OrderedDict
import math
from threading import Lock
from typing import Any, Literal, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel

from src.analytics.batting import BATTING_COLUMNS, _aggregate_batting
from src.analytics.bowling import BOWLING_COLUMNS, _aggregate_bowling
from src.analytics.data_loader import is_universal_scope, load_deliveries
from src.analytics.dna_profiles import (
    DataStatus,
    _resolve_cohort_or_raise,
    build_batting_dna_profile,
    build_bowling_dna_profile,
)
from src.analytics.metrics_config import get_format_thresholds
from src.analytics.player_dna import load_player_dna_context
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES

_PEER_COHORT_CACHE_MAX_SIZE = 12
_ARCH_SIM_CACHE_MAX_SIZE = 64
_ARCH_LOCK = Lock()
_PEER_COHORT_CACHE: OrderedDict[tuple[Any, ...], pd.DataFrame] = OrderedDict()
_ARCH_RESULT_CACHE: OrderedDict[tuple[Any, ...], Any] = OrderedDict()

SIMILARITY_DISCLAIMER = (
    "Statistical profile similarity measures normalized career and phase alignment within the same format "
    "and gender cohort. It does not claim identical playing styles, handedness, or bowling types."
)


def clear_archetype_and_similarity_caches() -> None:
    """Clear bounded peer-feature, archetype, and similarity caches."""
    with _ARCH_LOCK:
        _PEER_COHORT_CACHE.clear()
        _ARCH_RESULT_CACHE.clear()


# ---------------------------------------------------------------------------
# 5. PLAYER ARCHETYPES (Explainable Heuristic Classification)
# ---------------------------------------------------------------------------


class PlayerArchetypeItem(BaseModel):
    """Single explainable heuristic player role classification."""

    archetype_id: str
    label: str
    role: Literal["batting", "bowling"]
    confidence: Literal["high", "moderate", "provisional"]
    is_heuristic: bool = True
    rules_triggered: list[str]
    supporting_metrics: dict[str, Any]


class PlayerArchetypesProfile(BaseModel):
    """Format-aware batting and bowling archetypes with sample transparency."""

    player_id: str
    name: str
    unique_name: str
    scope: str
    canonical_format: Optional[str] = None
    format_group: Optional[str] = None
    formats_included: list[str]
    gender: Optional[str] = None
    is_heuristic: bool = True
    classification_method: str = "transparent_format_aware_rules"
    data_status: DataStatus
    status_reason: Optional[str] = None
    archetypes: list[PlayerArchetypeItem]


def _phase_share_map(phases: list[Any], count_attr: str, total_count: int) -> dict[str, tuple[float, Any]]:
    out: dict[str, tuple[float, Any]] = {}
    if total_count <= 0:
        return out
    for p in phases:
        cnt = int(getattr(p, count_attr))
        out[str(p.phase)] = (round((cnt / total_count) * 100.0, 2), p)
    return out


def _evaluate_batting_archetypes(bat_prof: Any) -> tuple[list[PlayerArchetypeItem], Optional[str]]:
    if bat_prof.data_status == "insufficient_data":
        return [], "Insufficient batting sample size."

    sp = bat_prof.scoring_profile
    inns = int(sp.innings_batted.value or 0)
    balls = int(sp.balls_faced.value or 0)
    thresholds = get_format_thresholds(bat_prof.format_group)
    if inns < thresholds["batting_innings"] or balls < thresholds["batting_balls"]:
        return [], (
            f"Batting sample ({inns} innings, {balls} balls) below format minimum "
            f"({thresholds['batting_innings']} innings, {thresholds['batting_balls']} balls)."
        )

    avg = float(sp.batting_average.value) if sp.batting_average.value is not None else 0.0
    sr = float(sp.strike_rate.value) if sp.strike_rate.value is not None else 0.0
    bpct = float(sp.boundary_pct.value) if sp.boundary_pct.value is not None else 0.0
    br_pct = float(sp.boundary_runs_pct.value) if sp.boundary_runs_pct.value is not None else 0.0
    rot_pct = float(sp.strike_rotation_pct.value) if sp.strike_rotation_pct.value is not None else 0.0
    thirty_pct = float(bat_prof.consistency_profile.thirty_plus_frequency_pct.value or 0.0)
    fifty_pct = float(bat_prof.consistency_profile.fifty_plus_frequency_pct.value or 0.0)

    ph_map = _phase_share_map(bat_prof.scoring_progression.phases, "balls_faced", balls)
    conf: Literal["high", "moderate", "provisional"] = (
        "high" if inns >= 20 else ("moderate" if inns >= 10 else "provisional")
    )

    awards: list[PlayerArchetypeItem] = []
    fg = bat_prof.format_group

    if fg == "T20":
        pp_share, pp_obj = ph_map.get("powerplay", (0.0, None))
        mid_share, _ = ph_map.get("middle", (0.0, None))
        death_share, death_obj = ph_map.get("death", (0.0, None))
        pp_sr = float(pp_obj.strike_rate) if (pp_obj and pp_obj.strike_rate is not None) else 0.0
        death_sr = float(death_obj.strike_rate) if (death_obj and death_obj.strike_rate is not None) else 0.0

        if pp_share >= 35.0 and (pp_sr >= 130.0 or (sr >= 132.0 and bpct >= 16.0)):
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="aggressive_opener",
                    label="Aggressive Opener",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[
                        f"Powerplay ball share {pp_share:.1f}% >= 35%",
                        f"Powerplay SR {pp_sr:.1f} >= 130 (or career SR {sr:.1f} >= 132 & boundary% {bpct:.1f}% >= 16%)",
                    ],
                    supporting_metrics={"pp_ball_share_pct": pp_share, "pp_strike_rate": pp_sr, "strike_rate": sr, "boundary_pct": bpct},
                )
            )
        if death_share >= 28.0 and (death_sr >= 145.0 or sr >= 138.0):
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="finisher",
                    label="Finisher",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[
                        f"Death-overs ball share {death_share:.1f}% >= 28%",
                        f"Death SR {death_sr:.1f} >= 145 (or career SR {sr:.1f} >= 138)",
                    ],
                    supporting_metrics={"death_ball_share_pct": death_share, "death_strike_rate": death_sr, "strike_rate": sr},
                )
            )
        if bpct >= 18.0 or (br_pct >= 62.0 and sr >= 135.0):
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="power_hitter",
                    label="Power Hitter",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[
                        f"Boundary ball% {bpct:.1f}% >= 18% or (boundary run% {br_pct:.1f}% >= 62% & SR {sr:.1f} >= 135)",
                    ],
                    supporting_metrics={"boundary_pct": bpct, "boundary_runs_pct": br_pct, "strike_rate": sr},
                )
            )
        if avg >= 32.0 and inns >= 10 and rot_pct >= 42.0 and thirty_pct >= 30.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="anchor",
                    label="Anchor",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[
                        f"Batting avg {avg:.1f} >= 32 across {inns} innings",
                        f"Strike rotation {rot_pct:.1f}% >= 42% and 30+ innings% {thirty_pct:.1f}% >= 30%",
                    ],
                    supporting_metrics={"average": avg, "strike_rotation_pct": rot_pct, "thirty_plus_pct": thirty_pct},
                )
            )
        if mid_share >= 45.0 and rot_pct >= 40.0 and sr < 140.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="middle_order_accumulator",
                    label="Middle-Order Accumulator",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[
                        f"Middle-overs ball share {mid_share:.1f}% >= 45% and strike rotation {rot_pct:.1f}% >= 40%",
                    ],
                    supporting_metrics={"middle_ball_share_pct": mid_share, "strike_rotation_pct": rot_pct, "strike_rate": sr},
                )
            )

    elif fg == "ODI_LA":
        pp_share, pp_obj = ph_map.get("powerplay", (0.0, None))
        mid_share, _ = ph_map.get("middle", (0.0, None))
        death_share, death_obj = ph_map.get("death", (0.0, None))
        pp_sr = float(pp_obj.strike_rate) if (pp_obj and pp_obj.strike_rate is not None) else 0.0
        death_sr = float(death_obj.strike_rate) if (death_obj and death_obj.strike_rate is not None) else 0.0

        if pp_share >= 35.0 and pp_sr >= 90.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="aggressive_opener",
                    label="Aggressive Opener",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Powerplay ball share {pp_share:.1f}% >= 35% & powerplay SR {pp_sr:.1f} >= 90"],
                    supporting_metrics={"pp_ball_share_pct": pp_share, "pp_strike_rate": pp_sr, "strike_rate": sr},
                )
            )
        if death_share >= 24.0 and death_sr >= 112.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="finisher",
                    label="Finisher",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Death ball share {death_share:.1f}% >= 24% & death SR {death_sr:.1f} >= 112"],
                    supporting_metrics={"death_ball_share_pct": death_share, "death_strike_rate": death_sr, "strike_rate": sr},
                )
            )
        if bpct >= 12.0 and sr >= 100.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="power_hitter",
                    label="Power Hitter",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Boundary ball% {bpct:.1f}% >= 12% and SR {sr:.1f} >= 100"],
                    supporting_metrics={"boundary_pct": bpct, "strike_rate": sr},
                )
            )
        if avg >= 40.0 and thirty_pct >= 42.0 and rot_pct >= 42.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="anchor",
                    label="Anchor",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Batting avg {avg:.1f} >= 40, 30+ innings% {thirty_pct:.1f}% >= 42%, rotation {rot_pct:.1f}% >= 42%"],
                    supporting_metrics={"average": avg, "thirty_plus_pct": thirty_pct, "strike_rotation_pct": rot_pct},
                )
            )
        if mid_share >= 48.0 and rot_pct >= 42.0 and sr < 95.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="middle_order_accumulator",
                    label="Middle-Order Accumulator",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Middle-overs ball share {mid_share:.1f}% >= 48% & strike rotation {rot_pct:.1f}% >= 42%"],
                    supporting_metrics={"middle_ball_share_pct": mid_share, "strike_rotation_pct": rot_pct},
                )
            )

    else:  # Test_FC
        nb_share, _ = ph_map.get("new_ball", (0.0, None))
        if sr >= 62.0 and bpct >= 11.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="counter_attacking_batter",
                    label="Counter-Attacking Batter",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Red-ball SR {sr:.1f} >= 62 & boundary% {bpct:.1f}% >= 11%"],
                    supporting_metrics={"strike_rate": sr, "boundary_pct": bpct, "average": avg},
                )
            )
        if avg >= 38.0 and fifty_pct >= 28.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="test_anchor",
                    label="Anchor / Accumulator",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"Red-ball avg {avg:.1f} >= 38 & 50+ innings% {fifty_pct:.1f}% >= 28%"],
                    supporting_metrics={"average": avg, "fifty_plus_pct": fifty_pct, "strike_rate": sr},
                )
            )
        if nb_share >= 35.0 and avg >= 32.0:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="new_ball_top_order",
                    label="New-Ball Top-Order Batter",
                    role="batting",
                    confidence=conf,
                    rules_triggered=[f"New-ball phase share {nb_share:.1f}% >= 35% & avg {avg:.1f} >= 32"],
                    supporting_metrics={"new_ball_share_pct": nb_share, "average": avg},
                )
            )

    return awards, None


def _evaluate_bowling_archetypes(bowl_prof: Any) -> tuple[list[PlayerArchetypeItem], Optional[str]]:
    if bowl_prof.data_status == "insufficient_data":
        return [], "Insufficient bowling sample size."

    bp = bowl_prof.bowling_profile
    inns = int(bp.overs.denominator if False else bowl_prof.consistency_profile.innings_bowled)
    balls = int(bp.legal_balls.value or 0)
    thresholds = get_format_thresholds(bowl_prof.format_group)
    if inns < thresholds["bowling_innings"] or balls < thresholds["bowling_legal_balls"]:
        return [], (
            f"Bowling sample ({inns} innings, {balls} legal balls) below format minimum "
            f"({thresholds['bowling_innings']} innings, {thresholds['bowling_legal_balls']} legal balls)."
        )

    econ = float(bp.economy_rate.value) if bp.economy_rate.value is not None else 99.0
    b_avg = float(bp.bowling_average.value) if bp.bowling_average.value is not None else 999.0
    b_sr = float(bp.bowling_strike_rate.value) if bp.bowling_strike_rate.value is not None else 999.0
    dot_pct = float(bp.dot_ball_pct.value) if bp.dot_ball_pct.value is not None else 0.0
    wkts = int(bp.wickets.value or 0)

    ph_map = {str(p.phase): p for p in bowl_prof.phase_analysis}
    conf: Literal["high", "moderate", "provisional"] = (
        "high" if inns >= 20 else ("moderate" if inns >= 10 else "provisional")
    )

    awards: list[PlayerArchetypeItem] = []
    fg = bowl_prof.format_group

    if fg in ("T20", "ODI_LA"):
        pp = ph_map.get("powerplay")
        mid = ph_map.get("middle")
        death = ph_map.get("death")
        pp_share = float(pp.ball_share_pct or 0.0) if pp else 0.0
        mid_share = float(mid.ball_share_pct or 0.0) if mid else 0.0
        death_share = float(death.ball_share_pct or 0.0) if death else 0.0

        pp_econ_gate = 7.2 if fg == "T20" else 5.0
        death_econ_gate = 9.2 if fg == "T20" else 6.5
        mid_sr_gate = 20.0 if fg == "T20" else 34.0
        econ_gate = 7.0 if fg == "T20" else 5.0
        dot_gate = 40.0 if fg == "T20" else 52.0

        if pp_share >= 35.0 and pp and pp.economy is not None and float(pp.economy) <= pp_econ_gate:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="powerplay_specialist",
                    label="Powerplay Specialist",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Powerplay share {pp_share:.1f}% >= 35% & powerplay econ {pp.economy:.2f} <= {pp_econ_gate:.1f}"],
                    supporting_metrics={"pp_ball_share_pct": pp_share, "pp_economy": float(pp.economy), "pp_wickets": pp.wickets},
                )
            )
        if death_share >= 30.0 and death and (
            (death.economy is not None and float(death.economy) <= death_econ_gate)
            or float(death.wicket_share_pct or 0.0) >= 35.0
        ):
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="death_overs_bowler",
                    label="Death-Overs Bowler",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Death ball share {death_share:.1f}% >= 30% & strong death economy/wicket output"],
                    supporting_metrics={"death_ball_share_pct": death_share, "death_economy": death.economy, "death_wicket_share_pct": death.wicket_share_pct},
                )
            )
        if mid_share >= 40.0 and mid and mid.bowling_strike_rate is not None and float(mid.bowling_strike_rate) <= mid_sr_gate and mid.wickets >= 5:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="middle_overs_wicket_taker",
                    label="Middle-Overs Wicket Taker",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Middle-overs share {mid_share:.1f}% >= 40% & middle SR {mid.bowling_strike_rate:.1f} <= {mid_sr_gate:.1f}"],
                    supporting_metrics={"middle_ball_share_pct": mid_share, "middle_strike_rate": float(mid.bowling_strike_rate), "middle_wickets": mid.wickets},
                )
            )
        if econ <= econ_gate and dot_pct >= dot_gate:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="economy_focused_bowler",
                    label="Economy-Focused Bowler",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Economy {econ:.2f} <= {econ_gate:.1f} & dot-ball% {dot_pct:.1f}% >= {dot_gate:.1f}%"],
                    supporting_metrics={"economy": econ, "dot_pct": dot_pct, "wickets": wkts},
                )
            )
        if pp_share >= 20.0 and mid_share >= 20.0 and death_share >= 20.0 and inns >= 10:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="all_phase_bowler",
                    label="All-Phase Bowler",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Balanced workload >= 20% across powerplay ({pp_share:.1f}%), middle ({mid_share:.1f}%), and death ({death_share:.1f}%)"],
                    supporting_metrics={"pp_share": pp_share, "mid_share": mid_share, "death_share": death_share},
                )
            )
    else:  # Test_FC
        nb = ph_map.get("new_ball")
        mid = ph_map.get("middle_overs")
        late = ph_map.get("late_innings")
        nb_share = float(nb.ball_share_pct or 0.0) if nb else 0.0
        mid_share = float(mid.ball_share_pct or 0.0) if mid else 0.0
        late_share = float(late.ball_share_pct or 0.0) if late else 0.0

        if nb_share >= 35.0 and b_sr <= 58.0 and wkts >= 5:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="new_ball_strike_bowler",
                    label="New-Ball Strike Bowler",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"New-ball share {nb_share:.1f}% >= 35% & strike rate {b_sr:.1f} <= 58"],
                    supporting_metrics={"new_ball_share_pct": nb_share, "bowling_strike_rate": b_sr, "bowling_average": b_avg},
                )
            )
        if mid_share >= 45.0 and econ <= 3.1:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="economy_focused_controller",
                    label="Economy-Focused Controller",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Middle-overs share {mid_share:.1f}% >= 45% & economy {econ:.2f} <= 3.10"],
                    supporting_metrics={"middle_overs_share_pct": mid_share, "economy": econ},
                )
            )
        if b_avg <= 28.0 and b_sr <= 55.0 and wkts >= 10:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="strike_bowler",
                    label="Strike Bowler",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Bowling avg {b_avg:.1f} <= 28 & strike rate {b_sr:.1f} <= 55"],
                    supporting_metrics={"bowling_average": b_avg, "bowling_strike_rate": b_sr, "wickets": wkts},
                )
            )
        if nb_share >= 20.0 and mid_share >= 20.0 and late_share >= 20.0 and inns >= 8:
            awards.append(
                PlayerArchetypeItem(
                    archetype_id="all_phase_bowler",
                    label="All-Phase Bowler",
                    role="bowling",
                    confidence=conf,
                    rules_triggered=[f"Workload >= 20% across new_ball ({nb_share:.1f}%), middle_overs ({mid_share:.1f}%), late_innings ({late_share:.1f}%)"],
                    supporting_metrics={"new_ball_share": nb_share, "middle_overs_share": mid_share, "late_innings_share": late_share},
                )
            )

    return awards, None


def build_player_archetypes_profile(
    player_id: str,
    p_row: Optional[pd.Series] = None,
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
    use_cache: bool = True,
) -> tuple[PlayerArchetypesProfile, int, bool]:
    """Classify batting & bowling archetypes using transparent format-aware statistical rules."""
    bat_prof, s1, c1 = build_batting_dna_profile(
        player_id=player_id,
        p_row=p_row,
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
    bowl_prof, s2, c2 = build_bowling_dna_profile(
        player_id=player_id,
        p_row=p_row,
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

    bat_awards, bat_skip = _evaluate_batting_archetypes(bat_prof)
    bowl_awards, bowl_skip = _evaluate_bowling_archetypes(bowl_prof)
    combined_awards = bat_awards + bowl_awards

    formats_included = sorted(set(bat_prof.formats_included) | set(bowl_prof.formats_included))
    if combined_awards:
        status: DataStatus = "available"
        reason = None
    elif bat_skip and bowl_skip and bat_prof.data_status == "insufficient_data" and bowl_prof.data_status == "insufficient_data":
        status = "insufficient_data"
        reason = "Insufficient batting and bowling sample sizes for archetype classification."
    else:
        status = "low_sample" if (bat_skip and bowl_skip) else "available"
        reason = (
            "No specialized archetype criteria strongly exceeded format thresholds; avoiding forced labeling."
            if not (bat_skip and bowl_skip)
            else f"{bat_skip} {bowl_skip}"
        )

    eff_fg = (
        bat_prof.format_group
        if bat_prof.data_status != "insufficient_data"
        else bowl_prof.format_group
    )
    profile = PlayerArchetypesProfile(
        player_id=player_id,
        name=bat_prof.name,
        unique_name=bat_prof.unique_name,
        scope=bat_prof.scope,
        canonical_format=bat_prof.canonical_format or bowl_prof.canonical_format,
        format_group=eff_fg,
        formats_included=formats_included,
        gender=bat_prof.gender or bowl_prof.gender,
        data_status=status,
        status_reason=reason,
        archetypes=combined_awards,
    )
    return profile, s1 + s2, (c1 and c2)


# ---------------------------------------------------------------------------
# 6. PLAYER SIMILARITY (Z-Score Normalized Cohort Comparison)
# ---------------------------------------------------------------------------


class SimilarityFeatureContribution(BaseModel):
    """Breakdown of how an individual normalized metric aligns between two players."""

    metric: str
    target_value: Optional[float] = None
    peer_value: Optional[float] = None
    z_diff: float
    alignment: Literal["very_close", "close", "moderate", "divergent"]


class SimilarPlayerItem(BaseModel):
    """Comparable peer player inside the same format, gender, and role cohort."""

    player_id: str
    name: str
    unique_name: str
    similarity_score: float
    supporting_stats: dict[str, Any]
    top_matching_metrics: list[SimilarityFeatureContribution]
    metric_contributions: list[SimilarityFeatureContribution]


class PlayerSimilarityProfile(BaseModel):
    """Statistical peer similarity results within a compatible format/gender/role cohort."""

    player_id: str
    name: str
    unique_name: str
    role: Literal["batting", "bowling"]
    scope: str
    canonical_format: Optional[str] = None
    format_group: str
    formats_included: list[str]
    gender: Optional[str] = None
    cohort_size: int
    data_status: DataStatus
    status_reason: Optional[str] = None
    disclaimer: str = SIMILARITY_DISCLAIMER
    features_used: list[str]
    similar_players: list[SimilarPlayerItem]


def _get_or_build_peer_cohort_df(
    role: Literal["batting", "bowling"],
    use_uni: bool,
    prov_scope: str,
    eff_fmt: Optional[str],
    eff_fg: str,
    eff_gender: Optional[str],
    competition: Optional[str],
    competition_tier: Optional[str],
    team_type: Optional[str],
    include_domestic: Optional[bool],
    season: Optional[str],
    include_super_over: bool,
    use_cache: bool,
) -> pd.DataFrame:
    tables = UNIVERSAL_TABLES if use_uni else PROCESSED_TABLES
    cache_key = (
        role,
        str(tables["deliveries"]),
        prov_scope,
        eff_fmt,
        eff_fg,
        eff_gender,
        competition,
        competition_tier,
        team_type,
        include_domestic,
        season,
        include_super_over,
    )
    if use_cache:
        with _ARCH_LOCK:
            cached = _PEER_COHORT_CACHE.get(cache_key)
            if cached is not None:
                _PEER_COHORT_CACHE.move_to_end(cache_key)
                return cached

    cols = BATTING_COLUMNS if role == "batting" else BOWLING_COLUMNS
    cohort_scope = "universal" if use_uni else "ipl"
    df = load_deliveries(
        columns=cols,
        season=season,
        include_super_over=include_super_over,
        scope=cohort_scope,
        canonical_format=eff_fmt if use_uni else None,
        format_group=(eff_fg if (use_uni and eff_fmt is None) else None),
        gender=eff_gender if use_uni else None,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    if df.empty:
        return pd.DataFrame()

    phase_names = (
        ["new_ball", "middle_overs", "late_innings"]
        if eff_fg == "Test_FC"
        else ["powerplay", "middle", "death"]
    )

    if role == "batting":
        car = _aggregate_batting(df, group_by_phase=False, universal=use_uni, threshold_group=eff_fg)
        car = car[~car["is_low_sample"]].copy()
        if car.empty:
            return pd.DataFrame()
        ph = _aggregate_batting(df, group_by_phase=True, universal=use_uni, threshold_group=eff_fg)
        piv = (
            ph[ph["phase"].isin(phase_names)]
            .pivot_table(index="player_id", columns="phase", values="balls_faced", aggfunc="sum", fill_value=0)
        )
        for pn in phase_names:
            col_name = f"{pn}_share_pct"
            car[col_name] = np.where(
                car["balls_faced"] > 0,
                (car["player_id"].map(piv[pn]).fillna(0.0) if pn in piv.columns else 0.0) / car["balls_faced"] * 100.0,
                0.0,
            ).round(2)
        result = car
    else:
        default_bpo = 5 if eff_fmt == "Hundred" else 6
        car = _aggregate_bowling(
            df, group_by_phase=False, universal=use_uni, threshold_group=eff_fg, balls_per_over=default_bpo
        )
        car = car[~car["is_low_sample"]].copy()
        if car.empty:
            return pd.DataFrame()
        ph = _aggregate_bowling(
            df, group_by_phase=True, universal=use_uni, threshold_group=eff_fg, balls_per_over=default_bpo
        )
        piv = (
            ph[ph["phase"].isin(phase_names)]
            .pivot_table(index="player_id", columns="phase", values="legal_balls", aggfunc="sum", fill_value=0)
        )
        for pn in phase_names:
            col_name = f"{pn}_share_pct"
            car[col_name] = np.where(
                car["legal_balls"] > 0,
                (car["player_id"].map(piv[pn]).fillna(0.0) if pn in piv.columns else 0.0) / car["legal_balls"] * 100.0,
                0.0,
            ).round(2)
        result = car

    if use_cache:
        with _ARCH_LOCK:
            _PEER_COHORT_CACHE[cache_key] = result
            _PEER_COHORT_CACHE.move_to_end(cache_key)
            while len(_PEER_COHORT_CACHE) > _PEER_COHORT_CACHE_MAX_SIZE:
                _PEER_COHORT_CACHE.popitem(last=False)
    return result


def build_player_similarity_profile(
    player_id: str,
    role: Literal["batting", "bowling"] = "batting",
    limit: int = 10,
    p_row: Optional[pd.Series] = None,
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
    use_cache: bool = True,
) -> tuple[PlayerSimilarityProfile, int, bool]:
    """Find statistically similar players within the same format, gender, and role cohort."""
    ctx = load_player_dna_context(
        player_id=player_id,
        p_row=p_row,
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
    role_df = ctx.bat_df if role == "batting" else ctx.bowl_df
    eff_fmt, eff_fg, formats_included, eff_gender, _, _ = _resolve_cohort_or_raise(
        role_df, canonical_format, format_group, gender
    )

    player_name = str(ctx.players_lookup.iloc[0]["name"]) if not ctx.players_lookup.empty else player_id
    player_uniq = str(ctx.players_lookup.iloc[0]["unique_name"]) if not ctx.players_lookup.empty else player_id

    phase_share_cols = (
        ["new_ball_share_pct", "middle_overs_share_pct", "late_innings_share_pct"]
        if eff_fg == "Test_FC"
        else ["powerplay_share_pct", "middle_share_pct", "death_share_pct"]
    )
    feature_cols = (
        ["average", "strike_rate", "boundary_ball_pct", "dot_pct"] + phase_share_cols
        if role == "batting"
        else ["economy", "bowling_average", "bowling_strike_rate", "dot_pct"] + phase_share_cols
    )

    if role_df.empty:
        return (
            PlayerSimilarityProfile(
                player_id=player_id,
                name=player_name,
                unique_name=player_uniq,
                role=role,
                scope=ctx.prov_scope,
                canonical_format=eff_fmt,
                format_group=eff_fg,
                formats_included=formats_included,
                gender=eff_gender,
                cohort_size=0,
                data_status="insufficient_data",
                status_reason=f"Player has 0 {role} deliveries in this cohort.",
                features_used=feature_cols,
                similar_players=[],
            ),
            ctx.scans_executed,
            ctx.cache_hit,
        )

    cohort_df = _get_or_build_peer_cohort_df(
        role=role,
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

    if cohort_df.empty or player_id not in set(cohort_df["player_id"]):
        thresholds = get_format_thresholds(eff_fg)
        req_txt = (
            f">={thresholds['batting_innings']} innings and >={thresholds['batting_balls']} balls faced"
            if role == "batting"
            else f">={thresholds['bowling_innings']} innings and >={thresholds['bowling_legal_balls']} legal balls"
        )
        return (
            PlayerSimilarityProfile(
                player_id=player_id,
                name=player_name,
                unique_name=player_uniq,
                role=role,
                scope=ctx.prov_scope,
                canonical_format=eff_fmt,
                format_group=eff_fg,
                formats_included=formats_included,
                gender=eff_gender,
                cohort_size=len(cohort_df),
                data_status="insufficient_data",
                status_reason=f"Target player does not meet qualified peer threshold ({req_txt}) in this cohort.",
                features_used=feature_cols,
                similar_players=[],
            ),
            ctx.scans_executed,
            ctx.cache_hit,
        )

    if len(cohort_df) < 2:
        return (
            PlayerSimilarityProfile(
                player_id=player_id,
                name=player_name,
                unique_name=player_uniq,
                role=role,
                scope=ctx.prov_scope,
                canonical_format=eff_fmt,
                format_group=eff_fg,
                formats_included=formats_included,
                gender=eff_gender,
                cohort_size=len(cohort_df),
                data_status="insufficient_data",
                status_reason="Fewer than 2 qualified players exist in this cohort for comparison.",
                features_used=feature_cols,
                similar_players=[],
            ),
            ctx.scans_executed,
            ctx.cache_hit,
        )

    # Z-score standardization across qualified cohort
    feat_mat = cohort_df[feature_cols].astype("float64").copy()
    medians = feat_mat.median().fillna(0.0)
    feat_mat = feat_mat.fillna(medians)
    means = feat_mat.mean()
    stds = feat_mat.std(ddof=0).replace(0.0, 1.0).fillna(1.0)
    z_mat = (feat_mat - means) / stds

    target_idx = cohort_df.index[cohort_df["player_id"] == player_id][0]
    t_row = cohort_df.loc[target_idx]
    z_t = z_mat.loc[target_idx].to_numpy(dtype="float64")
    t_norm = float(np.linalg.norm(z_t))

    scored_rows: list[tuple[float, int, pd.Series, np.ndarray]] = []
    d_dim = float(len(feature_cols))
    for idx, p_cand in cohort_df.iterrows():
        if str(p_cand["player_id"]) == player_id:
            continue
        z_p = z_mat.loc[idx].to_numpy(dtype="float64")
        p_norm = float(np.linalg.norm(z_p))
        if t_norm > 0 and p_norm > 0:
            cos_sim = float(np.dot(z_t, z_p) / (t_norm * p_norm))
        else:
            cos_sim = 1.0 if (t_norm == 0 and p_norm == 0) else 0.0
        euclid = float(np.linalg.norm(z_t - z_p))
        dist_sim = math.exp(-euclid / (2.0 * math.sqrt(d_dim)))
        cos_01 = (cos_sim + 1.0) / 2.0
        score = round(min(99.9, max(0.0, (0.55 * dist_sim + 0.45 * cos_01) * 100.0)), 1)
        scored_rows.append((score, int(idx), p_cand, np.abs(z_t - z_p)))

    scored_rows.sort(key=lambda item: (-item[0], str(item[2]["player_id"])))
    top_peers: list[SimilarPlayerItem] = []

    for score, _, p_cand, diffs in scored_rows[:limit]:
        contribs: list[SimilarityFeatureContribution] = []
        for col, d_val in zip(feature_cols, diffs):
            zd = round(float(d_val), 2)
            align: Literal["very_close", "close", "moderate", "divergent"] = (
                "very_close" if zd <= 0.35 else ("close" if zd <= 0.75 else ("moderate" if zd <= 1.25 else "divergent"))
            )
            tv = None if pd.isna(t_row[col]) else round(float(t_row[col]), 2)
            pv = None if pd.isna(p_cand[col]) else round(float(p_cand[col]), 2)
            contribs.append(
                SimilarityFeatureContribution(
                    metric=col,
                    target_value=tv,
                    peer_value=pv,
                    z_diff=zd,
                    alignment=align,
                )
            )
        contribs_sorted = sorted(contribs, key=lambda c: c.z_diff)

        if role == "batting":
            supp = {
                "innings_batted": int(p_cand["innings_batted"]),
                "runs": int(p_cand["runs"]),
                "balls_faced": int(p_cand["balls_faced"]),
                "average": None if pd.isna(p_cand["average"]) else float(p_cand["average"]),
                "strike_rate": None if pd.isna(p_cand["strike_rate"]) else float(p_cand["strike_rate"]),
                "boundary_pct": None if pd.isna(p_cand["boundary_ball_pct"]) else float(p_cand["boundary_ball_pct"]),
            }
        else:
            supp = {
                "innings_bowled": int(p_cand["innings_bowled"]),
                "overs": str(p_cand["overs"]),
                "wickets": int(p_cand["wickets"]),
                "economy": None if pd.isna(p_cand["economy"]) else float(p_cand["economy"]),
                "bowling_average": None if pd.isna(p_cand["bowling_average"]) else float(p_cand["bowling_average"]),
                "bowling_strike_rate": None if pd.isna(p_cand["bowling_strike_rate"]) else float(p_cand["bowling_strike_rate"]),
            }

        top_peers.append(
            SimilarPlayerItem(
                player_id=str(p_cand["player_id"]),
                name=str(p_cand["name"]) if pd.notna(p_cand["name"]) else str(p_cand["player_id"]),
                unique_name=str(p_cand["unique_name"]) if pd.notna(p_cand["unique_name"]) else str(p_cand["player_id"]),
                similarity_score=score,
                supporting_stats=supp,
                top_matching_metrics=contribs_sorted[:3],
                metric_contributions=contribs_sorted,
            )
        )

    return (
        PlayerSimilarityProfile(
            player_id=player_id,
            name=player_name,
            unique_name=player_uniq,
            role=role,
            scope=ctx.prov_scope,
            canonical_format=eff_fmt,
            format_group=eff_fg,
            formats_included=formats_included,
            gender=eff_gender,
            cohort_size=len(cohort_df),
            data_status="available",
            features_used=feature_cols,
            similar_players=top_peers,
        ),
        ctx.scans_executed,
        ctx.cache_hit,
    )
