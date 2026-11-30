"""AirFlow Command Center — Streamlit presentation for verified DEN artifacts."""
from datetime import date
from pathlib import Path
import sys

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from airflow_optimizer import dashboard as data
from airflow_optimizer.analytics import build_charts
from airflow_optimizer.optimize import Settings, slot_figure, solve
from airflow_optimizer.train import prediction_figures
from airflow_optimizer.presentation import CSS, style_figure, BLUE, TEAL

st.set_page_config(page_title="AirFlow Command Center · DEN", layout="wide", initial_sidebar_state="expanded")

st.markdown(CSS, unsafe_allow_html=True)


def header(eyebrow, title, deck, context):
    st.markdown(
        f'<div class="af-header"><div class="af-header-main">'
        f'<div class="af-eyebrow">{eyebrow}</div><h1>{title}</h1>'
        f'<div class="af-deck">{deck}</div></div>'
        f'<div class="af-context">{context}</div></div>',
        unsafe_allow_html=True,
    )


def section(label):
    st.markdown(f'<div class="af-section">{label}</div>', unsafe_allow_html=True)


def plot(fig, heading, height=300, kind=None):
    if heading:
        st.markdown(f'<div class="af-chart-title">{heading}</div>', unsafe_allow_html=True)
    style_figure(fig, height, kind)
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False, "scrollZoom": False})


def metric_strip(items):
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.metric(label, value)


def overview():
    header("Observed / operational briefing", "Denver Departure Performance",
           "Historical departures and delays at Denver International Airport (DEN).", "July–September 2026")
    t = data.overview()
    k = t["kpis"].iloc[0]
    metric_strip([("Scheduled Departures", f"{k.scheduled_departures:,.0f}"),
           ("On-Time Departure Rate", f"{k.on_time_pct:.2f}%"),
           ("Mean Departure Delay", f"{k.avg_signed_delay_minutes:.2f} min"),
           ("Cancellation Rate", f"{k.cancellation_pct:.2f}%")])
    st.caption(f"Signed delay is minutes after schedule; negative values mean an early departure. On time means under 15 minutes late: {k.on_time_count:,.0f} of {k.delay_sample:,.0f} non-cancelled, non-diverted flights with a reported delay. Cancellation rate uses all {k.scheduled_departures:,.0f} records.")
    figs = build_charts(t)
    section("Departure demand")
    left, right = st.columns([2, 1], gap="large")
    with left:
        plot(figs["daily_volume"], "Daily scheduled departures", 280)
    with right:
        plot(figs["hourly_volume"], "Volume by scheduled hour", 280)
    section("Observed performance")
    left, right = st.columns([1.55, 1], gap="large")
    with left:
        plot(figs["delay_distribution"], "Signed departure delay distribution", 370, kind="distribution")
    with right:
        carriers = {"DL": "Delta", "OO": "SkyWest", "F9": "Frontier", "UA": "United", "AS": "Alaska",
                    "MQ": "Envoy", "G4": "Allegiant", "AA": "American", "WN": "Southwest", "B6": "JetBlue"}
        carrier_fig = figs["airline_on_time"]
        codes = list(carrier_fig.data[0].y)
        carrier_fig.update_yaxes(tickmode="array", tickvals=codes,
                                ticktext=[f"{carriers.get(code, code)} ({code})" for code in codes], title=None)
        plot(carrier_fig, "On-time rate by reporting carrier", 370)
    st.caption(f"Median signed delay {k.median_signed_delay_minutes:g} minutes · Diversions {k.diversions:,.0f} ({k.diversion_pct:.2f}% of scheduled departures).")


