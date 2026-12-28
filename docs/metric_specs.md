# Metric specifications

Exact definitions for every KPI in the repo. SQL (`sql/`), the Python
package (`src/flowmetrics/metrics.py`), and the dashboard all implement
these definitions; if they ever disagree, this file wins and the code is
the bug.

**Global rules**

- Population: clean orders only (quarantined rows excluded — see
  `src/flowmetrics/ingest.py` for reasons). One row = one order.
- Timezone: all timestamps are naive local site time; no conversion.
  Order date/hour/shift derive from `order_ts`.
- Shift: Day = order hour 06:00–17:59, Night = 18:00–05:59.
- Outliers: no trimming. Medians and p95 are used instead of means for
  durations so incident days stay visible without dominating.
- Zero volume: rates return 0.0 when the denominator is 0.

## SLA breach

- **Definition:** `ship_ts > promised_ship_ts`.
- **Promise:** `order_ts + sla_hours` (Priority 8h, Standard 24h).
- **Grain:** order.

## Breach rate %

- **Formula:** `100 * breaches / orders`.
- **Numerator:** clean orders with `sla_breach = true`.
- **Denominator:** all clean orders in the slice.
- **Grains used:** network, service tier, site, order hour, site-day.
- **SQL:** `01_network_kpis.sql`, `02_sla_by_site.sql`, `03_sla_by_hour.sql`.

## Cycle time (hours)

- **Formula:** `(ship_ts - order_ts) / 3600`.
- **Summaries:** median and p95 per tier/site-day. Mean is reported only
  in `01_network_kpis.sql` for comparison.

## Stage durations (minutes)

| Stage | Formula | Operational meaning |
|---|---|---|
| Queue | `pick_start_ts - order_ts` | Labor availability at order arrival |
| Pick | `pick_end_ts - pick_start_ts` | Picking productivity |
| Pack | `pack_end_ts - pick_end_ts` | Pack-station capacity |
| Dock wait | `ship_ts - pack_end_ts` | Carrier departure alignment |

- **Summary:** median per site/shift (`04_stage_bottlenecks.sql`).
- **Bottleneck flag:** site/shift median ≥ 1.5× network median for that stage.

## Vs-network multiple

- **Formula:** `site breach rate / network breach rate`.
- **Use:** separates a local problem (Charlotte pack line, 1.94×) from a
  network-wide one (evening surge).

## Attendance band

- **Formula:** `actual_headcount / planned_headcount` per site-day-shift.
- **Bands:** call-out day < 88%, normal ≥ 88% (`05_staffing_vs_breach.sql`).

## Units per head

- **Formula:** daily units / actual headcount, median per site/shift.
- **Use:** capacity-planning input for the staffing forecast.
- **Note:** volume is a 1-in-10 sample; units are scaled ×10 in the
  generator's congestion model, and forecast outputs are in sampled units.

## Anomaly flag (site-day)

- **Formula:** z-score of daily breach rate and median cycle time versus
  that site's own daily distribution; flag when |z| ≥ 2 on either.
- **SQL:** `06_daily_trend.sql`. **Python:** `flowmetrics.anomalies`.

## Staffing recommendation (v2)

- **Forecast:** same-weekday trailing mean of daily units per site/shift,
  next 7 days.
- **Formula:** `ceil(forecast_units / median_units_per_head)`.
- **Risk flag:** recommendation exceeds mean planned headcount by > 10%
  → "Understaffed risk"; > 10% below → "Overstaffed"; else "Balanced".
- **Caveat:** threshold is a starting point, not tuned; forecast inherits
  the synthetic seasonality of the generator.
