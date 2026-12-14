"""Schema-aware text-to-SQL with the Claude API.

The AI only ever sees STRUCTURE (table and column names, types, row counts) plus, optionally, the distinct values
of small text columns. It returns SQL for a human to review; the app validates it and never runs it automatically.
The app works fully without this module being configured (no key, no 'anthropic' package).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import config  # importing it also loads the .env file, so ANTHROPIC_API_KEY is available

AI_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")   # a small, cheap model is enough for text-to-SQL
AI_MAX_TOKENS = 800
AI_MAX_QUESTION_CHARS = 500

SYSTEM_PROMPT = """You are a careful SQL assistant for DuckDB, helping a data analyst.
Write ONE read-only SQL query (SELECT or WITH ... SELECT) that answers the question.

Rules:
- Use only the tables and columns listed in the schema, spelled exactly as listed.
- A table marked 'cleaned' is the analysis-ready copy; a table ending in '_original' is the untouched upload.
  Prefer the cleaned table unless the question is about the original data.
- Text values use single quotes. AVG, SUM and MIN/MAX ignore NULLs; COUNT(*) counts rows, COUNT(col) skips NULLs.
- When listing rows, add a LIMIT.
- Put the query in a single ```sql fenced block. After it, write 2-3 sentences explaining what the query does
  and any limitation the analyst should know (blank values, small groups, assumptions you made).
- Never invent data or results. If the question cannot be answered from this schema, say so and give no SQL block."""


class AIUnavailable(Exception):
    """The AI is optional: raised when there is no key or no package."""


@dataclass
class AIResult:
    sql: str | None
    explanation: str
    error: str | None
    prompt: str          # exactly what was sent, shown to the user for transparency


def is_configured() -> bool:
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def unavailable_reason() -> str:
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        return "No API key found. Add ANTHROPIC_API_KEY=... to a .env file in the project folder to enable the AI."
    return "The 'anthropic' package is not installed. Run: python -m pip install anthropic"


# ---------- schema sent to the model ----------
def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def schema_overview(db, include_values: bool = False,
                    max_values: int = config.AI_MAX_CATEGORY_VALUES) -> list[dict]:
    """Structure of the SQL-visible tables: names, types, row counts and, optionally, the distinct values of
    small text columns. Built only from the database manager's public methods. Never returns individual rows."""
    mapping = db.refresh_sql_views()
    overview = []
    for view in mapping["view"].drop_duplicates():
        safe_view = view.replace("'", "''")
        types, _, _ = db.run_select(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_catalog = current_database() AND table_schema = 'main' "
            f"AND table_name = '{safe_view}' ORDER BY ordinal_position")
        rows, _, _ = db.run_select(f"SELECT count(*) AS n FROM {_q(view)}")
        version = mapping.loc[mapping["view"] == view, "version"].iloc[0]
        columns = []
        for name, dtype in zip(types["column_name"], types["data_type"]):
            values = None
            if include_values and dtype == "VARCHAR":
                found, _, _ = db.run_select(
                    f"SELECT DISTINCT {_q(name)} AS v FROM {_q(view)} WHERE {_q(name)} IS NOT NULL "
                    f"ORDER BY 1 LIMIT {int(max_values) + 1}")
                if len(found) <= max_values:        # more than that is free text or an ID: don't send
                    values = found["v"].tolist()
            columns.append({"name": name, "type": dtype, "values": values})
        overview.append({"view": view, "version": version, "rows": int(rows.loc[0, "n"]), "columns": columns})
    return overview


def build_schema_text(schema: list[dict]) -> str:
    """schema: [{'view','version','rows','columns': [{'name','type','values': list|None}]}]"""
    blocks = []
    for t in schema:
        lines = [f"Table {t['view']} ({t['version']}, {t['rows']} rows):"]
        for c in t["columns"]:
            line = f"  - {c['name']} {c['type']}"
            if c.get("values"):
                line += "   values: " + ", ".join(repr(v) for v in c["values"])
            lines.append(line)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def extract_sql(text: str) -> tuple[str | None, str]:
    """Pull the first ```sql block out of the reply. Returns (sql or None, the remaining explanation)."""
    match = re.search(r"```(?:sql)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if not match:
        return None, text.strip()
    sql = match.group(1).strip()
    explanation = (text[:match.start()] + text[match.end():]).strip()
    return (sql or None), explanation


# Anthropic SDK error class name -> what to tell the user. Matched by name (also on parent classes, so
# APITimeoutError finds APIConnectionError), so this module does not need the SDK to be installed.
ERROR_MESSAGES = {
    "AuthenticationError": "The API key was rejected. Check ANTHROPIC_API_KEY in your .env file.",
    "PermissionDeniedError": "This API key is not allowed to use the model. Check the key's permissions.",
    "NotFoundError": f"The model '{AI_MODEL}' was not found. Set ANTHROPIC_MODEL in .env to a model you can use.",
    "RateLimitError": "Too many requests right now. Wait a minute and try again.",
    "APIConnectionError": "Could not reach the Claude API. Check your internet connection.",
    "InternalServerError": "The Claude API had a temporary problem. Try again in a moment.",
    "OverloadedError": "The Claude API is busy right now. Try again in a moment.",
}


def error_message(exc: Exception) -> str:
    """A helpful message for a failed request. Never includes the exception text (it could contain the key)."""
    for cls in type(exc).__mro__:
        if cls.__name__ in ERROR_MESSAGES:
            return ERROR_MESSAGES[cls.__name__]
    if type(exc).__name__ == "BadRequestError" and "credit balance" in str(exc).lower():
        return "Your Anthropic credit balance is too low. Add credit in the Anthropic Console."
    return f"The AI request failed ({type(exc).__name__}). Try again; if it keeps failing, check your key and credit."


def _make_client():
    if not is_configured():
        raise AIUnavailable(unavailable_reason())
    import anthropic
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def ask_for_sql(question: str, schema: list[dict], client=None) -> AIResult:
    """Ask the model for SQL. `client` can be injected (tests use a fake one: no network, no key, no cost)."""
    question = (question or "").strip()[:AI_MAX_QUESTION_CHARS]
    prompt = f"Schema:\n{build_schema_text(schema)}\n\nQuestion: {question}"
    if not question:
        return AIResult(None, "", "Type a question first.", prompt)
    try:
        client = client or _make_client()
        response = client.messages.create(
            model=AI_MODEL, max_tokens=AI_MAX_TOKENS, system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in response.content if getattr(b, "type", "text") == "text")
    except AIUnavailable as exc:
        return AIResult(None, "", str(exc), prompt)
    except Exception as exc:   # network, billing, rate limit...; never echo anything that could contain the key
        return AIResult(None, "", error_message(exc), prompt)
    sql, explanation = extract_sql(text)
    return AIResult(sql, explanation, None, prompt)    # no SQL block: the model declined, show its explanation
