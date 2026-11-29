import csv
import json
from pathlib import Path
from zipfile import ZipFile

import duckdb
import pytest

from airflow_optimizer.ingest import header_map, ingest, parse_hhmm


HEADERS = ["FlightDate", "Reporting_Airline", "Flight_Number_Reporting_Airline", "Origin", "Dest", "CRSDepTime", "DepDelay", "Cancelled", "Diverted", "Distance"]


def row(day, number, origin="DEN", time="0000", delay="5", cancelled="0", diverted="0"):
    return [day, "UA", number, origin, "SFO", time, delay, cancelled, diverted, "967"]


def write_zip(path: Path, rows):
    import io
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADERS)
    writer.writerows(rows)
    with ZipFile(path, "w") as archive:
        archive.writestr("records.csv", buffer.getvalue())


def test_headers_and_midnight():
    assert header_map(HEADERS)["CRSDepTime"] == "scheduled_departure_hhmm"
    assert parse_hhmm(__import__("pandas").Series(["0000", "2400", "2360", "25:00"]))[1].tolist() == [True, True, False, False]
    with pytest.raises(ValueError, match="Missing required"):
        header_map(["FlightDate"])


def test_ingest_counts_exclusions_and_outputs(tmp_path):
    files = [tmp_path / f"month_{month}.zip" for month in (7, 8, 9)]
    write_zip(files[0], [row("2026-07-01", "1"), row("2026-07-01", "1"), row("2026-07-02", "2", origin="ORD"), row("2026-07-03", "3", time="2400")])
    write_zip(files[1], [row("2026-08-01", "4", cancelled="1", delay=""), row("2026-08-02", "5", time="2460")])
    write_zip(files[2], [row("2026-09-30", "6", diverted="1", delay=""), row("2026-10-01", "7")])
    report = ingest(files, tmp_path / "processed", tmp_path / "data.duckdb", tmp_path / "report.json", chunk_size=2)
    assert report["counts"]["source_rows"] == 8
    assert [report["per_file_counts"][path.name]["source_rows"] for path in files] == [4, 2, 2]
    assert [report["per_file_counts"][path.name]["processed_rows"] for path in files] == [2, 1, 1]
    assert report["counts"]["processed_rows"] == 4
    assert report["counts"]["excluded_exact_duplicates"] == 1
    assert report["counts"]["cancelled_rows"] == 1
    assert report["counts"]["diverted_rows"] == 1
    assert report["counts"]["model_eligible_rows"] == 2
    assert report["validation_gate_passed"]
    assert not report["real_data_gate_passed"]  # Fixture is synthetic.
    assert report["validation_failures"] == []
    assert json.loads((tmp_path / "report.json").read_text())["processed_by_month"] == {"7": 2, "8": 1, "9": 1}
    with duckdb.connect(str(tmp_path / "data.duckdb"), read_only=True) as db:
        assert db.execute("SELECT COUNT(*) FROM den_departures WHERE scheduled_departure_local::VARCHAR LIKE '2026-07-04%' ").fetchone()[0] == 1


def test_missing_month_fails_gate(tmp_path):
    file = tmp_path / "july.csv"
    with file.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADERS)
        writer.writerow(row("2026-07-01", "1"))
    report = ingest([file], tmp_path / "processed", tmp_path / "data.duckdb", tmp_path / "report.json")
    assert not report["real_data_gate_passed"]
    assert report["validation_failures"] == ["all_three_months_present"]


def test_conflicting_flight_identity_is_retained_and_reported(tmp_path):
    files = [tmp_path / f"month_{month}.zip" for month in (7, 8, 9)]
    write_zip(files[0], [row("2026-07-01", "1", delay="5"), row("2026-07-01", "1", delay="10")])
    write_zip(files[1], [row("2026-08-01", "2")])
    write_zip(files[2], [row("2026-09-01", "3")])
    report = ingest(files, tmp_path / "processed", tmp_path / "data.duckdb", tmp_path / "report.json")
    assert report["counts"]["processed_rows"] == 4
    assert report["counts"]["identity_collisions_retained"] == 1
    assert report["validation_failures"] == ["no_identity_collisions"]


def test_invalid_flags_and_missing_target(tmp_path):
    files = [tmp_path / f"month_{month}.zip" for month in (7, 8, 9)]
    write_zip(files[0], [
        row("2026-07-01", "1", delay=""),
        row("2026-07-01", "2", cancelled="unknown"),
        row("2026-07-01", "3", diverted="2"),
        row("2026-07-01", "4"),
    ])
    write_zip(files[1], [row("2026-08-01", "5")])
    write_zip(files[2], [row("2026-09-01", "6")])
    report = ingest(files, tmp_path / "processed", tmp_path / "data.duckdb", tmp_path / "report.json", chunk_size=2)
    assert report["counts"]["source_rows"] == 6
    assert report["counts"]["excluded_invalid_cancelled"] == 1
    assert report["counts"]["excluded_invalid_diverted"] == 1
    assert report["counts"]["processed_rows"] == 4
    assert report["counts"]["missing_delay_rows"] == 1
    assert report["counts"]["model_eligible_rows"] == 3
    assert report["validation_gate_passed"]
    assert not report["real_data_gate_passed"]
