"""Module 9 backend tests: Strategy Lab revisions, duplicate, compare & cross-module orchestration."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.services import sqlite_store


@pytest.fixture()
def phase9_client(tmp_path: Path) -> tuple[TestClient, Path]:
    temp_db = tmp_path / "test_phase9_strategy.db"
    sqlite_store.init_db(temp_db)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: temp_db
    return TestClient(app), temp_db


def test_plan_revisions_duplicate_restore_and_compare(phase9_client: tuple[TestClient, Path]) -> None:
    client, db_path = phase9_client
    # Legacy row inserted directly without revision rows must migrate/backfill cleanly
    with sqlite_store.get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO tactical_plans
                (id, title, description, plan_type, match_format, team_id, opponent_team_id,
                 plan_data, status, created_at, updated_at)
            VALUES (55, 'Legacy Plan', 'Orig desc', 'match_strategy', 'T20I', 'male_intl_india',
                    'male_intl_australia', '{"notes": "v1 notes"}', 'active',
                    '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')
            """
        )

    # Updating legacy plan backfills v1 baseline + creates v2 snapshot
    upd = client.put(
        f"{API_V1_PREFIX}/strategy/plans/55",
        json={
            "title": "Legacy Plan Updated",
            "description": "Added phase plans",
            "plan_type": "match_strategy",
            "match_format": "T20I",
            "gender": "male",
            "competition": "ICC Men's T20 World Cup",
            "team_id": "male_intl_india",
            "opponent_team_id": "male_intl_australia",
            "status": "active",
            "change_summary": "Added powerplay and death targets",
            "plan_data": {
                "notes": "v2 notes",
                "phase_wise_plans": {"powerplay": "54+ runs", "middle": "Attack spin", "death": "Yorkers"},
                "assumptions": ["Good batting surface"],
                "evidence_sources": ["Module 3 T20I brief"],
            },
        },
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["revision_number"] == 2
    assert upd.json()["data"]["gender"] == "male"

    revs_resp = client.get(f"{API_V1_PREFIX}/strategy/plans/55/revisions")
    assert revs_resp.status_code == 200
    revs = revs_resp.json()["data"]
    assert len(revs) == 2
    assert [r["revision_number"] for r in revs] == [2, 1]
    rev1_id = revs[1]["id"]

    # Duplicate plan into a new draft copy
    dup_resp = client.post(
        f"{API_V1_PREFIX}/strategy/plans/55/duplicate",
        json={"title": "Legacy Plan (MCG Variant)", "status": "draft"},
    )
    assert dup_resp.status_code == 201
    dup_plan = dup_resp.json()["data"]
    assert dup_plan["parent_plan_id"] == 55
    assert dup_plan["title"] == "Legacy Plan (MCG Variant)"
    assert dup_plan["revision_number"] == 1

    # Filter list by gender & search q
    flt = client.get(
        f"{API_V1_PREFIX}/strategy/plans",
        params={"gender": "male", "q": "MCG Variant"},
    )
    assert flt.status_code == 200
    assert len(flt.json()["data"]) == 1

    # Restore plan 55 back to v1 -> produces v3
    rst = client.post(f"{API_V1_PREFIX}/strategy/plans/55/revisions/{rev1_id}/restore")
    assert rst.status_code == 200
    assert rst.json()["data"]["revision_number"] == 3
    assert rst.json()["data"]["plan_data"]["notes"] == "v1 notes"

    # Compare restored plan #55 (v1 data) against duplicate plan
    cmp_resp = client.get(
        f"{API_V1_PREFIX}/strategy/plans/compare",
        params={"left_id": 55, "right_id": dup_plan["id"]},
    )
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()["data"]
    assert "phase_wise_plans" in cmp_data["changed_sections"]
    assert any(d["field"] == "title" and d["changed"] for d in cmp_data["metadata_diffs"])


def test_workspace_assemble_across_universal_formats_and_women_test_block(
    phase9_client: tuple[TestClient, Path],
) -> None:
    client, _ = phase9_client

    # 1. Men's T20I integrated Modules 3 + 4 + 5 + 6
    t20i = client.post(
        f"{API_V1_PREFIX}/strategy/workspace/assemble",
        json={
            "our_team_id": "male_intl_india",
            "opponent_team_id": "male_intl_australia",
            "canonical_format": "T20I",
            "gender": "male",
            "batter_id": "ba607b88",
            "bowler_id": "14f96089",
            "run_simulation": True,
            "run_decision_explanation": True,
        },
    )
    assert t20i.status_code == 200
    td = t20i.json()["data"]
    assert td["capabilities"]["balls_per_over"] == 6
    assert td["capabilities"]["is_multi_innings"] is False
    assert td["opponent_brief"]["opponent_team_name"] == "Australia"
    assert td["matchup_duel"]["summary"]["legal_balls"] >= 70
    assert td["scenario_comparison"]["is_estimate"] is True
    assert len(td["scenario_comparison"]["scenarios"]) == 2
    assert len(td["decision_explanation"]["attribution_result"]["model_explanations"]) >= 1

    # 2. Women's Hundred (5-ball overs)
    hun = client.post(
        f"{API_V1_PREFIX}/strategy/workspace/assemble",
        json={
            "our_team_id": "female_club_london_spirit",
            "opponent_team_id": "female_club_oval_invincibles",
            "canonical_format": "Hundred",
            "gender": "female",
            "run_simulation": True,
            "run_decision_explanation": False,
        },
    )
    assert hun.status_code == 200
    hd = hun.json()["data"]
    assert hd["capabilities"]["balls_per_over"] == 5
    assert hd["scenario_comparison"]["balls_per_over"] == 5

    # 3. Men's Test multi-innings (3-way draw/win probabilities)
    tst = client.post(
        f"{API_V1_PREFIX}/strategy/workspace/assemble",
        json={
            "our_team_id": "male_intl_india",
            "opponent_team_id": "male_intl_australia",
            "canonical_format": "Test",
            "gender": "male",
            "run_simulation": True,
            "run_decision_explanation": False,
        },
    )
    assert tst.status_code == 200
    tsd = tst.json()["data"]
    assert tsd["capabilities"]["is_multi_innings"] is True
    assert "4th_innings" in tsd["capabilities"]["innings_slots"]
    assert tsd["scenario_comparison"]["baseline_prediction"]["draw_probability"] is not None

    # 4. Women's Test blocked predictive cohort handled gracefully without 500
    wtst = client.post(
        f"{API_V1_PREFIX}/strategy/workspace/assemble",
        json={
            "our_team_id": "female_intl_australia",
            "opponent_team_id": "female_intl_england",
            "canonical_format": "Test",
            "gender": "female",
            "run_simulation": True,
            "run_decision_explanation": True,
        },
    )
    assert wtst.status_code == 200
    wtd = wtst.json()["data"]
    assert wtd["capabilities"]["predictive_model_supported"] is False
    assert "UNSUPPORTED_MODEL_COHORT" in (wtd["scenario_notice"] or "")
    assert wtd["scenario_comparison"] is None
    assert wtd["decision_explanation"] is None
