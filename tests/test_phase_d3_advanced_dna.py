"""Phase D.3 tests: Pressure, Opposition, Venue, Evolution, Archetypes, Similarity, and caching."""

import time
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.analytics import batting as batting_mod
from src.analytics import data_loader as data_loader_mod
from src.analytics.dna_archetypes import clear_archetype_and_similarity_caches
from src.analytics.dna_profiles import clear_dna_profile_cache
from src.analytics.dna_splits import clear_dna_splits_cache
from src.analytics.player_dna import clear_player_dna_cache
from src.api.main import API_V1_PREFIX, create_app

client = TestClient(create_app())


def _clear_all() -> None:
    clear_player_dna_cache()
    clear_dna_profile_cache()
    clear_dna_splits_cache()
    clear_archetype_and_similarity_caches()


def test_pressure_dna_chasing_defending_high_rrr_and_sample_gates() -> None:
    _clear_all()
    r = client.get(f"{API_V1_PREFIX}/players/ba607b88/dna/pressure")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["scope"] == "ipl"
    assert d["canonical_format"] == "T20"
    assert d["data_status"] == "available"

    bat_map = {s["situation_key"]: s for s in d["batting_situations"]}
    assert {
        "batting_first",
        "chasing",
        "successful_chases",
        "unsuccessful_chases",
        "high_rrr_chases",
        "close_matches",
        "decisive_situations",
        "final_phase",
    }.issubset(bat_map.keys())

    # Retrospective outcome flags properly marked; non-outcome splits not flagged
    assert bat_map["batting_first"]["is_retrospective_outcome"] is False
    assert bat_map["chasing"]["is_retrospective_outcome"] is False
    assert bat_map["successful_chases"]["is_retrospective_outcome"] is True
    assert bat_map["unsuccessful_chases"]["is_retrospective_outcome"] is True
    assert bat_map["close_matches"]["is_retrospective_outcome"] is True
    assert (
        bat_map["successful_chases"]["runs"] + bat_map["unsuccessful_chases"]["runs"]
        <= bat_map["chasing"]["runs"]
    )
    assert bat_map["high_rrr_chases"]["innings_count"] > 0

    tags = {t["tag_key"]: t for t in d["pressure_classifications"]}
    assert "chase_specialist_batting" in tags
    assert tags["chase_specialist_batting"]["is_heuristic"] is True

    # Small-sample season must NOT grant clutch/specialist pressure tag
    r_small = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/pressure",
        params={"season": "2024"},
    )
    assert r_small.status_code == 200
    small_tags = {t["tag_key"]: t for t in r_small.json()["data"]["pressure_classifications"]}
    assert small_tags["chase_specialist_batting"]["label_granted"] is False
    assert small_tags["chase_specialist_batting"]["confidence"] == "insufficient_data"

    # Bowling defending target + close matches for Marizanne Kapp in Women's Hundred (5-ball overs)
    r_bowl_p = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/dna/pressure",
        params={"competition": "The Hundred Women's Competition", "gender": "female"},
    )
    assert r_bowl_p.status_code == 200
    bowl_map = {s["situation_key"]: s for s in r_bowl_p.json()["data"]["bowling_situations"]}
    assert bowl_map["defending_target"]["innings_count"] > 10
    assert int(str(bowl_map["defending_target"]["overs"]).split(".")[1]) < 5


def test_opposition_dna_canonical_teams_rebrands_and_format_isolation() -> None:
    _clear_all()
    # 1. Kohli IPL opposition splits include unified `dc` (Delhi Capitals + Daredevils)
    r_ipl = client.get(f"{API_V1_PREFIX}/players/ba607b88/dna/opposition")
    assert r_ipl.status_code == 200
    d_ipl = r_ipl.json()["data"]
    dc_rows = [x for x in d_ipl["batting_by_opponent"] if x["opponent_team_id"] == "dc"]
    assert len(dc_rows) == 1
    assert dc_rows[0]["opponent_team_name"] == "Delhi Capitals"
    exp_dc = batting_mod.compute_batting_stats(player_id="ba607b88", opponent_team_id="dc").iloc[0]
    assert dc_rows[0]["runs"] == int(exp_dc["runs"])

    # 2. Women's ODI opposition (`female_intl_england` stays strictly isolated from Men's)
    r_w = client.get(
        f"{API_V1_PREFIX}/players/be150fc8/dna/opposition",
        params={"canonical_format": "ODI", "gender": "female", "opponent_team_id": "female_intl_england"},
    )
    assert r_w.status_code == 200
    d_w = r_w.json()["data"]
    assert len(d_w["batting_by_opponent"]) == 1
    assert d_w["batting_by_opponent"][0]["opponent_team_id"] == "female_intl_england"
    assert len(d_w["bowling_by_opponent"]) == 1

    # 3. Sam Curran universal opposition keeps Test, ODI, T20I, Hundred separate per format row
    r_sam = client.get(
        f"{API_V1_PREFIX}/players/e94915e6/dna/opposition",
        params={"scope": "universal", "gender": "male"},
    )
    assert r_sam.status_code == 200
    fmts_present = set(r_sam.json()["data"]["formats_included"])
    assert {"Test", "ODI", "T20I", "Hundred"}.issubset(fmts_present)


