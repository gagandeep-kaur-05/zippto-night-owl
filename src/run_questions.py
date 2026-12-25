"""Run the 12 business questions and save answers with their SQL."""
import json
import re
from pathlib import Path
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, PROCESSED = ROOT / "data" / "raw", ROOT / "data" / "processed"


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.register("orders", pd.read_parquet(PROCESSED / "orders_clean.parquet"))
    con.register("refunds", pd.read_parquet(PROCESSED / "refunds_clean.parquet"))
    con.register("raw_orders", pd.read_csv(RAW / "orders.csv", dtype=str))
    con.register("stores", pd.read_csv(RAW / "stores.csv"))
    con.register("experiment", pd.read_csv(RAW / "experiment_assignment.csv"))
    con.register("rider_cost", pd.read_csv(RAW / "cost_rider_by_hour.csv"))
    costs = json.loads((RAW / "cost_sheet.json").read_text())
    costs.pop("notes")
    con.register("costs", pd.DataFrame([costs]))
    return con


def main() -> None:
    con = connect()
    text = (ROOT / "sql" / "02_business_questions.sql").read_text(encoding="utf-8")
    answers = []
    for block in re.split(r"^-- name: ", text, flags=re.M)[1:]:
        title, sql = block.split("\n", 1)
        sql = sql.strip()
        if title == "setup":
            con.execute(sql)
            continue
        number, metric = title.split(" | ")
        result = con.execute(sql).df()
        print(f"\n{number}. {metric}\n{result.to_string(index=False)}")
        answers.append({"question": number, "metric": metric,
                        "answer": result.to_json(orient="records"), "sql": sql})
    pd.DataFrame(answers).to_csv(ROOT / "reports" / "business_answers.csv", index=False)


if __name__ == "__main__":
    main()
