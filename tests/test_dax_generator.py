import re

import pandas as pd
import pytest

from modules import dax_generator as d


def survey():
    n = 30
    return pd.DataFrame({
        "Katılımcı No": [f"R{i:03d}" for i in range(n)],
        "Tarih": ["2026-09-%02d" % (i % 28 + 1) for i in range(n)],
        "Şehir": ["Ankara", "İzmir", "Bursa"] * 10,
        "Memnuniyet (1-5)": [float(i % 5 + 1) for i in range(n)],
        "Tavsiye (0-10)": [float(i % 11) for i in range(n)],
        "Tekrar alım niyeti": ["Evet", "Hayır"] * 15,
    }).assign(**{"Memnuniyet (1-5)": lambda x: x["Memnuniyet (1-5)"].where(x.index != 3)})


RULES = {"Memnuniyet (1-5)": {"type": "range", "min": 1, "max": 5},
         "Tavsiye (0-10)": {"type": "range", "min": 0, "max": 10}}


def by_name(ms):
    return {m.name: m for m in ms}


def test_quoting_helpers():
    assert d.dax_table("my table's") == "'my table''s'"
    assert d.dax_col("t", "Memnuniyet (1-5)") == "'t'[Memnuniyet (1-5)]"
    assert d.dax_col("t", "a]b") == "'t'[a]]b]"
    assert d.dax_str('say "hi"') == '"say ""hi"""'
    assert d.dax_ref("NPS (x)") == "[NPS (x)]"


def test_expected_measures_for_a_survey_table():
    m = by_name(d.generate_measures(survey(), "test_6", RULES))
    assert m["Total Rows"].dax == "COUNTROWS('test_6')"
    assert m["Distinct Katılımcı No"].dax == "DISTINCTCOUNTNOBLANK('test_6'[Katılımcı No])"
    assert m["Average Memnuniyet (1-5)"].dax == "AVERAGE('test_6'[Memnuniyet (1-5)])"
    assert "Missing Memnuniyet (1-5)" in m and "Missing Tavsiye (0-10)" not in m      # only where blanks exist
    assert "Top-box % (Memnuniyet (1-5))" in m
    assert "NPS (Tavsiye (0-10))" in m and "Evet % (Tekrar alım niyeti)" in m
    assert "Average Şehir" not in m                                                    # text columns get no average


def test_nps_uses_isblank_guard_and_references_its_parts():
    m = by_name(d.generate_measures(survey(), "t", RULES))
    assert "NOT ISBLANK" in m["Promoters % (Tavsiye (0-10))"].dax
    assert "NOT ISBLANK" in m["Detractors % (Tavsiye (0-10))"].dax
    nps = m["NPS (Tavsiye (0-10))"]
    assert "[Promoters % (Tavsiye (0-10))]" in nps.dax and "[Detractors % (Tavsiye (0-10))]" in nps.dax


def test_every_expression_has_balanced_brackets_and_quotes():
    for m in d.generate_measures(survey(), "t", RULES):
        assert m.dax.count("(") == m.dax.count(")"), m.name
        assert m.dax.count("[") == m.dax.count("]"), m.name
        assert m.dax.count('"') % 2 == 0, m.name


def test_date_table_and_time_intelligence_with_one_month_warning():
    m = by_name(d.generate_measures(survey(), "t", RULES))
    assert m["Date"].kind == "table" and "CALENDAR(MIN('t'[Tarih]), MAX('t'[Tarih]))" in m["Date"].dax
    assert "PREVIOUSMONTH" in m["Rows Prev Month"].dax
    assert "only 1 month" in m["Rows MoM %"].assumptions


def test_no_date_measures_without_a_date_column():
    df = survey().drop(columns=["Tarih"])
    names = {x.name for x in d.generate_measures(df, "t", RULES)}
    assert "Date" not in names and "Rows MoM %" not in names


