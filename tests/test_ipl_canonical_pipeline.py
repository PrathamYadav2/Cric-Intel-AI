"""Comprehensive reconciliation and integrity tests for Phase 2 IPL Parquet outputs."""

import json
import zipfile

import pandas as pd
import pytest

from src.config.paths import (
    INGESTION_MANIFEST_JSON,
    PHASE2_INGESTION_REPORT,
    PROCESSED_TABLES,
    SOURCE_IPL_ZIP,
)
from src.ingestion.pipeline import run_ipl_ingestion


@pytest.fixture(scope="module")
def tables() -> dict[str, pd.DataFrame]:
    """Load all eight processed canonical Parquet tables once per test module."""
    return {name: pd.read_parquet(path) for name, path in PROCESSED_TABLES.items()}


def test_all_parquet_files_exist() -> None:
    for name, path in PROCESSED_TABLES.items():
        assert path.is_file(), f"Missing Parquet output for {name}: {path}"
    assert PHASE2_INGESTION_REPORT.is_file()
    assert INGESTION_MANIFEST_JSON.is_file()


def test_expected_row_counts(tables: dict[str, pd.DataFrame]) -> None:
    assert len(tables["matches"]) == 1243
    assert len(tables["match_teams"]) == 2486
    assert len(tables["innings"]) == 2514
    assert len(tables["deliveries"]) == 295732
    assert len(tables["teams"]) == 15
    assert len(tables["venues"]) == 591
    assert len(tables["players"]) == 18698
    assert int(tables["players"]["is_ipl_player"].sum()) == 964
    assert len(tables["player_aliases"]) == 8518


def test_primary_key_uniqueness(tables: dict[str, pd.DataFrame]) -> None:
    assert tables["matches"]["match_id"].is_unique
    assert tables["teams"]["team_id"].is_unique
    assert tables["players"]["player_id"].is_unique
    assert tables["venues"]["venue_id"].is_unique
    assert tables["innings"]["innings_id"].is_unique
    assert tables["deliveries"]["delivery_id"].is_unique
    assert not tables["match_teams"].duplicated(subset=["match_id", "team_id"]).any()
    assert not tables["player_aliases"].duplicated(subset=["player_id", "alias_name", "source"]).any()


def test_foreign_key_integrity(tables: dict[str, pd.DataFrame]) -> None:
    match_ids = set(tables["matches"]["match_id"])
    team_ids = set(tables["teams"]["team_id"])
    player_ids = set(tables["players"]["player_id"])
    venue_ids = set(tables["venues"]["venue_id"])
    innings_ids = set(tables["innings"]["innings_id"])

    assert set(tables["matches"]["venue_id"]).issubset(venue_ids)
    assert set(tables["matches"]["toss_winner_team_id"]).issubset(team_ids)
    assert set(tables["matches"]["winner_team_id"].dropna()).issubset(team_ids)
    assert set(tables["matches"]["eliminator_team_id"].dropna()).issubset(team_ids)
    assert set(tables["matches"]["player_of_match_id"].dropna()).issubset(player_ids)

    assert set(tables["match_teams"]["match_id"]).issubset(match_ids)
    assert set(tables["match_teams"]["team_id"]).issubset(team_ids)

    assert set(tables["player_aliases"]["player_id"]).issubset(player_ids)

    assert set(tables["innings"]["match_id"]).issubset(match_ids)
    assert set(tables["innings"]["batting_team_id"]).issubset(team_ids)
    assert set(tables["innings"]["bowling_team_id"]).issubset(team_ids)

    deliv = tables["deliveries"]
    assert set(deliv["match_id"]).issubset(match_ids)
    assert set(deliv["innings_id"]).issubset(innings_ids)
    assert set(deliv["batter_id"]).issubset(player_ids)
    assert set(deliv["bowler_id"]).issubset(player_ids)
    assert set(deliv["non_striker_id"]).issubset(player_ids)
    assert set(deliv["player_out_id"].dropna()).issubset(player_ids)


def test_innings_and_deliveries_internal_reconciliation(tables: dict[str, pd.DataFrame]) -> None:
    inn = tables["innings"].set_index("innings_id")
    deliv = tables["deliveries"]

    # Delivery-level arithmetic check: runs_total == runs_batter + runs_extras
    assert (deliv["runs_total"] == deliv["runs_batter"] + deliv["runs_extras"]).all()

    # Extras breakdown sum check
    extras_sum = (
        deliv["extras_wides"]
        + deliv["extras_noballs"]
        + deliv["extras_byes"]
        + deliv["extras_legbyes"]
        + deliv["extras_penalty"]
    )
    assert (deliv["runs_extras"] == extras_sum).all()

    grouped = deliv.groupby("innings_id").agg(
        total_runs=("runs_total", "sum"),
        total_extras=("runs_extras", "sum"),
        total_wickets=("is_wicket", "sum"),
        total_deliveries=("delivery_id", "count"),
        legal_deliveries=("is_legal_delivery", "sum"),
    )
    assert len(grouped) == len(inn)
    for col in ["total_runs", "total_extras", "total_wickets", "total_deliveries", "legal_deliveries"]:
        assert (inn[col] == grouped.loc[inn.index, col]).all(), f"Mismatch in innings.{col}"


