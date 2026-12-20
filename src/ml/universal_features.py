"""Format-aware, leakage-free causal feature engineering across Test, ODI, T20I, T20, and Hundred."""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from src.analytics.metrics_config import MIN_VENUE_COMPLETED_MATCHES, NON_DISMISSAL_WICKET_KINDS
from src.config.paths import UNIVERSAL_TABLES
from src.ml.features import FeatureValidationError, _compute_daily_shifted_cumsum, _shrunk_rate
from src.ml.universal_splits import assign_universal_chronological_splits

LIMITED_SCORE_FEATURES: tuple[str, ...] = (
    "current_runs",
    "balls_completed",
    "balls_remaining",
    "progress_frac",
    "wickets_lost",
    "wickets_in_hand",
    "current_run_rate",
    "recent_3ov_run_rate",
    "recent_5ov_run_rate",
    "wickets_last_5_overs",
    "venue_hist_inn1_avg",
    "batting_team_hist_rr",
    "bowling_team_hist_econ",
    "batting_team_hist_win_rate",
    "bowling_team_hist_win_rate",
    "batting_team_recent5_win_rate",
    "bowling_team_recent5_win_rate",
    "is_hundred",
    "is_international",
    "is_major_franchise",
    "is_modern_era",
)

LIMITED_CHASE_FEATURES: tuple[str, ...] = (
    "target_runs",
    "runs_remaining",
    "balls_completed",
    "balls_remaining",
    "progress_frac",
    "wickets_lost",
    "wickets_in_hand",
    "current_run_rate",
    "required_run_rate",
    "run_rate_diff",
    "recent_3ov_run_rate",
    "recent_5ov_run_rate",
    "wickets_last_5_overs",
    "rr_pressure_x_wickets",
    "venue_hist_chase_win_rate",
    "batting_team_hist_win_rate",
    "bowling_team_hist_win_rate",
    "batting_team_recent5_win_rate",
    "bowling_team_recent5_win_rate",
    "h2h_team_win_rate",
    "is_hundred",
    "is_international",
    "is_major_franchise",
    "is_modern_era",
)

LIMITED_INN1_WIN_FEATURES: tuple[str, ...] = (
    "current_runs",
    "balls_completed",
    "balls_remaining",
    "progress_frac",
    "wickets_lost",
    "wickets_in_hand",
    "current_run_rate",
    "recent_5ov_run_rate",
    "projected_score_delta_vs_par",
    "venue_hist_chase_win_rate",
    "batting_team_hist_win_rate",
    "bowling_team_hist_win_rate",
    "batting_team_recent5_win_rate",
    "bowling_team_recent5_win_rate",
    "h2h_team_win_rate",
    "toss_elected_field",
    "is_hundred",
    "is_international",
    "is_modern_era",
)

TEST_SCORE_FEATURES: tuple[str, ...] = (
    "current_runs",
    "balls_completed",
    "wickets_lost",
    "wickets_in_hand",
    "current_run_rate",
    "recent_5ov_run_rate",
    "venue_hist_inn1_avg",
    "batting_team_hist_rr",
    "bowling_team_hist_econ",
    "batting_team_hist_win_rate",
    "bowling_team_hist_win_rate",
    "is_international",
    "is_modern_era",
)

TEST_OUTCOME_FEATURES: tuple[str, ...] = (
    "innings_number",
    "is_team1_batting",
    "team1_lead",
    "current_runs",
    "balls_completed",
    "match_balls_elapsed",
    "wickets_lost",
    "wickets_in_hand",
    "current_run_rate",
    "venue_hist_draw_rate",
    "venue_hist_inn1_avg",
    "team1_hist_win_rate",
    "team2_hist_win_rate",
    "team1_recent5_win_rate",
    "team2_recent5_win_rate",
    "h2h_team1_win_rate",
    "is_international",
    "is_modern_era",
)


