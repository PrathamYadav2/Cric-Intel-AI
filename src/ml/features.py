"""Leakage-free causal feature pipeline for IPL score, win probability, and chase modelling."""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from src.analytics.metrics_config import MIN_VENUE_COMPLETED_MATCHES
from src.config.paths import PROCESSED_TABLES
from src.ml.splits import (
    classify_modelling_matches,
    parse_season_start_year,
    validate_match_dates,
)

# Forbidden post-match / outcome columns that must NEVER appear in model input features `X`
FORBIDDEN_FEATURE_COLUMNS: frozenset[str] = frozenset({
    "winner_team_id",
    "raw_winner",
    "win_by_runs",
    "win_by_wickets",
    "outcome_result",
    "outcome_method",
    "eliminator_team_id",
    "raw_eliminator",
    "player_of_match_id",
    "raw_player_of_match",
    "is_match_winner",
    "innings_total_runs",
    "innings_total_wickets",
    "innings_legal_deliveries",
    "final_total_runs",
    "chase_won",
    "batting_first_won",
})

# Core non-nullable live scoreboard state features (valid at any delivery checkpoint >= 0)
LIVE_STATE_FEATURE_COLUMNS: tuple[str, ...] = (
    "innings_number",
    "is_chase",
    "current_runs",
    "legal_balls_completed",
    "overs_completed_decimal",
    "wickets_lost",
    "balls_remaining",
    "wickets_in_hand",
    "runs_last_3_overs",
    "runs_last_5_overs",
    "wickets_last_5_overs",
    "season_start_year",
    "is_impact_player_era",
)

# Features legitimately nullable when `legal_balls_completed == 0`
RATE_FEATURE_COLUMNS: tuple[str, ...] = (
    "current_run_rate",
    "recent_3ov_run_rate",
    "recent_5ov_run_rate",
)

# Chase-only features: must be NaN in 1st innings or whenever no target exists
CHASE_FEATURE_COLUMNS: tuple[str, ...] = (
    "target_runs",
    "runs_remaining",
    "required_run_rate",
    "run_rate_diff",
)

# Causal historical priors computed strictly from matches with `match_date < current_match_date`
ALL_HISTORICAL_PRIOR_COLUMNS: tuple[str, ...] = (
    "venue_prior_matches",
    "venue_hist_inn1_avg",
    "venue_hist_chase_win_rate",
    "batting_team_prior_matches",
    "batting_team_hist_win_rate",
    "batting_team_hist_rr",
    "bowling_team_prior_matches",
    "bowling_team_hist_win_rate",
    "bowling_team_hist_econ",
)


class FeatureValidationError(ValueError):
    """Raised when feature validation or leakage safeguards fail."""


def _shrunk_rate(
    entity_sum: pd.Series,
    entity_count: pd.Series,
    prior_mean: pd.Series,
    prior_weight: float,
) -> pd.Series:
    """Compute empirical Bayes shrunk mean; returns NaN where `prior_mean` is unavailable."""
    out = np.where(
        prior_mean.notna(),
        (entity_sum + prior_weight * prior_mean) / (entity_count + prior_weight),
        np.nan,
    )
    return pd.Series(out, index=entity_sum.index, dtype="float64")


def _compute_daily_shifted_cumsum(
    daily_df: pd.DataFrame,
    group_col: Optional[str],
    date_col: str,
    value_cols: list[str],
    prefix: str,
) -> pd.DataFrame:
    """Aggregate by (group_col, date_col), shift strictly to previous dates (`< match_date`), and track cutoff."""
    sorted_df = daily_df.sort_values(
        [group_col, date_col] if group_col else [date_col],
        kind="mergesort",
    ).copy()

    # Track the latest historical date whose data contributed to each row (strictly < current date)
    if group_col is None:
        sorted_df[f"{prefix}_cutoff_date"] = sorted_df[date_col].shift(1)
        for col in value_cols:
            sorted_df[f"{prefix}_{col}"] = sorted_df[col].cumsum().shift(1, fill_value=0.0)
        keep = [date_col, f"{prefix}_cutoff_date"] + [f"{prefix}_{col}" for col in value_cols]
        return sorted_df[keep]

    grp = sorted_df.groupby(group_col, sort=False)
    sorted_df[f"{prefix}_cutoff_date"] = grp[date_col].shift(1)
    for col in value_cols:
        sorted_df[f"{prefix}_{col}"] = (
            grp[col]
            .cumsum()
            .groupby(sorted_df[group_col], sort=False)
            .shift(1)
            .fillna(0.0)
        )
    keep = [group_col, date_col, f"{prefix}_cutoff_date"] + [f"{prefix}_{col}" for col in value_cols]
    return sorted_df[keep]