def test_scale_is_inferred_when_there_is_no_rule_and_labelled_so():
    m = by_name(d.generate_measures(survey(), "t", {}))
    assert "INFERRED" in m["NPS (Tavsiye (0-10))"].assumptions or "INFERRED" in m["Promoters % (Tavsiye (0-10))"].assumptions


def test_dax_file_has_comments_and_every_measure():
    ms = d.generate_measures(survey(), "t", RULES)
    text = d.format_dax_file(ms, "t")
    assert "// Measure: Total Rows" in text and "Total Rows =\n    COUNTROWS('t')" in text
    assert all(m.name in text for m in ms)


def test_choosing_a_measure_also_includes_what_it_depends_on():
    ms = d.generate_measures(survey(), "t", RULES)
    picked = {m.name for m in d.with_dependencies(ms, ["NPS (Tavsiye (0-10))", "Rows MoM %"])}
    assert picked == {"NPS (Tavsiye (0-10))", "Promoters % (Tavsiye (0-10))", "Detractors % (Tavsiye (0-10))",
                      "Rows MoM %", "Rows Prev Month", "Total Rows", "Date"}


def test_dependencies_keep_the_generated_order():
    ms = d.generate_measures(survey(), "t", RULES)
    picked = d.with_dependencies(ms, ["NPS (Tavsiye (0-10))"])
    order = [m.name for m in ms]
    assert [m.name for m in picked] == sorted((m.name for m in picked), key=order.index)


def sales():
    n = 12
    return pd.DataFrame({
        "order_id": [f"O{i // 2:03d}" for i in range(n)],         # two lines per order
        "order_date": ["2026-0%d-15" % (i % 3 + 1) for i in range(n)],
        "product": ["A", "B", "C"] * 4,
        "quantity": [1, 2, 3] * 4,
        "unit_price": [10.0, 20.0, 5.5] * 4,
        "revenue": [10.0, 40.0, 16.5] * 4,
    })


def test_sales_table_gets_revenue_orders_and_average_order_value():
    m = by_name(d.generate_measures(sales(), "sales"))
    assert m["Total revenue"].dax == "SUM('sales'[revenue])"
    assert m["Total quantity"].dax == "SUM('sales'[quantity])"
    assert "Total unit_price" not in m                    # adding up unit prices means nothing
    assert m["Total Orders"].dax == "DISTINCTCOUNTNOBLANK('sales'[order_id])"
    assert m["Average Order Value"].dax == "DIVIDE([Total revenue], [Total Orders])"
    assert m["Average Order Value"].requires == ["Total revenue", "Total Orders"]


def test_monthly_revenue_change_uses_the_date_table():
    ms = d.generate_measures(sales(), "sales")
    m = by_name(ms)
    assert m["Total revenue Prev Month"].dax == "CALCULATE([Total revenue], PREVIOUSMONTH('Date'[Date]))"
    assert m["Total revenue MoM %"].dax == ("DIVIDE([Total revenue] - [Total revenue Prev Month], "
                                           "[Total revenue Prev Month])")
    chosen = [x.name for x in d.with_dependencies(ms, ["Total revenue MoM %"])]
    assert {"Date", "Total revenue", "Total revenue Prev Month", "Total revenue MoM %"} <= set(chosen)


def test_turkish_sales_column_names():
    df = pd.DataFrame({"Fatura No": ["F1", "F1", "F2", "F3", "F4", "F5"],
                       "SATIŞ TUTARI": [100.0, 50.0, 80.0, 20.0, 10.0, 5.0],
                       "Adet": [1, 1, 2, 1, 1, 1]})
    m = by_name(d.generate_measures(df, "satis"))
    assert m["Total SATIŞ TUTARI"].dax == "SUM('satis'[SATIŞ TUTARI])"
    assert m["Total Adet"].dax == "SUM('satis'[Adet])"
    assert m["Total Orders"].dax == "DISTINCTCOUNTNOBLANK('satis'[Fatura No])"


