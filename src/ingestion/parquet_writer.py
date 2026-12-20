"""Explicit-schema streaming Parquet writer for low-memory ingestion."""

from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel

TABLE_SCHEMAS: dict[str, pa.Schema] = {
    "matches": pa.schema([
        ("match_id", pa.string()),
        ("data_version", pa.string()),
        ("created_date", pa.string()),
        ("revision", pa.int32()),
        ("season", pa.string()),
        ("competition", pa.string()),
        ("match_number", pa.int32()),
        ("stage", pa.string()),
        ("match_date", pa.string()),
        ("end_date", pa.string()),
        ("date_count", pa.int32()),
        ("venue_id", pa.string()),
        ("raw_venue_name", pa.string()),
        ("city", pa.string()),
        ("balls_per_over", pa.int32()),
        ("overs_limit", pa.int32()),
        ("gender", pa.string()),
        ("match_type", pa.string()),
        ("toss_winner_team_id", pa.string()),
        ("raw_toss_winner", pa.string()),
        ("toss_decision", pa.string()),
        ("winner_team_id", pa.string()),
        ("raw_winner", pa.string()),
        ("win_by_runs", pa.int32()),
        ("win_by_wickets", pa.int32()),
        ("outcome_result", pa.string()),
        ("outcome_method", pa.string()),
        ("eliminator_team_id", pa.string()),
        ("raw_eliminator", pa.string()),
        ("player_of_match_id", pa.string()),
        ("raw_player_of_match", pa.string()),
        ("innings_count", pa.int32()),
    ]),
    "teams": pa.schema([
        ("team_id", pa.string()),
        ("canonical_team_name", pa.string()),
        ("raw_team_names", pa.list_(pa.string())),
        ("is_active", pa.bool_()),
    ]),
    "match_teams": pa.schema([
        ("match_id", pa.string()),
        ("team_id", pa.string()),
        ("raw_team_name", pa.string()),
        ("team_order", pa.int32()),
        ("is_toss_winner", pa.bool_()),
        ("is_match_winner", pa.bool_()),
    ]),
    "players": pa.schema([
        ("player_id", pa.string()),
        ("name", pa.string()),
        ("unique_name", pa.string()),
        ("key_cricinfo", pa.string()),
        ("key_bcci", pa.string()),
        ("key_cricbuzz", pa.string()),
        ("is_ipl_player", pa.bool_()),
    ]),
    "player_aliases": pa.schema([
        ("player_id", pa.string()),
        ("alias_name", pa.string()),
        ("source", pa.string()),
    ]),
    "venues": pa.schema([
        ("venue_id", pa.string()),
        ("canonical_venue_name", pa.string()),
        ("unique_name", pa.string()),
        ("key_cricinfo", pa.string()),
        ("raw_aliases", pa.list_(pa.string())),
        ("is_ipl_venue", pa.bool_()),
    ]),
    "innings": pa.schema([
        ("innings_id", pa.string()),
        ("match_id", pa.string()),
        ("innings_number", pa.int32()),
        ("batting_team_id", pa.string()),
        ("raw_batting_team_name", pa.string()),
        ("bowling_team_id", pa.string()),
        ("raw_bowling_team_name", pa.string()),
        ("is_super_over", pa.bool_()),
        ("target_runs", pa.int32()),
        ("target_overs", pa.float64()),
        ("has_powerplay_meta", pa.bool_()),
        ("powerplay_from", pa.float64()),
        ("powerplay_to", pa.float64()),
        ("has_miscounted_overs", pa.bool_()),
        ("absent_hurt_count", pa.int32()),
        ("total_runs", pa.int32()),
        ("total_extras", pa.int32()),
        ("total_wickets", pa.int32()),
        ("total_deliveries", pa.int32()),
        ("legal_deliveries", pa.int32()),
    ]),
    "deliveries": pa.schema([
        ("delivery_id", pa.string()),
        ("match_id", pa.string()),
        ("innings_id", pa.string()),
        ("innings_number", pa.int32()),
        ("over_number", pa.int32()),
        ("ball_in_over", pa.int32()),
        ("delivery_seq", pa.int32()),
        ("actual_delivery", pa.string()),
        ("phase", pa.string()),
        ("is_super_over", pa.bool_()),
        ("batter_id", pa.string()),
        ("raw_batter_name", pa.string()),
        ("bowler_id", pa.string()),
        ("raw_bowler_name", pa.string()),
        ("non_striker_id", pa.string()),
        ("raw_non_striker_name", pa.string()),
        ("runs_batter", pa.int32()),
        ("runs_extras", pa.int32()),
        ("runs_total", pa.int32()),
        ("extras_wides", pa.int32()),
        ("extras_noballs", pa.int32()),
        ("extras_byes", pa.int32()),
        ("extras_legbyes", pa.int32()),
        ("extras_penalty", pa.int32()),
        ("is_legal_delivery", pa.bool_()),
        ("is_wicket", pa.bool_()),
        ("wicket_kind", pa.string()),
        ("player_out_id", pa.string()),
        ("raw_player_out_name", pa.string()),
        ("fielder_names", pa.list_(pa.string())),
        ("has_review", pa.bool_()),
        ("has_replacement", pa.bool_()),
    ]),
}


class StreamingParquetTableWriter:
    """Append validated Pydantic records to a Parquet file in low-memory batches."""

    def __init__(self, table_name: str, output_path: Path, allow_overwrite: bool = False) -> None:
        if table_name not in TABLE_SCHEMAS:
            raise ValueError(f"Unknown canonical table: {table_name}")
        if output_path.exists() and not allow_overwrite:
            raise FileExistsError(
                f"Output file already exists and allow_overwrite=False: {output_path}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.table_name = table_name
        self.output_path = output_path
        self.schema = TABLE_SCHEMAS[table_name]
        self._writer = pq.ParquetWriter(str(output_path), self.schema, compression="snappy")
        self.row_count = 0

    def write_records(self, records: list[BaseModel]) -> None:
        """Convert a batch of Pydantic models into a PyArrow Table and flush to disk."""
        if not records:
            return
        rows: list[dict[str, Any]] = [rec.model_dump() for rec in records]
        arrow_table = pa.Table.from_pylist(rows, schema=self.schema)
        self._writer.write_table(arrow_table)
        self.row_count += len(rows)

    def close(self) -> None:
        """Close the underlying ParquetWriter cleanly."""
        self._writer.close()

    def __enter__(self) -> "StreamingParquetTableWriter":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


def write_single_table(
    table_name: str,
    records: list[BaseModel],
    output_path: Path,
    allow_overwrite: bool = False,
) -> int:
    """Write a complete list of Pydantic records to a Parquet file and return row count."""
    with StreamingParquetTableWriter(table_name, output_path, allow_overwrite=allow_overwrite) as writer:
        writer.write_records(records)
        return writer.row_count
