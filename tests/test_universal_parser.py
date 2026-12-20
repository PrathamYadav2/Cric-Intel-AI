"""Unit and real-archive tests for Universal multi-format parser, mappings, and schemas."""

import json
import zipfile

import pytest

from src.config.paths import SOURCE_ALL_FEMALE_ZIP, SOURCE_ALL_MALE_ZIP
from src.config.universal_mappings import (
    classify_competition,
    normalize_format,
    resolve_universal_team,
)
from src.ingestion.registry_loader import load_registries
from src.ingestion.universal_parser import parse_universal_match_json
from src.validation.universal_schemas import UNIVERSAL_TABLE_SCHEMAS


@pytest.fixture(scope="module")
def registries():
    return load_registries()


def test_format_and_competition_classification() -> None:
    assert normalize_format("Test", "international", 6) == ("Test", "Test_FC")
    assert normalize_format("MDM", "club", 6) == ("First-Class", "Test_FC")
    assert normalize_format("ODI", "international", 6) == ("ODI", "ODI_LA")
    assert normalize_format("ODM", "club", 6) == ("List-A", "ODI_LA")
    assert normalize_format("T20", "international", 6) == ("T20I", "T20")
    assert normalize_format("IT20", "international", 6) == ("T20I", "T20")
    assert normalize_format("T20", "club", 6) == ("T20", "T20")
    assert normalize_format("T20", "club", 5) == ("Hundred", "T20")

    assert classify_competition("ICC Men's T20 World Cup", "international") == (
        "international", True, False, False
    )
    assert classify_competition("Indian Premier League", "club") == (
        "major_franchise", False, True, False
    )
    assert classify_competition("Women's Premier League", "club") == (
        "major_franchise", False, True, False
    )
    assert classify_competition("County Championship", "club") == (
        "domestic", False, False, True
    )


def test_gender_and_ipl_team_canonicalization() -> None:
    ipl_rcb = resolve_universal_team("Royal Challengers Bangalore", "male", "club", "Indian Premier League")
    assert ipl_rcb.team_id == "rcb"
    assert ipl_rcb.canonical_name == "Royal Challengers Bengaluru"

    wpl_rcb_old = resolve_universal_team("Royal Challengers Bangalore", "female", "club", "Women's Premier League")
    wpl_rcb_new = resolve_universal_team("Royal Challengers Bengaluru", "female", "club", "Women's Premier League")
    assert wpl_rcb_old.team_id == wpl_rcb_new.team_id
    assert wpl_rcb_old.team_id != ipl_rcb.team_id

    ind_m = resolve_universal_team("India", "male", "international", "ICC Cricket World Cup")
    ind_f = resolve_universal_team("India", "female", "international", "ICC Women's World Cup")
    assert ind_m.team_id != ind_f.team_id


def test_universal_schemas_cover_all_eight_tables() -> None:
    expected = {
        "matches",
        "teams",
        "match_teams",
        "players",
        "player_aliases",
        "venues",
        "innings",
        "deliveries",
    }
    assert set(UNIVERSAL_TABLE_SCHEMAS.keys()) == expected


def test_real_archive_edge_cases_parse_cleanly(registries) -> None:
    male_cases = {
        "1082591": "IPL T20",
        "237242": "T20I bowl-out",
        "1030217": "Test with penalty_runs",
        "1160280": "First-Class forfeited 0-over innings",
        "1554537": "Multi-wicket delivery",
    }
    female_cases = {
        "1483765": "Women T20I 10 retired-out wickets on single delivery",
        "1512938": "Women List-A caught + retired not out",
    }

    with zipfile.ZipFile(SOURCE_ALL_MALE_ZIP, "r") as zf:
        for mid, label in male_cases.items():
            payload = json.loads(zf.read(f"{mid}.json"))
            parsed = parse_universal_match_json(mid, payload, registries, validate_deliveries=True)
            assert parsed.match.match_id == mid, label
            for inn in parsed.innings:
                inn_dlv = [d for d in parsed.deliveries if d["innings_id"] == inn.innings_id]
                assert inn.delivery_runs == sum(d["runs_total"] for d in inn_dlv)
                assert inn.total_runs == inn.delivery_runs + inn.penalty_runs_pre + inn.penalty_runs_post
                assert inn.total_wickets == sum(d["wicket_count"] for d in inn_dlv)

        # Verify IPL backward-compatible team IDs
        ipl_parsed = parse_universal_match_json(
            "1082591", json.loads(zf.read("1082591.json")), registries, validate_deliveries=False
        )
        assert ipl_parsed.match.canonical_format == "T20"
        assert ipl_parsed.match.competition_tier == "major_franchise"
        assert {mt.team_id for mt in ipl_parsed.match_teams} == {"srh", "rcb"}

        # Verify bowl-out
        bo_parsed = parse_universal_match_json(
            "237242", json.loads(zf.read("237242.json")), registries, validate_deliveries=False
        )
        assert bo_parsed.match.bowl_out_team_id is not None

        # Verify penalty runs & Test format
        test_parsed = parse_universal_match_json(
            "1030217", json.loads(zf.read("1030217.json")), registries, validate_deliveries=False
        )
        assert test_parsed.match.canonical_format == "Test"
        assert test_parsed.match.format_group == "Test_FC"
        assert test_parsed.match.overs_limit is None
        assert any((inn.penalty_runs_pre + inn.penalty_runs_post) > 0 for inn in test_parsed.innings)

        # Verify forfeited 0-over innings
        forf_parsed = parse_universal_match_json(
            "1160280", json.loads(zf.read("1160280.json")), registries, validate_deliveries=False
        )
        assert any(inn.is_forfeited and inn.total_deliveries == 0 for inn in forf_parsed.innings)

    with zipfile.ZipFile(SOURCE_ALL_FEMALE_ZIP, "r") as zf:
        for mid, label in female_cases.items():
            payload = json.loads(zf.read(f"{mid}.json"))
            parsed = parse_universal_match_json(mid, payload, registries, validate_deliveries=True)
            assert parsed.match.gender == "female", label
            assert any(d["wicket_count"] > 1 and d["additional_wickets_json"] is not None for d in parsed.deliveries)
            for inn in parsed.innings:
                inn_dlv = [d for d in parsed.deliveries if d["innings_id"] == inn.innings_id]
                assert inn.total_wickets == sum(d["wicket_count"] for d in inn_dlv)
