"""Clean raw Zippto orders. Reads data/raw, writes data/processed. Raw files are never modified."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT, REPORTS = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "reports"
LAUNCH = pd.Timestamp("2026-09-28 00:00:00")  # IST

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}


def normalise(raw: pd.DataFrame) -> pd.DataFrame:
    """Fix types, city names and timezones. Removes no rows."""
    df = raw.copy()
    df["city"] = df["city"].str.strip().str.lower().map(CITY_MAP)
    assert df["city"].notna().all(), "Unmapped city spelling found"

    assert set(df["source_system"]) == {"app", "legacy_pos"}, "Unknown source system"
    is_utc = df["created_at"].str.endswith("Z")
    assert (is_utc == (df["source_system"] == "legacy_pos")).all(), "Timestamp format rule broken"
    text = df["created_at"].str.replace("Z", "", regex=False).str.replace("T", " ", regex=False)
    ts = pd.to_datetime(text, format="%Y-%m-%d %H:%M:%S")
    df["created_at_ist"] = ts.where(~is_utc, ts + pd.Timedelta(hours=5, minutes=30))

    for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
        df[col] = pd.to_numeric(df[col])
    assert df["is_test"].isin(["True", "False"]).all()
    df["is_test"] = df["is_test"] == "True"
    return df


def deduplicate(df: pd.DataFrame) -> pd.DataFrame:
    """Keep one row per order_id, after proving the copies agree."""
    compare = df.drop(columns=["created_at", "source_system"]).drop_duplicates()
    assert compare["order_id"].is_unique, "Rows sharing an order_id disagree"
    return df.sort_values(["order_id", "source_system"]).drop_duplicates("order_id")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    raw = pd.read_csv(RAW / "orders.csv", dtype=str)
    log = []

    def record(step, before, after):
        log.append({"step": step, "rows_before": before, "rows_removed": before - after, "rows_after": after})

    df = normalise(raw)
    record("Standardise city, time and types", len(raw), len(df))

    unique = deduplicate(df)
    record("Remove duplicate rows", len(df), len(unique))

    real = unique[~unique["is_test"]]
    record("Remove test orders", len(unique), len(real))

    refunds = real[real["status"] == "REFUNDED"].copy()
    orders = real[real["status"] != "REFUNDED"].copy()
    record("Move refunds to their own table", len(real), len(orders))

    refunds["refund_amount"] = -refunds["gmv"]
    refunds["original_order_id"] = refunds["order_id"].str.replace("-R$", "", regex=True)
    delivered_ids = orders.loc[orders["status"] == "DELIVERED", "order_id"]
    assert refunds["original_order_id"].isin(delivered_ids).all(), "Refund without delivered order"

    per_order = refunds.groupby("original_order_id")["refund_amount"].sum()
    orders["refund_amount"] = orders["order_id"].map(per_order).fillna(0.0)
    assert (orders["refund_amount"] <= orders["gmv"] + 0.01).all(), "Refund larger than order"

    orders["hour_ist"] = orders["created_at_ist"].dt.hour
    orders["order_date_ist"] = orders["created_at_ist"].dt.strftime("%Y-%m-%d")
    orders["is_night"] = orders["hour_ist"] < 4
    orders["since_launch"] = orders["created_at_ist"] >= LAUNCH

    orders.drop(columns=["created_at", "is_test"]).to_parquet(OUT / "orders_clean.parquet", index=False)
    refunds[["order_id", "original_order_id", "created_at_ist", "refund_amount"]].to_parquet(
        OUT / "refunds_clean.parquet", index=False)

    audit = pd.DataFrame(log)
    audit.to_csv(REPORTS / "data_quality_audit.csv", index=False)
    print(audit.to_string(index=False))
    print("\nStatus counts after cleaning:")
    print(orders["status"].value_counts().to_string())


if __name__ == "__main__":
    main()
