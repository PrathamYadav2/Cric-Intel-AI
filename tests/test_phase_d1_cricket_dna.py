"""Phase D.1 tests: Single-scan Player DNA, Hundred 5-ball accuracy, Venue/Opponent filtering, and performance."""

import time
import tracemalloc
from unittest.mock import patch

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from src.analytics import batting as batting_mod
from src.analytics import bowling as bowling_mod
from src.analytics import data_loader as data_loader_mod
from src.analytics.player_dna import build_player_dna_bundle, clear_player_dna_cache
from src.analytics.teams import compute_team_phase_stats
from src.analytics.venues import compute_venue_phase_stats
from src.api.main import API_V1_PREFIX, create_app
from src.config.paths import UNIVERSAL_TABLES
from src.services.scorecard import build_match_scorecard

client = TestClient(create_app())


def test_single_scan_guarantee_and_cache_lifecycle() -> None:
    clear_player_dna_cache()
    scan_calls = 0
    real_load_deliveries = data_loader_mod.load_deliveries

    def counting_load_deliveries(*args, **kwargs):
        nonlocal scan_calls
        scan_calls += 1
        return real_load_deliveries(*args, **kwargs)

    # Read player row from universal table as router does
    p_row = pd.read_parquet(
        UNIVERSAL_TABLES["players"],
        filters=[("player_id", "==", "e94915e6")],  # Sam Curran (all 7 formats)
    ).iloc[0]

    with patch("src.analytics.player_dna.load_deliveries", side_effect=counting_load_deliveries):
        cold = build_player_dna_bundle(player_id="e94915e6", p_row=p_row, scope="universal")
        assert scan_calls == 1
        assert cold.scans_executed == 1
        assert cold.cache_hit is False
        assert cold.format_breakdown is not None
        assert {f.canonical_format for f in cold.format_breakdown} == {
            "Test",
            "ODI",
            "T20I",
            "T20",
            "Hundred",
            "First-Class",
            "List-A",
        }

        warm = build_player_dna_bundle(player_id="e94915e6", p_row=p_row, scope="universal")
        assert scan_calls == 1  # Zero extra delivery scans on warm hit
        assert warm.scans_executed == 0
        assert warm.cache_hit is True


def test_registry_only_player_short_circuits_zero_scans() -> None:
    clear_player_dna_cache()
    p_row = pd.read_parquet(
        UNIVERSAL_TABLES["players"],
        filters=[("player_id", "==", "bc005f0d")],  # AAA White (neither male nor female flags)
    ).iloc[0]
    with patch("src.analytics.player_dna.load_deliveries", side_effect=AssertionError("Should not scan")):
        bundle = build_player_dna_bundle(player_id="bc005f0d", p_row=p_row, scope="universal")
    assert bundle.scans_executed == 0
    assert bundle.career_batting is None
    assert bundle.career_bowling is None


