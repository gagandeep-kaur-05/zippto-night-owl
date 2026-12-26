from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).parent
REPORTS = HERE.parent / "reports"
st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
COLORS = {"Day": "#F5B841", "Night": "#8B7CF6"}
px.defaults.color_discrete_map = COLORS
px.defaults.color_discrete_sequence = ["#8B7CF6", "#F5B841"]
st.markdown("""<style>
.hero{padding:26px 30px;border-radius:18px;margin-bottom:18px;
background:linear-gradient(120deg,#2B2362,#151C33 70%);border:1px solid #3A3278}
.hero h1{margin:0;padding:0;font-size:2.2rem;color:#fff}
.hero p{margin:6px 0 0;color:#C7C9E8}
[data-testid="stMetric"]{background:#151C33;border-radius:14px}
[data-testid="stMetricValue"]{font-size:1.7rem}
</style>""", unsafe_allow_html=True)


@st.cache_data
def load():
    return pd.read_parquet(HERE / "data" / "orders.parquet")


def report(name):
    return pd.read_csv(REPORTS / f"{name}.csv")


def chart(fig):
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      margin=dict(l=10, r=10, t=50, b=10), legend_title_text="", title_font_size=17)
    st.plotly_chart(fig, width="stretch")


def kpi(column, *args, **kwargs):
    column.metric(*args, border=True, **kwargs)


