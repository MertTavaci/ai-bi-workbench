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


def test_same_generic_id_name_in_two_tables_is_not_a_relationship():
    orders = pd.DataFrame({"id": [1, 2, 3, 4]})
    customers = pd.DataFrame({"id": [1, 2, 3, 4, 5]})
    assert rels({"orders": orders, "customers": customers}) == {}
    products = pd.DataFrame({"id": [1, 2, 3], "unit_price": [10.0, 20.0, 30.0], "product_name": ["a", "b", "c"]})
    sales = pd.DataFrame({"id": [1, 2, 3, 4], "product_id": [1, 1, 2, 3]})
    copy = products.rename(columns={"id": "pid"})
    assert set(rels({"products": products, "sales": sales, "products_2": copy})) == {
        ("sales", "product_id", "products", "id")}


def test_turkish_and_power_bi_style_table_names():
    musteriler = pd.DataFrame({"no": [1, 2, 3], "Kod": ["A", "B", "C"]})
    satislar = pd.DataFrame({"musteri_no": [1, 2, 2, 3], "Müşteri Kodu": ["A", "A", "B", "C"]})
    r = rels({"musteriler": musteriler, "satislar": satislar})
    assert ("satislar", "musteri_no", "musteriler", "no") in r and ("satislar", "Müşteri Kodu", "musteriler", "Kod") in r
    dim = pd.DataFrame({"id": [1, 2, 3]})
    fact = pd.DataFrame({"customer_id": [1, 2, 3, 3]})
    assert ("fact_sales", "customer_id", "dim_customer", "id") in rels({"dim_customer": dim, "fact_sales": fact})
    assert rels({"a": pd.DataFrame({"id": [1, 2, 3]}), "s": pd.DataFrame({"age_no": [1, 2, 3, 3]})}) == {}


def test_decided_relationships_are_not_suggested_again():
    r = dm.find_relationships(demo_data.build_demo())
    decided = pd.DataFrame([{"from_table": "sales", "from_column": "customer_id", "to_table": "customers",
                             "to_column": "customer_id", "status": "rejected"}])
    left = dm.undecided_relationships(r, decided)
    assert list(left["from_column"]) == ["product_id"] and list(left.columns) == list(r.columns)
    assert dm.undecided_relationships(r, decided.iloc[0:0]).equals(r)
    assert list(dm.undecided_relationships(r.iloc[0:0], decided).columns) == list(r.columns)   # empty keeps columns


def links(*rows):
    return pd.DataFrame(rows, columns=dm.REL_KEY)


def test_table_roles_from_confirmed_links():
    r = dm.table_roles(["sales", "customers", "products", "categories", "notes"],
                       links(("sales", "customer_id", "customers", "customer_id"),
                             ("sales", "product_id", "products", "product_id"),
                             ("products", "category_id", "categories", "category_id")))
    role = dict(zip(r["table"], r["role"]))
    assert role == {"sales": dm.FACT, "customers": dm.DIMENSION, "products": dm.SNOWFLAKE,
                    "categories": dm.DIMENSION, "notes": dm.UNLINKED}
    assert list(r.columns) == dm.ROLE_COLUMNS and list(r["table"])[0] == "sales"        # facts first
    assert dm.table_roles(["a"], links()).loc[0, "role"] == dm.UNLINKED


def test_link_cardinality_as_power_bi_sees_it():
    assert dm.link_cardinality(pd.Series(["C1", "C1", "C2"])) == "many-to-one"
    assert dm.link_cardinality(pd.Series(["C1", "c1 ", None])) == "many-to-one"        # one value in Power BI
    assert dm.link_cardinality(pd.Series([1, 2, None])) == "one-to-one"                 # blanks do not repeat