def test_venue_dna_canonical_venues_hundred_overs_and_validation() -> None:
    _clear_all()
    r = client.get(f"{API_V1_PREFIX}/players/ba607b88/dna/venues")
    assert r.status_code == 200
    d = r.json()["data"]
    chinn = [v for v in d["batting_by_venue"] if v["venue_id"] == "351ac0b1"]
    assert len(chinn) == 1
    exp_v = batting_mod.compute_batting_stats(player_id="ba607b88", venue_id="351ac0b1").iloc[0]
    assert chinn[0]["runs"] == int(exp_v["runs"])
    assert chinn[0]["is_ipl_venue"] is True

    # Hundred venue bowling uses 5-ball overs
    r_hun_v = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/dna/venues",
        params={"canonical_format": "Hundred", "gender": "female"},
    )
    assert r_hun_v.status_code == 200
    for vb in r_hun_v.json()["data"]["bowling_by_venue"]:
        assert int(vb["overs"].split(".")[1]) < 5

    # Invalid venue -> 404 VENUE_NOT_FOUND
    r_bad = client.get(f"{API_V1_PREFIX}/players/ba607b88/dna/venues", params={"venue_id": "invalid_v_99"})
    assert r_bad.status_code == 404
    assert r_bad.json()["error"]["code"] == "VENUE_NOT_FOUND"


def test_career_evolution_chronological_and_format_isolated() -> None:
    _clear_all()
    # Test evolution for Virat Kohli
    r_test = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/evolution",
        params={"canonical_format": "Test", "gender": "male"},
    )
    assert r_test.status_code == 200
    d = r_test.json()["data"]
    assert d["formats_included"] == ["Test"]
    years = [p["period"] for p in d["yearly_progression"]]
    assert years == sorted(years)
    assert len(years) >= 10
    assert all(p["canonical_format"] == "Test" for p in d["yearly_progression"])
    assert len(d["recent_vs_career"]) == 1
    assert d["recent_vs_career"][0]["recent_period"] == years[-1]
    assert d["recent_vs_career"][0]["career_innings_batted"] >= d["recent_vs_career"][0]["recent_innings_batted"]

    # Women's Hundred bowling evolution (5-ball overs)
    r_hun = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/dna/evolution",
        params={"canonical_format": "Hundred", "gender": "female"},
    )
    assert r_hun.status_code == 200
    for pt in r_hun.json()["data"]["yearly_progression"]:
        if pt["overs"]:
            assert int(pt["overs"].split(".")[1]) < 5


def test_player_archetypes_transparent_rules_and_sample_guard() -> None:
    _clear_all()
    # Virat Kohli in IPL (anchor / middle-order role with explicit rules)
    r_kohli = client.get(f"{API_V1_PREFIX}/players/ba607b88/dna/archetypes")
    assert r_kohli.status_code == 200
    d_k = r_kohli.json()["data"]
    assert d_k["is_heuristic"] is True
    assert d_k["data_status"] == "available"
    assert len(d_k["archetypes"]) >= 1
    assert all(a["rules_triggered"] and a["supporting_metrics"] for a in d_k["archetypes"])

    # Sam Curran in Test (all-rounder can hold justified role classification)
    r_sam = client.get(
        f"{API_V1_PREFIX}/players/e94915e6/dna/archetypes",
        params={"canonical_format": "T20", "gender": "male"},
    )
    assert r_sam.status_code == 200
    assert r_sam.json()["data"]["is_heuristic"] is True

    # Registry-only zero-match player never forced into an archetype
    r_none = client.get(
        f"{API_V1_PREFIX}/players/bc005f0d/dna/archetypes",
        params={"canonical_format": "ODI", "gender": "male"},
    )
    assert r_none.status_code == 200
    assert r_none.json()["data"]["archetypes"] == []
    assert r_none.json()["data"]["data_status"] == "insufficient_data"

    # Mixed incompatible formats blocked cleanly
    r_mixed = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/archetypes",
        params={"scope": "universal"},
    )
    assert r_mixed.status_code == 400
    assert r_mixed.json()["error"]["code"] == "MIXED_INCOMPATIBLE_FORMATS"


