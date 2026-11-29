from datetime import date
from itertools import product

import duckdb
import pandas as pd
import pytest

from airflow_optimizer.optimize import Settings, choices, load_day, solve


def flights(minutes):
    return pd.DataFrame({"source_file": "day.csv", "source_row": range(2, 2+len(minutes)),
                         "scheduled_departure_local": pd.Timestamp("2026-08-05") +
                         pd.to_timedelta(minutes, unit="min")})


@pytest.mark.parametrize("mode", ["hard", "soft"])
def test_exact_objective_and_identity(mode):
    # 3 flights at 00:29. Moving one to 00:45 costs 16 minutes.
    # At capacity 2 the hard problem must move one; with lambda=1 soft pays 1 instead.
    minutes = [29,29,29]
    cfg = Settings(2,30,1,mode)
    src = flights(minutes)
    r, a = solve(src,cfg)
    assert r["status"] == "OPTIMAL"
    assert list(a.source_row) == list(src.source_row) and a.source_row.is_unique
    assert len(a) == sum(r["optimized"]["loads"]) == 3
    assert (a.adjustment_minutes.abs() <= 30).all()
    assert ((a.assigned_local - a.scheduled_departure_local).dt.total_seconds()/60 ==
            a.adjustment_minutes).all()
    if mode == "hard":
        assert r["optimized"]["peak"] <= 2
        assert r["baseline"]["objective"] is None
        assert r["optimized"]["objective"] == 16
    else:
        assert r["optimized"]["objective"] == r["baseline"]["objective"] == 1


def test_soft_optimum_matches_exhaustive_search():
    minutes = [29]*5 + [59]*2
    r, assigned = solve(flights(minutes), Settings(1,30,0))
    possible = [[m] + [t for t in (15,45,75) if t//30 != m//30 and abs(t-m)<=30]
                for m in minutes]

    def cost(times):
        return sum(max(0, sum(t//30 == s for t in times)-1)**2 for s in range(3))

    assert r["baseline"]["objective"] == cost(minutes) == 17
    assert r["optimized"]["objective"] == min(map(cost, product(*possible))) == 6
    assert r["optimized"]["congestion"] == cost(assigned.assigned_local.dt.hour*60 +
                                                assigned.assigned_local.dt.minute)


def test_midnight_and_bounds():
    assert choices(0,30) == {0:0}
    assert choices(29,30) == {0:29,1:45}
    assert choices(1439,60) == {46:1395,47:1439}
    # A 2400 record belongs to the following civil day's demand but keeps its BTS date.
    source = flights([0,1439])
    source = source.assign(flight_date=date(2026,8,4), origin="DEN", destination="SFO",
                           airline="UA", flight_number="1", scheduled_departure_hhmm=[2400,2359])
    with duckdb.connect() as db:
        db.register("den_departures",source)
        assert len(load_day(db,date(2026,8,5))) == 2
        assert load_day(db,date(2026,8,4)).empty


def test_zero_shift_and_infeasible():
    src = flights([0,29,30,1439])
    r, a = solve(src,Settings(1,0))
    assert r["optimized"] == r["baseline"]
    assert a.assigned_local.equals(src.scheduled_departure_local)
    r, a = solve(src,Settings(1,0,mode="hard"))
    assert r["status"] == "INFEASIBLE" and r["optimized"] is None and a is None
    with pytest.raises(ValueError):
        solve(pd.concat([src,src]),Settings(1))


@pytest.mark.parametrize(("weight", "objective"), [(1, 97), (2, 100)])
def test_positive_disruption_tradeoff(weight, objective):
    # Moving k to slot 1 costs (10-k)_+^2 + (k-1)_+^2 + 16*weight*k.
    r, _ = solve(flights([29]*11), Settings(1, 30, weight))
    assert r["baseline"]["objective"] == 100
    assert r["optimized"]["objective"] == objective
    assert r["optimized"]["objective"] == r["optimized"]["congestion"] + weight*r["optimized"]["total_shift"]