def test_without_an_order_column_average_order_value_says_it_assumes_one_row_per_order():
    df = sales().drop(columns="order_id")
    m = by_name(d.generate_measures(df, "sales"))
    assert "Total Orders" not in m
    aov = m["Average Order Value"]
    assert aov.dax == "DIVIDE([Total revenue], [Total Rows])" and "one row is one order" in aov.assumptions


def test_survey_table_gets_no_sales_measures():
    names = {m.name for m in d.generate_measures(survey(), "test_6", RULES)}
    assert not {n for n in names if n.startswith("Total ") and n != "Total Rows"}
    assert "Average Order Value" not in names


def test_order_column_is_not_an_amount_or_a_date():
    df = sales().rename(columns={"revenue": "Order Amount"}).drop(columns="order_id")
    m = by_name(d.generate_measures(df, "s"))
    assert m["Total Order Amount"].dax == "SUM('s'[Order Amount])"
    assert "Total Orders" not in m                          # order_date and Order Amount are not order numbers


@pytest.mark.parametrize("cols, revenue", [
    ({"Discount Amount": [1.0] * 6, "revenue": [9.0] * 6}, "revenue"),         # discount is not revenue
    ({"salesperson": [1, 2, 3, 1, 2, 3], "Amount Due": [5.0] * 6}, None),        # neither is revenue
    ({"sale_id": [1, 2, 3, 4, 5, 6], "Satış Tutarı": [5.0] * 6}, "Satış Tutarı"),
    ({"Satış Temsilcisi": [1, 2] * 3, "Satış Kanalı": [1, 2] * 3, "amount": [5.0] * 6}, "amount"),
    ({"Satış Fiyatı": [5.0] * 6, "KDV Tutarı": [1.0] * 6}, None),
])
def test_only_real_revenue_columns_are_summed(cols, revenue):
    m = by_name(d.generate_measures(pd.DataFrame(cols), "s"))
    totals = {n for n in m if n.startswith("Total ") and n != "Total Rows"}
    assert totals == ({f"Total {revenue}"} if revenue else set())
    assert ("Average Order Value" in m) == bool(revenue)


@pytest.mark.parametrize("extra", [
    {"Order Status": ["ok", "no"] * 6}, {"Order Total": list(range(100, 112))}, {"Orders": list(range(12))},
    {"Sipariş Tarihi": ["15.01.2026"] * 12}, {"Average Order Value": [1.0] * 12},
])
def test_only_an_order_number_column_counts_orders(extra):
    df = pd.concat([pd.DataFrame(extra), sales()], axis=1)       # the decoy comes before order_id
    assert by_name(d.generate_measures(df, "s"))["Total Orders"].dax == "DISTINCTCOUNTNOBLANK('s'[order_id])"


def test_average_order_value_names_the_columns_it_guessed():
    aov = by_name(d.generate_measures(sales(), "s"))["Average Order Value"]
    assert "revenue" in aov.assumptions and "order_id" in aov.assumptions


@pytest.mark.parametrize("name, kind", [
    ("Satış Adedi", "quantity"), ("Sales Qty", "quantity"), ("Sales Units", "quantity"), ("Satış Miktarı", "quantity"),
    ("Revenue Target", None), ("Hedef Satış", None), ("Avg Revenue", None), ("Ortalama Satış", None),
    ("Revenue per Unit", None), ("Sales Growth %", None), ("Sales Rank", None),
    ("Satış Tutarı (KDV Dahil)", "revenue"), ("Revenue (excl. tax)", "revenue"), ("KDV Tutarı", None),
    ("Net Sales", "revenue"), ("Toplam Tutar", "revenue"),
])
def test_summable_column_names(name, kind):
    assert d._summable(name) == kind


@pytest.mark.parametrize("name", ["OrderID", "OrderNo", "InvoiceID", "TransactionID", "Order No", "Sipariş Numarası"])
def test_order_number_names_including_joined_words(name):
    df = pd.DataFrame({name: ["a", "a", "b", "c", "d", "e"], "Revenue": [1.0] * 6})
    assert by_name(d.generate_measures(df, "s"))["Total Orders"].dax == f"DISTINCTCOUNTNOBLANK('s'[{name}])"


