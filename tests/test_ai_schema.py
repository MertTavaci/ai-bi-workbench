import pandas as pd
import pytest

from modules import ai_assistant as ai
from modules.database_manager import DatabaseManager


@pytest.fixture
def db():
    d = DatabaseManager(":memory:")
    df = pd.DataFrame({"Şehir": ["a", "b", "a"], "Memnuniyet (1-5)": [4.0, None, 2.0],
                       "Kişi No": ["R1", "R2", "R3"]})
    d.load_dataframe(df, "survey", "s.csv")
    yield d
    d.close()


def test_schema_overview_has_structure_and_small_category_values(db):
    ov = ai.schema_overview(db, include_values=True, max_values=2)
    assert ov[0]["view"] == "survey" and ov[0]["rows"] == 3 and ov[0]["version"] == "original"
    cols = {c["name"]: c for c in ov[0]["columns"]}
    assert cols["sehir"]["values"] == ["a", "b"]
    assert cols["memnuniyet_1_5"]["type"] == "DOUBLE" and cols["memnuniyet_1_5"]["values"] is None
    assert cols["kisi_no"]["values"] is None            # 3 distinct IDs > max_values: never sent


def test_schema_overview_without_values_sends_none(db):
    ov = ai.schema_overview(db, include_values=False)
    assert all(c["values"] is None for c in ov[0]["columns"])