def test_source_to_parquet_full_reconciliation(tables: dict[str, pd.DataFrame]) -> None:
    src_runs = 0
    src_extras = 0
    src_wickets = 0
    src_wides = 0
    src_noballs = 0
    src_byes = 0
    src_legbyes = 0
    src_penalty = 0
    src_innings_runs: dict[str, int] = {}

    with zipfile.ZipFile(SOURCE_IPL_ZIP, "r") as zf:
        for name in sorted(zf.namelist()):
            if not name.endswith(".json"):
                continue
            mid = name[:-5]
            payload = json.loads(zf.read(name))
            for idx, inn in enumerate(payload.get("innings", []), start=1):
                inn_id = f"{mid}_inn_{idx}"
                inn_r = 0
                for ov in inn.get("overs", []):
                    for dlv in ov.get("deliveries", []):
                        r_tot = int(dlv["runs"]["total"])
                        r_ext = int(dlv["runs"]["extras"])
                        src_runs += r_tot
                        src_extras += r_ext
                        inn_r += r_tot
                        src_wickets += len(dlv.get("wickets", []))
                        ext = dlv.get("extras") or {}
                        src_wides += int(ext.get("wides", 0))
                        src_noballs += int(ext.get("noballs", 0))
                        src_byes += int(ext.get("byes", 0))
                        src_legbyes += int(ext.get("legbyes", 0))
                        src_penalty += int(ext.get("penalty", 0))
                src_innings_runs[inn_id] = inn_r

    deliv = tables["deliveries"]
    assert int(deliv["runs_total"].sum()) == src_runs
    assert int(deliv["runs_extras"].sum()) == src_extras
    assert int(deliv["is_wicket"].sum()) == src_wickets
    assert int(deliv["extras_wides"].sum()) == src_wides
    assert int(deliv["extras_noballs"].sum()) == src_noballs
    assert int(deliv["extras_byes"].sum()) == src_byes
    assert int(deliv["extras_legbyes"].sum()) == src_legbyes
    assert int(deliv["extras_penalty"].sum()) == src_penalty

    inn_map = tables["innings"].set_index("innings_id")["total_runs"].to_dict()
    assert inn_map == src_innings_runs


def test_team_and_venue_mapping_and_raw_preservation(tables: dict[str, pd.DataFrame]) -> None:
    raw_teams = set(tables["match_teams"]["raw_team_name"])
    assert len(raw_teams) == 19
    assert "Delhi Daredevils" in raw_teams
    assert "Delhi Capitals" in raw_teams
    assert "Kings XI Punjab" in raw_teams
    assert "Punjab Kings" in raw_teams

    # Verify Feroz Shah Kotla, Delhi mapped cleanly while raw string is preserved
    fsk = tables["matches"][tables["matches"]["raw_venue_name"] == "Feroz Shah Kotla, Delhi"]
    assert len(fsk) == 74
    assert (fsk["venue_id"] == "eef26f35").all()
    assert tables["matches"]["venue_id"].notna().all()


def test_super_overs_and_double_super_over(tables: dict[str, pd.DataFrame]) -> None:
    matches = tables["matches"]
    innings = tables["innings"]
    deliv = tables["deliveries"]
    mt = tables["match_teams"]

    so_matches = matches[matches["innings_count"] > 2]
    assert len(so_matches) == 16
    assert (so_matches["outcome_result"] == "tie").all()
    assert so_matches["eliminator_team_id"].notna().all()
    assert so_matches["winner_team_id"].isna().all()

    # Tie matches should keep is_match_winner False on match_teams
    so_mt = mt[mt["match_id"].isin(so_matches["match_id"])]
    assert not so_mt["is_match_winner"].any()

    # Double super over match 1216517
    m1216517 = matches[matches["match_id"] == "1216517"].iloc[0]
    assert m1216517["innings_count"] == 6

    so_innings = innings[innings["is_super_over"]]
    assert len(so_innings) == 34
    so_delivs = deliv[deliv["is_super_over"]]
    assert (so_delivs["phase"] == "super_over").all()


def test_shortened_innings_phases_and_missing_values(tables: dict[str, pd.DataFrame]) -> None:
    matches = tables["matches"]
    deliv = tables["deliveries"]

    # Verified nullable counts
    assert int(matches["city"].isna().sum()) == 51
    assert int(matches["player_of_match_id"].isna().sum()) == 9
    assert int((matches["date_count"] == 2).sum()) == 2
    assert int((matches["outcome_method"] == "D/L").sum()) == 23

    # Required non-null columns
    for col in ["match_id", "season", "match_date", "venue_id", "toss_winner_team_id"]:
        assert matches[col].notna().all()

    # Check shortened innings 1082648 inn 2 and 1178424 have shortened_post_powerplay
    d_dl = deliv[(deliv["match_id"] == "1082648") & (deliv["innings_number"] == 2)]
    assert set(d_dl["phase"]) == {"powerplay", "shortened_post_powerplay"}
    assert "middle" not in set(d_dl["phase"])


def test_player_aliases_coverage(tables: dict[str, pd.DataFrame]) -> None:
    aliases = tables["player_aliases"]
    assert set(aliases["source"]) == {"names_csv", "ipl_json_registry"}
    saini = aliases[aliases["player_id"] == "21d4e29b"]["alias_name"].tolist()
    assert "NA Saini" in saini and "Navdeep Saini" in saini


def test_manifest_matches_outputs(tables: dict[str, pd.DataFrame]) -> None:
    manifest = json.loads(INGESTION_MANIFEST_JSON.read_text(encoding="utf-8"))
    for name, df in tables.items():
        assert manifest["row_counts"][name] == len(df)
    assert manifest["reconciliation_summary"]["total_runs"] == int(tables["deliveries"]["runs_total"].sum())
    assert manifest["reconciliation_summary"]["total_extras"] == int(tables["deliveries"]["runs_extras"].sum())
    assert manifest["reconciliation_summary"]["total_wickets"] == int(tables["deliveries"]["is_wicket"].sum())


def test_overwrite_protection_blocks_existing_files() -> None:
    with pytest.raises(FileExistsError):
        run_ipl_ingestion(allow_overwrite=False)
