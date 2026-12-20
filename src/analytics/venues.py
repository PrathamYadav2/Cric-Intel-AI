"""Format-aware venue scoring, chasing bias, and phase-wise venue analytics."""

from typing import Iterable, Optional
import numpy as np
import pandas as pd

from src.analytics.data_loader import (
    is_universal_scope,
    load_deliveries,
    load_innings,
    load_matches,
    load_venues_lookup,
)
from src.analytics.metrics_config import (
    BOWLER_CREDITED_WICKET_KINDS,
    MIN_VENUE_COMPLETED_MATCHES,
    apply_sample_warning,
    safe_pct,
    safe_ratio,
)

# Explicit rule for a "completed normal match" (preserved for IPL/T20 and extended for ODI/Test)
COMPLETED_NORMAL_MATCH_RULE = (
    "outcome_result != 'no result' AND innings_count >= 2 AND outcome_method != 'D/L' "
    "AND no non-super-over innings with powerplay_to < 5.0 or target_overs < 20.0"
)


def classify_venue_matches(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
) -> pd.DataFrame:
    """Annotate each match with format-aware D/L, shortened, draw, abandoned, and normal flags."""
    m = matches_df.copy()

    # Format-aware shortened detection:
    # - Test_FC: no overs limit, so never flagged as overs-shortened; draws are completed matches
    # - ODI_LA: shortened if powerplay_to < 9.0 or target_overs < 50.0
    # - Hundred (balls_per_over == 5): shortened if powerplay_to < 4.0 or target_overs < 20.0
    # - T20 (default/IPL): shortened if powerplay_to < 5.0 or target_overs < 20.0
    if "format_group" in m.columns:
        fmt_map = m.set_index("match_id")["format_group"].to_dict()
        bpo_map = m.set_index("match_id")["balls_per_over"].to_dict() if "balls_per_over" in m.columns else {}
    else:
        fmt_map = {}
        bpo_map = {}

    inn_with_fmt = innings_df.copy()
    if fmt_map:
        inn_with_fmt["_fg"] = inn_with_fmt["match_id"].map(fmt_map).astype("object").fillna("T20")
    else:
        inn_with_fmt["_fg"] = "T20"
    if bpo_map:
        inn_with_fmt["_bpo"] = inn_with_fmt["match_id"].map(bpo_map).fillna(6)
    else:
        inn_with_fmt["_bpo"] = 6

    pp_thresh = pd.Series(5.0, index=inn_with_fmt.index)
    ov_thresh = pd.Series(20.0, index=inn_with_fmt.index)

    odi_mask = inn_with_fmt["_fg"] == "ODI_LA"
    pp_thresh = pp_thresh.where(~odi_mask, 9.0)
    ov_thresh = ov_thresh.where(~odi_mask, 50.0)

    hun_mask = (inn_with_fmt["_fg"] == "T20") & (inn_with_fmt["_bpo"] == 5)
    pp_thresh = pp_thresh.where(~hun_mask, 4.0)

    non_test_mask = inn_with_fmt["_fg"] != "Test_FC"
    short_inn_mids = set(
        inn_with_fmt.loc[
            non_test_mask
            & (
                (inn_with_fmt["powerplay_to"].notna() & (inn_with_fmt["powerplay_to"] < pp_thresh))
                | (inn_with_fmt["target_overs"].notna() & (inn_with_fmt["target_overs"] < ov_thresh))
            ),
            "match_id",
        ]
    )

    is_test_fc = m["format_group"] == "Test_FC" if "format_group" in m.columns else pd.Series(False, index=m.index)
    m["is_abandoned_no_result"] = (m["outcome_result"] == "no result") | (
        (~is_test_fc & (m["innings_count"] < 2)) | (is_test_fc & (m["innings_count"] < 1))
    )
    m["is_dl"] = m["outcome_method"].isin(["D/L", "VJD"])
    m["is_tie"] = m["outcome_result"] == "tie"
    m["is_draw"] = m["outcome_result"] == "draw"
    m["is_shortened_non_dl"] = m["match_id"].isin(short_inn_mids) & (~m["is_dl"])
    m["is_shortened_any"] = m["match_id"].isin(short_inn_mids) | m["is_dl"]
    m["is_completed_normal_match"] = (~m["is_abandoned_no_result"]) & (~m["is_shortened_any"])
    return m


