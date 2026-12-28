"""Anomaly and bottleneck checks."""

from pathlib import Path

import pandas as pd

from flowmetrics.anomalies import bottleneck_flags, daily_anomalies
from flowmetrics.ingest import load_orders, validate_orders

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "order_events_sample.csv"


def sample_clean():
    clean, _ = validate_orders(load_orders(SAMPLE))
    return clean


def test_daily_anomalies_runs_on_sample():
    daily = daily_anomalies(sample_clean())
    assert not daily.empty
    assert {"breach_z", "cycle_time_z", "is_anomaly"}.issubset(daily.columns)


def test_bottleneck_flags_charlotte_pack():
    flags = bottleneck_flags(sample_clean())
    charlotte = flags[flags["site_id"] == "FC07"].iloc[0]
    assert charlotte["pack_vs_network_x"] >= 1.5
    assert charlotte["is_bottleneck"]


def test_empty_input_is_safe():
    empty = pd.DataFrame(
        columns=["site_id", "order_date", "order_id", "sla_breach", "cycle_hours",
                 "shift", "queue_min", "pick_min", "pack_min", "dock_wait_min"]
    )
    assert daily_anomalies(empty).empty
    assert bottleneck_flags(empty).empty
