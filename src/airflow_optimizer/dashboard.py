"""Read-only dashboard adapters for the bundled DEN data and frozen artifacts."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import pickle

import duckdb
import pandas as pd
import streamlit as st

from .analytics import compute_tables
from .optimize import load_day
from .train import load_split

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "artifacts/phase5/den_departures.parquet"
MODEL = ROOT / "artifacts/phase3"
SCENARIOS = ROOT / "artifacts/phase4/2026-08-05/comparison.csv"


def require(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing dashboard artifact: {path.name}. Restore it from the project repository.")
    return path


@contextmanager
def connection(path=DATA):
    with duckdb.connect() as db:
        db.read_parquet(str(require(path))).create_view("den_departures")
        yield db


@st.cache_data
def overview():
    with connection() as db:
        tables = compute_tables(db)
    if tables["daily"].empty:
        raise ValueError("No reported flights in the dashboard dataset.")
    return tables


@st.cache_data
def days():
    with connection() as db:
        return [r[0] for r in db.execute(
            "SELECT DISTINCT scheduled_departure_local::DATE FROM den_departures ORDER BY 1"
        ).fetchall()]


@st.cache_data
def schedule(day):
    with connection() as db:
        return load_day(db, day)


def _load_frozen_model():
    """Verify the fixed artifact before deserializing the same bytes; no input path."""
    manifest = json.loads(require(ROOT / "artifacts/deployment_manifest.json").read_text())
    try:
        expected = manifest["files"]["artifacts/phase3/model.pkl"]
        expected_size, expected_hash = expected["bytes"], expected["sha256"]
    except (KeyError, TypeError) as exc:
        raise ValueError("The approved model manifest is invalid.") from exc
    raw = require(MODEL / "model.pkl").read_bytes()
    if len(raw) != expected_size or hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError("Frozen model checksum mismatch. Restore the trusted repository artifact.")
    return pickle.loads(raw)


@st.cache_data
def diagnostics():
    report = json.loads(require(MODEL / "metrics.json").read_text())
    baseline = json.loads(require(DATA.parent / "september_baselines.json").read_text())
    model = _load_frozen_model()
    with connection() as db:
        x, y = load_split(db, "test")
    if x.empty:
        raise ValueError("September contains no eligible flights.")
    return report, baseline, y, model.predict(x)


@st.cache_data
def scenarios():
    return pd.read_csv(require(SCENARIOS))
