"""Phase D.2 tests: Structured Batting DNA & Bowling DNA profiles, transparency, and performance."""

import time
from unittest.mock import patch

from fastapi.testclient import TestClient
import pandas as pd

from src.analytics import batting as batting_mod
from src.analytics import bowling as bowling_mod
from src.analytics import data_loader as data_loader_mod
from src.analytics.dna_profiles import (
    build_batting_dna_profile,
    build_bowling_dna_profile,
    clear_dna_profile_cache,
)
from src.analytics.player_dna import clear_player_dna_cache
from src.api.main import API_V1_PREFIX, create_app

client = TestClient(create_app())


def _clear_all() -> None:
    clear_player_dna_cache()
    clear_dna_profile_cache()


def test_batting_dna_scoring_progression_and_consistency() -> None:
    _clear_all()
    # Virat Kohli in IPL (default scope)
    r = client.get(f"{API_V1_PREFIX}/players/ba607b88/dna/batting")
    assert r.status_code == 200
    body = r.json()
    d = body["data"]
    assert d["scope"] == "ipl"
    assert d["canonical_format"] == "T20"
    assert d["format_group"] == "T20"
    assert d["is_multi_innings_format"] is False
    assert d["data_status"] == "available"

    sp = d["scoring_profile"]
    exp = batting_mod.compute_batting_stats(player_id="ba607b88").iloc[0]
    assert sp["total_runs"]["value"] == int(exp["runs"])
    assert sp["balls_faced"]["value"] == int(exp["balls_faced"])
    assert sp["batting_average"]["value"] == float(exp["average"])
    assert sp["strike_rate"]["value"] == float(exp["strike_rate"])
    assert sp["boundary_runs"]["value"] + sp["running_runs"]["value"] == sp["total_runs"]["value"]

    # Distribution outcomes reconcile 100% to balls_faced & total_runs
    dist = sp["run_distribution"]
    assert sum(b["count"] for b in dist) == sp["balls_faced"]["value"]
    assert sum(b["runs_contributed"] for b in dist) == sp["total_runs"]["value"]
    assert {b["outcome"] for b in dist}.issuperset(
        {"0s (Dots)", "1s (Singles)", "2s (Twos)", "3s (Threes)", "4s (Fours)", "6s (Sixes)"}
    )

    # White-ball phases & start-to-finish pacing progression
    prog = d["scoring_progression"]
    assert prog["phase_framework"] == "white_ball_overs"
    assert prog["innings_number_splits"] is None
    ph_names = [p["phase"] for p in prog["phases"]]
    assert ph_names[:3] == ["powerplay", "middle", "death"]
    assert sum(p["runs"] for p in prog["phases"]) == sp["total_runs"]["value"]
    assert len(prog["innings_entry_progression"]) == 4

    # Consistency denominators & milestones
    cp = d["consistency_profile"]
    assert cp["innings_denominator"] == sp["innings_batted"]["value"]
    assert cp["thirty_plus_count"] >= cp["fifty_plus_count"] >= cp["hundred_plus_count"] >= 7
    assert cp["fifties_50_to_99_count"] + cp["hundred_plus_count"] == cp["fifty_plus_count"]
    assert cp["median_runs_per_innings"]["value"] is not None
    assert cp["std_dev_runs_per_innings"]["value"] > 0
    assert cp["consecutive_scoring_trends"]["max_consecutive_50_plus"] >= 2
    assert cp["consecutive_scoring_trends"]["last_10_innings_runs"] is not None

    # Unsupported metrics explicitly declared, never fabricated
    unsup_keys = {u["metric_key"] for u in d["unsupported_metrics"]}
    assert {
        "wagon_wheel_scoring_zones",
        "pitch_map_and_shot_type",
        "batting_handedness_and_vs_pace_spin",
    }.issubset(unsup_keys)