def compute_venue_stats(
    season: Optional[str | Iterable[str]] = None,
    venue_id: Optional[str] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> pd.DataFrame:
    """Compute canonical venue statistics separating normal completed matches from shortened/D/L/abandoned."""
    universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    match_cols = [
        "match_id",
        "venue_id",
        "toss_decision",
        "winner_team_id",
        "outcome_result",
        "outcome_method",
        "innings_count",
    ]
    if universal:
        match_cols.extend(["format_group", "balls_per_over"])

    matches = load_matches(
        columns=match_cols,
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
    if venue_id is not None:
        matches = matches[matches["venue_id"] == venue_id]
    if matches.empty:
        return pd.DataFrame()

    match_ids = set(matches["match_id"])
    inn = load_innings(
        columns=[
            "match_id",
            "innings_number",
            "batting_team_id",
            "bowling_team_id",
            "powerplay_to",
            "target_overs",
            "total_runs",
        ],
        match_ids=match_ids,
        include_super_over=False,
        universal=universal,
    )

    classified = classify_venue_matches(matches, inn)

    inn1 = inn[inn["innings_number"] == 1][["match_id", "batting_team_id", "total_runs"]].rename(
        columns={"batting_team_id": "bat_first_team_id", "total_runs": "inn1_runs"}
    )
    inn2 = inn[inn["innings_number"] == 2][["match_id", "batting_team_id", "total_runs"]].rename(
        columns={"batting_team_id": "chase_team_id", "total_runs": "inn2_runs"}
    )

    m_enriched = classified.merge(inn1, on="match_id", how="left").merge(inn2, on="match_id", how="left")
    normal_mask = m_enriched["is_completed_normal_match"]
    decided_normal_mask = normal_mask & m_enriched["winner_team_id"].notna()

    m_enriched["normal_inn1_runs"] = m_enriched["inn1_runs"].where(normal_mask)
    m_enriched["normal_inn2_runs"] = m_enriched["inn2_runs"].where(normal_mask)
    m_enriched["normal_decided"] = decided_normal_mask.astype("int32")
    m_enriched["normal_bat_first_win"] = (
        decided_normal_mask & (m_enriched["winner_team_id"] == m_enriched["bat_first_team_id"])
    ).astype("int32")
    m_enriched["normal_chase_win"] = (
        decided_normal_mask & (m_enriched["winner_team_id"] == m_enriched["chase_team_id"])
    ).astype("int32")
    m_enriched["toss_bat"] = (m_enriched["toss_decision"] == "bat").astype("int32")
    m_enriched["toss_field"] = (m_enriched["toss_decision"] == "field").astype("int32")

    grouped = m_enriched.groupby("venue_id", sort=False).agg(
        total_matches=("match_id", "count"),
        completed_normal_matches=("is_completed_normal_match", "sum"),
        decided_normal_matches=("normal_decided", "sum"),
        tied_matches=("is_tie", "sum"),
        drawn_matches=("is_draw", "sum"),
        dl_matches=("is_dl", "sum"),
        shortened_non_dl_matches=("is_shortened_non_dl", "sum"),
        shortened_any_matches=("is_shortened_any", "sum"),
        abandoned_no_result_matches=("is_abandoned_no_result", "sum"),
        bat_first_wins=("normal_bat_first_win", "sum"),
        chase_wins=("normal_chase_win", "sum"),
        avg_1st_innings_score=("normal_inn1_runs", "mean"),
        avg_2nd_innings_score=("normal_inn2_runs", "mean"),
        toss_bat_count=("toss_bat", "sum"),
        toss_field_count=("toss_field", "sum"),
    )

    result = grouped.reset_index()
    for col in (
        "completed_normal_matches",
        "decided_normal_matches",
        "tied_matches",
        "drawn_matches",
        "dl_matches",
        "shortened_non_dl_matches",
        "shortened_any_matches",
        "abandoned_no_result_matches",
        "bat_first_wins",
        "chase_wins",
        "toss_bat_count",
        "toss_field_count",
    ):
        result[col] = result[col].astype("int64")

    result["avg_1st_innings_score"] = result["avg_1st_innings_score"].round(2)
    result["avg_2nd_innings_score"] = result["avg_2nd_innings_score"].round(2)
    result["bat_first_win_pct"] = safe_pct(result["bat_first_wins"], result["decided_normal_matches"])
    result["chase_win_pct"] = safe_pct(result["chase_wins"], result["decided_normal_matches"])
    result["toss_bat_pct"] = safe_pct(result["toss_bat_count"], result["total_matches"])
    result["toss_field_pct"] = safe_pct(result["toss_field_count"], result["total_matches"])

    venues = load_venues_lookup(universal=universal)[["venue_id", "canonical_venue_name", "unique_name"]]
    result = result.merge(venues, on="venue_id", how="left")

    result = apply_sample_warning(
        result,
        result["completed_normal_matches"] < MIN_VENUE_COMPLETED_MATCHES,
        f"Low sample size (<{MIN_VENUE_COMPLETED_MATCHES} completed normal matches)",
    )
    return result.sort_values(["total_matches", "completed_normal_matches"], ascending=[False, False]).reset_index(
        drop=True
    )


def compute_venue_phase_stats(
    venue_id: Optional[str] = None,
    season: Optional[str | Iterable[str]] = None,
    scope: Optional[str] = None,
    canonical_format: Optional[str | Iterable[str]] = None,
    format_group: Optional[str | Iterable[str]] = None,
    gender: Optional[str | Iterable[str]] = None,
    competition: Optional[str | Iterable[str]] = None,
    competition_tier: Optional[str | Iterable[str]] = None,
    team_type: Optional[str | Iterable[str]] = None,
    include_domestic: Optional[bool] = None,
) -> pd.DataFrame:
    """Compute phase-wise scoring and wicket rates across completed normal matches at venues."""
    universal = is_universal_scope(
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    match_cols = ["match_id", "venue_id", "outcome_result", "outcome_method", "innings_count"]
    if universal:
        match_cols.extend(["format_group", "balls_per_over"])

    matches = load_matches(
        columns=match_cols,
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
    if venue_id is not None:
        matches = matches[matches["venue_id"] == venue_id]
    if matches.empty:
        return pd.DataFrame()

    inn = load_innings(
        columns=["match_id", "powerplay_to", "target_overs"],
        match_ids=set(matches["match_id"]),
        include_super_over=False,
        universal=universal,
    )
    classified = classify_venue_matches(matches, inn)
    normal_mids = set(classified.loc[classified["is_completed_normal_match"], "match_id"])
    if not normal_mids:
        return pd.DataFrame()

    deliv = load_deliveries(
        columns=["match_id", "phase", "runs_total", "is_legal_delivery", "is_wicket", "wicket_kind"],
        season=season,
        venue_id=venue_id,
        include_super_over=False,
        scope=scope,
        canonical_format=canonical_format,
        format_group=format_group,
        gender=gender,
        competition=competition,
        competition_tier=competition_tier,
        team_type=team_type,
        include_domestic=include_domestic,
    )
    deliv = deliv[deliv["match_id"].isin(normal_mids)]
    if deliv.empty:
        return pd.DataFrame()

    merge_cols = ["match_id", "venue_id"] + (["balls_per_over"] if "balls_per_over" in matches.columns else [])
    deliv = deliv.merge(matches[merge_cols], on="match_id", how="left")
    bpo_series = (
        deliv["balls_per_over"].fillna(6).astype("float64")
        if "balls_per_over" in deliv.columns
        else pd.Series(6.0, index=deliv.index, dtype="float64")
    )
    is_legal_arr = deliv["is_legal_delivery"].astype("int32")
    deliv = deliv.assign(
        is_legal=is_legal_arr,
        _decimal_over_frac=np.where(is_legal_arr > 0, 1.0 / bpo_series, 0.0),
        is_bowler_wkt=(
            deliv["is_wicket"] & deliv["wicket_kind"].isin(BOWLER_CREDITED_WICKET_KINDS)
        ).astype("int32"),
        is_wkt=deliv["is_wicket"].astype("int32"),
    )
    agg = deliv.groupby(["venue_id", "phase"], sort=False).agg(
        matches_count=("match_id", "nunique"),
        legal_balls=("is_legal", "sum"),
        decimal_overs=("_decimal_over_frac", "sum"),
        runs=("runs_total", "sum"),
        wickets=("is_wkt", "sum"),
        bowler_wickets=("is_bowler_wkt", "sum"),
    ).reset_index()

    agg["run_rate"] = safe_ratio(agg["runs"], agg["decimal_overs"])
    agg = agg.drop(columns=["decimal_overs"])
    agg["balls_per_wicket"] = safe_ratio(agg["legal_balls"], agg["wickets"])

    venues = load_venues_lookup(universal=universal)[["venue_id", "canonical_venue_name"]]
    agg = agg.merge(venues, on="venue_id", how="left")
    return apply_sample_warning(
        agg,
        agg["matches_count"] < MIN_VENUE_COMPLETED_MATCHES,
        f"Low sample size (<{MIN_VENUE_COMPLETED_MATCHES} completed normal matches)",
    ).sort_values(["matches_count", "venue_id", "phase"], ascending=[False, True, True]).reset_index(drop=True)
