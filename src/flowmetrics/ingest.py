"""Ingestion and validation for order scan events.

Design rule: malformed rows are quarantined with a machine-readable reason,
never silently dropped and never allowed to crash the pipeline. The SQL
cleaning layer (sql/clean_orders.sql) applies the same rules inside DuckDB;
this module is the Python equivalent used by the CLI and tests.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = [
    "order_id",
    "site_id",
    "service_tier",
    "units",
    "order_ts",
    "pick_start_ts",
    "pick_end_ts",
    "pack_end_ts",
    "ship_ts",
    "sla_hours",
    "promised_ship_ts",
]

TIMESTAMP_COLUMNS = [
    "order_ts",
    "pick_start_ts",
    "pick_end_ts",
    "pack_end_ts",
    "ship_ts",
    "promised_ship_ts",
]

# Stage order used for negative-duration (clock-skew) detection.
STAGE_ORDER = ["order_ts", "pick_start_ts", "pick_end_ts", "pack_end_ts", "ship_ts"]


def load_orders(path: str | Path) -> pd.DataFrame:
    """Load a raw order-events CSV (optionally gzipped) without validating."""
    return pd.read_csv(path, dtype={"order_id": "string", "site_id": "string"})


def _row_reasons(frame: pd.DataFrame) -> pd.Series:
    """Return a per-row quarantine reason, or '' for clean rows."""
    reasons = pd.Series("", index=frame.index, dtype="object")

    def flag(mask: pd.Series, reason: str) -> None:
        reasons.loc[mask & (reasons == "")] = reason

    flag(frame["order_id"].isna() | (frame["order_id"].astype("string").str.strip() == ""),
         "missing_order_id")
    flag(frame["site_id"].isna() | (frame["site_id"].astype("string").str.strip() == ""),
         "missing_site_id")
    flag(frame.duplicated(subset=["order_id"], keep="first") & frame["order_id"].notna(),
         "duplicate_order_id")
    flag(frame["units"].isna() | (frame["units"] <= 0), "invalid_units")
    flag(frame["order_ts"].isna(), "missing_order_ts")
    flag(frame["pack_end_ts"].isna(), "missing_pack_scan")
    flag(frame["ship_ts"].isna(), "missing_ship_ts")

    for earlier, later in zip(STAGE_ORDER, STAGE_ORDER[1:], strict=False):
        both = frame[earlier].notna() & frame[later].notna()
        flag(both & (frame[later] < frame[earlier]), f"negative_duration:{earlier}->{later}")

    return reasons


def validate_orders(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split raw events into (clean, quarantine).

    Clean rows gain derived columns (order_date, order_hour, shift,
    stage minutes, cycle_hours, sla_breach). Quarantine rows keep their
    original columns plus `quarantine_reason`.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    frame = raw.copy()
    for column in TIMESTAMP_COLUMNS:
        frame[column] = pd.to_datetime(frame[column], errors="coerce")
    frame["units"] = pd.to_numeric(frame["units"], errors="coerce")

    frame["quarantine_reason"] = _row_reasons(frame)
    quarantine = frame[frame["quarantine_reason"] != ""].reset_index(drop=True)
    clean = frame[frame["quarantine_reason"] == ""].drop(columns=["quarantine_reason"])

    if not quarantine.empty:
        counts = quarantine["quarantine_reason"].value_counts().to_dict()
        logger.warning("Quarantined %d rows: %s", len(quarantine), counts)

    clean = clean.reset_index(drop=True)
    if clean.empty:
        return clean, quarantine

    clean["order_date"] = clean["order_ts"].dt.date
    clean["order_hour"] = clean["order_ts"].dt.hour
    clean["shift"] = clean["order_hour"].between(6, 17).map({True: "Day", False: "Night"})
    clean["queue_min"] = (clean["pick_start_ts"] - clean["order_ts"]).dt.total_seconds() / 60
    clean["pick_min"] = (clean["pick_end_ts"] - clean["pick_start_ts"]).dt.total_seconds() / 60
    clean["pack_min"] = (clean["pack_end_ts"] - clean["pick_end_ts"]).dt.total_seconds() / 60
    clean["dock_wait_min"] = (clean["ship_ts"] - clean["pack_end_ts"]).dt.total_seconds() / 60
    clean["cycle_hours"] = (clean["ship_ts"] - clean["order_ts"]).dt.total_seconds() / 3600
    clean["sla_breach"] = clean["ship_ts"] > clean["promised_ship_ts"]
    return clean, quarantine
