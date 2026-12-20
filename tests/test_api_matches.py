"""Integration tests for Match Explorer endpoints (`/api/v1/matches`)."""

from fastapi.testclient import TestClient

from src.api.main import API_V1_PREFIX, create_app

client = TestClient(create_app())


def test_list_matches_returns_200_and_envelope() -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    assert body["meta"] == {"page": 1, "page_size": 25, "total": 1243}
    assert len(body["data"]) == 25
    assert body["provenance"]["pipeline_version"] == "0.2.0-phase2"
    assert body["provenance"]["dataset_version"].startswith("ipl-sha256:")
    # Consistently sorted by match_date ascending (first IPL match: 2008-04-18)
    assert body["data"][0]["match_date"] == "2008-04-18"
    assert body["data"][0]["match_id"] == "335982"


def test_filter_by_season() -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches", params={"season": "2024", "page_size": 100})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] > 0
    assert all(m["season"] == "2024" for m in body["data"])


def test_filter_by_team_id_includes_rebrands() -> None:
    # `dc` should return both Delhi Daredevils and Delhi Capitals matches
    resp = client.get(f"{API_V1_PREFIX}/matches", params={"team_id": "dc", "page_size": 50})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] > 200
    raw_names = {t["raw_team_name"] for m in body["data"] for t in m["teams"] if t["team_id"] == "dc"}
    assert "Delhi Daredevils" in raw_names


def test_filter_by_venue_id_includes_alias_override() -> None:
    # `eef26f35` (Arun Jaitley Stadium / Feroz Shah Kotla, Delhi) hosts 104 matches
    resp = client.get(f"{API_V1_PREFIX}/matches", params={"venue_id": "eef26f35", "page_size": 100})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] == 104
    assert all(m["venue_id"] == "eef26f35" for m in body["data"])
    raw_venues = {m["raw_venue_name"] for m in body["data"]}
    assert "Feroz Shah Kotla, Delhi" in raw_venues


def test_filter_by_outcome_method() -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches", params={"outcome_method": "D/L", "page_size": 50})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] == 23
    assert all(m["outcome_method"] == "D/L" for m in body["data"])


def test_filter_by_date_range() -> None:
    resp = client.get(
        f"{API_V1_PREFIX}/matches",
        params={"date_from": "2017-05-17", "date_to": "2017-05-21"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] > 0
    assert all("2017-05-17" <= m["match_date"] <= "2017-05-21" for m in body["data"])


def test_multiple_filters_combined() -> None:
    resp = client.get(
        f"{API_V1_PREFIX}/matches",
        params={
            "season": "2017",
            "team_id": "kkr",
            "venue_id": "351ac0b1",
            "outcome_method": "D/L",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["total"] == 1
    assert body["data"][0]["match_id"] == "1082648"


def test_pagination_and_total_count() -> None:
    r1 = client.get(f"{API_V1_PREFIX}/matches", params={"season": "2024", "page": 1, "page_size": 10})
    r2 = client.get(f"{API_V1_PREFIX}/matches", params={"season": "2024", "page": 2, "page_size": 10})
    assert r1.status_code == 200 and r2.status_code == 200
    b1, b2 = r1.json(), r2.json()
    assert b1["meta"]["total"] == b2["meta"]["total"]
    ids_1 = {m["match_id"] for m in b1["data"]}
    ids_2 = {m["match_id"] for m in b2["data"]}
    assert len(ids_1) == 10 and len(ids_2) == 10
    assert ids_1.isdisjoint(ids_2)


def test_invalid_page_and_page_size_return_422() -> None:
    r_page = client.get(f"{API_V1_PREFIX}/matches", params={"page": 0})
    r_size = client.get(f"{API_V1_PREFIX}/matches", params={"page_size": 101})
    assert r_page.status_code == 422
    assert r_size.status_code == 422
    assert r_page.json()["error"]["code"] == "VALIDATION_ERROR"
    assert r_size.json()["error"]["code"] == "VALIDATION_ERROR"


def test_invalid_date_range_returns_400() -> None:
    resp = client.get(
        f"{API_V1_PREFIX}/matches",
        params={"date_from": "2024-05-01", "date_to": "2024-04-01"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "INVALID_DATE_RANGE"


def test_existing_match_detail_normal_and_super_over() -> None:
    # Double Super Over match 1216517 (MI vs KXIP, 2020/21)
    resp = client.get(f"{API_V1_PREFIX}/matches/1216517")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    d = body["data"]
    assert d["match_id"] == "1216517"
    assert d["season"] == "2020/21"
    assert d["venue"]["venue_id"] == "a48e1e3a"
    assert d["venue"]["city"] is None  # not invented when missing
    assert len(d["teams"]) == 2
    assert {t["team_id"] for t in d["teams"]} == {"mi", "pbks"}
    assert d["toss"]["winner_team_id"] == "mi"
    assert d["outcome"]["result"] == "tie"
    assert d["outcome"]["winner_team_id"] is None
    assert d["player_of_match"]["raw_name"] == "KL Rahul"
    assert d["super_over"]["has_super_over"] is True
    assert d["super_over"]["innings_count"] == 6
    assert d["super_over"]["super_over_innings_count"] == 4
    assert d["super_over"]["eliminator_team_id"] == "pbks"
    assert d["super_over"]["raw_eliminator"] == "Kings XI Punjab"


def test_nonexistent_match_returns_404_match_not_found() -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches/9999999")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "MATCH_NOT_FOUND"
    assert "9999999" in body["error"]["message"]
