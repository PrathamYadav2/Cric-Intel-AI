"""Focused tests for causal feature engineering, leakage prevention, and domain validation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.ml.features import (
    ALL_HISTORICAL_PRIOR_COLUMNS,
    CHASE_FEATURE_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    LIVE_STATE_FEATURE_COLUMNS,
    RATE_FEATURE_COLUMNS,
    FeatureValidationError,
    build_delivery_state_features,
    build_match_level_features,
    compute_causal_historical_priors,
    extract_features_and_target,
    load_causal_feature_inputs,
    validate_feature_frame,
)


def _synthetic_cricket_bundle() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Synthetic 4-match bundle including a same-day doubleheader and a future match."""
    matches = pd.DataFrame([
        # Day 1: single match (mi beats csk, inn1=160)
        {"match_id": "d1", "season": "2022", "match_date": "2022-04-10", "venue_id": "v1", "toss_winner_team_id": "mi", "toss_decision": "bat", "winner_team_id": "mi", "outcome_result": None, "outcome_method": None, "innings_count": 2},
        # Day 2 Doubleheader Match 1: rcb beats kkr at v1, inn1=200
        {"match_id": "d2_a", "season": "2024", "match_date": "2024-04-14", "venue_id": "v1", "toss_winner_team_id": "rcb", "toss_decision": "bat", "winner_team_id": "rcb", "outcome_result": None, "outcome_method": None, "innings_count": 2},
        # Day 2 Doubleheader Match 2: csk beats mi at v1, inn1=180
        {"match_id": "d2_b", "season": "2024", "match_date": "2024-04-14", "venue_id": "v1", "toss_winner_team_id": "mi", "toss_decision": "field", "winner_team_id": "csk", "outcome_result": None, "outcome_method": None, "innings_count": 2},
        # Day 3 Future match: mi vs csk at v1, inn1=240
        {"match_id": "d3", "season": "2025", "match_date": "2025-04-18", "venue_id": "v1", "toss_winner_team_id": "mi", "toss_decision": "bat", "winner_team_id": "csk", "outcome_result": None, "outcome_method": None, "innings_count": 2},
    ])

    match_teams = pd.DataFrame([
        {"match_id": "d1", "team_id": "mi", "team_order": 1, "is_toss_winner": True, "is_match_winner": True},
        {"match_id": "d1", "team_id": "csk", "team_order": 2, "is_toss_winner": False, "is_match_winner": False},
        {"match_id": "d2_a", "team_id": "rcb", "team_order": 1, "is_toss_winner": True, "is_match_winner": True},
        {"match_id": "d2_a", "team_id": "kkr", "team_order": 2, "is_toss_winner": False, "is_match_winner": False},
        {"match_id": "d2_b", "team_id": "csk", "team_order": 1, "is_toss_winner": False, "is_match_winner": True},
        {"match_id": "d2_b", "team_id": "mi", "team_order": 2, "is_toss_winner": True, "is_match_winner": False},
        {"match_id": "d3", "team_id": "mi", "team_order": 1, "is_toss_winner": True, "is_match_winner": False},
        {"match_id": "d3", "team_id": "csk", "team_order": 2, "is_toss_winner": False, "is_match_winner": True},
    ])

    innings = pd.DataFrame([
        {"innings_id": "d1_1", "match_id": "d1", "innings_number": 1, "batting_team_id": "mi", "bowling_team_id": "csk", "is_super_over": False, "target_runs": None, "target_overs": None, "powerplay_to": 5.6, "total_runs": 160, "total_wickets": 6, "legal_deliveries": 120},
        {"innings_id": "d1_2", "match_id": "d1", "innings_number": 2, "batting_team_id": "csk", "bowling_team_id": "mi", "is_super_over": False, "target_runs": 161, "target_overs": 20.0, "powerplay_to": 5.6, "total_runs": 150, "total_wickets": 8, "legal_deliveries": 120},
        {"innings_id": "d2_a_1", "match_id": "d2_a", "innings_number": 1, "batting_team_id": "rcb", "bowling_team_id": "kkr", "is_super_over": False, "target_runs": None, "target_overs": None, "powerplay_to": 5.6, "total_runs": 200, "total_wickets": 4, "legal_deliveries": 120},
        {"innings_id": "d2_a_2", "match_id": "d2_a", "innings_number": 2, "batting_team_id": "kkr", "bowling_team_id": "rcb", "is_super_over": False, "target_runs": 201, "target_overs": 20.0, "powerplay_to": 5.6, "total_runs": 190, "total_wickets": 7, "legal_deliveries": 120},
        {"innings_id": "d2_b_1", "match_id": "d2_b", "innings_number": 1, "batting_team_id": "csk", "bowling_team_id": "mi", "is_super_over": False, "target_runs": None, "target_overs": None, "powerplay_to": 5.6, "total_runs": 180, "total_wickets": 5, "legal_deliveries": 120},
        {"innings_id": "d2_b_2", "match_id": "d2_b", "innings_number": 2, "batting_team_id": "mi", "bowling_team_id": "csk", "is_super_over": False, "target_runs": 181, "target_overs": 20.0, "powerplay_to": 5.6, "total_runs": 170, "total_wickets": 9, "legal_deliveries": 120},
        {"innings_id": "d3_1", "match_id": "d3", "innings_number": 1, "batting_team_id": "mi", "bowling_team_id": "csk", "is_super_over": False, "target_runs": None, "target_overs": None, "powerplay_to": 5.6, "total_runs": 240, "total_wickets": 3, "legal_deliveries": 120},
        {"innings_id": "d3_2", "match_id": "d3", "innings_number": 2, "batting_team_id": "csk", "bowling_team_id": "mi", "is_super_over": False, "target_runs": 241, "target_overs": 20.0, "powerplay_to": 5.6, "total_runs": 242, "total_wickets": 4, "legal_deliveries": 118},
    ])

    # Build 20 legal deliveries + 1 wide for d2_b innings 1 and 6 balls for innings 2, plus a Super Over delivery
    deliv_rows: list[dict[str, object]] = []
    # Match d2_b inn 1: seq 1 is wide (+1), seq 2..19 (18 legal balls = 2 each -> 36 runs), seq 20..22 (3 legal balls = 4 each -> 12 runs)
    deliv_rows.append({"delivery_id": "x1", "match_id": "d2_b", "innings_id": "d2_b_1", "innings_number": 1, "delivery_seq": 1, "is_super_over": False, "is_legal_delivery": False, "is_wicket": False, "wicket_kind": None, "runs_total": 1})
    for seq in range(2, 20):
        deliv_rows.append({"delivery_id": f"x{seq}", "match_id": "d2_b", "innings_id": "d2_b_1", "innings_number": 1, "delivery_seq": seq, "is_super_over": False, "is_legal_delivery": True, "is_wicket": (seq == 10), "wicket_kind": ("bowled" if seq == 10 else None), "runs_total": 2})
    for seq in range(20, 23):
        deliv_rows.append({"delivery_id": f"x{seq}", "match_id": "d2_b", "innings_id": "d2_b_1", "innings_number": 1, "delivery_seq": seq, "is_super_over": False, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "runs_total": 4})

    # Match d2_b inn 2 (chase target 181): 6 legal balls @ 2 runs each
    for seq in range(1, 7):
        deliv_rows.append({"delivery_id": f"y{seq}", "match_id": "d2_b", "innings_id": "d2_b_2", "innings_number": 2, "delivery_seq": seq, "is_super_over": False, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "runs_total": 2})

    # Super Over delivery on d2_b (must be excluded when exclude_super_over=True)
    deliv_rows.append({"delivery_id": "so1", "match_id": "d2_b", "innings_id": "d2_b_so", "innings_number": 3, "delivery_seq": 1, "is_super_over": True, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "runs_total": 6})

    return matches, innings, match_teams, pd.DataFrame(deliv_rows)


