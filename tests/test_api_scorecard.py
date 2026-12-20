"""Integration and reconciliation tests for Match Scorecard API (`/api/v1/matches/{match_id}/scorecard`)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api.main import API_V1_PREFIX, create_app
from src.config.paths import PROCESSED_TABLES

client = TestClient(create_app())


@pytest.mark.parametrize(
    "match_id",
    [
        "1082591",  # Normal 20-over match (SRH vs RCB)
        "1082648",  # D/L rain-shortened playoff Eliminator (SRH vs KKR)
        "1216517",  # Double Super Over tie (MI vs KXIP, 6 innings)
        "1082628",  # Retired hurt case (KH Pandya retired hurt, MI won by 5 wickets)
        "1304066",  # Retired out case (R Ashwin retired out)
        "501265",   # Abandoned 1-innings no-result match
    ],
)
def test_scorecard_reconciles_against_innings_and_deliveries(match_id: str) -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches/{match_id}/scorecard")
    assert resp.status_code == 200

    body = resp.json()
    assert set(body.keys()) == {"data", "meta", "provenance"}
    assert body["provenance"]["pipeline_version"] == "0.2.0-phase2"

    inn_src = pd.read_parquet(
        PROCESSED_TABLES["innings"],
        filters=[("match_id", "==", match_id)],
    ).sort_values("innings_number")
    delivs_src = pd.read_parquet(
        PROCESSED_TABLES["deliveries"],
        filters=[("match_id", "==", match_id)],
    )

    innings_cards = body["data"]["innings"]
    assert len(innings_cards) == len(inn_src)
    assert body["meta"]["innings_count"] == len(inn_src)

    for card, (_, src_row) in zip(innings_cards, inn_src.iterrows()):
        inn_num = int(src_row["innings_number"])
        inn_delivs = delivs_src[delivs_src["innings_number"] == inn_num]

        # 1. Total runs reconcile with innings.parquet
        assert card["total_runs"] == int(src_row["total_runs"])

        # 2. Raw wicket events reconcile with innings.parquet; retired hurt excluded from FOW
        assert card["raw_wicket_events"] == int(src_row["total_wickets"])
        assert card["total_wickets"] + card["retired_hurt_count"] == int(src_row["total_wickets"])
        assert len(card["fall_of_wickets"]) == card["total_wickets"]

        # 3. Batter runs + extras == innings total
        batter_runs_sum = sum(b["runs"] for b in card["batting"])
        assert batter_runs_sum + card["extras"]["total"] == card["total_runs"]
        assert (
            card["extras"]["wides"]
            + card["extras"]["noballs"]
            + card["extras"]["byes"]
            + card["extras"]["legbyes"]
            + card["extras"]["penalty"]
            == card["extras"]["total"]
        )
        assert card["extras"]["total"] == int(src_row["total_extras"])

        # 4. Legal balls & overs match
        assert card["legal_balls"] == int(src_row["legal_deliveries"])
        expected_overs = f"{int(src_row['legal_deliveries']) // 6}.{int(src_row['legal_deliveries']) % 6}"
        assert card["overs"] == expected_overs

        # 5. Bowling legal balls, runs conceded & wickets reconcile
        assert sum(bw["legal_balls"] for bw in card["bowling"]) == card["legal_balls"]
        expected_conceded = int(
            (inn_delivs["runs_batter"] + inn_delivs["extras_wides"] + inn_delivs["extras_noballs"]).sum()
        )
        assert sum(bw["runs_conceded"] for bw in card["bowling"]) == expected_conceded

        # 6. Bowler-creditable wickets follow Phase 3 rules (excludes run out, retired hurt/out)
        non_bowler_outs = int(
            inn_delivs["wicket_kind"].isin(["run out", "retired hurt", "retired out", "obstructing the field"]).sum()
        )
        assert sum(bw["wickets"] for bw in card["bowling"]) + non_bowler_outs == card["raw_wicket_events"]

        # 7. Fall of Wickets sorted in exact ascending delivery_seq order
        seqs = [f["delivery_seq"] for f in card["fall_of_wickets"]]
        assert seqs == sorted(seqs)
        assert [f["wicket_number"] for f in card["fall_of_wickets"]] == list(range(1, len(seqs) + 1))


def test_scorecard_retired_hurt_vs_retired_out_and_maiden_overs() -> None:
    # 1082628 inn 2: KH Pandya retired hurt -> 5 team wickets, not in FOW
    r_rh = client.get(f"{API_V1_PREFIX}/matches/1082628/scorecard").json()["data"]
    inn2 = r_rh["innings"][1]
    assert inn2["total_wickets"] == 5
    assert inn2["retired_hurt_count"] == 1
    assert inn2["raw_wicket_events"] == 6
    krunal = [b for b in inn2["batting"] if b["player_id"] == "5b8c830e"][0]
    assert krunal["dismissal_status"] == "retired hurt"
    assert krunal["dismissal_text"] == "retired hurt"

    # 1304066 inn 1: R Ashwin retired out -> counted in FOW & dismissal_status == "out"
    r_ro = client.get(f"{API_V1_PREFIX}/matches/1304066/scorecard").json()["data"]
    inn1 = r_ro["innings"][0]
    assert inn1["retired_hurt_count"] == 0
    assert inn1["total_wickets"] == 6
    ashwin = [b for b in inn1["batting"] if b["player_id"] == "495d42a5"][0]
    assert ashwin["dismissal_status"] == "out"
    assert ashwin["dismissal_text"] == "retired out"
    assert any(f["player_out_id"] == "495d42a5" and f["wicket_kind"] == "retired out" for f in inn1["fall_of_wickets"])

    # 1082591: check bowling figures & maidens type/non-negativity
    r_norm = client.get(f"{API_V1_PREFIX}/matches/1082591/scorecard").json()["data"]
    for inn in r_norm["innings"]:
        assert all(bw["maidens"] >= 0 for bw in inn["bowling"])


def test_scorecard_super_over_innings_work_independently() -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches/1216517/scorecard")
    assert resp.status_code == 200
    innings_cards = resp.json()["data"]["innings"]
    assert len(innings_cards) == 6
    assert [c["is_super_over"] for c in innings_cards] == [False, False, True, True, True, True]
    # Check each Super Over innings has valid independent totals and legal balls <= 6
    for so_card in innings_cards[2:]:
        assert so_card["legal_balls"] <= 6
        assert sum(b["runs"] for b in so_card["batting"]) + so_card["extras"]["total"] == so_card["total_runs"]


def test_scorecard_unknown_match_returns_404() -> None:
    resp = client.get(f"{API_V1_PREFIX}/matches/9999999/scorecard")
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "MATCH_NOT_FOUND"