def test_bowling_dna_metrics_extras_and_consistency() -> None:
    _clear_all()
    # Marizanne Kapp (`63e3b6b3`) Women's Hundred (5-ball overs)
    r = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/dna/bowling",
        params={"competition": "The Hundred Women's Competition", "gender": "female"},
    )
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["canonical_format"] == "Hundred"
    assert d["balls_per_over"] == 5
    assert d["scheduled_overs_limit"] == 20
    assert d["gender"] == "female"
    assert d["phase_framework"] == "white_ball_overs"
    assert d["data_status"] == "available"

    bp = d["bowling_profile"]
    assert bp["overs"]["value"] == "147.3"
    assert bp["legal_balls"]["value"] == 738
    assert bp["economy_rate"]["value"] == 5.09
    assert bp["boundary_conceded_pct"]["value"] is not None
    assert bp["wicket_frequency_pct"]["value"] is not None

    cp = d["consistency_profile"]
    assert cp["maiden_overs_count"] == 8
    assert cp["best_bowling_figures"]["value"] is not None
    assert "/" in str(cp["best_bowling_figures"]["value"])
    assert cp["economy_std_dev"]["value"] is not None
    assert cp["full_over_spells"] + cp["excluded_partial_spells"] == cp["innings_bowled"]

    unsup_keys = {u["metric_key"] for u in d["unsupported_metrics"]}
    assert {
        "bowling_style_and_release_speed",
        "pitch_map_line_length",
        "fielding_drops_and_saves",
    }.issubset(unsup_keys)