def test_same_day_doubleheader_and_future_match_leakage_prevention() -> None:
    matches, innings, match_teams, _ = _synthetic_cricket_bundle()

    priors = compute_causal_historical_priors(matches, innings, match_teams)
    # Match d1 (earliest day) has zero prior history -> NaN priors, venue_prior_matches == 0
    r_d1 = priors.loc[priors["match_id"] == "d1"].iloc[0]
    assert int(r_d1["venue_prior_matches"]) == 0
    assert pd.isna(r_d1["venue_hist_inn1_avg"])

    # Doubleheader matches d2_a and d2_b share the exact same date (2024-04-14):
    # Neither may incorporate the other -> both must see ONLY d1 (1 match, inn1=160)
    r_a = priors.loc[priors["match_id"] == "d2_a"].iloc[0]
    r_b = priors.loc[priors["match_id"] == "d2_b"].iloc[0]
    assert int(r_a["venue_prior_matches"]) == 1
    assert int(r_b["venue_prior_matches"]) == 1
    assert r_a["venue_hist_inn1_avg"] == pytest.approx(160.0)
    assert r_b["venue_hist_inn1_avg"] == pytest.approx(160.0)
    assert r_a["historical_cutoff_max_date"] < r_a["match_date_dt"]

    # Day 3 (d3) must now see all 3 prior matches (mean of 160, 200, 180 = 180.0)
    r_d3 = priors.loc[priors["match_id"] == "d3"].iloc[0]
    assert int(r_d3["venue_prior_matches"]) == 3
    assert r_d3["venue_hist_inn1_avg"] == pytest.approx(180.0)

    # Mutating future match d3 outcome & score must NOT alter any pre-d3 features!
    base_feat = build_match_level_features(matches, innings, match_teams, target_innings_number=1)
    mutated_innings = innings.copy()
    mutated_innings.loc[mutated_innings["match_id"] == "d3", "total_runs"] = 99
    mutated_feat = build_match_level_features(matches, mutated_innings, match_teams, target_innings_number=1)

    pre_d3_cols = ["venue_hist_inn1_avg", "batting_team_hist_win_rate", "batting_team_hist_rr", "bowling_team_hist_econ"]
    pd.testing.assert_frame_equal(
        base_feat.loc[base_feat["match_id"] != "d3", pre_d3_cols].reset_index(drop=True),
        mutated_feat.loc[mutated_feat["match_id"] != "d3", pre_d3_cols].reset_index(drop=True),
    )


