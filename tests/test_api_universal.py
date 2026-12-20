"""Comprehensive universal multi-format API integration & regression tests (`/api/v1`)."""

from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.config.paths import UNIVERSAL_TABLES
from src.services import sqlite_store


@pytest.fixture()
def uni_client(tmp_path: Path) -> tuple[TestClient, Path]:
    """Return TestClient with isolated temporary SQLite DB."""
    temp_db = tmp_path / "test_universal_api.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_discovery_endpoints_formats_genders_competitions_seasons(
    uni_client: tuple[TestClient, Path],
) -> None:
    client, _ = uni_client

    r_fmt = client.get(f"{API_V1_PREFIX}/formats")
    assert r_fmt.status_code == 200
    fmt_body = r_fmt.json()
    assert fmt_body["provenance"]["pipeline_version"] == "0.3.0-universal"
    formats = {row["canonical_format"] for row in fmt_body["data"]}
    assert {"Test", "First-Class", "ODI", "List-A", "T20I", "T20", "Hundred"}.issubset(formats)

    r_gen = client.get(f"{API_V1_PREFIX}/genders")
    assert r_gen.status_code == 200
    genders = {row["gender"]: row["matches_count"] for row in r_gen.json()["data"]}
    assert genders == {"male": 18527, "female": 4714}

    # Dynamically discovered competitions across international, men's & women's leagues
    r_comp = client.get(f"{API_V1_PREFIX}/competitions", params={"page_size": 200, "include_domestic": False})
    assert r_comp.status_code == 200
    comps = {row["competition"] for row in r_comp.json()["data"]}
    assert {
        "Indian Premier League",
        "Big Bash League",
        "Pakistan Super League",
        "Caribbean Premier League",
        "Bangladesh Premier League",
        "SA20",
        "International League T20",
        "Major League Cricket",
        "The Hundred Men's Competition",
        "Women's Premier League",
        "Women's Big Bash League",
        "The Hundred Women's Competition",
        "ICC Cricket World Cup",
        "ICC Women's World Cup",
        "ICC Men's T20 World Cup",
        "ICC Women's T20 World Cup",
    }.issubset(comps)

    # Search filter on competitions
    r_wpl = client.get(f"{API_V1_PREFIX}/competitions", params={"q": "Women's Premier League", "gender": "female"})
    assert r_wpl.status_code == 200
    assert r_wpl.json()["data"][0]["matches_count"] >= 88

    # Seasons discovery
    r_seas = client.get(f"{API_V1_PREFIX}/seasons", params={"scope": "universal", "canonical_format": "Test"})
    assert r_seas.status_code == 200
    assert len(r_seas.json()["data"]) >= 20