def compute_universal_causal_priors(
    classified_matches: pd.DataFrame,
    innings_df: pd.DataFrame,
    match_teams_df: pd.DataFrame,
    venue_prior_weight: float = float(MIN_VENUE_COMPLETED_MATCHES),
    team_prior_weight: float = 10.0,
    h2h_prior_weight: float = 5.0,
) -> pd.DataFrame:
    """Compute strictly `< match_date` venue, team, recent-5 form, and H2H priors for a cohort."""
    m = classified_matches.sort_values(["match_date_dt", "match_id"], kind="mergesort").reset_index(drop=True)
    is_test_fc = bool((m["format_group"] == "Test_FC").all()) if not m.empty else False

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
        ["match_id", "batting_team_id"]
    ].rename(columns={"batting_team_id": "inn2_batting_team_id"})

    m = m.merge(inn1, on="match_id", how="left").merge(inn2, on="match_id", how="left")

    decided_col = "is_clean_test_outcome" if is_test_fc else "is_clean_limited_decided"
    m["_hist_inn1_flag"] = m["is_clean_1st_innings_target"].astype("float64")
    m["_hist_inn1_runs"] = np.where(m["is_clean_1st_innings_target"], m["inn1_runs"].fillna(0.0), 0.0)
    m["_hist_decided_flag"] = m[decided_col].astype("float64")
    m["_hist_chase_win_flag"] = np.where(
        (not is_test_fc) & m[decided_col] & (m["inn2_batting_team_id"] == m["winner_team_id"]),
        1.0,
        0.0,
    )
    m["_hist_draw_flag"] = np.where(
        is_test_fc & m[decided_col] & m["is_draw"],
        1.0,
        0.0,
    )

    # 1. Global daily shifted priors
    daily_global = m.groupby("match_date_dt", as_index=False).agg(
        inn1_cnt=("_hist_inn1_flag", "sum"),
        inn1_runs=("_hist_inn1_runs", "sum"),
        dec_cnt=("_hist_decided_flag", "sum"),
        chase_wins=("_hist_chase_win_flag", "sum"),
        draws=("_hist_draw_flag", "sum"),
    )
    global_priors = _compute_daily_shifted_cumsum(
        daily_global,
        group_col=None,
        date_col="match_date_dt",
        value_cols=["inn1_cnt", "inn1_runs", "dec_cnt", "chase_wins", "draws"],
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
    global_priors["global_prior_draw_rate"] = np.where(
        global_priors["g_dec_cnt"] > 0,
        global_priors["g_draws"] / global_priors["g_dec_cnt"],
        np.nan,
    )

    # 2. Venue daily shifted priors
    daily_venue = m.groupby(["venue_id", "match_date_dt"], as_index=False).agg(
        inn1_cnt=("_hist_inn1_flag", "sum"),
        inn1_runs=("_hist_inn1_runs", "sum"),
        dec_cnt=("_hist_decided_flag", "sum"),
        chase_wins=("_hist_chase_win_flag", "sum"),
        draws=("_hist_draw_flag", "sum"),
    )
    venue_priors = _compute_daily_shifted_cumsum(
        daily_venue,
        group_col="venue_id",
        date_col="match_date_dt",
        value_cols=["inn1_cnt", "inn1_runs", "dec_cnt", "chase_wins", "draws"],
        prefix="v",
    )

    # 3. Team daily shifted priors + rolling recent-5 win rate
    mt = match_teams_df[["match_id", "team_id", "is_match_winner"]].merge(
        m[["match_id", "match_date_dt", decided_col, "is_draw"]],
        on="match_id",
        how="inner",
    )
    # For win rate: in Test, win=1.0, draw=0.5, loss=0.0; in limited overs, win=1.0, loss=0.0
    mt["_team_dec_cnt"] = mt[decided_col].astype("float64")
    mt["_team_win_pts"] = np.where(
        mt[decided_col] & mt["is_match_winner"],
        1.0,
        np.where(is_test_fc & mt[decided_col] & mt["is_draw"], 0.5, 0.0),
    )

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

    daily_league_rates = team_match.groupby("match_date_dt", as_index=False).agg(
        bat_runs=("bat_runs", "sum"),
        bat_balls=("bat_balls", "sum"),
        bowl_runs=("bowl_runs", "sum"),
        bowl_balls=("bowl_balls", "sum"),
    )
    lr_priors = _compute_daily_shifted_cumsum(
        daily_league_rates,
        group_col=None,
        date_col="match_date_dt",
        value_cols=["bat_runs", "bat_balls", "bowl_runs", "bowl_balls"],
        prefix="lr",
    )
    lr_priors["global_prior_rr"] = np.where(
        lr_priors["lr_bat_balls"] > 0, (lr_priors["lr_bat_runs"] * 6.0) / lr_priors["lr_bat_balls"], np.nan
    )
    lr_priors["global_prior_econ"] = np.where(
        lr_priors["lr_bowl_balls"] > 0, (lr_priors["lr_bowl_runs"] * 6.0) / lr_priors["lr_bowl_balls"], np.nan
    )

    daily_team = team_match.groupby(["team_id", "match_date_dt"], as_index=False).agg(
        dec_cnt=("_team_dec_cnt", "sum"),
        win_pts=("_team_win_pts", "sum"),
        bat_runs=("bat_runs", "sum"),
        bat_balls=("bat_balls", "sum"),
        bowl_runs=("bowl_runs", "sum"),
        bowl_balls=("bowl_balls", "sum"),
    )
    team_priors = _compute_daily_shifted_cumsum(
        daily_team,
        group_col="team_id",
        date_col="match_date_dt",
        value_cols=["dec_cnt", "win_pts", "bat_runs", "bat_balls", "bowl_runs", "bowl_balls"],
        prefix="t",
    ).merge(lr_priors[["match_date_dt", "global_prior_rr", "global_prior_econ"]], on="match_date_dt", how="left")

    # Recent 5-date form (`< match_date`) shrunk gently with weight 3
    daily_team_sorted = daily_team.sort_values(["team_id", "match_date_dt"], kind="mergesort")
    grp_dt = daily_team_sorted.groupby("team_id", sort=False)
    r5_wins = grp_dt["win_pts"].transform(lambda s: s.shift(1).rolling(5, min_periods=1).sum()).fillna(0.0)
    r5_cnt = grp_dt["dec_cnt"].transform(lambda s: s.shift(1).rolling(5, min_periods=1).sum()).fillna(0.0)
    team_priors["team_recent5_win_rate"] = np.where(
        team_priors["global_prior_rr"].notna(),
        (r5_wins + 3.0 * 0.5) / (r5_cnt + 3.0),
        np.nan,
    )

    neutral_win = pd.Series(
        np.where(team_priors["global_prior_rr"].notna(), 0.5, np.nan),
        index=team_priors.index,
        dtype="float64",
    )
    team_priors["team_prior_matches"] = team_priors["t_dec_cnt"].astype("int32")
    team_priors["team_hist_win_rate"] = _shrunk_rate(
        team_priors["t_win_pts"], team_priors["t_dec_cnt"], neutral_win, team_prior_weight
    )
    ball_weight = team_prior_weight * (300.0 if is_test_fc else 120.0)
    team_priors["team_hist_rr"] = np.where(
        team_priors["global_prior_rr"].notna(),
        (team_priors["t_bat_runs"] * 6.0 + ball_weight * team_priors["global_prior_rr"])
        / (team_priors["t_bat_balls"] + ball_weight),
        np.nan,
    )
    team_priors["team_hist_econ"] = np.where(
        team_priors["global_prior_econ"].notna(),
        (team_priors["t_bowl_runs"] * 6.0 + ball_weight * team_priors["global_prior_econ"])
        / (team_priors["t_bowl_balls"] + ball_weight),
        np.nan,
    )

    # 4. Causal Head-to-Head priors (`< match_date`) keyed by ordered pair `(pair_lo, pair_hi)`
    h2h_base = m[
        [
            "match_id",
            "match_date_dt",
            "inn1_batting_team_id",
            "inn1_bowling_team_id",
            "winner_team_id",
            decided_col,
            "is_draw",
        ]
    ].dropna(subset=["inn1_batting_team_id", "inn1_bowling_team_id"]).copy()
    t_a = h2h_base["inn1_batting_team_id"].astype(str)
    t_b = h2h_base["inn1_bowling_team_id"].astype(str)
    h2h_base["pair_lo"] = np.where(t_a <= t_b, t_a, t_b)
    h2h_base["pair_hi"] = np.where(t_a <= t_b, t_b, t_a)
    h2h_base["pair_key"] = h2h_base["pair_lo"] + "||" + h2h_base["pair_hi"]
    h2h_base["_dec"] = h2h_base[decided_col].astype("float64")
    h2h_base["_lo_pts"] = np.where(
        h2h_base[decided_col] & (h2h_base["winner_team_id"] == h2h_base["pair_lo"]),
        1.0,
        np.where(is_test_fc & h2h_base[decided_col] & h2h_base["is_draw"], 0.5, 0.0),
    )

    daily_h2h = h2h_base.groupby(["pair_key", "match_date_dt"], as_index=False).agg(
        dec=("_dec", "sum"),
        lo_pts=("_lo_pts", "sum"),
    )
    h2h_priors = _compute_daily_shifted_cumsum(
        daily_h2h,
        group_col="pair_key",
        date_col="match_date_dt",
        value_cols=["dec", "lo_pts"],
        prefix="h",
    )
    h2h_base = h2h_base.merge(h2h_priors, on=["pair_key", "match_date_dt"], how="left")
    lo_is_team1 = h2h_base["inn1_batting_team_id"] == h2h_base["pair_lo"]
    team1_h2h_pts = np.where(lo_is_team1, h2h_base["h_lo_pts"], h2h_base["h_dec"] - h2h_base["h_lo_pts"])
    h2h_base["h2h_prior_matches"] = h2h_base["h_dec"].fillna(0.0).astype("int32")
    h2h_base["h2h_team1_win_rate"] = (team1_h2h_pts + h2h_prior_weight * 0.5) / (
        h2h_base["h_dec"].fillna(0.0) + h2h_prior_weight
    )

    # Assemble match priors
    out = m[
        [
            "match_id",
            "match_date",
            "match_date_dt",
            "season",
            "season_start_year",
            "split",
            "venue_id",
            "format_group",
            "canonical_format",
            "gender",
            "balls_per_over",
            "overs_limit",
            "is_international",
            "is_major_franchise",
            "toss_decision",
            "winner_team_id",
            "is_draw",
            "is_clean_1st_innings_target",
            decided_col,
            "inn1_batting_team_id",
            "inn1_bowling_team_id",
            "inn2_batting_team_id",
        ]
    ].copy()
    out = out.merge(
        global_priors[
            [
                "match_date_dt",
                "g_cutoff_date",
                "global_prior_inn1_avg",
                "global_prior_chase_win_rate",
                "global_prior_draw_rate",
            ]
        ],
        on="match_date_dt",
        how="left",
    ).merge(
        venue_priors[
            ["venue_id", "match_date_dt", "v_cutoff_date", "v_inn1_cnt", "v_inn1_runs", "v_dec_cnt", "v_chase_wins", "v_draws"]
        ],
        on=["venue_id", "match_date_dt"],
        how="left",
    ).merge(
        h2h_base[["match_id", "h2h_prior_matches", "h2h_team1_win_rate"]],
        on="match_id",
        how="left",
    )

    out["venue_prior_matches"] = out["v_dec_cnt"].fillna(0).astype("int32")
    out["venue_hist_inn1_avg"] = _shrunk_rate(
        out["v_inn1_runs"], out["v_inn1_cnt"], out["global_prior_inn1_avg"], venue_prior_weight
    )
    out["venue_hist_chase_win_rate"] = _shrunk_rate(
        out["v_chase_wins"], out["v_dec_cnt"], out["global_prior_chase_win_rate"], venue_prior_weight
    )
    out["venue_hist_draw_rate"] = _shrunk_rate(
        out["v_draws"], out["v_dec_cnt"], out["global_prior_draw_rate"], venue_prior_weight
    )

    for cutoff_col in ("g_cutoff_date", "v_cutoff_date"):
        non_null = out[cutoff_col].notna()
        if bool((out.loc[non_null, cutoff_col] >= out.loc[non_null, "match_date_dt"]).any()):
            raise FeatureValidationError(f"Causal violation in {cutoff_col}: historical cutoff >= match_date_dt.")

    out = out.rename(columns={"g_cutoff_date": "historical_cutoff_max_date"})
    out.attrs["team_priors"] = team_priors[
        [
            "team_id",
            "match_date_dt",
            "t_cutoff_date",
            "team_prior_matches",
            "team_hist_win_rate",
            "team_recent5_win_rate",
            "team_hist_rr",
            "team_hist_econ",
        ]
    ].copy()
    return out


def _compute_partition_over_checkpoints(
    deliv_df: pd.DataFrame,
    bpo_by_match: dict[str, int],
    max_balls_by_match: dict[str, int],
    over_stride: int = 1,
) -> pd.DataFrame:
    """Compute strictly pre-checkpoint scoreboard states for every innings in a single vectorized pass."""
    d = deliv_df.sort_values(["match_id", "innings_number", "delivery_seq"], kind="mergesort").copy()
    d["_is_wkt"] = (
        d["is_wicket"].to_numpy(dtype="bool")
        & (~d["wicket_kind"].isin(NON_DISMISSAL_WICKET_KINDS).to_numpy(dtype="bool"))
    ).astype("int32")
    d["_is_legal"] = d["is_legal_delivery"].astype("int32")

    grp_keys = ["match_id", "innings_number"]
    d["_cum_runs"] = d.groupby(grp_keys, sort=False)["runs_total"].cumsum().astype("int32")
    d["_cum_legal"] = d.groupby(grp_keys, sort=False)["_is_legal"].cumsum().astype("int32")
    d["_cum_wkts"] = d.groupby(grp_keys, sort=False)["_is_wkt"].cumsum().astype("int32")

    # Over-end checkpoints: last delivery of each over
    over_ends = (
        d.groupby(["match_id", "innings_number", "over_number"], sort=False)
        .tail(1)
        .copy()
    )
    over_ends = over_ends.sort_values(["match_id", "innings_number", "over_number"], kind="mergesort")

    # Compute rolling 3-over and 5-over stats across over-end rows
    ogrp = over_ends.groupby(grp_keys, sort=False)
    prev_runs_3 = ogrp["_cum_runs"].shift(3, fill_value=0)
    prev_balls_3 = ogrp["_cum_legal"].shift(3, fill_value=0)
    prev_runs_5 = ogrp["_cum_runs"].shift(5, fill_value=0)
    prev_balls_5 = ogrp["_cum_legal"].shift(5, fill_value=0)
    prev_wkts_5 = ogrp["_cum_wkts"].shift(5, fill_value=0)

    bpo_arr = over_ends["match_id"].map(bpo_by_match).fillna(6).to_numpy(dtype="float64")
    max_b_arr = over_ends["match_id"].map(max_balls_by_match).fillna(120).to_numpy(dtype="int32")

    runs_now = over_ends["_cum_runs"].to_numpy(dtype="int32")
    balls_now = over_ends["_cum_legal"].to_numpy(dtype="int32")
    wkts_now = np.clip(over_ends["_cum_wkts"].to_numpy(dtype="int32"), 0, 10)

    r3 = runs_now - prev_runs_3.to_numpy(dtype="int32")
    b3 = np.maximum(balls_now - prev_balls_3.to_numpy(dtype="int32"), 1)
    r5 = runs_now - prev_runs_5.to_numpy(dtype="int32")
    b5 = np.maximum(balls_now - prev_balls_5.to_numpy(dtype="int32"), 1)
    w5 = np.maximum(wkts_now - prev_wkts_5.to_numpy(dtype="int32"), 0)

    # Normalize run rates to 6-ball over equivalents so 5-ball Hundred & 6-ball T20 share comparable scale
    over_ends["current_runs"] = runs_now
    over_ends["balls_completed"] = balls_now
    over_ends["balls_remaining"] = np.maximum(0, max_b_arr - balls_now)
    over_ends["progress_frac"] = np.where(max_b_arr > 0, np.minimum(1.0, balls_now / max_b_arr), 0.0)
    over_ends["wickets_lost"] = wkts_now
    over_ends["wickets_in_hand"] = np.maximum(0, 10 - wkts_now)
    over_ends["current_run_rate"] = np.where(balls_now > 0, (runs_now * bpo_arr) / np.maximum(balls_now, 1), np.nan)
    over_ends["recent_3ov_run_rate"] = (r3 * bpo_arr) / b3
    over_ends["recent_5ov_run_rate"] = (r5 * bpo_arr) / b5
    over_ends["wickets_last_5_overs"] = w5

    # Subsample by over_stride while always keeping the final over of each innings
    if over_stride > 1:
        is_last = ~over_ends.duplicated(subset=grp_keys, keep="last")
        keep_mask = ((over_ends["over_number"] + 1) % over_stride == 0) | is_last
        over_ends = over_ends[keep_mask].copy()

    # Prepend a 0-ball start-of-innings snapshot for every innings so overs_completed=0 is covered
    starts = over_ends.groupby(grp_keys, sort=False).head(1).copy()
    starts["over_number"] = -1
    starts["current_runs"] = 0
    starts["balls_completed"] = 0
    starts["balls_remaining"] = starts["match_id"].map(max_balls_by_match).fillna(120).astype("int32")
    starts["progress_frac"] = 0.0
    starts["wickets_lost"] = 0
    starts["wickets_in_hand"] = 10
    starts["current_run_rate"] = np.nan
    starts["recent_3ov_run_rate"] = np.nan
    starts["recent_5ov_run_rate"] = np.nan
    starts["wickets_last_5_overs"] = 0

    combined = pd.concat([starts, over_ends], ignore_index=True)
    # Exclude terminal completed 10-wicket or final-ball rows from live training where balls_remaining == 0
    return combined[
        [
            "match_id",
            "innings_number",
            "over_number",
            "current_runs",
            "balls_completed",
            "balls_remaining",
            "progress_frac",
            "wickets_lost",
            "wickets_in_hand",
            "current_run_rate",
            "recent_3ov_run_rate",
            "recent_5ov_run_rate",
            "wickets_last_5_overs",
        ]
    ].sort_values(["match_id", "innings_number", "over_number"], kind="mergesort").reset_index(drop=True)


def build_cohort_feature_dataset(
    format_group: str,
    gender: str,
    over_stride: Optional[int] = None,
) -> dict[str, pd.DataFrame]:
    """Build memory-safe, leakage-free training/val/test snapshot datasets for `(format_group, gender)`."""
    classified = assign_universal_chronological_splits(format_group=format_group, gender=gender)
    mids = classified["match_id"].tolist()
    mid_set = set(mids)

    innings_df = pd.read_parquet(
        UNIVERSAL_TABLES["innings"],
        columns=[
            "innings_id",
            "match_id",
            "innings_number",
            "batting_team_id",
            "bowling_team_id",
            "is_super_over",
            "is_declared",
            "target_runs",
            "total_runs",
            "legal_deliveries",
        ],
    )
    innings_df = innings_df[(innings_df["match_id"].isin(mid_set)) & (innings_df["is_super_over"] == False)].copy()

    mt_df = pd.read_parquet(
        UNIVERSAL_TABLES["match_teams"],
        columns=["match_id", "team_id", "is_match_winner"],
    )
    mt_df = mt_df[mt_df["match_id"].isin(mid_set)].copy()

    priors = compute_universal_causal_priors(classified, innings_df, mt_df)
    team_priors = priors.attrs["team_priors"]

    # Read only the single target partition from deliveries/
    deliv_df = pd.read_parquet(
        UNIVERSAL_TABLES["deliveries"],
        columns=[
            "match_id",
            "innings_number",
            "over_number",
            "delivery_seq",
            "runs_total",
            "is_legal_delivery",
            "is_wicket",
            "wicket_kind",
        ],
        filters=[
            ("format_group", "==", format_group),
            ("gender", "==", gender),
            ("is_super_over", "==", False),
        ],
    )
    deliv_df = deliv_df[deliv_df["match_id"].isin(mid_set)].copy()

    bpo_map = priors.set_index("match_id")["balls_per_over"].to_dict()
    if format_group == "Test_FC":
        max_balls_map = {mid: 900 for mid in mids}
        stride = over_stride or 10
    elif format_group == "ODI_LA":
        max_balls_map = {mid: 300 for mid in mids}
        stride = over_stride or 2
    else:
        max_balls_map = {
            mid: int((priors.loc[priors["match_id"] == mid, "overs_limit"].iloc[0] or 20) * bpo_map[mid])
            for mid in mids
        }
        stride = over_stride or 1

    snaps = _compute_partition_over_checkpoints(
        deliv_df,
        bpo_by_match=bpo_map,
        max_balls_by_match=max_balls_map,
        over_stride=stride,
    )
    del deliv_df

    # Join match priors and innings targets
    inn_meta = innings_df[
        ["match_id", "innings_number", "batting_team_id", "bowling_team_id", "target_runs", "total_runs"]
    ].rename(columns={"total_runs": "final_innings_runs"})

    df = snaps.merge(priors, on="match_id", how="inner").merge(
        inn_meta, on=["match_id", "innings_number"], how="inner"
    )

    # Attach batting & bowling team priors
    bat_ren = team_priors.rename(
        columns={
            "team_id": "batting_team_id",
            "t_cutoff_date": "batting_team_cutoff_date",
            "team_prior_matches": "batting_team_prior_matches",
            "team_hist_win_rate": "batting_team_hist_win_rate",
            "team_recent5_win_rate": "batting_team_recent5_win_rate",
            "team_hist_rr": "batting_team_hist_rr",
            "team_hist_econ": "_unused_bat_econ",
        }
    ).drop(columns=["_unused_bat_econ"])
    bowl_ren = team_priors.rename(
        columns={
            "team_id": "bowling_team_id",
            "t_cutoff_date": "bowling_team_cutoff_date",
            "team_prior_matches": "bowling_team_prior_matches",
            "team_hist_win_rate": "bowling_team_hist_win_rate",
            "team_recent5_win_rate": "bowling_team_recent5_win_rate",
            "team_hist_rr": "_unused_bowl_rr",
            "team_hist_econ": "bowling_team_hist_econ",
        }
    ).drop(columns=["_unused_bowl_rr"])

    df = df.merge(bat_ren, on=["batting_team_id", "match_date_dt"], how="left").merge(
        bowl_ren, on=["bowling_team_id", "match_date_dt"], how="left"
    )

    df["is_hundred"] = (df["balls_per_over"] == 5).astype("int8")
    df["is_international"] = df["is_international"].astype("int8")
    df["is_major_franchise"] = df["is_major_franchise"].astype("int8")
    df["is_modern_era"] = (df["season_start_year"] >= 2023).astype("int8")
    df["toss_elected_field"] = (df["toss_decision"] == "field").astype("int8")

    # H2H win rate from current batting team's perspective
    is_t1_bat = df["batting_team_id"] == df["inn1_batting_team_id"]
    df["h2h_team_win_rate"] = np.where(is_t1_bat, df["h2h_team1_win_rate"], 1.0 - df["h2h_team1_win_rate"])

    # Fill missing early-history rates with current innings/prior neutrals ONLY after global priors exist
    df["recent_3ov_run_rate"] = df["recent_3ov_run_rate"].fillna(df["current_run_rate"])
    df["recent_5ov_run_rate"] = df["recent_5ov_run_rate"].fillna(df["current_run_rate"])

    if format_group == "Test_FC":
        # Compute prior match runs for team1 & team2 strictly before current innings_number
        inn_sorted = innings_df.sort_values(["match_id", "innings_number"]).copy()
        inn_sorted["_t1"] = inn_sorted["match_id"].map(
            priors.set_index("match_id")["inn1_batting_team_id"].to_dict()
        )
        inn_sorted["_t1_inn_runs"] = np.where(
            inn_sorted["batting_team_id"] == inn_sorted["_t1"], inn_sorted["total_runs"], 0
        )
        inn_sorted["_t2_inn_runs"] = np.where(
            inn_sorted["batting_team_id"] != inn_sorted["_t1"], inn_sorted["total_runs"], 0
        )
        inn_sorted["prior_t1_runs"] = (
            inn_sorted.groupby("match_id", sort=False)["_t1_inn_runs"].cumsum() - inn_sorted["_t1_inn_runs"]
        )
        inn_sorted["prior_t2_runs"] = (
            inn_sorted.groupby("match_id", sort=False)["_t2_inn_runs"].cumsum() - inn_sorted["_t2_inn_runs"]
        )
        inn_sorted["prior_match_balls"] = (
            inn_sorted.groupby("match_id", sort=False)["legal_deliveries"].cumsum() - inn_sorted["legal_deliveries"]
        )
        df = df.merge(
            inn_sorted[["match_id", "innings_number", "prior_t1_runs", "prior_t2_runs", "prior_match_balls"]],
            on=["match_id", "innings_number"],
            how="left",
        )
        df["is_team1_batting"] = is_t1_bat.astype("int8")
        t1_total = df["prior_t1_runs"].fillna(0) + np.where(is_t1_bat, df["current_runs"], 0)
        t2_total = df["prior_t2_runs"].fillna(0) + np.where(~is_t1_bat, df["current_runs"], 0)
        df["team1_lead"] = (t1_total - t2_total).astype("float64")
        df["match_balls_elapsed"] = (df["prior_match_balls"].fillna(0) + df["balls_completed"]).astype("float64")

        # Attach team1/team2 priors for Test 3-class model
        t1_pri = team_priors[["team_id", "match_date_dt", "team_hist_win_rate", "team_recent5_win_rate"]].rename(
            columns={
                "team_id": "inn1_batting_team_id",
                "team_hist_win_rate": "team1_hist_win_rate",
                "team_recent5_win_rate": "team1_recent5_win_rate",
            }
        )
        t2_pri = team_priors[["team_id", "match_date_dt", "team_hist_win_rate", "team_recent5_win_rate"]].rename(
            columns={
                "team_id": "inn1_bowling_team_id",
                "team_hist_win_rate": "team2_hist_win_rate",
                "team_recent5_win_rate": "team2_recent5_win_rate",
            }
        )
        df = df.merge(t1_pri, on=["inn1_batting_team_id", "match_date_dt"], how="left").merge(
            t2_pri, on=["inn1_bowling_team_id", "match_date_dt"], how="left"
        )

        # 3-class outcome: 0 = team1 win, 1 = team2 win, 2 = draw
        df["target_test_outcome"] = np.where(
            df["is_draw"],
            2,
            np.where(df["winner_team_id"] == df["inn1_batting_team_id"], 0, 1),
        ).astype("int32")

        score_inn1 = df[(df["innings_number"] == 1) & (df["is_clean_1st_innings_target"]) & (df["wickets_lost"] < 10)].copy()
        score_inn1["target_remaining_runs"] = (score_inn1["final_innings_runs"] - score_inn1["current_runs"]).astype("float64")
        outcome_df = df[df["is_clean_test_outcome"] & (df["wickets_lost"] < 10)].copy()
        return {"score_inn1": score_inn1, "test_outcome": outcome_df}

    # Limited overs (T20, ODI_LA)
    inn1_clean = df[
        (df["innings_number"] == 1)
        & (df["is_clean_1st_innings_target"])
        & (df["balls_remaining"] > 0)
        & (df["wickets_lost"] < 10)
    ].copy()
    inn1_clean["target_remaining_runs"] = (inn1_clean["final_innings_runs"] - inn1_clean["current_runs"]).astype("float64")

    # Quick resource projection delta vs venue par for 1st-innings win model
    inn1_win = df[
        (df["innings_number"] == 1)
        & (df["is_clean_limited_decided"])
        & (df["balls_remaining"] > 0)
        & (df["wickets_lost"] < 10)
    ].copy()
    par_proj = inn1_win["current_runs"] + inn1_win["venue_hist_inn1_avg"] * (1.0 - inn1_win["progress_frac"]) * (
        (inn1_win["wickets_in_hand"] / 10.0) ** 0.6
    )
    inn1_win["projected_score_delta_vs_par"] = par_proj - inn1_win["venue_hist_inn1_avg"]
    inn1_win["target_bat_first_won"] = (inn1_win["winner_team_id"] == inn1_win["batting_team_id"]).astype("int32")

    chase_df = df[
        (df["innings_number"] == 2)
        & (df["is_clean_limited_decided"])
        & (df["target_runs"].notna())
        & (df["balls_remaining"] > 0)
        & (df["wickets_lost"] < 10)
    ].copy()
    chase_df["runs_remaining"] = np.maximum(0.0, chase_df["target_runs"] - chase_df["current_runs"])
    chase_bpo = np.where(chase_df["balls_per_over"] == 5, 5.0, 6.0)
    chase_df["required_run_rate"] = (chase_df["runs_remaining"] * chase_bpo) / np.maximum(chase_df["balls_remaining"], 1)
    chase_df["run_rate_diff"] = np.where(
        chase_df["current_run_rate"].notna(),
        chase_df["current_run_rate"] - chase_df["required_run_rate"],
        -chase_df["required_run_rate"],
    )
    chase_df["rr_pressure_x_wickets"] = chase_df["required_run_rate"] / np.maximum(chase_df["wickets_in_hand"], 1)
    chase_df["target_chase_won"] = (chase_df["winner_team_id"] == chase_df["batting_team_id"]).astype("int32")

    return {
        "score_inn1": inn1_clean,
        "win_prob_inn1": inn1_win,
        "chase_win": chase_df,
    }
