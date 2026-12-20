"""Comprehensive integrity and reconciliation tests for Universal multi-format Parquet outputs."""

import json
from pathlib import Path
import zipfile

import pandas as pd
import pyarrow.parquet as pq
import pytest

from src.config.paths import (
    INGESTION_MANIFEST_JSON,
    SOURCE_ALL_FEMALE_ZIP,
    SOURCE_ALL_MALE_ZIP,
    UNIVERSAL_INGESTION_MANIFEST_JSON,
    UNIVERSAL_INGESTION_REPORT,
    UNIVERSAL_TABLES,
)
from src.ingestion.registry_loader import load_registries
from src.ingestion.universal_pipeline import run_universal_ingestion


def test_universal_pipeline_dedup_domestic_filter_and_overwrite(tmp_path: Path) -> None:
    """Verify match_id deduplication, domestic filtering, Hive partition pruning, and overwrite guard."""
    registries = load_registries()

    # Pick 4 distinct matches from real archives + 1 duplicate across two temp ZIPs
    with zipfile.ZipFile(SOURCE_ALL_MALE_ZIP, "r") as zm:
        ipl_bytes = zm.read("1082591.json")
        test_bytes = zm.read("1030217.json")
        # Find one domestic County Championship match
        dom_name = next(
            n for n in zm.namelist()
            if n.endswith(".json") and '"County Championship"' in zm.read(n).decode("utf-8", errors="ignore")
        )
        dom_bytes = zm.read(dom_name)

    with zipfile.ZipFile(SOURCE_ALL_FEMALE_ZIP, "r") as zf:
        fem_bytes = zf.read("1483765.json")

    zip_a = tmp_path / "a.zip"
    zip_b = tmp_path / "b.zip"
    with zipfile.ZipFile(zip_a, "w") as za:
        za.writestr("1082591.json", ipl_bytes)
        za.writestr("1030217.json", test_bytes)
        za.writestr(Path(dom_name).name, dom_bytes)
    with zipfile.ZipFile(zip_b, "w") as zb:
        zb.writestr("1082591.json", ipl_bytes)  # intentional duplicate
        zb.writestr("1483765.json", fem_bytes)

    out_dir = tmp_path / "uni_out"
    out_tables = {
        "matches": out_dir / "matches.parquet",
        "teams": out_dir / "teams.parquet",
        "match_teams": out_dir / "match_teams.parquet",
        "players": out_dir / "players.parquet",
        "player_aliases": out_dir / "player_aliases.parquet",
        "venues": out_dir / "venues.parquet",
        "innings": out_dir / "innings.parquet",
        "deliveries": out_dir / "deliveries",
    }

    manifest_no_dom = run_universal_ingestion(
        batch_size=2,
        allow_overwrite=False,
        include_domestic=False,
        zip_paths=[zip_a, zip_b],
        output_tables=out_tables,
        manifest_path=tmp_path / "manifest.json",
        report_path=tmp_path / "report.md",
        registries=registries,
    )
    assert manifest_no_dom["row_counts"]["matches"] == 3
    assert manifest_no_dom["reconciliation_summary"]["duplicates_skipped"] == 1
    assert manifest_no_dom["reconciliation_summary"]["domestic_skipped"] == 1

    # Overwrite protection must block re-run with allow_overwrite=False
    with pytest.raises(FileExistsError):
        run_universal_ingestion(
            batch_size=2,
            allow_overwrite=False,
            include_domestic=True,
            zip_paths=[zip_a, zip_b],
            output_tables=out_tables,
            manifest_path=tmp_path / "manifest.json",
            report_path=tmp_path / "report.md",
            registries=registries,
        )

    # Re-run with allow_overwrite=True and include_domestic=True
    manifest_full = run_universal_ingestion(
        batch_size=2,
        allow_overwrite=True,
        include_domestic=True,
        zip_paths=[zip_a, zip_b],
        output_tables=out_tables,
        manifest_path=tmp_path / "manifest.json",
        report_path=tmp_path / "report.md",
        registries=registries,
    )
    assert manifest_full["row_counts"]["matches"] == 4
    assert manifest_full["reconciliation_summary"]["duplicates_skipped"] == 1
    assert manifest_full["reconciliation_summary"]["domestic_skipped"] == 0

    # Verify Hive partition pruning works cleanly
    test_deliv = pd.read_parquet(
        out_tables["deliveries"],
        columns=["match_id", "runs_total"],
        filters=[("format_group", "==", "Test_FC"), ("gender", "==", "male")],
    )
    assert set(test_deliv["match_id"].unique()) == {"1030217", Path(dom_name).stem}


@pytest.fixture(scope="module")
def uni_meta_tables() -> dict[str, pd.DataFrame]:
    """Load non-delivery universal Parquet tables once per module (low RAM)."""
    return {
        name: pd.read_parquet(path)
        for name, path in UNIVERSAL_TABLES.items()
        if name != "deliveries"
    }


def test_universal_outputs_exist() -> None:
    for name, path in UNIVERSAL_TABLES.items():
        if name == "deliveries":
            assert path.is_dir() and any(path.rglob("*.parquet")), f"Missing deliveries partitions: {path}"
        else:
            assert path.is_file(), f"Missing universal Parquet output for {name}: {path}"
    assert UNIVERSAL_INGESTION_MANIFEST_JSON.is_file()
    assert UNIVERSAL_INGESTION_REPORT.is_file()


