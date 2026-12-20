"""Format-aware Decision Explainer synthesizing Modules 2–5 analytics and H.2 model attributions."""

from pathlib import Path
from typing import Any, Optional

import pandas as pd
from pydantic import BaseModel, Field

from src.analytics.dna_profiles import build_batting_dna_profile, build_bowling_dna_profile
from src.analytics.exploitation import (
    build_team_exploitation_profile,
    build_team_venue_exploitation,
)
from src.analytics.exploitation_rules import (
    _default_unsupported_gaps,
    build_tactical_matchup_brief,
    build_team_recommendations,
)
from src.analytics.matchups import compute_team_head_to_head
from src.analytics.matchup_finder import UNSUPPORTED_MATCHUP_NOTICES
from src.analytics.matchup_rules import build_duel_intelligence
from src.analytics.teams import compute_team_phase_stats, compute_team_records
from src.analytics.venues import compute_venue_phase_stats, compute_venue_stats
from src.api.filters import FORMAT_TO_GROUP, resolve_scope_and_validate
from src.api.schemas import AppHTTPException, ProvenanceInfo, load_provenance
from src.config.paths import PROCESSED_TABLES, UNIVERSAL_TABLES
from src.services import sqlite_store

CORRELATION_LIMITATION = (
    "Historical statistics show observed patterns and correlation only; they do not prove causation "
    "or guarantee future match outcomes."
)
MISSING_CONTEXT_LIMITATION = (
    "Cricsheet records do not include bowling style (pace/spin), batter handedness, pitch conditions, "
    "weather/dew, field placements, or ball-tracking speed/trajectory."
)


class DecisionExplanation(BaseModel):
    """Structured explanation synthesizing observed stats, confidence gates, limitations, and provenance."""

    topic: str
    question_or_decision: str
    summary: str
    bullet_points: list[str]
    statistical_evidence: dict[str, Any]
    limitations: list[str]
    is_low_sample: bool
    confidence: Optional[dict[str, Any]] = None
    unsupported_gaps: list[dict[str, Any]] = Field(default_factory=list)
    provenance: ProvenanceInfo


def _opt_float(val: Any) -> Optional[float]:
    return None if val is None or pd.isna(val) else round(float(val), 2)


def _check_player(player_id: str, universal: bool = False) -> str:
    table_path = UNIVERSAL_TABLES["players"] if universal else PROCESSED_TABLES["players"]
    df = pd.read_parquet(
        table_path,
        columns=["player_id", "name"],
        filters=[("player_id", "==", player_id)],
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="PLAYER_NOT_FOUND",
            message=f"Player '{player_id}' was not found.",
        )
    return str(df.iloc[0]["name"])


def _check_team(team_id: str, scope: Optional[str], use_uni: bool) -> tuple[str, bool]:
    if use_uni:
        df = pd.read_parquet(
            UNIVERSAL_TABLES["teams"],
            columns=["team_id", "canonical_team_name"],
            filters=[("team_id", "==", team_id)],
        )
        if not df.empty:
            return str(df.iloc[0]["canonical_team_name"]), True
        raise AppHTTPException(
            status_code=404,
            code="TEAM_NOT_FOUND",
            message=f"Team '{team_id}' was not found.",
        )

    df = pd.read_parquet(
        PROCESSED_TABLES["teams"],
        columns=["team_id", "canonical_team_name"],
        filters=[("team_id", "==", team_id)],
    )
    if not df.empty:
        return str(df.iloc[0]["canonical_team_name"]), False

    if scope is None and UNIVERSAL_TABLES["teams"].is_file():
        uni_df = pd.read_parquet(
            UNIVERSAL_TABLES["teams"],
            columns=["team_id", "canonical_team_name"],
            filters=[("team_id", "==", team_id)],
        )
        if not uni_df.empty:
            return str(uni_df.iloc[0]["canonical_team_name"]), True

    raise AppHTTPException(
        status_code=404,
        code="TEAM_NOT_FOUND",
        message=f"Team '{team_id}' was not found.",
    )


def _check_venue(venue_id: str, universal: bool = False) -> str:
    table_path = UNIVERSAL_TABLES["venues"] if universal else PROCESSED_TABLES["venues"]
    df = pd.read_parquet(
        table_path,
        columns=["venue_id", "canonical_venue_name"],
        filters=[("venue_id", "==", venue_id)],
    )
    if df.empty:
        raise AppHTTPException(
            status_code=404,
            code="VENUE_NOT_FOUND",
            message=f"Venue '{venue_id}' was not found.",
        )
    return str(df.iloc[0]["canonical_venue_name"])


def _scope_label(
    prov_scope: str,
    canonical_format: Optional[str],
    gender: Optional[str],
    competition: Optional[str],
) -> str:
    if prov_scope == "ipl" and not any((canonical_format, gender, competition)):
        return "IPL"
    parts = [p for p in (gender, canonical_format, competition) if p]
    return " ".join(parts) if parts else "multi-format cricket"


