import io
import zipfile

import pandas as pd

from modules import dax_generator as d
from modules import powerbi_export as pb
from tests.test_dax_generator import RULES, survey


def open_zip(data):
    return zipfile.ZipFile(io.BytesIO(data))


def test_m_types():
    assert pb.m_type(pd.Series([1, 2])) == "Int64.Type"
    assert pb.m_type(pd.Series([1.0, None, 3.0])) == "Int64.Type"        # whole numbers with a blank
    assert pb.m_type(pd.Series([1.5, 2.0])) == "type number"
    assert pb.m_type(pd.Series([True, False])) == "type logical"
    assert pb.m_type(pd.Series(["2026-09-01", "2026-09-02"])) == "type date"
    # a time part would make Power Query's date conversion fail: use datetime instead
    assert pb.m_type(pd.Series(["2026-09-01 10:30:00", "2026-09-02 08:00:00"])) == "type datetime"
    assert pb.m_type(pd.Series(["2026-09-01", "2026-09-02T08:00"])) == "type datetime"
    assert pb.m_type(pd.Series(["2026-09-01"] * 19 + ["bilinmiyor"])) == "type date"    # one bad value: still date
    assert pb.m_type(pd.Series(["a", "b"])) == "type text"


def test_power_query_script_types_and_quote_escaping():
    df = pd.DataFrame({'Say "hi"': ["a"], "Tarih": ["2026-09-01"], "n": [1.5]})
    m = pb.build_power_query(df, "t", "t.csv")
    assert '{"Say ""hi""", type text}' in m and '{"Tarih", type date}' in m and '{"n", type number}' in m
    assert "Csv.Document" in m and '"en-US"' in m and "C:\\PATH\\TO\\t.csv" in m and "C:\\\\" not in m


def test_package_contents_with_cleaning_log():
    df = survey()
    log = pd.DataFrame([{"action": "rule_blank", "column_name": "Memnuniyet (1-5)", "excel_row": 51,
                         "old_value": "99.0", "new_value": None, "rows_affected": 1}])
    z = open_zip(pb.build_export_package(df, "test_6", RULES, log, d.generate_measures(df, "test_6", RULES), "cleaned"))
    names = set(z.namelist())
    assert {"test_6.csv", "load_test_6.pq", "measures.dax", "data_dictionary.md", "README.md", "cleaning_log.csv"} <= names
    csv = z.read("test_6.csv")
    assert csv.startswith(b"\xef\xbb\xbf") and "İzmir".encode("utf-8") in csv           # BOM + Turkish letters intact
    assert "rule_blank: 1 change(s)" in z.read("data_dictionary.md").decode("utf-8")
    assert "Total Rows =" in z.read("measures.dax").decode("utf-8")
    assert "does not create a .pbix or .pbip" in z.read("README.md").decode("utf-8")


def test_original_export_has_no_log_file_and_says_so():
    df = survey()
    z = open_zip(pb.build_export_package(df, "t", {}, pd.DataFrame(), [], "original"))
    assert "cleaning_log.csv" not in z.namelist()
    assert "None. This is the data as uploaded" in z.read("data_dictionary.md").decode("utf-8")


def test_data_dictionary_lists_columns_blanks_and_rules():
    df = survey()
    text = pb.build_data_dictionary(df, "t", RULES, pd.DataFrame(), "original")
    assert "| Memnuniyet (1-5) | Int64.Type | 1 |" in text and "1 to 5" in text
    assert "| Tarih | type date |" in text


def test_only_chosen_measures_go_into_the_dax_file():
    df = survey()
    all_ms = d.generate_measures(df, "t", RULES)
    z = open_zip(pb.build_export_package(df, "t", RULES, None, [m for m in all_ms if m.name == "Total Rows"]))
    dax = z.read("measures.dax").decode("utf-8")
    assert "Total Rows" in dax and "NPS" not in dax


def test_number_too_large_for_parquet_still_gives_the_package():
    df = pd.DataFrame({"id": [2**70, 1]})                       # beyond int64: Parquet cannot store it
    z = zipfile.ZipFile(io.BytesIO(pb.build_export_package(df, "t", None, None, [])))
    assert "t.csv" in z.namelist() and "t.parquet" not in z.namelist()
    assert "1180591620717411303424" in z.read("t.csv").decode("utf-8-sig")
    assert "does not fit" in z.read("README.md").decode()


def test_model_doc_lists_roles_and_relationships_with_power_bi_settings():
    from modules import data_modeling as dm
    links = pd.DataFrame([("sales", "customer_id", "customers", "customer_id", True),
                          ("sales", "product_id", "products", "product_id", False),
                          ("sales", "ship_date", "dates", "date", True),
                          ("sales", "order_date", "dates", "date", True),
                          ("a|b", "c", "customers", "customer_id", True)],
                         columns=dm.REL_KEY + ["found"])
    roles = dm.table_roles(["sales", "customers", "products", "dates", "a|b"], links)
    doc = pb.build_model_doc(roles, links)
    assert "| sales | Fact |" in doc and "| customers | Dimension |" in doc
    assert "sales[customer_id]" in doc and "customers[customer_id]" in doc and "Many to one (*:1)" in doc
    assert "Single" in doc and "One to one" not in doc and doc.count("no longer in the table") == 1
    assert "sales has 2 relationships to dates" in doc and "USERELATIONSHIP" in doc
    assert "| a\\|b |" in doc and "a\\|b[c]" in doc                                          # | escaped
    z = open_zip(pb.build_export_package(pd.DataFrame({"x": [1]}), "sales", None, None, [], model_doc=doc))
    assert z.read("model.md").decode() == doc and "model.md" in z.read("README.md").decode()
    z = open_zip(pb.build_export_package(pd.DataFrame({"x": [1]}), "t", None, None, []))
    assert "model.md" not in z.namelist() and "model.md" not in z.read("README.md").decode()