def test_universal_coverage_and_primary_keys(uni_meta_tables: dict[str, pd.DataFrame]) -> None:
    matches = uni_meta_tables["matches"]
    teams = uni_meta_tables["teams"]
    players = uni_meta_tables["players"]
    venues = uni_meta_tables["venues"]
    innings = uni_meta_tables["innings"]
    match_teams = uni_meta_tables["match_teams"]
    aliases = uni_meta_tables["player_aliases"]

    assert len(matches) == 23241
    assert len(match_teams) == 46482
    assert set(matches["gender"].unique()) == {"male", "female"}
    assert {"Test", "ODI", "T20I", "T20", "Hundred", "First-Class", "List-A"}.issubset(
        set(matches["canonical_format"].unique())
    )
    assert set(matches["competition_tier"].unique()) == {"international", "major_franchise", "domestic"}

    # Primary key uniqueness
    assert matches["match_id"].is_unique
    assert teams["team_id"].is_unique
    assert players["player_id"].is_unique
    assert venues["venue_id"].is_unique
    assert innings["innings_id"].is_unique
    assert not match_teams.duplicated(subset=["match_id", "team_id"]).any()
    assert not aliases.duplicated(subset=["player_id", "alias_name", "source"]).any()


def test_universal_foreign_keys_and_ipl_reconciliation(uni_meta_tables: dict[str, pd.DataFrame]) -> None:
    matches = uni_meta_tables["matches"]
    teams = uni_meta_tables["teams"]
    players = uni_meta_tables["players"]
    venues = uni_meta_tables["venues"]
    innings = uni_meta_tables["innings"]
    match_teams = uni_meta_tables["match_teams"]

    match_ids = set(matches["match_id"])
    team_ids = set(teams["team_id"])
    player_ids = set(players["player_id"])
    venue_ids = set(venues["venue_id"])

    assert set(matches["venue_id"]).issubset(venue_ids)
    assert set(matches["toss_winner_team_id"]).issubset(team_ids)
    assert set(matches["winner_team_id"].dropna()).issubset(team_ids)
    assert set(matches["eliminator_team_id"].dropna()).issubset(team_ids)
    assert set(matches["bowl_out_team_id"].dropna()).issubset(team_ids)
    assert set(match_teams["match_id"]).issubset(match_ids)
    assert set(match_teams["team_id"]).issubset(team_ids)
    assert set(innings["match_id"]).issubset(match_ids)
    assert set(innings["batting_team_id"]).issubset(team_ids)
    assert set(innings["bowling_team_id"]).issubset(team_ids)
    assert (innings["total_runs"] == innings["delivery_runs"] + innings["penalty_runs_pre"] + innings["penalty_runs_post"]).all()

    # Cross-check IPL subset inside universal matches against Phase 2 IPL manifest
    ipl_manifest = json.loads(INGESTION_MANIFEST_JSON.read_text(encoding="utf-8"))
    ipl_matches = matches[(matches["gender"] == "male") & (matches["competition"] == "Indian Premier League")]
    assert len(ipl_matches) == ipl_manifest["row_counts"]["matches"] == 1243
    ipl_inn = innings[innings["match_id"].isin(set(ipl_matches["match_id"]))]
    assert len(ipl_inn) == ipl_manifest["row_counts"]["innings"] == 2514
    assert int(ipl_inn["total_runs"].sum()) == ipl_manifest["reconciliation_summary"]["total_runs"]
    assert int(ipl_inn["total_extras"].sum()) == ipl_manifest["reconciliation_summary"]["total_extras"]
    assert int(ipl_inn["total_wickets"].sum()) == ipl_manifest["reconciliation_summary"]["total_wickets"]


def test_universal_deliveries_partition_by_partition_reconciliation(uni_meta_tables: dict[str, pd.DataFrame]) -> None:
    """Reconcile all ~11.74M deliveries against innings partition-by-partition within 8 GB RAM."""
    innings = uni_meta_tables["innings"].set_index("innings_id")
    manifest = json.loads(UNIVERSAL_INGESTION_MANIFEST_JSON.read_text(encoding="utf-8"))

    part_files = sorted(UNIVERSAL_TABLES["deliveries"].rglob("*.parquet"))
    assert len(part_files) == 6  # 3 format_groups x 2 genders

    total_rows = 0
    agg_frames: list[pd.DataFrame] = []
    cols = [
        "innings_id",
        "runs_batter",
        "runs_extras",
        "runs_total",
        "extras_wides",
        "extras_noballs",
        "extras_byes",
        "extras_legbyes",
        "extras_penalty",
        "is_legal_delivery",
        "wicket_count",
    ]

    for pfile in part_files:
        df = pd.read_parquet(pfile, columns=cols)
        total_rows += len(df)
        assert (df["runs_total"] == df["runs_batter"] + df["runs_extras"]).all()
        extras_sum = (
            df["extras_wides"]
            + df["extras_noballs"]
            + df["extras_byes"]
            + df["extras_legbyes"]
            + df["extras_penalty"]
        )
        assert (df["runs_extras"] == extras_sum).all()

        grp = df.groupby("innings_id", sort=False).agg(
            delivery_runs=("runs_total", "sum"),
            total_extras=("runs_extras", "sum"),
            total_wickets=("wicket_count", "sum"),
            total_deliveries=("innings_id", "count"),
            legal_deliveries=("is_legal_delivery", "sum"),
        )
        agg_frames.append(grp)

    assert total_rows == manifest["row_counts"]["deliveries"]
    all_grp = pd.concat(agg_frames).groupby("innings_id").sum()

    # Non-forfeited innings with deliveries must match 100%
    non_empty_inn = innings[innings["total_deliveries"] > 0]
    assert len(all_grp) == len(non_empty_inn)
    for col in ["delivery_runs", "total_extras", "total_wickets", "total_deliveries", "legal_deliveries"]:
        assert (non_empty_inn[col] == all_grp.loc[non_empty_inn.index, col]).all(), f"Mismatch in {col}"
