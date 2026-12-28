"""Ingestion validation: normal rows, malformed rows, edge cases."""

from pathlib import Path

import pandas as pd
import pytest

from flowmetrics.ingest import load_orders, validate_orders

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample" / "order_events_sample.csv"


def make_row(**overrides):
    row = {
        "order_id": "ORD1",
        "site_id": "FC01",
        "service_tier": "Priority",
        "units": 2,
        "order_ts": "2026-03-01 18:00:00",
        "pick_start_ts": "2026-03-01 18:30:00",
        "pick_end_ts": "2026-03-01 18:42:00",
        "pack_end_ts": "2026-03-01 19:00:00",
        "ship_ts": "2026-03-01 20:00:00",
        "sla_hours": 8,
        "promised_ship_ts": "2026-03-02 02:00:00",
    }
    row.update(overrides)
    return row


def test_sample_fixture_splits_clean_and_quarantine():
    clean, quarantine = validate_orders(load_orders(SAMPLE))
    assert len(clean) == 8
    assert len(quarantine) == 4
    assert set(quarantine["quarantine_reason"]) == {
        "duplicate_order_id",
        "missing_order_id",
        "missing_pack_scan",
        "negative_duration:order_ts->pick_start_ts",
    }


def test_clean_rows_gain_derived_columns():
    clean, _ = validate_orders(pd.DataFrame([make_row()]))
    row = clean.iloc[0]
    assert row["shift"] == "Night"
    assert row["queue_min"] == 30.0
    assert row["cycle_hours"] == 2.0
    assert row["sla_breach"] is False or row["sla_breach"] == False  # noqa: E712


def test_malformed_rows_are_quarantined_with_reasons():
    raw = pd.DataFrame(
        [
            make_row(order_id="OK1"),
            make_row(order_id=None),
            make_row(order_id="OK1"),  # duplicate
            make_row(order_id="BAD1", pack_end_ts=None),
            make_row(order_id="BAD2", pick_start_ts="2026-03-01 17:00:00"),
            make_row(order_id="BAD3", units=0),
            make_row(order_id="BAD4", ship_ts=None),
        ]
    )
    clean, quarantine = validate_orders(raw)
    assert len(clean) == 1
    reasons = dict(zip(quarantine["order_id"].fillna("NONE"), quarantine["quarantine_reason"],
                       strict=True))
    assert reasons["NONE"] == "missing_order_id"
    assert reasons["BAD1"] == "missing_pack_scan"
    assert reasons["BAD2"].startswith("negative_duration")
    assert reasons["BAD3"] == "invalid_units"
    assert reasons["BAD4"] == "missing_ship_ts"


def test_missing_timestamps_do_not_crash():
    raw = pd.DataFrame([make_row(order_ts=None), make_row(order_id="ORD2")])
    clean, quarantine = validate_orders(raw)
    assert len(clean) == 1
    assert quarantine.iloc[0]["quarantine_reason"] == "missing_order_ts"


def test_empty_input_returns_empty_frames():
    raw = pd.DataFrame(columns=[
        "order_id", "site_id", "service_tier", "units", "order_ts",
        "pick_start_ts", "pick_end_ts", "pack_end_ts", "ship_ts",
        "sla_hours", "promised_ship_ts",
    ])
    clean, quarantine = validate_orders(raw)
    assert clean.empty and quarantine.empty


def test_missing_required_column_raises():
    with pytest.raises(ValueError, match="Missing required columns"):
        validate_orders(pd.DataFrame([{"order_id": "ORD1"}]))
