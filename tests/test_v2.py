"""Tests for the FlowMetrics v2 staffing forecast and processed outputs."""

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from staffing_forecast import (  # noqa: E402
    build_powerbi_extracts,
    build_recommendations,
    load_daily_volume,
)

PROCESSED = ROOT / "data" / "processed"


def synthetic_extract() -> pd.DataFrame:
    rows = []
    for day in pd.date_range("2026-03-01", periods=14, freq="D"):
        for shift, orders in [("Day", 1000), ("Night", 600)]:
            rows.append(
                {
                    "site_id": "FC01",
                    "city": "Jacksonville",
                    "state": "FL",
                    "order_date": day.date().isoformat(),
                    "order_hour": 10 if shift == "Day" else 22,
                    "shift": shift,
                    "service_tier": "Priority",
                    "orders": orders,
                    "units": orders * 2,
                    "breaches": orders // 10,
                }
            )
    return pd.DataFrame(rows)


def synthetic_staffing() -> pd.DataFrame:
    rows = []
    for day in pd.date_range("2026-03-01", periods=14, freq="D"):
        for shift, planned in [("Day", 20), ("Night", 10)]:
            rows.append(
                {
                    "site_id": "FC01",
                    "date": day.date().isoformat(),
                    "shift": shift,
                    "planned_headcount": planned,
                    "actual_headcount": planned,
                }
            )
    return pd.DataFrame(rows)


def test_daily_volume_collapses_hours():
    daily = load_daily_volume(synthetic_extract())
    assert len(daily) == 28
    assert daily["orders"].sum() == 14 * 1600
    assert (daily["breach_rate_pct"] == 10.0).all()


def test_recommendations_cover_seven_days_both_shifts():
    daily = load_daily_volume(synthetic_extract())
    rec = build_recommendations(daily, synthetic_staffing())
    assert len(rec) == 14
    assert set(rec["shift"]) == {"Day", "Night"}
    # 2000 units / (2000/20 units per head) = 20 heads on Day.
    day = rec[rec["shift"] == "Day"].iloc[0]
    assert day["recommended_headcount"] == 20
    assert day["risk_flag"] == "Balanced"


def test_powerbi_extracts_shape():
    sites = pd.DataFrame(
        [{"site_id": "FC01", "city": "Jacksonville", "state": "FL"}]
    )
    extracts = build_powerbi_extracts(synthetic_extract(), sites)
    assert set(extracts) == {
        "powerbi_fact_orders.csv",
        "powerbi_dim_site.csv",
        "powerbi_dim_date.csv",
    }
    assert len(extracts["powerbi_dim_date.csv"]) == 14
    fact = extracts["powerbi_fact_orders.csv"]
    assert fact["orders"].sum() == 14 * 1600
    assert fact["breach_rate"].between(0, 1).all()


@pytest.mark.skipif(
    not (PROCESSED / "tableau_extract.csv").exists(),
    reason="processed outputs not generated yet",
)
def test_processed_extract_schema():
    extract = pd.read_csv(PROCESSED / "tableau_extract.csv")
    expected = {"site_id", "city", "order_date", "shift", "service_tier",
                "orders", "units", "breaches"}
    assert expected.issubset(extract.columns)
    assert extract["orders"].sum() > 0
    assert (extract["breaches"] <= extract["orders"]).all()