def test_filter_combination_validation_and_empty_results(
    uni_client: tuple[TestClient, Path],
) -> None:
    client, _ = uni_client

    bad_cases = [
        (f"{API_V1_PREFIX}/matches", {"scope": "ipl", "canonical_format": "Test"}, "CONFLICTING_SCOPE_FILTERS"),
        (f"{API_V1_PREFIX}/matches", {"canonical_format": "Test", "format_group": "T20"}, "CONFLICTING_FORMAT_FILTERS"),
        (f"{API_V1_PREFIX}/matches", {"canonical_format": "T20I", "team_type": "club"}, "CONFLICTING_FORMAT_FILTERS"),
        (f"{API_V1_PREFIX}/competitions", {"competition_tier": "domestic", "include_domestic": False}, "CONFLICTING_COMPETITION_FILTERS"),
        (f"{API_V1_PREFIX}/players/ba607b88/batting", {"canonical_format": "Test", "phase": "death"}, "INVALID_PHASE_FOR_FORMAT"),
        (f"{API_V1_PREFIX}/players/ba607b88/batting", {"canonical_format": "ODI", "phase": "new_ball"}, "INVALID_PHASE_FOR_FORMAT"),
    ]
    for url, params, expected_code in bad_cases:
        resp = client.get(url, params=params)
        assert resp.status_code == 400, f"{url} {params} -> {resp.text}"
        assert resp.json()["error"]["code"] == expected_code

    # Valid filter returning empty results cleanly
    empty_resp = client.get(
        f"{API_V1_PREFIX}/matches",
        params={"scope": "universal", "canonical_format": "Test", "season": "1901"},
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json()["data"] == []
    assert empty_resp.json()["meta"]["total"] == 0


def test_universal_matches_and_scorecard_reconciliation(
    uni_client: tuple[TestClient, Path],
) -> None:
    client, _ = uni_client

    # Verify list_matches across Women's Franchise (WPL) & Men's Hundred & Test
    r_wpl = client.get(
        f"{API_V1_PREFIX}/matches",
        params={"competition": "Women's Premier League", "gender": "female", "page_size": 5},
    )
    assert r_wpl.status_code == 200
    assert r_wpl.json()["meta"]["total"] >= 88
    wpl_mid = r_wpl.json()["data"][0]["match_id"]

    r_hun = client.get(
        f"{API_V1_PREFIX}/matches",
        params={"canonical_format": "Hundred", "gender": "male", "page_size": 5},
    )
    assert r_hun.status_code == 200
    hun_mid = r_hun.json()["data"][0]["match_id"]

    # Reconcile scorecards across Test (penalty runs), First-Class (forfeited), Hundred (5-ball overs),
    # Women's T20I (10 retired out), Women's List-A (caught + retired not out), and WPL
    for mid in ("1030217", "1160280", hun_mid, "1483765", "1512938", wpl_mid):
        r_det = client.get(f"{API_V1_PREFIX}/matches/{mid}")
        assert r_det.status_code == 200, f"Detail failed for {mid}: {r_det.text}"

        r_card = client.get(f"{API_V1_PREFIX}/matches/{mid}/scorecard")
        assert r_card.status_code == 200, f"Scorecard failed for {mid}: {r_card.text}"
        card = r_card.json()["data"]

        inn_src = pd.read_parquet(
            UNIVERSAL_TABLES["innings"],
            filters=[("match_id", "==", mid)],
        ).sort_values("innings_number")
        assert len(card["innings"]) == len(inn_src)
        for c_inn, (_, s_inn) in zip(card["innings"], inn_src.iterrows()):
            assert c_inn["total_runs"] == int(s_inn["total_runs"])
            assert c_inn["delivery_runs"] == int(s_inn["delivery_runs"])
            assert c_inn["raw_wicket_events"] == int(s_inn["total_wickets"])


def test_universal_player_dna_and_analytics_endpoints(
    uni_client: tuple[TestClient, Path],
) -> None:
    client, _ = uni_client

    # Women's international player search
    r_psearch = client.get(
        f"{API_V1_PREFIX}/players",
        params={"scope": "universal", "gender": "female", "is_international_player": True, "q": "Perry"},
    )
    assert r_psearch.status_code == 200
    assert r_psearch.json()["meta"]["total"] >= 1
    assert r_psearch.json()["data"][0]["has_female_matches"] is True

    # Virat Kohli multi-format Cricket DNA breakdown
    r_dna = client.get(f"{API_V1_PREFIX}/players/ba607b88", params={"scope": "universal"})
    assert r_dna.status_code == 200
    dna = r_dna.json()["data"]
    assert dna["scope"] == "universal"
    fmts = {row["canonical_format"] for row in dna["format_breakdown"]}
    assert {"Test", "ODI", "T20I", "T20"}.issubset(fmts)

    # Test phase batting
    r_tbat = client.get(
        f"{API_V1_PREFIX}/players/ba607b88/batting",
        params={"canonical_format": "Test", "gender": "male", "phase": "new_ball"},
    )
    assert r_tbat.status_code == 200
    assert r_tbat.json()["data"]["runs"] > 500

    # Teams & Head-to-Head across Test cricket (with draws)
    r_teams = client.get(f"{API_V1_PREFIX}/teams", params={"canonical_format": "Test", "gender": "male"})
    assert r_teams.status_code == 200
    assert any(t["team_id"] == "male_intl_india" and t["draws"] > 10 for t in r_teams.json()["data"])

    r_h2h = client.get(
        f"{API_V1_PREFIX}/teams/head-to-head",
        params={"team_a": "male_intl_india", "team_b": "male_intl_australia", "canonical_format": "Test"},
    )
    assert r_h2h.status_code == 200
    assert r_h2h.json()["data"]["draws"] > 5

    r_tph = client.get(
        f"{API_V1_PREFIX}/teams/male_intl_india/phases",
        params={"canonical_format": "ODI", "gender": "male"},
    )
    assert r_tph.status_code == 200
    assert len(r_tph.json()["data"]) >= 3

    # Venues & Matchups across ODI / Test
    r_ven = client.get(f"{API_V1_PREFIX}/venues", params={"canonical_format": "ODI", "gender": "female"})
    assert r_ven.status_code == 200
    vid = r_ven.json()["data"][0]["venue_id"]
    assert client.get(f"{API_V1_PREFIX}/venues/{vid}/phases", params={"canonical_format": "ODI", "gender": "female"}).status_code == 200

    r_mu = client.get(
        f"{API_V1_PREFIX}/matchups",
        params={"batter_id": "ba607b88", "canonical_format": "Test", "gender": "male"},
    )
    assert r_mu.status_code == 200
    assert r_mu.json()["data"][0]["balls_faced"] > 100


def test_universal_explainer_coaching_practice_and_strategy(
    uni_client: tuple[TestClient, Path],
) -> None:
    client, _ = uni_client

    # Explainer across Test, ODI, and Women's T20I
    r_exp_p = client.post(
        f"{API_V1_PREFIX}/explainer/player",
        json={"player_id": "ba607b88", "role": "batting", "canonical_format": "Test", "gender": "male"},
    )
    assert r_exp_p.status_code == 200
    assert r_exp_p.json()["provenance"]["pipeline_version"] == "0.3.0-universal"
    assert r_exp_p.json()["data"]["statistical_evidence"]["batting"]["runs"] > 8000

    r_exp_t = client.post(
        f"{API_V1_PREFIX}/explainer/team",
        json={"team_id": "male_intl_australia", "canonical_format": "Test"},
    )
    assert r_exp_t.status_code == 200
    assert r_exp_t.json()["data"]["statistical_evidence"]["draws"] > 20

    # Coaching drills & Test-format recommendations
    r_drills = client.get(f"{API_V1_PREFIX}/coaching/drills", params={"format_focus": "Test_FC"})
    assert r_drills.status_code == 200
    assert len(r_drills.json()["data"]) >= 2

    r_coach = client.get(
        f"{API_V1_PREFIX}/coaching/player/ba607b88",
        params={"canonical_format": "Test", "gender": "male"},
    )
    assert r_coach.status_code == 200
    assert r_coach.json()["data"]["scope"] == "universal"
    assert len(r_coach.json()["data"]["recommendations"]) >= 1

    # Practice session with match_format='Test'
    r_sess = client.post(
        f"{API_V1_PREFIX}/practice/sessions",
        json={
            "session_date": "2026-12-07",
            "session_type": "red_ball_nets",
            "duration_minutes": 90,
            "match_format": "Test",
        },
    )
    assert r_sess.status_code == 201
    assert r_sess.json()["data"]["match_format"] == "Test"

    r_sess_list = client.get(f"{API_V1_PREFIX}/practice/sessions", params={"match_format": "Test"})
    assert r_sess_list.status_code == 200
    assert r_sess_list.json()["meta"]["total"] == 1

    # Strategy plan for Test Border-Gavaskar Trophy + Strategy Explainer
    r_plan = client.post(
        f"{API_V1_PREFIX}/strategy/plans",
        json={
            "title": "India vs Australia Test Plan",
            "plan_type": "series_strategy",
            "match_format": "Test",
            "team_id": "male_intl_india",
            "opponent_team_id": "male_intl_australia",
            "plan_data": {"new_ball": "Target 4th stump channel"},
        },
    )
    assert r_plan.status_code == 201
    pid = r_plan.json()["data"]["id"]

    r_plans = client.get(f"{API_V1_PREFIX}/strategy/plans", params={"match_format": "Test"})
    assert r_plans.status_code == 200
    assert r_plans.json()["meta"]["total"] == 1

    r_strat_exp = client.post(f"{API_V1_PREFIX}/explainer/strategy", json={"plan_id": pid})
    assert r_strat_exp.status_code == 200
    assert r_strat_exp.json()["data"]["statistical_evidence"]["head_to_head"]["draws"] > 5

    # Health reports universal datasets available
    r_health = client.get(f"{API_V1_PREFIX}/health")
    assert r_health.status_code == 200
    assert r_health.json()["data"]["universal_datasets_available"] is True
    assert r_health.json()["data"]["universal_manifest_available"] is True
