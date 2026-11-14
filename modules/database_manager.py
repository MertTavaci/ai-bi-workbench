"""All DuckDB access goes through this class. Nothing else opens the database.

Layout
  raw.<table>   original uploads, loaded once and never modified (Phase 4 cleaning
                writes to the main schema, so the original is always recoverable)
  meta.datasets catalogue of what was loaded and from where
  meta.bin      tables moved to the bin (hidden, restorable); the data stays in raw
  meta.query_history  created now, used in Phase 2
"""
from __future__ import annotations

import threading
from pathlib import Path

import duckdb
import pandas as pd

import config


def quote_ident(name: str) -> str:
    """Quote an identifier for SQL. Never build SQL with unquoted user-derived names."""
    return '"' + name.replace('"', '""') + '"'


def _blank_to_none(value):
    """pandas uses NaN for blanks; the database wants None (NULL)."""
    return None if value is None or (isinstance(value, float) and value != value) else value


class DatabaseManager:
    def __init__(self, path: Path | str = config.DB_PATH):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self._con = duckdb.connect(self.path)
        # Streamlit runs scripts in multiple threads; a DuckDB connection is not
        # safe for concurrent use, so every operation takes this lock.
        self._lock = threading.RLock()
        self._init_schema()

    # ---- setup ----
    def _init_schema(self) -> None:
        with self._lock:
            for schema in (config.RAW_SCHEMA, config.META_SCHEMA, config.CLEAN_SCHEMA):
                self._con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.datasets (
                    table_name   VARCHAR PRIMARY KEY,
                    source_file  VARCHAR NOT NULL,
                    sheet_name   VARCHAR,
                    row_count    BIGINT  NOT NULL,
                    column_count INTEGER NOT NULL,
                    uploaded_at  TIMESTAMP DEFAULT current_timestamp
                )""")
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.bin (
                    table_name VARCHAR PRIMARY KEY,
                    deleted_at TIMESTAMP DEFAULT current_timestamp
                )""")
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.transformations (
                    table_name    VARCHAR NOT NULL,
                    column_name   VARCHAR NOT NULL,
                    old_value     VARCHAR,
                    new_value     VARCHAR,
                    rows_affected BIGINT,
                    applied_at    TIMESTAMP DEFAULT current_timestamp,
                    action        VARCHAR,
                    excel_row     BIGINT
                )""")
            # Databases created before decisions existed lack these two columns.
            for col, typ in (("action", "VARCHAR"), ("excel_row", "BIGINT")):
                self._con.execute(
                    f"ALTER TABLE {config.META_SCHEMA}.transformations ADD COLUMN IF NOT EXISTS {col} {typ}")
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.query_history (
                    id          BIGINT PRIMARY KEY,
                    sql_text    VARCHAR NOT NULL,
                    source      VARCHAR NOT NULL,      -- 'manual' or 'ai'
                    succeeded   BOOLEAN NOT NULL,
                    duration_ms DOUBLE,
                    executed_at TIMESTAMP DEFAULT current_timestamp
                )""")

    def close(self) -> None:
        with self._lock:
            self._con.close()

    # ---- datasets ----
    def table_exists(self, table_name: str) -> bool:
        with self._lock:
            # fetchall() (not fetchone()) fully consumes the result so the
            # connection is free for the next statement.
            rows = self._con.execute(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
                [config.RAW_SCHEMA, table_name],
            ).fetchall()
        return rows[0][0] > 0

    def unique_table_name(self, base: str) -> str:
        name, n = base, 1
        while self.table_exists(name):
            n += 1
            name = f"{base}_{n}"
        return name

    def load_dataframe(self, df: pd.DataFrame, table_name: str, source_file: str,
                       sheet_name: str | None = None) -> str:
        """Store df as raw.<table_name> (renamed if taken). Returns the final table name."""
        with self._lock:
            final = self.unique_table_name(table_name)
            self._con.register("_incoming", df)
            try:
                self._con.execute(
                    f"CREATE TABLE {config.RAW_SCHEMA}.{quote_ident(final)} AS SELECT * FROM _incoming"
                )
            finally:
                self._con.unregister("_incoming")
            self._con.execute(
                f"INSERT INTO {config.META_SCHEMA}.datasets "
                "(table_name, source_file, sheet_name, row_count, column_count) VALUES (?, ?, ?, ?, ?)",
                [final, source_file, sheet_name, len(df), df.shape[1]],
            )
        return final

    def list_datasets(self) -> pd.DataFrame:
        """Active datasets only (anything in the bin is hidden)."""
        with self._lock:
            return self._con.execute(f"""
                SELECT * FROM {config.META_SCHEMA}.datasets
                WHERE table_name NOT IN (SELECT table_name FROM {config.META_SCHEMA}.bin)
                ORDER BY uploaded_at DESC, table_name""").df()

    def get_table(self, table_name: str, limit: int | None = None) -> pd.DataFrame:
        if not self.table_exists(table_name):  # also guards against arbitrary names
            raise KeyError(f"Unknown table: {table_name}")
        sql = f"SELECT * FROM {config.RAW_SCHEMA}.{quote_ident(table_name)}"
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        with self._lock:
            return self._con.execute(sql).df()

    # ---- bin: soft delete, restore, permanent delete ----
    def move_to_bin(self, table_name: str) -> None:
        """Hide a table. The data stays in the database, so it can be restored."""
        with self._lock:
            if table_name not in set(self.list_datasets()["table_name"]):
                raise KeyError(f"Unknown or already binned table: {table_name}")
            self._con.execute(f"INSERT INTO {config.META_SCHEMA}.bin (table_name) VALUES (?)", [table_name])

    def list_bin(self) -> pd.DataFrame:
        with self._lock:
            return self._con.execute(f"""
                SELECT d.table_name, d.source_file, d.row_count, b.deleted_at
                FROM {config.META_SCHEMA}.datasets d
                JOIN {config.META_SCHEMA}.bin b ON b.table_name = d.table_name
                ORDER BY b.deleted_at DESC""").df()

    def restore(self, table_name: str) -> None:
        with self._lock:
            if table_name not in set(self.list_bin()["table_name"]):
                raise KeyError(f"Not in the bin: {table_name}")
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.bin WHERE table_name = ?", [table_name])

    def delete_dataset(self, table_name: str) -> None:
        """PERMANENT delete: drops the table and its catalogue rows. Cannot be undone."""
        if not self.table_exists(table_name):
            raise KeyError(f"Unknown table: {table_name}")
        with self._lock:
            self._con.execute(f"DROP TABLE {config.RAW_SCHEMA}.{quote_ident(table_name)}")
            self._con.execute(f"DROP TABLE IF EXISTS {config.CLEAN_SCHEMA}.{quote_ident(table_name)}")
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.transformations WHERE table_name = ?", [table_name])
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.bin WHERE table_name = ?", [table_name])
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.datasets WHERE table_name = ?", [table_name])

    # ---- cleaned copies (the raw table is never touched) ----
    def has_cleaned(self, table_name: str) -> bool:
        with self._lock:
            rows = self._con.execute(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
                [config.CLEAN_SCHEMA, table_name],
            ).fetchall()
        return rows[0][0] > 0

    def save_cleaned(self, table_name: str, cleaned: pd.DataFrame, log: pd.DataFrame) -> None:
        """Store clean.<table> (rebuilt from raw each time) and replace its transformation log."""
        if not self.table_exists(table_name):
            raise KeyError(f"Unknown table: {table_name}")
        with self._lock:
            self._con.execute(f"DROP TABLE IF EXISTS {config.CLEAN_SCHEMA}.{quote_ident(table_name)}")
            self._con.register("_cleaned", cleaned)
            try:
                self._con.execute(
                    f"CREATE TABLE {config.CLEAN_SCHEMA}.{quote_ident(table_name)} AS SELECT * FROM _cleaned")
            finally:
                self._con.unregister("_cleaned")
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.transformations WHERE table_name = ?", [table_name])
            log = log.reindex(columns=["action", "column_name", "excel_row", "old_value", "new_value", "rows_affected"])
            for r in log.to_dict("records"):
                self._con.execute(
                    f"INSERT INTO {config.META_SCHEMA}.transformations "
                    "(table_name, action, column_name, excel_row, old_value, new_value, rows_affected) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [table_name, _blank_to_none(r["action"]), r["column_name"],
                     None if _blank_to_none(r["excel_row"]) is None else int(r["excel_row"]),
                     _blank_to_none(r["old_value"]), _blank_to_none(r["new_value"]), int(r["rows_affected"])],
                )

    def get_cleaned(self, table_name: str) -> pd.DataFrame:
        if not self.has_cleaned(table_name):
            raise KeyError(f"No cleaned version of: {table_name}")
        with self._lock:
            return self._con.execute(
                f"SELECT * FROM {config.CLEAN_SCHEMA}.{quote_ident(table_name)}").df()

    def list_transformations(self, table_name: str) -> pd.DataFrame:
        with self._lock:
            return self._con.execute(
                f"SELECT action, column_name, excel_row, old_value, new_value, rows_affected, applied_at "
                f"FROM {config.META_SCHEMA}.transformations WHERE table_name = ? ORDER BY rowid",
                [table_name],
            ).df()

    def get_schema(self, table_name: str) -> pd.DataFrame:
        """Column names and DuckDB types, as the database sees them."""
        with self._lock:
            return self._con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position",
                [config.RAW_SCHEMA, table_name],
            ).df()

    def status(self) -> dict:
        ds = self.list_datasets()
        return {
            "path": self.path,
            "tables": len(ds),
            "total_rows": int(ds["row_count"].sum()) if len(ds) else 0,
        }
