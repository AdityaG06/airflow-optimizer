# Local data directory

Create `data/raw/` and place the three official 2026 monthly BTS Reporting Carrier ZIPs there. The ingestion command creates `data/processed/`, a DuckDB database, and a validation JSON report. Raw and generated files are ignored by Git; this README is the only tracked file needed in `data/`.
