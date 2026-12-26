"""Bonus: do customers who order at night also order more in the day? Plus Bengaluru refund check."""
from pathlib import Path
import pandas as pd
from analysis import build_users

ROOT = Path(__file__).resolve().parents[1]
u = build_users()
u["night_user"] = u["night_orders"] > 0
# Pre-launch day orders cover 8 weeks, as do post-launch ones
t = u.groupby("night_user")[["pre_orders", "day_orders"]].mean()
t["change"] = t["day_orders"] - t["pre_orders"]
t["customers"] = u.groupby("night_user").size()
t.round(3).reset_index().to_csv(ROOT / "reports" / "bonus_night_vs_day.csv", index=False)
print(t.round(3).to_string())

econ = pd.read_parquet(ROOT / "data" / "processed" / "order_economics.parquet")
n = econ[econ["since_launch"] & econ["is_night"] & (econ["city"] == "Bengaluru")]
ctrl = n[n["customer_id"].isin(u.loc[u["experiment_group"] == "control", "customer_id"])]
in_city = u["city"] == "Bengaluru"
scale = in_city.sum() / (in_city & (u["experiment_group"] == "control")).sum()
print("Bengaluru refunds deducted, all pay fee:", round(ctrl["refund_amount"].sum() * scale))
