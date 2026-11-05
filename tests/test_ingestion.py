import io

import pandas as pd
import pytest

from modules.data_ingestion import IngestionError, ingest_file, make_columns_unique, sanitize_identifier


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
