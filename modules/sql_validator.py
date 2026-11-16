"""Safety check for SQL typed by a person (and, in Phase 3, SQL written by the AI).

Rules: exactly one statement, it must be a query (SELECT / WITH ... SELECT / UNION),
no write or admin statements anywhere inside it, and every table it reads must be one of
the tables offered to the user. Table functions and file paths are rejected because
`SELECT * FROM read_csv('C:/secret.csv')` is a SELECT that reads files from the computer.
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


def _classes(*names: str) -> tuple:
    """Look up sqlglot classes by name; skip any the installed version does not have."""
    return tuple(getattr(exp, n) for n in names if hasattr(exp, n))


QUERY_TYPES = _classes("Query", "Select", "Union", "Intersect", "Except")
FORBIDDEN_INSIDE = _classes("Insert", "Update", "Delete", "Drop", "Create", "Alter", "AlterTable", "Command",
                            "Copy", "Merge", "Set", "Use", "Pragma", "Attach", "Detach", "TruncateTable",
                            "Transaction", "Commit", "Rollback")


@dataclass
class ValidationResult:
    ok: bool
    error: str | None = None


def validate_sql(sql: str, allowed_tables: set[str]) -> ValidationResult:
    if not sql or not sql.strip():
        return ValidationResult(False, "Write a query first.")
    try:
        parsed = sqlglot.parse(sql, read="duckdb")
    except SqlglotError as exc:
        return ValidationResult(False, f"SQL syntax problem: {exc}")

    statements = [s for s in parsed if s is not None]   # a trailing ';' yields an empty entry
    if len(statements) != 1:
        return ValidationResult(False, "Run one statement at a time.")
    stmt = statements[0]

    if not isinstance(stmt, QUERY_TYPES):
        kind = type(stmt).__name__.upper()
        return ValidationResult(False, f"Only SELECT queries are allowed here (this looks like {kind}).")
    if FORBIDDEN_INSIDE and stmt.find(*FORBIDDEN_INSIDE) is not None:
        return ValidationResult(False, "Only read-only queries are allowed: no INSERT, UPDATE, DELETE, DROP, ...")

    allowed = {t.lower() for t in allowed_tables}
    cte_names = {cte.alias.lower() for cte in stmt.find_all(exp.CTE) if cte.alias}
    for table in stmt.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            return ValidationResult(False, "Table functions and file paths are not allowed.")
        if table.db or table.catalog:
            return ValidationResult(False, "Use plain table names without a schema prefix (FROM my_table).")
        name = table.name.lower()
        if name not in allowed and name not in cte_names:
            offered = ", ".join(sorted(allowed)) or "(none loaded)"
            return ValidationResult(False, f"Unknown table '{table.name}'. Available tables: {offered}.")
    return ValidationResult(True)