def compute_causal_historical_priors(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
    match_teams_df: pd.DataFrame,
    venue_prior_weight: float = float(MIN_VENUE_COMPLETED_MATCHES),
    team_prior_weight: float = 10.0,
) -> pd.DataFrame:
    """Compute per-match historical venue & team priors strictly from matches with `match_date < current_match_date`."""
    validated_m = validate_match_dates(matches_df)
    classified = classify_modelling_matches(validated_m, innings_df)

    normal_inn = innings_df[innings_df["is_super_over"] == False].copy()
    inn1 = normal_inn[normal_inn["innings_number"] == 1][
        ["match_id", "batting_team_id", "bowling_team_id", "total_runs", "legal_deliveries"]
    ].rename(
        columns={
            "batting_team_id": "inn1_batting_team_id",
            "bowling_team_id": "inn1_bowling_team_id",
            "total_runs": "inn1_runs",
            "legal_deliveries": "inn1_legal_balls",
        }
    )
    inn2 = normal_inn[normal_inn["innings_number"] == 2][
        ["match_id", "batting_team_id", "bowling_team_id", "total_runs", "legal_deliveries"]
    ].rename(
        columns={
            "batting_team_id": "inn2_batting_team_id",
            "bowling_team_id": "inn2_bowling_team_id",
            "total_runs": "inn2_runs",
            "legal_deliveries": "inn2_legal_balls",
        }
    )

    m = classified.merge(inn1, on="match_id", how="left").merge(inn2, on="match_id", how="left")
    m = m.sort_values(["match_date_dt", "match_id"], kind="mergesort").reset_index(drop=True)

    # Clean eligibility flags for historical statistics (never include abandoned/D/L/shortened noise in par scores)
    m["_hist_inn1_flag"] = m["is_clean_1st_innings_target"].astype("float64")
    m["_hist_inn1_runs"] = np.where(m["is_clean_1st_innings_target"], m["inn1_runs"].fillna(0.0), 0.0)
    m["_hist_decided_flag"] = m["is_clean_decided_match"].astype("float64")
    m["_hist_chase_win_flag"] = np.where(
        m["is_clean_decided_match"] & (m["inn2_batting_team_id"] == m["winner_team_id"]),
        1.0,
        0.0,
    )

    # 1. Global causal baseline per distinct match_date (`< match_date`)
    daily_global = (
        m.groupby("match_date_dt", as_index=False)
        .agg(
            inn1_cnt=("_hist_inn1_flag", "sum"),
            inn1_runs=("_hist_inn1_runs", "sum"),
            dec_cnt=("_hist_decided_flag", "sum"),
            chase_wins=("_hist_chase_win_flag", "sum"),
        )
    )
    global_priors = _compute_daily_shifted_cumsum(
        daily_global,
        group_col=None,
        date_col="match_date_dt",
        value_cols=["inn1_cnt", "inn1_runs", "dec_cnt", "chase_wins"],
        prefix="g",
    )
    global_priors["global_prior_inn1_avg"] = np.where(
        global_priors["g_inn1_cnt"] > 0,
        global_priors["g_inn1_runs"] / global_priors["g_inn1_cnt"],
        np.nan,
    )
    global_priors["global_prior_chase_win_rate"] = np.where(
        global_priors["g_dec_cnt"] > 0,
        global_priors["g_chase_wins"] / global_priors["g_dec_cnt"],
        np.nan,
    )

    # 2. Venue causal priors (`< match_date`, doubleheaders isolated by aggregating per match_date first)
    daily_venue = (
        m.groupby(["venue_id", "match_date_dt"], as_index=False)
        .agg(
            inn1_cnt=("_hist_inn1_flag", "sum"),
            inn1_runs=("_hist_inn1_runs", "sum"),
            dec_cnt=("_hist_decided_flag", "sum"),
            chase_wins=("_hist_chase_win_flag", "sum"),
        )
    )
    venue_priors = _compute_daily_shifted_cumsum(
        daily_venue,
        group_col="venue_id",
        date_col="match_date_dt",
        value_cols=["inn1_cnt", "inn1_runs", "dec_cnt", "chase_wins"],
        prefix="v",
    )

    # 3. Team causal priors (`< match_date`) from normal innings & clean decided match outcomes
    mt = match_teams_df[["match_id", "team_id", "is_match_winner"]].merge(
        m[["match_id", "match_date_dt", "is_clean_decided_match", "is_completed_normal_match"]],
        on="match_id",
        how="inner",
    )
    mt["_team_dec_cnt"] = mt["is_clean_decided_match"].astype("float64")
    mt["_team_dec_win"] = np.where(
        mt["is_clean_decided_match"] & mt["is_match_winner"],
        1.0,
        0.0,
    )

    # Normal innings runs & legal balls batted / bowled per team-match
    inn_clean = normal_inn.merge(
        m[["match_id", "match_date_dt", "is_abandoned_no_result"]],
        on="match_id",
        how="inner",
    )
    inn_clean = inn_clean[~inn_clean["is_abandoned_no_result"]].copy()

    bat_inn = (
        inn_clean.groupby(["match_id", "batting_team_id"], as_index=False)
        .agg(bat_runs=("total_runs", "sum"), bat_balls=("legal_deliveries", "sum"))
        .rename(columns={"batting_team_id": "team_id"})
    )
    bowl_inn = (
        inn_clean.groupby(["match_id", "bowling_team_id"], as_index=False)
        .agg(bowl_runs=("total_runs", "sum"), bowl_balls=("legal_deliveries", "sum"))
        .rename(columns={"bowling_team_id": "team_id"})
    )

    team_match = (
        mt.merge(bat_inn, on=["match_id", "team_id"], how="left")
        .merge(bowl_inn, on=["match_id", "team_id"], how="left")
    )
    for col in ("bat_runs", "bat_balls", "bowl_runs", "bowl_balls"):
        team_match[col] = team_match[col].fillna(0.0).astype("float64")

    # Global team-level baseline run rate & economy (`< match_date`)
    daily_league_rates = (
        team_match.groupby("match_date_dt", as_index=False)
        .agg(
            bat_runs=("bat_runs", "sum"),
            bat_balls=("bat_balls", "sum"),
            bowl_runs=("bowl_runs", "sum"),
            bowl_balls=("bowl_balls", "sum"),
        )
    )
    league_rate_priors = _compute_daily_shifted_cumsum(
        daily_league_rates,
        group_col=None,
        date_col="match_date_dt",
        value_cols=["bat_runs", "bat_balls", "bowl_runs", "bowl_balls"],
        prefix="lr",
    )
    league_rate_priors["global_prior_rr"] = np.where(
        league_rate_priors["lr_bat_balls"] > 0,
        (league_rate_priors["lr_bat_runs"] * 6.0) / league_rate_priors["lr_bat_balls"],
        np.nan,
    )
    league_rate_priors["global_prior_econ"] = np.where(
        league_rate_priors["lr_bowl_balls"] > 0,
        (league_rate_priors["lr_bowl_runs"] * 6.0) / league_rate_priors["lr_bowl_balls"],
        np.nan,
    )

    daily_team = (
        team_match.groupby(["team_id", "match_date_dt"], as_index=False)
        .agg(
            dec_cnt=("_team_dec_cnt", "sum"),
            dec_win=("_team_dec_win", "sum"),
            bat_runs=("bat_runs", "sum"),
            bat_balls=("bat_balls", "sum"),
            bowl_runs=("bowl_runs", "sum"),
            bowl_balls=("bowl_balls", "sum"),
        )
    )
    team_priors = _compute_daily_shifted_cumsum(
        daily_team,
        group_col="team_id",
        date_col="match_date_dt",
        value_cols=["dec_cnt", "dec_win", "bat_runs", "bat_balls", "bowl_runs", "bowl_balls"],
        prefix="t",
    ).merge(league_rate_priors[["match_date_dt", "global_prior_rr", "global_prior_econ"]], on="match_date_dt", how="left")

    # Neutral win-rate prior is 0.5 whenever league history exists (`global_prior_rr` non-null)
    neutral_win_prior = pd.Series(
        np.where(team_priors["global_prior_rr"].notna(), 0.5, np.nan),
        index=team_priors.index,
        dtype="float64",
    )
    team_priors["team_prior_matches"] = team_priors["t_dec_cnt"].astype("int32")
    team_priors["team_hist_win_rate"] = _shrunk_rate(
        team_priors["t_dec_win"], team_priors["t_dec_cnt"], neutral_win_prior, team_prior_weight
    )

    # Convert ball-volume priors into match-equivalent shrinkage (`~110` balls ~ 1 match, weight = `team_prior_weight * 110`)
    ball_prior_weight = team_prior_weight * 110.0
    team_priors["team_hist_rr"] = np.where(
        team_priors["global_prior_rr"].notna(),
        (team_priors["t_bat_runs"] * 6.0 + ball_prior_weight * team_priors["global_prior_rr"])
        / (team_priors["t_bat_balls"] + ball_prior_weight),
        np.nan,
    )
    team_priors["team_hist_econ"] = np.where(
        team_priors["global_prior_econ"].notna(),
        (team_priors["t_bowl_runs"] * 6.0 + ball_prior_weight * team_priors["global_prior_econ"])
        / (team_priors["t_bowl_balls"] + ball_prior_weight),
        np.nan,
    )

    # Combine match-level venue + global priors
    out = m[["match_id", "match_date", "match_date_dt", "season", "season_start_year", "venue_id", "inn1_batting_team_id", "inn1_bowling_team_id"]].copy()
    out = out.merge(global_priors[["match_date_dt", "g_cutoff_date", "global_prior_inn1_avg", "global_prior_chase_win_rate"]], on="match_date_dt", how="left")
    out = out.merge(venue_priors[["venue_id", "match_date_dt", "v_cutoff_date", "v_inn1_cnt", "v_inn1_runs", "v_dec_cnt", "v_chase_wins"]], on=["venue_id", "match_date_dt"], how="left")

    out["venue_prior_matches"] = out["v_dec_cnt"].fillna(0).astype("int32")
    out["venue_hist_inn1_avg"] = _shrunk_rate(
        out["v_inn1_runs"], out["v_inn1_cnt"], out["global_prior_inn1_avg"], venue_prior_weight
    )
    out["venue_hist_chase_win_rate"] = _shrunk_rate(
        out["v_chase_wins"], out["v_dec_cnt"], out["global_prior_chase_win_rate"], venue_prior_weight
    )

    # Verify strict `< match_date` cutoff timestamps across global & venue priors
    for cutoff_col in ("g_cutoff_date", "v_cutoff_date"):
        non_null = out[cutoff_col].notna()
        if bool((out.loc[non_null, cutoff_col] >= out.loc[non_null, "match_date_dt"]).any()):
            raise FeatureValidationError(f"Causal violation in {cutoff_col}: historical cutoff >= match_date_dt.")

    out = out.rename(columns={"g_cutoff_date": "historical_cutoff_max_date"})

    keep_cols = [
        "match_id",
        "match_date",
        "match_date_dt",
        "season",
        "season_start_year",
        "venue_id",
        "historical_cutoff_max_date",
        "global_prior_inn1_avg",
        "global_prior_chase_win_rate",
        "venue_prior_matches",
        "venue_hist_inn1_avg",
        "venue_hist_chase_win_rate",
    ]
    match_priors = out[keep_cols].copy()

    # Validate team prior cutoffs strictly `< match_date`
    non_null_tc = team_priors["t_cutoff_date"].notna()
    if bool((team_priors.loc[non_null_tc, "t_cutoff_date"] >= team_priors.loc[non_null_tc, "match_date_dt"]).any()):
        raise FeatureValidationError("Causal violation in team_priors: t_cutoff_date >= match_date_dt.")

    match_priors.attrs["team_priors"] = team_priors[
        [
            "team_id",
            "match_date_dt",
            "t_cutoff_date",
            "team_prior_matches",
            "team_hist_win_rate",
            "team_hist_rr",
            "team_hist_econ",
        ]
    ].copy()
    return match_priors