def _batting_tempo_label(sr: Optional[float], fmt_group: Optional[str]) -> str:
    if sr is None:
        return "unmeasured scoring tempo"
    if fmt_group == "Test_FC":
        if sr >= 60.0:
            return "proactive Test scoring tempo"
        if sr >= 40.0:
            return "measured red-ball tempo"
        return "patient occupation-of-crease tempo"
    if fmt_group == "ODI_LA":
        if sr >= 95.0:
            return "attacking ODI scoring tempo"
        if sr >= 75.0:
            return "balanced ODI scoring tempo"
        return "anchor ODI scoring tempo"
    if sr >= 138.0:
        return "high scoring tempo"
    if sr >= 115.0:
        return "balanced scoring tempo"
    return "conservative scoring tempo"


def _bowling_econ_label(econ: Optional[float], fmt_group: Optional[str]) -> str:
    if econ is None:
        return "unmeasured economy"
    if fmt_group == "Test_FC":
        if econ <= 3.0:
            return "tight red-ball containment"
        if econ <= 3.8:
            return "moderate Test economy"
        return "higher run concession rate"
    if fmt_group == "ODI_LA":
        if econ <= 5.0:
            return "economical ODI containment"
        if econ <= 6.0:
            return "moderate ODI economy"
        return "higher ODI concession rate"
    if econ <= 7.2:
        return "economical run containment"
    if econ <= 8.5:
        return "moderate economy"
    return "higher run concession rate"