def prediction():
    header("Predicted / model evaluation", "Departure Delay Model",
           "Delay predictions using scheduled flight details at Denver International Airport (DEN).", "July training / August selection / September test")
    report, baseline, y, pred = data.diagnostics()
    winner = report["selected"]
    scores = report["test"][winner]
    st.caption("Mean absolute error (MAE): average size of a prediction error. Root mean squared error (RMSE): error measure that gives more weight to large misses. Lower is better.")
    metric_strip([("September MAE", f'{scores["all"]["mae"]:.2f} min'),
           ("September RMSE", f'{scores["all"]["rmse"]:.2f} min'),
           ("Test flights", f'{scores["all"]["n"]:,}')])
    severe = scores["delay_ge_60"]
    st.markdown(f'<div class="af-notice">Severe delays remain difficult to predict. For {severe["n"]:,} flights delayed at least 60 minutes, MAE was {severe["mae"]:.2f} minutes.</div>', unsafe_allow_html=True)
    section("Model comparison")
    st.caption("July training → August selection → September test. Baselines use July median delays. September baseline scores were calculated after selection. All errors are minutes.")
    labels = {"global_median": "Global median", "hour_median": "Hourly median", winner: "Histogram gradient boosting"}
    rows = []
    for name, val in report["validation"].items():
        test = scores["all"] if name == winner else baseline[name]
        rows.append([labels[name], val["all"]["mae"], val["all"]["rmse"], test["mae"], test["rmse"]])
    metric_columns = ["August MAE", "August RMSE", "September MAE", "September RMSE"]
    st.dataframe(pd.DataFrame(rows, columns=["Approach", *metric_columns]).round(2), hide_index=True,
                 column_config={name: st.column_config.NumberColumn(name, format="%.2f") for name in metric_columns})
    figs = prediction_figures(y, pred, report["validation_tree_importance"], winner)
    section("Diagnostic views")
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        plot(figs["actual_vs_predicted"], "Observed versus estimated delay", 340)
        st.caption("Initial view: −30 to 250 minutes. Double-click the chart to show all flights, including extreme delays.")
    with right:
        plot(figs["error_distribution"], "Prediction error distribution", 340, kind="errors")
        st.caption("Initial view: errors within ±60 minutes. Full range retains every test flight. Negative error means the model underestimated delay.")
    left, right = st.columns([1.55, 1], gap="large")
    with left:
        importance = figs["permutation_importance"]
        features = {"month": "Month", "day_of_week": "Day of week", "scheduled_minute": "Scheduled minute",
                    "scheduled_hour": "Scheduled hour", "distance_miles": "Distance (miles)",
                    "destination": "Destination", "airline": "Airline"}
        values = list(importance.data[0].y)
        importance.update_yaxes(tickmode="array", tickvals=values,
                                ticktext=[features.get(value, value) for value in values], title=None)
        plot(importance, "Which scheduled details affect predictions?", 300)
    with right:
        section("How to read this evaluation")
        st.caption("Each detail is shuffled to measure how much average absolute error increases. This measures predictive dependence, not cause. A negative value means shuffling did not hurt performance in this validation sample.")
        st.caption("Histogram Gradient Boosting combines small decision trees to estimate delay. Signed delay is minutes after schedule; negative values mean early departures. September test flights were kept separate from training and model selection.")
        st.caption("Bureau of Transportation Statistics (BTS) final records do not verify which schedule was available 24 hours before departure.")


