# flowmetrics

**Where does a fulfillment network lose its delivery promise — and how much labor fixes it?**

SQL + Python analysis of SLA breaches across a 12-site fulfillment network,
with a staffing forecast that turns the diagnosis into next-shift headcount
recommendations. Built for Data Analyst / Operations Analyst / Capacity
Planning work: every KPI is defined in [docs/metric_specs.md](docs/metric_specs.md),
every number reproduces from a seeded generator (synthetic data,
labeled as such — no employer data), and malformed data is
quarantined with reasons instead of silently dropped.

**Tools:** SQL (DuckDB) · Python (pandas, NumPy) · Streamlit · Jupyter ·
Tableau/Power BI-ready extracts · pytest + ruff + GitHub Actions

## 30-second quickstart

```bash
make setup     # uv venv + dependencies
make demo      # validate the sample fixture, print KPIs + quarantine reasons
make test      # pytest: ingest, metrics, anomalies, forecast
make pipeline  # regenerate full dataset, run SQL, build forecast + extracts
make dashboard # Streamlit ops dashboard
```

No `make`/`uv`? `python -m venv .venv && pip install -r requirements.txt`,
then `PYTHONPATH=src python -m flowmetrics.cli --sample`.

## Architecture

```mermaid
flowchart LR
    A[Seeded generator] --> B[data/raw events + staffing]
    B --> C{Validation}
    C -->|clean| D[DuckDB clean_orders + SQL KPIs]
    C -->|malformed| Q[Quarantine with reasons]
    D --> E[Processed CSVs]
    E --> F[Dashboard]
    E --> G[Tableau / Power BI extracts]
    E --> H[Staffing forecast]
```

Full diagram and trade-offs: [docs/architecture.md](docs/architecture.md).

## Executive summary

The network ships **5.8% of orders after their promised ship time**. Standard
orders (24-hour promise) almost never miss. **Priority orders (8-hour
promise) miss 14% of the time**, and they account for 93% of all breaches.

| # | Finding | Evidence |
|---|---|---|
| 1 | **The evening surge drives almost every breach.** | Orders placed 5–10 PM are 38% of volume but **98% of SLA breaches**. Priority orders placed 6–10 PM breach 34–60% of the time; outside that window, 3% or less. |
| 2 | **Night shifts are planned too lean for the surge they absorb.** | Night shifts move 43% of units with 60% of the day shift's headcount, so each associate handles **~25% more volume**. Night orders wait about **4x longer** in the pick queue. |
| 3 | **Charlotte has a local pack-line problem on top of that.** | Charlotte breaches at **1.9x the network rate**. Its night-shift pack stage takes a median of 301 minutes vs. 128 at peer sites (**2.3x slower**), while its pick and queue times are normal. |
| 4 | **Call-outs make bad nights worse.** | When night attendance falls below 88% of plan, the breach rate rises from **12.9% to 20.1%**. Day shifts stay under 0.5% either way. |
| 5 | **One-off incidents are detectable within a day.** | An anomaly check flagged **Tampa on March 12** (sortation outage) and **Jacksonville on March 7** (72% of planned headcount). |

### Recommendations

1. **Re-plan night labor around the evening surge** — a swing shift
   (e.g. 4 PM–2 AM) covering the window producing 98% of breaches.
2. **Fix Charlotte's night pack line first** — the largest site-specific gap.
3. **Add a call-out buffer for nights** — flex pool or overtime trigger
   below 88% attendance.
4. **Run the anomaly query daily** so incidents escalate the same day.
5. **Staff to the forecast** — `src/staffing_forecast.py` converts next
   7 days of expected volume into per-site/shift headcount with
   understaffed-risk flags.

![Priority breach rate by hour](reports/figures/02_breach_by_hour.png)

<p>
  <img src="reports/figures/01_breach_by_site.png" alt="Breach rate by site" width="49%">
  <img src="reports/figures/03_stage_bottleneck.png" alt="Stage bottleneck" width="49%">