def test_bowling_extras_legal_balls_and_partial_spell_exclusion_unit() -> None:
    """Verify wides/noballs count against bowler & balls, while byes/legbyes/run-outs do not."""
    _clear_all()
    # Spell 1 (m1): 1 legal over of 6 legal balls + 1 wide(1) + 1 noball with bat 4(5) + 4 byes on legal ball + 4 legbyes on legal ball + run out
    # Bowler runs conceded in Spell 1: 4 (off nb bat) + 1 (wide) + 1 (nb extra) = 6 runs (byes=4 & legbyes=4 EXCLUDED!)
    # Boundaries conceded in Spell 1: 1 four (bat 4 on nb); boundary byes/legbyes EXCLUDED!
    # Bowler wickets: 0 (run out EXCLUDED!)
    # Spell 2 (m2): incomplete 2-ball partial spell (< 1 over) -> excluded from economy_std_dev!
    rows = [
        # m1 over 1: 4 legal dot balls + 1 legal ball with 4 byes + 1 legal ball with 4 legbyes + 1 wide + 1 noball hit for 4 + run out
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 1, "phase": "powerplay", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 0, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 2, "phase": "powerplay", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 1, "extras_wides": 1, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": False, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 3, "phase": "powerplay", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 4, "runs_total": 5, "extras_wides": 0, "extras_noballs": 1, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": False, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 4, "phase": "powerplay", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 4, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 4, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 5, "phase": "powerplay", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 4, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 4, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 6, "phase": "powerplay", "batter_id": "x", "non_striker_id": "y", "player_out_id": "x", "bowler_id": "b_test", "runs_batter": 0, "runs_total": 0, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": True, "wicket_kind": "run out", "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 7, "phase": "powerplay", "batter_id": "z", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 0, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m1", "match_date": "2024-05-01", "innings_id": "m1_1", "innings_number": 1, "over_number": 1, "delivery_seq": 8, "phase": "powerplay", "batter_id": "z", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 0, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": True, "wicket_kind": "bowled", "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        # m2 over 1 (partial 2-ball spell, 6 runs conceded)
        {"match_id": "m2", "match_date": "2024-05-02", "innings_id": "m2_1", "innings_number": 1, "over_number": 1, "delivery_seq": 1, "phase": "death", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 6, "runs_total": 6, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
        {"match_id": "m2", "match_date": "2024-05-02", "innings_id": "m2_1", "innings_number": 1, "over_number": 1, "delivery_seq": 2, "phase": "death", "batter_id": "x", "non_striker_id": "y", "player_out_id": None, "bowler_id": "b_test", "runs_batter": 0, "runs_total": 0, "extras_wides": 0, "extras_noballs": 0, "extras_byes": 0, "extras_legbyes": 0, "extras_penalty": 0, "is_legal_delivery": True, "is_wicket": False, "wicket_kind": None, "balls_per_over": 6, "canonical_format": "T20", "format_group": "T20", "gender": "male"},
    ]
    df = pd.DataFrame(rows)
    from src.analytics.player_dna import PlayerDNAContext

    fake_ctx = PlayerDNAContext(
        player_id="b_test",
        use_uni=True,
        prov_scope="universal",
        players_lookup=pd.DataFrame([{"player_id": "b_test", "name": "Test Bowler", "unique_name": "Test Bowler"}]),
        bat_df=pd.DataFrame(),
        bowl_df=df,
        present_formats=("T20",),
        present_format_groups=("T20",),
        present_genders=("male",),
        scans_executed=0,
        cache_hit=False,
    )
    with patch("src.analytics.dna_profiles.load_player_dna_context", return_value=fake_ctx):
        prof, _, _ = build_bowling_dna_profile("b_test", canonical_format="T20", gender="male", use_cache=False)

    bp = prof.bowling_profile
    assert bp.legal_balls.value == 8
    assert bp.deliveries_bowled.value == 10
    assert bp.overs.value == "1.2"
    # Runs conceded = 4 (nb bat) + 1 (wide) + 1 (nb) + 6 (m2 six) = 12 (excludes 4 byes & 4 legbyes!)
    assert bp.runs_conceded.value == 12
    # Wickets = 1 (bowled only; run out excluded!)
    assert bp.wickets.value == 1
    assert bp.extras_breakdown.byes_in_overs == 4
    assert bp.extras_breakdown.legbyes_in_overs == 4
    assert bp.extras_breakdown.wides == 1
    assert bp.extras_breakdown.noballs == 1
    assert bp.extras_breakdown.fours_conceded == 1
    assert bp.extras_breakdown.sixes_conceded == 1

    # Consistency excludes the 2-ball incomplete spell in m2 from economy_std_dev -> only 1 full spell -> insufficient_data
    cp = prof.consistency_profile
    assert cp.innings_bowled == 2
    assert cp.full_over_spells == 1
    assert cp.excluded_partial_spells == 1
    assert cp.median_economy.value == 6.0
    assert cp.economy_std_dev.data_status == "insufficient_data"
    assert cp.economy_std_dev.value is None
    assert cp.best_bowling_figures.value == "1/6"


def test_test_and_fc_multi_innings_and_format_phase_isolation() -> None:
    _clear_all()
    # Virat Kohli in Test cricket (batting) + Sam Curran in Test cricket (bowling)
    r_bat = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/batting",
        params={"canonical_format": "Test", "gender": "male"},
    )
    assert r_bat.status_code == 200
    d_bat = r_bat.json()["data"]
    assert d_bat["canonical_format"] == "Test"
    assert d_bat["is_multi_innings_format"] is True
    assert d_bat["scoring_progression"]["phase_framework"] == "red_ball_overs"
    assert [p["phase"] for p in d_bat["scoring_progression"]["phases"]] == [
        "new_ball",
        "middle_overs",
        "late_innings",
    ]
    inn_nums = [s["innings_number"] for s in d_bat["scoring_progression"]["innings_number_splits"]]
    assert inn_nums == [1, 2, 3, 4]

    r_bowl = client.get(
        f"{API_V1_PREFIX}/players/e94915e6/dna/bowling",
        params={"canonical_format": "Test", "gender": "male"},
    )
    assert r_bowl.status_code == 200
    d_bowl = r_bowl.json()["data"]
    assert d_bowl["is_multi_innings_format"] is True
    assert d_bowl["phase_framework"] == "red_ball_overs"
    assert [p["phase"] for p in d_bowl["phase_analysis"]] == [
        "new_ball",
        "middle_overs",
        "late_innings",
    ]
    assert len(d_bowl["innings_number_splits"]) == 4


def test_womens_cricket_filters_and_incompatible_format_guard() -> None:
    _clear_all()
    # Ellyse Perry (`be150fc8`) Women's ODI DNA
    r_w_odi = client.get(
        f"{API_V1_PREFIX}/players/be150fc8/dna/batting",
        params={"canonical_format": "ODI", "gender": "female"},
    )
    assert r_w_odi.status_code == 200
    d_w = r_w_odi.json()["data"]
    assert d_w["gender"] == "female"
    assert d_w["canonical_format"] == "ODI"
    assert d_w["scheduled_overs_limit"] == 50
    assert d_w["scoring_profile"]["total_runs"]["value"] > 3000

    # Mixed format guard when querying scope='universal' without canonical_format or format_group
    r_mixed = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/batting",
        params={"scope": "universal"},
    )
    assert r_mixed.status_code == 400
    assert r_mixed.json()["error"]["code"] == "MIXED_INCOMPATIBLE_FORMATS"
    assert {"Test", "ODI", "T20I", "T20"}.issubset(
        set(r_mixed.json()["error"]["details"]["available_formats"])
    )


