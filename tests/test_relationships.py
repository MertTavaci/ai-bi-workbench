import pandas as pd

from modules import data_modeling as dm
from modules import demo_data


def rels(tables):
    r = dm.find_relationships(tables)
    return {(x.from_table, x.from_column, x.to_table, x.to_column): x for x in r.itertuples(index=False)}


def test_demo_data_has_the_intended_problems():
    t = demo_data.build_demo()
    assert set(t) == {"customers", "products", "sales"}
    s = t["sales"]
    assert {"C999"} <= set(s["customer_id"]) and {"P099"} <= set(s["product_id"])
    assert {0, -2, 99} <= set(s["quantity"]) and s["revenue"].isna().any() and s.duplicated().any()
    assert t["customers"]["city"].str.strip().str.casefold().nunique() < t["customers"]["city"].nunique()
    assert demo_data.build_demo()["sales"].equals(s)                                  # same data every time


def test_demo_relationships_and_their_orphans():
    r = rels(demo_data.build_demo())
    c = r[("sales", "customer_id", "customers", "customer_id")]
    p = r[("sales", "product_id", "products", "product_id")]
    assert c.orphan_rows == 2 and c.orphan_examples == "C999" and c.cardinality == "many-to-one"
    assert p.orphan_rows == 1 and p.orphan_examples == "P099"
    assert len(r) == 2


def test_generic_id_on_the_one_side_matches_by_table_name():
    customers = pd.DataFrame({"id": [1, 2, 3], "name": ["a", "b", "c"]})
    orders = pd.DataFrame({"order_id": [10, 11, 12, 13], "customer_id": [1, 1, 3, 2]})
    assert ("orders", "customer_id", "customers", "id") in rels({"customers": customers, "orders": orders})


def test_small_whole_numbers_that_overlap_by_chance_are_not_related():
    products = pd.DataFrame({"id": [1, 2, 3, 4, 5]})
    survey = pd.DataFrame({"score": [1, 2, 3, 4, 5, 5], "age_group": [1, 2, 2, 3, 3, 4]})
    assert rels({"products": products, "survey": survey}) == {}


def test_same_name_but_values_do_not_match_is_not_suggested():
    a = pd.DataFrame({"customer_id": ["C1", "C2", "C3"]})
    b = pd.DataFrame({"customer_id": ["X1", "X2", "C1", "X4"]})
    assert ("b", "customer_id", "a", "customer_id") not in rels({"a": a, "b": b})


def test_text_matches_ignoring_case_and_spaces_like_power_bi():
    a = pd.DataFrame({"customer_id": ["C1", "C2", "C3"]})
    b = pd.DataFrame({"customer_id": ["c1", "C2 ", "C3", "C3"]})
    assert rels({"a": a, "b": b})[("b", "customer_id", "a", "customer_id")].orphan_rows == 0


def test_fewer_than_two_tables_gives_an_empty_report():
    assert dm.find_relationships({"a": pd.DataFrame({"id": [1, 2]})}).empty
