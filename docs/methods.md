# AirFlow Optimizer

Denver Airport Delay Analytics & Departure Schedule Optimization. The repository currently contains **Phase 1** real-data ingestion and validation, **Phase 2** SQL analytics and exploratory charts, **Phase 3** scheduled-flight delay prediction, **Phase 4** constrained schedule simulation, and the **Phase 5** interactive dashboard.

## Interactive dashboard

Run the four-page Streamlit app from the repository root with Python 3.13 and the project virtual environment.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Open [the local dashboard](http://127.0.0.1:8501). Airport overview uses the Phase 2 DuckDB aggregations. Delay prediction loads the frozen July estimator and saved evaluation metrics. Both pages build native Plotly charts in memory. Schedule optimizer runs CP-SAT on click and displays results for the current settings. Business impact compares the five validated August 5 scenarios.

The checked-in `artifacts/phase5/den_departures.parquet` is a 1 MB copy of the verified, derived Phase 1 dataset (SHA-256 `54f5093babf6d8b30919ea92e2ef4a30c066673c47eb5f87a90b511c28d1388b`). The app needs this file, the saved model and metrics, the supplemental September baseline scores and the Phase 4 comparison CSV. A fresh checkout can open every page directly. Derived data and prediction diagnostics are cached in Streamlit. Restart the server or clear its cache after replacing artifacts.

| Observed performance | Hypothetical schedule comparison |
|---|---|
| ![Airport overview](screenshots/overview.png) | ![Schedule optimizer](screenshots/optimizer.png) |

[Delay prediction screenshot](screenshots/prediction.png) · [Business impact screenshot](screenshots/impact.png)

### Dashboard presentation

The current interface uses charcoal slate, muted steel blue for historical data and sage for assigned schedules. The optimizer uses a control column beside the slot-load comparison. Typography, metric definitions and chart styling are centralized in `src/airflow_optimizer/presentation.py`. Browser screenshots were captured at 1440 × 900; see [the current screenshots](screenshots/optimizer.png).

## Data source and coverage

Download the **Reporting Carrier On-Time Performance (1987–present)** monthly flight-level ZIP files from the [official BTS field-selection page](https://www.transtats.bts.gov/DL_SelectFields.aspx?QO_fu146_anzr=b0-gvzr&gnoyr_VQ=FGJ). Choose **2026 July, August, and September**, one month per ZIP. The [public BTS PREZIP listing](https://transtats.bts.gov/PREZIP/) also lists files named:

```text
On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_7.zip
On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_8.zip
On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_9.zip
```

Save them to `data/raw/`. Do not use Marketing Carrier files or airport ranking summaries. For a custom field download, include at minimum `FlightDate`, `Reporting_Airline` (or `UniqueCarrier`), `Flight_Number_Reporting_Airline`, `Origin`, `Dest`, `CRSDepTime`, `DepDelay`, `Cancelled`, and `Diverted`; include `Distance` if available. The pipeline inspects and records the actual CSV headers. BTS reporting-carrier coverage does **not** represent every DEN operation.

## Run Phase 1

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
mkdir -p data/raw
PYTHONPATH=src .venv/bin/python -m airflow_optimizer.ingest data/raw/*2026_7.zip data/raw/*2026_8.zip data/raw/*2026_9.zip
PYTHONPATH=src .venv/bin/python -m pytest -q
```

The command writes `data/processed/den_departures_2026_q3.parquet`, `data/airflow.duckdb` with table `den_departures`, and `data/validation_report.json`. Raw and generated data are ignored by Git. For a custom CSV export, pass the three CSV paths instead. Local scheduled time is parsed without timezone conversion; `2400` becomes midnight of the following calendar day while `flight_date` remains the BTS service date.

The validation JSON includes actual source headers, input SHA-256 hashes, quarter totals, per-file source and exclusion counts, a delay distribution, individual checks, and an explicit `validation_failures` list. `validation_gate_passed` checks structure and counts. `real_data_gate_passed` additionally requires the three local files to match the current official BTS PREZIP names, byte sizes, and internal CSV names with valid ZIP CRCs. This is source-identity evidence, not a BTS-published cryptographic hash. A custom BTS field-selection export requires manual provenance review and will not automatically pass that gate.

## Cleaning and validation rules

- Read in chunks, count every source row, and retain only `Origin = DEN` and flight dates within July–September 2026.
- Exclude rows with missing carrier, flight number, destination, invalid scheduled time, or invalid cancellation/diversion flag. Record exclusion counts.
- Retain cancelled and diverted flights in the processed data. `model_eligible` is true only for non-cancelled, non-diverted rows with a departure delay; it is a later modeling selection flag, not a model feature.
- Remove exact duplicate records across files and chunks. Retain conflicting records with the same date/carrier/flight/origin/destination/scheduled-time key and report identity collisions for review.
- Preserve missing departure delays and distances as nulls. The report gives missing-delay counts and the observed delay range.
- Check the DEN filter, date bounds, processed row count, all three months present, and absence of identity collisions. `real_data_gate_passed` is only meaningful when the inputs are actual BTS downloads; synthetic test fixtures cannot establish data provenance.

## Verified Phase 1 run

The three official BTS PREZIP files were ingested on November 23, 2026. The local validation report records the actual CSV headers and SHA-256 digest of each ZIP. The run read **1,810,625** source rows, excluded **1,725,542** non-DEN rows, and retained **85,083** DEN departures: July **29,503**, August **28,557**, September **27,023**. There were no invalid identity/time/flag rows, exact duplicates, or identity collisions. The retained data include **652** cancellations, **404** diversions, and **622** missing departure-delay values; **84,027** rows meet the later modeling eligibility rule. These are reported records, not all airport operations. All Phase 1 validation checks passed.

The observed departure-delay range was **−22 to 4,380 minutes**. Extreme values remain in the data for later analysis rather than being silently clipped.

## Phase 2: SQL analytics and charts

```bash
PYTHONPATH=src .venv/bin/python -m airflow_optimizer.analytics
PYTHONPATH=src .venv/bin/python -m pytest -q
```

The analytics command requires the Phase 1 validation report's real-data gate to pass and checks its processed row count against DuckDB. It reads `den_departures` without modifying it and writes 12 SQL-derived CSV tables, `summary.json`, and five Plotly HTML charts to `outputs/phase2/`. Outputs are ignored by Git and reproducible with this command. The HTML charts use Plotly's CDN to stay small, so opening them requires an internet connection. The chart-building functions in `src/airflow_optimizer/analytics.py` can also be imported by the later dashboard.

### Metric definitions

| Metric | Numerator / value | Denominator or sample |
|---|---|---|
| Scheduled departures | Count of reported DEN records | All reported records, including cancellations and diversions |
| Cancellation and diversion rates | Records flagged cancelled or diverted | All reported scheduled departures |
| Signed delay mean, median, P90 | BTS `DepDelay`, including negative early departures | Non-cancelled, non-diverted records with non-null `DepDelay` |
| Nonnegative late minutes | `max(DepDelay, 0)` | Same delay-eligible records |
| On-time rate | Delay-eligible records with signed `DepDelay < 15` | All delay-eligible records |
| 30-minute slot demand | Scheduled records assigned using local scheduled departure timestamp | All reported scheduled records; this is a schedule count, not actual throughput |
| Observed slot and demand-category mean delay | Flight-weighted mean signed delay | Eligible flights within the slot or demand category |

Daily volume uses the BTS flight service date; hourly and 30-minute slots use parsed local scheduled time. A `2400` departure falls in the next civil day's midnight slot while retaining its BTS service date. The fixed demand categories are 0–9, 10–19, 20–29, and 30+ scheduled flights per 30-minute slot. Airline and destination tables include sample sizes, mean, median, P90, nonnegative late-minute mean, and on-time rate; matching binned distributions are also saved. Delay histogram tails below −30 and at or above 180 minutes are retained as separate bins.

### Verified July–September 2026 results

The real BTS run contains **85,083** reported scheduled DEN departures and **84,027** delay-eligible flights. Among eligible flights, **58,896** departed less than 15 minutes late (**70.09%**). Mean signed delay was **20.65 minutes**, median **1 minute**, P90 **67 minutes**, and mean nonnegative late minutes **22.92 minutes**. There were **652 cancellations (0.77%)** and **404 diversions (0.47%)**, both divided by all 85,083 reported scheduled records. These Phase 2 delay statistics exclude cancellations and diversions; the Phase 1 raw non-null delay distribution used a different denominator.

July, August, and September reported **29,503**, **28,557**, and **27,023** scheduled departures, respectively. September's eligible-flight on-time rate was **74.61%**, compared with **66.90%** in August. The 11:00–11:59 local hour had the most scheduled departures (**9,033** across the quarter), while the 19:00–19:59 hour had **7,491** and a higher observed mean signed delay (**43.39** versus **9.02** minutes). The busiest observed 30-minute slot had **76** scheduled records. These are descriptive associations, not evidence that slot demand causes delay.

The output tables reconcile to **85,083** scheduled records and **84,027** delay-eligible records across month, day, hour, weekday, airline, destination, slot, and demand-category groupings. These counts support later scenario construction, but a planning simulator must label its capacity and congestion cost as proxies rather than convert an observed association into promised delay savings. BTS reporting-carrier data do not cover every DEN operation, and different airline, route, time, or weather mixes can confound comparisons.

## Phase 3 — flight departure delay prediction

The model estimates signed BTS departure delay in minutes for DEN flights that ultimately operated without cancellation or diversion and have a reported target. Negative minutes represent early departures. Eligibility defines the labeled population retrospectively. BTS supplies final historical schedules, so the exact inputs available 24 hours before departure cannot be verified.

### Reproduce and use the model

From the repository root with the verified Phase 1 DuckDB file in place, run:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
OMP_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=2 PYTHONPATH=src .venv/bin/python -m airflow_optimizer.train
OMP_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=2 PYTHONPATH=src .venv/bin/python -m pytest -q
```

The command writes the July-fitted estimator, feature schema, frozen selection, full metrics and three Plotly HTML charts in `artifacts/phase3/`. The charts use Plotly's CDN. The actual-versus-predicted chart initially zooms to −30 through 250 minutes on each axis. Double-click to see the full data range. Prediction error is predicted minus actual delay in minutes.

For inference, load the project's trusted `model.pkl` using Python's `pickle.load` in the pinned scikit-learn environment. Pass `make_features(rows)` from `airflow_optimizer.features` to the estimator's `predict` method. The schema file lists the five required raw inputs and the seven model columns in order.

### Predictors and selection

The predictors are reporting airline, destination, distance in miles, scheduled local hour, scheduled minute, BTS service weekday (Monday = 0), and service month. The ingestion convention maps 2400 to hour zero, while the calendar features and splits use the BTS service date. Month is constant in July, so this experiment cannot learn a month effect. An explicit column projection excludes targets, status flags, actual operations, source identifiers, demand counts and aggregate statistics from the predictor matrix.

All three approaches fit July's 29,073 eligible records, including the original signed targets and extreme values. The global baseline predicts July's median. The hourly baseline predicts the July median for the scheduled hour and falls back to the global median for an unseen hour. The tree uses a July-fitted categorical encoder and histogram gradient boosting with absolute-error loss, 100 iterations, up to 15 leaves and seed 42. It handles unseen airlines and destinations, including MQ and PVD, through the estimator's missing-category routing. August MAE determines selection, with simpler baselines preferred in an exact tie. Only the selected July fit proceeds to the September holdout.

| Approach | August MAE | August RMSE | September MAE | September RMSE |
|---|---:|---:|---:|---:|
| Global median | 29.75 | 74.20 | 19.42 | 48.84 |
| Hour median | 28.00 | 71.24 | 19.27 | 47.10 |
| Histogram gradient boosting | **27.51** | 71.29 | **18.56** | **47.04** |

All errors are minutes. August contains 28,076 flights and September contains 26,878. The hourly median had the lowest August RMSE. The tree improved August MAE by 0.48 minutes over that baseline. Different monthly populations limit comparisons between August and September error levels.

Among flights with realized delays of at least 60 minutes, tree MAE / RMSE was **133.39 / 187.21 minutes** in August (3,897 flights) and **117.45 / 160.87 minutes** in September (2,075 flights). This retrospective subset quantifies errors on severe delays. Its membership becomes known after departure. RMSE gives large misses more weight. The model has limited information about disruptions, and three months at one airport provide limited evidence of generalization.

The importance chart measures mean increase in validation MAE after individually shuffling each predictor (3,000 August flights, five repetitions). Scheduled hour and reporting airline had the largest increases, 2.99 and 1.55 minutes. Correlated predictors can share information. The chart describes predictive dependence and does not establish operational causes.

A supplemental comparison after model selection scored the two July baselines on the same 26,878 September flights. Global-median MAE / RMSE was **19.42 / 48.84 minutes** and hourly-median MAE / RMSE was **19.27 / 47.10 minutes**. The previously selected model scored **18.56 / 47.04 minutes**.

## Phase 4 — constrained departure scheduling

Run a single hypothetical scenario or reproduce the five-way comparison from the project root.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
PYTHONPATH=src .venv/bin/python -m airflow_optimizer.optimize --date 2026-08-05 --capacity 40 --shift 30 --penalty 1 --mode soft
PYTHONPATH=src .venv/bin/python -m airflow_optimizer.optimize --date 2026-08-05 --demo --output artifacts/phase4
OMP_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=2 PYTHONPATH=src .venv/bin/python -m pytest -q
```

**Population and clock.** The simulator reads the validated DuckDB table by local scheduled civil date and includes every scheduled DEN record on that date, including flights later cancelled or diverted. For BTS 2400 it uses the next day's midnight timestamp while preserving the service date. These final historical schedules lack verified advance snapshots. Each output flight retains its source-file and row identity, service date, airline, number, route and original scheduled time. Assignments use only scheduled minutes. Observed or predicted delays do not enter the solver.

**Assignment.** Each of the 48 half-hour slots has the same user-configured planning capacity C. A flight can stay at its exact scheduled minute, or move to another same-day slot's midpoint (HH:15 or HH:45) when the absolute change from its exact scheduled time is at most 0, 30 or 60 minutes, as configured. For example, an 11:29 flight may move to 11:45 with a 30-minute limit, but an 11:00 flight cannot. With these representative times, assignments model aggregate demand within a slot. Several flights may share a representative minute.

**Cost.** For optimized load L in each slot, congestion Q is the sum of squared excesses, max(0, L−C)². Displacement D is the sum of absolute scheduled-minute adjustments. Soft mode minimizes Q + λD with a nonnegative integer weight λ in proxy points per minute. Hard mode requires L ≤ C in every slot and minimizes D alone. The baseline uses the same constraints and costs. A hard-infeasible baseline has no feasible objective. The reports still show its congestion and displacement. Number of overloaded slots counts affected slots, while total overload counts the aggregate number of flights above capacity. Average shift and percent moved use every selected flight. Mean load includes empty slots.

**Implementation.** Integer flows for each scheduled minute sum to the number of original flights at that minute. Incoming flows determine slot loads. For integer excess x = L−C, CP-SAT represents the squared positive excess exactly as the maximum of zero and the linear expressions (2k−1)x−k(k−1), over positive integers k up to the largest possible excess. The optimal flows expand to one assignment per source ID in input order. Flights sharing an original minute are interchangeable in this cost model. Each returned solution is checked against allowed times and its independently recomputed objective. A single worker and seed 42 give a repeatable search order. The default solver wall-time limit is 10 seconds per scenario; use `--seconds` to change it. OPTIMAL certifies the best objective, FEASIBLE gives an incumbent, INFEASIBLE proves no assignment, and UNKNOWN provides no assignment or infeasibility proof. Invalid models and input errors raise errors.

**August 5 example.** All four returned schedules assign the same 902 reported flights (18.79 per half-hour including empty slots). Original peak was 76. The two soft capacity-40 runs start at Q = 2,260, D = 0 and 102 excess flights across seven slots.

| Mode / capacity / weight | CP-SAT | Peak | Moved | D (min) | Q | Objective |
|---|---|---:|---:|---:|---:|---:|
| Soft / 80 / 1 | OPTIMAL | 76 | 0 | 0 | 0 | 0 |
| Soft / 40 / 1 | OPTIMAL | 51 | 46 | 793 | 481 | 1,274 |
| Soft / 40 / 3 | OPTIMAL | 64 | 12 | 181 | 1,540 | 2,083 |
| Hard / 55 | OPTIMAL | 55 | 29 | 481 | 0 | 481 |
| Hard / 15 | INFEASIBLE | — | — | — | — | — |

The weight-1 congested run reduces excess flights to 57 across eight slots. It spreads a smaller excess across more slots. Raising the weight to 3 leaves 90 excess flights but moves only 12 departures. The hard limit of 15 allows just 720 flights over a full day.

The committed comparison CSV and congested scenario assignment CSV retain the validated numerical evidence. Running the demo command generates solver wall times, baseline metrics, summary JSON, Plotly charts with shared axes, and a flight-level assignment CSV for each returned solution under `artifacts/phase4/2026-08-05/`. Charts load Plotly from its CDN. Planning capacities and squared-overload points are hypothetical. The simulator omits runway separation, airspace, gates, crew/aircraft rotations and network connections. Its cost changes quantify the modeled schedule trade-off and cannot establish actual delay savings, safety improvements or monetary savings.
