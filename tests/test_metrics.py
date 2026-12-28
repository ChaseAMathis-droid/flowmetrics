"""KPI calculations, including zero-volume edge cases."""

from pathlib import Path

import pandas as pd

from flowmetrics.ingest import load_orders, validate_orders
from flowmetrics.metrics import breach_rate, network_kpis, site_kpis, stage_medians

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "order_events_sample.csv"


def sample_clean():
    clean, _ = validate_orders(load_orders(SAMPLE))
    return clean


def test_breach_rate_zero_volume_guard():
    assert breach_rate(0, 0) == 0.0
    assert breach_rate(200, 10) == 5.0


def test_network_kpis_by_tier():
    kpis = network_kpis(sample_clean())
    priority = kpis[kpis["service_tier"] == "Priority"].iloc[0]
    assert priority["orders"] == 5
    assert priority["breaches"] == 2
    assert priority["breach_rate_pct"] == 40.0


def test_site_kpis_rank_worst_first():
    kpis = site_kpis(sample_clean())
    assert kpis.iloc[0]["site_id"] == "FC07"
    assert kpis.iloc[0]["breach_rate_pct"] == 100.0
    assert kpis.iloc[0]["breach_rank"] == 1


def test_stage_medians_shape():
    stages = stage_medians(sample_clean())
    assert {"median_queue_min", "median_pack_min"}.issubset(stages.columns)
    charlotte_night = stages[
        (stages["site_id"] == "FC07") & (stages["shift"] == "Night")
    ].iloc[0]
    assert charlotte_night["median_pack_min"] > 200


def test_empty_clean_frame_returns_empty_kpis():
    empty = pd.DataFrame(
        columns=["order_id", "site_id", "service_tier", "units", "cycle_hours",
                 "sla_breach", "shift", "queue_min", "pick_min", "pack_min",
                 "dock_wait_min"]
    )
    assert network_kpis(empty).empty
    assert site_kpis(empty).empty
    assert stage_medians(empty).empty
