"""Phase 2 SQL analytics and reproducible Plotly charts for DEN departures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go


BASE_VIEW = """
CREATE OR REPLACE TEMP VIEW analytical_flights AS
SELECT *,
       cancelled = 0 AND diverted = 0 AND departure_delay_minutes IS NOT NULL AS delay_eligible,
       GREATEST(departure_delay_minutes, 0) AS late_minutes
FROM den_departures
"""

KPI_SQL = """
SELECT COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample,
       COUNT(*) FILTER (WHERE cancelled = 1) AS cancellations,
       COUNT(*) FILTER (WHERE diverted = 1) AS diversions,
       COUNT(*) FILTER (WHERE departure_delay_minutes IS NULL) AS missing_delay,
       COUNT(*) FILTER (WHERE cancelled = 0 AND diverted = 0 AND departure_delay_minutes IS NULL) AS missing_delay_on_completed,
       AVG(departure_delay_minutes) FILTER (WHERE delay_eligible) AS avg_signed_delay_minutes,
       MEDIAN(departure_delay_minutes) FILTER (WHERE delay_eligible) AS median_signed_delay_minutes,
       QUANTILE_CONT(departure_delay_minutes, 0.9) FILTER (WHERE delay_eligible) AS p90_signed_delay_minutes,
       AVG(late_minutes) FILTER (WHERE delay_eligible) AS avg_nonnegative_late_minutes,
       COUNT(*) FILTER (WHERE delay_eligible AND departure_delay_minutes < 15) AS on_time_count,
       100.0 * COUNT(*) FILTER (WHERE delay_eligible AND departure_delay_minutes < 15)
             / NULLIF(COUNT(*) FILTER (WHERE delay_eligible), 0) AS on_time_pct,
       100.0 * COUNT(*) FILTER (WHERE cancelled = 1) / NULLIF(COUNT(*), 0) AS cancellation_pct,
       100.0 * COUNT(*) FILTER (WHERE diverted = 1) / NULLIF(COUNT(*), 0) AS diversion_pct
FROM analytical_flights
"""

MONTHLY_SQL = """
SELECT DATE_TRUNC('month', flight_date)::DATE AS month,
       COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample,
       COUNT(*) FILTER (WHERE cancelled = 1) AS cancellations,
       COUNT(*) FILTER (WHERE diverted = 1) AS diversions,
       AVG(departure_delay_minutes) FILTER (WHERE delay_eligible) AS avg_signed_delay_minutes,
       100.0 * COUNT(*) FILTER (WHERE delay_eligible AND departure_delay_minutes < 15)
             / NULLIF(COUNT(*) FILTER (WHERE delay_eligible), 0) AS on_time_pct
FROM analytical_flights GROUP BY 1 ORDER BY 1
"""

DAILY_SQL = """
SELECT flight_date, COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample,
       COUNT(*) FILTER (WHERE cancelled = 1) AS cancellations,
       COUNT(*) FILTER (WHERE diverted = 1) AS diversions,
       AVG(departure_delay_minutes) FILTER (WHERE delay_eligible) AS avg_signed_delay_minutes
FROM analytical_flights GROUP BY 1 ORDER BY 1
"""

HOURLY_SQL = """
SELECT EXTRACT(HOUR FROM scheduled_departure_local)::INTEGER AS scheduled_hour,
       COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample,
       AVG(departure_delay_minutes) FILTER (WHERE delay_eligible) AS avg_signed_delay_minutes
FROM analytical_flights GROUP BY 1 ORDER BY 1
"""

WEEKDAY_SQL = """
SELECT EXTRACT(ISODOW FROM flight_date)::INTEGER AS iso_weekday,
       COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample
FROM analytical_flights GROUP BY 1 ORDER BY 1
"""

GROUP_SQL = """
SELECT {dimension}, COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample,
       COUNT(*) FILTER (WHERE cancelled = 1) AS cancellations,
       COUNT(*) FILTER (WHERE diverted = 1) AS diversions,
       AVG(departure_delay_minutes) FILTER (WHERE delay_eligible) AS avg_signed_delay_minutes,
       MEDIAN(departure_delay_minutes) FILTER (WHERE delay_eligible) AS median_signed_delay_minutes,
       QUANTILE_CONT(departure_delay_minutes, 0.9) FILTER (WHERE delay_eligible) AS p90_signed_delay_minutes,
       AVG(late_minutes) FILTER (WHERE delay_eligible) AS avg_nonnegative_late_minutes,
       COUNT(*) FILTER (WHERE delay_eligible AND departure_delay_minutes < 15) AS on_time_count,
       100.0 * COUNT(*) FILTER (WHERE delay_eligible AND departure_delay_minutes < 15)
             / NULLIF(COUNT(*) FILTER (WHERE delay_eligible), 0) AS on_time_pct
