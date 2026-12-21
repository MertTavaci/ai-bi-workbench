"""All DuckDB access goes through this class. Nothing else opens the database.

Layout
  raw.<table>   original uploads, loaded once and never modified (Phase 4 cleaning
                writes to the main schema, so the original is always recoverable)
  meta.datasets catalogue of what was loaded and from where
  meta.bin      tables moved to the bin (hidden, restorable); the data stays in raw
  meta.query_history  created now, used in Phase 2
  meta.relationships  links between tables the user confirmed or rejected on the Data Model page
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import duckdb
import pandas as pd

import config
from modules.data_ingestion import friendly_column_names


def quote_ident(name: str) -> str:
    """Quote an identifier for SQL. Never build SQL with unquoted user-derived names."""
    return '"' + name.replace('"', '""') + '"'


def _blank_to_none(value):
    """pandas uses NaN for blanks; the database wants None (NULL)."""
    return None if value is None or (isinstance(value, float) and value != value) else value


class DatabaseLocked(Exception):
    """The database file is already open in another process (usually a second app window)."""


class DatabaseManager:
    def __init__(self, path: Path | str = config.DB_PATH):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        try:
            self._con = duckdb.connect(self.path)
        except duckdb.IOException as exc:
            # DuckDB lets only one process open a database file at a time.
            text = str(exc).lower()
            if "another process" in text or "lock" in text:
                raise DatabaseLocked(
                    f"The database {self.path} is already open in another process, probably another "
                    "BI Workbench window. Close it (or its console window) and reload this page.") from exc
            raise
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
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.validity_rules (
                    table_name     VARCHAR NOT NULL,
                    column_name    VARCHAR NOT NULL,
                    rule_type      VARCHAR NOT NULL,     -- 'range' or 'allowed'
                    min_value      DOUBLE,
                    max_value      DOUBLE,
                    allowed_values VARCHAR               -- JSON list
                )""")
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.saved_queries (
                    name     VARCHAR PRIMARY KEY,
                    sql_text VARCHAR NOT NULL,
                    saved_at TIMESTAMP DEFAULT current_timestamp
                )""")
            self._con.execute(f"""
                CREATE TABLE IF NOT EXISTS {config.META_SCHEMA}.relationships (
                    from_table  VARCHAR NOT NULL,
                    from_column VARCHAR NOT NULL,
                    to_table    VARCHAR NOT NULL,
                    to_column   VARCHAR NOT NULL,
                    status      VARCHAR NOT NULL,     -- 'confirmed' or 'rejected'
                    decided_at  TIMESTAMP DEFAULT current_timestamp,
                    PRIMARY KEY (from_table, from_column, to_table, to_column)
                )""")
            # Defence in depth behind the SQL validator: the database itself may not read or write files
            # other than its own (read_csv, COPY, ATTACH...), and the setting cannot be switched back on.
            self._con.execute("SET enable_external_access = false")
            self._con.execute("SET lock_configuration = true")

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
        """base, or base_2, base_3... if taken. Names ending in '_original' are reserved: refresh_sql_views uses
        '<table>_original' for the untouched copy of a cleaned table."""
        name, n = base, 1
        while self.table_exists(name) or name.endswith("_original"):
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
            self._con.execute(f"DROP TABLE {config.RAW_SCHEMA}.{quote_ident(table_name)} CASCADE")
            self._con.execute(f"DROP TABLE IF EXISTS {config.CLEAN_SCHEMA}.{quote_ident(table_name)} CASCADE")
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.transformations WHERE table_name = ?", [table_name])
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.validity_rules WHERE table_name = ?", [table_name])
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.relationships WHERE from_table = ? OR to_table = ?",
                              [table_name, table_name])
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
            self._con.execute(f"DROP TABLE IF EXISTS {config.CLEAN_SCHEMA}.{quote_ident(table_name)} CASCADE")
            self._con.register("_cleaned", cleaned)
            try:
                self._con.execute(
                    f"CREATE TABLE {config.CLEAN_SCHEMA}.{quote_ident(table_name)} AS SELECT * FROM _cleaned")
            finally:
                self._con.unregister("_cleaned")
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.transformations WHERE table_name = ?", [table_name])
            log = log.reindex(columns=["action", "column_name", "excel_row", "old_value", "new_value", "rows_affected"])
            rows = pd.DataFrame({        # one INSERT for the whole log: row by row took seconds for 10,000 decisions
                "table_name": table_name,
                "action": [_blank_to_none(v) for v in log["action"]],
                "column_name": list(log["column_name"]),
                "excel_row": pd.array([None if _blank_to_none(v) is None else int(v) for v in log["excel_row"]],
                                      dtype="Int64"),
                "old_value": pd.array([_blank_to_none(v) for v in log["old_value"]], dtype="object"),
                "new_value": pd.array([_blank_to_none(v) for v in log["new_value"]], dtype="object"),
                "rows_affected": [int(v) for v in log["rows_affected"]]}, index=range(len(log)))
            self._con.register("_log", rows)
            try:
                self._con.execute(
                    f"INSERT INTO {config.META_SCHEMA}.transformations "
                    "(table_name, action, column_name, excel_row, old_value, new_value, rows_affected) "
                    "SELECT table_name, action, column_name, excel_row, old_value, new_value, rows_affected FROM _log")
            finally:
                self._con.unregister("_log")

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

    # ---- validity rules, saved per table ----
    def save_rules(self, table_name: str, rules: dict) -> None:
        """Replace all rules of a table. rules: {column: {'type': 'range', 'min', 'max'} | {'type': 'allowed', 'values'}}"""
        with self._lock:
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.validity_rules WHERE table_name = ?", [table_name])
            for col, r in rules.items():
                self._con.execute(
                    f"INSERT INTO {config.META_SCHEMA}.validity_rules "
                    "(table_name, column_name, rule_type, min_value, max_value, allowed_values) VALUES (?, ?, ?, ?, ?, ?)",
                    [table_name, col, r["type"], r.get("min"), r.get("max"),
                     json.dumps(r["values"], ensure_ascii=False) if r["type"] == "allowed" else None])

    def get_rules(self, table_name: str) -> dict:
        with self._lock:
            rows = self._con.execute(
                f"SELECT column_name, rule_type, min_value, max_value, allowed_values "
                f"FROM {config.META_SCHEMA}.validity_rules WHERE table_name = ? ORDER BY column_name",
                [table_name]).fetchall()
        def num(x):
            return int(x) if float(x).is_integer() else float(x)
        rules = {}
        for col, kind, lo, hi, allowed in rows:
            rules[col] = ({"type": "range", "min": num(lo), "max": num(hi)} if kind == "range"
                          else {"type": "allowed", "values": json.loads(allowed)})
        return rules

    # ---- relationships the user decided on (Data Model page) ----
    def save_relationship(self, from_table: str, from_column: str, to_table: str, to_column: str,
                          status: str) -> None:
        """Record a decision; a new decision on the same link replaces the old one."""
        if status not in ("confirmed", "rejected"):
            raise ValueError(f"status must be 'confirmed' or 'rejected', not {status!r}")
        with self._lock:
            self._con.execute(
                f"INSERT OR REPLACE INTO {config.META_SCHEMA}.relationships "
                "(from_table, from_column, to_table, to_column, status) VALUES (?, ?, ?, ?, ?)",
                [from_table, from_column, to_table, to_column, status])

    def list_relationships(self) -> pd.DataFrame:
        with self._lock:
            return self._con.execute(
                f"SELECT from_table, from_column, to_table, to_column, status, decided_at "
                f"FROM {config.META_SCHEMA}.relationships ORDER BY status, from_table, from_column").df()

    def delete_relationship(self, from_table: str, from_column: str, to_table: str, to_column: str) -> None:
        """Undo a decision: the link becomes a suggestion again."""
        with self._lock:
            self._con.execute(
                f"DELETE FROM {config.META_SCHEMA}.relationships "
                "WHERE from_table = ? AND from_column = ? AND to_table = ? AND to_column = ?",
                [from_table, from_column, to_table, to_column])

    # ---- SQL Workbench: friendly views, guarded queries, history, saved queries ----
    def refresh_sql_views(self) -> pd.DataFrame:
        """(Re)build one view per dataset in the default schema with SQL-friendly column names.
        A dataset's view reads its CLEANED copy when one exists; '<name>_original' reads the untouched upload.
        Returns the mapping: view, source_table, version, original_column, sql_column."""
        rows: list[dict] = []
        with self._lock:
            names = list(self.list_datasets()["table_name"])
            wanted: set[str] = set()
            for t in names:
                original_cols = list(self.get_schema(t)["column_name"])
                sql_cols = friendly_column_names(original_cols)
                select_list = ", ".join(f"{quote_ident(o)} AS {quote_ident(a)}" for o, a in zip(original_cols, sql_cols))
                cleaned = self.has_cleaned(t)
                targets = [(t, config.CLEAN_SCHEMA if cleaned else config.RAW_SCHEMA)]
                if cleaned and f"{t}_original" not in names:
                    targets.append((f"{t}_original", config.RAW_SCHEMA))
                for view, schema in targets:
                    wanted.add(view)
                    self._con.execute(f"CREATE OR REPLACE VIEW main.{quote_ident(view)} AS "
                                      f"SELECT {select_list} FROM {schema}.{quote_ident(t)}")
                    version = "cleaned" if schema == config.CLEAN_SCHEMA else "original"
                    rows += [{"view": view, "source_table": t, "version": version,
                              "original_column": o, "sql_column": a} for o, a in zip(original_cols, sql_cols)]
            stale = self._con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_catalog = current_database() "
                "AND table_schema = 'main' AND table_type = 'VIEW'").fetchall()
            for (name,) in stale:
                if name not in wanted:
                    self._con.execute(f"DROP VIEW IF EXISTS main.{quote_ident(name)}")
        return pd.DataFrame(rows, columns=["view", "source_table", "version", "original_column", "sql_column"])

    def run_select(self, sql: str, max_rows: int = config.SQL_MAX_ROWS) -> tuple[pd.DataFrame, float, bool]:
        """Run ONE read-only statement. Returns (rows, milliseconds, truncated).
        Second line of defence: DuckDB's own parser must also classify it as a SELECT.
        Only the first max_rows + 1 rows are fetched, and the query is stopped after config.SQL_TIMEOUT_SECONDS."""
        with self._lock:
            try:
                statements = self._con.extract_statements(sql)
                select_type = duckdb.StatementType.SELECT
            except AttributeError:
                statements = None   # older DuckDB without this helper: the SQLGlot check still applies
            if statements is not None and (len(statements) != 1 or statements[0].type != select_type):
                raise ValueError("Only a single SELECT statement is allowed.")
            timer = threading.Timer(config.SQL_TIMEOUT_SECONDS, self._con.interrupt)
            start = time.perf_counter()
            timer.start()
            try:
                self._con.execute(sql)
                # Stream the result in chunks of 2,048 rows and stop once we have more than max_rows.
                # The unread rest is discarded by the next execute(). The first chunk is kept even when
                # empty: it carries the column names.
                chunks = [self._con.fetch_df_chunk(1)]
                fetched = len(chunks[0])
                while fetched <= max_rows:
                    chunk = self._con.fetch_df_chunk(1)
                    if chunk.empty:
                        break
                    chunks.append(chunk)
                    fetched += len(chunk)
            except duckdb.InterruptException as exc:
                raise ValueError(f"The query was stopped after {config.SQL_TIMEOUT_SECONDS} seconds. "
                                 "Add a WHERE, a LIMIT or fewer joins to make it faster.") from exc
            finally:
                timer.cancel()
                timer.join()     # if it fired at the very end, let interrupt() finish while we still hold the lock
            elapsed_ms = (time.perf_counter() - start) * 1000
        df = pd.concat(chunks, ignore_index=True) if len(chunks) > 1 else chunks[0]
        return df.head(max_rows), elapsed_ms, fetched > max_rows

    def log_query(self, sql: str, source: str, succeeded: bool, duration_ms: float | None) -> None:
        with self._lock:
            next_id = self._con.execute(
                f"SELECT coalesce(max(id), 0) + 1 FROM {config.META_SCHEMA}.query_history").fetchall()[0][0]
            self._con.execute(
                f"INSERT INTO {config.META_SCHEMA}.query_history (id, sql_text, source, succeeded, duration_ms) "
                "VALUES (?, ?, ?, ?, ?)", [int(next_id), sql, source, succeeded, duration_ms])

    def list_history(self, limit: int = 25) -> pd.DataFrame:
        with self._lock:
            return self._con.execute(
                f"SELECT id, sql_text, source, succeeded, duration_ms, executed_at "
                f"FROM {config.META_SCHEMA}.query_history ORDER BY id DESC LIMIT {int(limit)}").df()

    def save_query(self, name: str, sql: str) -> None:
        with self._lock:
            self._con.execute(
                f"INSERT OR REPLACE INTO {config.META_SCHEMA}.saved_queries (name, sql_text) VALUES (?, ?)",
                [name.strip(), sql])

    def list_saved_queries(self) -> pd.DataFrame:
        with self._lock:
            return self._con.execute(
                f"SELECT name, sql_text, saved_at FROM {config.META_SCHEMA}.saved_queries ORDER BY name").df()

    def delete_saved_query(self, name: str) -> None:
        with self._lock:
            self._con.execute(f"DELETE FROM {config.META_SCHEMA}.saved_queries WHERE name = ?", [name])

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
