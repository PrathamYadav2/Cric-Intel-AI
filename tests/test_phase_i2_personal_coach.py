"""Comprehensive tests for Module 7 Phase I.2: Personal Cricket Coach assessment, drills, goals, and roadmap."""

from __future__ import annotations

from pathlib import Path
import time
import tracemalloc

from pydantic import BaseModel
import pytest

from src.analytics.coaching_assessment import (
    FieldingAliasStatus,
    build_personal_player_assessment,
    clear_coaching_assessment_cache,
    infer_player_coaching_role,
    resolve_player_fielding_aliases,
)
from src.analytics.dna_profiles import build_batting_dna_profile, build_bowling_dna_profile
from src.analytics.player_dna import clear_player_dna_cache
from src.api.routers.practice import GoalPayload
from src.api.schemas import AppHTTPException
from src.services import sqlite_store
from src.services.coaching import (
    CURATED_DRILLS,
    build_development_roadmap,
    build_player_coaching,
    generate_coach_goals,
    list_curated_drills,
)

FORBIDDEN_MEDICAL_TERMS = (
    "physiotherapy",
    "medication",
    "surgery",
    "rehab protocol",
    "diagnosis",
    "ibuprofen",
    "rotator cuff",
    "stress fracture",
    "doctor clearance",
)


@pytest.fixture(autouse=True)
def _clean_caches() -> None:
    clear_player_dna_cache()
    clear_coaching_assessment_cache()


def test_curated_drills_catalog_completeness_and_no_medical_claims() -> None:
    assert len(CURATED_DRILLS) >= 20
    categories = {d["skill_category"] for d in CURATED_DRILLS}
    assert {"batting", "bowling", "fielding", "wicketkeeping", "pressure"}.issubset(categories)

    drills = list_curated_drills()
    assert len(drills) == len(CURATED_DRILLS)
    for d in drills:
        assert d.drill_id
        assert len(d.suitable_roles) >= 1
        assert d.objective
        assert len(d.instructions) >= 2
        assert d.suggested_duration
        assert d.difficulty in {"foundational", "intermediate", "advanced"}
        assert d.measurable_target
        assert d.measurable_completion_criteria
        blob = " ".join([d.title, d.objective, d.description, *d.instructions, d.measurable_completion_criteria]).lower()
        for bad in FORBIDDEN_MEDICAL_TERMS:
            assert bad not in blob

    wk_drills = list_curated_drills(skill_category="wicketkeeping", role="wicketkeeper_batter")
    assert len(wk_drills) >= 3
    adv_pressure = list_curated_drills(skill_category="pressure", difficulty="advanced")
    assert len(adv_pressure) >= 2


def test_role_classification_across_real_universal_cohorts() -> None:
    # Batter: V Kohli (Men's T20I)
    kohli = build_personal_player_assessment(
        "ba607b88",
        scope="universal",
        canonical_format="T20I",
        gender="male",
        include_cohort_comparison=True,
    )
    assert kohli.role_classification.role == "batter"
    assert kohli.role_classification.is_heuristic is True
    assert kohli.gender == "male"
    assert kohli.canonical_format == "T20I"
    assert kohli.measured_performance["batting"]["runs"] > 3000

    # Bowler: A Zampa (Men's T20I)
    zampa = build_personal_player_assessment(
        "14f96089",
        scope="universal",
        canonical_format="T20I",
        gender="male",
        include_cohort_comparison=True,
    )
    assert zampa.role_classification.role == "bowler"
    assert zampa.measured_performance["bowling"]["wickets"] > 80

    # Women's All-Rounder: EA Perry (Women's T20I)
    perry = build_personal_player_assessment(
        "be150fc8",
        scope="universal",
        canonical_format="T20I",
        gender="female",
        include_cohort_comparison=True,
    )
    assert perry.role_classification.role == "all_rounder"
    assert perry.gender == "female"
    assert perry.statistical_inference["z_score_cohort"]["gender"] == "female"

    # Wicketkeeper-Batter: MS Dhoni (Men's ODI, unambiguous 'MS Dhoni' alias)
    dhoni = build_personal_player_assessment(
        "4a8a2e3b",
        scope="universal",
        canonical_format="ODI",
        gender="male",
        include_cohort_comparison=False,
    )
    assert dhoni.role_classification.role == "wicketkeeper_batter"
    assert dhoni.fielding_assessment.alias_status == "unique_resolved"
    assert (dhoni.fielding_assessment.stumpings or 0) >= 50


