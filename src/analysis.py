"""Free-delivery experiment. Unit of analysis is the assigned user, including users with zero orders."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parents[1]
RAW, PROCESSED, REPORTS = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "reports"
LAUNCH = pd.Timestamp("2026-09-28")
FREE, CTRL = "free_delivery", "control"


def build_users() -> pd.DataFrame:
    econ = pd.read_parquet(PROCESSED / "order_economics.parquet")
    # Store cost is fixed whichever group a user is in, so user margin is measured before it
    econ["margin"] = econ["cm"] + econ["store_cost"]
    econ["margin_after_refunds"] = econ["margin"] - econ["refund_amount"]
    post, pre = econ[econ["since_launch"]], econ[~econ["since_launch"]]
    night, day = post[post["is_night"]], post[~post["is_night"]]

    users = pd.read_csv(RAW / "experiment_assignment.csv").merge(
        pd.read_csv(RAW / "customers.csv", parse_dates=["signup_date"]), on="customer_id")
    assert users["customer_id"].is_unique

    def per_user(frame, column=None):
        g = frame.groupby("customer_id")
        s = g.size() if column is None else g[column].sum()
        return users["customer_id"].map(s).fillna(0.0)

    users["pre_orders"] = per_user(pre)
    users["pre_gmv"] = per_user(pre, "gmv")
    users["tenure_days"] = (LAUNCH - users["signup_date"]).dt.days
    users["night_orders"] = per_user(night)
    users["converted_night"] = (users["night_orders"] > 0).astype(float)
    users["day_orders"] = per_user(day)
    users["total_orders"] = per_user(post)
    users["night_margin"] = per_user(night, "margin")
    users["total_margin"] = per_user(post, "margin")
    users["total_margin_after_refunds"] = per_user(post, "margin_after_refunds")
    return users


def compare(users, metric, n_boot=5000, seed=42):
    """Difference in means (free minus control) with Welch test, Mann-Whitney and bootstrap CI."""
    a = users.loc[users["experiment_group"] == FREE, metric].to_numpy()
    b = users.loc[users["experiment_group"] == CTRL, metric].to_numpy()
    welch = stats.ttest_ind(a, b, equal_var=False)
    ci = welch.confidence_interval()
    rng = np.random.default_rng(seed)
    boot = [rng.choice(a, a.size).mean() - rng.choice(b, b.size).mean() for _ in range(n_boot)]
    low, high = np.percentile(boot, [2.5, 97.5])
    return {"metric": metric, "control": b.mean(), "free": a.mean(), "diff": a.mean() - b.mean(),
            "lift_pct": 100 * (a.mean() / b.mean() - 1), "ci_low": ci.low, "ci_high": ci.high,
            "boot_low": low, "boot_high": high, "p_welch": welch.pvalue,
            "p_mannwhitney": stats.mannwhitneyu(a, b).pvalue}


def balance(users):
    rows = []
    for m in ["pre_orders", "pre_gmv", "tenure_days"]:
        a = users.loc[users["experiment_group"] == FREE, m]
        b = users.loc[users["experiment_group"] == CTRL, m]
        smd = (a.mean() - b.mean()) / np.sqrt((a.var() + b.var()) / 2)
        rows.append({"check": m, "control": b.mean(), "free": a.mean(), "smd": smd,
                     "p_value": stats.ttest_ind(a, b, equal_var=False).pvalue})
    p_city = stats.chi2_contingency(pd.crosstab(users["city"], users["experiment_group"])).pvalue
    rows.append({"check": "city mix (chi-square)", "p_value": p_city})
    sizes = users["experiment_group"].value_counts()
    rows.append({"check": "50/50 split (chi-square)", "control": sizes[CTRL], "free": sizes[FREE],
                 "p_value": stats.chisquare(sizes.to_numpy()).pvalue})
    return pd.DataFrame(rows)


def weekly(users):
    econ = pd.read_parquet(PROCESSED / "order_economics.parquet")
    night = econ[econ["since_launch"] & econ["is_night"]].copy()
    night["week"] = (pd.to_datetime(night["order_date_ist"]) - LAUNCH).dt.days // 7 + 1
    counts = night.groupby(["customer_id", "week"]).size().unstack(fill_value=0)
    counts = counts.reindex(users["customer_id"], fill_value=0)
    group = users["experiment_group"].to_numpy()
    rows = []
    for week in counts.columns:
        v = counts[week].to_numpy()
        a, b = v[group == FREE], v[group == CTRL]
        ci = stats.ttest_ind(a, b, equal_var=False).confidence_interval()
        rows.append({"week": week, "control": b.mean(), "free": a.mean(), "lift_pct": 100 * (a.mean() / b.mean() - 1),
                     "diff": a.mean() - b.mean(), "ci_low": ci.low, "ci_high": ci.high})
    # Novelty test: per user, orders in weeks 7-8 minus weeks 1-2
    change = (counts[[7, 8]].sum(axis=1) - counts[[1, 2]].sum(axis=1)).to_numpy()
    p = stats.ttest_ind(change[group == FREE], change[group == CTRL], equal_var=False).pvalue
    return pd.DataFrame(rows), p


def adjusted(users):
    """Regression-adjusted treatment effect, controlling for pre-launch behaviour, tenure and city."""
    rows = []
    for m in ["night_orders", "night_margin", "total_margin"]:
        fit = smf.ols(f"{m} ~ C(experiment_group) + pre_orders + pre_gmv + tenure_days + C(city)",
                      data=users).fit(cov_type="HC3")
        term = "C(experiment_group)[T.free_delivery]"
        low, high = fit.conf_int().loc[term]
        rows.append({"metric": m, "adjusted_diff": fit.params[term], "ci_low": low, "ci_high": high,
                     "p_value": fit.pvalues[term]})
    return pd.DataFrame(rows)


def policy_scenarios(users):
    """Night CM by city if every user behaved like one experiment group (8 weeks, launch period)."""
    econ = pd.read_parquet(PROCESSED / "order_economics.parquet")
    night = econ[econ["since_launch"] & econ["is_night"]]
    group = night["customer_id"].map(users.set_index("customer_id")["experiment_group"])
    stores = pd.read_csv(RAW / "stores.csv")
    cost = stores[stores["night_enabled"]].groupby("city").size() * night["order_date_ist"].nunique() * 2300
    all_users = users.groupby("city").size()
    rows = []
    for arm in [CTRL, FREE]:
        arm_users = users[users["experiment_group"] == arm].groupby("city").size()
        scale = all_users / arm_users
        sub = night[group == arm]
        for label, part, weeks in [("all 8 weeks", sub, 8),
                                   ("last 4 weeks, per 8 weeks", sub[sub["order_date_ist"] >= "2026-10-26"], 4)]:
            margin = (part["cm"] + part["store_cost"]).groupby(part["city"]).sum() * scale * (8 / weeks)
            for city in cost.index:
                rows.append({"policy": arm, "basis": label, "city": city,
                             "night_cm": margin[city] - cost[city]})
    out = pd.DataFrame(rows).pivot_table(index=["policy", "basis"], columns="city", values="night_cm")
    out["total"] = out.sum(axis=1)
    return out.round(0).reset_index()


def main():
    users = build_users()
    users.to_parquet(PROCESSED / "experiment_users.parquet", index=False)
    bal = balance(users)
    metrics = ["converted_night", "night_orders", "day_orders", "total_orders",
               "night_margin", "total_margin", "total_margin_after_refunds"]
    results = pd.DataFrame([compare(users, m) for m in metrics])

    econ = pd.read_parquet(PROCESSED / "order_economics.parquet")
    night = econ[econ["since_launch"] & econ["is_night"]].merge(
        users[["customer_id", "experiment_group"]], on="customer_id")
    night["pre_store"] = night["cm"] + night["store_cost"]
    orders = night.groupby("experiment_group")[["gmv", "discount", "delivery_fee", "pre_store"]].mean()

    week, p_novelty = weekly(users)
    for name, table in [("experiment_balance", bal), ("experiment_results", results),
                        ("experiment_weekly", week), ("experiment_night_orders", orders.reset_index()),
                        ("experiment_adjusted", adjusted(users)), ("policy_scenarios", policy_scenarios(users))]:
        table.to_csv(REPORTS / f"{name}.csv", index=False)
        print(f"\n{name}\n{table.round(4).to_string(index=False)}")
    print(f"\nNovelty test p-value: {p_novelty:.4g}")


if __name__ == "__main__":
    main()