def test_true_false_column_gets_a_share_measure():
    df = pd.DataFrame({"ok": pd.array([True, None, False, True], dtype="boolean")})
    m = by_name(d.generate_measures(df, "t"))
    assert m["True % (ok)"].dax == "DIVIDE(CALCULATE(COUNTROWS('t'), 't'[ok] = TRUE()), COUNTA('t'[ok]))"


def test_numeric_id_columns_are_counted_not_averaged():
    df = sales().assign(order_id=[1001 + i // 2 for i in range(12)], **{"Müşteri No": [1, 2, 3] * 4})
    m = by_name(d.generate_measures(df, "s"))
    assert "Average order_id" not in m and "Average Müşteri No" not in m
    assert m["Distinct Müşteri No"].dax == "DISTINCTCOUNTNOBLANK('s'[Müşteri No])"
    assert not any("Müşteri No" in n and "%" in n for n in m)              # 1-3 in an ID is not a rating scale


@pytest.mark.parametrize("col", ["number_of_children", "Not", "notes_score"])
def test_real_numbers_with_id_like_letters_keep_their_average(col):
    assert f"Average {col}" in by_name(d.generate_measures(pd.DataFrame({col: [40, 55, 70, 70]}), "s"))


def test_a_range_rule_means_the_column_is_a_real_number():
    df = pd.DataFrame({"Puan No": [1, 2, 3, 4, 5]})
    m = by_name(d.generate_measures(df, "s", {"Puan No": {"type": "range", "min": 1, "max": 5}}))
    assert "Average Puan No" in m


def test_tables_of_one_model_never_share_a_measure_name():
    """Power BI allows a measure name only once in the whole model."""
    from modules import demo_data
    tables = {**demo_data.build_demo(), "returns": sales()}
    seen = {}
    for name, df in tables.items():
        others = [c for n, other in tables.items() if n != name for c in other.columns]
        ms = d.generate_measures(df, name, {}, other_columns=others)
        known = {m.name for m in ms}
        for m in ms:
            if m.kind == "measure":
                assert m.name.casefold() not in seen, (name, m.name, seen.get(m.name.casefold()))
                seen[m.name.casefold()] = name
            refs = set(re.findall(r"(?<!['\w])\[([^\]]+)\]", m.dax)) - {"Date"}
            assert refs <= known                                           # references use the final names
            assert {r for r in m.requires if not r.startswith("'")} <= known | {name}
    assert seen["total rows (sales)"] == "sales" and seen["average unit_price (products)"] == "products"


def test_a_table_on_its_own_keeps_the_short_names():
    m = by_name(d.generate_measures(sales(), "sales"))
    assert "Total Rows" in m and "Total revenue" in m
    m = by_name(d.generate_measures(sales(), "sales", other_columns=["city"]))
    assert "Total Rows (sales)" in m and "Total revenue" in m              # only names that can repeat change


@pytest.mark.parametrize("col", ["SatışNo", "FişNo", "SiparişNo", "MüşteriNo"])
def test_joined_turkish_id_names_are_counted(col):
    m = by_name(d.generate_measures(pd.DataFrame({col: [101, 102, 102, 103], "Tutar": [5.0] * 4}), "s"))
    assert f"Distinct {col}" in m and f"Average {col}" not in m and f"Total {col}" not in m
    assert "Total Tutar" in m


def test_enjoyment_score_is_not_a_key():
    assert "Average Keyif" in by_name(d.generate_measures(pd.DataFrame({"Keyif": [1, 3, 5, 4]}), "s"))


def test_only_a_range_rule_turns_an_id_into_a_number():
    df = pd.DataFrame({"Posta Kodu": [34000, 34000, 6000]})
    rule = {"Posta Kodu": {"type": "allowed", "values": ["34000", "6000"]}}
    assert "Average Posta Kodu" not in by_name(d.generate_measures(df, "s", rule))