def test_women_hundred_five_ball_overs_and_test_red_ball_cohort() -> None:
    # Women's Hundred: BL Mooney (5-ball overs strictly preserved)
    mooney = build_personal_player_assessment(
        "52d1dbc8",
        scope="universal",
        canonical_format="Hundred",
        gender="female",
        include_cohort_comparison=True,
    )
    assert mooney.canonical_format == "Hundred"
    assert mooney.balls_per_over == 5
    assert mooney.gender == "female"
    assert mooney.role_classification.role == "wicketkeeper_batter"
    assert (mooney.fielding_assessment.stumpings or 0) >= 3

    # Men's Test multi-innings all-rounder: BA Stokes
    stokes = build_personal_player_assessment(
        "e087956b",
        scope="universal",
        canonical_format="Test",
        gender="male",
        include_cohort_comparison=False,
    )
    assert stokes.format_group == "Test_FC"
    assert stokes.role_classification.role == "all_rounder"
    assert stokes.measured_performance["batting"]["innings"] > 100
    assert stokes.measured_performance["bowling"]["wickets"] > 150


def test_conservative_ambiguous_alias_and_wicketkeeper_guard() -> None:
    # Strictly ambiguous alias (`02635912`, alias `'S Tait'` shared with multiple canonical IDs)
    uniq_t, amb_t, status_t = resolve_player_fielding_aliases("02635912", use_uni=True)
    assert status_t == "ambiguous_alias"
    assert uniq_t == []
    assert "S Tait" in amb_t

    tait = build_personal_player_assessment(
        "02635912",
        scope="universal",
        canonical_format="ODI",
        gender="male",
        include_cohort_comparison=False,
    )
    assert tait.fielding_assessment.alias_status == "ambiguous_alias"
    assert tait.fielding_assessment.catches is None
    assert tait.fielding_assessment.stumpings is None
    assert tait.role_classification.role != "wicketkeeper_batter"

    # Mixed alias case: Abhishek Sharma (`f29185a1`) resolves `'Abhishek Sharma'` while excluding shared `'A Sharma'`
    uniq_a, amb_a, status_a = resolve_player_fielding_aliases("f29185a1", use_uni=True)
    assert status_a == "unique_resolved"
    assert "Abhishek Sharma" in uniq_a
    assert "A Sharma" in amb_a

    # Synthetic guard: 1 or 2 stumpings alone must NEVER grant wicketkeeper_batter role
    bat_prof, _, _ = build_batting_dna_profile("ba607b88", scope="universal", canonical_format="T20I", gender="male")
    bowl_prof, _, _ = build_bowling_dna_profile("ba607b88", scope="universal", canonical_format="T20I", gender="male")
    freak_stumping = FieldingAliasStatus(
        alias_status="unique_resolved",
        unique_aliases=["Test Unambiguous Alias"],
        catches=25,
        stumpings=2,
        run_outs=4,
        caught_and_bowled=0,
        matches_with_events=20,
        disclosure="Test fixture",
    )
    cls_freak = infer_player_coaching_role(
        format_group="T20",
        bat_profile=bat_prof,
        bowl_profile=bowl_prof,
        fielding_status=freak_stumping,
    )
    assert cls_freak.role == "batter"
    assert any("stumping_count_below_wicketkeeper_gate" in r for r in cls_freak.rules_triggered)


def test_format_isolation_and_insufficient_sample_suppression(tmp_path: Path) -> None:
    # Mixed format groups on universal scope without canonical_format must be rejected cleanly
    with pytest.raises(AppHTTPException) as exc_info:
        build_personal_player_assessment("ba607b88", scope="universal")
    assert exc_info.value.code == "MIXED_INCOMPATIBLE_FORMATS"

    # Unknown player -> 404
    with pytest.raises(AppHTTPException) as exc_404:
        build_personal_player_assessment("nonexistent_player_999", scope="universal", canonical_format="T20I")
    assert exc_404.value.status_code == 404

    # Insufficient data player: ba607b88 has 0 Hundred matches -> suppressed quantitative goals
    empty_hundred = build_personal_player_assessment(
        "ba607b88",
        scope="universal",
        canonical_format="Hundred",
        gender="male",
        include_cohort_comparison=False,
    )
    assert empty_hundred.role_classification.role == "insufficient_data"
    assert empty_hundred.data_status == "insufficient_data"

    goals_suppressed = generate_coach_goals(empty_hundred)
    assert goals_suppressed.data_status == "insufficient_data"
    assert goals_suppressed.short_term_goals == []
    assert goals_suppressed.long_term_goals == []
    assert goals_suppressed.suppressed_reason is not None