def optimizer():
    header("Simulated / schedule planning", "Departure Slot Planner",
           "Move scheduled Denver International Airport (DEN) flights to nearby half-hour slots under an assumed capacity.", "30-minute slots / Denver local time")
    days = data.days()
    if not days:
        st.info("No scheduled departure dates are available.")
        return
    controls, workspace = st.columns([1, 2.7], gap="large")
    with controls:
        with st.container(border=True):
            st.markdown('<div class="af-panel-title">Scenario controls</div>', unsafe_allow_html=True)
            day = st.selectbox("Scheduled date", days, index=days.index(date(2026, 8, 5)) if date(2026, 8, 5) in days else 0)
            cap = st.number_input("Planning capacity per slot", 0, 1000, 40)
            shift = st.selectbox("Maximum adjustment (min)", [0, 30, 60], index=1,
                                help="Moved flights take another same-day slot's midpoint. Unmoved flights retain their scheduled minute.")
            mode = st.radio("Capacity mode", ["Soft", "Hard"], horizontal=True,
                            help="Soft mode allows flights above capacity with a penalty. Hard mode requires every slot to stay within capacity.").lower()
            penalty = st.slider("Disruption weight (lambda, λ)", 0, 10, 1,
                                help="Higher values place more weight on avoiding schedule changes, compared with reducing slot overload.") if mode == "soft" else 1
            cfg = Settings(cap, shift, penalty, mode)
            if st.button("Run Optimization", type="primary"):
                st.session_state.pop("scenario_result", None)
                with st.spinner("Assigning scheduled departures…"):
                    r, _ = solve(data.schedule(day), cfg)
                    st.session_state.scenario_result = (day, cfg, r)
    result = st.session_state.get("scenario_result")
    current = result is not None and result[:2] == (day, cfg)
    with controls:
        scheduled = len(data.schedule(day))
        st.metric("Reported scheduled flights", f"{scheduled:,}")
    with workspace:
        if current:
            r = result[2]
            st.markdown(f'<div class="af-workspace-status"><strong>{r["status"]}</strong> · {r["runtime_seconds"]:.3f} seconds · {cfg.seconds:g}-second search limit</div>', unsafe_allow_html=True)
            st.caption({"OPTIMAL": "Best assignment proven for these settings.",
                        "FEASIBLE": "Valid assignment found; a better one may exist.",
                        "INFEASIBLE": "No assignment can meet all selected limits.",
                        "UNKNOWN": "Search ended without determining whether an assignment is possible."}.get(r["status"], r["status"]))
        else:
            section("Schedule comparison")
            st.info("Choose a historical date and planning limits, then run optimization to compare slot loads. Changing a setting requires a new run.")
    if not current:
        return
    with workspace:
        r = result[2]
        status = r["status"]
        if status == "INFEASIBLE":
            st.warning("No assignment satisfies all hard capacity and movement constraints.")
        elif status == "UNKNOWN":
            st.warning("No solution was found within the search limit. Feasibility remains undetermined.")
        elif status == "FEASIBLE":
            st.info("The assignment is feasible. Optimality remains unproven.")
        original, assigned = r["baseline"], r["optimized"]
        if assigned:
            metric_strip([("Original peak", f'{original["peak"]:,.0f}'),
                   ("Assigned peak", f'{assigned["peak"]:,.0f}'),
                   ("Flights moved", f'{assigned["moved"]:,.0f} · {assigned["moved_pct"]:.1f}%'),
                   ("Total adjustment", f'{assigned["total_shift"]:,.0f} min')])
        else:
            st.metric("Original peak", f'{original["peak"]:,.0f}')
        plot(slot_figure(r), "Reported scheduled flights by local slot", 390, kind="slots")
        st.caption("Original and assigned series use the same 48-slot axis. The dashed amber line marks the selected planning capacity.")
    section("Detailed results")
    st.caption("Squared overload (Q) adds the square of flights above capacity in each slot; larger overloads count more heavily. It is a planning measure, not observed delay. Total adjustment adds the minutes moved for all flights.")
    fields = {"flights": "Scheduled flights", "peak": "Peak slot load", "congestion": "Squared overload (Q)",
              "moved": "Flights moved", "moved_pct": "Flights moved (%)", "total_shift": "Total adjustment (min)",
              "mean_shift": "Mean adjustment per flight (min)", "max_shift": "Largest adjustment (min)",
              "overloaded_slots": "Slots above planning capacity", "objective": "Objective"}
    table = {"Metric": list(fields.values())}
    for key, label in [("baseline", "Original"), ("optimized", "Assigned")]:
        if r[key] is not None:
            table[label] = ["Infeasible" if r[key][f] is None else f"{r[key][f]:,.2f}".rstrip("0").rstrip(".") for f in fields]
    st.dataframe(pd.DataFrame(table), hide_index=True)
    if assigned:
        st.caption(f'{assigned["overloaded_slots"]} assigned slots exceed the hypothetical capacity of {cap} flights. Congestion cost is a simulation output.')


