import io

import pandas as pd
import pytest

from modules.data_ingestion import IngestionError, ingest_file, make_columns_unique, sanitize_identifier
from modules.database_manager import DatabaseManager
from modules.validation import validate


def test_sanitize_turkish_and_symbols():
    assert sanitize_identifier("Satış Verisi 2024") == "satis_verisi_2024"
    assert sanitize_identifier("İstanbul Şubesi") == "istanbul_subesi"
    assert sanitize_identifier("2024 sales") == "t_2024_sales"
    assert sanitize_identifier("!!!") == "table"


def test_duplicate_columns_case_insensitive():
    cols, notes = make_columns_unique(["Name", "name", "", "Name"])
    assert cols == ["Name", "name_2", "column_3", "Name_3"]
    assert len(notes) == 3


def test_csv_comma():
    [t] = ingest_file("My Sales.csv", b"a,b\n1,2\n3,4\n")
    assert t.table_name == "my_sales" and t.df.shape == (2, 2)


def test_csv_semicolon_delimiter():
    [t] = ingest_file("x.csv", b"a;b\n1;2\n3;4\n")
    assert list(t.df.columns) == ["a", "b"]


def test_csv_turkish_cp1254():
    data = "şehir,tutar\nİstanbul,10\n".encode("cp1254")
    [t] = ingest_file("x.csv", data)
    assert t.df.loc[0, "şehir" if "şehir" in t.df.columns else t.df.columns[0]] is not None
    assert "İstanbul" in t.df.iloc[:, 0].tolist()


def test_excel_one_table_per_sheet_and_skips_blank():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame({"a": [1, 2]}).to_excel(w, sheet_name="Orders", index=False)
        pd.DataFrame({"b": [3]}).to_excel(w, sheet_name="Customers", index=False)
        pd.DataFrame().to_excel(w, sheet_name="Blank", index=False)
    tables = ingest_file("book.xlsx", buf.getvalue())
    assert [t.table_name for t in tables] == ["book_orders", "book_customers"]


@pytest.mark.parametrize("name,data", [("a.txt", b"x"), ("a.csv", b""), ("a.xlsx", b"not excel")])
def test_rejects_bad_files(name, data):
    with pytest.raises(IngestionError):
        ingest_file(name, data)


def _xlsx(rows, header=("a", "b")):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_warns_when_text_number_is_converted():
    data = _xlsx([(5, "x"), ("5", "y"), (3, "z"), (4, "w")])
    [t] = ingest_file("s.xlsx", data)
    assert any("'a'" in w and "converted to numbers" in w and "row 3" in w for w in t.warnings)


def test_warns_when_na_text_becomes_blank():
    data = _xlsx([(1, "x"), (2, "N/A"), (3, "z")])
    [t] = ingest_file("s.xlsx", data)
    assert any("'b'" in w and "read as blank" in w and "'N/A'" in w for w in t.warnings)


def test_no_warnings_on_clean_file_and_real_blanks():
    data = _xlsx([(1, "x"), (None, "y"), (3, None)])
    [t] = ingest_file("s.xlsx", data)
    assert t.warnings == []


def test_csv_numbers_are_not_flagged_but_na_is():
    [t] = ingest_file("c.csv", b"a,b\n5,N/A\n3,ok\n")
    assert not any("converted" in w for w in t.warnings)
    assert any("'b'" in w and "read as blank" in w for w in t.warnings)


def test_friendly_column_names():
    from modules.data_ingestion import friendly_column_names
    assert friendly_column_names(["Memnuniyet (1-5)", "Şehir", "Yaş grubu", "Tekrar alım niyeti"]) == [
        "memnuniyet_1_5", "sehir", "yas_grubu", "tekrar_alim_niyeti"]
    assert friendly_column_names(["A b", "a_b", "A-B"]) == ["a_b", "a_b_2", "a_b_3"]
    assert friendly_column_names(["!!!"]) == ["column_1"]


def test_blank_lines_inside_a_csv_keep_row_numbers_matching_the_file():
    # header = row 1, "1,3" = row 2, blank = row 3, "2,99" = row 4; trailing blank lines are dropped
    t = ingest_file("x.csv", b"id,score\n1,3\n\n2,99\n\n\n")[0]
    assert len(t.df) == 3 and t.df["score"].isna().tolist() == [False, True, False]
    report = validate(t.df, {"score": {"type": "range", "min": 1, "max": 5}})
    assert report["excel_row"].tolist() == [4]
    assert any("row 3" in w and "blank" in w for w in t.warnings)


def test_excel_blank_rows_are_reported_and_trailing_ones_dropped():
    from openpyxl import Workbook
    wb = Workbook()
    for row in [("id", "score"), (1, 3), (None, None), (2, 99), (None, None)]:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    t = ingest_file("x.xlsx", buf.getvalue())[0]
    assert len(t.df) == 3
    assert any("row 3" in w and "blank" in w for w in t.warnings)


def test_streamlit_upload_limit_matches_config():
    import pathlib
    import tomllib

    import config
    toml = tomllib.loads((pathlib.Path(config.BASE_DIR) / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert toml["server"]["maxUploadSize"] == config.MAX_UPLOAD_MB


@pytest.mark.parametrize("data", [b"\nid,score\n1,3\n2,4\n",            # blank line before the header
                                  b"id,score\r\n1,3\r\n2,4\r\n\r\n",     # trailing blank line (very common)
                                  b"id,score\n1,3\n2,4\n   \n"],          # whitespace-only line
                         ids=["leading", "trailing", "whitespace"])
def test_blank_lines_at_the_edges_do_not_change_the_table(data):
    t = ingest_file("x.csv", data)[0]
    assert len(t.df) == 2 and t.df["id"].tolist() == [1, 2]
    assert pd.api.types.is_integer_dtype(t.df["id"]) and pd.api.types.is_integer_dtype(t.df["score"])


def test_a_blank_line_inside_keeps_whole_numbers_whole():
    t = ingest_file("x.csv", b"id,score\n1,3\n\n2,4\n")[0]
    assert pd.api.types.is_integer_dtype(t.df["id"])                  # nullable Int64, not float 1.0
    assert t.df["id"].isna().tolist() == [False, True, False]
    db = DatabaseManager(":memory:")
    db.load_dataframe(t.df, "x", "x.csv")
    assert db.get_schema("x")["data_type"].tolist() == ["BIGINT", "BIGINT"]


def test_delimiter_only_line_and_blank_line_together_keep_row_numbers():
    # row 3 is ",", row 4 is empty, 99 is on row 5
    t = ingest_file("x.csv", b"id,score\n1,3\n,\n\n2,99\n")[0]
    assert len(t.df) == 4 and pd.api.types.is_integer_dtype(t.df["score"])
    report = validate(t.df, {"score": {"type": "range", "min": 1, "max": 5}})
    assert report["excel_row"].tolist() == [5]
    assert any("row 3, 4" in w for w in t.warnings)


def test_decimal_text_stays_decimal():
    t = ingest_file("x.csv", b"a,b\n1.0,1\n\n2.0,2\n")[0]
    assert pd.api.types.is_float_dtype(t.df["a"]) and pd.api.types.is_integer_dtype(t.df["b"])
