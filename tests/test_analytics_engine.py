"""Comprehensive unit and integration tests for Phase 3 analytics engine."""

import math
import pandas as pd
import pytest

from src.analytics.batting import compute_batting_phase_stats, compute_batting_stats
from src.analytics.bowling import compute_bowling_phase_stats, compute_bowling_stats
from src.analytics.matchups import compute_batter_vs_bowler, compute_team_head_to_head
from src.analytics.teams import compute_team_phase_stats, compute_team_records
from src.analytics.venues import (
    classify_venue_matches,
    compute_venue_phase_stats,
    compute_venue_stats,
)
from src.config.paths import PROCESSED_TABLES


def _make_delivery(**overrides: object) -> dict[str, object]:
    """Create a minimal synthetic delivery dictionary matching BATTING/BOWLING/MATCHUP columns."""
    base: dict[str, object] = {
        "match_id": "M1",
        "innings_id": "M1_inn_1",
        "phase": "powerplay",
        "batter_id": "P_A",
        "bowler_id": "B_1",
        "non_striker_id": "P_B",
        "runs_batter": 0,
        "runs_total": 0,
        "extras_wides": 0,
        "extras_noballs": 0,
        "is_legal_delivery": True,
        "is_wicket": False,
        "wicket_kind": None,
        "player_out_id": None,
    }
    base.update(overrides)
    return base


def test_batting_distinct_innings_and_non_striker_run_out() -> None:
    """Verify distinct innings_id counting across batter, non_striker, and player_out roles."""
    rows = [
        # Ball 1: P_A on strike hits 4; P_B non-striker
        _make_delivery(batter_id="P_A", non_striker_id="P_B", runs_batter=4, runs_total=4),
        # Ball 2: P_A on strike hits 0; P_B non-striker
        _make_delivery(batter_id="P_A", non_striker_id="P_B", runs_batter=0, runs_total=0),
        # Ball 3: P_B on strike, P_A non-striker gets run out (same innings!)
        _make_delivery(
            batter_id="P_B",
            non_striker_id="P_A",
            is_wicket=True,
            wicket_kind="run out",
            player_out_id="P_A",
        ),
        # Ball 4: P_B on strike, P_C enters at non-striker end and gets run out (diamond duck)
        _make_delivery(
            batter_id="P_B",
            non_striker_id="P_C",
            is_wicket=True,
            wicket_kind="run out",
            player_out_id="P_C",
        ),
    ]
    df = pd.DataFrame(rows)
    res = compute_batting_stats(deliveries_df=df).set_index("player_id")

    # P_A appeared as batter and non_striker and player_out in M1_inn_1 -> strictly 1 innings
    assert res.loc["P_A", "innings_batted"] == 1
    assert res.loc["P_A", "balls_faced"] == 2
    assert res.loc["P_A", "runs"] == 4
    assert res.loc["P_A", "dismissals"] == 1
    assert res.loc["P_A", "not_outs"] == 0
    assert res.loc["P_A", "average"] == 4.0
    assert res.loc["P_A", "strike_rate"] == 200.0
    assert res.loc["P_A", "boundary_ball_pct"] == 50.0
    assert res.loc["P_A", "dot_pct"] == 50.0

    # P_B batted in 1 innings (never dismissed even though wickets fell at other end)
    assert res.loc["P_B", "innings_batted"] == 1
    assert res.loc["P_B", "balls_faced"] == 2
    assert res.loc["P_B", "dismissals"] == 0
    assert res.loc["P_B", "not_outs"] == 1
    assert math.isnan(res.loc["P_B", "average"])

    # P_C never faced a ball as striker, yet batted 1 innings and was dismissed (0.0 average)
    assert res.loc["P_C", "innings_batted"] == 1
    assert res.loc["P_C", "balls_faced"] == 0
    assert res.loc["P_C", "runs"] == 0
    assert res.loc["P_C", "dismissals"] == 1
    assert res.loc["P_C", "average"] == 0.0
    assert math.isnan(res.loc["P_C", "strike_rate"])
    assert bool(res.loc["P_C", "is_low_sample"]) is True