def _attach_innings_team_priors(
    df: pd.DataFrame,
    team_priors: pd.DataFrame,
    batting_team_col: str = "batting_team_id",
    bowling_team_col: str = "bowling_team_id",
) -> pd.DataFrame:
    """Join causal batting and bowling team priors strictly on `(team_id, match_date_dt)`."""
    bat_ren = team_priors.rename(
        columns={
            "team_id": batting_team_col,
            "t_cutoff_date": "batting_team_cutoff_date",
            "team_prior_matches": "batting_team_prior_matches",
            "team_hist_win_rate": "batting_team_hist_win_rate",
            "team_hist_rr": "batting_team_hist_rr",
            "team_hist_econ": "batting_team_hist_unused_econ",
        }
    ).drop(columns=["batting_team_hist_unused_econ"])

    bowl_ren = team_priors.rename(
        columns={
            "team_id": bowling_team_col,
            "t_cutoff_date": "bowling_team_cutoff_date",
            "team_prior_matches": "bowling_team_prior_matches",
            "team_hist_win_rate": "bowling_team_hist_win_rate",
            "team_hist_rr": "bowling_team_hist_unused_rr",
            "team_hist_econ": "bowling_team_hist_econ",
        }
    ).drop(columns=["bowling_team_hist_unused_rr"])

    out = df.merge(bat_ren, on=[batting_team_col, "match_date_dt"], how="left")
    out = out.merge(bowl_ren, on=[bowling_team_col, "match_date_dt"], how="left")
    out["batting_team_prior_matches"] = out["batting_team_prior_matches"].fillna(0).astype("int32")
    out["bowling_team_prior_matches"] = out["bowling_team_prior_matches"].fillna(0).astype("int32")
    return out


