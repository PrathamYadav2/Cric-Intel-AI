"""Final Integration, Parquet Parity, Module 8 Workflow & Performance Validation for Module 7 (Phase I.5)."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import time
import tracemalloc

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from src.analytics.coaching_assessment import clear_coaching_assessment_cache
from src.analytics.player_dna import clear_player_dna_cache
from src.api.main import API_V1_PREFIX, create_app
from src.api.routers.practice import get_db_path
from src.config.paths import DATA_DIR, UNIVERSAL_TABLES
from src.services import sqlite_store

_NON_BOWLER_WICKET_KINDS = {
    "run out",
    "retired hurt",
    "retired out",
    "retired not out",
    "obstructing the field",
    "handled the ball",
    "hit the ball twice",
    "timed out",
}


@pytest.fixture()
def isolated_coach_app(tmp_path: Path) -> tuple[TestClient, Path]:
    clear_player_dna_cache()
    clear_coaching_assessment_cache()
    db_file = tmp_path / "phase_i5_validation.db"
    sqlite_store.init_db(db_file)
    app = create_app()
    app.dependency_overrides[get_db_path] = lambda: db_file
    return TestClient(app), db_file


def _raw_parquet_batting_bowling(player_id: str, canonical_format: str, gender: str) -> dict[str, float | int]:
    """Independently compute raw batting/bowling totals straight from universal Parquet tables."""
    matches = pd.read_parquet(
        UNIVERSAL_TABLES["matches"],
        columns=["match_id", "canonical_format", "format_group", "gender", "balls_per_over"],
        filters=[("canonical_format", "==", canonical_format), ("gender", "==", gender)],
    )
    mids = matches["match_id"].tolist()
    fg = str(matches.iloc[0]["format_group"])
    bpo = 5 if canonical_format == "Hundred" else 6

    deliv = pd.read_parquet(
        UNIVERSAL_TABLES["deliveries"],
        columns=[
            "match_id",
            "innings_id",
            "batter_id",
            "non_striker_id",
            "player_out_id",
            "bowler_id",
            "runs_batter",
            "extras_wides",
            "extras_noballs",
            "is_legal_delivery",
            "is_wicket",
            "wicket_kind",
            "is_super_over",
        ],
        filters=[
            ("format_group", "==", fg),
            ("gender", "==", gender),
            ("is_super_over", "==", False),
            ("match_id", "in", mids),
        ],
    )

    # Raw batting (strictly excluding wide balls from balls_faced)
    bat_rows = deliv[deliv["batter_id"] == player_id]
    bat_runs = int(bat_rows["runs_batter"].sum())
    bat_balls = int((bat_rows["extras_wides"].fillna(0) == 0).sum())
    out_rows = deliv[
        (deliv["player_out_id"] == player_id)
        & deliv["is_wicket"].fillna(False)
        & (~deliv["wicket_kind"].fillna("").isin(["retired hurt", "retired not out"]))
    ]
    dismissals = int(len(out_rows))
    bat_sr = round((bat_runs / bat_balls) * 100.0, 2) if bat_balls > 0 else None

    # Raw bowling
    bowl_rows = deliv[deliv["bowler_id"] == player_id]
    legal_balls = int(bowl_rows["is_legal_delivery"].fillna(True).sum())
    runs_conceded = int(
        (
            bowl_rows["runs_batter"].fillna(0)
            + bowl_rows["extras_wides"].fillna(0)
            + bowl_rows["extras_noballs"].fillna(0)
        ).sum()
    )
    wkts = int(
        len(
            bowl_rows[
                bowl_rows["is_wicket"].fillna(False)
                & (~bowl_rows["wicket_kind"].fillna("").isin(_NON_BOWLER_WICKET_KINDS))
            ]
        )
    )
    economy = round((runs_conceded * bpo) / float(legal_balls), 2) if legal_balls > 0 else None

    return {
        "bat_runs": bat_runs,
        "bat_balls": bat_balls,
        "dismissals": dismissals,
        "bat_sr": bat_sr or 0.0,
        "legal_balls": legal_balls,
        "runs_conceded": runs_conceded,
        "wickets": wkts,
        "economy": economy or 0.0,
        "bpo": bpo,
    }


@pytest.mark.parametrize(
    ("player_id", "canonical_format", "gender", "expected_role"),
    [
        ("ba607b88", "T20I", "male", "batter"),
        ("14f96089", "T20I", "male", "bowler"),
        ("be150fc8", "T20I", "female", "all_rounder"),
        ("4a8a2e3b", "ODI", "male", "wicketkeeper_batter"),
        ("52d1dbc8", "Hundred", "female", "wicketkeeper_batter"),
        ("5f26f677", "Hundred", "male", "batter"),
        ("e087956b", "Test", "male", "all_rounder"),
        ("ac3e14ed", "First-Class", "male", "batter"),
        ("e64c10dd", "List-A", "male", "batter"),
        ("f13d3eba", "List-A", "female", "all_rounder"),
        ("27e003ce", "T20", "female", "batter"),
    ],
)
def test_raw_parquet_parity_across_all_seven_formats_and_genders(
    isolated_coach_app: tuple[TestClient, Path],
    player_id: str,
    canonical_format: str,
    gender: str,
    expected_role: str,
) -> None:
    client, _ = isolated_coach_app
    raw = _raw_parquet_batting_bowling(player_id, canonical_format, gender)

    resp = client.get(
        f"{API_V1_PREFIX}/coaching/assessment/{player_id}",
        params={
            "scope": "universal",
            "canonical_format": canonical_format,
            "gender": gender,
            "include_cohort_comparison": False,
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["canonical_format"] == canonical_format
    assert data["gender"] == gender
    assert data["balls_per_over"] == raw["bpo"]
    assert data["role_classification"]["role"] == expected_role

    bat = data["measured_performance"]["batting"]
    bowl = data["measured_performance"]["bowling"]

    assert bat["runs"] == raw["bat_runs"]
    assert bat["balls_faced"] == raw["bat_balls"]
    assert bat["dismissals"] == raw["dismissals"]
    if raw["bat_balls"] > 0:
        assert abs(float(bat["strike_rate"]) - float(raw["bat_sr"])) <= 0.02

    assert bowl["legal_balls"] == raw["legal_balls"]
    assert bowl["runs_conceded"] == raw["runs_conceded"]
    assert bowl["wickets"] == raw["wickets"]
    if raw["legal_balls"] > 0:
        assert abs(float(bowl["economy"]) - float(raw["economy"])) <= 0.02


def test_full_goal_practice_roadmap_and_profile_persistence_lifecycle(
    isolated_coach_app: tuple[TestClient, Path],
) -> None:
    client, db_path = isolated_coach_app

    # 1. Create -> edit -> reload coaching profile
    r_p1 = client.post(
        f"{API_V1_PREFIX}/coaching/profile",
        json={
            "profile_name": "I.5 Validation Profile",
            "linked_player_id": "14f96089",
            "preferred_format": "T20I",
            "gender": "male",
            "self_reported_role": "bowler",
            "batting_hand": "right",
            "bowling_style": "Right-arm leg-spin",
            "weekly_practice_hours": 7.0,
        },
    )
    assert r_p1.status_code == 200
    pid = r_p1.json()["data"]["id"]

    r_p2 = client.post(
        f"{API_V1_PREFIX}/coaching/profile",
        json={
            "profile_id": pid,
            "profile_name": "I.5 Validation Profile",
            "linked_player_id": "14f96089",
            "preferred_format": "T20I",
            "gender": "male",
            "self_reported_role": "bowler",
            "weekly_practice_hours": 9.5,
        },
    )
    assert r_p2.status_code == 200
    assert r_p2.json()["data"]["weekly_practice_hours"] == 9.5

    # 2. Save roadmap + verify duplicate prevention
    r_rm1 = client.post(
        f"{API_V1_PREFIX}/coaching/roadmap",
        json={
            "player_id": "14f96089",
            "profile_id": pid,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "include_cohort_comparison": False,
            "persist": True,
        },
    )
    assert r_rm1.status_code == 200
    rm_id = r_rm1.json()["data"]["saved_roadmap"]["id"]
    first_ms = r_rm1.json()["data"]["roadmap"]["measurable_milestones"][0]["milestone_id"]

    r_rm2 = client.post(
        f"{API_V1_PREFIX}/coaching/roadmap",
        json={
            "player_id": "14f96089",
            "profile_id": pid,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
            "include_cohort_comparison": False,
            "persist": True,
        },
    )
    assert r_rm2.json()["data"]["duplicate_prevented"] is True
    assert r_rm2.json()["data"]["saved_roadmap"]["id"] == rm_id

    # 3. Commit goals + planned starter drills -> verify active & no duplicate
    r_commit = client.post(
        f"{API_V1_PREFIX}/coaching/goals/commit",
        json={
            "player_id": "14f96089",
            "roadmap_id": rm_id,
            "log_starter_practice_entries": True,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert r_commit.status_code == 200
    c_data = r_commit.json()["data"]
    assert c_data["committed_count"] >= 2
    assert all(g["status"] == "active" for g in c_data["committed_goals"])

    r_commit2 = client.post(
        f"{API_V1_PREFIX}/coaching/goals/commit",
        json={
            "player_id": "14f96089",
            "roadmap_id": rm_id,
            "log_starter_practice_entries": True,
            "scope": "universal",
            "canonical_format": "T20I",
            "gender": "male",
        },
    )
    assert r_commit2.json()["data"]["committed_count"] == 0
    assert r_commit2.json()["data"]["skipped_duplicate_count"] == c_data["committed_count"]

    # 4. Log real practice session + update entry completion + complete ONE goal in Module 8
    starter_entry = c_data["starter_session"]["entries"][0]
    r_ent_upd = client.put(
        f"{API_V1_PREFIX}/practice/entries/{starter_entry['id']}",
        json={
            "skill_category": starter_entry["skill_category"],
            "drill_name": starter_entry["drill_name"],
            "target": 24,
            "actual": 22,
            "unit": "balls",
            "rating": 5,
            "notes": "Completed cleanly in net session",
        },
    )
    assert r_ent_upd.status_code == 200

    first_goal = c_data["committed_goals"][0]
    r_goal_done = client.put(
        f"{API_V1_PREFIX}/practice/goals/{first_goal['id']}",
        json={
            "title": first_goal["title"],
            "description": first_goal.get("description"),
            "goal_category": first_goal["goal_category"],
            "target_value": first_goal["target_value"],
            "current_value": first_goal["target_value"],
            "unit": first_goal["unit"],
            "start_date": first_goal["start_date"],
            "target_date": first_goal["target_date"],
            "status": "completed",
        },
    )
    assert r_goal_done.status_code == 200
    assert r_goal_done.json()["data"]["status"] == "completed"

    # Update roadmap milestone cleanly
    assert (
        client.patch(
            f"{API_V1_PREFIX}/coaching/roadmaps/{rm_id}",
            json={"milestone_updates": {first_ms: "completed"}},
        ).status_code
        == 200
    )

    # 5. Simulate browser refresh via fresh TestClient pointing to same SQLite DB
    app2 = create_app()
    app2.dependency_overrides[get_db_path] = lambda: db_path
    client2 = TestClient(app2)

    r_prog = client2.get(f"{API_V1_PREFIX}/coaching/progress")
    assert r_prog.status_code == 200
    p_sum = r_prog.json()["data"]
    assert p_sum["goals_summary"]["completed_goals"] == 1
    assert p_sum["goals_summary"]["active_goals"] == c_data["committed_count"] - 1
    assert p_sum["skill_breakdown"][starter_entry["skill_category"]]["avg_rating"] == 5.0

    r_assess = client2.get(
        f"{API_V1_PREFIX}/coaching/assessment/14f96089",
        params={"profile_id": pid, "scope": "universal", "canonical_format": "T20I", "gender": "male", "include_cohort_comparison": False},
    )
    assert r_assess.status_code == 200
    a_data = r_assess.json()["data"]
    assert a_data["linked_profile"]["weekly_practice_hours"] == 9.5
    assert a_data["practice_reassessment"]["completed_player_goals_count"] == 1
    assert a_data["practice_reassessment"]["active_player_goals_count"] == c_data["committed_count"] - 1

    # 6. Delete profile cascades to owned roadmaps while preserving Module 8 Practice Tracker goals (ON DELETE SET NULL)
    assert client2.delete(f"{API_V1_PREFIX}/coaching/profile/{pid}").status_code == 200
    assert len(client2.get(f"{API_V1_PREFIX}/coaching/roadmaps", params={"player_id": "14f96089"}).json()["data"]) == 0
    assert client2.get(f"{API_V1_PREFIX}/practice/goals").json()["meta"]["total"] == c_data["committed_count"]


def test_coach_endpoints_latency_memory_and_app_db_untouched(
    isolated_coach_app: tuple[TestClient, Path],
) -> None:
    client, _ = isolated_coach_app
    prod_db = DATA_DIR / "app.db"
    pre_counts: dict[str, int] = {}
    if prod_db.exists():
        with sqlite3.connect(str(prod_db)) as conn:
            for (tbl,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                pre_counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])

    clear_player_dna_cache()
    clear_coaching_assessment_cache()

    tracemalloc.start()
    t0 = time.perf_counter()
    r_cold = client.get(
        f"{API_V1_PREFIX}/coaching/assessment/ba607b88",
        params={"scope": "universal", "canonical_format": "T20I", "gender": "male", "include_cohort_comparison": True},
    )
    cold_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert r_cold.status_code == 200
    assert peak_bytes < 160 * 1024 * 1024

    t1 = time.perf_counter()
    r_warm = client.get(
        f"{API_V1_PREFIX}/coaching/assessment/ba607b88",
        params={"scope": "universal", "canonical_format": "T20I", "gender": "male", "include_cohort_comparison": True},
    )
    warm_ms = (time.perf_counter() - t1) * 1000.0
    assert r_warm.status_code == 200
    assert r_warm.json()["meta"]["cache_hit"] is True
    assert warm_ms < 250.0
    assert cold_ms >= 0.0

    # Check 22 curated drills over API
    r_drills = client.get(f"{API_V1_PREFIX}/coaching/drills")
    assert r_drills.status_code == 200
    assert r_drills.json()["meta"]["total"] == 22

    # Verify production app.db remained 100% untouched
    if prod_db.exists():
        with sqlite3.connect(str(prod_db)) as conn:
            for tbl, expected in pre_counts.items():
                assert int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]) == expected
