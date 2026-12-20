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


def test_decimal_comma_numbers_in_a_turkish_csv_are_numbers():
    data = "Ürün;Fiyat;Tutar;Kod\nA;12,5;1.234,50;001\nB;3;-7,25;002\nC;;0,5;003\n".encode("cp1254")
    t = ingest_file("satis.csv", data)[0]
    assert t.df["Fiyat"].tolist()[:2] == [12.5, 3.0] and pd.isna(t.df["Fiyat"][2])
    assert t.df["Tutar"].tolist() == [1234.5, -7.25, 0.5]
    assert t.df["Kod"].tolist() == [1, 2, 3]                    # unchanged: plain numbers were already numbers
    assert any("Fiyat" in n and "decimal comma" in n for n in t.notes)
    assert not t.warnings


def test_text_that_only_looks_partly_like_numbers_stays_text():
    data = "a;b;c\n12,5;15.01.2026;1,2,3\nyok;16.01.2026;4,5,6\n".encode("utf-8")
    t = ingest_file("x.csv", data)[0]
    assert t.df["a"].tolist() == ["12,5", "yok"]               # one non-number: the column is left alone
    assert t.df["b"].tolist() == ["15.01.2026", "16.01.2026"]   # dates are not numbers
    assert t.df["c"].tolist() == ["1,2,3", "4,5,6"]


def test_decimal_comma_column_with_a_blank_row_keeps_row_numbers():
    t = ingest_file("x.csv", "id;tutar\n1;2,5\n\n2;99,9\n".encode("utf-8"))[0]
    assert t.df["tutar"].isna().tolist() == [False, True, False]
    report = validate(t.df, {"tutar": {"type": "range", "min": 0, "max": 10}})
    assert report["excel_row"].tolist() == [4]


def test_non_ascii_digits_stay_text_instead_of_breaking_the_upload():
    t = ingest_file("x.csv", "id;v\n1;１２,５\n2;3,5\n".encode("utf-8"))[0]
    assert t.df["v"].tolist() == ["１２,５", "3,5"]


def test_note_shows_a_large_number_in_full():
    t = ingest_file("x.csv", "id;v\n1;1.234.567,89\n2;3,5\n".encode("utf-8"))[0]
    assert t.df["v"].tolist() == [1234567.89, 3.5]
    assert any("1.234.567,89 -> 1234567.89" in n for n in t.notes)


def test_comma_with_three_digits_after_it_is_ambiguous_and_stays_text():
    # "1,234" is one thousand two hundred thirty-four in an English file, 1.234 in a Turkish one
    t = ingest_file("x.csv", b'id,v\n1,"1,234"\n2,"2,500"\n3,12\n')[0]
    assert t.df["v"].tolist() == ["1,234", "2,500", "12"]
    assert any("'v'" in w and "1,234" in w for w in t.warnings)


def test_thousands_dots_are_read_as_thousands_in_a_turkish_file():
    t = ingest_file("x.csv", "id;adet;fiyat\n1;2.500;12,5\n2;1.250;3,5\n3;800;1,0\n".encode("utf-8"))[0]
    assert t.df["adet"].tolist() == [2500, 1250, 800] and pd.api.types.is_integer_dtype(t.df["adet"])
    assert any("'adet'" in n and "2.500 -> 2500" in n for n in t.notes)
    assert not t.warnings


def test_without_turkish_evidence_a_possible_thousands_dot_is_only_warned_about():
    t = ingest_file("x.csv", b"id;v\n1;2.500\n2;1.250\n")[0]
    assert t.df["v"].tolist() == [2.5, 1.25]                     # unchanged: could be an English decimal point
    assert any("'v'" in w and "2.500" in w for w in t.warnings)


def test_ordinary_decimals_get_no_thousands_warning():
    t = ingest_file("x.csv", b"id;v;w\n1;2.5;12,5\n2;1.25;3,5\n")[0]
    assert t.df["v"].tolist() == [2.5, 1.25] and not t.warnings   # not every dot is followed by three digits


def test_thousands_dot_column_with_a_blank_row():
    t = ingest_file("x.csv", "id;adet;fiyat\n1;2.500;12,5\n\n2;1.250;3,5\n".encode("utf-8"))[0]
    assert t.df["adet"].isna().tolist() == [False, True, False] and t.df["adet"][2] == 1250


def test_several_thousands_groups_are_read_too():
    t = ingest_file("x.csv", "id;v;p\n1;1.250.000;1,5\n2;2.500;2,5\n".encode("utf-8"))[0]
    assert t.df["v"].tolist() == [1250000, 2500]
    t = ingest_file("x.csv", b"id;v\n1;1.250.000\n2;2.000.000\n")[0]         # no Turkish evidence: text + warning
    assert t.df["v"].tolist() == ["1.250.000", "2.000.000"] and any("'v'" in w for w in t.warnings)


def test_a_number_too_large_for_whole_numbers_does_not_break_the_upload():
    t = ingest_file("x.csv", "id;v;p\n1;99999999999999999999;1,5\n2;1.000;2,5\n".encode("utf-8"))[0]
    assert any("'v'" in w for w in t.warnings)


def test_a_leading_zero_group_is_not_a_thousands_dot():
    t = ingest_file("x.csv", "id;v;p\n1;0.500;1,5\n2;1.250;2,5\n".encode("utf-8"))[0]
    assert t.df["v"].tolist() == [0.5, 1.25]


def test_excel_blank_row_keeps_whole_numbers_and_yes_no_values():
    data = _xlsx([(1, 3, True, 1.5), (None, None, None, None), (2, 5, False, 2.0), (3, None, True, 4.25)],
                 header=("id", "puan", "ok", "fiyat"))
    t = ingest_file("x.xlsx", data)[0]
    assert str(t.df["id"].dtype) == "Int64" and t.df["id"].tolist()[2:] == [2, 3]
    assert str(t.df["puan"].dtype) == "Int64"
    assert str(t.df["ok"].dtype) == "boolean" and t.df["ok"].tolist()[2:] == [False, True]
    assert t.df["fiyat"].dtype == "float64"                          # has real decimals: stays decimal
    db = DatabaseManager(":memory:")
    db.load_dataframe(t.df, "x", "x.xlsx")
    assert db.get_schema("x")["data_type"].tolist() == ["BIGINT", "BIGINT", "BOOLEAN", "DOUBLE"]


def test_excel_text_stored_number_still_gives_its_warning():
    t = ingest_file("x.xlsx", _xlsx([(5, "x"), (None, None), ("6", "y")]))[0]
    assert t.df["a"].dtype == "float64"                              # a text cell: not decided as whole numbers
    assert any("converted to numbers" in w for w in t.warnings)


def test_whole_number_too_large_for_int64_is_kept_as_text_with_a_warning():
    t = ingest_file("x.xlsx", _xlsx([(-2**70, 1), (None, None), (5, 2)]))[0]          # too large for Int64
    assert t.df["a"].tolist()[0].startswith("-118059162071741") and pd.isna(t.df["a"][1])  # Excel keeps 15 digits
    assert any("too large" in w for w in t.warnings)
    t = ingest_file("x.csv", b"id,v\n1180591620717411303424,1\n1,2\n")[0]
    assert t.df["id"].tolist() == ["1180591620717411303424", "1"]
    db = DatabaseManager(":memory:")
    name = db.load_dataframe(t.df, "t", "x.csv")
    assert db.get_table(name)["id"].tolist() == ["1180591620717411303424", "1"]          # every digit survives
