"""Runs a user's query: refresh the friendly views, validate, execute, log.
The UI calls only this module; it never touches DuckDB or the validator directly."""
from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

from modules.database_manager import DatabaseManager
from modules.sql_validator import validate_sql


@dataclass
class QueryResult:
    df: pd.DataFrame | None
    error: str | None
    elapsed_ms: float | None
    truncated: bool


def run_user_query(db: DatabaseManager, sql: str, source: str = "manual") -> QueryResult:
    if not sql or not sql.strip():
        return QueryResult(None, "Write a query first.", None, False)
    mapping = db.refresh_sql_views()
    check = validate_sql(sql, set(mapping["view"]))
    if not check.ok:
        db.log_query(sql, source, False, None)
        return QueryResult(None, check.error, None, False)
    try:
        df, elapsed_ms, truncated = db.run_select(sql)
    except (duckdb.Error, ValueError) as exc:
        db.log_query(sql, source, False, None)
        return QueryResult(None, str(exc), None, False)
    db.log_query(sql, source, True, elapsed_ms)
    return QueryResult(df, None, elapsed_ms, truncated)