def test_single_scan_parity_across_batting_bowling_and_formats() -> None:
    clear_player_dna_cache()
    # Compare single-scan multi-format bundle vs independent Phase 3 functions for Sam Curran & Ellyse Perry
    for pid in ("e94915e6", "be150fc8"):
        r_api = client.get(f"{API_V1_PREFIX}/players/{pid}", params={"scope": "universal"})
        assert r_api.status_code == 200
        profile = r_api.json()["data"]

        # Career totals match standalone batting & bowling functions
        exp_bat = batting_mod.compute_batting_stats(player_id=pid, scope="universal").iloc[0]
        exp_bowl = bowling_mod.compute_bowling_stats(player_id=pid, scope="universal").iloc[0]
        assert profile["career_batting"]["runs"] == int(exp_bat["runs"])
        assert profile["career_batting"]["balls_faced"] == int(exp_bat["balls_faced"])
        assert profile["career_batting"]["dismissals"] == int(exp_bat["dismissals"])
        assert profile["career_bowling"]["wickets"] == int(exp_bowl["wickets"])
        assert profile["career_bowling"]["legal_balls"] == int(exp_bowl["legal_balls"])
        assert profile["career_bowling"]["overs"] == str(exp_bowl["overs"])
        assert profile["career_bowling"]["maidens"] == int(exp_bowl["maidens"])

        # Each format split matches standalone format query exactly
        for fmt_item in profile["format_breakdown"]:
            fmt = fmt_item["canonical_format"]
            if fmt_item["batting"] is not None:
                f_bat = batting_mod.compute_batting_stats(
                    player_id=pid, scope="universal", canonical_format=fmt
                ).iloc[0]
                assert fmt_item["batting"]["runs"] == int(f_bat["runs"])
                assert fmt_item["batting"]["average"] == (
                    float(f_bat["average"]) if pd.notna(f_bat["average"]) else None
                )
            if fmt_item["bowling"] is not None:
                f_bowl = bowling_mod.compute_bowling_stats(
                    player_id=pid, scope="universal", canonical_format=fmt
                ).iloc[0]
                assert fmt_item["bowling"]["legal_balls"] == int(f_bowl["legal_balls"])
                assert fmt_item["bowling"]["overs"] == str(f_bowl["overs"])
                assert fmt_item["bowling"]["maidens"] == int(f_bowl["maidens"])
                assert fmt_item["bowling"]["economy"] == float(f_bowl["economy"])