def explain_player(
    player_id: str,
    role: str = "auto",
    season: Optional[str] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str] = None,
    include_super_over: bool = False,
    question: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
) -> DecisionExplanation:
    """Explain a player's batting/bowling performance using format-aware Phase 3 stats."""
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
    )
    player_name = _check_player(player_id, universal=use_uni)
    if venue_id is not None:
        _check_venue(venue_id, universal=use_uni)

    filter_kwargs = dict(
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

    eff_group = format_group or (FORMAT_TO_GROUP.get(canonical_format) if canonical_format else None)
    label = _scope_label(prov_scope, canonical_format, gender, competition)

    bullets: list[str] = []
    evidence: dict[str, Any] = {
        "player_id": player_id,
        "player_name": player_name,
        "scope": prov_scope,
        "filters": {
            "canonical_format": canonical_format,
            "format_group": format_group,
            "gender": gender,
            "competition": competition,
            "competition_tier": competition_tier,
            "season": season,
            "venue_id": venue_id,
            "phase": phase,
            "include_super_over": include_super_over,
        },
    }
    limitations: list[str] = [CORRELATION_LIMITATION, MISSING_CONTEXT_LIMITATION]
    low_sample_flags: list[bool] = []
    unsupported_gaps = [
        {"metric_key": u.metric_key, "title": u.label, "status": "unsupported", "reason": u.reason}
        for u in UNSUPPORTED_MATCHUP_NOTICES
    ]

    # Single-scan cached Module 2 Cricket DNA profiles (sharing PlayerDNAContext across roles)
    bat_dna = None
    bowl_dna = None
    if role in ("auto", "batting"):
        try:
            bat_dna, _, _ = build_batting_dna_profile(player_id, **filter_kwargs)
        except AppHTTPException as exc:
            if exc.code == "COHORT_ISOLATION_VIOLATION":
                raise
    if role in ("auto", "bowling"):
        try:
            bowl_dna, _, _ = build_bowling_dna_profile(player_id, **filter_kwargs)
        except AppHTTPException as exc:
            if exc.code == "COHORT_ISOLATION_VIOLATION":
                raise

    if bat_dna is not None:
        eff_group = eff_group or bat_dna.format_group
        sp = bat_dna.scoring_profile
        cp = bat_dna.consistency_profile
        phase_row = (
            next((ph for ph in bat_dna.scoring_progression.phases if ph.phase == phase), None)
            if phase is not None
            else None
        )
        bf = int(phase_row.balls_faced if phase_row is not None else (sp.balls_faced.value or 0))
        runs = int(phase_row.runs if phase_row is not None else (sp.total_runs.value or 0))
        sr = _opt_float(phase_row.strike_rate if phase_row is not None else sp.strike_rate.value)
        avg = _opt_float(sp.batting_average.value) if phase_row is None else None
        dot_pct = _opt_float(phase_row.dot_pct if phase_row is not None else sp.dot_ball_pct.value)
        bnd_pct = _opt_float(phase_row.boundary_pct if phase_row is not None else sp.boundary_pct.value)
        if phase_row is not None:
            b_low = bf < 30
        else:
            b_low = bat_dna.data_status != "available" or bf < 30

        if bf > 0:
            low_sample_flags.append(b_low)
            evidence["batting"] = {
                "innings_batted": int(sp.innings_batted.value or 0),
                "runs": runs,
                "balls_faced": bf,
                "balls_per_over": bat_dna.balls_per_over,
                "highest_score": int(sp.highest_score.value) if sp.highest_score.value is not None else None,
                "fifties": int(cp.fifties_50_to_99_count),
                "hundreds": int(cp.hundred_plus_count),
                "average": avg,
                "strike_rate": sr,
                "boundary_ball_pct": bnd_pct,
                "dot_pct": dot_pct,
                "boundary_runs_pct": _opt_float(sp.boundary_runs_pct.value),
                "strike_rotation_pct": _opt_float(sp.strike_rotation_pct.value),
                "data_status": bat_dna.data_status,
                "is_low_sample": b_low,
            }
            sr_label = _batting_tempo_label(sr, eff_group)
            bullets.append(
                f"Batting: {player_name} scored {runs} runs off {bf} balls "
                f"(SR {sr if sr is not None else 'N/A'}, Avg {avg if avg is not None else 'N/A'}), "
                f"reflecting a {sr_label} with {bnd_pct}% boundary balls, {dot_pct}% dot balls, "
                f"and {_opt_float(sp.boundary_runs_pct.value)}% runs from boundaries."
            )
            if phase is None and bat_dna.scoring_progression.phases:
                best_ph = max(bat_dna.scoring_progression.phases, key=lambda x: x.runs)
                bullets.append(
                    f"Primary batting volume phase: '{best_ph.phase}' with {best_ph.runs} runs "
                    f"(SR {_opt_float(best_ph.strike_rate)} across {best_ph.balls_faced} balls)."
                )
            if b_low and bat_dna.sample_warning:
                limitations.append(f"Batting sample caution: {bat_dna.sample_warning}.")

    if bowl_dna is not None:
        eff_group = eff_group or bowl_dna.format_group
        bp = bowl_dna.bowling_profile
        bcp = bowl_dna.consistency_profile
        phase_row_b = (
            next((ph for ph in bowl_dna.phase_analysis if ph.phase == phase), None)
            if phase is not None
            else None
        )
        lb = int(phase_row_b.legal_balls if phase_row_b is not None else (bp.legal_balls.value or 0))
        wkts = int(phase_row_b.wickets if phase_row_b is not None else (bp.wickets.value or 0))
        econ = _opt_float(phase_row_b.economy if phase_row_b is not None else bp.economy_rate.value)
        dot_pct_b = _opt_float(phase_row_b.dot_pct if phase_row_b is not None else bp.dot_ball_pct.value)
        overs_str = str(phase_row_b.overs if phase_row_b is not None else (bp.overs.value or "0.0"))
        bw_low = (lb < 24) if phase_row_b is not None else (bowl_dna.data_status != "available" or lb < 24)

        if lb > 0:
            low_sample_flags.append(bw_low)
            evidence["bowling"] = {
                "innings_bowled": int(bcp.innings_bowled),
                "overs": overs_str,
                "balls_per_over": bowl_dna.balls_per_over,
                "legal_balls": lb,
                "runs_conceded": int(phase_row_b.runs_conceded if phase_row_b is not None else (bp.runs_conceded.value or 0)),
                "wickets": wkts,
                "maidens": int(bcp.maiden_overs_count),
                "five_wicket_hauls": int(bcp.five_plus_wickets_count),
                "economy": econ,
                "bowling_strike_rate": _opt_float(bp.bowling_strike_rate.value),
                "dot_pct": dot_pct_b,
                "boundary_conceded_pct": _opt_float(bp.boundary_conceded_pct.value),
                "data_status": bowl_dna.data_status,
                "is_low_sample": bw_low,
            }
            econ_label = _bowling_econ_label(econ, eff_group)
            bullets.append(
                f"Bowling: {player_name} took {wkts} wickets in {overs_str} overs ({bowl_dna.balls_per_over}b/ov, "
                f"economy {econ if econ is not None else 'N/A'}, dot balls {dot_pct_b}%), showing {econ_label}."
            )
            if phase is None and bowl_dna.phase_analysis:
                best_bph = max(bowl_dna.phase_analysis, key=lambda x: x.wickets)
                bullets.append(
                    f"Primary bowling phase: '{best_bph.phase}' with {best_bph.wickets} wickets "
                    f"(economy {_opt_float(best_bph.economy)} across {best_bph.overs} overs)."
                )
            if bw_low and bowl_dna.sample_warning:
                limitations.append(f"Bowling sample caution: {bowl_dna.sample_warning}.")

    if not bullets:
        low_sample = True
        summary = f"No {label} {role} records were found for {player_name} under the requested filters."
        limitations.append("Zero matching deliveries exist for this player and filter combination.")
    else:
        low_sample = any(low_sample_flags)
        caution_note = " Note: sample size is small." if low_sample else ""
        summary = f"Observed {label} Cricket DNA profile for {player_name}: " + " ".join(bullets[:2]) + caution_note

    return DecisionExplanation(
        topic="player",
        question_or_decision=question or f"Analyse {label} {role} performance for {player_name}",
        summary=summary,
        bullet_points=bullets,
        statistical_evidence=evidence,
        limitations=limitations,
        is_low_sample=low_sample,
        unsupported_gaps=unsupported_gaps,
        provenance=load_provenance(prov_scope),
    )


def explain_matchup(
    batter_id: str,
    bowler_id: str,
    season: Optional[str] = None,
    venue_id: Optional[str] = None,
    phase: Optional[str] = None,
    include_super_over: bool = False,
    question: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
) -> DecisionExplanation:
    """Explain a batter-vs-bowler matchup synthesizing Module 4 single-scan evidence & shrinkage."""
    if batter_id == bowler_id:
        raise AppHTTPException(
            status_code=400,
            code="INVALID_MATCHUP_PLAYERS",
            message="batter_id and bowler_id must be different player IDs.",
        )
    use_uni, prov_scope = resolve_scope_and_validate(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
        phase=phase,
    )
    batter_name = _check_player(batter_id, universal=use_uni)
    bowler_name = _check_player(bowler_id, universal=use_uni)
    if venue_id is not None:
        _check_venue(venue_id, universal=use_uni)

    intel = build_duel_intelligence(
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
        include_super_over=include_super_over,
    )
    label = _scope_label(prov_scope, canonical_format or intel.canonical_format, gender or intel.gender, competition)
    limitations = [CORRELATION_LIMITATION, MISSING_CONTEXT_LIMITATION]
    unsupported_gaps = [
        {"metric_key": g.metric_key, "title": g.title, "status": g.status, "reason": g.reason}
        for g in intel.unsupported_gaps
    ]

    s = intel.summary
    bf = int(s.balls_faced)
    if bf == 0:
        return DecisionExplanation(
            topic="matchup",
            question_or_decision=question or f"Compare {label} matchup {batter_name} vs {bowler_name}",
            summary=(
                f"No recorded {label} deliveries exist between {batter_name} and {bowler_name} "
                "for the selected filters."
            ),
            bullet_points=["Zero head-to-head balls recorded under these filters."],
            statistical_evidence={
                "batter_id": batter_id,
                "batter_name": batter_name,
                "bowler_id": bowler_id,
                "bowler_name": bowler_name,
                "scope": intel.scope,
                "balls_faced": 0,
            },
            limitations=limitations + ["Zero head-to-head sample available."],
            is_low_sample=True,
            confidence={
                "score": intel.verdict.confidence_score,
                "strength": intel.verdict.evidence_strength,
                "status": intel.verdict.status,
            },
            unsupported_gaps=unsupported_gaps,
            provenance=load_provenance(prov_scope),
        )

    runs = int(s.batter_runs)
    dism = int(s.bowler_credited_wickets)
    sr = _opt_float(s.strike_rate)
    dot_pct = _opt_float(s.dot_ball_pct_batting)
    bnd_pct = _opt_float(s.boundary_pct)
    dism_rate = _opt_float(s.dismissal_rate_pct)
    is_low = bool(s.is_low_sample)

    bullets = [
        f"Observed sample ({label}): {bf} balls ({s.overs} overs @ {intel.balls_per_over or 6}b/ov) across "
        f"{s.innings_faced} innings ({runs} runs scored, {dism} bowler-credited wickets, {s.non_bowler_team_outs} team outs).",
        f"Scoring vs control: Observed SR {sr if sr is not None else 'N/A'}, economy {_opt_float(s.economy_rate)}, "
        f"boundary rate {bnd_pct}%, dot-ball rate {dot_pct}%, dismissal rate {dism_rate}%.",
    ]
    shr = intel.shrinkage_estimate
    if shr.shrunk_sr is not None:
        bullets.append(
            f"Prior-adjusted estimate (is_estimate=True, k={shr.k_balls}b): shrunk SR {shr.shrunk_sr:.1f} "
            f"vs cohort prior {shr.prior_sr:.1f} (separate from observed {sr})."
        )
    else:
        bullets.append(f"Shrinkage policy: {shr.validation_note}")

    if is_low and s.sample_warning:
        limitations.append(f"Matchup sample caution: {s.sample_warning}.")

    summary = (
        f"In {bf} {label} balls faced, {batter_name} scored {runs} runs against {bowler_name} "
        f"(SR {sr if sr is not None else 'N/A'}) with {dism} bowler-credited dismissal(s)."
        + (" Caution: sample size is small." if is_low else "")
    )
    return DecisionExplanation(
        topic="matchup",
        question_or_decision=question or f"Evaluate {batter_name} vs {bowler_name} matchup",
        summary=summary,
        bullet_points=bullets,
        statistical_evidence={
            "batter_id": batter_id,
            "batter_name": batter_name,
            "bowler_id": bowler_id,
            "bowler_name": bowler_name,
            "scope": intel.scope,
            "canonical_format": intel.canonical_format,
            "format_group": intel.format_group,
            "gender": intel.gender,
            "balls_per_over": intel.balls_per_over,
            "innings_faced": int(s.innings_faced),
            "balls_faced": bf,
            "overs": s.overs,
            "runs_scored": runs,
            "dismissals": dism,
            "non_bowler_team_outs": int(s.non_bowler_team_outs),
            "strike_rate": sr,
            "economy_rate": _opt_float(s.economy_rate),
            "average": _opt_float(s.batting_average),
            "dismissal_rate_pct": dism_rate,
            "boundary_ball_pct": bnd_pct,
            "dot_pct": dot_pct,
            "shrunk_sr_estimate": shr.shrunk_sr,
            "shrinkage_policy_status": shr.shrinkage_policy_status,
            "phase_splits": [
                {"phase": p.phase, "balls": p.balls_faced, "sr": p.strike_rate, "wickets": p.bowler_wickets}
                for p in intel.phase_splits
            ],
            "dismissal_modes": [
                {"mode": dm.wicket_kind, "count": dm.count, "pct": dm.pct_of_dismissals}
                for dm in intel.dismissal_modes.modes
            ],
        },
        limitations=limitations,
        is_low_sample=is_low,
        confidence={
            "score": intel.verdict.confidence_score,
            "strength": intel.verdict.evidence_strength,
            "status": intel.verdict.status,
        },
        unsupported_gaps=unsupported_gaps,
        provenance=load_provenance(prov_scope),
    )


def explain_team(
    team_id: str,
    season: Optional[str] = None,
    question: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
) -> DecisionExplanation:
    """Explain a team's record (including Test draws) and phase-wise performance."""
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
    team_name, auto_uni = _check_team(team_id, scope=scope, use_uni=use_uni)
    eff_scope = "universal" if (use_uni or auto_uni) else scope
    eff_prov = "universal" if (use_uni or auto_uni) else prov_scope

    rec_df = compute_team_records(
        season=season,
        by_season=False,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    team_rec = rec_df[rec_df["team_id"] == team_id] if not rec_df.empty else pd.DataFrame()
    label = _scope_label(eff_prov, canonical_format, gender, competition)
    limitations = [CORRELATION_LIMITATION, "Squad composition changes across seasons are not modeled."]

    if team_rec.empty:
        return DecisionExplanation(
            topic="team",
            question_or_decision=question or f"Analyse {label} performance for {team_name}",
            summary=f"No {label} matches found for {team_name} in the selected filter.",
            bullet_points=["Zero matches played in the selected filter."],
            statistical_evidence={"team_id": team_id, "team_name": team_name, "season": season, "scope": eff_prov},
            limitations=limitations + ["Zero sample for selected filter."],
            is_low_sample=True,
            provenance=load_provenance(eff_prov),
        )

    r = team_rec.iloc[0]
    is_low = bool(r["is_low_sample"])
    if is_low and pd.notna(r["sample_warning"]):
        limitations.append(str(r["sample_warning"]))

    ph_df = compute_team_phase_stats(
        season=season,
        team_id=team_id,
        scope=eff_scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    draws_cnt = int(r["draws"]) if "draws" in r.index else 0
    phase_evidence = []
    bullets = [
        f"Match record ({label}): {int(r['matches_played'])} played — {int(r['wins'])} normal wins, "
        f"{int(r['losses'])} losses, {draws_cnt} draws, {int(r['ties'])} ties ({int(r['super_over_wins'])} Super Over wins), "
        f"{int(r['no_results'])} no-results.",
        f"Win percentage: normal win% is {_opt_float(r['normal_win_pct'])}% "
        f"(denominator: {int(r['decided_normal_matches'])} decided normal matches); "
        f"effective win% including Super Overs is {_opt_float(r['effective_win_pct'])}%.",
    ]
    display_phases = ("powerplay", "middle", "death", "new_ball", "middle_overs", "late_innings")
    for _, pr in ph_df.iterrows():
        if pr["phase"] in display_phases:
            phase_evidence.append({
                "phase": pr["phase"],
                "batting_run_rate": _opt_float(pr["batting_run_rate"]),
                "bowling_economy": _opt_float(pr["bowling_economy"]),
            })
            bullets.append(
                f"Phase '{pr['phase']}': batting run rate {_opt_float(pr['batting_run_rate'])} vs "
                f"bowling economy {_opt_float(pr['bowling_economy'])}."
            )

    summary = (
        f"{team_name} ({label}) holds a {_opt_float(r['normal_win_pct'])}% normal win rate across "
        f"{int(r['decided_normal_matches'])} decided normal matches"
        + (f" in season {season}." if season else " overall.")
    )

    # Enrich cleanly with cached Module 3 exploitation & recommendations when cohort is uniform
    top_recs: list[dict[str, Any]] = []
    chasing_split: Optional[dict[str, Any]] = None
    conf_meta: Optional[dict[str, Any]] = None
    unsupported_gaps = [
        {"metric_key": u.metric_key, "title": u.title, "status": "unsupported", "reason": u.reason}
        for u in _default_unsupported_gaps(canonical_format or "universal")
    ]
    try:
        t_prof = build_team_exploitation_profile(
            team_id,
            scope=eff_scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            season=season,
        )
        splits_map = {sp.split_key: sp for sp in t_prof.chasing_vs_setting.splits}
        bat_first_sp = splits_map.get("batting_first")
        chasing_sp = splits_map.get("chasing")
        chasing_split = {
            "chasing_win_pct": chasing_sp.win_pct if chasing_sp is not None else None,
            "setting_win_pct": bat_first_sp.win_pct if bat_first_sp is not None else None,
            "chasing_matches": chasing_sp.matches_count if chasing_sp is not None else 0,
            "setting_matches": bat_first_sp.matches_count if bat_first_sp is not None else 0,
            "chase_minus_set_win_pct": t_prof.chasing_vs_setting.chase_minus_set_win_pct,
        }
        rec_res = build_team_recommendations(
            team_id,
            scope=eff_scope,
            canonical_format=canonical_format,
            format_group=format_group,
            gender=gender,
            competition=competition,
            competition_tier=competition_tier,
            team_type=team_type,
            include_domestic=include_domestic,
            season=season,
        )
        for rec in rec_res.recommendations[:3]:
            top_recs.append({
                "title": rec.title,
                "category": rec.category,
                "confidence_score": rec.confidence_score,
                "evidence_strength": rec.evidence_strength,
                "sample_size": rec.sample_size,
            })
        if top_recs:
            conf_meta = {
                "score": top_recs[0]["confidence_score"],
                "strength": top_recs[0]["evidence_strength"],
                "status": "supported",
            }
            bullets.append(
                f"Module 3 exploitation edge: {top_recs[0]['title']} "
                f"(confidence {top_recs[0]['confidence_score']}/100, {top_recs[0]['evidence_strength']})."
            )
    except AppHTTPException:
        # Broad un-filtered universal requests safely skip cohort-specific Module 3 Z-scores
        pass

    return DecisionExplanation(
        topic="team",
        question_or_decision=question or f"Analyse {team_name} team and phase performance",
        summary=summary,
        bullet_points=bullets,
        statistical_evidence={
            "team_id": team_id,
            "team_name": team_name,
            "scope": eff_prov,
            "canonical_format": canonical_format,
            "season": season,
            "matches_played": int(r["matches_played"]),
            "wins": int(r["wins"]),
            "losses": int(r["losses"]),
            "draws": draws_cnt,
            "ties": int(r["ties"]),
            "super_over_wins": int(r["super_over_wins"]),
            "no_results": int(r["no_results"]),
            "normal_win_pct": _opt_float(r["normal_win_pct"]),
            "effective_win_pct": _opt_float(r["effective_win_pct"]),
            "phases": phase_evidence,
            "chasing_vs_setting": chasing_split,
            "top_recommendations": top_recs,
        },
        limitations=limitations,
        is_low_sample=is_low,
        confidence=conf_meta,
        unsupported_gaps=unsupported_gaps,
        provenance=load_provenance(eff_prov),
    )


def explain_venue(
    venue_id: str,
    season: Optional[str] = None,
    question: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str] = None,
    format_group: Optional[str] = None,
    gender: Optional[str] = None,
    competition: Optional[str] = None,
    competition_tier: Optional[str] = None,
    team_type: Optional[str] = None,
    include_domestic: Optional[bool] = None,
) -> DecisionExplanation:
    """Explain venue scoring and chasing/result trends across IPL or universal formats."""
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
    venue_name = _check_venue(venue_id, universal=use_uni)
    v_df = compute_venue_stats(
        season=season,
        venue_id=venue_id,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    label = _scope_label(prov_scope, canonical_format, gender, competition)
    limitations = [
        CORRELATION_LIMITATION,
        "Shortened innings (D/L, VJD, and non-D/L) and abandoned matches are excluded from normal-match averages.",
    ]

    if v_df.empty:
        return DecisionExplanation(
            topic="venue",
            question_or_decision=question or f"Analyse {label} venue trends at {venue_name}",
            summary=f"No {label} matches found at {venue_name} for the requested filter.",
            bullet_points=["Zero matches recorded under these filters."],
            statistical_evidence={"venue_id": venue_id, "venue_name": venue_name, "season": season, "scope": prov_scope},
            limitations=limitations + ["Zero match sample for selected filter."],
            is_low_sample=True,
            provenance=load_provenance(prov_scope),
        )

    r = v_df.iloc[0]
    is_low = bool(r["is_low_sample"])
    if is_low and pd.notna(r["sample_warning"]):
        limitations.append(str(r["sample_warning"]))

    vph = compute_venue_phase_stats(
        venue_id=venue_id,
        season=season,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    display_phases = ("powerplay", "middle", "death", "new_ball", "middle_overs", "late_innings")
    phase_rows = [
        {
            "phase": pr["phase"],
            "run_rate": _opt_float(pr["run_rate"]),
            "balls_per_wicket": _opt_float(pr["balls_per_wicket"]),
        }
        for _, pr in vph.iterrows()
        if pr["phase"] in display_phases
    ]

    drawn_cnt = int(r["drawn_matches"]) if "drawn_matches" in r.index else 0
    bullets = [
        f"Match breakdown ({label}): {int(r['total_matches'])} total matches — "
        f"{int(r['completed_normal_matches'])} completed normal matches, "
        f"{drawn_cnt} draws, {int(r['dl_matches'])} D/L, "
        f"{int(r['shortened_non_dl_matches'])} shortened (non-D/L), "
        f"{int(r['abandoned_no_result_matches'])} abandoned.",
        f"Normal scoring: Avg 1st innings {_opt_float(r['avg_1st_innings_score'])}, "
        f"Avg 2nd innings {_opt_float(r['avg_2nd_innings_score'])}.",
        f"Result bias (decided normal matches): Chasing/2nd-batting teams won {_opt_float(r['chase_win_pct'])}% "
        f"vs batting-first {_opt_float(r['bat_first_win_pct'])}%; "
        f"toss winners chose to field {_opt_float(r['toss_field_pct'])}% of the time.",
    ]
    for p in phase_rows:
        bullets.append(
            f"Venue phase '{p['phase']}': run rate {p['run_rate']}, balls per wicket {p['balls_per_wicket']}."
        )

    summary = (
        f"Across {int(r['completed_normal_matches'])} completed normal {label} matches at {venue_name}, "
        f"the average 1st-innings score is {_opt_float(r['avg_1st_innings_score'])} and 2nd-batting sides "
        f"won {_opt_float(r['chase_win_pct'])}% of decided games."
    )
    return DecisionExplanation(
        topic="venue",
        question_or_decision=question or f"Evaluate batting and chasing conditions at {venue_name}",
        summary=summary,
        bullet_points=bullets,
        statistical_evidence={
            "venue_id": venue_id,
            "venue_name": venue_name,
            "scope": prov_scope,
            "canonical_format": canonical_format,
            "total_matches": int(r["total_matches"]),
            "completed_normal_matches": int(r["completed_normal_matches"]),
            "drawn_matches": drawn_cnt,
            "avg_1st_innings_score": _opt_float(r["avg_1st_innings_score"]),
            "avg_2nd_innings_score": _opt_float(r["avg_2nd_innings_score"]),
            "bat_first_win_pct": _opt_float(r["bat_first_win_pct"]),
            "chase_win_pct": _opt_float(r["chase_win_pct"]),
            "toss_field_pct": _opt_float(r["toss_field_pct"]),
            "phases": phase_rows,
        },
        limitations=limitations,
        is_low_sample=is_low,
        unsupported_gaps=[
            {"metric_key": u.metric_key, "title": u.title, "status": "unsupported", "reason": u.reason}
            for u in _default_unsupported_gaps(canonical_format or "universal")
        ],
        provenance=load_provenance(prov_scope),
    )


def explain_strategy(
    plan_id: int,
    db_path: Path,
    question: Optional[str] = None,
) -> DecisionExplanation:
    """Explain a saved Tactical Strategy Lab plan alongside matching IPL or universal evidence."""
    plan = sqlite_store.get_tactical_plan(db_path, plan_id)
    if plan is None:
        raise AppHTTPException(
            status_code=404,
            code="PLAN_NOT_FOUND",
            message=f"Tactical plan '{plan_id}' was not found.",
        )

    match_format = str(plan.get("match_format") or "T20")
    team_id = plan.get("team_id")
    opp_id = plan.get("opponent_team_id")
    venue_id = plan.get("venue_id")
    season = plan.get("season")

    ipl_teams = set(pd.read_parquet(PROCESSED_TABLES["teams"], columns=["team_id"])["team_id"])
    uni_teams = (
        set(pd.read_parquet(UNIVERSAL_TABLES["teams"], columns=["team_id"])["team_id"])
        if UNIVERSAL_TABLES["teams"].is_file()
        else set()
    )
    ipl_venues = set(pd.read_parquet(PROCESSED_TABLES["venues"], columns=["venue_id"])["venue_id"])
    uni_venues = (
        set(pd.read_parquet(UNIVERSAL_TABLES["venues"], columns=["venue_id"])["venue_id"])
        if UNIVERSAL_TABLES["venues"].is_file()
        else set()
    )

    # Determine whether plan targets universal formats, non-IPL teams, or stadiums with no IPL matches (fixes H.1 bug)
    canonical_fmt = match_format if match_format in FORMAT_TO_GROUP else None
    is_non_ipl_team = any(tid and tid not in ipl_teams and tid in uni_teams for tid in (team_id, opp_id))
    is_non_ipl_venue = bool(venue_id and venue_id not in ipl_venues and venue_id in uni_venues)
    if (
        not is_non_ipl_venue
        and venue_id
        and venue_id in uni_venues
        and (canonical_fmt is None or canonical_fmt == "T20")
        and not is_non_ipl_team
    ):
        ipl_v_check = compute_venue_stats(season=season, venue_id=venue_id, scope=None, canonical_format=None)
        if ipl_v_check.empty:
            is_non_ipl_venue = True
    use_uni = (canonical_fmt is not None and canonical_fmt != "T20") or is_non_ipl_team or is_non_ipl_venue
    eff_scope = "universal" if use_uni else None
    prov_scope = "universal" if use_uni else "ipl"
    known_teams = uni_teams if use_uni else ipl_teams
    known_venues = uni_venues if use_uni else ipl_venues

    bullets: list[str] = [
        f"Plan '{plan['title']}' ({plan['plan_type']}, format '{match_format}', status '{plan['status']}') covers "
        f"{len(plan['plan_data'])} structured tactical section(s): {', '.join(sorted(plan['plan_data'].keys())) or 'none'}."
    ]
    evidence: dict[str, Any] = {
        "plan_id": plan["id"],
        "title": plan["title"],
        "plan_type": plan["plan_type"],
        "match_format": match_format,
        "status": plan["status"],
        "season": season,
        "scope": prov_scope,
    }
    limitations: list[str] = [
        CORRELATION_LIMITATION,
        "Saved tactical plans reflect user-authored inputs/assumptions and are not predictive simulations.",
    ]
    low_flags: list[bool] = []
    tactical_recs: list[dict[str, Any]] = []

    if team_id and opp_id and team_id != opp_id and team_id in known_teams and opp_id in known_teams:
        h2h = compute_team_head_to_head(
            team_id, opp_id, season=season, scope=eff_scope, canonical_format=canonical_fmt
        )
        evidence["head_to_head"] = h2h
        low_flags.append(bool(h2h["is_low_sample"]))
        bullets.append(
            f"Head-to-head context ({h2h['team_a_name']} vs {h2h['team_b_name']}): "
            f"{h2h['team_a_wins']} vs {h2h['team_b_wins']} normal wins across {h2h['matches_played']} matches."
        )
        try:
            brief = build_tactical_matchup_brief(
                opp_id,
                our_team_id=team_id,
                venue_id=venue_id if (venue_id and venue_id in known_venues) else None,
                scope=eff_scope or "ipl",
                canonical_format=canonical_fmt,
                include_domestic=canonical_fmt in ("First-Class", "List-A"),
                season=season,
            )
            for rec in brief.recommendations[:3]:
                tactical_recs.append({
                    "title": rec.title,
                    "confidence_score": rec.confidence_score,
                    "evidence_strength": rec.evidence_strength,
                    "sample_size": rec.sample_size,
                })
            if tactical_recs:
                evidence["tactical_recommendations"] = tactical_recs
                bullets.append(
                    f"Module 3 Tactical Brief driver: {tactical_recs[0]['title']} "
                    f"(confidence {tactical_recs[0]['confidence_score']}/100)."
                )
        except AppHTTPException:
            pass
    elif team_id and team_id in known_teams:
        t_df = compute_team_records(season=season, scope=eff_scope, canonical_format=canonical_fmt)
        t_row = t_df[t_df["team_id"] == team_id]
        if not t_row.empty:
            tr = t_row.iloc[0]
            low_flags.append(bool(tr["is_low_sample"]))
            evidence["team_record"] = {
                "team_id": team_id,
                "matches_played": int(tr["matches_played"]),
                "normal_win_pct": _opt_float(tr["normal_win_pct"]),
            }
            bullets.append(
                f"Team context ({tr['canonical_team_name']}): {_opt_float(tr['normal_win_pct'])}% normal win rate "
                f"over {int(tr['decided_normal_matches'])} decided normal matches."
            )

    if venue_id and venue_id in known_venues:
        v_df = compute_venue_stats(
            season=season, venue_id=venue_id, scope=eff_scope, canonical_format=canonical_fmt
        )
        if not v_df.empty:
            vr = v_df.iloc[0]
            low_flags.append(bool(vr["is_low_sample"]))
            evidence["venue_context"] = {
                "venue_id": venue_id,
                "canonical_venue_name": str(vr["canonical_venue_name"]),
                "avg_1st_innings_score": _opt_float(vr["avg_1st_innings_score"]),
                "chase_win_pct": _opt_float(vr["chase_win_pct"]),
            }
            bullets.append(
                f"Venue context ({vr['canonical_venue_name']}): avg 1st-innings score "
                f"{_opt_float(vr['avg_1st_innings_score'])}, chase win rate {_opt_float(vr['chase_win_pct'])}%."
            )

    if not low_flags:
        limitations.append("No matching canonical team/venue IDs were linked to pull historical context.")

    is_low = any(low_flags) if low_flags else False
    return DecisionExplanation(
        topic="strategy",
        question_or_decision=question or f"Explain context for tactical plan '{plan['title']}'",
        summary=" ".join(bullets[:2]),
        bullet_points=bullets,
        statistical_evidence=evidence,
        limitations=limitations,
        is_low_sample=is_low,
        confidence=(
            {"score": tactical_recs[0]["confidence_score"], "strength": tactical_recs[0]["evidence_strength"], "status": "supported"}
            if tactical_recs
            else None
        ),
        unsupported_gaps=[
            {"metric_key": u.metric_key, "title": u.title, "status": "unsupported", "reason": u.reason}
            for u in _default_unsupported_gaps(canonical_fmt or "universal")
        ],
        provenance=load_provenance(prov_scope),
    )
