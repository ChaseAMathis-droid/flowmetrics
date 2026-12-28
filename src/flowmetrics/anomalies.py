"""Bottleneck and anomaly checks over cleaned order events."""

from __future__ import annotations

import pandas as pd

from flowmetrics.metrics import breach_rate, stage_medians

ANOMALY_Z_THRESHOLD = 2.0
BOTTLENECK_MULTIPLE = 1.5


def daily_anomalies(clean: pd.DataFrame, z_threshold: float = ANOMALY_Z_THRESHOLD) -> pd.DataFrame:
    """Flag site-days whose breach rate or cycle time is a z-score outlier
    versus that site's own daily distribution."""
    columns = ["site_id", "order_date", "orders", "breach_rate_pct",
               "median_cycle_hours", "breach_z", "cycle_time_z", "is_anomaly"]
    if clean.empty:
        return pd.DataFrame(columns=columns)

    daily = (
        clean.groupby(["site_id", "order_date"])
        .agg(
            orders=("order_id", "count"),
            breaches=("sla_breach", "sum"),
            median_cycle_hours=("cycle_hours", "median"),
        )
        .reset_index()
    )
    daily["breach_rate_pct"] = [
        breach_rate(o, b) for o, b in zip(daily["orders"], daily["breaches"], strict=True)
    ]

    def zscore(series: pd.Series) -> pd.Series:
        std = series.std(ddof=0)
        if std == 0 or pd.isna(std):
            return pd.Series(0.0, index=series.index)
        return (series - series.mean()) / std

    daily["breach_z"] = daily.groupby("site_id")["breach_rate_pct"].transform(zscore).round(2)
    daily["cycle_time_z"] = (
        daily.groupby("site_id")["median_cycle_hours"].transform(zscore).round(2)
    )
    daily["is_anomaly"] = (daily["breach_z"].abs() >= z_threshold) | (
        daily["cycle_time_z"].abs() >= z_threshold
    )
    return daily[columns].sort_values(["site_id", "order_date"]).reset_index(drop=True)


def bottleneck_flags(clean: pd.DataFrame, multiple: float = BOTTLENECK_MULTIPLE) -> pd.DataFrame:
    """Flag site/shifts whose median stage time is `multiple`x the network median."""
    stages = stage_medians(clean)
    if stages.empty:
        return stages.assign(pack_vs_network_x=pd.Series(dtype=float),
                             queue_vs_network_x=pd.Series(dtype=float),
                             is_bottleneck=pd.Series(dtype=bool))
    network_pack = stages["median_pack_min"].median()
    network_queue = stages["median_queue_min"].median()
    stages["pack_vs_network_x"] = (
        (stages["median_pack_min"] / network_pack).round(2) if network_pack else 0.0
    )
    stages["queue_vs_network_x"] = (
        (stages["median_queue_min"] / network_queue).round(2) if network_queue else 0.0
    )
    stages["is_bottleneck"] = (stages["pack_vs_network_x"] >= multiple) | (
        stages["queue_vs_network_x"] >= multiple
    )
    return stages