def test_hundred_five_ball_accuracy_competition_and_mixed_t20_group() -> None:
    # 1. Pure Hundred competition query WITHOUT passing canonical_format='Hundred'
    #    must still compute 5-ball overs, 5-ball maidens, and 5-ball economy.
    r_fmt = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/bowling",
        params={"canonical_format": "Hundred", "gender": "female"},
    )
    r_comp = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/bowling",
        params={"competition": "The Hundred Women's Competition", "gender": "female"},
    )
    assert r_fmt.status_code == 200 and r_comp.status_code == 200
    d_fmt = r_fmt.json()["data"]
    d_comp = r_comp.json()["data"]
    assert d_comp == d_fmt
    # 738 legal balls in 5-ball overs -> 147.3 overs (never 123.0 from 6-ball assumption)
    assert d_comp["legal_balls"] == 738
    assert d_comp["overs"] == "147.3"
    assert d_comp["maidens"] == 8
    assert d_comp["economy"] == 5.09

    # 2. Mixed T20-group query combining 5-ball Hundred + 6-ball T20/T20I
    synthetic = pd.DataFrame(
        [
            # Match A (5-ball Hundred): 1 maiden over of 5 legal balls (0 runs) + 1 over of 5 legal balls (10 runs) = 2.0 overs, 10 runs
            *[
                {
                    "match_id": "m_hun",
                    "innings_id": "m_hun_1",
                    "over_number": 1,
                    "phase": "powerplay",
                    "bowler_id": "b1",
                    "runs_batter": 0,
                    "runs_total": 0,
                    "extras_wides": 0,
                    "extras_noballs": 0,
                    "is_legal_delivery": True,
                    "is_wicket": False,
                    "wicket_kind": None,
                    "balls_per_over": 5,
                }
                for _ in range(5)
            ],
            *[
                {
                    "match_id": "m_hun",
                    "innings_id": "m_hun_1",
                    "over_number": 2,
                    "phase": "death",
                    "bowler_id": "b1",
                    "runs_batter": 2,
                    "runs_total": 2,
                    "extras_wides": 0,
                    "extras_noballs": 0,
                    "is_legal_delivery": True,
                    "is_wicket": False,
                    "wicket_kind": None,
                    "balls_per_over": 5,
                }
                for _ in range(5)
            ],
            # Match B (6-ball T20): 1 maiden over of 6 legal balls (0 runs) + 1 over of 6 legal balls (12 runs) = 2.0 overs, 12 runs
            *[
                {
                    "match_id": "m_t20",
                    "innings_id": "m_t20_1",
                    "over_number": 1,
                    "phase": "powerplay",
                    "bowler_id": "b1",
                    "runs_batter": 0,
                    "runs_total": 0,
                    "extras_wides": 0,
                    "extras_noballs": 0,
                    "is_legal_delivery": True,
                    "is_wicket": False,
                    "wicket_kind": None,
                    "balls_per_over": 6,
                }
                for _ in range(6)
            ],
            *[
                {
                    "match_id": "m_t20",
                    "innings_id": "m_t20_1",
                    "over_number": 2,
                    "phase": "death",
                    "bowler_id": "b1",
                    "runs_batter": 2,
                    "runs_total": 2,
                    "extras_wides": 0,
                    "extras_noballs": 0,
                    "is_legal_delivery": True,
                    "is_wicket": False,
                    "wicket_kind": None,
                    "balls_per_over": 6,
                }
                for _ in range(6)
            ],
        ]
    )
    mixed_out = bowling_mod.compute_bowling_stats(deliveries_df=synthetic, player_id="b1", scope="universal")
    row = mixed_out.iloc[0]
    # 10 legal balls @5bpo (2.0 ov) + 12 legal balls @6bpo (2.0 ov) = 4.0 overs total, 22 runs -> econ 5.50, 2 maidens!
    assert row["legal_balls"] == 22
    assert row["maidens"] == 2
    assert row["overs"] == "4.0"
    assert float(row["economy"]) == 5.5

    # 3. Verify Hundred innings scorecard & venue/team phase rates use 5-ball overs
    hun_match_id = str(
        pd.read_parquet(
            UNIVERSAL_TABLES["matches"],
            columns=["match_id"],
            filters=[("canonical_format", "==", "Hundred"), ("innings_count", ">=", 2)],
        ).iloc[0]["match_id"]
    )
    sc = build_match_scorecard(hun_match_id, scope="universal")
    assert sc.balls_per_over == 5
    for inn in sc.innings:
        assert int(inn.overs.split(".")[1]) < 5
        assert inn.overs == f"{inn.legal_balls // 5}.{inn.legal_balls % 5}"

    t_ph = compute_team_phase_stats(competition="The Hundred Men's Competition", gender="male")
    assert not t_ph.empty
    # Check run rate equals runs / (legal_balls / 5.0), not / 6.0
    sample_tp = t_ph.iloc[0]
    assert round(sample_tp["bat_runs"] / (sample_tp["bat_legal_balls"] / 5.0), 2) == float(
        sample_tp["batting_run_rate"]
    )

    v_ph = compute_venue_phase_stats(competition="The Hundred Men's Competition", gender="male")
    assert not v_ph.empty
    sample_vp = v_ph.iloc[0]
    assert round(sample_vp["runs"] / (sample_vp["legal_balls"] / 5.0), 2) == float(
        sample_vp["run_rate"]
    )


