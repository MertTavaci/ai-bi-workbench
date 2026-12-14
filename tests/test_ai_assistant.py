import os
from types import SimpleNamespace

from modules import ai_assistant as ai

SCHEMA = [{"view": "survey", "version": "cleaned", "rows": 140, "columns": [
    {"name": "sehir", "type": "VARCHAR", "values": ["Ankara", "İstanbul"]},
    {"name": "katilimci_no", "type": "VARCHAR", "values": None},
    {"name": "memnuniyet_1_5", "type": "DOUBLE", "values": None}]}]


class FakeClient:
    """Stands in for the Anthropic client: records the call and returns a canned reply."""
    def __init__(self, text):
        self.text, self.calls = text, []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)])


def test_schema_text_lists_structure_and_values_but_not_ids():
    text = ai.build_schema_text(SCHEMA)
    assert "Table survey (cleaned, 140 rows)" in text
    assert "memnuniyet_1_5 DOUBLE" in text
    assert "'İstanbul'" in text
    assert "katilimci_no VARCHAR" in text and "R0" not in text


def test_extract_sql_variants():
    sql, expl = ai.extract_sql("Here you go.\n```sql\nSELECT 1\n```\nIt returns one.")
    assert sql == "SELECT 1" and "Here you go." in expl and "It returns one." in expl
    assert ai.extract_sql("```\nSELECT 2\n```")[0] == "SELECT 2"
    assert ai.extract_sql("I cannot answer that from this schema.")[0] is None
    assert ai.extract_sql("```sql\nSELECT 1\n```\n```sql\nSELECT 2\n```")[0] == "SELECT 1"


def test_ask_for_sql_sends_schema_and_question_and_parses_reply():
    client = FakeClient("```sql\nSELECT AVG(memnuniyet_1_5) FROM survey\n```\nAverages satisfaction; blanks are ignored.")
    r = ai.ask_for_sql("average satisfaction?", SCHEMA, client=client)
    assert r.error is None and r.sql.startswith("SELECT AVG") and "blanks" in r.explanation
    call = client.calls[0]
    assert "Table survey" in call["messages"][0]["content"] and "average satisfaction?" in call["messages"][0]["content"]
    assert call["system"] == ai.SYSTEM_PROMPT and call["max_tokens"] > 0
    assert r.prompt == call["messages"][0]["content"]          # what the user is shown = what was sent


def test_model_that_declines_returns_explanation_and_no_sql():
    r = ai.ask_for_sql("what is the weather?", SCHEMA, client=FakeClient("That is not in this data."))
    assert r.sql is None and r.error is None and "not in this data" in r.explanation


def test_empty_question_and_api_failure_give_friendly_errors_without_secrets():
    assert ai.ask_for_sql("  ", SCHEMA, client=FakeClient("x")).error == "Type a question first."

    class Broken:
        messages = SimpleNamespace(create=lambda **k: (_ for _ in ()).throw(RuntimeError("sk-ant-SECRET")))
    r = ai.ask_for_sql("q", SCHEMA, client=Broken())
    assert r.sql is None and "RuntimeError" in r.error and "SECRET" not in r.error


def test_unconfigured_app_reports_why_instead_of_crashing():
    old = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        assert not ai.is_configured()
        r = ai.ask_for_sql("average satisfaction?", SCHEMA)
        assert r.sql is None and "ANTHROPIC_API_KEY" in r.error
    finally:
        if old is not None:
            os.environ["ANTHROPIC_API_KEY"] = old


def test_ai_written_destructive_sql_is_stopped_by_the_validator():
    from modules.sql_validator import validate_sql  # imported here: needs sqlglot
    r = ai.ask_for_sql("clean up", SCHEMA, client=FakeClient("```sql\nDELETE FROM survey\n```"))
    assert r.sql == "DELETE FROM survey"
    assert not validate_sql(r.sql, {"survey"}).ok


class FailingClient:
    """A client whose request raises the given exception (named like the Anthropic SDK's own errors)."""
    def __init__(self, exc):
        self.messages = SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(exc))


def sdk_error(name, message="details", base=Exception):
    return type(name, (base,), {})(message)


def test_ai_errors_say_what_went_wrong_without_echoing_details():
    timeout_base = type("APIConnectionError", (Exception,), {})
    cases = {
        sdk_error("AuthenticationError", "invalid x-api-key sk-ant-SECRET"): "API key was rejected",
        sdk_error("RateLimitError"): "Too many requests",
        sdk_error("NotFoundError"): ai.AI_MODEL,
        sdk_error("APITimeoutError", base=timeout_base): "Could not reach",
        sdk_error("BadRequestError", "Your credit balance is too low"): "credit balance",
        sdk_error("SomethingNew"): "SomethingNew",
    }
    for exc, expected in cases.items():
        r = ai.ask_for_sql("average?", SCHEMA, client=FailingClient(exc))
        assert r.sql is None and expected in r.error, (type(exc).__name__, r.error)
        assert "SECRET" not in r.error and "details" not in r.error