def test_player_similarity_normalized_cohorts_explanations_and_performance() -> None:
    _clear_all()
    # 1. IPL batting similarity for Virat Kohli
    t0 = time.perf_counter()
    r_ipl = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/dna/similarity",
        params={"role": "batting", "limit": 5},
    )
    cold_sec = time.perf_counter() - t0
    assert r_ipl.status_code == 200
    d = r_ipl.json()["data"]
    assert d["role"] == "batting"
    assert d["cohort_size"] > 100
    assert "does not claim identical playing styles" in d["disclaimer"]
    assert len(d["similar_players"]) == 5
    peers = d["similar_players"]
    assert all(p["player_id"] != "ba607b88" for p in peers)
    scores = [p["similarity_score"] for p in peers]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= s <= 99.9 for s in scores)
    assert len(peers[0]["top_matching_metrics"]) == 3
    assert peers[0]["metric_contributions"][0]["z_diff"] <= peers[0]["metric_contributions"][-1]["z_diff"]

    # Warm similarity hit for another player in the SAME IPL cohort reuses cached peer matrix rapidly!
    t1 = time.perf_counter()
    r_warm_peer = client.get(
        f"{API_V1_PREFIX}/players/b17e2f24/dna/similarity",
        params={"role": "batting", "limit": 5},
    )
    warm_sec = time.perf_counter() - t1
    assert r_warm_peer.status_code == 200
    assert len(r_warm_peer.json()["data"]["similar_players"]) == 5

    # 2. Women's Hundred bowling similarity (`63e3b6b3` Marizanne Kapp) isolated to female Hundred cohort
    r_w_hun = client.get(
        f"{API_V1_PREFIX}/players/63e3b6b3/dna/similarity",
        params={"canonical_format": "Hundred", "gender": "female", "role": "bowling", "limit": 5},
    )
    assert r_w_hun.status_code == 200
    dw = r_w_hun.json()["data"]
    assert dw["gender"] == "female"
    assert dw["canonical_format"] == "Hundred"
    assert dw["data_status"] == "available"
    assert len(dw["similar_players"]) == 5
    # Verify female peer 5-ball overs formatting
    assert all(int(p["supporting_stats"]["overs"].split(".")[1]) < 5 for p in dw["similar_players"])

    # 3. Insufficient-data players (zero bowling or below low-sample gate) return clean empty status
    r_zero = client.get(
        f"{API_V1_PREFIX}/players/b17e2f24/dna/similarity",
        params={"canonical_format": "Test", "gender": "male", "role": "bowling"},
    )
    assert r_zero.status_code == 200
    assert r_zero.json()["data"]["data_status"] == "insufficient_data"
    assert r_zero.json()["data"]["similar_players"] == []

    # Low-sample batter in 2024 IPL (<30 balls & <3 innings) returns insufficient_data
    low_bat_id = str(
        batting_mod.compute_batting_stats(season="2024")
        .query("is_low_sample == True")
        .iloc[0]["player_id"]
    )
    r_low = client.get(
        f"{API_V1_PREFIX}/players/{low_bat_id}/dna/similarity",
        params={"season": "2024", "role": "batting"},
    )
    assert r_low.status_code == 200
    assert r_low.json()["data"]["data_status"] == "insufficient_data"
    assert r_low.json()["data"]["similar_players"] == []

    # 4. Shared single-scan context reuse across Pressure + Opposition + Venues + Evolution
    _clear_all()
    scans = 0
    real_load = data_loader_mod.load_deliveries

    def count_scans(*args, **kwargs):
        nonlocal scans
        scans += 1
        return real_load(*args, **kwargs)

    with patch("src.analytics.player_dna.load_deliveries", side_effect=count_scans):
        for ep in ("pressure", "opposition", "venues", "evolution"):
            resp = client.get(
                f"{API_V1_PREFIX}/players/e94915e6/dna/{ep}",
                params={"canonical_format": "Test", "gender": "male"},
            )
            assert resp.status_code == 200
        assert scans == 1

    assert cold_sec < 8.0
    assert warm_sec < 2.5
