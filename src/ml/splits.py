"""Leakage-safe match-grouped chronological split builder for IPL predictive modelling."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Optional

import pandas as pd

from src.config.paths import PROCESSED_TABLES

DEFAULT_TRAIN_SEASONS: tuple[str, ...] = (
    "2007/08",
    "2009",
    "2009/10",
    "2011",
    "2012",
    "2013",
    "2014",
    "2015",
    "2016",
    "2017",
    "2018",
    "2019",
    "2020/21",
    "2021",
    "2022",
    "2023",
)
DEFAULT_VAL_SEASONS: tuple[str, ...] = ("2024",)
DEFAULT_TEST_SEASONS: tuple[str, ...] = ("2025", "2026")

_SEASON_YEAR_RE = re.compile(r"^\s*(\d{4})(?:/\d{2,4})?\s*$")


@dataclass(frozen=True)
class SplitConfig:
    """Configuration defining chronological train, validation, and hold-out test boundaries."""

    train_seasons: tuple[str, ...] = DEFAULT_TRAIN_SEASONS
    val_seasons: tuple[str, ...] = DEFAULT_VAL_SEASONS
    test_seasons: tuple[str, ...] = DEFAULT_TEST_SEASONS
    clean_decided_only: bool = True
    exclude_super_over: bool = True


@dataclass(frozen=True)
class ChronologicalSplitResult:
    """Container holding split-tagged match metadata and optional deliveries."""

    matches: pd.DataFrame
    train_match_ids: tuple[str, ...]
    val_match_ids: tuple[str, ...]
    test_match_ids: tuple[str, ...]
    deliveries: Optional[pd.DataFrame] = None


def parse_season_start_year(season: object) -> int:
    """Parse canonical IPL season string (e.g. '2007/08', '2024') into integer start year."""
    if season is None or pd.isna(season):
        raise ValueError("Season value cannot be missing or null.")
    match = _SEASON_YEAR_RE.match(str(season))
    if not match:
        raise ValueError(f"Invalid season format: {season!r}")
    return int(match.group(1))


def validate_match_dates(matches_df: pd.DataFrame) -> pd.DataFrame:
    """Validate match_id uniqueness and strict ISO parseability of match_date without silent coercion."""
    required = {"match_id", "match_date", "season"}
    missing_cols = sorted(required - set(matches_df.columns))
    if missing_cols:
        raise ValueError(f"matches_df missing required columns: {missing_cols}")

    out = matches_df.copy()
    if out["match_id"].isna().any():
        raise ValueError("matches_df contains null match_id values.")
    if out["match_id"].duplicated().any():
        dupes = out.loc[out["match_id"].duplicated(), "match_id"].tolist()[:5]
        raise ValueError(f"matches_df contains duplicate match_id values: {dupes}")

    if out["match_date"].isna().any():
        bad_ids = out.loc[out["match_date"].isna(), "match_id"].tolist()[:5]
        raise ValueError(f"matches_df contains null match_date values for match_ids: {bad_ids}")

    # Strict parsing rejects invalid dates like '2024-02-30' or empty strings
    raw_dates = out["match_date"].astype(str).str.strip()
    if (raw_dates == "").any():
        raise ValueError("matches_df contains blank match_date values.")

    try:
        parsed_dates = pd.to_datetime(raw_dates, format="%Y-%m-%d", errors="raise")
    except ValueError as exc:
        raise ValueError(f"matches_df contains invalid match_date format (expected YYYY-MM-DD): {exc}") from exc

    out["match_date_dt"] = parsed_dates
    out["season_start_year"] = out["season"].map(parse_season_start_year).astype("int32")
    return out


def classify_modelling_matches(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
) -> pd.DataFrame:
    """Annotate matches with explicit D/L, shortened, tie, no-result, and clean modelling flags."""
    req_m = {"match_id", "outcome_result", "outcome_method", "innings_count", "winner_team_id"}
    missing_m = sorted(req_m - set(matches_df.columns))
    if missing_m:
        raise ValueError(f"matches_df missing required columns for classification: {missing_m}")

    req_i = {"match_id", "innings_number", "is_super_over", "powerplay_to", "target_overs", "legal_deliveries", "total_wickets"}
    missing_i = sorted(req_i - set(innings_df.columns))
    if missing_i:
        raise ValueError(f"innings_df missing required columns for classification: {missing_i}")

    normal_inn = innings_df[innings_df["is_super_over"] == False]
    short_inn_mids = set(
        normal_inn.loc[
            (normal_inn["powerplay_to"].notna() & (normal_inn["powerplay_to"] < 5.0))
            | (normal_inn["target_overs"].notna() & (normal_inn["target_overs"] < 20.0)),
            "match_id",
        ]
    )

    inn1 = normal_inn[normal_inn["innings_number"] == 1][
        ["match_id", "legal_deliveries", "total_wickets"]
    ].rename(
        columns={
            "legal_deliveries": "inn1_legal_deliveries",
            "total_wickets": "inn1_total_wickets",
        }
    )

    m = matches_df.copy()
    if "inn1_legal_deliveries" in m.columns or "inn1_total_wickets" in m.columns:
        m = m.drop(columns=[c for c in ("inn1_legal_deliveries", "inn1_total_wickets") if c in m.columns])
    m = m.merge(inn1, on="match_id", how="left")

    m["is_abandoned_no_result"] = (m["outcome_result"] == "no result") | (m["innings_count"] < 2)
    m["is_dl"] = m["outcome_method"] == "D/L"
    m["is_tie"] = m["outcome_result"] == "tie"
    m["is_shortened_non_dl"] = m["match_id"].isin(short_inn_mids) & (~m["is_dl"])
    m["is_shortened_any"] = m["match_id"].isin(short_inn_mids) | m["is_dl"]
    m["is_completed_normal_match"] = (~m["is_abandoned_no_result"]) & (~m["is_shortened_any"])
    m["is_clean_decided_match"] = (
        m["is_completed_normal_match"] & (~m["is_tie"]) & m["winner_team_id"].notna()
    )
    m["is_clean_1st_innings_target"] = (
        (~m["is_dl"])
        & (m["outcome_result"] != "no result")
        & ((m["inn1_legal_deliveries"] == 120) | (m["inn1_total_wickets"] == 10))
    )
    return m


def validate_split_integrity(matches_with_splits: pd.DataFrame) -> None:
    """Verify zero duplicate match_ids across splits and strict chronological ordering."""
    if "split" not in matches_with_splits.columns:
        raise ValueError("matches_with_splits missing 'split' column.")
    if "match_date_dt" not in matches_with_splits.columns:
        matches_with_splits = validate_match_dates(matches_with_splits)

    if matches_with_splits["match_id"].duplicated().any():
        dupes = matches_with_splits.loc[matches_with_splits["match_id"].duplicated(), "match_id"].tolist()[:5]
        raise ValueError(f"Duplicate match_id detected across split table: {dupes}")

    split_sets: dict[str, set[str]] = {}
    date_bounds: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for split_name in ("train", "val", "test"):
        sub = matches_with_splits[matches_with_splits["split"] == split_name]
        if sub.empty:
            continue
        split_sets[split_name] = set(sub["match_id"])
        date_bounds[split_name] = (sub["match_date_dt"].min(), sub["match_date_dt"].max())

    # Check pairwise disjointness explicitly
    names = list(split_sets.keys())
    for idx_a, name_a in enumerate(names):
        for name_b in names[idx_a + 1 :]:
            overlap = split_sets[name_a] & split_sets[name_b]
            if overlap:
                raise ValueError(f"Match IDs leaked between {name_a} and {name_b}: {sorted(overlap)[:5]}")

    # Check chronological boundary ordering: train < val < test
    ordered_pairs = [("train", "val"), ("val", "test"), ("train", "test")]
    for earlier, later in ordered_pairs:
        if earlier in date_bounds and later in date_bounds:
            max_earlier = date_bounds[earlier][1]
            min_later = date_bounds[later][0]
            if max_earlier >= min_later:
                raise ValueError(
                    f"Chronological leakage detected: max({earlier}.match_date)={max_earlier.date()} "
                    f">= min({later}.match_date)={min_later.date()}"
                )


def assign_chronological_splits(
    matches_df: Optional[pd.DataFrame] = None,
    innings_df: Optional[pd.DataFrame] = None,
    config: SplitConfig = SplitConfig(),
) -> ChronologicalSplitResult:
    """Assign each eligible match deterministically to train, val, or test by season."""
    if matches_df is None:
        matches_df = pd.read_parquet(PROCESSED_TABLES["matches"])
    if innings_df is None:
        innings_df = pd.read_parquet(PROCESSED_TABLES["innings"])

    validated = validate_match_dates(matches_df)
    classified = classify_modelling_matches(validated, innings_df)

    # Check config season disjointness
    train_set = set(config.train_seasons)
    val_set = set(config.val_seasons)
    test_set = set(config.test_seasons)
    if (train_set & val_set) or (train_set & test_set) or (val_set & test_set):
        raise ValueError("SplitConfig season sets must be mutually disjoint.")

    pool = classified[classified["is_clean_decided_match"]].copy() if config.clean_decided_only else classified.copy()

    def _map_split(season_val: str) -> Optional[str]:
        if season_val in train_set:
            return "train"
        if season_val in val_set:
            return "val"
        if season_val in test_set:
            return "test"
        return None

    pool["split"] = pool["season"].astype(str).map(_map_split)
    pool = pool[pool["split"].notna()].copy()

    # Sort strictly chronologically by (match_date_dt, match_id)
    pool = pool.sort_values(["match_date_dt", "match_id"], kind="mergesort").reset_index(drop=True)

    validate_split_integrity(pool)

    train_ids = tuple(pool.loc[pool["split"] == "train", "match_id"].tolist())
    val_ids = tuple(pool.loc[pool["split"] == "val", "match_id"].tolist())
    test_ids = tuple(pool.loc[pool["split"] == "test", "match_id"].tolist())

    return ChronologicalSplitResult(
        matches=pool,
        train_match_ids=train_ids,
        val_match_ids=val_ids,
        test_match_ids=test_ids,
        deliveries=None,
    )


def split_deliveries_by_match(
    split_result: ChronologicalSplitResult,
    deliveries_df: Optional[pd.DataFrame] = None,
    columns: Optional[list[str]] = None,
    exclude_super_over: bool = True,
) -> pd.DataFrame:
    """Attach split label to deliveries strictly via match_id, keeping each match intact."""
    matches_meta = split_result.matches[["match_id", "split", "season", "match_date", "match_date_dt"]]
    match_ids = matches_meta["match_id"].tolist()

    if deliveries_df is None:
        filters: list[tuple[str, str, object]] = [("match_id", "in", match_ids)]
        if exclude_super_over:
            filters.append(("is_super_over", "==", False))
        req_cols = list(dict.fromkeys(columns)) if columns is not None else None
        if req_cols is not None:
            for required in ("match_id", "innings_number", "delivery_seq", "is_super_over"):
                if required not in req_cols:
                    req_cols.append(required)
        deliveries = pd.read_parquet(PROCESSED_TABLES["deliveries"], columns=req_cols, filters=filters)
    else:
        deliveries = deliveries_df[deliveries_df["match_id"].isin(set(match_ids))].copy()
        if exclude_super_over and "is_super_over" in deliveries.columns:
            deliveries = deliveries[deliveries["is_super_over"] == False].copy()

    if exclude_super_over and "is_super_over" in deliveries.columns and bool((deliveries["is_super_over"] == True).any()):
        raise ValueError("Super Over deliveries remained after Super Over exclusion filter.")

    merged = deliveries.merge(matches_meta, on="match_id", how="inner")

    # Verify every match_id maps to exactly one split
    split_nunique = merged.groupby("match_id")["split"].nunique()
    if bool((split_nunique > 1).any()):
        raise ValueError("A match_id spans multiple splits in split_deliveries_by_match.")

    merged = merged.sort_values(
        ["match_date_dt", "match_id", "innings_number", "delivery_seq"],
        kind="mergesort",
    ).reset_index(drop=True)
    return merged


def build_walk_forward_folds(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
    eval_seasons: Iterable[str] = ("2020/21", "2021", "2022", "2023", "2024"),
    clean_decided_only: bool = True,
) -> list[ChronologicalSplitResult]:
    """Generate expanding-window chronological folds where train strictly precedes each eval season."""
    validated = validate_match_dates(matches_df)
    season_order = (
        validated.groupby("season", as_index=False)["match_date_dt"]
        .min()
        .sort_values("match_date_dt")
    )
    ordered_seasons = season_order["season"].tolist()

    folds: list[ChronologicalSplitResult] = []
    for target_season in eval_seasons:
        if target_season not in ordered_seasons:
            raise ValueError(f"Evaluation season {target_season!r} not found in matches_df.")
        idx = ordered_seasons.index(target_season)
        prior_seasons = tuple(ordered_seasons[:idx])
        if not prior_seasons:
            raise ValueError(f"No prior seasons available before {target_season!r}.")
        fold_cfg = SplitConfig(
            train_seasons=prior_seasons,
            val_seasons=(target_season,),
            test_seasons=(),
            clean_decided_only=clean_decided_only,
        )
        folds.append(assign_chronological_splits(validated, innings_df, config=fold_cfg))
    return folds


def summarize_splits(split_result: ChronologicalSplitResult) -> dict[str, object]:
    """Return structured match and season counts across train, val, and test splits."""
    m = split_result.matches
    by_split = (
        m.groupby("split", sort=False)
        .agg(
            matches=("match_id", "count"),
            min_date=("match_date", "min"),
            max_date=("match_date", "max"),
            seasons=("season", "nunique"),
        )
        .to_dict(orient="index")
    )
    by_season = (
        m.groupby(["split", "season"], sort=False)["match_id"]
        .count()
        .reset_index(name="matches")
        .to_dict(orient="records")
    )
    return {
        "total_matches": int(len(m)),
        "by_split": by_split,
        "by_season": by_season,
    }
