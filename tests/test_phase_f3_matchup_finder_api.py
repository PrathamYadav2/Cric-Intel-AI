"""Phase F.3 Integration & Error-Contract Tests for Tactical Matchup Finder API (`/api/v1/matchup-finder`)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.main import create_app

client = TestClient(create_app())


def test_duel_endpoint_t20i_confidence_shrinkage_and_determinism():
    """Verify /duel returns observed H2H, T20 shrinkage enabled, confidence breakdown, and deterministic output."""
    params = {
        "batter_id": "ba607b88",
        "bowler_id": "14f96089",
        "scope": "universal",
        "canonical_format": "T20I",
        "gender": "male",
    }
    res1 = client.get("/api/v1/matchup-finder/duel", params=params)
    res2 = client.get("/api/v1/matchup-finder/duel", params=params)
    assert res1.status_code == 200
    assert res2.status_code == 200

    body1 = res1.json()
    body2 = res2.json()
    assert body1["data"] == body2["data"]

    data = body1["data"]
    assert data["batter_name"] == "V Kohli"
    assert data["bowler_name"] == "A Zampa"
    assert data["balls_per_over"] == 6
    assert data["summary"]["balls_faced"] == 74
    assert data["summary"]["bowler_credited_wickets"] == 3
    assert data["data_status"] == "available"

    # Observed vs estimated strict separation & T20 shrinkage policy
    verdict = data["verdict"]
    assert verdict["status"] == "supported"
    assert verdict["confidence_score"] > 0
    assert verdict["confidence_breakdown"]["sample_sufficiency_component"] >= 0
    assert verdict["confidence_breakdown"]["effect_magnitude_component"] >= 0
    assert verdict["confidence_breakdown"]["temporal_recency_component"] >= 0
    assert verdict["shrunk_estimate_is_enabled"] is True
    assert verdict["shrunk_sr_estimate"] is not None
    assert data["shrinkage_estimate"]["is_estimate"] is True
    assert data["shrinkage_estimate"]["shrunk_dismissal_pct"] is None
    assert data["shrinkage_estimate"]["shrinkage_policy_status"] == "sr_enabled_dismissal_disabled"

    # Unsupported gaps disclosure & provenance
    gap_keys = {g["metric_key"] for g in data["unsupported_gaps"]}
    assert "pace_vs_spin_splits" in gap_keys
    assert "handedness_and_bowling_arm_splits" in gap_keys
    assert "delivery_tracking_and_conditions" in gap_keys
    assert body1["meta"]["scope"] == "universal"
    assert body1["meta"]["sr_shrinkage_enabled"] is True
    assert "universal" in body1["provenance"]["dataset_version"]
    assert body1["provenance"]["pipeline_version"]


def test_duel_endpoint_shrinkage_policy_odi_disabled_and_test_enabled():
    """Verify ODI_LA keeps SR shrinkage disabled while Test_FC enables SR shrinkage with multi-innings."""
    odi_res = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "ba607b88",
            "bowler_id": "14f96089",
            "scope": "universal",
            "canonical_format": "ODI",
            "gender": "male",
        },
    )
    assert odi_res.status_code == 200
    odi_data = odi_res.json()["data"]
    assert odi_data["format_group"] == "ODI_LA"
    assert odi_data["verdict"]["shrunk_estimate_is_enabled"] is False
    assert odi_data["verdict"]["shrunk_sr_estimate"] is None
    assert odi_data["shrinkage_estimate"]["shrinkage_policy_status"] == "disabled_unvalidated"
    assert odi_data["shrinkage_estimate"]["shrunk_sr"] is None
    assert odi_data["shrinkage_estimate"]["shrunk_dismissal_pct"] is None

    test_res = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "ba607b88",
            "bowler_id": "96a6a7ad",
            "scope": "universal",
            "canonical_format": "Test",
            "gender": "male",
        },
    )
    assert test_res.status_code == 200
    test_data = test_res.json()["data"]
    assert test_data["format_group"] == "Test_FC"
    assert test_data["is_multi_innings_format"] is True
    assert len(test_data["innings_number_splits"]) == 4
    assert test_data["verdict"]["shrunk_estimate_is_enabled"] is True
    assert test_data["verdict"]["shrunk_sr_estimate"] is not None
    assert test_data["shrinkage_estimate"]["shrinkage_policy_status"] == "sr_enabled_dismissal_disabled"


def test_duel_and_alternatives_womens_hundred_five_ball_overs_and_ipl_scope():
    """Verify Women's Hundred 5-ball overs across /duel and /alternatives plus IPL franchise scope."""
    hun_res = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "b2664905",
            "bowler_id": "38b4583c",
            "scope": "universal",
            "canonical_format": "Hundred",
            "gender": "female",
        },
    )
    assert hun_res.status_code == 200
    hun = hun_res.json()["data"]
    assert hun["balls_per_over"] == 5
    assert hun["gender"] == "female"
    assert hun["canonical_format"] == "Hundred"
    assert hun_res.json()["meta"]["balls_per_over"] == 5

    alt_hun = client.get(
        "/api/v1/matchup-finder/alternatives",
        params={
            "target_player_id": "38b4583c",
            "role": "find_batters_vs_bowler",
            "scope": "universal",
            "canonical_format": "Hundred",
            "gender": "female",
            "limit": 5,
        },
    )
    assert alt_hun.status_code == 200
    alt_data = alt_hun.json()["data"]
    assert alt_data["balls_per_over"] == 5
    assert alt_data["gender"] == "female"
    assert alt_data["shrinkage_policy_status"] == "sr_enabled_dismissal_disabled"

    # IPL franchise duel support
    ipl_res = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "ba607b88",
            "bowler_id": "14f96089",
            "scope": "ipl",
        },
    )
    assert ipl_res.status_code == 200
    assert ipl_res.json()["data"]["scope"] == "ipl"
    assert ipl_res.json()["data"]["canonical_format"] == "T20"