def test_rolling_run_rates_chase_features_and_intra_innings_isolation() -> None:
    matches, innings, match_teams, deliveries = _synthetic_cricket_bundle()

    feat = build_delivery_state_features(matches, innings, match_teams, deliveries, exclude_super_over=True)
    # Super Over delivery excluded cleanly
    assert "so1" not in set(feat["delivery_id"])

    inn1 = feat[feat["innings_id"] == "d2_b_1"].sort_values("delivery_seq").reset_index(drop=True)
    # Seq 1 (wide): before ball 1 -> 0 runs, 0 legal balls, CRR & rolling rates must be NaN (not 0.0!)
    assert int(inn1.loc[0, "current_runs"]) == 0
    assert int(inn1.loc[0, "legal_balls_completed"]) == 0
    assert pd.isna(inn1.loc[0, "current_run_rate"])
    assert pd.isna(inn1.loc[0, "recent_3ov_run_rate"])
    assert pd.isna(inn1.loc[0, "required_run_rate"])

    # Seq 2 (after the 1-run wide, still 0 legal balls completed): runs=1, legal_balls=0, CRR still NaN
    assert int(inn1.loc[1, "current_runs"]) == 1
    assert int(inn1.loc[1, "legal_balls_completed"]) == 0
    assert pd.isna(inn1.loc[1, "current_run_rate"])

    # Seq 22 (delivery index 21): before ball 22, 1 wide(1) + 18 legal(2 each=36) + 2 legal(4 each=8) = 45 runs, 20 legal balls
    # Last 3 overs (18 legal balls: L=3..20 = seq 4..21) = 16*2 + 2*4 = 40 runs in 3.0 overs -> 13.333...
    row_22 = inn1.loc[inn1["delivery_seq"] == 22].iloc[0]
    assert int(row_22["current_runs"]) == 45
    assert int(row_22["legal_balls_completed"]) == 20
    assert row_22["overs_completed_decimal"] == pytest.approx(3.2)
    assert int(row_22["wickets_lost"]) == 1
    assert int(row_22["wickets_in_hand"]) == 9
    assert int(row_22["runs_last_3_overs"]) == 40
    assert row_22["recent_3ov_run_rate"] == pytest.approx(40.0 / 3.0)
    assert row_22["recent_5ov_run_rate"] == pytest.approx(45.0 / (20.0 / 6.0))
    # First innings must have NaN chase features
    assert pd.isna(row_22["target_runs"])
    assert pd.isna(row_22["required_run_rate"])

    # Intra-innings isolation: mutating seq=22 runs must NOT change seq <= 22 pre-delivery features!
    deliv_mut = deliveries.copy()
    deliv_mut.loc[deliv_mut["delivery_id"] == "x22", "runs_total"] = 6
    feat_mut = build_delivery_state_features(matches, innings, match_teams, deliv_mut, exclude_super_over=True)
    inn1_mut = feat_mut[feat_mut["innings_id"] == "d2_b_1"].sort_values("delivery_seq").reset_index(drop=True)
    pd.testing.assert_frame_equal(inn1[list(LIVE_STATE_FEATURE_COLUMNS)], inn1_mut[list(LIVE_STATE_FEATURE_COLUMNS)])

    # Check 2nd innings chase calculations (target 181, at seq 4: 3 legal balls completed, 6 runs)
    inn2 = feat[feat["innings_id"] == "d2_b_2"].sort_values("delivery_seq").reset_index(drop=True)
    row_c4 = inn2.loc[inn2["delivery_seq"] == 4].iloc[0]
    assert row_c4["target_runs"] == pytest.approx(181.0)
    assert row_c4["runs_remaining"] == pytest.approx(175.0)
    assert int(row_c4["balls_remaining"]) == 117
    expected_rrr = 175.0 * 6.0 / 117.0
    assert row_c4["required_run_rate"] == pytest.approx(expected_rrr)
    assert row_c4["run_rate_diff"] == pytest.approx(row_c4["current_run_rate"] - expected_rrr)


