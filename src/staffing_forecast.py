"""
FlowMetrics v2 — next-shift staffing forecast and Power BI-ready extracts.

Reads the v1 processed extract (site x date x hour x tier) plus the raw
staffing plan, then for each site/shift forecasts the next 7 days of volume
(same-weekday trailing mean) and converts it into a headcount recommendation
using that site/shift's historical median units-per-head.

Outputs (data/processed/):
  07_staffing_forecast.csv  one row per site x shift x forecast date
  powerbi_fact_orders.csv   fact table at site x date x shift x tier grain
  powerbi_dim_site.csv      site dimension
  powerbi_dim_date.csv      date dimension

Usage:
    python src/staffing_forecast.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

FORECAST_DAYS = 7
# Flag a shift when the recommendation exceeds the historical planned
# headcount by more than this fraction.
RISK_GAP_PCT = 0.10


def load_daily_volume(extract: pd.DataFrame) -> pd.DataFrame:
    """Collapse the hourly extract to site x date x shift volume."""
    daily = (
        extract.groupby(["site_id", "city", "state", "order_date", "shift"], as_index=False)
        .agg(orders=("orders", "sum"), units=("units", "sum"), breaches=("breaches", "sum"))
    )
    daily["order_date"] = pd.to_datetime(daily["order_date"])
    daily["breach_rate_pct"] = (100 * daily["breaches"] / daily["orders"]).round(2)
    return daily


def historical_productivity(daily: pd.DataFrame, staffing: pd.DataFrame) -> pd.DataFrame:
    """Median units per actual head, and mean planned headcount, per site/shift."""
    staffing = staffing.copy()
    staffing["date"] = pd.to_datetime(staffing["date"])
    merged = daily.merge(
        staffing,
        left_on=["site_id", "order_date", "shift"],
        right_on=["site_id", "date", "shift"],
        how="inner",
    )
    merged["units_per_head"] = merged["units"] / merged["actual_headcount"]
    return (
        merged.groupby(["site_id", "shift"], as_index=False)
        .agg(
            median_units_per_head=("units_per_head", "median"),
            avg_planned_headcount=("planned_headcount", "mean"),
            avg_actual_headcount=("actual_headcount", "mean"),
        )
    )


def forecast_volume(daily: pd.DataFrame, days: int = FORECAST_DAYS) -> pd.DataFrame:
    """Forecast each site/shift's next `days` using same-weekday trailing means."""
    daily = daily.copy()
    daily["weekday"] = daily["order_date"].map(lambda d: d.weekday())
    last_date = daily["order_date"].max()
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=days, freq="D")

    weekday_means = (
        daily.groupby(["site_id", "city", "state", "shift", "weekday"], as_index=False)
        .agg(forecast_orders=("orders", "mean"), forecast_units=("units", "mean"))
    )
    overall_means = (
        daily.groupby(["site_id", "city", "state", "shift"], as_index=False)
        .agg(fallback_orders=("orders", "mean"), fallback_units=("units", "mean"))
    )

    rows = []
    for date in future_dates:
        frame = overall_means.copy()
        frame["forecast_date"] = date
        frame["weekday"] = date.weekday()
        frame = frame.merge(
            weekday_means, on=["site_id", "city", "state", "shift", "weekday"], how="left"
        )
        frame["forecast_orders"] = frame["forecast_orders"].fillna(frame["fallback_orders"])
        frame["forecast_units"] = frame["forecast_units"].fillna(frame["fallback_units"])
        rows.append(frame.drop(columns=["fallback_orders", "fallback_units"]))
    return pd.concat(rows, ignore_index=True)


def build_recommendations(daily: pd.DataFrame, staffing: pd.DataFrame) -> pd.DataFrame:
    forecast = forecast_volume(daily)
    productivity = historical_productivity(daily, staffing)
    rec = forecast.merge(productivity, on=["site_id", "shift"], how="left")
    rec["recommended_headcount"] = np.ceil(
        rec["forecast_units"] / rec["median_units_per_head"]
    ).astype(int)
    rec["headcount_gap"] = (
        rec["recommended_headcount"] - rec["avg_planned_headcount"]
    ).round(1)
    rec["gap_pct"] = (rec["headcount_gap"] / rec["avg_planned_headcount"]).round(3)
    rec["risk_flag"] = np.select(
        [rec["gap_pct"] > RISK_GAP_PCT, rec["gap_pct"] < -RISK_GAP_PCT],
        ["Understaffed risk", "Overstaffed"],
        default="Balanced",
    )
    rec["forecast_orders"] = rec["forecast_orders"].round(0).astype(int)
    rec["forecast_units"] = rec["forecast_units"].round(0).astype(int)
    rec["median_units_per_head"] = rec["median_units_per_head"].round(1)
    rec["avg_planned_headcount"] = rec["avg_planned_headcount"].round(1)
    rec["avg_actual_headcount"] = rec["avg_actual_headcount"].round(1)
    rec["forecast_date"] = rec["forecast_date"].dt.date
    columns = [
        "forecast_date", "site_id", "city", "state", "shift",
        "forecast_orders", "forecast_units", "median_units_per_head",
        "recommended_headcount", "avg_planned_headcount", "headcount_gap",
        "gap_pct", "risk_flag",
    ]
    return rec[columns].sort_values(["forecast_date", "site_id", "shift"])


def build_powerbi_extracts(extract: pd.DataFrame, sites: pd.DataFrame) -> dict:
    fact = (
        extract.groupby(
            ["site_id", "order_date", "shift", "service_tier"], as_index=False
        )
        .agg(
            orders=("orders", "sum"),
            units=("units", "sum"),
            breaches=("breaches", "sum"),
        )
    )
    fact["breach_rate"] = (fact["breaches"] / fact["orders"]).round(4)

    dates = pd.DataFrame({"date": pd.to_datetime(sorted(extract["order_date"].unique()))})
    dim_date = pd.DataFrame(
        {
            "date": dates["date"].dt.date,
            "year": dates["date"].dt.year,
            "month": dates["date"].dt.month,
            "day": dates["date"].dt.day,
            "day_of_week": dates["date"].dt.day_name(),
            "is_weekend": dates["date"].map(lambda d: d.weekday()) >= 5,
        }
    )
    return {
        "powerbi_fact_orders.csv": fact,
        "powerbi_dim_site.csv": sites,
        "powerbi_dim_date.csv": dim_date,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    extract = pd.read_csv(OUT / "tableau_extract.csv")
    staffing = pd.read_csv(RAW / "staffing.csv")
    sites = pd.read_csv(RAW / "sites.csv")

    daily = load_daily_volume(extract)
    recommendations = build_recommendations(daily, staffing)
    recommendations.to_csv(OUT / "07_staffing_forecast.csv", index=False)
    print(f"07_staffing_forecast.csv ({len(recommendations)} rows)")
    print(
        recommendations[recommendations["risk_flag"] == "Understaffed risk"]
        .head(10)
        .to_string(index=False)
    )

    for name, frame in build_powerbi_extracts(extract, sites).items():
        frame.to_csv(OUT / name, index=False)
        print(f"{name} ({len(frame)} rows)")


if __name__ == "__main__":
    main()