def test_venue_and_opponent_filtering_and_validation() -> None:
    # 1. IPL baseline with Chinnaswamy (351ac0b1) preserves IPL scope & matches standalone filters
    r_ipl_venue = client.get(
        f"{API_V1_PREFIX}/players/ba607b88",
        params={"venue_id": "351ac0b1"},
    )
    assert r_ipl_venue.status_code == 200
    d_v = r_ipl_venue.json()["data"]
    assert d_v["scope"] == "ipl"
    exp_v_bat = batting_mod.compute_batting_stats(player_id="ba607b88", venue_id="351ac0b1").iloc[0]
    assert d_v["career_batting"]["runs"] == int(exp_v_bat["runs"])

    # 2. Universal non-IPL venue (e.g. from Test matches) with scope='universal' & auto-detection when scope omitted
    non_ipl_vid = str(
        pd.read_parquet(
            UNIVERSAL_TABLES["venues"],
            columns=["venue_id", "is_ipl_venue"],
            filters=[("is_ipl_venue", "==", False)],
        ).iloc[0]["venue_id"]
    )
    r_uni_only_auto = client.get(
        f"{API_V1_PREFIX}/players/ba607b88",
        params={"venue_id": non_ipl_vid},
    )
    assert r_uni_only_auto.status_code == 200
    assert r_uni_only_auto.json()["data"]["scope"] == "universal"

    # Explicit scope='ipl' + universal-only venue -> clear 400 validation error
    r_conflict_v = client.get(
        f"{API_V1_PREFIX}/players/ba607b88",
        params={"scope": "ipl", "venue_id": non_ipl_vid},
    )
    assert r_conflict_v.status_code == 400
    assert r_conflict_v.json()["error"]["code"] == "CONFLICTING_SCOPE_FILTERS"

    # Unknown venue -> 404 VENUE_NOT_FOUND across profile, batting, and bowling
    for suffix in ("", "/batting", "/bowling"):
        r_missing_v = client.get(
            f"{API_V1_PREFIX}/players/ba607b88{suffix}",
            params={"venue_id": "nonexistent_venue_999"},
        )
        assert r_missing_v.status_code == 404
        assert r_missing_v.json()["error"]["code"] == "VENUE_NOT_FOUND"

    # Whitespace venue -> 400 INVALID_VENUE_FILTER
    r_blank_v = client.get(f"{API_V1_PREFIX}/players/ba607b88", params={"venue_id": "   "})
    assert r_blank_v.status_code == 400
    assert r_blank_v.json()["error"]["code"] == "INVALID_VENUE_FILTER"

    # 3. Opponent filtering: Virat Kohli in Tests vs Australia (`male_intl_australia`)
    r_opp = client.get(
        f"{API_V1_PREFIX}/players/ba607b88",
        params={"scope": "universal", "canonical_format": "Test", "opponent_team_id": "male_intl_australia"},
    )
    assert r_opp.status_code == 200
    opp_runs = r_opp.json()["data"]["career_batting"]["runs"]
    total_test_runs = batting_mod.compute_batting_stats(
        player_id="ba607b88", scope="universal", canonical_format="Test"
    ).iloc[0]["runs"]
    assert 1500 < opp_runs < int(total_test_runs)
    assert opp_runs == int(
        batting_mod.compute_batting_stats(
            player_id="ba607b88",
            scope="universal",
            canonical_format="Test",
            opponent_team_id="male_intl_australia",
        ).iloc[0]["runs"]
    )

    # Unknown opponent -> 404 TEAM_NOT_FOUND
    r_bad_opp = client.get(
        f"{API_V1_PREFIX}/players/ba607b88",
        params={"scope": "universal", "opponent_team_id": "unknown_team_999"},
    )
    assert r_bad_opp.status_code == 404
    assert r_bad_opp.json()["error"]["code"] == "TEAM_NOT_FOUND"


def test_single_scan_performance_and_memory_budget() -> None:
    clear_player_dna_cache()
    # Measure true un-instrumented wall-clock latency (separate from tracemalloc slowdown)
    t0 = time.perf_counter()
    r_cold = client.get(f"{API_V1_PREFIX}/players/e94915e6", params={"scope": "universal"})
    cold_sec = time.perf_counter() - t0

    t1 = time.perf_counter()
    r_warm = client.get(f"{API_V1_PREFIX}/players/e94915e6", params={"scope": "universal"})
    warm_sec = time.perf_counter() - t1

    # Measure peak Python allocation in an isolated pass
    clear_player_dna_cache()
    tracemalloc.start()
    r_mem = client.get(f"{API_V1_PREFIX}/players/e94915e6", params={"scope": "universal"})
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert r_cold.status_code == 200 and r_warm.status_code == 200 and r_mem.status_code == 200
    assert r_cold.json()["data"] == r_warm.json()["data"]
    # Reasonable laptop bounds even under full-suite I/O load (typical standalone cold ~1.8s)
    assert cold_sec < 12.0
    assert warm_sec < 0.25
    assert peak_bytes < 200 * 1024 * 1024
