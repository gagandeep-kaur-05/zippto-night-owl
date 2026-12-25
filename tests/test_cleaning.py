"""Checks on the cleaned tables. Run src/data_cleaning.py first."""
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def orders():
    return pd.read_parquet(ROOT / "data" / "processed" / "orders_clean.parquet")


@pytest.fixture(scope="module")
def refunds():
    return pd.read_parquet(ROOT / "data" / "processed" / "refunds_clean.parquet")


def test_order_ids_unique(orders, refunds):
    assert orders["order_id"].is_unique
    assert refunds["order_id"].is_unique


def test_no_test_customer(orders):
    assert not (orders["customer_id"] == "C_TEST_QA").any()


def test_only_four_cities(orders):
    assert set(orders["city"]) == {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}


def test_references_exist(orders):
    for table, key in [("customers", "customer_id"), ("stores", "store_id"), ("riders", "rider_id")]:
        dim = pd.read_csv(ROOT / "data" / "raw" / f"{table}.csv")
        assert orders[key].isin(dim[key]).all(), key


def test_night_flag(orders):
    assert (orders["is_night"] == (orders["created_at_ist"].dt.hour < 4)).all()


def test_no_night_orders_before_launch(orders):
    assert not (orders["is_night"] & ~orders["since_launch"]).any()


def test_night_orders_only_at_night_stores(orders):
    stores = pd.read_csv(ROOT / "data" / "raw" / "stores.csv")
    enabled = stores.loc[stores["night_enabled"], "store_id"]
    assert orders.loc[orders["is_night"], "store_id"].isin(enabled).all()


def test_refunds_reconcile(orders, refunds):
    assert orders["refund_amount"].sum() == pytest.approx(refunds["refund_amount"].sum())
