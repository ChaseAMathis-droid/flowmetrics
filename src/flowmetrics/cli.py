"""Command-line entrypoint.

Examples:
    python -m flowmetrics.cli --sample
    python -m flowmetrics.cli --input data/raw/order_events.csv.gz --out data/processed
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from flowmetrics.anomalies import bottleneck_flags, daily_anomalies
from flowmetrics.ingest import load_orders, validate_orders
from flowmetrics.metrics import network_kpis, site_kpis

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data" / "sample" / "order_events_sample.csv"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="flowmetrics", description=__doc__)
    parser.add_argument("--input", type=Path, help="Raw order-events CSV (optionally .gz)")
    parser.add_argument("--sample", action="store_true",
                        help="Run against the bundled sample fixture")
    parser.add_argument("--out", type=Path, help="Directory for CSV outputs")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)

    source = SAMPLE if args.sample else args.input
    if source is None:
        build_parser().print_help()
        return 2
    if not source.exists():
        print(f"Input not found: {source}", file=sys.stderr)
        return 1

    raw = load_orders(source)
    clean, quarantine = validate_orders(raw)
    print(f"rows in={len(raw)} clean={len(clean)} quarantined={len(quarantine)}")
    if not quarantine.empty:
        print(quarantine["quarantine_reason"].value_counts().to_string())

    print("\nNetwork KPIs by tier")
    print(network_kpis(clean).to_string(index=False))
    print("\nSite ranking (worst breach rate first)")
    print(site_kpis(clean).to_string(index=False))

    anomalies = daily_anomalies(clean)
    flagged = anomalies[anomalies["is_anomaly"]] if not anomalies.empty else anomalies
    print(f"\nAnomaly site-days: {len(flagged)}")
    bottlenecks = bottleneck_flags(clean)
    if not bottlenecks.empty and bottlenecks["is_bottleneck"].any():
        print("Bottleneck site/shifts:")
        print(bottlenecks[bottlenecks["is_bottleneck"]].to_string(index=False))

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        quarantine.to_csv(args.out / "quarantine.csv", index=False)
        network_kpis(clean).to_csv(args.out / "network_kpis.csv", index=False)
        site_kpis(clean).to_csv(args.out / "site_kpis.csv", index=False)
        anomalies.to_csv(args.out / "daily_anomalies.csv", index=False)
        print(f"\nWrote outputs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
