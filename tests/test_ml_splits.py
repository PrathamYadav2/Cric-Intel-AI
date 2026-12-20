"""Focused tests for leakage-safe chronological splitting and match-pool filtering."""

from __future__ import annotations

import pandas as pd
import pytest

from src.config.paths import PROCESSED_TABLES
from src.ml.splits import (
    SplitConfig,
    assign_chronological_splits,
    build_walk_forward_folds,
    classify_modelling_matches,
    parse_season_start_year,
    split_deliveries_by_match,
    summarize_splits,
    validate_match_dates,
    validate_split_integrity,
)


def _synthetic_matches_and_innings() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Create compact synthetic matches/innings/deliveries covering clean, D/L, tie, NR, and Super Over."""
    matches = pd.DataFrame([
        # Train (2022) - clean normal
        {"match_id": "m1", "season": "2022", "match_date": "2022-04-01", "outcome_result": None, "outcome_method": None, "innings_count": 2, "winner_team_id": "mi"},
        # Train (2022) - D/L match
        {"match_id": "m2", "season": "2022", "match_date": "2022-04-05", "outcome_result": None, "outcome_method": "D/L", "innings_count": 2, "winner_team_id": "csk"},
        # Train (2023) - tie resolved by Super Over (innings_count == 4)
        {"match_id": "m3", "season": "2023", "match_date": "2023-04-10", "outcome_result": "tie", "outcome_method": None, "innings_count": 4, "winner_team_id": None},
        # Train (2023) - no result / abandoned
        {"match_id": "m4", "season": "2023", "match_date": "2023-04-12", "outcome_result": "no result", "outcome_method": None, "innings_count": 1, "winner_team_id": None},
        # Val (2024) - shortened non-D/L
        {"match_id": "m5", "season": "2024", "match_date": "2024-04-01", "outcome_result": None, "outcome_method": None, "innings_count": 2, "winner_team_id": "rcb"},
        # Val (2024) - clean normal
        {"match_id": "m6", "season": "2024", "match_date": "2024-04-10", "outcome_result": None, "outcome_method": None, "innings_count": 2, "winner_team_id": "kkr"},
        # Test (2025) - clean normal
        {"match_id": "m7", "season": "2025", "match_date": "2025-04-02", "outcome_result": None, "outcome_method": None, "innings_count": 2, "winner_team_id": "mi"},
    ])
    innings = pd.DataFrame([
        {"match_id": "m1", "innings_number": 1, "is_super_over": False, "powerplay_to": 5.6, "target_overs": None, "legal_deliveries": 120, "total_wickets": 6},
        {"match_id": "m1", "innings_number": 2, "is_super_over": False, "powerplay_to": 5.6, "target_overs": 20.0, "legal_deliveries": 115, "total_wickets": 4},
        {"match_id": "m2", "innings_number": 1, "is_super_over": False, "powerplay_to": 5.6, "target_overs": None, "legal_deliveries": 120, "total_wickets": 5},
        {"match_id": "m2", "innings_number": 2, "is_super_over": False, "powerplay_to": 4.2, "target_overs": 15.0, "legal_deliveries": 90, "total_wickets": 3},
        {"match_id": "m3", "innings_number": 1, "is_super_over": False, "powerplay_to": 5.6, "target_overs": None, "legal_deliveries": 120, "total_wickets": 7},
        {"match_id": "m3", "innings_number": 2, "is_super_over": False, "powerplay_to": 5.6, "target_overs": 20.0, "legal_deliveries": 120, "total_wickets": 8},
        {"match_id": "m3", "innings_number": 3, "is_super_over": True, "powerplay_to": None, "target_overs": None, "legal_deliveries": 6, "total_wickets": 1},
        {"match_id": "m3", "innings_number": 4, "is_super_over": True, "powerplay_to": None, "target_overs": 1.0, "legal_deliveries": 5, "total_wickets": 0},
        {"match_id": "m4", "innings_number": 1, "is_super_over": False, "powerplay_to": 3.0, "target_overs": None, "legal_deliveries": 30, "total_wickets": 2},
        {"match_id": "m5", "innings_number": 1, "is_super_over": False, "powerplay_to": 4.0, "target_overs": None, "legal_deliveries": 84, "total_wickets": 5},
        {"match_id": "m5", "innings_number": 2, "is_super_over": False, "powerplay_to": 4.0, "target_overs": 14.0, "legal_deliveries": 80, "total_wickets": 3},
        {"match_id": "m6", "innings_number": 1, "is_super_over": False, "powerplay_to": 5.6, "target_overs": None, "legal_deliveries": 120, "total_wickets": 5},
        {"match_id": "m6", "innings_number": 2, "is_super_over": False, "powerplay_to": 5.6, "target_overs": 20.0, "legal_deliveries": 118, "total_wickets": 6},
        {"match_id": "m7", "innings_number": 1, "is_super_over": False, "powerplay_to": 5.6, "target_overs": None, "legal_deliveries": 120, "total_wickets": 4},
        {"match_id": "m7", "innings_number": 2, "is_super_over": False, "powerplay_to": 5.6, "target_overs": 20.0, "legal_deliveries": 110, "total_wickets": 3},
    ])
    deliveries = pd.DataFrame([
        {"match_id": "m1", "innings_number": 1, "delivery_seq": 1, "is_super_over": False},
        {"match_id": "m1", "innings_number": 1, "delivery_seq": 2, "is_super_over": False},
        {"match_id": "m3", "innings_number": 1, "delivery_seq": 1, "is_super_over": False},
        {"match_id": "m3", "innings_number": 3, "delivery_seq": 1, "is_super_over": True},
        {"match_id": "m6", "innings_number": 1, "delivery_seq": 1, "is_super_over": False},
        {"match_id": "m7", "innings_number": 2, "delivery_seq": 1, "is_super_over": False},
    ])
    return matches, innings, deliveries


def test_parse_season_and_date_validation() -> None:
    assert parse_season_start_year("2007/08") == 2007
    assert parse_season_start_year("2024") == 2024
    with pytest.raises(ValueError):
        parse_season_start_year("invalid-season")

    bad_date_df = pd.DataFrame([{"match_id": "x1", "season": "2024", "match_date": "2024-02-30"}])
    with pytest.raises(ValueError, match="invalid match_date"):
        validate_match_dates(bad_date_df)

    null_date_df = pd.DataFrame([{"match_id": "x2", "season": "2024", "match_date": None}])
    with pytest.raises(ValueError, match="null match_date"):
        validate_match_dates(null_date_df)


def test_synthetic_clean_filtering_and_configurable_splits() -> None:
    matches, innings, deliveries = _synthetic_matches_and_innings()

    clean_res = assign_chronological_splits(
        matches,
        innings,
        config=SplitConfig(train_seasons=("2022", "2023"), val_seasons=("2024",), test_seasons=("2025",), clean_decided_only=True),
    )
    # Only m1 (train), m6 (val), m7 (test) are clean completed 20-over decided matches
    assert clean_res.train_match_ids == ("m1",)
    assert clean_res.val_match_ids == ("m6",)
    assert clean_res.test_match_ids == ("m7",)

    # With clean_decided_only=False, D/L (m2), tie (m3), NR (m4), shortened (m5) remain, but Super Over deliveries are still excluded
    all_res = assign_chronological_splits(
        matches,
        innings,
        config=SplitConfig(train_seasons=("2022", "2023"), val_seasons=("2024",), test_seasons=("2025",), clean_decided_only=False),
    )
    assert set(all_res.train_match_ids) == {"m1", "m2", "m3", "m4"}
    deliv_split = split_deliveries_by_match(all_res, deliveries_df=deliveries, exclude_super_over=True)
    assert bool((deliv_split["is_super_over"] == True).any()) is False
    assert set(deliv_split.loc[deliv_split["match_id"] == "m3", "innings_number"]) == {1}


def test_split_integrity_blocks_chronological_and_duplicate_leakage() -> None:
    leaked = pd.DataFrame([
        {"match_id": "a", "season": "2023", "match_date": "2024-05-01", "split": "train"},
        {"match_id": "b", "season": "2024", "match_date": "2024-04-01", "split": "val"},
    ])
    with pytest.raises(ValueError, match="Chronological leakage"):
        validate_split_integrity(leaked)

    dup_mid = pd.DataFrame([
        {"match_id": "a", "season": "2023", "match_date": "2023-04-01", "split": "train"},
        {"match_id": "a", "season": "2024", "match_date": "2024-04-01", "split": "val"},
    ])
    with pytest.raises(ValueError, match="(?i)duplicate match_id"):
        validate_split_integrity(dup_mid)

    with pytest.raises(ValueError, match="mutually disjoint"):
        assign_chronological_splits(
            *_synthetic_matches_and_innings()[:2],
            config=SplitConfig(train_seasons=("2022", "2024"), val_seasons=("2024",), test_seasons=("2025",)),
        )


def test_walk_forward_folds_preserve_strict_past_to_future_order() -> None:
    matches, innings, _ = _synthetic_matches_and_innings()
    folds = build_walk_forward_folds(matches, innings, eval_seasons=("2024", "2025"), clean_decided_only=True)
    assert len(folds) == 2
    assert folds[0].train_match_ids == ("m1",)
    assert folds[0].val_match_ids == ("m6",)
    assert set(folds[1].train_match_ids) == {"m1", "m6"}
    assert folds[1].val_match_ids == ("m7",)


def test_real_ipl_chronological_splits_match_blueprint_and_group_deliveries() -> None:
    res = assign_chronological_splits()
    summary = summarize_splits(res)

    assert summary["total_matches"] == 1185
    assert summary["by_split"]["train"]["matches"] == 977
    assert summary["by_split"]["val"]["matches"] == 70
    assert summary["by_split"]["test"]["matches"] == 138
    assert summary["by_split"]["train"]["max_date"] < summary["by_split"]["val"]["min_date"]
    assert summary["by_split"]["val"]["max_date"] < summary["by_split"]["test"]["min_date"]

    # Check deliveries stay strictly grouped by match_id and exclude Super Overs
    deliv = split_deliveries_by_match(
        res,
        columns=["match_id", "innings_number", "delivery_seq", "is_super_over"],
        exclude_super_over=True,
    )
    assert len(deliv) == 285001
    assert bool((deliv["is_super_over"] == True).any()) is False
    assert deliv.groupby("match_id")["split"].nunique().max() == 1
    assert set(deliv.loc[deliv["split"] == "train", "match_id"]).isdisjoint(
        set(deliv.loc[deliv["split"] == "val", "match_id"])
    )
    assert set(deliv.loc[deliv["split"] == "val", "match_id"]).isdisjoint(
        set(deliv.loc[deliv["split"] == "test", "match_id"])
    )
