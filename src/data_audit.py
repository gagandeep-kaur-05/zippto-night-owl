"""Initial data-quality audit. Reads raw orders, writes a summary table. Changes no data."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    o = pd.read_csv(ROOT / "data" / "raw" / "orders.csv", dtype=str)
    exact = int(o.duplicated().sum())
    by_id = int(o["order_id"].duplicated().sum())
    city_ok = o["city"].isin(["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"])

    rows = [
        ("Exact duplicate rows", exact, "Full-row match", "Remove"),
        ("Format-variant duplicates", by_id - exact, "Extra order_id rows beyond exact copies",
         "Normalise time and city, then keep one per order_id"),
        ("UTC timestamps (raw rows)", int(o["created_at"].str.endswith("Z").sum()),
         "created_at ends in Z", "Add 5:30 to get IST"),
        ("Non-standard city spelling", int((~city_ok).sum()), "Not one of 4 standard names", "Map explicitly"),
        ("Test rows", int((o["is_test"] == "True").sum()), "is_test is True", "Exclude"),
        ("Refund rows", int((o["status"] == "REFUNDED").sum()), "Negative rows, status REFUNDED",
         "Deduplicate, link to original order"),
        ("Cancelled rows", int((o["status"] == "CANCELLED").sum()), "status CANCELLED",
         "Exclude from delivered metrics"),
    ]
    audit = pd.DataFrame(rows, columns=["issue", "raw_rows", "detection", "proposed_action"])
    out = ROOT / "reports" / "data_quality_audit_initial.csv"
    audit.to_csv(out, index=False)
    print(audit[["issue", "raw_rows"]].to_string(index=False))
    print(f"\nRaw rows: {len(o):,} | unique order_id: {o['order_id'].nunique():,}")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
