"""Format-aware multi-format integration & unit tests for Universal Phase 3 Analytics Engine."""

import pandas as pd

from src.analytics.batting import compute_batting_phase_stats, compute_batting_stats
from src.analytics.bowling import compute_bowling_phase_stats, compute_bowling_stats
from src.analytics.matchups import compute_batter_vs_bowler, compute_team_head_to_head
from src.analytics.teams import compute_team_phase_stats, compute_team_records
from src.analytics.venues import compute_venue_phase_stats, compute_venue_stats


def test_universal_batting_across_test_odi_t20i_and_womens() -> None:
    kohli_id = "ba607b88"

    test_bat = compute_batting_stats(player_id=kohli_id, canonical_format="Test", gender="male").iloc[0]
    odi_bat = compute_batting_stats(player_id=kohli_id, canonical_format="ODI", gender="male").iloc[0]
    t20i_bat = compute_batting_stats(player_id=kohli_id, canonical_format="T20I", gender="male").iloc[0]

    assert test_bat["runs"] > 8000
    assert test_bat["hundreds"] >= 25
    assert test_bat["highest_score"] >= 200
    assert odi_bat["runs"] > 13000
    assert odi_bat["hundreds"] >= 45
    assert t20i_bat["runs"] >= 3900
    assert bool(test_bat["is_low_sample"]) is False

    # Test phases use new_ball / middle_overs / late_innings
    test_phases = set(
        compute_batting_phase_stats(player_id=kohli_id, canonical_format="Test", gender="male")["phase"]
    )
    assert {"new_ball", "middle_overs", "late_innings"}.issubset(test_phases)

    # Women's T20I & WBBL batting
    w_t20i = compute_batting_stats(canonical_format="T20I", gender="female")
    assert not w_t20i.empty
    assert w_t20i.iloc[0]["runs"] > 2000

    wbbl_bat = compute_batting_stats(competition="Women's Big Bash League", gender="female")
    assert not wbbl_bat.empty
    assert wbbl_bat.iloc[0]["runs"] > 2000


def test_universal_bowling_test_odi_hundred_and_womens() -> None:
    # Men's Test bowling (maidens & 5-wicket hauls)
    test_bowl = compute_bowling_stats(canonical_format="Test", gender="male")
    assert not test_bowl.empty
    assert int(test_bowl.iloc[0]["wickets"]) > 500
    assert int(test_bowl.iloc[0]["five_wicket_hauls"]) >= 25
    assert int(test_bowl.iloc[0]["maidens"]) > 500

    # Hundred 5-ball overs formatting check
    hun_bowl = compute_bowling_stats(canonical_format="Hundred", gender="male")
    assert not hun_bowl.empty
    # Verify overs remainder is always < 5 for 5-ball overs
    remainders = {int(str(ov).split(".")[1]) for ov in hun_bowl["overs"].head(20)}
    assert remainders.issubset({0, 1, 2, 3, 4})

    # Women's ODI bowling & phase stats
    w_odi_bowl = compute_bowling_stats(canonical_format="ODI", gender="female")
    assert not w_odi_bowl.empty
    top_w_id = str(w_odi_bowl.iloc[0]["player_id"])
    w_ph = compute_bowling_phase_stats(player_id=top_w_id, canonical_format="ODI", gender="female")
    assert not w_ph.empty


def test_universal_team_records_handle_test_draws_and_gender_separation() -> None:
    # Test teams must track draws separately from losses
    test_teams = compute_team_records(canonical_format="Test", gender="male").set_index("team_id")
    assert "male_intl_india" in test_teams.index
    assert "male_intl_australia" in test_teams.index
    assert "female_intl_india" not in test_teams.index

    aus = test_teams.loc["male_intl_australia"]
    assert int(aus["draws"]) > 20
    assert int(aus["matches_played"]) == int(
        aus["wins"] + aus["losses"] + aus["draws"] + aus["ties"] + aus["no_results"]
    )
    assert aus["draw_pct"] > 0

    # Women's ODI teams remain strictly separate from Men's ODI teams
    w_odi_teams = compute_team_records(canonical_format="ODI", gender="female").set_index("team_id")
    assert "female_intl_australia" in w_odi_teams.index
    assert "male_intl_australia" not in w_odi_teams.index

    # Team phase stats across ODI
    odi_ph = compute_team_phase_stats(
        team_id="male_intl_india", canonical_format="ODI", gender="male"
    )
    assert set(odi_ph["phase"]) == {"powerplay", "middle", "death", "shortened_post_powerplay"}


def test_universal_venues_and_matchups_multi_format() -> None:
    # ODI venues exclude 50-over shortened/D/L from normal averages cleanly
    odi_venues = compute_venue_stats(canonical_format="ODI", gender="male")
    assert not odi_venues.empty
    assert int(odi_venues.iloc[0]["completed_normal_matches"]) > 0
    assert pd.notna(odi_venues.iloc[0]["avg_1st_innings_score"])

    # Test venues include draws in completed matches
    test_venues = compute_venue_stats(canonical_format="Test", gender="male")
    assert not test_venues.empty
    assert int(test_venues["drawn_matches"].sum()) > 100

    top_vid = str(odi_venues.iloc[0]["venue_id"])
    odi_v_ph = compute_venue_phase_stats(venue_id=top_vid, canonical_format="ODI", gender="male")
    assert not odi_v_ph.empty

    # H2H Test Australia vs India includes draws
    h2h = compute_team_head_to_head(
        "male_intl_india",
        "male_intl_australia",
        canonical_format="Test",
        gender="male",
    )
    assert h2h["matches_played"] > 40
    assert h2h["draws"] > 5

    # Batter vs Bowler across formats (Virat Kohli vs James Anderson in Tests)
    mu = compute_batter_vs_bowler(
        batter_id="ba607b88",
        canonical_format="Test",
        gender="male",
    )
    assert not mu.empty
    assert mu.iloc[0]["balls_faced"] > 100


def test_universal_domestic_exclusion_filter() -> None:
    all_t20 = compute_team_records(format_group="T20", gender="male", include_domestic=True)
    non_dom_t20 = compute_team_records(format_group="T20", gender="male", include_domestic=False)
    assert len(all_t20) > len(non_dom_t20)
    # IPL (`csk`) and international (`male_intl_india`) remain present when domestic is excluded
    assert "csk" in set(non_dom_t20["team_id"])
    assert "male_intl_india" in set(non_dom_t20["team_id"])
