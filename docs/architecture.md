# Architecture

## Data flow

```mermaid
flowchart LR
    A[Synthetic generator<br/>src/generate_data.py] --> B[data/raw<br/>order_events.csv.gz<br/>staffing.csv · sites.csv]
    B --> C{Validation}
    C -->|clean rows| D[clean_orders view<br/>sql/clean_orders.sql]
    C -->|malformed rows| Q[Quarantine<br/>reason per row]
    D --> E[SQL business questions<br/>sql/00–06]
    D --> F[Python package<br/>src/flowmetrics]
    E --> G[data/processed CSVs]
    F --> G
    G --> H[Streamlit dashboard<br/>app.py]
    G --> I[Tableau / Power BI extracts]
    G --> J[Staffing forecast<br/>src/staffing_forecast.py]
```

Two validation paths implement the same rules: `sql/clean_orders.sql`
inside DuckDB for the full dataset, and `src/flowmetrics/ingest.py` in
Python, which additionally quarantines malformed rows with reasons instead
of only filtering them. Keeping both honest is deliberate — the SQL layer
is the analytics workhorse, the Python layer is the testable contract.

## Design trade-offs

| Choice | Why | Cost |
|---|---|---|
| DuckDB over Postgres/SQLite for analysis | Columnar scans over ~200K events with zero server setup; SQL stays portable | Not a multi-writer production store |
| Pandas for forecast + validation | Same-weekday means and row-level quarantine are clearer in Python than SQL | Loads data into memory; fine at this scale, would need chunking at 100M+ rows |
| Synthetic seeded data | Reproducible, shareable, no employer data; defects injected on purpose | Findings demonstrate method, not a real network |
| CSV extracts over a BI server | Tableau/Power BI-ready, diffable in git, zero hosting | No live refresh; rerun the pipeline |
| Streamlit dashboard | Fastest path from processed CSVs to an interactive ops view | Not a customer-facing product surface |
| Quarantine over silent drops | Data-quality failures stay visible and countable | One more output to monitor |

## Layout

```
data/raw/          generated source data (seeded)
data/sample/       tiny hand-checked fixture, incl. malformed rows
data/processed/    query results + BI extracts + forecast
sql/               cleaning layer + one file per business question
src/flowmetrics/   ingest · metrics · anomalies · cli (tested package)
src/*.py           generator, SQL runner, staffing forecast (v1/v2 scripts)
app.py             Streamlit dashboard
tests/             pytest: ingest, metrics, anomalies, v2 forecast
docs/              architecture, metric specs, v2 notes
```

## Entrypoints

| Entrypoint | Role | Covered by |
|---|---|---|
| `app.py` | Streamlit dashboard over processed CSVs | ruff in CI |
| `src/generate_data.py` | Seeded synthetic data generator | CI pipeline run |
| `src/run_analysis.py` | DuckDB SQL runner → processed CSVs | CI pipeline run |
| `src/staffing_forecast.py` | 7-day staffing forecast + Power BI extracts | `tests/test_v2.py` |
| `src/flowmetrics/cli.py` | Validation/KPI CLI (`--sample`, `--input`) | `tests/test_ingest.py`, `test_metrics.py`, `test_anomalies.py` + CI smoke test |

The top-level scripts are the v1/v2 pipeline stages; `src/flowmetrics/` is
the tested library layer. New logic goes in the package, scripts stay thin.
