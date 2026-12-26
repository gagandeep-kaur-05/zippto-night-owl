"""Small, anonymised order file for the public dashboard. Run after metrics.py."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
df = pd.read_parquet(ROOT / "data" / "processed" / "order_economics.parquet")
exp = pd.read_csv(ROOT / "data" / "raw" / "experiment_assignment.csv")
df["group"] = df["customer_id"].map(exp.set_index("customer_id")["experiment_group"])
df["customer"] = pd.factorize(df["customer_id"])[0]
df["week"] = (pd.to_datetime(df["order_date_ist"]) - pd.Timestamp("2026-08-03")).dt.days // 7 + 1
df["on_time"] = df["delivered_minutes"] <= df["promised_minutes"]
df["period"] = df["is_night"].map({True: "Night", False: "Day"})
cols = ["city", "store_id", "customer", "group", "week", "hour_ist", "hour_band", "period", "since_launch",
        "gmv", "discount", "refund_amount", "delivery_fee", "net_revenue", "rider_cost",
        "packaging_cost", "store_cost", "cm", "on_time", "delivered_minutes"]
out = ROOT / "dashboard" / "data" / "orders.parquet"
out.parent.mkdir(parents=True, exist_ok=True)
df[cols].to_parquet(out, index=False, compression="zstd")
print(f"{len(df):,} rows, {out.stat().st_size / 1e6:.1f} MB")
