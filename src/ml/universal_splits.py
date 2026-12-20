"""Format-aware chronological split builder for Universal multi-format predictive modelling."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from src.config.paths import UNIVERSAL_TABLES
from src.ml.splits import validate_match_dates, validate_split_integrity

DEFAULT_TRAIN_MAX_DATE = "2023-12-31"
DEFAULT_VAL_START_DATE = "2024-01-01"
DEFAULT_VAL_END_DATE = "2024-12-31"
DEFAULT_TEST_START_DATE = "2025-01-01"


@dataclass(frozen=True)
class UniversalSplitConfig:
    """Strict calendar-date chronological boundaries across multi-format seasons."""

    train_max_date: str = DEFAULT_TRAIN_MAX_DATE
    val_start_date: str = DEFAULT_VAL_START_DATE
    val_end_date: str = DEFAULT_VAL_END_DATE
    test_start_date: str = DEFAULT_TEST_START_DATE


def classify_universal_modelling_matches(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
) -> pd.DataFrame:
    """Annotate universal matches with format-aware modelling eligibility flags."""
    validated = validate_match_dates(matches_df)
    normal_inn = innings_df[innings_df["is_super_over"] == False].copy()

    # Format-aware shortened-innings thresholds
    fmt_map = validated.set_index("match_id")["format_group"].to_dict()
    bpo_map = validated.set_index("match_id")["balls_per_over"].to_dict()

    inn_fg = normal_inn["match_id"].map(fmt_map).fillna("T20")
    inn_bpo = normal_inn["match_id"].map(bpo_map).fillna(6)

    pp_thresh = np.where(inn_fg == "ODI_LA", 9.0, np.where(inn_bpo == 5, 4.0, 5.0))
    ov_thresh = np.where(inn_fg == "ODI_LA", 50.0, 20.0)
    non_test = inn_fg != "Test_FC"

    short_inn_mids = set(
        normal_inn.loc[
            non_test
            & (
                (normal_inn["powerplay_to"].notna() & (normal_inn["powerplay_to"] < pp_thresh))
                | (normal_inn["target_overs"].notna() & (normal_inn["target_overs"] < ov_thresh))
            ),
            "match_id",
        ]
    )

    inn1 = normal_inn[normal_inn["innings_number"] == 1][
        ["match_id", "legal_deliveries", "total_wickets", "is_declared"]
    ].rename(
        columns={
            "legal_deliveries": "inn1_legal_deliveries",
            "total_wickets": "inn1_total_wickets",
            "is_declared": "inn1_is_declared",
        }
    )

    m = validated.merge(inn1, on="match_id", how="left")
    is_test_fc = m["format_group"] == "Test_FC"

    m["is_abandoned_no_result"] = (m["outcome_result"] == "no result") | (
        (~is_test_fc & (m["innings_count"] < 2)) | (is_test_fc & (m["innings_count"] < 1))
    )
    m["is_dl"] = m["outcome_method"].isin(["D/L", "VJD"])
    m["is_tie"] = m["outcome_result"] == "tie"
    m["is_draw"] = m["outcome_result"] == "draw"
    m["is_shortened_non_dl"] = m["match_id"].isin(short_inn_mids) & (~m["is_dl"]) & (~is_test_fc)
    m["is_shortened_any"] = (m["match_id"].isin(short_inn_mids) | m["is_dl"]) & (~is_test_fc)
    m["is_completed_normal_match"] = (~m["is_abandoned_no_result"]) & (~m["is_shortened_any"])

    # Clean decided limited-overs match (win/loss only, excludes ties/NR/D/L/shortened)
    m["is_clean_limited_decided"] = (
        (~is_test_fc)
        & m["is_completed_normal_match"]
        & (~m["is_tie"])
        & m["winner_team_id"].notna()
    )

    # Clean Test/FC match (includes draws alongside wins/losses; excludes ties & no-results)
    m["is_clean_test_outcome"] = (
        is_test_fc
        & (~m["is_abandoned_no_result"])
        & (~m["is_tie"])
        & (m["is_draw"] | m["winner_team_id"].notna())
    )

    # Clean 1st-innings score target:
    # - Limited-overs: non-D/L, non-NR, non-shortened full-overs or all-out
    # - Test_FC: non-NR, completed 1st innings (all-out 10 wickets or declared or innings >= 2)
    expected_full_balls = np.where(
        m["format_group"] == "ODI_LA",
        300,
        np.where(m["balls_per_over"] == 5, 100, 120),
    )
    m["is_clean_1st_innings_target"] = np.where(
        is_test_fc,
        (~m["is_abandoned_no_result"])
        & (
            (m["inn1_total_wickets"] == 10)
            | (m["inn1_is_declared"] == True)
            | (m["innings_count"] >= 2)
        ),
        (~m["is_dl"])
        & (~m["is_shortened_non_dl"])
        & (m["outcome_result"] != "no result")
        & (
            (m["inn1_legal_deliveries"] >= expected_full_balls)
            | (m["inn1_total_wickets"] == 10)
        ),
    )
    return m


def assign_universal_chronological_splits(
    format_group: str,
    gender: str,
    matches_df: Optional[pd.DataFrame] = None,
    innings_df: Optional[pd.DataFrame] = None,
    config: UniversalSplitConfig = UniversalSplitConfig(),
) -> pd.DataFrame:
    """Assign each match in `(format_group, gender)` deterministically to train, val, or test."""
    if matches_df is None:
        matches_df = pd.read_parquet(
            UNIVERSAL_TABLES["matches"],
            filters=[("format_group", "==", format_group), ("gender", "==", gender)],
        )
    else:
        matches_df = matches_df[
            (matches_df["format_group"] == format_group) & (matches_df["gender"] == gender)
        ].copy()

    if innings_df is None:
        mids = matches_df["match_id"].tolist()
        innings_df = pd.read_parquet(
            UNIVERSAL_TABLES["innings"],
            filters=[("match_id", "in", mids)] if len(mids) <= 5000 else None,
        )
        if len(mids) > 5000:
            innings_df = innings_df[innings_df["match_id"].isin(set(mids))].copy()

    classified = classify_universal_modelling_matches(matches_df, innings_df)

    train_max = pd.Timestamp(config.train_max_date)
    val_start = pd.Timestamp(config.val_start_date)
    val_end = pd.Timestamp(config.val_end_date)
    test_start = pd.Timestamp(config.test_start_date)

    if not (train_max < val_start <= val_end < test_start):
        raise ValueError("Chronological split dates must satisfy train_max < val_start <= val_end < test_start.")

    dt = classified["match_date_dt"]
    classified["split"] = np.where(
        dt <= train_max,
        "train",
        np.where((dt >= val_start) & (dt <= val_end), "val", np.where(dt >= test_start, "test", None)),
    )
    classified = classified[classified["split"].notna()].copy()
    classified = classified.sort_values(["match_date_dt", "match_id"], kind="mergesort").reset_index(drop=True)
    validate_split_integrity(classified)
    return classified