def test_goals_math_roadmap_and_module8_sqlite_compatibility(tmp_path: Path) -> None:
    assessment = build_personal_player_assessment(
        "14f96089",
        scope="universal",
        canonical_format="T20I",
        gender="male",
        include_cohort_comparison=True,
    )
    goals = generate_coach_goals(assessment)
    assert goals.data_status == "available"
    assert len(goals.short_term_goals) >= 1
    assert len(goals.long_term_goals) >= 1

    db_path = tmp_path / "coach_roadmap.db"
    sqlite_store.init_db(db_path)
    for g in goals.short_term_goals + goals.long_term_goals:
        assert g.baseline_value > 0
        assert g.measurement_unit
        if g.direction == "decrease":
            assert g.target_value < g.baseline_value
        else:
            assert g.target_value > g.baseline_value
        # Must validate directly against Module 8 GoalPayload and persist cleanly to SQLite
        validated = GoalPayload(**g.sqlite_goal_payload)
        saved = sqlite_store.create_goal(
            db_path=db_path,
            title=validated.title,
            description=validated.description,
            goal_category=validated.goal_category,
            target_value=validated.target_value,
            current_value=validated.current_value,
            unit=validated.unit,
            start_date=validated.start_date.isoformat(),
            target_date=validated.target_date.isoformat(),
            status=validated.status,
        )
        assert saved["id"] >= 1

    sqlite_store.create_session(
        db_path=db_path,
        session_date="2026-12-18",
        session_type="bowling_nets",
        duration_minutes=60,
        match_format="T20I",
        entries=[
            {
                "skill_category": "bowling",
                "drill_name": "Channel & Top-of-Off Target Corridor Drill",
                "target": 24,
                "actual": 21,
                "unit": "balls",
                "rating": 4,
            }
        ],
    )

    roadmap = build_development_roadmap(assessment, practice_db_path=db_path)
    assert len(roadmap.priority_skills) >= 2
    assert len(roadmap.recommended_drills) >= 2
    assert len(roadmap.measurable_milestones) >= 2
    assert len(roadmap.reassessment_points) == 2
    assert roadmap.practice_tracker_alignment is not None
    assert roadmap.practice_tracker_alignment.has_history is True
    assert roadmap.practice_tracker_alignment.goals_summary["total_goals"] >= len(goals.short_term_goals)
    assert any(u.metric_key == "ball_speed_tracking" for u in roadmap.unsupported_telemetry)
    assert roadmap.disclaimer.no_medical_advice is True
    assert roadmap.disclaimer.uses_native_video_or_biomechanics is False


def test_single_scan_cache_behavior_and_memory_budget() -> None:
    clear_player_dna_cache()
    clear_coaching_assessment_cache()

    tracemalloc.start()
    t0 = time.perf_counter()
    first = build_personal_player_assessment(
        "ba607b88",
        scope="ipl",
        include_cohort_comparison=True,
        use_cache=True,
    )
    cold_sec = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert first.scans_executed <= 2
    assert first.cache_hit is False
    assert peak_bytes < 150 * 1024 * 1024

    second = build_personal_player_assessment(
        "ba607b88",
        scope="ipl",
        include_cohort_comparison=True,
        use_cache=True,
    )
    assert second.scans_executed == 0
    assert second.cache_hit is True
    assert second.role_classification.role == first.role_classification.role

    # Verify build_player_coaching executes cleanly on shared PlayerDNAContext
    clear_player_dna_cache()
    plan = build_player_coaching("ba607b88", focus="all", scope="ipl")
    assert len(plan.recommendations) >= 1
    assert any(isinstance(r.suggested_drill, BaseModel) for r in plan.recommendations)
    assert cold_sec >= 0.0