FROM analytical_flights GROUP BY 1 ORDER BY scheduled_departures DESC, 1
"""

SLOT_SQL = """
WITH assigned AS (
  SELECT DATE_TRUNC('hour', scheduled_departure_local)
           + FLOOR(EXTRACT(MINUTE FROM scheduled_departure_local) / 30) * INTERVAL '30 minutes' AS slot_start,
         *
  FROM analytical_flights
)
SELECT slot_start, COUNT(*) AS scheduled_departures,
       COUNT(*) FILTER (WHERE delay_eligible) AS delay_sample,
       COUNT(*) FILTER (WHERE cancelled = 1) AS cancellations,
       COUNT(*) FILTER (WHERE diverted = 1) AS diversions,
       AVG(departure_delay_minutes) FILTER (WHERE delay_eligible) AS avg_signed_delay_minutes,
       AVG(late_minutes) FILTER (WHERE delay_eligible) AS avg_nonnegative_late_minutes
FROM assigned GROUP BY 1 ORDER BY 1
"""

CATEGORY_SQL = """
WITH categorized AS (
  SELECT *, CASE WHEN scheduled_departures < 10 THEN '0-9'
                 WHEN scheduled_departures < 20 THEN '10-19'
                 WHEN scheduled_departures < 30 THEN '20-29'
                 ELSE '30+' END AS demand_category
  FROM slot_metrics
)
SELECT demand_category, COUNT(*) AS slot_count,
       SUM(scheduled_departures)::BIGINT AS scheduled_departures,
       SUM(delay_sample)::BIGINT AS delay_sample,
       SUM(cancellations)::BIGINT AS cancellations,
       SUM(diversions)::BIGINT AS diversions,
       SUM(avg_signed_delay_minutes * delay_sample) / NULLIF(SUM(delay_sample), 0) AS avg_signed_delay_minutes,
       SUM(avg_nonnegative_late_minutes * delay_sample) / NULLIF(SUM(delay_sample), 0) AS avg_nonnegative_late_minutes
