"""Ingest BTS Reporting Carrier monthly CSV or ZIP files for DEN departures."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

START = date(2026, 7, 1)
END = date(2026, 9, 30)
MONTHS = (7, 8, 9)
PREZIP_BASE = "https://transtats.bts.gov/PREZIP/"
OFFICIAL_PREZIP = {
    7: ("On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_7.zip", 33075361),
    8: ("On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_8.zip", 32030583),
    9: ("On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_9.zip", 28110802),
}
COUNT_FIELDS = (
    "source_rows", "excluded_non_den", "excluded_invalid_or_outside_date",
    "excluded_invalid_identity_or_time", "excluded_invalid_cancelled",
    "excluded_invalid_diverted", "den_rows_valid_before_dedup",
    "excluded_exact_duplicates", "identity_collisions_retained", "processed_rows",
    "cancelled_rows", "diverted_rows", "missing_delay_rows", "model_eligible_rows",
)
FIELDS = {
    "flightdate": "flight_date",
    "reportingairline": "airline",
    "uniquecarrier": "airline",
    "flightnumberreportingairline": "flight_number",
    "flightnum": "flight_number",
    "origin": "origin",
    "dest": "destination",
    "crsdeptime": "scheduled_departure_hhmm",
    "depdelay": "departure_delay_minutes",
    "cancelled": "cancelled",
    "diverted": "diverted",
    "distance": "distance_miles",
}
REQUIRED = set(FIELDS.values()) - {"distance_miles"}
KEY = ("flight_date", "airline", "flight_number", "origin", "destination", "scheduled_departure_hhmm")
OUTPUT = ["flight_date", "scheduled_departure_local", "airline", "flight_number", "origin", "destination", "scheduled_departure_hhmm", "departure_delay_minutes", "cancelled", "diverted", "distance_miles", "model_eligible", "source_file", "source_row"]


def normalized_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().lstrip("\ufeff"))


def header_map(columns: list[str]) -> dict[str, str]:
    mapping = {}
    for original in columns:
        target = FIELDS.get(normalized_header(original))
        if target:
            if target in mapping.values():
                raise ValueError(f"Ambiguous duplicate field for {target}: {columns}")
            mapping[original] = target
    missing = REQUIRED - set(mapping.values())
    if missing:
        raise ValueError(f"Missing required BTS fields: {sorted(missing)}. Actual headers: {columns}")
    return mapping


def source(path: Path):
    """Yield a readable CSV stream; ZIP must contain exactly one CSV."""
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            yield stream
    elif path.suffix.lower() == ".zip":
        with ZipFile(path) as archive:
            members = [name for name in archive.namelist() if name.lower().endswith(".csv") and not name.startswith("__MACOSX/")]
            if len(members) != 1:
                raise ValueError(f"Expected exactly one CSV in {path}; found {members}")
            import io
            with archive.open(members[0]) as raw:
                yield io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
    else:
        raise ValueError(f"Expected CSV or ZIP: {path}")


def official_prezip_origin(paths: list[Path]) -> tuple[bool, dict[str, str]]:
    """Match the three current public BTS PREZIP filenames, sizes, and CSV members.

    This verifies local file identity against the public listing, not a BTS-published
    cryptographic digest. Custom field-selection exports require manual provenance review.
    """
    origins = {}
    if len(paths) != 3:
        return False, origins
    for month in MONTHS:
        name, size = OFFICIAL_PREZIP[month]
        matches = [path for path in paths if path.name == name]
        if len(matches) != 1 or matches[0].suffix.lower() != ".zip" or matches[0].stat().st_size != size:
            return False, origins
        with ZipFile(matches[0]) as archive:
            expected_csv = f"On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_{month}.csv"
            if expected_csv not in archive.namelist() or archive.testzip() is not None:
                return False, origins
        origins[name] = PREZIP_BASE + name
    return True, origins


def parse_hhmm(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    text = values.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    numeric = pd.to_numeric(text, errors="coerce")
    hours = numeric // 100
    minutes = numeric % 100
    valid = numeric.notna() & (numeric % 1 == 0) & (((hours >= 0) & (hours <= 23) & (minutes < 60)) | (numeric == 2400))
    return numeric.where(valid).astype("Int64"), valid.fillna(False)


def transform(chunk: pd.DataFrame, mapping: dict[str, str], path: Path, start_row: int, counts: Counter) -> pd.DataFrame:
    counts["source_rows"] += len(chunk)
    frame = chunk.rename(columns=mapping)[list(mapping.values())].copy()
    frame = frame.loc[:, ~frame.columns.duplicated()]
    frame["origin"] = frame["origin"].str.strip().str.upper()
    frame = frame.loc[frame["origin"] == "DEN"].copy()
    counts["excluded_non_den"] += len(chunk) - len(frame)
    if frame.empty:
        return frame
    dates = pd.to_datetime(frame["flight_date"].str.strip(), format="mixed", errors="coerce")
    valid_date = dates.notna() & dates.dt.date.between(START, END)
    counts["excluded_invalid_or_outside_date"] += int((~valid_date).sum())
    frame = frame.loc[valid_date].copy()
    dates = dates.loc[valid_date]
    if frame.empty:
        return frame
    hhmm, valid_time = parse_hhmm(frame["scheduled_departure_hhmm"])
    for field in ("airline", "flight_number", "destination"):
        frame[field] = frame[field].str.strip().str.upper()
    valid_identity = valid_time
    for field in ("airline", "flight_number", "destination"):
        valid_identity &= frame[field].ne("")
    counts["excluded_invalid_identity_or_time"] += int((~valid_identity).sum())
    frame = frame.loc[valid_identity].copy()
    dates = dates.loc[valid_identity]
    hhmm = hhmm.loc[valid_identity]
    if frame.empty:
        return frame
    for flag in ("cancelled", "diverted"):
        value = pd.to_numeric(frame[flag], errors="coerce")
        invalid = ~value.isin([0, 1])
        counts[f"excluded_invalid_{flag}"] += int(invalid.sum())
        frame = frame.loc[~invalid].copy()
        dates = dates.loc[~invalid]
        hhmm = hhmm.loc[~invalid]
        frame[flag] = value.loc[~invalid].astype("int8")
    if frame.empty:
        return frame
    frame["flight_date"] = dates.dt.date
    frame["scheduled_departure_hhmm"] = hhmm.astype("int16")
    departure = dates + pd.to_timedelta((hhmm // 100).where(hhmm != 2400, 24), unit="h") + pd.to_timedelta((hhmm % 100).where(hhmm != 2400, 0), unit="m")
    frame["scheduled_departure_local"] = departure
    frame["departure_delay_minutes"] = pd.to_numeric(frame["departure_delay_minutes"], errors="coerce").astype("float64")
    if "distance_miles" not in frame:
        frame["distance_miles"] = pd.NA
    frame["distance_miles"] = pd.to_numeric(frame["distance_miles"], errors="coerce").astype("float64")
    frame["model_eligible"] = (frame["cancelled"] == 0) & (frame["diverted"] == 0) & frame["departure_delay_minutes"].notna()
    frame["source_file"] = path.name
    frame["source_row"] = pd.Series(range(start_row, start_row + len(chunk)), index=chunk.index).loc[frame.index].astype("int64")
    counts["den_rows_valid_before_dedup"] += len(frame)
    return frame[OUTPUT]


def ingest(paths: list[Path], output_dir: Path, database: Path, report_path: Path, chunk_size: int = 100_000) -> dict:
    if not paths:
        raise ValueError("Provide July, August, and September 2026 monthly CSV/ZIP files")
    if any(not p.is_file() for p in paths):
        raise FileNotFoundError([str(p) for p in paths if not p.is_file()])
    official_source_match, source_origins = official_prezip_origin(paths)
    output_dir.mkdir(parents=True, exist_ok=True)
    database.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    counts: Counter = Counter()
    per_file: dict[str, dict[str, int]] = {}
    headers: dict[str, list[str]] = {}
    checksums = {}
    seen: set[tuple] = set()
    keys_seen: set[tuple] = set()
    writer = None
    output = output_dir / "den_departures_2026_q3.parquet"
    try:
        for path in paths:
            file_counts: Counter = Counter()
            digest = hashlib.sha256()
            with path.open("rb") as binary:
                for block in iter(lambda: binary.read(1024 * 1024), b""):
                    digest.update(block)
            checksums[path.name] = digest.hexdigest()
            for stream in source(path):
                for index, chunk in enumerate(pd.read_csv(stream, dtype=str, keep_default_na=False, chunksize=chunk_size, low_memory=False)):
                    if path.name not in headers:
                        headers[path.name] = list(chunk.columns)
                    mapping = header_map(list(chunk.columns))
                    frame = transform(chunk, mapping, path, index * chunk_size + 2, file_counts)
                    if frame.empty:
                        continue
                    # Exact duplicate source records are excluded; identity collisions remain visible.
                    deduped = []
                    for row in frame.itertuples(index=False, name=None):
                        record = tuple(None if pd.isna(value) else value for value in row[:12])
                        key = tuple(record[OUTPUT.index(field)] for field in KEY)
                        if record in seen:
                            file_counts["excluded_exact_duplicates"] += 1
                            deduped.append(False)
                            continue
                        seen.add(record)
                        if key in keys_seen:
                            file_counts["identity_collisions_retained"] += 1
                        keys_seen.add(key)
                        deduped.append(True)
                    frame = frame.loc[deduped]
                    file_counts["processed_rows"] += len(frame)
                    file_counts["cancelled_rows"] += int(frame["cancelled"].sum())
                    file_counts["diverted_rows"] += int(frame["diverted"].sum())
                    file_counts["missing_delay_rows"] += int(frame["departure_delay_minutes"].isna().sum())
                    file_counts["model_eligible_rows"] += int(frame["model_eligible"].sum())
                    if frame.empty:
                        continue
                    table = pa.Table.from_pandas(frame, preserve_index=False)
                    if writer is None:
                        writer = pq.ParquetWriter(output, table.schema, compression="zstd")
                    writer.write_table(table)
            per_file[path.name] = {name: file_counts[name] for name in COUNT_FIELDS}
            counts.update(file_counts)
    finally:
        if writer is not None:
            writer.close()
    if writer is None:
        raise ValueError("No valid DEN rows found; no Parquet or database created")
    con = duckdb.connect(str(database))
    try:
        con.execute("CREATE OR REPLACE TABLE den_departures AS SELECT * FROM read_parquet(?)", [str(output)])
        months = con.execute("SELECT DISTINCT EXTRACT(MONTH FROM flight_date)::INTEGER FROM den_departures ORDER BY 1").fetchall()
        by_month = {str(month): count for month, count in con.execute("SELECT EXTRACT(MONTH FROM flight_date)::INTEGER, COUNT(*) FROM den_departures GROUP BY 1 ORDER BY 1").fetchall()}
        observed, non_den = con.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE origin <> 'DEN' OR origin IS NULL) FROM den_departures").fetchone()
        date_bounds = con.execute("SELECT MIN(flight_date), MAX(flight_date) FROM den_departures").fetchone()
        delay = con.execute("SELECT MIN(departure_delay_minutes), MAX(departure_delay_minutes) FROM den_departures WHERE departure_delay_minutes IS NOT NULL").fetchone()
        distribution = con.execute("SELECT COUNT(departure_delay_minutes), COUNT(*) FILTER (WHERE departure_delay_minutes < 0), QUANTILE_CONT(departure_delay_minutes, 0.5), QUANTILE_CONT(departure_delay_minutes, 0.9), QUANTILE_CONT(departure_delay_minutes, 0.99) FROM den_departures").fetchone()
        missing_distance = con.execute("SELECT COUNT(*) FILTER (WHERE distance_miles IS NULL) FROM den_departures").fetchone()[0]
    finally:
        con.close()
    checks = {
        "all_rows_den": non_den == 0,
        "date_range_valid": START <= date_bounds[0] <= date_bounds[1] <= END,
        "row_count_matches": observed == counts["processed_rows"],
        "source_rows_reconciled": counts["source_rows"] == sum(counts[name] for name in ("processed_rows", "excluded_non_den", "excluded_invalid_or_outside_date", "excluded_invalid_identity_or_time", "excluded_invalid_cancelled", "excluded_invalid_diverted", "excluded_exact_duplicates")),
        "all_three_months_present": {m[0] for m in months} == set(MONTHS),
        "no_identity_collisions": counts["identity_collisions_retained"] == 0,
    }
    report = {"source": "BTS Reporting Carrier On-Time Performance", "period": "2026-07-01 through 2026-09-30", "inputs": [str(p) for p in paths], "source_origins": source_origins, "official_prezip_identity_match": official_source_match, "sha256": checksums, "headers": headers, "counts": {name: counts[name] for name in COUNT_FIELDS}, "per_file_counts": per_file, "processed_by_month": by_month, "date_bounds": [str(value) for value in date_bounds], "missing_distance_rows": missing_distance, "delay_distribution_minutes": {"non_null": distribution[0], "early_departures": distribution[1], "min": delay[0], "median": distribution[2], "p90": distribution[3], "p99": distribution[4], "max": delay[1]}, "checks": checks, "validation_failures": [name for name, passed in checks.items() if not passed], "validation_gate_passed": all(checks.values()), "real_data_gate_passed": all(checks.values()) and official_source_match}
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", help="Monthly Reporting Carrier CSV/ZIP files")
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--database", type=Path, default=Path("data/airflow.duckdb"))
    parser.add_argument("--report", type=Path, default=Path("data/validation_report.json"))
    args = parser.parse_args()
    print(json.dumps(ingest(args.files, args.output_dir, args.database, args.report), indent=2))


if __name__ == "__main__":
    main()