def test_validation_and_feature_target_separation() -> None:
    matches, innings, match_teams, deliveries = _synthetic_cricket_bundle()
    feat = build_delivery_state_features(matches, innings, match_teams, deliveries)
    cols = list(LIVE_STATE_FEATURE_COLUMNS) + list(RATE_FEATURE_COLUMNS) + list(CHASE_FEATURE_COLUMNS) + list(ALL_HISTORICAL_PRIOR_COLUMNS)

    X, y = extract_features_and_target(feat, cols, target_col="target_final_innings_runs")
    assert len(X) == len(y) == len(feat)

    # Target leakage into feature list must fail
    with pytest.raises(FeatureValidationError, match="leaked into feature"):
        extract_features_and_target(feat, cols + ["target_final_innings_runs"], target_col="target_final_innings_runs")

    # Forbidden post-match column must fail
    for col in ("winner_team_id", "win_by_runs"):
        bad = feat.copy()
        bad[col] = 0
        with pytest.raises(FeatureValidationError, match="Forbidden post-match"):
            validate_feature_frame(bad, cols + [col])

    # Negative runs, infinite values, >120 legal balls, and finite RRR without target must fail
    bad_neg = feat.copy()
    bad_neg.loc[0, "current_runs"] = -1
    with pytest.raises(FeatureValidationError, match="Negative current_runs"):
        validate_feature_frame(bad_neg, cols)

    bad_inf = feat.copy()
    bad_inf["current_run_rate"] = np.inf
    with pytest.raises(FeatureValidationError, match="Infinite"):
        validate_feature_frame(bad_inf, cols)

    bad_balls = feat.copy()
    bad_balls.loc[0, "legal_balls_completed"] = 121
    with pytest.raises(FeatureValidationError, match="legal_balls_completed"):
        validate_feature_frame(bad_balls, cols)

    bad_rrr = feat.copy()
    bad_rrr.loc[bad_rrr["innings_number"] == 1, "required_run_rate"] = 9.0
    with pytest.raises(FeatureValidationError, match="required_run_rate must be NaN"):
        validate_feature_frame(bad_rrr, cols)


def test_real_ipl_causal_feature_pipeline_end_to_end() -> None:
    matches, innings, match_teams, deliveries = load_causal_feature_inputs()
    feat = build_delivery_state_features(matches, innings, match_teams, deliveries, exclude_super_over=True, clean_decided_only=True)

    feature_cols = (
        list(LIVE_STATE_FEATURE_COLUMNS)
        + list(RATE_FEATURE_COLUMNS)
        + list(CHASE_FEATURE_COLUMNS)
        + list(ALL_HISTORICAL_PRIOR_COLUMNS)
    )
    X, y = extract_features_and_target(feat, feature_cols, target_col="target_batting_team_won")

    assert len(X) == 285001
    assert set(FORBIDDEN_FEATURE_COLUMNS).isdisjoint(X.columns)
    assert y.notna().all()

    # Check Impact Player era indicator cleanly separates pre-2023 vs 2023+
    assert set(X.loc[X["season_start_year"] < 2023, "is_impact_player_era"].unique()) == {0}
    assert set(X.loc[X["season_start_year"] >= 2023, "is_impact_player_era"].unique()) == {1}

    # Check 1st innings chase columns remain NaN and 2nd innings target_runs are populated
    inn1_mask = feat["innings_number"] == 1
    inn2_mask = feat["innings_number"] == 2
    assert feat.loc[inn1_mask, "required_run_rate"].isna().all()
    assert feat.loc[inn2_mask, "target_runs"].notna().all()