</p>
<p>
  <img src="reports/figures/04_staffing_vs_breach.png" alt="Staffing vs breach" width="49%">
  <img src="reports/figures/05_tampa_incident.png" alt="Tampa incident" width="49%">
</p>

## KPIs & trade-offs

| KPI | Definition (short) | Why it matters |
|---|---|---|
| Breach rate % | breaches / clean orders | The promise kept, by tier/site/hour |
| Cycle time | ship − order, median + p95 | Customer-visible speed without outlier distortion |
| Stage minutes | queue / pick / pack / dock medians | Locates the constraint: labor, stations, or carriers |
| Vs-network × | site rate / network rate | Local problem vs. systemic problem |
| Units per head | daily units / actual headcount | Capacity-planning productivity input |
| Staffing gap | recommended − planned headcount | Next-shift decision, with risk flags |

Exact formulas, grains, and outlier handling: [docs/metric_specs.md](docs/metric_specs.md).
Why DuckDB + pandas + CSV extracts: [docs/architecture.md](docs/architecture.md).

## Data

Synthetic, seeded, fully reproducible (`src/generate_data.py`, seed 42):
one month of order scan events across 12 fictional East Coast sites,
modeled on hourly demand rhythms, pick → pack → ship stages, carrier
departures, shift staffing plans, and congestion. Realistic defects are
injected on purpose — duplicate scans (0.4%), missing pack scans (0.3%),
clock-skew rows (0.1%) — and the pipeline quarantines them with reasons
(1,589 rows, 0.8%, in the full dataset). A tiny hand-checked fixture with
the same defect types lives in `data/sample/` for tests and the demo.
No PII; no employer data.

| File | Grain | Rows |
|---|---|---|
| `data/raw/order_events.csv.gz` | Order scan record (1-in-10 sample) | ~200K |
| `data/raw/staffing.csv` | Site × day × shift | 744 |
| `data/raw/sites.csv` | Site reference | 12 |
| `data/sample/order_events_sample.csv` | Hand-checked fixture incl. malformed rows | 12 |

## Business questions

Each question is one SQL file in `sql/`, answered in the
[analysis notebook](notebooks/flowmetrics_analysis.ipynb):

| Query | Question |
|---|---|
| `00_data_quality.sql` | How clean is the raw feed, and what gets removed? |
| `01_network_kpis.sql` | How is the network performing, by service tier? |
| `02_sla_by_site.sql` | Which sites breach most, relative to the network? |
| `03_sla_by_hour.sql` | When during the day do breaches happen? |
| `04_stage_bottlenecks.sql` | Which stage (queue, pick, pack, dock) is the bottleneck? |
| `05_staffing_vs_breach.sql` | Does labor explain the breaches? |
| `06_daily_trend.sql` | Were there one-off incidents? (z-score anomalies) |

## Benchmark

End-to-end `make pipeline` (generate 199,743 order events → DuckDB SQL
analysis → staffing forecast + BI extracts) runs in **~7.5 seconds** on an
HP EliteBook 845 G8 (Ryzen 5 PRO 5650U, 16 GB RAM), measured 2026-12-28.

## Project structure

```
flowmetrics/
├── app.py                  # Streamlit dashboard
├── Makefile                # setup · test · lint · demo · pipeline · dashboard
├── data/
│   ├── raw/                # generated source data
│   ├── sample/             # hand-checked fixture incl. malformed rows
│   └── processed/          # KPI results, forecast, Tableau/Power BI extracts
├── docs/                   # architecture, metric specs, v2 notes
├── notebooks/              # analysis walkthrough with charts
├── reports/figures/        # README charts
├── sql/                    # cleaning layer + one file per business question
├── src/
│   ├── flowmetrics/        # ingest · metrics · anomalies · cli (tested)
│   ├── generate_data.py    # seeded synthetic generator
│   ├── run_analysis.py     # DuckDB SQL runner
│   └── staffing_forecast.py
└── tests/                  # pytest + CI (ruff, pipeline, tests, CLI smoke)
```

