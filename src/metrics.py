"""Contribution margin per delivered order, plus summaries by hour band and city."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, PROCESSED, REPORTS = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "reports"
COSTS = json.loads((RAW / "cost_sheet.json").read_text())
STORE_COST = COSTS["night_store_cost_per_store_per_night_inr"]


def hour_band(hour: int) -> str:
    if hour < 4:
        return "00-04 night"
    if hour < 6:
        return "04-06"
    if hour < 12:
        return "06-12"
    if hour < 17:
        return "12-17"
    if hour < 22:
        return "17-22"
    return "22-24"


def order_economics(orders: pd.DataFrame) -> pd.DataFrame:
    """One row per delivered order, all 16 weeks. Night store cost is shared within each store-night."""
    df = orders[orders["status"] == "DELIVERED"].copy()
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    df["hour_band"] = df["hour_ist"].map(hour_band)
    df["net_revenue"] = COSTS["gross_margin_on_goods"] * (df["gmv"] - df["discount"]) + df["delivery_fee"]
    df["rider_cost"] = df["hour_ist"].map(rider)
    df["packaging_cost"] = COSTS["packaging_cost_per_order"]
    night = df["is_night"]
    night_count = df[night].groupby(["store_id", "order_date_ist"])["order_id"].transform("count")
    df["store_cost"] = 0.0
    df.loc[night, "store_cost"] = STORE_COST / night_count
    df["cm"] = df["net_revenue"] - df["rider_cost"] - df["packaging_cost"] - df["store_cost"]
    return df


def summarise(df: pd.DataFrame, by: list) -> pd.DataFrame:
    cols = ["gmv", "discount", "net_revenue", "rider_cost", "packaging_cost", "store_cost", "cm"]
    out = df.groupby(by)[cols].sum()
    out.insert(0, "orders", df.groupby(by).size())
    out["cm_per_order"] = out["cm"] / out["orders"]
    return out.round(2).reset_index()


def night_breakeven(df: pd.DataFrame) -> pd.DataFrame:
    """Orders per store-night needed to cover the store cost, at current order economics."""
    night = df[df["is_night"]].copy()
    night["pre_store"] = night["cm"] + night["store_cost"]
    stores = pd.read_csv(RAW / "stores.csv")
    nights = night["order_date_ist"].nunique()
    store_nights = stores[stores["night_enabled"]].groupby("city").size() * nights
    g = night.groupby("city").agg(orders=("order_id", "size"), pre_store_per_order=("pre_store", "mean"))
    g["actual_orders_per_store_night"] = g["orders"] / store_nights
    g["breakeven_orders_per_store_night"] = STORE_COST / g["pre_store_per_order"].where(g["pre_store_per_order"] > 0)
    return g.round(2).reset_index()


def main() -> None:
    orders = pd.read_parquet(PROCESSED / "orders_clean.parquet")
    df = order_economics(orders)
    df.to_parquet(PROCESSED / "order_economics.parquet", index=False)
    launch = df[df["since_launch"]].copy()
    launch["period"] = launch["is_night"].map({True: "night", False: "day"})
    tables = {
        "margin_night_vs_day": summarise(launch, ["period"]),
        "margin_by_hour_band": summarise(launch, ["hour_band"]),
        "margin_by_city": summarise(launch, ["city", "period"]),
        "night_breakeven": night_breakeven(launch),
    }
    for name, table in tables.items():
        table.to_csv(REPORTS / f"{name}.csv", index=False)
        print(f"\n{name}\n{table.to_string(index=False)}")


if __name__ == "__main__":
    main()
