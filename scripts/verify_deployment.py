"""Verify the bundled release without downloading data or fitting an estimator."""
from datetime import date
import hashlib
import json
from pathlib import Path
import pickle
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import duckdb
from airflow_optimizer.optimize import Settings, load_day, solve
from airflow_optimizer.train import load_split, scores


def verify(root=ROOT):
    manifest = json.loads((root / "artifacts/deployment_manifest.json").read_text())
    for name, expected in manifest["files"].items():
        raw = (root / name).read_bytes()
        if len(raw) != expected["bytes"] or hashlib.sha256(raw).hexdigest() != expected["sha256"]:
            raise ValueError(f"Deployment artifact mismatch: {name}")
    with duckdb.connect() as db:
        db.read_parquet(str(root / "artifacts/phase5/den_departures.parquet")).create_view("den_departures")
        n = db.execute("SELECT COUNT(*) FROM den_departures").fetchone()[0]
        if n != manifest["dataset_rows"]:
            raise ValueError(f"Unexpected dataset row count: {n}")
        monthly = {str(m): count for m, count in db.execute("""
            SELECT MONTH(flight_date), COUNT(*) FROM den_departures
            WHERE model_eligible GROUP BY 1 ORDER BY 1
        """).fetchall()}
        if monthly != manifest["eligible_by_month"]:
            raise ValueError(f"Unexpected modeling populations: {monthly}")
        # Only load the locally bundled, hash-verified pickle. No uploads are accepted.
        with (root / "artifacts/phase3/model.pkl").open("rb") as stream:
            model = pickle.load(stream)
        x, y = load_split(db, "test")
        measured = scores(y, model.predict(x))
        report = json.loads((root / "artifacts/phase3/metrics.json").read_text())
        expected = report["test"][report["selected"]]
        for group in ("all", "delay_ge_60"):
            for key in ("n", "mae", "rmse"):
                if abs(measured[group][key] - expected[group][key]) > 1e-8:
                    raise ValueError(f"Frozen-model metric mismatch: {group}.{key}")
        day = load_day(db, date(2026, 8, 5))
        result, _ = solve(day, Settings(capacity=40, shift=30, penalty=1, mode="soft"))
        wanted = {"peak": 51, "moved": 46, "total_shift": 793}
        if result["status"] != "OPTIMAL" or result["baseline"]["peak"] != 76:
            raise ValueError("Validated soft scenario did not reproduce")
        if any(result["optimized"][key] != value for key, value in wanted.items()):
            raise ValueError("Soft scenario metrics changed")
        hard, _ = solve(day, Settings(capacity=15, mode="hard"))
        if hard["status"] != "INFEASIBLE":
            raise ValueError("Expected hard-capacity infeasibility")
    return {"artifact_hashes": "PASS", "dataset_rows": n, "eligible_by_month": monthly,
            "september_frozen_model": measured, "soft_scenario": {
                "status": result["status"], "original_peak": 76, **wanted},
            "hard_capacity_15": hard["status"]}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, allow_nan=False))