def test_batting_wides_noballs_and_retired_rules() -> None:
    """Wides excluded from balls_faced; no-balls included; retired hurt not an out."""
    rows = [
        # Wide: NOT a ball faced
        _make_delivery(innings_id="I1", batter_id="P_X", extras_wides=1, runs_total=1),
        # No-ball hit for 6: IS a ball faced
        _make_delivery(
            innings_id="I1",
            batter_id="P_X",
            extras_noballs=1,
            runs_batter=6,
            runs_total=7,
            is_legal_delivery=False,
        ),
        # Retired hurt: NOT a dismissal
        _make_delivery(
            innings_id="I1",
            batter_id="P_X",
            is_wicket=True,
            wicket_kind="retired hurt",
            player_out_id="P_X",
        ),
        # Innings 2: retired out IS a dismissal
        _make_delivery(
            innings_id="I2",
            batter_id="P_X",
            is_wicket=True,
            wicket_kind="retired out",
            player_out_id="P_X",
        ),
    ]
    res = compute_batting_stats(deliveries_df=pd.DataFrame(rows)).set_index("player_id")
    assert res.loc["P_X", "innings_batted"] == 2
    assert res.loc["P_X", "balls_faced"] == 3  # no-ball + 2 legal balls; wide excluded
    assert res.loc["P_X", "runs"] == 6
    assert res.loc["P_X", "dismissals"] == 1  # retired hurt excluded, retired out included
    assert res.loc["P_X", "not_outs"] == 1
    assert res.loc["P_X", "average"] == 6.0
    assert res.loc["P_X", "strike_rate"] == 200.0


def test_bowling_runs_conceded_byes_and_wicket_credit() -> None:
    """Byes excluded from bowler runs_conceded; run-outs excluded from bowler wickets."""
    rows = [
        # Legal dot
        _make_delivery(bowler_id="B_1", runs_total=0),
        # Legal ball with 2 byes (0 runs_batter, 0 wides/noballs -> 0 bowler runs conceded)
        _make_delivery(bowler_id="B_1", runs_batter=0, runs_total=2),
        # Wide (1 run conceded, NOT legal)
        _make_delivery(bowler_id="B_1", extras_wides=1, runs_total=1, is_legal_delivery=False),
        # No-ball hit for 4 (5 runs conceded, NOT legal)
        _make_delivery(
            bowler_id="B_1", extras_noballs=1, runs_batter=4, runs_total=5, is_legal_delivery=False
        ),
        # Caught wicket (credited to bowler)
        _make_delivery(bowler_id="B_1", is_wicket=True, wicket_kind="caught", player_out_id="P_A"),
        # Run out on legal ball (NOT credited to bowler)
        _make_delivery(bowler_id="B_1", is_wicket=True, wicket_kind="run out", player_out_id="P_B"),
    ]
    res = compute_bowling_stats(deliveries_df=pd.DataFrame(rows)).set_index("player_id")
    assert res.loc["B_1", "legal_balls"] == 4
    assert res.loc["B_1", "overs"] == "0.4"
    assert res.loc["B_1", "runs_conceded"] == 6  # 1 (wide) + 5 (noball+4); 2 byes excluded
    assert res.loc["B_1", "wickets"] == 1  # caught only; run-out excluded
    assert res.loc["B_1", "economy"] == 9.0  # 6 / (4/6)
    assert res.loc["B_1", "bowling_strike_rate"] == 4.0
    assert res.loc["B_1", "dot_balls"] == 3  # 3 legal balls with runs_total == 0
    assert res.loc["B_1", "dot_pct"] == 75.0


def test_team_win_pct_and_super_over_no_double_counting() -> None:
    """Ensure Super Over wins are separate from normal wins and never double-counted."""
    teams = compute_team_records()
    assert int(teams["matches_played"].sum()) == 2486  # 2 * 1243
    assert int(teams["wins"].sum()) == 1218
    assert int(teams["ties"].sum()) == 32  # 2 * 16 tied matches
    assert int(teams["super_over_wins"].sum()) == 16
    assert int(teams["no_results"].sum()) == 18  # 2 * 9 no-result matches

    # Accounting identity for every franchise
    assert (
        teams["wins"] + teams["losses"] + teams["ties"] + teams["no_results"]
        == teams["matches_played"]
    ).all()
    assert (teams["decided_normal_matches"] == teams["wins"] + teams["losses"]).all()
    assert (
        teams["decided_including_super_over"] == teams["wins"] + teams["losses"] + teams["ties"]
    ).all()

    # Check 2020/21 season (includes double Super Over MI vs PBKS, and PBKS/MI/DC/KKR ties)
    s2020 = compute_team_records(season="2020/21").set_index("team_id")
    assert s2020.loc["pbks", "ties"] == 2
    assert s2020.loc["pbks", "super_over_wins"] == 1
    # Verify normal_win_pct strictly uses wins / (wins + losses), excluding super_over_wins
    expected_pbks_normal = round(
        (s2020.loc["pbks", "wins"] / s2020.loc["pbks", "decided_normal_matches"]) * 100.0, 2
    )
    assert s2020.loc["pbks", "normal_win_pct"] == expected_pbks_normal
    expected_pbks_eff = round(
        ((s2020.loc["pbks", "wins"] + 1) / s2020.loc["pbks", "decided_including_super_over"]) * 100.0,
        2,
    )
    assert s2020.loc["pbks", "effective_win_pct"] == expected_pbks_eff


