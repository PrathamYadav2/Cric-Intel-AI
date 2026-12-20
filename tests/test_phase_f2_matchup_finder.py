"""Phase F.2 Unit, Parity, Shrinkage Backtest & Performance Tests for Tactical Matchup Finder."""

from __future__ import annotations

import tracemalloc

import pandas as pd
import pytest

from src.analytics.data_loader import UNIVERSAL_TABLES
from src.analytics.matchup_context import (
    clear_matchup_caches,
    load_matchup_batch_context,
    load_matchup_duel_context,
)
from src.analytics.matchup_finder import (
    SHRINKAGE_VALIDATION_POLICY,
    _summarize_slice,
    build_batter_vs_attack,
    build_batter_vs_bowler_duel,
    build_bowler_vs_lineup,
    build_lineup_vs_attack_matrix,
    clear_matchup_finder_cache,
    evaluate_chronological_shrinkage_split,
)
from src.analytics.metrics_config import BOWLER_CREDITED_WICKET_KINDS, format_overs_count
from src.api.schemas import AppHTTPException


def test_raw_matchup_parity_wides_noballs_and_dismissal_attribution():
    """Verify exact legal balls, wides/no-balls, bowler runs conceded, and non-striker dismissal rules."""
    # Unit test for cricket scoring edge cases
    unit_df = pd.DataFrame(
        [
            # 1. Legal dot ball
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": None, "runs_batter": 0, "runs_total": 0,
                "extras_wides": 0, "extras_noballs": 0, "is_legal_delivery": True,
                "is_wicket": False, "wicket_kind": None, "balls_per_over": 6,
            },
            # 2. Wide delivery (2 wides): NOT ball faced, NOT legal ball, +2 bowler runs conceded
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": None, "runs_batter": 0, "runs_total": 2,
                "extras_wides": 2, "extras_noballs": 0, "is_legal_delivery": False,
                "is_wicket": False, "wicket_kind": None, "balls_per_over": 6,
            },
            # 3. No-ball boundary 4 (1 nb + 4 bat): IS ball faced, NOT legal ball, +5 bowler runs
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": None, "runs_batter": 4, "runs_total": 5,
                "extras_wides": 0, "extras_noballs": 1, "is_legal_delivery": False,
                "is_wicket": False, "wicket_kind": None, "balls_per_over": 6,
            },
            # 4. Leg-bye (2 runs total, 0 bat) + Non-striker run out -> NOT batter run, NOT bowler run, NOT bowler wicket
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": "non_striker_99", "runs_batter": 0, "runs_total": 2,
                "extras_wides": 0, "extras_noballs": 0, "is_legal_delivery": True,
                "is_wicket": True, "wicket_kind": "run out", "balls_per_over": 6,
            },
            # 5. Striker run out -> counts as non_bowler_team_outs, NEVER bowler_credited_wickets
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": "bat1", "runs_batter": 1, "runs_total": 1,
                "extras_wides": 0, "extras_noballs": 0, "is_legal_delivery": True,
                "is_wicket": True, "wicket_kind": "run out", "balls_per_over": 6,
            },
            # 6. Retired hurt -> non_dismissal, NOT team out, NOT bowler wicket
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": "bat1", "runs_batter": 0, "runs_total": 0,
                "extras_wides": 0, "extras_noballs": 0, "is_legal_delivery": True,
                "is_wicket": True, "wicket_kind": "retired hurt", "balls_per_over": 6,
            },
            # 7. Caught dismissal (legal delivery) -> 1 bowler_credited_wicket
            {
                "match_id": "m1", "innings_id": "i1", "innings_number": 1, "batter_id": "bat1",
                "bowler_id": "bowl1", "player_out_id": "bat1", "runs_batter": 0, "runs_total": 0,
                "extras_wides": 0, "extras_noballs": 0, "is_legal_delivery": True,
                "is_wicket": True, "wicket_kind": "caught", "balls_per_over": 6,
            },
        ]
    )
    ms = _summarize_slice(unit_df, bpo=6, min_balls=6)
    assert ms.balls_faced == 6  # rows 1,3,4,5,6,7 (wide excluded)
    assert ms.legal_balls == 5  # rows 1,4,5,6,7 (wide + nb excluded)
    assert ms.overs == "0.5"
    assert ms.batter_runs == 5  # 4 (nb) + 1 (run out); leg-byes excluded
    assert ms.bowler_runs_conceded == 8  # 2 (wides) + 1 (nb) + 5 (batter); leg-byes excluded
    assert ms.bowler_credited_wickets == 1  # caught only
    assert ms.non_bowler_team_outs == 1  # striker run out only (non-striker ignored)
    assert ms.non_dismissals == 1  # retired hurt
    assert ms.fours == 1
    assert ms.economy_rate == round(8 / (5 / 6.0), 2)

    # Real Parquet Parity: V Kohli (ba607b88) vs A Zampa (14f96089) in Men's T20I
    clear_matchup_caches()
    clear_matchup_finder_cache()
    matches = pd.read_parquet(UNIVERSAL_TABLES["matches"], columns=["match_id", "canonical_format", "gender"])
    t20i_mids = set(matches[(matches["canonical_format"] == "T20I") & (matches["gender"] == "male")]["match_id"])
    raw = pd.read_parquet(
        UNIVERSAL_TABLES["deliveries"],
        filters=[
            ("format_group", "==", "T20"),
            ("gender", "==", "male"),
            ("is_super_over", "==", False),
            ("batter_id", "==", "ba607b88"),
            ("bowler_id", "==", "14f96089"),
        ],
    )
    raw = raw[raw["match_id"].isin(t20i_mids)]
    exp_bf = int((raw["extras_wides"] == 0).sum())
    exp_legal = int(raw["is_legal_delivery"].sum())
    exp_runs = int(raw["runs_batter"].sum())
    exp_bruns = int((raw["runs_batter"] + raw["extras_wides"] + raw["extras_noballs"]).sum())
    exp_wkts = int((raw["is_wicket"] & (raw["player_out_id"] == "ba607b88") & raw["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)).sum())

    duel = build_batter_vs_bowler_duel(
        "ba607b88",
        "14f96089",
        scope="universal",
        canonical_format="T20I",
        gender="male",
        venue_id="3198489d",
    )
    assert duel.summary.balls_faced <= exp_bf  # venue-filtered subset
    assert duel.venue_comparison is not None
    assert duel.venue_comparison.venue_id == "3198489d"
    assert duel.venue_comparison.overall_duel_sr == round(exp_runs * 100.0 / exp_bf, 2)

    duel_all = build_batter_vs_bowler_duel(
        "ba607b88",
        "14f96089",
        scope="universal",
        canonical_format="T20I",
        gender="male",
    )
    assert duel_all.summary.balls_faced == exp_bf
    assert duel_all.summary.legal_balls == exp_legal
    assert duel_all.summary.batter_runs == exp_runs
    assert duel_all.summary.bowler_runs_conceded == exp_bruns
    assert duel_all.summary.bowler_credited_wickets == exp_wkts
    assert duel_all.summary.economy_rate == round(exp_bruns / (exp_legal / 6.0), 2)
    assert len(duel_all.match_history) == duel_all.summary.innings_faced
    dates = [h.match_date for h in duel_all.match_history]
    assert dates == sorted(dates, reverse=True)


def test_hundred_five_ball_overs_and_test_multi_innings_duels():
    """Verify Women's Hundred 5-ball over math & Men's Test 1st-4th innings + red-ball phases."""
    # Women's Hundred: TT Beaumont (b2664905) vs LK Bell (38b4583c)
    hun = build_batter_vs_bowler_duel(
        "b2664905",
        "38b4583c",
        scope="universal",
        canonical_format="Hundred",
        gender="female",
    )
    assert hun.balls_per_over == 5
    assert hun.gender == "female"
    assert hun.canonical_format == "Hundred"
    exp_overs = format_overs_count(hun.summary.legal_balls, balls_per_over=5)
    assert hun.summary.overs == exp_overs
    assert hun.summary.economy_rate == round(
        hun.summary.bowler_runs_conceded / (hun.summary.legal_balls / 5.0),
        2,
    )
    assert hun.shrinkage_estimate is not None
    assert hun.shrinkage_estimate.is_estimate is True
    assert hun.shrinkage_estimate.shrinkage_policy_status == "sr_enabled_dismissal_disabled"

    # Men's Test: V Kohli (ba607b88) vs NM Lyon (96a6a7ad)
    tst = build_batter_vs_bowler_duel(
        "ba607b88",
        "96a6a7ad",
        scope="universal",
        canonical_format="Test",
        gender="male",
    )
    assert tst.is_multi_innings_format is True
    assert tst.phase_framework == "red_ball_overs"
    assert [p.phase for p in tst.phase_splits[:3]] == ["new_ball", "middle_overs", "late_innings"]
    assert tst.innings_number_splits is not None
    assert len(tst.innings_number_splits) == 4
    assert sum(s.runs for s in tst.innings_number_splits) == tst.summary.batter_runs
    assert any(u.metric_key == "pace_vs_spin_splits" for u in tst.unsupported_metrics)
    assert any(u.metric_key == "handedness_and_bowling_arm_splits" for u in tst.unsupported_metrics)


def test_lineup_attack_and_bounded_matrix_correctness():
    """Verify Bowler-vs-Lineup, Batter-vs-Attack, and <= 11x11 Matrix parity and bounds."""
    clear_matchup_caches()
    lineup = build_bowler_vs_lineup(
        "14f96089",  # A Zampa
        batting_team_id="male_intl_india",
        scope="universal",
        canonical_format="T20I",
        gender="male",
    )
    assert 1 <= lineup.batters_evaluated <= 11
    vk_row = next(m for m in lineup.matchups if m.batter_id == "ba607b88")
    assert vk_row.balls_faced == 74
    assert vk_row.bowler_wickets == 3

    attack = build_batter_vs_attack(
        "ba607b88",
        bowling_team_id="male_intl_australia",
        scope="universal",
        canonical_format="T20I",
        gender="male",
    )
    assert 1 <= attack.bowlers_evaluated <= 11
    zampa_row = next(m for m in attack.matchups if m.bowler_id == "14f96089")
    assert zampa_row.balls_faced == 74

    matrix = build_lineup_vs_attack_matrix(
        batting_team_id="male_intl_india",
        bowling_team_id="male_intl_australia",
        scope="universal",
        canonical_format="T20I",
        gender="male",
    )
    assert 1 <= len(matrix.batters) <= 11
    assert 1 <= len(matrix.bowlers) <= 11
    assert len(matrix.cells) == len(matrix.batters) * len(matrix.bowlers)
    vk_z_cell = next(c for c in matrix.cells if c.batter_id == "ba607b88" and c.bowler_id == "14f96089")
    assert vk_z_cell.balls_faced == 74
    assert vk_z_cell.bowler_wickets == 3

    # Verify strict 11x11 matrix limit enforcement
    with pytest.raises(AppHTTPException) as exc:
        load_matchup_batch_context(
            batter_ids=[f"p_{i}" for i in range(12)],
            bowler_ids=["14f96089"],
            scope="universal",
            canonical_format="T20I",
            gender="male",
        )
    assert exc.value.code == "MATRIX_LIMIT_EXCEEDED"


def test_shrinkage_validation_policy_and_leakage_prevention():
    """Verify chronological backtest enforces strict cutoff leakage guard & ODI shrinkage stays disabled."""
    matches = pd.DataFrame(
        [
            {"match_id": "m1", "match_date": "2021-01-01"},
            {"match_id": "m2", "match_date": "2022-05-01"},
            {"match_id": "m3", "match_date": "2024-02-01"},
        ]
    )
    # Pair p1-w1 has noisy high SR on train (240.0 over 5 balls) and typical 120.0 on holdout (20 balls)
    delivs = []
    for i in range(5):
        delivs.append({"match_id": "m1", "batter_id": "p1", "bowler_id": "w1", "player_out_id": None, "runs_batter": 2 if i else 4, "extras_wides": 0, "is_wicket": False, "wicket_kind": None})
    for _ in range(30):
        delivs.append({"match_id": "m2", "batter_id": "p2", "bowler_id": "w2", "player_out_id": None, "runs_batter": 1, "extras_wides": 0, "is_wicket": False, "wicket_kind": None})
    for _ in range(20):
        delivs.append({"match_id": "m3", "batter_id": "p1", "bowler_id": "w1", "player_out_id": None, "runs_batter": 1, "extras_wides": 0, "is_wicket": False, "wicket_kind": None})
    bt = evaluate_chronological_shrinkage_split(
        pd.DataFrame(delivs),
        matches,
        cutoff_date="2023-01-01",
        k_balls=36,
        min_holdout_balls=12,
    )
    assert bt["evaluated_pairs"] == 1
    assert bt["leakage_verified_max_train_date"] == "2022-05-01"
    assert bt["min_holdout_date"] == "2024-02-01"
    assert bt["shrinkage_sr_wrmse"] < bt["raw_sr_wrmse"]

    # Verify ODI_LA shrinkage stays disabled per empirical backtest policy
    odi = build_batter_vs_bowler_duel(
        "ba607b88",
        "14f96089",
        scope="universal",
        canonical_format="ODI",
        gender="male",
    )
    assert odi.shrinkage_estimate is not None
    assert odi.shrinkage_estimate.shrinkage_policy_status == "disabled_unvalidated"
    assert odi.shrinkage_estimate.shrunk_sr is None
    assert odi.shrinkage_estimate.shrunk_dismissal_pct is None
    assert SHRINKAGE_VALIDATION_POLICY["T20"]["dismissal_shrinkage_enabled"] is False


def test_cohort_isolation_insufficient_samples_cache_and_memory():
    """Verify MIXED_INCOMPATIBLE_FORMATS, insufficient samples, cache reuse, and < 60MB RAM."""
    clear_matchup_caches()
    clear_matchup_finder_cache()

    # Unfiltered V Kohli vs A Zampa spans ODI + T20I + T20 -> must raise MIXED_INCOMPATIBLE_FORMATS
    with pytest.raises(AppHTTPException) as exc:
        build_batter_vs_bowler_duel("ba607b88", "14f96089", scope="universal")
    assert exc.value.code == "MIXED_INCOMPATIBLE_FORMATS"

    # Cross-gender / never-faced pair returns clean insufficient_data
    empty_duel = build_batter_vs_bowler_duel(
        "ba607b88",
        "38b4583c",
        scope="universal",
        canonical_format="T20I",
        gender="male",
    )
    assert empty_duel.data_status == "insufficient_data"
    assert empty_duel.summary.balls_faced == 0

    # Women's First-Class matrix safely returns empty/insufficient_data
    wfc_mat = build_lineup_vs_attack_matrix(
        batting_team_id="female_intl_australia",
        bowling_team_id="female_intl_england",
        scope="universal",
        canonical_format="First-Class",
        gender="female",
        include_domestic=True,
    )
    assert wfc_mat.data_status == "insufficient_data"
    assert wfc_mat.cells == []

    # Cache hit & tracemalloc memory budget check (< 60 MB)
    clear_matchup_caches()
    tracemalloc.start()
    c1 = load_matchup_duel_context("ba607b88", "14f96089", scope="universal", canonical_format="T20I", gender="male")
    c2 = load_matchup_duel_context("ba607b88", "14f96089", scope="universal", canonical_format="T20I", gender="male")
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert c1.scans_executed == 1 and c1.cache_hit is False
    assert c2.scans_executed == 0 and c2.cache_hit is True
    assert (peak / (1024 * 1024)) < 60.0