FROM categorized GROUP BY 1
ORDER BY CASE demand_category WHEN '0-9' THEN 1 WHEN '10-19' THEN 2 WHEN '20-29' THEN 3 ELSE 4 END
"""

DELAY_BINS_SQL = """
WITH binned AS (
  SELECT CASE WHEN departure_delay_minutes < -30 THEN -999
              WHEN departure_delay_minutes >= 180 THEN 180
              ELSE FLOOR(departure_delay_minutes / 15) * 15 END::INTEGER AS bin_start
  FROM analytical_flights WHERE delay_eligible
)
SELECT bin_start, COUNT(*) AS flights FROM binned GROUP BY 1 ORDER BY 1
"""

GROUP_DELAY_BINS_SQL = """
WITH binned AS (
  SELECT {dimension},
         CASE WHEN departure_delay_minutes < -30 THEN -999
              WHEN departure_delay_minutes >= 180 THEN 180
              ELSE FLOOR(departure_delay_minutes / 15) * 15 END::INTEGER AS bin_start
  FROM analytical_flights WHERE delay_eligible
)
SELECT {dimension}, bin_start, COUNT(*) AS flights
FROM binned GROUP BY 1, 2 ORDER BY 1, 2
"""


def compute_tables(connection: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    """Aggregate the existing den_departures table; never mutate source rows."""
    connection.execute(BASE_VIEW)
    tables = {
        "kpis": connection.execute(KPI_SQL).df(),
        "monthly": connection.execute(MONTHLY_SQL).df(),
        "daily": connection.execute(DAILY_SQL).df(),
        "hourly": connection.execute(HOURLY_SQL).df(),
        "weekday": connection.execute(WEEKDAY_SQL).df(),
        "airline": connection.execute(GROUP_SQL.format(dimension="airline")).df(),
        "destination": connection.execute(GROUP_SQL.format(dimension="destination")).df(),
        "slots": connection.execute(SLOT_SQL).df(),
    }
    connection.register("slot_metrics", tables["slots"])
    try:
        tables["demand_categories"] = connection.execute(CATEGORY_SQL).df()
    finally:
        connection.unregister("slot_metrics")
    tables["delay_bins"] = connection.execute(DELAY_BINS_SQL).df()
    tables["airline_delay_bins"] = connection.execute(GROUP_DELAY_BINS_SQL.format(dimension="airline")).df()
    tables["destination_delay_bins"] = connection.execute(GROUP_DELAY_BINS_SQL.format(dimension="destination")).df()
    return tables


def build_charts(tables: dict[str, pd.DataFrame]) -> dict[str, go.Figure]:
    """Return dashboard-ready Plotly figures built from SQL summary tables."""
    ink = "#e5edf8"
    muted = "#9fb2cb"
    blue = "#60a5fa"
    amber = "#fbbf24"
    figures = {}

    daily = tables["daily"]
    fig = go.Figure(go.Scatter(x=daily.flight_date, y=daily.scheduled_departures, mode="lines", line=dict(color=blue, width=2), fill="tozeroy", fillcolor="rgba(96,165,250,.18)"))
    fig.update_layout(title="Reported scheduled DEN departures by service date", xaxis_title="Flight date", yaxis_title="Scheduled departures")
    figures["daily_volume"] = fig

    hourly = tables["hourly"]
    fig = go.Figure(go.Bar(x=hourly.scheduled_hour, y=hourly.scheduled_departures, marker_color=blue))
    fig.update_layout(title="Reported scheduled DEN departures by local hour", xaxis_title="Scheduled local hour", yaxis_title="Scheduled departures")
    figures["hourly_volume"] = fig

    bins = tables["delay_bins"]
    labels = ["< -30" if x == -999 else "≥ 180" if x == 180 else f"{x} to {x + 15}" for x in bins.bin_start]
    fig = go.Figure(go.Bar(x=labels, y=bins.flights, marker_color=amber))
    fig.update_layout(title="Observed signed departure delay distribution (eligible flights)", xaxis_title="Signed delay, minutes; 15-minute bins with tails", yaxis_title="Flights", xaxis_type="category")
    figures["delay_distribution"] = fig

    airline = tables["airline"].sort_values("on_time_pct")
    fig = go.Figure(go.Bar(x=airline.on_time_pct, y=airline.airline, orientation="h", marker_color=blue, customdata=airline.delay_sample, hovertemplate="%{y}: %{x:.1f}% on time<br>Eligible flights: %{customdata:,}<extra></extra>"))
    fig.update_layout(title="On-time departures by reporting airline", xaxis_title="On time (<15 minutes late), % of eligible flights", yaxis_title="Airline", xaxis_range=[0, 100])
    figures["airline_on_time"] = fig

    slots = tables["slots"].dropna(subset=["avg_signed_delay_minutes"])
    fig = go.Figure(go.Scatter(x=slots.scheduled_departures, y=slots.avg_signed_delay_minutes, mode="markers", marker=dict(color=amber, size=6, opacity=.35), customdata=slots.delay_sample, hovertemplate="Scheduled flights: %{x}<br>Observed mean signed delay: %{y:.1f} min<br>Eligible flights: %{customdata}<extra></extra>"))
    fig.update_layout(title="30-minute scheduled slot demand and observed delay", xaxis_title="Scheduled flights in slot (includes cancelled flights)", yaxis_title="Observed mean signed departure delay, minutes")
    figures["slot_demand_vs_delay"] = fig

    for fig in figures.values():
        fig.update_layout(template="plotly_dark", paper_bgcolor="#0b1526", plot_bgcolor="#101f34", font=dict(color=ink), title_font=dict(size=18), margin=dict(l=65, r=25, t=65, b=65), hoverlabel=dict(bgcolor="#172941", font_color=ink))
        fig.update_xaxes(gridcolor="#243954", tickfont=dict(color=muted))
        fig.update_yaxes(gridcolor="#243954", tickfont=dict(color=muted))
    return figures


def generate(database: Path, validation_report: Path, output_dir: Path) -> dict:
    validation = json.loads(validation_report.read_text())
    if not validation.get("real_data_gate_passed"):
        raise ValueError("Phase 1 real-data gate must pass before generating Phase 2 findings")
    with duckdb.connect(str(database), read_only=True) as connection:
        tables = compute_tables(connection)
    kpi = tables["kpis"].iloc[0]
    if int(kpi.scheduled_departures) != validation["counts"]["processed_rows"]:
        raise ValueError("DuckDB row count does not match the Phase 1 validation report")
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(output_dir / f"{name}.csv", index=False)
    figures = build_charts(tables)
    for name, figure in figures.items():
        figure.write_html(output_dir / f"{name}.html", include_plotlyjs="cdn", full_html=True)
    result = {
        "source": "BTS Reporting Carrier On-Time Performance, DEN departures, 2026 Q3",
        "denominator_notes": {
            "scheduled_departures_cancellations_diversions": "All reported scheduled DEN departures, including cancelled and diverted flights",
            "delay_and_on_time": "Non-cancelled, non-diverted flights with non-null DepDelay; on time means signed DepDelay < 15 minutes",
            "late_minutes": "max(signed departure delay, 0) on the same delay-eligible flights",
            "slot_demand": "All reported scheduled departures in each local 30-minute slot; a schedule count, not actual throughput or runway capacity",
        },
        "kpis": {key: (value.item() if hasattr(value, "item") else value) for key, value in tables["kpis"].to_dict(orient="records")[0].items()},
        "tables": list(tables),
        "charts": list(figures),
    }
    (output_dir / "summary.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/airflow.duckdb"))
    parser.add_argument("--validation-report", type=Path, default=Path("data/validation_report.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/phase2"))
    args = parser.parse_args()
    result = generate(args.database, args.validation_report, args.output_dir)
    print(json.dumps(result["kpis"], indent=2))
    print(f"Wrote {len(result['tables'])} summary tables and {len(result['charts'])} charts to {args.output_dir}")


if __name__ == "__main__":
    main()
