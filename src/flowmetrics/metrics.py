"""KPI calculations. Definitions live in docs/metric_specs.md — keep in sync."""

from __future__ import annotations

import pandas as pd


def breach_rate(orders: int, breaches: int) -> float:
    """Share of orders shipped after their promised ship time, in percent.

    Zero-volume guard: returns 0.0 rather than dividing by zero, so empty
    slices render as 'no breaches' instead of crashing a dashboard.
    """
    if orders == 0:
        return 0.0
    return round(100.0 * breaches / orders, 2)


def network_kpis(clean: pd.DataFrame) -> pd.DataFrame:
    """One row per service tier: volume, cycle time, breaches, breach rate."""
    if clean.empty:
        return pd.DataFrame(
            columns=["service_tier", "orders", "units", "median_cycle_hours",
                     "p95_cycle_hours", "breaches", "breach_rate_pct"]
        )
    grouped = clean.groupby("service_tier").agg(
        orders=("order_id", "count"),
        units=("units", "sum"),
        median_cycle_hours=("cycle_hours", "median"),
        p95_cycle_hours=("cycle_hours", lambda s: s.quantile(0.95)),
        breaches=("sla_breach", "sum"),
    ).reset_index()
    grouped["breach_rate_pct"] = [
        breach_rate(o, b) for o, b in zip(grouped["orders"], grouped["breaches"], strict=True)
    ]
    return grouped.round({"median_cycle_hours": 2, "p95_cycle_hours": 2})


def site_kpis(clean: pd.DataFrame) -> pd.DataFrame:
    """Per-site breach rate ranked worst-first, with vs-network multiple."""
    if clean.empty:
        return pd.DataFrame(
            columns=["site_id", "orders", "breaches", "breach_rate_pct",
                     "priority_breach_rate_pct", "vs_network_x", "breach_rank"]
        )
    network_rate = breach_rate(len(clean), int(clean["sla_breach"].sum()))
    rows = []
    for site_id, group in clean.groupby("site_id"):
        priority = group[group["service_tier"] == "Priority"]
        rate = breach_rate(len(group), int(group["sla_breach"].sum()))
        rows.append(
            {
                "site_id": site_id,
                "orders": len(group),
                "breaches": int(group["sla_breach"].sum()),
                "breach_rate_pct": rate,
                "priority_breach_rate_pct": breach_rate(
                    len(priority), int(priority["sla_breach"].sum())
                ),
                "vs_network_x": round(rate / network_rate, 2) if network_rate else 0.0,
            }
        )
    result = pd.DataFrame(rows).sort_values("breach_rate_pct", ascending=False)
    result["breach_rank"] = range(1, len(result) + 1)
    return result.reset_index(drop=True)


def stage_medians(clean: pd.DataFrame) -> pd.DataFrame:
    """Median stage minutes per site/shift — where time actually goes."""
    if clean.empty:
        return pd.DataFrame(
            columns=["site_id", "shift", "orders", "median_queue_min",
                     "median_pick_min", "median_pack_min", "median_dock_wait_min"]
        )
    return (
        clean.groupby(["site_id", "shift"])
        .agg(
            orders=("order_id", "count"),
            median_queue_min=("queue_min", "median"),
            median_pick_min=("pick_min", "median"),
            median_pack_min=("pack_min", "median"),
            median_dock_wait_min=("dock_wait_min", "median"),
        )
        .round(1)
        .reset_index()
    )


def units_per_head(daily_units: pd.DataFrame, staffing: pd.DataFrame) -> pd.DataFrame:
    """Median units per actual head per site/shift (capacity-planning input).

    daily_units: site_id, order_date, shift, units
    staffing:    site_id, date, shift, planned_headcount, actual_headcount
    """
    merged = daily_units.merge(
        staffing,
        left_on=["site_id", "order_date", "shift"],
        right_on=["site_id", "date", "shift"],
        how="inner",
    )
    merged = merged[merged["actual_headcount"] > 0]
    if merged.empty:
        return pd.DataFrame(columns=["site_id", "shift", "median_units_per_head"])
    merged["units_per_head"] = merged["units"] / merged["actual_headcount"]
    return (
        merged.groupby(["site_id", "shift"], as_index=False)["units_per_head"]
        .median()
        .rename(columns={"units_per_head": "median_units_per_head"})
        .round({"median_units_per_head": 1})
    )
