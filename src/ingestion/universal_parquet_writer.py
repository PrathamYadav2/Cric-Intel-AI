"""Streaming single-table and Hive-partitioned Parquet writers for universal ingestion."""

from collections import defaultdict
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel

from src.validation.universal_schemas import (
    UNIVERSAL_DELIVERY_FILE_SCHEMA,
    UNIVERSAL_TABLE_SCHEMAS,
)


class UniversalParquetTableWriter:
    """Append validated Pydantic records to a single universal Parquet file in low-memory batches."""

    def __init__(self, table_name: str, output_path: Path, allow_overwrite: bool = False) -> None:
        if table_name not in UNIVERSAL_TABLE_SCHEMAS:
            raise ValueError(f"Unknown universal table: {table_name}")
        if output_path.exists() and not allow_overwrite:
            raise FileExistsError(
                f"Output file already exists and allow_overwrite=False: {output_path}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.table_name = table_name
        self.output_path = output_path
        self.schema = UNIVERSAL_TABLE_SCHEMAS[table_name]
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

    def __enter__(self) -> "UniversalParquetTableWriter":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


class PartitionedDeliveryParquetWriter:
    """Stream delivery batches into Hive-partitioned (`format_group=.../gender=...`) Parquet files."""

    def __init__(self, output_dir: Path, allow_overwrite: bool = False) -> None:
        if output_dir.exists() and any(output_dir.rglob("*.parquet")) and not allow_overwrite:
            raise FileExistsError(
                f"Existing partitioned delivery Parquet files found and allow_overwrite=False: {output_dir}"
            )
        output_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = output_dir
        self.schema = UNIVERSAL_DELIVERY_FILE_SCHEMA
        self._writers: dict[tuple[str, str], pq.ParquetWriter] = {}
        self.partition_counts: dict[str, int] = defaultdict(int)
        self.row_count = 0

    def _get_writer(self, format_group: str, gender: str) -> pq.ParquetWriter:
        key = (format_group, gender)
        if key not in self._writers:
            part_dir = self.output_dir / f"format_group={format_group}" / f"gender={gender}"
            part_dir.mkdir(parents=True, exist_ok=True)
            out_file = part_dir / "data.parquet"
            self._writers[key] = pq.ParquetWriter(str(out_file), self.schema, compression="snappy")
        return self._writers[key]

    def write_delivery_dicts(self, rows: list[dict[str, Any]]) -> None:
        """Group delivery dicts by `(format_group, gender)` and flush each partition batch."""
        if not rows:
            return
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            fg = str(row["format_group"])
            gender = str(row["gender"])
            grouped[(fg, gender)].append(
                {k: v for k, v in row.items() if k not in ("format_group", "gender")}
            )

        for (fg, gender), part_rows in grouped.items():
            writer = self._get_writer(fg, gender)
            arrow_table = pa.Table.from_pylist(part_rows, schema=self.schema)
            writer.write_table(arrow_table)
            n = len(part_rows)
            self.partition_counts[f"{fg}/{gender}"] += n
            self.row_count += n

    def close(self) -> None:
        """Close all open partition ParquetWriters cleanly."""
        for writer in self._writers.values():
            writer.close()
        self._writers.clear()

    def __enter__(self) -> "PartitionedDeliveryParquetWriter":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


def write_universal_single_table(
    table_name: str,
    records: list[BaseModel],
    output_path: Path,
    allow_overwrite: bool = False,
) -> int:
    """Write a complete list of Pydantic records to a universal Parquet file and return row count."""
    with UniversalParquetTableWriter(table_name, output_path, allow_overwrite=allow_overwrite) as writer:
        writer.write_records(records)
        return writer.row_count
