# AirFlow Optimizer

**Flight delay analytics and constrained departure scheduling for Denver International Airport (DEN).**

**[Open the live dashboard](https://airflow-optimizer-den.streamlit.app/)**

An end-to-end Python project that turns Bureau of Transportation Statistics (BTS) flight records into validated data, Structured Query Language (SQL) analysis, a chronological prediction experiment, and an interactive scheduling simulator. The four-page Streamlit dashboard connects these methods in one application.

**Python · DuckDB SQL · Parquet · scikit-learn · OR-Tools · Plotly · Streamlit**

![Schedule Optimizer: scenario controls beside the original and assigned slot loads](docs/screenshots/optimizer.png)

## Results at a glance

| Evidence | Result | Interpretation |
|---|---|---|
| Historical dataset | **85,083** reported DEN departures, July–September 2026 | Reporting-carrier records; not every airport operation |
| On-time departures | **70.09%** of 84,027 delay-eligible flights | Departure delay below 15 minutes; excludes cancellations and diversions |
| September prediction | **18.56 min MAE**, **47.04 min RMSE**, 26,878 flights | Mean absolute error (MAE); root mean squared error (RMSE) |
| August 5 schedule simulation | Peak **76 → 51** flights per half-hour; **46** moved; **793** adjustment minutes | Soft capacity 40, maximum adjustment 30 minutes, disruption weight 1 |

The scheduling result is a hypothetical redistribution of demand. It does **not** establish real-world delay reductions, operational feasibility, or financial savings.

## Explore the dashboard

| Page | Purpose |
|---|---|
| Airport Overview | Scheduled traffic, delay distribution, airline performance, and documented denominators |
| Delay Prediction | Baseline comparison, test errors, severe-delay limitations, and feature importance |
| Schedule Optimizer | Historical date and planning controls, solver status, original versus assigned loads, and detailed results |
| Business Impact | Congestion-versus-rescheduling tradeoffs under different capacity and disruption assumptions |

| Airport Overview | Delay Prediction |
|---|---|
| ![Historical departure briefing](docs/screenshots/overview.png) | ![Model evaluation report](docs/screenshots/prediction.png) |

[Business Impact screenshot](docs/screenshots/impact.png)

## Run locally

Use **Python 3.13**, matching the deployment target and saved-model verification environment. From the repository root:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python scripts/verify_deployment.py
python -m pytest -q
python -m streamlit run app.py
```

Open the local address printed by Streamlit, normally [localhost:8501](http://localhost:8501). For app-only installation, use `requirements.txt` instead of `requirements-dev.txt`.

The repository includes the derived dataset and frozen estimator. **Opening the app does not download BTS archives or train a model.** SQL summaries and frozen-model predictions are computed and cached from local artifacts. Scheduling runs only when the user clicks **Run Optimization**. No external service credentials or cloud secrets are required.

## Architecture

```mermaid
flowchart LR
    A[Official BTS monthly flight archives] --> B[Chunked ingestion and validation]
    B --> C[Parquet + local DuckDB]
    C --> D[DuckDB SQL analytics]
    C --> E[July training / August selection / September test]
    C --> F[Scheduled-flight CP-SAT simulation]
    D --> G[Streamlit + Plotly]
    E --> H[Frozen model and evaluation artifacts]
    H --> G
    F --> G
```

The diagram describes the offline pipeline. Deployment reads the bundled Parquet into an in-memory DuckDB view; it does not need the local ingestion database. Predictions and observed delays do not enter the optimizer's objective.

```text
app.py                          Four-page dashboard
src/airflow_optimizer/
  ingest.py                     Flight archive parsing, validation and lineage
  analytics.py                  Principal SQL aggregations and chart builders
  features.py, train.py         Allowed predictors and chronological evaluation
  optimize.py                   CP-SAT assignment, constraints and verification
  dashboard.py, presentation.py Artifact adapters and reusable visual system
artifacts/
  phase3/                       Frozen estimator, feature schema and metrics
  phase4/                       Validated August 5 scenario records
  phase5/                       Deployment Parquet and September baseline scores
  provenance/                   Source identities, hashes and validation evidence
  deployment_manifest.json      Required runtime artifact hashes
scripts/verify_deployment.py    Checks artifacts, populations, predictions and scenarios
tests/                          Ingestion, analytics, model, solver and dashboard tests
```

## Data provenance and validation

Source: BTS **Reporting Carrier On-Time Performance**, monthly flight-level files for July, August and September 2026. The original download location is the [BTS PREZIP directory](https://www.transtats.bts.gov/PREZIP/); exact source URLs, local archive SHA-256 hashes, headers and exclusion counts are recorded in the [provenance record](artifacts/provenance/bts_2026_q3.json).

| Month | Source rows | Reported DEN departures | Modeling-eligible flights |
|---|---:|---:|---:|
| July 2026 | 631,970 | 29,503 | 29,073 |
| August 2026 | 608,389 | 28,557 | 28,076 |
| September 2026 | 570,266 | 27,023 | 26,878 |
| **Total** | **1,810,625** | **85,083** | **84,027** |

The validated run excluded 1,725,542 non-DEN rows. It reported no invalid identity/time/status rows, exact duplicates, or identity collisions. The retained dataset includes 652 cancellations, 404 diversions and 622 missing departure delays. Status and missingness counts can overlap; they should not be subtracted independently to derive the eligible population.

Canceled and diverted records remain available for scheduled-demand and status-rate calculations. Delay metrics and prediction labels use non-canceled, non-diverted records with a reported delay. Negative delays mean early departures. `2400` is parsed as the next civil day's midnight while retaining the BTS service date.

The bundled derived Parquet is 1,026,585 bytes, with SHA-256 `54f5093babf6d8b30919ea92e2ef4a30c066673c47eb5f87a90b511c28d1388b`. Raw ZIPs, the local DuckDB file and generated validation reports are excluded from Git. [Detailed ingestion and reproduction instructions](docs/methods.md).

## Prediction experiment

Target: **signed departure delay in minutes**. All methods fit July's 29,073 eligible flights; August's 28,076 flights select the approach by MAE. The selected July fit is then evaluated on September's 26,878 flights. The September baselines were scored afterward, without changing selection.

| Approach | August MAE | August RMSE | September MAE | September RMSE |
|---|---:|---:|---:|---:|
| July global median | 29.75 | 74.20 | 19.42 | 48.84 |
| July median by scheduled hour | 28.00 | **71.24** | 19.27 | 47.10 |
| **Histogram Gradient Boosting** | **27.51** | 71.29 | **18.56** | **47.04** |

Errors are minutes. The seven predictors are airline, destination, distance, scheduled hour, scheduled minute, service day of week and month. Preprocessing fits July only and handles unseen categories. Actual operations, status flags, weather, delay causes, aggregate delay statistics and same-day demand are excluded.

The model's improvement over the hourly baseline is modest. For the 2,075 September flights delayed at least 60 minutes, MAE is **117.45 minutes**. Original signed targets and extreme delays were retained. This is historical prediction using scheduled fields, not a verified 24-hour-ahead forecast.

## Scheduling method

Google OR-Tools' **Constraint Programming–Satisfiability solver (CP-SAT)** assigns every selected flight to its original time or an allowed nearby same-day slot midpoint. It uses 48 half-hour slots, configurable capacity, and a maximum adjustment of 0, 30 or 60 minutes.

- **Soft capacity:** minimize squared slot overload **Q** plus disruption weight **λ** times total adjustment minutes **D**: `Q + λD`.
- **Hard capacity:** require every slot to stay within capacity and minimize `D`.
- Returned assignments are checked against allowed times and independently recomputed metrics. The solver uses a deterministic seed and one worker, with a 10-second search limit by default.

At capacity 40, increasing λ from 1 to 3 reduces total adjustment from **793 to 181 minutes**, while assigned peak increases from **51 to 64**. A separate hard-capacity-55 scenario reaches peak 55; hard capacity 15 is infeasible for the 902-flight day. These capacity scenarios are assumptions, not measured runway capabilities. [Full formulation and scenario table](docs/methods.md#phase-4--constrained-departure-scheduling).

## Limits and next validation steps

- Three months at one airport provide limited evidence of generalization. Month is constant in July training, so the experiment cannot learn a month effect.
- Final BTS historical records do not establish which schedule was available 24 hours before departure. Modeling eligibility is determined retrospectively.
- The simulator omits runway separation, weather, gates, aircraft and crew rotations, airspace and network connections. It is a planning demonstration, not a live operational decision system.
- Demand–delay associations and feature importance are not causal evidence. Simulated congestion points cannot be converted into promised delay or monetary savings.
- The fixed trusted model pickle is checked against the approved SHA-256 manifest before dashboard loading. Do not replace it with an untrusted file; a checksum does not authenticate a jointly edited manifest and model.

## Deployment and verification

Streamlit Community Cloud entrypoint: **`app.py`**, repository root, **Python 3.13**. All 43 runtime dependency versions are pinned in `requirements.txt`; four development-only packages are separate. The November 29, 2026 remediation candidate passed 24 tests and reproduced the metrics and scheduling scenario above. Known-advisory scans returned zero production or development advisories at that time; see `SECURITY.md` for retained static-analysis findings and trust limitations. The bundle is small enough for regular Git and does not require Git Large File Storage (LFS).

[Deployment runbook](docs/deployment.md) · [Security and artifact trust](SECURITY.md) · [Detailed methods and offline commands](docs/methods.md)

The public dashboard runs on Streamlit Community Cloud and was verified on November 30, 2026. No sign-in is required to explore the application.