def by(frame, keys):
    g = frame.groupby(keys).agg(orders=("cm", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                                cm=("cm", "sum"), cm_per_order=("cm", "mean"),
                                on_time=("on_time", "mean"), minutes=("delivered_minutes", "mean"))
    g["on_time"] *= 100
    return g.round(2).reset_index()


data = load()
st.sidebar.header("Filters")
cities = st.sidebar.multiselect("City", sorted(data.city.unique()), sorted(data.city.unique()))
bands = st.sidebar.multiselect("Hour band (IST)", sorted(data.hour_band.unique()), sorted(data.hour_band.unique()))
weeks = st.sidebar.slider("Week (launch = week 9)", 1, int(data.week.max()), (1, int(data.week.max())))
group = st.sidebar.selectbox("Experiment group", ["All", "control", "free_delivery"])

df = data[data.city.isin(cities) & data.hour_band.isin(bands) & data.week.between(*weeks)]
if group != "All":
    df = df[df.group == group]

st.markdown("""<div class="hero"><h1>🌙 Zippto Night Owl</h1>
<p>Are late-night orders making or losing money? Delivered orders, cleaned data, IST.</p></div>""",
            unsafe_allow_html=True)
if df.empty:
    st.warning("No orders match these filters.")
    st.stop()

post = df[df.since_launch]
night_counts = post[post.period == "Night"].groupby("customer").size()
repeat = f"{100 * (night_counts >= 2).mean():.1f}%" if len(night_counts) else "n/a"
k = st.columns(4)
kpi(k[0], "Delivered orders", f"{len(df):,}")
kpi(k[1], "GMV", f"₹{df.gmv.sum() / 1e7:,.2f} Cr", help="Gross order value before discounts and refunds")
kpi(k[2], "AOV", f"₹{df.gmv.mean():,.0f}", help="GMV / delivered orders")
kpi(k[3], "On-time delivery", f"{100 * df.on_time.mean():.1f}%", help="Delivered within promised minutes")
k = st.columns(4)
kpi(k[0], "Contribution margin", f"₹{df.cm.sum() / 1e5:,.1f} L",
            help="22% of (GMV - discount) + delivery fee - rider - packaging - night store cost")
kpi(k[1], "CM per order", f"₹{df.cm.mean():,.2f}")
kpi(k[2], "Night repeat rate", repeat, help="Night customers since launch with 2+ night orders, within filters")
kpi(k[3], "Net GMV", f"₹{(df.gmv.sum() - df.refund_amount.sum()) / 1e7:,.2f} Cr", help="GMV less refunds")

tabs = st.tabs(["Overview", "Night vs Day", "Unit Economics", "Cities", "Repeat", "Delivery",
                "Experiment", "Data Quality"])
with tabs[0]:
    cards = st.columns(2)
    for card, name, box in zip(cards, ["Night", "Day"], [cards[0].error, cards[1].success]):
        part = post[post.period == name]
        if len(part):
            value = part.cm.mean()
            box = card.success if value >= 0 else card.error
            box(f"**{name} orders since launch:** ₹{value:,.2f} contribution margin per order")
    w = by(df, ["week", "period"])
    chart(px.line(w, x="week", y="orders", color="period", title="Orders by week"))
    chart(px.line(w, x="week", y="cm", color="period", title="Contribution margin by week (₹)"))
with tabs[1]:
    st.caption("Since launch only, so both periods cover the same weeks.")
    if len(post):
        st.dataframe(by(post, ["period"]), hide_index=True, width="stretch")
        h = by(post, ["hour_ist"])
        chart(px.bar(h, x="hour_ist", y="orders", title="Orders by hour"))
        chart(px.bar(h, x="hour_ist", y="cm_per_order", title="CM per order by hour (₹)"))
with tabs[2]:
    period = st.radio("Orders", ["Night", "Day"], horizontal=True)
    p = post[post.period == period]
    if len(p):
        steps = {"GMV less discount": p.gmv.sum() - p.discount.sum()}
        steps["Less cost of goods"] = p.net_revenue.sum() - p.delivery_fee.sum() - steps["GMV less discount"]
        steps.update({"Delivery fees": p.delivery_fee.sum(), "Rider": -p.rider_cost.sum(),
                      "Packaging": -p.packaging_cost.sum(), "Night stores": -p.store_cost.sum()})
        chart(go.Figure(go.Waterfall(x=list(steps) + ["Contribution margin"], y=list(steps.values()) + [0],
                                     measure=["absolute"] + ["relative"] * 5 + ["total"])))
        st.dataframe(by(p, ["hour_band"]), hide_index=True, width="stretch")
with tabs[3]:
    if len(post):
        c = by(post, ["city", "period"])
        chart(px.bar(c, x="city", y="cm_per_order", color="period", barmode="group", title="CM per order (₹)"))
        st.dataframe(c, hide_index=True, width="stretch")
        pick = st.selectbox("Drill down to stores", sorted(post.city.unique()))
        st.dataframe(by(post[post.city == pick], ["store_id", "period"]), hide_index=True, width="stretch")
with tabs[4]:
    if len(night_counts):
        dist = night_counts.clip(upper=10).value_counts().sort_index().reset_index()
        dist.columns = ["night orders per customer (10 = 10+)", "customers"]
        chart(px.bar(dist, x=dist.columns[0], y="customers"))
        st.caption("Repeat behaviour is descriptive. It does not prove night delivery causes loyalty.")
    else:
        st.write("No night orders in this selection.")
with tabs[5]:
    d = by(df, ["week", "period"])
    chart(px.line(d, x="week", y="on_time", color="period", title="On-time %"))
    chart(px.line(d, x="week", y="minutes", color="period", title="Average delivery minutes"))
with tabs[6]:
    st.caption("Fixed to the full randomised population (all assigned users), so sidebar filters do not apply.")
    r = report("experiment_results")
    st.dataframe(r.round(4), hide_index=True, width="stretch")
    wk = report("experiment_weekly")
    chart(go.Figure(go.Scatter(x=wk.week, y=wk["diff"], error_y=dict(
        type="data", array=wk.ci_high - wk["diff"], arrayminus=wk["diff"] - wk.ci_low)),
        layout=dict(title="Extra night orders per user from free delivery (95% CI)", xaxis_title="Launch week")))
    st.subheader("Balance checks")
    st.dataframe(report("experiment_balance").round(4), hide_index=True, width="stretch")
    st.subheader("City night margin if everyone had one policy (8 weeks, ₹)")
    st.dataframe(report("policy_scenarios"), hide_index=True, width="stretch")
with tabs[7]:
    st.dataframe(report("data_quality_audit"), hide_index=True, width="stretch")
    st.caption("Raw files are never modified. City spellings are mapped and UTC rows shifted to IST.")