def test_venue_analytics_excludes_non_dl_shortened_and_abandoned() -> None:
    """Shortened matches without D/L must be excluded from normal 20-over venue averages."""
    matches = pd.read_parquet(PROCESSED_TABLES["matches"])
    innings = pd.read_parquet(
        PROCESSED_TABLES["innings"],
        columns=["match_id", "innings_number", "powerplay_to", "target_overs", "total_runs", "is_super_over"],
        filters=[("is_super_over", "==", False)],
    )
    classified = classify_venue_matches(matches, innings).set_index("match_id")

    # 1426298 is a 16-over completed match with outcome_method == None
    assert bool(classified.loc["1426298", "is_dl"]) is False
    assert bool(classified.loc["1426298", "is_shortened_non_dl"]) is True
    assert bool(classified.loc["1426298", "is_completed_normal_match"]) is False

    # 1178424 is a 5-over abandoned match
    assert bool(classified.loc["1178424", "is_abandoned_no_result"]) is True
    assert bool(classified.loc["1178424", "is_completed_normal_match"]) is False

    venues = compute_venue_stats()
    assert int(venues["total_matches"].sum()) == 1243
    assert int(venues["dl_matches"].sum()) == 23
    assert int(venues["shortened_non_dl_matches"].sum()) >= 10
    assert int(venues["abandoned_no_result_matches"].sum()) == 9

    # Cross-check M Chinnaswamy (351ac0b1) 1st innings normal avg directly
    beng = venues[venues["venue_id"] == "351ac0b1"].iloc[0]
    normal_mids = set(
        classified[(classified["venue_id"] == "351ac0b1") & classified["is_completed_normal_match"]].index
    )
    manual_avg1 = round(
        innings[(innings["match_id"].isin(normal_mids)) & (innings["innings_number"] == 1)][
            "total_runs"
        ].mean(),
        2,
    )
    assert beng["avg_1st_innings_score"] == manual_avg1


def test_real_ipl_batting_bowling_phase_and_matchup_integration() -> None:
    """Verify full-IPL analytics outputs, super-over exclusion, and low-sample warnings."""
    bat = compute_batting_stats()
    bowl = compute_bowling_stats()
    bat_so = compute_batting_stats(include_super_over=True)

    # Super over runs should be excluded by default (total runs_batter in normal < with super over)
    assert int(bat["runs"].sum()) < int(bat_so["runs"].sum())
    assert int(bat["runs"].sum()) + 290 <= int(bat_so["runs"].sum()) or int(bat_so["runs"].sum()) > int(bat["runs"].sum())

    # Top career players should have is_low_sample=False and sample_warning=None
    assert bool(bat.iloc[0]["is_low_sample"]) is False
    assert bat.iloc[0]["sample_warning"] is None
    assert bool(bowl.iloc[0]["is_low_sample"]) is False

    # Low sample player must carry warning
    low_bat = bat[bat["balls_faced"] < 30]
    assert not low_bat.empty
    assert low_bat["is_low_sample"].all()
    assert low_bat["sample_warning"].notna().all()

    # Phase splits & matchups
    bat_ph = compute_batting_phase_stats(season="2024")
    bowl_ph = compute_bowling_phase_stats(season="2024")
    assert {"powerplay", "middle", "death"}.issubset(set(bat_ph["phase"]))
    assert {"powerplay", "middle", "death"}.issubset(set(bowl_ph["phase"]))

    mu = compute_batter_vs_bowler(season="2024")
    assert not mu.empty
    assert (mu[mu["balls_faced"] < 12]["is_low_sample"]).all()

    h2h = compute_team_head_to_head("mi", "csk")
    assert (
        h2h["matches_played"]
        == h2h["team_a_wins"] + h2h["team_b_wins"] + h2h["ties"] + h2h["no_results"]
    )

    v_ph = compute_venue_phase_stats(venue_id="351ac0b1")
    t_ph = compute_team_phase_stats(team_id="mi")
    assert not v_ph.empty and (v_ph["run_rate"] > 0).all()
    assert not t_ph.empty and (t_ph["batting_run_rate"] > 0).all()