def build_match_level_features(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
    match_teams_df: pd.DataFrame,
    target_innings_number: int = 1,
) -> pd.DataFrame:
    """Build leakage-free pre-match features and targets (`total_runs`, `batting_first_won`, `chase_won`)."""
    if target_innings_number not in (1, 2):
        raise ValueError(f"target_innings_number must be 1 or 2, got {target_innings_number}.")

    priors = compute_causal_historical_priors(matches_df, innings_df, match_teams_df)
    team_priors = priors.attrs["team_priors"]

    normal_inn = innings_df[innings_df["is_super_over"] == False]
    target_inn = normal_inn[normal_inn["innings_number"] == target_innings_number][
        ["match_id", "batting_team_id", "bowling_team_id", "total_runs", "target_runs"]
    ].copy()

    classified = classify_modelling_matches(validate_match_dates(matches_df), innings_df)
    base = priors.merge(
        classified[
            [
                "match_id",
                "toss_winner_team_id",
                "toss_decision",
                "winner_team_id",
                "is_clean_decided_match",
                "is_clean_1st_innings_target",
            ]
        ],
        on="match_id",
        how="inner",
    ).merge(target_inn, on="match_id", how="inner")

    base = _attach_innings_team_priors(base, team_priors)
    base["is_impact_player_era"] = (base["season_start_year"] >= 2023).astype("int8")
    base["batting_team_won_toss"] = (base["toss_winner_team_id"] == base["batting_team_id"]).astype("int8")
    base["toss_elected_field"] = (base["toss_decision"] == "field").astype("int8")

    # Targets kept explicitly named & separated from feature columns
    base["target_innings_runs"] = base["total_runs"].astype("int32")
    base["target_batting_team_won"] = np.where(
        base["winner_team_id"].notna(),
        (base["batting_team_id"] == base["winner_team_id"]).astype("float64"),
        np.nan,
    )
    if target_innings_number == 1:
        base["target_runs"] = np.nan

    return base.drop(columns=["total_runs", "winner_team_id"]).reset_index(drop=True)