def test_season_venue_opponent_filters_and_insufficient_data_responses() -> None:
    _clear_all()
    # Filtered Virat Kohli Test vs Australia (`male_intl_australia`)
    r_opp = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/batting",
        params={
            "scope": "universal",
            "canonical_format": "Test",
            "gender": "male",
            "opponent_team_id": "male_intl_australia",
        },
    )
    assert r_opp.status_code == 200
    d_opp = r_opp.json()["data"]
    assert d_opp["data_status"] == "available"
    assert d_opp["scoring_profile"]["total_runs"]["value"] > 1500

    # Venue filter (Chinnaswamy in IPL 2024)
    r_ven = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/batting",
        params={"season": "2024", "venue_id": "351ac0b1"},
    )
    assert r_ven.status_code == 200
    exp_v = batting_mod.compute_batting_stats(
        player_id="ba607b88", season="2024", venue_id="351ac0b1"
    ).iloc[0]
    assert r_ven.json()["data"]["scoring_profile"]["total_runs"]["value"] == int(exp_v["runs"])

    # Season with 0 matches -> clean insufficient_data status without fabricating stats
    r_empty = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/batting",
        params={"scope": "universal", "canonical_format": "Test", "season": "1995"},
    )
    assert r_empty.status_code == 200
    d_empty = r_empty.json()["data"]
    assert d_empty["data_status"] == "insufficient_data"
    assert d_empty["scoring_profile"]["total_runs"]["value"] == 0
    assert d_empty["scoring_profile"]["batting_average"]["value"] is None
    assert d_empty["scoring_profile"]["batting_average"]["data_status"] == "insufficient_data"

    # Invalid venue -> 404 VENUE_NOT_FOUND
    r_bad_v = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/bowling",
        params={"venue_id": "bad_venue_xyz"},
    )
    assert r_bad_v.status_code == 404
    assert r_bad_v.json()["error"]["code"] == "VENUE_NOT_FOUND"


def test_cache_isolation_single_scan_reuse_and_performance() -> None:
    _clear_all()
    scan_calls = 0
    real_load = data_loader_mod.load_deliveries

    def counting_load(*args, **kwargs):
        nonlocal scan_calls
        scan_calls += 1
        return real_load(*args, **kwargs)

    with patch("src.analytics.player_dna.load_deliveries", side_effect=counting_load):
        t0 = time.perf_counter()
        r1_bat = client.get(
            f"{API_V1_PREFIX}/players/e94915e6/dna/batting",
            params={"canonical_format": "Hundred", "gender": "male"},
        )
        cold_sec = time.perf_counter() - t0
        # Calling bowling on the EXACT same cohort right after shares D.1 context cache -> still only 1 scan!
        r1_bowl = client.get(
            f"{API_V1_PREFIX}/players/e94915e6/dna/bowling",
            params={"canonical_format": "Hundred", "gender": "male"},
        )
        assert scan_calls == 1
        assert r1_bat.status_code == 200 and r1_bowl.status_code == 200

        t1 = time.perf_counter()
        r2_bat = client.get(
            f"{API_V1_PREFIX}/players/e94915e6/dna/batting",
            params={"canonical_format": "Hundred", "gender": "male"},
        )
        warm_sec = time.perf_counter() - t1
        assert scan_calls == 1
        assert r2_bat.json()["meta"]["cache_hit"] is True

        # Different season filter must NOT leak cached result
        r_2023 = client.get(
            f"{API_V1_PREFIX}/players/e94915e6/dna/batting",
            params={"canonical_format": "Hundred", "gender": "male", "season": "2023"},
        )
        assert scan_calls == 2
        assert (
            r_2023.json()["data"]["scoring_profile"]["total_runs"]["value"]
            < r1_bat.json()["data"]["scoring_profile"]["total_runs"]["value"]
        )

    assert cold_sec < 4.0
    assert warm_sec < 0.15
