"""Reconciliation checks. Run src/metrics.py first."""
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def econ():
    return pd.read_parquet(ROOT / "data" / "processed" / "order_economics.parquet")


def test_components_reconcile(econ):
    rebuilt = econ["net_revenue"] - econ["rider_cost"] - econ["packaging_cost"] - econ["store_cost"]
    assert econ["cm"].sum() == pytest.approx(rebuilt.sum())


def test_all_store_cost_allocated(econ):
    stores = pd.read_csv(ROOT / "data" / "raw" / "stores.csv")
    nights = econ.loc[econ["is_night"], "order_date_ist"].nunique()
    assert nights == 56
    assert econ["store_cost"].sum() == pytest.approx(stores["night_enabled"].sum() * nights * 2300)


def test_day_orders_carry_no_store_cost(econ):
    assert (econ.loc[~econ["is_night"], "store_cost"] == 0).all()
