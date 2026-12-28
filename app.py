"""
FlowMetrics v2 dashboard.

Interactive view over the v1 analysis outputs plus the v2 staffing forecast.
Synthetic data — portfolio project.

Run:
    python src/run_analysis.py        # v1 outputs
    python src/staffing_forecast.py   # v2 forecast + Power BI extracts
    streamlit run app.py
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "data" / "processed"

st.set_page_config(page_title="FlowMetrics", layout="wide")


@st.cache_data
def load(name: str) -> pd.DataFrame:
    path = PROCESSED / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


extract = load("tableau_extract.csv")
site_kpis = load("02_sla_by_site.csv")
hour_kpis = load("03_sla_by_hour.csv")
daily = load("06_daily_trend.csv")
forecast = load("07_staffing_forecast.csv")

st.title("FlowMetrics — fulfillment SLA operations")
st.caption("Synthetic data — portfolio project modeled on central-flow operations.")

if extract.empty:
    st.error("No processed data found. Run `python src/run_analysis.py` first.")
    st.stop()

# --- Filters -------------------------------------------------------------
with st.sidebar:
    st.header("Filters")
    sites = sorted(extract["city"].unique())
    selected_sites = st.multiselect("Sites", sites, default=sites)
    tiers = sorted(extract["service_tier"].unique())
    selected_tiers = st.multiselect("Service tier", tiers, default=tiers)
    shifts = sorted(extract["shift"].unique())
    selected_shifts = st.multiselect("Shift", shifts, default=shifts)

view = extract[
    extract["city"].isin(selected_sites)
    & extract["service_tier"].isin(selected_tiers)
    & extract["shift"].isin(selected_shifts)
]

# --- KPI cards -----------------------------------------------------------
orders = int(view["orders"].sum())
breaches = int(view["breaches"].sum())
breach_rate = 100 * breaches / orders if orders else 0.0
priority = view[view["service_tier"] == "Priority"]
priority_rate = (
    100 * priority["breaches"].sum() / priority["orders"].sum()
    if priority["orders"].sum()
    else 0.0
)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Orders", f"{orders/1000:.0f}K")
col2.metric("SLA breaches", f"{breaches:,}")
col3.metric("Breach rate", f"{breach_rate:.1f}%")
col4.metric("Priority breach rate", f"{priority_rate:.1f}%")

# --- Charts --------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Breach rate by site")
    if not site_kpis.empty:
        chart = site_kpis[site_kpis["city"].isin(selected_sites)].sort_values(
            "breach_rate_pct", ascending=True
        )
        st.plotly_chart(
            px.bar(
                chart,
                x="breach_rate_pct",
                y="city",
                orientation="h",
                labels={"breach_rate_pct": "Breach rate %", "city": ""},
            ),
            use_container_width=True,
        )

with right:
    st.subheader("Breach rate by order hour")
    if not hour_kpis.empty:
        chart = hour_kpis[hour_kpis["service_tier"].isin(selected_tiers)]
        st.plotly_chart(
            px.line(
                chart,
                x="order_hour",
                y="breach_rate_pct",
                color="service_tier",
                markers=True,
                labels={"order_hour": "Order hour", "breach_rate_pct": "Breach rate %"},
            ),
            use_container_width=True,
        )

st.subheader("Daily breach trend")
if not daily.empty:
    trend = (
        daily[daily["city"].isin(selected_sites)]
        .groupby("order_date", as_index=False)
        .agg(orders=("orders", "sum"))
    )
    breach_trend = (
        view.groupby("order_date", as_index=False)
        .agg(orders=("orders", "sum"), breaches=("breaches", "sum"))
    )
    breach_trend["breach_rate_pct"] = (
        100 * breach_trend["breaches"] / breach_trend["orders"]
    ).round(2)
    st.plotly_chart(
        px.line(
            breach_trend,
            x="order_date",
            y="breach_rate_pct",
            markers=True,
            labels={"order_date": "", "breach_rate_pct": "Breach rate %"},
        ),
        use_container_width=True,
    )

    anomalies = daily[daily["is_anomaly"] == True]  # noqa: E712 - CSV booleans
    if not anomalies.empty:
        st.subheader("Anomaly days")
        st.dataframe(
            anomalies[
                ["order_date", "site_id", "city", "orders", "breach_rate_pct",
                 "median_cycle_hours", "breach_z", "cycle_time_z"]
            ],
            use_container_width=True,
            hide_index=True,
        )

# --- Staffing forecast ---------------------------------------------------
st.subheader("Next-shift staffing recommendations (v2)")
if forecast.empty:
    st.info("Run `python src/staffing_forecast.py` to generate the forecast.")
else:
    forecast_view = forecast[forecast["city"].isin(selected_sites)]
    risk = forecast_view[forecast_view["risk_flag"] == "Understaffed risk"]
    st.metric("Understaffed-risk shifts (next 7 days)", len(risk))
    st.dataframe(forecast_view, use_container_width=True, hide_index=True)
