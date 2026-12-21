"""A small demo model (customers, products, sales) with problems put in on purpose, so every page has something
to find: spelling variants, repeated rows, blank revenue, odd quantities and sales whose customer or product is
missing from its list (orphans C999 and P099). The same data every time (fixed seed)."""
import numpy as np
import pandas as pd

CITIES = ["İstanbul", "Ankara", "İzmir", "Antalya", "Bursa"]
CITY_VARIANTS = {3: "ISTANBUL", 7: "İstanbul ", 12: "istanbul", 18: "Antalya "}     # customer index -> spelling


def build_demo() -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(42)
    customers = pd.DataFrame({
        "customer_id": [f"C{i:03d}" for i in range(1, 41)],
        "customer_name": [f"Customer {i}" for i in range(1, 41)],
        "city": [CITY_VARIANTS.get(i, CITIES[i % len(CITIES)]) for i in range(40)],
        "segment": rng.choice(["Retail", "Corporate", "SME"], 40),
    })
    products = pd.DataFrame({
        "product_id": [f"P{i:03d}" for i in range(1, 16)],
        "product_name": [f"Product {i}" for i in range(1, 16)],
        "category": rng.choice(["Electronics", "Office", "Home"], 15),
        "unit_price": rng.integers(50, 2000, 15).astype(float),
    })
    n = 240
    sales = pd.DataFrame({
        "order_id": np.arange(1001, 1001 + n),
        "order_date": pd.date_range("2026-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
        "customer_id": rng.choice(customers["customer_id"], n),
        "product_id": rng.choice(products["product_id"], n),
        "quantity": rng.integers(1, 10, n),
    })
    sales.loc[[5, 60], "customer_id"] = "C999"                  # not in the customer list
    sales.loc[100, "product_id"] = "P099"                        # not in the product list
    sales.loc[[20, 21, 22], "quantity"] = [0, -2, 99]            # impossible or suspicious
    price = sales["product_id"].map(products.set_index("product_id")["unit_price"])
    sales["revenue"] = (sales["quantity"] * price).round(2)
    sales.loc[[30, 31, 32], "revenue"] = np.nan                  # blank revenue
    sales = pd.concat([sales, sales.iloc[[40, 41]]], ignore_index=True)   # two repeated rows
    return {"customers": customers, "products": products, "sales": sales}