def test_bowler_vs_lineup_batter_vs_attack_alternatives_and_matrix():
    """Verify /bowler-vs-lineup, /batter-vs-attack, /alternatives, and /matrix end-to-end."""
    lineup_res = client.get(
        "/api/v1/matchup-finder/bowler-vs-lineup",
        params={
            "bowler_id": "14f96089",
            "batting_team_id": "male_intl_india",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert lineup_res.status_code == 200
    lineup = lineup_res.json()["data"]
    assert 1 <= lineup["batters_evaluated"] <= 11
    assert any(m["batter_id"] == "ba607b88" and m["balls_faced"] == 74 for m in lineup["matchups"])
    assert len(lineup["assessments"]) + len(lineup["suppressed_assessments"]) > 0

    attack_res = client.get(
        "/api/v1/matchup-finder/batter-vs-attack",
        params={
            "batter_id": "ba607b88",
            "bowling_team_id": "male_intl_australia",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "venue_id": "3198489d",
        },
    )
    assert attack_res.status_code == 200
    attack = attack_res.json()["data"]
    assert 1 <= attack["bowlers_evaluated"] <= 11
    assert attack["tactical_summary"]

    alts_res = client.get(
        "/api/v1/matchup-finder/alternatives",
        params={
            "target_player_id": "ba607b88",
            "role": "find_bowlers_for_batter",
            "candidate_team_id": "male_intl_australia",
            "exclude_player_id": "14f96089",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "limit": 6,
        },
    )
    assert alts_res.status_code == 200
    alts = alts_res.json()["data"]
    assert alts["candidate_team_id"] == "male_intl_australia"
    all_alt_ids = {c["player_id"] for c in alts["alternatives"] + alts["suppressed_alternatives"]}
    assert "14f96089" not in all_alt_ids
    for cand in alts["alternatives"]:
        assert cand["status"] == "supported"
        assert cand["balls_faced"] >= 12
        assert cand["shrunk_sr_estimate"] is not None
        assert cand["shrunk_estimate_is_enabled"] is True
    for cand in alts["suppressed_alternatives"]:
        assert cand["status"] in ("suppressed", "insufficient_data")
        assert cand["balls_faced"] < 12
        assert cand["confidence_score"] < 40.0

    matrix_res = client.get(
        "/api/v1/matchup-finder/matrix",
        params={
            "batting_team_id": "male_intl_india",
            "bowling_team_id": "male_intl_australia",
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert matrix_res.status_code == 200
    matrix = matrix_res.json()["data"]
    assert 1 <= len(matrix["batters"]) <= 11
    assert 1 <= len(matrix["bowlers"]) <= 11
    assert matrix["cell_confidence_threshold_balls"] == 12
    assert all(not c["is_low_sample"] for c in matrix["top_bowler_favorable_cells"])


def test_insufficient_history_and_womens_first_class_empty_cohort():
    """Verify zero/low H2H sample suppression and Women's First-Class graceful insufficient_data."""
    no_h2h = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "ba607b88",
            "bowler_id": "38b4583c",
            "scope": "universal",
            "canonical_format": "T20",
        },
    )
    assert no_h2h.status_code == 200
    no_h2h_data = no_h2h.json()["data"]
    assert no_h2h_data["data_status"] == "insufficient_data"
    assert no_h2h_data["verdict"]["status"] == "insufficient_data"
    assert no_h2h_data["verdict"]["confidence_score"] == 0.0

    # Women's First-Class valid request with zero dataset records returns graceful insufficient_data
    w_fc = client.get(
        "/api/v1/matchup-finder/matrix",
        params={
            "batting_team_id": "female_intl_australia",
            "bowling_team_id": "female_intl_england",
            "scope": "universal",
            "canonical_format": "First-Class",
            "gender": "female",
            "include_domestic": True,
        },
    )
    assert w_fc.status_code == 200
    assert w_fc.json()["data"]["data_status"] == "insufficient_data"


def test_matchup_finder_error_contracts():
    """Verify strict 400/404 validation contracts across all Phase F.3 endpoints."""
    # 1. Invalid / missing player ID -> 404 PLAYER_NOT_FOUND
    missing_p = client.get(
        "/api/v1/matchup-finder/duel",
        params={"batter_id": "nonexistent_999", "bowler_id": "14f96089", "canonical_format": "T20I"},
    )
    assert missing_p.status_code == 404
    assert missing_p.json()["error"]["code"] == "PLAYER_NOT_FOUND"

    # 2. Same player for batter and bowler -> 400 INVALID_MATCHUP_PLAYERS
    same_p = client.get(
        "/api/v1/matchup-finder/duel",
        params={"batter_id": "ba607b88", "bowler_id": "ba607b88", "canonical_format": "T20I"},
    )
    assert same_p.status_code == 400
    assert same_p.json()["error"]["code"] == "INVALID_MATCHUP_PLAYERS"

    # 3. Missing required format disambiguation across multi-format players -> 400 MIXED_INCOMPATIBLE_FORMATS
    mixed_fmt = client.get(
        "/api/v1/matchup-finder/duel",
        params={"batter_id": "ba607b88", "bowler_id": "14f96089", "scope": "universal"},
    )
    assert mixed_fmt.status_code == 400
    assert mixed_fmt.json()["error"]["code"] == "MIXED_INCOMPATIBLE_FORMATS"

    # 4. Invalid format + scope combination -> 400 CONFLICTING_SCOPE_FILTERS
    bad_scope = client.get(
        "/api/v1/matchup-finder/duel",
        params={"batter_id": "ba607b88", "bowler_id": "14f96089", "scope": "ipl", "canonical_format": "ODI"},
    )
    assert bad_scope.status_code == 400
    assert bad_scope.json()["error"]["code"] == "CONFLICTING_SCOPE_FILTERS"

    # 5. Invalid phase for Test format -> 400 INVALID_PHASE_FOR_FORMAT
    bad_phase = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "ba607b88",
            "bowler_id": "96a6a7ad",
            "scope": "universal",
            "canonical_format": "Test",
            "phase": "powerplay",
        },
    )
    assert bad_phase.status_code == 400
    assert bad_phase.json()["error"]["code"] == "INVALID_PHASE_FOR_FORMAT"

    # 6. Invalid competition tier / team_type -> 400 CONFLICTING_FORMAT_FILTERS
    bad_fmt_tier = client.get(
        "/api/v1/matchup-finder/duel",
        params={
            "batter_id": "b2664905",
            "bowler_id": "38b4583c",
            "canonical_format": "Hundred",
            "competition_tier": "international",
        },
    )
    assert bad_fmt_tier.status_code == 400
    assert bad_fmt_tier.json()["error"]["code"] == "CONFLICTING_FORMAT_FILTERS"

    # 7. Empty lineup / omitted lineup & team -> 400 EMPTY_LINEUP & MATCHUP_PLAYERS_REQUIRED
    empty_csv = client.get(
        "/api/v1/matchup-finder/bowler-vs-lineup",
        params={"bowler_id": "14f96089", "batter_ids": " , ", "canonical_format": "T20I"},
    )
    assert empty_csv.status_code == 400
    assert empty_csv.json()["error"]["code"] == "EMPTY_LINEUP"

    no_side = client.get(
        "/api/v1/matchup-finder/batter-vs-attack",
        params={"batter_id": "ba607b88", "canonical_format": "T20I"},
    )
    assert no_side.status_code == 400
    assert no_side.json()["error"]["code"] == "MATCHUP_PLAYERS_REQUIRED"

    # 8. Duplicate player IDs -> 400 DUPLICATE_PLAYER_IDS
    dup_csv = client.get(
        "/api/v1/matchup-finder/bowler-vs-lineup",
        params={
            "bowler_id": "14f96089",
            "batter_ids": "ba607b88,ba607b88",
            "canonical_format": "T20I",
        },
    )
    assert dup_csv.status_code == 400
    assert dup_csv.json()["error"]["code"] == "DUPLICATE_PLAYER_IDS"

    # 9. > 11 players in lineup or matrix -> 400 MATRIX_LIMIT_EXCEEDED
    twelve_ids = ",".join([f"p_{i}" for i in range(12)])
    too_many = client.get(
        "/api/v1/matchup-finder/matrix",
        params={
            "batter_ids": twelve_ids,
            "bowling_team_id": "male_intl_australia",
            "canonical_format": "T20I",
        },
    )
    assert too_many.status_code == 400
    assert too_many.json()["error"]["code"] == "MATRIX_LIMIT_EXCEEDED"
