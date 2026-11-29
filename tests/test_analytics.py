"""Small SQL fixtures verify metric rules; published findings use real BTS files."""

from datetime import date, datetime

import duckdb
import pandas as pd
import pytest

from airflow_optimizer.analytics import build_charts, compute_tables, generate


@pytest.fixture
def summaries():
    rows = [
        # Two completed flights, then a cancellation, in the same first slot.
        (date(2026, 7, 1), datetime(2026, 7, 1, 0, 0), "UA", "SFO", -5.0, 0, 0),
        (date(2026, 7, 1), datetime(2026, 7, 1, 0, 10), "UA", "LAX", 14.0, 0, 0),
        (date(2026, 7, 1), datetime(2026, 7, 1, 0, 20), "UA", "SFO", None, 1, 0),
        (date(2026, 7, 1), datetime(2026, 7, 1, 0, 30), "UA", "SFO", 40.0, 0, 1),
        (date(2026, 7, 1), datetime(2026, 7, 1, 23, 50), "UA", "SFO", None, 0, 0),
        # 2400 on July 1 and 0000 on July 2 share one physical 30-minute slot.
        (date(2026, 7, 1), datetime(2026, 7, 2, 0, 0), "WN", "DEN", 20.0, 0, 0),
        (date(2026, 7, 2), datetime(2026, 7, 2, 0, 0), "WN", "SFO", -5.0, 0, 0),
    ]
    frame = pd.DataFrame(rows, columns=["flight_date", "scheduled_departure_local", "airline", "destination", "departure_delay_minutes", "cancelled", "diverted"])
    with duckdb.connect(":memory:") as connection:
        connection.register("fixture", frame)
        connection.execute("CREATE TABLE den_departures AS SELECT * FROM fixture")
        yield compute_tables(connection)


def test_denominators_and_cancellations(summaries):
    kpi = summaries["kpis"].iloc[0]
    assert kpi.scheduled_departures == 7
    assert kpi.delay_sample == 4
    assert kpi.cancellations == 1
    assert kpi.diversions == 1
    assert kpi.missing_delay == 2
    assert kpi.missing_delay_on_completed == 1
    assert kpi.on_time_count == 3  # -5, 14, -5; the diverted 40 is excluded.
    assert kpi.on_time_pct == pytest.approx(75)
    assert kpi.avg_signed_delay_minutes == pytest.approx(6)
    assert kpi.avg_nonnegative_late_minutes == pytest.approx(8.5)
    assert kpi.cancellation_pct == pytest.approx(100 / 7)


def test_midnight_slots_and_summary_reconciliation(summaries):
    slots = summaries["slots"].set_index("slot_start")
    assert slots.loc[pd.Timestamp("2026-07-01 00:00:00"), "scheduled_departures"] == 3
    assert slots.loc[pd.Timestamp("2026-07-02 00:00:00"), "scheduled_departures"] == 2
    assert summaries["daily"].scheduled_departures.tolist() == [6, 1]
    for name in ("monthly", "daily", "hourly", "weekday", "airline", "destination", "slots", "demand_categories"):
        assert summaries[name].scheduled_departures.sum() == 7
        assert summaries[name].delay_sample.sum() == 4
    assert summaries["delay_bins"].flights.sum() == 4
    assert summaries["airline_delay_bins"].flights.sum() == 4
    assert summaries["destination_delay_bins"].flights.sum() == 4


def test_chart_outputs_and_provenance_gate(summaries, tmp_path):
    charts = build_charts(summaries)
    assert set(charts) == {"daily_volume", "hourly_volume", "delay_distribution", "airline_on_time", "slot_demand_vs_delay"}
    assert sum(charts["delay_distribution"].data[0].y) == 4
    report = tmp_path / "validation.json"
    report.write_text('{"real_data_gate_passed": false}')
    with pytest.raises(ValueError, match="real-data gate"):
        generate(tmp_path / "missing.duckdb", report, tmp_path / "out")
