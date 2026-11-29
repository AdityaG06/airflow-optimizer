"""One-day DEN planning simulator. All times are local scheduled times."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import json
import math
from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go
from ortools.sat.python import cp_model

SLOTS = range(48)
IDENTITY = ["source_file", "source_row"]


@dataclass(frozen=True)
class Settings:
    capacity: int
    shift: int = 30
    penalty: int = 1
    mode: str = "soft"
    seconds: float = 10

    def __post_init__(self):
        if any(type(x) is not int or x < 0 for x in (self.capacity, self.shift, self.penalty)):
            raise ValueError("capacity, shift and penalty must be nonnegative integers")
        if self.shift not in (0, 30, 60) or self.mode not in ("soft", "hard"):
            raise ValueError("Expected shift 0/30/60 and mode soft/hard")
        if not math.isfinite(self.seconds) or self.seconds <= 0:
            raise ValueError("Expected a positive, finite time limit")


def load_day(connection, day):
    """Select by scheduled civil date, including next-day midnight from BTS 2400."""
    return connection.execute("""
        SELECT source_file, source_row, flight_date, airline, flight_number, origin,
               destination, scheduled_departure_hhmm, scheduled_departure_local
        FROM den_departures
        WHERE origin = 'DEN' AND scheduled_departure_local >= ? AND scheduled_departure_local < ?
        ORDER BY scheduled_departure_local, source_file, source_row
    """, [day, day + timedelta(days=1)]).df()


def choices(minute, bound):
    original = minute // 30
    return {slot: (minute if slot == original else slot * 30 + 15) for slot in SLOTS
            if slot == original or abs(slot * 30 + 15 - minute) <= bound}


def metrics(minutes, assigned, cfg):
    counts = Counter(t // 30 for t in assigned)
    loads = [counts[s] for s in SLOTS]
    excess = [max(0, n - cfg.capacity) for n in loads]
    shifts = [abs(a-b) for a, b in zip(minutes, assigned, strict=True)]
    total = sum(shifts)
    moved = sum(d > 0 for d in shifts)
    n = len(minutes)
    congestion = sum(e*e for e in excess)
    objective = congestion + cfg.penalty * total if cfg.mode == "soft" else total
    feasible = cfg.mode == "soft" or not any(excess)
    return dict(flights=n, peak=max(loads), mean_load=n/48, moved=moved, moved_pct=100*moved/n,
                mean_shift=total/n, total_shift=total, max_shift=max(shifts),
                overloaded_slots=sum(e > 0 for e in excess), overload_flights=sum(excess),
                congestion=congestion, objective=objective if feasible else None,
                feasible=feasible, loads=loads)


def solve(flights, cfg):
    times = flights.scheduled_departure_local
    if (flights.empty or times.isna().any() or times.dt.normalize().nunique() != 1
            or flights[IDENTITY].isna().any().any() or flights.duplicated(IDENTITY).any()):
        raise ValueError("Expected unique identified scheduled flights on one local civil day")
    minutes = (60*times.dt.hour + times.dt.minute).tolist()
    baseline = metrics(minutes, minutes, cfg)
    model = cp_model.CpModel()
    # Identical scheduled minutes imply identical options and costs. Integer flows
    # count those interchangeable flights; the solution is expanded to the input IDs.
    groups = defaultdict(list)
    for index, minute in enumerate(minutes):
        groups[minute].append(index)
    routes = {}
    incoming = defaultdict(list)
    upper = Counter()
    shift_terms = []
    for minute, indices in groups.items():
        size = len(indices)
        routes[minute] = []
        for slot, assigned in choices(minute, cfg.shift).items():
            flow = model.new_int_var(0, size, f"from{minute}to{slot}")
            routes[minute].append((assigned, flow))
            incoming[slot].append(flow)
            upper[slot] += size
            shift_terms.append(abs(assigned-minute)*flow)
        model.add(sum(flow for _, flow in routes[minute]) == size)

    costs = []
    for slot in SLOTS:
        load = sum(incoming[slot])
        if cfg.mode == "hard":
            model.add(load <= cfg.capacity)
        elif upper[slot] > cfg.capacity:
            # At integer x = load - capacity, max(0, (2k-1)x-k(k-1))
            # over k=1..upper-capacity equals max(0,x)^2 exactly.
            top = upper[slot] - cfg.capacity
            cost = model.new_int_var(0, top*top, f"cost{slot}")
            lines = [(2*k-1)*(load-cfg.capacity)-k*(k-1) for k in range(1, top+1)]
            model.add_max_equality(cost, [0, *lines])
            costs.append(cost)
    weight = cfg.penalty if cfg.mode == "soft" else 1
    model.minimize(sum(costs) + weight * sum(shift_terms))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = cfg.seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    solver.parameters.linearization_level = 2
    status = solver.solve(model)
    report = dict(date=str(times.iloc[0].date()), settings=asdict(cfg), status=solver.status_name(status),
                  runtime_seconds=solver.wall_time, baseline=baseline, optimized=None)
    if status == cp_model.MODEL_INVALID:
        raise ValueError(model.validate() or "CP-SAT reported MODEL_INVALID")
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return report, None

    assigned = [-1]*len(minutes)
    for minute, indices in groups.items():
        selected = [t for t, flow in routes[minute] for _ in range(solver.value(flow))]
        for i, t in zip(indices, selected, strict=True):
            assigned[i] = t
    optimized = metrics(minutes, assigned, cfg)
    if (any(t not in choices(m, cfg.shift).values() for m,t in zip(minutes, assigned))
            or optimized["objective"] != round(solver.objective_value)):
        raise RuntimeError("Assignment failed independent objective or feasibility check")
    report.update(optimized=optimized, best_bound=solver.best_objective_bound)
    result = flights.copy()
    result["original_slot"] = [m//30 for m in minutes]
    result["assigned_slot"] = [t//30 for t in assigned]
    result["assigned_local"] = times.dt.normalize() + pd.to_timedelta(assigned, unit="m")
    result["adjustment_minutes"] = [t-m for m,t in zip(minutes, assigned)]
    return report, result


def export(report, assignments, folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    path = folder / "assignments.csv"
    if assignments is None:
        path.unlink(missing_ok=True)
    else:
        assignments.to_csv(path, index=False)
    slot_figure(report).write_html(folder / "loads.html", include_plotlyjs="cdn", div_id="slot-loads")


def slot_figure(report):
    fig = go.Figure()
    starts = [f"{s//2:02}:{30*(s%2):02}" for s in SLOTS]
    for key, label in [("baseline", "Original"), ("optimized", "Assigned")]:
        if report[key] is not None:
            fig.add_bar(name=label, x=starts, y=report[key]["loads"])
    fig.add_hline(y=report["settings"]["capacity"], annotation_text="Planning capacity")
    fig.update_layout(title=f"DEN scheduled departures · {report['date']} · {report['status']}",
                      xaxis_title="Local slot start", yaxis_title="Reported scheduled flights",
                      xaxis_type="category", xaxis_dtick=4, barmode="group")
    return fig


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", type=date.fromisoformat, default=date(2026,8,5))
    p.add_argument("--database", type=Path, default=Path("data/airflow.duckdb"))
    p.add_argument("--output", type=Path, default=Path("outputs/phase4"))
    p.add_argument("--demo", action="store_true", help="Run the fixed scenario comparison")
    p.add_argument("--capacity", type=int, default=40)
    p.add_argument("--shift", type=int, choices=[0,30,60], default=30)
    p.add_argument("--penalty", type=int, default=1)
    p.add_argument("--mode", choices=["hard","soft"], default="soft")
    p.add_argument("--seconds", type=float, default=10)
    args = p.parse_args()
    with duckdb.connect(str(args.database), read_only=True) as con:
        flights = load_day(con, args.date)
    configs = {"custom": Settings(args.capacity,args.shift,args.penalty,args.mode,args.seconds)}
    if args.demo:
        configs = {name: Settings(cap,30,penalty,mode,args.seconds) for name,cap,penalty,mode in [
            ("loose",80,1,"soft"), ("congested",40,1,"soft"), ("higher_penalty",40,3,"soft"),
            ("hard_feasible",55,1,"hard"), ("hard_infeasible",15,1,"hard")]}
    root = args.output / str(args.date)
    rows = []
    for name, cfg in configs.items():
        report, assignments = solve(flights, cfg)
        export(report, assignments, root / name)
        for schedule in ("baseline","optimized"):
            value = report[schedule]
            rows.append(dict(scenario=name, schedule=schedule, mode=cfg.mode, capacity=cfg.capacity,
                             shift=cfg.shift, penalty=cfg.penalty, status=report["status"],
                             seconds=report["runtime_seconds"],
                             **{k:v for k,v in (value or {}).items() if k != "loads"}))
    comparison = pd.DataFrame(rows)
    comparison.to_csv(root / ("comparison.csv" if args.demo else "custom.csv"), index=False)
    print(comparison.to_string(index=False))


if __name__ == "__main__":
    main()