def _compute_innings_causal_states(grp: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly pre-delivery scoreboard & rolling 3/5-over features inside one normal innings."""
    # Sort deterministically by delivery_seq so state at row k reflects strictly deliveries < k
    g = grp.sort_values("delivery_seq", kind="mergesort").copy()

    runs = g["runs_total"].to_numpy(dtype="int32")
    legal = g["is_legal_delivery"].to_numpy(dtype="int32")
    wickets = (
        g["is_wicket"].to_numpy(dtype="bool")
        & (g["wicket_kind"].fillna("").to_numpy() != "retired hurt")
    ).astype("int32")

    if bool((runs < 0).any()):
        raise FeatureValidationError("Negative runs_total encountered in deliveries.")

    n = len(g)
    # Pre-delivery cumulative totals (strictly deliveries before current delivery k)
    cum_runs_incl = np.cumsum(runs, dtype="int32")
    cum_legal_incl = np.cumsum(legal, dtype="int32")
    cum_wkts_incl = np.cumsum(wickets, dtype="int32")

    runs_before = np.empty(n, dtype="int32")
    legal_before = np.empty(n, dtype="int32")
    wkts_before = np.empty(n, dtype="int32")

    runs_before[0] = 0
    legal_before[0] = 0
    wkts_before[0] = 0
    if n > 1:
        runs_before[1:] = cum_runs_incl[:-1]
        legal_before[1:] = cum_legal_incl[:-1]
        wkts_before[1:] = cum_wkts_incl[:-1]

    if bool((legal_before > 120).any()):
        raise FeatureValidationError("legal_balls_completed exceeds 120 in normal 20-over innings.")
    if bool((wkts_before < 0).any()) or bool((wkts_before > 10).any()):
        raise FeatureValidationError("wickets_lost out of valid [0, 10] bounds.")

    # Lookup cumulative runs/wickets indexed by completed legal ball count L in [0..total_legal]
    # Note: multiple deliveries can share the same L when wides/no-balls occur; we index by the
    # score & wickets immediately after the L-th legal delivery completed (before extras on L+1).
    total_legal = int(cum_legal_incl[-1]) if n > 0 else 0
    runs_at_legal = np.zeros(total_legal + 1, dtype="int32")
    wkts_at_legal = np.zeros(total_legal + 1, dtype="int32")
    legal_positions = np.flatnonzero(legal == 1)
    if len(legal_positions) > 0:
        runs_at_legal[1:] = cum_runs_incl[legal_positions]
        wkts_at_legal[1:] = cum_wkts_incl[legal_positions]

    idx_3ov = np.maximum(0, legal_before - 18)
    idx_5ov = np.maximum(0, legal_before - 30)
    runs_last_3ov = runs_before - runs_at_legal[idx_3ov]
    runs_last_5ov = runs_before - runs_at_legal[idx_5ov]
    wkts_last_5ov = wkts_before - wkts_at_legal[idx_5ov]

    overs_last_3ov = np.minimum(legal_before, 18).astype("float64") / 6.0
    overs_last_5ov = np.minimum(legal_before, 30).astype("float64") / 6.0
    overs_before = legal_before.astype("float64") / 6.0

    # No arbitrary 0.0 fill when 0 legal balls completed
    crr = np.where(legal_before > 0, runs_before.astype("float64") / np.maximum(overs_before, 1e-9), np.nan)
    rr_3ov = np.where(legal_before > 0, runs_last_3ov.astype("float64") / np.maximum(overs_last_3ov, 1e-9), np.nan)
    rr_5ov = np.where(legal_before > 0, runs_last_5ov.astype("float64") / np.maximum(overs_last_5ov, 1e-9), np.nan)

    g["current_runs"] = runs_before
    g["legal_balls_completed"] = legal_before
    g["overs_completed_decimal"] = (legal_before // 6).astype("float64") + (legal_before % 6).astype("float64") * 0.1
    g["wickets_lost"] = wkts_before
    g["balls_remaining"] = np.maximum(0, 120 - legal_before).astype("int32")
    g["wickets_in_hand"] = np.maximum(0, 10 - wkts_before).astype("int32")
    g["runs_last_3_overs"] = runs_last_3ov.astype("int32")
    g["runs_last_5_overs"] = runs_last_5ov.astype("int32")
    g["wickets_last_5_overs"] = wkts_last_5ov.astype("int32")
    g["current_run_rate"] = crr
    g["recent_3ov_run_rate"] = rr_3ov
    g["recent_5ov_run_rate"] = rr_5ov
    return g


def build_delivery_state_features(
    matches_df: pd.DataFrame,
    innings_df: pd.DataFrame,
    match_teams_df: pd.DataFrame,
    deliveries_df: pd.DataFrame,
    exclude_super_over: bool = True,
    clean_decided_only: bool = True,
    innings_filter: Optional[int] = None,
) -> pd.DataFrame:
    """Build leakage-free ball-by-ball state features strictly prior to each delivery."""
    if innings_filter is not None and innings_filter not in (1, 2):
        raise ValueError(f"innings_filter must be None, 1, or 2; got {innings_filter}.")

    d = deliveries_df.copy()
    if exclude_super_over:
        d = d[d["is_super_over"] == False].copy()
    if bool((d["is_super_over"] == True).any()) and exclude_super_over:
        raise FeatureValidationError("Super Over deliveries present when exclude_super_over=True.")

    if innings_filter is not None:
        d = d[d["innings_number"] == innings_filter].copy()
    else:
        d = d[d["innings_number"].isin([1, 2])].copy()

    priors = compute_causal_historical_priors(matches_df, innings_df, match_teams_df)
    team_priors = priors.attrs["team_priors"]

    classified = classify_modelling_matches(validate_match_dates(matches_df), innings_df)
    if clean_decided_only:
        eligible_ids = set(classified.loc[classified["is_clean_decided_match"], "match_id"])
        d = d[d["match_id"].isin(eligible_ids)].copy()

    # Join match metadata & innings target/team metadata (strictly keeping targets separate!)
    norm_inn = innings_df[innings_df["is_super_over"] == False][
        ["innings_id", "match_id", "innings_number", "batting_team_id", "bowling_team_id", "target_runs", "total_runs"]
    ].rename(columns={"total_runs": "final_total_runs"})

    m_outcomes = classified[["match_id", "winner_team_id"]].copy()

    joined = (
        d.merge(
            priors[
                [
                    "match_id",
                    "match_date",
                    "match_date_dt",
                    "season",
                    "season_start_year",
                    "venue_id",
                    "historical_cutoff_max_date",
                    "global_prior_inn1_avg",
                    "global_prior_chase_win_rate",
                    "venue_prior_matches",
                    "venue_hist_inn1_avg",
                    "venue_hist_chase_win_rate",
                ]
            ],
            on="match_id",
            how="inner",
        )
        .merge(norm_inn, on=["innings_id", "match_id", "innings_number"], how="inner")
        .merge(m_outcomes, on="match_id", how="inner")
    )

    joined = joined.sort_values(
        ["match_date_dt", "match_id", "innings_number", "delivery_seq"],
        kind="mergesort",
    ).reset_index(drop=True)

    # Compute strictly causal per-innings scoreboard & rolling 3/5-over state
    state_frames = [
        _compute_innings_causal_states(grp)
        for _, grp in joined.groupby(["match_id", "innings_number"], sort=False)
    ]
    if not state_frames:
        return joined.iloc[0:0].copy()

    state_df = pd.concat(state_frames, ignore_index=True)

    # Attach causal batting/bowling team priors
    state_df = _attach_innings_team_priors(state_df, team_priors)
    state_df["is_chase"] = (state_df["innings_number"] == 2).astype("int8")
    state_df["is_impact_player_era"] = (state_df["season_start_year"] >= 2023).astype("int8")

    # Chase-specific features: explicitly NaN when innings == 1 or target_runs is missing
    has_target = (state_df["innings_number"] == 2) & state_df["target_runs"].notna()
    state_df["target_runs"] = np.where(has_target, state_df["target_runs"].astype("float64"), np.nan)
    state_df["runs_remaining"] = np.where(
        has_target,
        state_df["target_runs"] - state_df["current_runs"].astype("float64"),
        np.nan,
    )
    can_calc_rrr = has_target & (state_df["balls_remaining"] > 0)
    state_df["required_run_rate"] = np.where(
        can_calc_rrr,
        (state_df["runs_remaining"] * 6.0) / np.maximum(state_df["balls_remaining"].astype("float64"), 1.0),
        np.nan,
    )
    state_df["run_rate_diff"] = np.where(
        can_calc_rrr & state_df["current_run_rate"].notna(),
        state_df["current_run_rate"] - state_df["required_run_rate"],
        np.nan,
    )

    # Separate target labels explicitly
    state_df["target_batting_team_won"] = np.where(
        state_df["winner_team_id"].notna(),
        (state_df["batting_team_id"] == state_df["winner_team_id"]).astype("float64"),
        np.nan,
    )
    state_df["target_chase_won"] = np.where(
        state_df["innings_number"] == 2,
        state_df["target_batting_team_won"],
        np.nan,
    )
    state_df["target_final_innings_runs"] = state_df["final_total_runs"].astype("int32")

    return state_df.drop(columns=["winner_team_id", "final_total_runs"]).reset_index(drop=True)


def validate_feature_frame(
    df: pd.DataFrame,
    feature_cols: list[str] | tuple[str, ...],
    target_col: Optional[str] = None,
    allow_null_cols: Optional[set[str]] = None,
) -> None:
    """Validate feature integrity: separation from targets, no infinities, valid ranges, and explicit nulls."""
    feature_set = set(feature_cols)
    if target_col is not None and target_col in feature_set:
        raise FeatureValidationError(f"Target column {target_col!r} leaked into feature columns.")

    forbidden_overlap = sorted(feature_set & FORBIDDEN_FEATURE_COLUMNS)
    if forbidden_overlap:
        raise FeatureValidationError(f"Forbidden post-match columns found in features: {forbidden_overlap}")

    missing_cols = [c for c in feature_cols if c not in df.columns]
    if missing_cols:
        raise FeatureValidationError(f"Requested feature columns missing from frame: {missing_cols}")

    allowed_nulls = set(allow_null_cols) if allow_null_cols is not None else (
        set(RATE_FEATURE_COLUMNS) | set(CHASE_FEATURE_COLUMNS) | set(ALL_HISTORICAL_PRIOR_COLUMNS)
    )

    for col in feature_cols:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s):
            arr = s.to_numpy(dtype="float64")
            if bool(np.isinf(arr).any()):
                raise FeatureValidationError(f"Infinite values detected in feature column {col!r}.")
        if col not in allowed_nulls and bool(s.isna().any()):
            raise FeatureValidationError(f"Unexpected null values in non-nullable feature column {col!r}.")

    # Domain range invariants
    if "current_runs" in df.columns and bool((df["current_runs"] < 0).any()):
        raise FeatureValidationError("Negative current_runs detected.")
    if "wickets_lost" in df.columns:
        if bool(((df["wickets_lost"] < 0) | (df["wickets_lost"] > 10)).any()):
            raise FeatureValidationError("wickets_lost outside valid [0, 10] bounds.")
    if "legal_balls_completed" in df.columns:
        if bool(((df["legal_balls_completed"] < 0) | (df["legal_balls_completed"] > 120)).any()):
            raise FeatureValidationError("legal_balls_completed outside valid [0, 120] bounds.")
    if "overs_completed_decimal" in df.columns:
        overs = df["overs_completed_decimal"]
        if bool(((overs < 0.0) | (overs > 20.0)).any()):
            raise FeatureValidationError("overs_completed_decimal outside [0.0, 20.0].")

    # Verify chase columns are strictly NaN when no target exists (e.g., 1st innings)
    if {"innings_number", "required_run_rate", "target_runs"}.issubset(df.columns):
        no_target_mask = (df["innings_number"] == 1) | df["target_runs"].isna()
        if bool(df.loc[no_target_mask, "required_run_rate"].notna().any()):
            raise FeatureValidationError("required_run_rate must be NaN when no target_runs exists.")

    # Verify causal timestamp boundary when present
    if {"historical_cutoff_max_date", "match_date_dt"}.issubset(df.columns):
        mask = df["historical_cutoff_max_date"].notna()
        if bool((df.loc[mask, "historical_cutoff_max_date"] >= df.loc[mask, "match_date_dt"]).any()):
            raise FeatureValidationError("Historical cutoff timestamp >= match_date_dt.")


def extract_features_and_target(
    df: pd.DataFrame,
    feature_cols: list[str] | tuple[str, ...],
    target_col: str,
    allow_null_cols: Optional[set[str]] = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Validate separation and return cleanly copied `(X, y)` pair."""
    validate_feature_frame(df, feature_cols, target_col=target_col, allow_null_cols=allow_null_cols)
    if target_col not in df.columns:
        raise FeatureValidationError(f"Target column {target_col!r} not found in DataFrame.")
    return df[list(feature_cols)].copy(), df[target_col].copy()


def load_causal_feature_inputs(
    columns_deliveries: Optional[list[str]] = None,
    exclude_super_over: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load column-pruned Parquet inputs (`matches`, `innings`, `match_teams`, `deliveries`) cleanly."""
    matches = pd.read_parquet(PROCESSED_TABLES["matches"])
    innings = pd.read_parquet(
        PROCESSED_TABLES["innings"],
        filters=[("is_super_over", "==", False)] if exclude_super_over else None,
    )
    match_teams = pd.read_parquet(
        PROCESSED_TABLES["match_teams"],
        columns=["match_id", "team_id", "team_order", "is_toss_winner", "is_match_winner"],
    )
    deliv_cols = columns_deliveries or [
        "delivery_id",
        "match_id",
        "innings_id",
        "innings_number",
        "over_number",
        "ball_in_over",
        "delivery_seq",
        "phase",
        "is_super_over",
        "batter_id",
        "bowler_id",
        "runs_batter",
        "runs_extras",
        "runs_total",
        "is_legal_delivery",
        "is_wicket",
        "wicket_kind",
    ]
    deliveries = pd.read_parquet(
        PROCESSED_TABLES["deliveries"],
        columns=list(dict.fromkeys(deliv_cols)),
        filters=[("is_super_over", "==", False)] if exclude_super_over else None,
    )
    return matches, innings, match_teams, deliveries