def impact():
    header("Simulated / decision report", "Schedule Tradeoffs",
           "Compare August 5 scheduling scenarios for Denver International Airport (DEN).", "Simulated / August 5, 2026")
    df = data.scenarios()
    if df.empty:
        st.info("No validated scenarios are available.")
        return
    optimized = df[df.schedule == "optimized"].set_index("scenario")
    base = df[(df.scenario == "congested") & (df.schedule == "baseline")].iloc[0]
    low, high = optimized.loc["congested"], optimized.loc["higher_penalty"]
    st.markdown(f'<div class="af-report-lead">Lower slot overload requires more schedule movement.</div>'
                f'<div class="af-report-copy">At capacity {low.capacity:.0f}, a disruption weight (lambda, λ) of 1 assigns a peak of {low.peak:.0f} flights '
                f'from an original {base.peak:.0f}, moving {low.moved:.0f} of {base.flights:.0f} flights. '
                f'Increasing λ to 3 limits adjustment to {high.total_shift:,.0f} minutes, '
                f'while squared overload rises from {low.congestion:,.0f} to {high.congestion:,.0f}.</div>', unsafe_allow_html=True)
    section("Congestion versus displacement")
    st.caption("Squared overload (Q) adds the square of flights above capacity per slot. Total adjustment (D) adds all minutes moved. Scenario rows align across both panels. The top two rows compare disruption weights at capacity 40. The separated gray row tests a hard limit of 55.")
    scenarios = [("congested", "Soft · λ=1 · cap 40", TEAL), ("higher_penalty", "Soft · λ=3 · cap 40", BLUE),
                 ("hard_feasible", "Hard · cap 55", "#687780")]
    labels = [label for _, label, _ in scenarios]
    colors = [color for _, _, color in scenarios]
    chart = make_subplots(rows=1, cols=2, shared_yaxes=True, subplot_titles=("Squared overload (Q)", "Total adjustment (min)"),
                          horizontal_spacing=.16)
    for col, field, suffix in [(1, "congestion", ""), (2, "total_shift", " min")]:
        values = [optimized.loc[name, field] for name, _, _ in scenarios]
        chart.add_trace(go.Bar(x=values, y=labels, orientation="h", marker_color=colors,
                               text=[f"{v:,.0f}{suffix}" for v in values], textposition="outside",
                               cliponaxis=False, hovertemplate="%{y}<br>%{x:,.0f}" + suffix + "<extra></extra>",
                               showlegend=False), row=1, col=col)
        chart.update_yaxes(autorange="reversed", row=1, col=col)
        chart.update_xaxes(rangemode="tozero", row=1, col=col)
    chart.update_layout(showlegend=False)
    plot(chart, None, 290, kind="impact")
    st.caption("Q is measured against each scenario's capacity. The hard scenario uses 55 flights per slot; it is not a like-for-like comparison with capacity 40.")
    section("Scenario record")
    fields = {"mode": "Mode", "capacity": "Capacity", "penalty": "λ (soft)", "status": "Solver", "peak": "Peak",
              "moved": "Moved", "congestion": "Q", "total_shift": "D (min)"}
    show = optimized[list(fields)].copy()
    show.loc[show["mode"] == "hard", "penalty"] = float("nan")
    show.insert(0, "Scenario", [name.replace("_", " ").capitalize() for name in show.index])
    st.dataframe(show.rename(columns=fields), hide_index=True)
    st.caption("Observed: flights reported to the Bureau of Transportation Statistics (BTS). Predicted: model estimates. Simulated: hypothetical slot assignments.")
    with st.expander("Objective and planning limitations"):
        st.write("Soft mode minimizes Q + λD: squared slot overload Q plus disruption weight λ times total adjustment minutes D. Hard mode enforces capacity in every slot and minimizes D.")
        st.write("Soft mode permits overload with a penalty. The hard scenario uses a different capacity and should be assessed separately.")
    st.caption("Interpretation limit: simulated congestion cost changes do not establish actual delay reductions or financial savings.")
    st.caption("Additional planning inputs needed: timestamped schedules, weather forecasts, aircraft rotations, gate connections and time-varying capacity estimates.")


PAGES = {"Airport Overview": overview, "Delay Prediction": prediction, "Schedule Optimizer": optimizer, "Business Impact": impact}
with st.sidebar:
    st.markdown('<div class="af-wordmark">AirFlow</div><div class="af-subbrand">Denver International Airport (DEN)<br>Departure planning</div>', unsafe_allow_html=True)
    st.divider()
    page = st.radio("Navigation", list(PAGES), label_visibility="collapsed")
    st.markdown('<div class="af-coverage">July–September 2026<br>Bureau of Transportation Statistics (BTS)<br>Reporting carrier flight records</div>', unsafe_allow_html=True)
try:
    PAGES[page]()
except (FileNotFoundError, ValueError) as exc:
    st.error(str(exc))
