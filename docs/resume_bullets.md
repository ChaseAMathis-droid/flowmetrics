# Resume bullets (adapt per role)

- Built a reproducible fulfillment SLA analytics pipeline (SQL/DuckDB,
  Python/pandas) over ~200K order events across 12 sites, identifying that
  evening-surge Priority orders drove 98% of SLA breaches and one site's
  pack line ran 2.3x slower than peers; findings translated into swing-shift
  and call-out-buffer staffing recommendations.
- Shipped a capacity-planning forecast converting 7 days of expected volume
  into per-site/shift headcount recommendations with understaffed-risk flags,
  plus a Streamlit dashboard, Tableau/Power BI extracts, data-quality
  quarantine with reason codes, and CI (ruff + pytest); full pipeline runs
  in ~7.5s. Data is synthetic and labeled as such.
