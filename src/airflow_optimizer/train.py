"""Fit on July, select on August MAE, then evaluate the frozen winner on September."""

import argparse
import json
import pickle
from pathlib import Path

import duckdb
import plotly.graph_objects as go
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

from .features import CATEGORICAL, FEATURES, NUMERIC, SOURCE_FIELDS, HourMedian, make_features

TARGET = "departure_delay_minutes"
SEED = 42
WINDOWS = {
    "train": ("2026-07-01", "2026-08-01"),
    "validation": ("2026-08-01", "2026-09-01"),
    "test": ("2026-09-01", "2026-10-01"),
}


def load_split(connection, split):
    # The audit identifiers only stabilize ordering for reproducible sampling.
    rows = connection.execute(f"""
        SELECT {', '.join(SOURCE_FIELDS)}, {TARGET}
        FROM den_departures
        WHERE model_eligible AND flight_date >= ? AND flight_date < ?
        ORDER BY flight_date, source_file, source_row
    """, WINDOWS[split]).df()
    return make_features(rows), rows[TARGET]


def candidates():
    encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
    transform = ColumnTransformer([
        ("carrier_and_route", encoder, list(CATEGORICAL)),
        ("numeric", "passthrough", list(NUMERIC)),
    ])
    tree = HistGradientBoostingRegressor(
        categorical_features=[0, 1], loss="absolute_error", max_iter=100,
        max_leaf_nodes=15, min_samples_leaf=40, learning_rate=0.08,
        early_stopping=False, random_state=SEED,
    )
    return {
        "global_median": DummyRegressor(strategy="median"),
        "hour_median": HourMedian(),
        "hist_gradient_boosting": Pipeline([("features", transform), ("tree", tree)]),
    }


def scores(y, predictions):
    def summarize(actual, predicted):
        if len(actual) == 0:
            return {"n": 0, "mae": None, "rmse": None}
        return {"n": len(actual), "mae": float(mean_absolute_error(actual, predicted)),
                "rmse": float(root_mean_squared_error(actual, predicted))}
    severe = y >= 60
    return {"all": summarize(y, predictions), "delay_ge_60": summarize(y[severe], predictions[severe])}


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2, allow_nan=False) + "\n")


def prediction_figures(y, pred, importance, winner):
    plots = {
        "actual_vs_predicted": go.Figure(),
        "error_distribution": go.Figure(go.Histogram(x=pred-y, nbinsx=120)),
        "permutation_importance": go.Figure(go.Bar(
            x=list(importance.values()), y=list(importance), orientation="h")),
    }
    # Save every observation in the diagnostic charts, including extreme misses.
    actual = plots["actual_vs_predicted"]
    actual.add_scattergl(x=y, y=pred, mode="markers", marker=dict(size=3, opacity=.2))
    actual.add_shape(type="line", x0=float(min(y)), y0=float(min(y)),
                     x1=float(max(y)), y1=float(max(y)), line=dict(dash="dot", color="gray"))
    actual.update_xaxes(range=[-30, 250])
    actual.update_yaxes(range=[-30, 250])
    actual.update_layout(title=f"September actual vs predicted • {winner} (double-click for full range)",
                         xaxis_title="Actual signed delay (min)", yaxis_title="Predicted signed delay (min)")
    plots["error_distribution"].update_layout(title="September prediction errors",
        xaxis_title="Predicted minus actual delay (min)", yaxis_title="Flights")
    plots["permutation_importance"].update_layout(title="Tree feature importance on August validation",
        xaxis_title="Mean increase in MAE after shuffling (min)", yaxis_title="Scheduled feature")
    return plots


def charts(output, y, pred, importance, winner):
    for name, fig in prediction_figures(y, pred, importance, winner).items():
        fig.write_html(output / f"{name}.html", div_id=name, include_plotlyjs="cdn", config={"doubleClick": "autosize"})


def train(connection, output):
    output.mkdir(parents=True, exist_ok=True)
    X, y = load_split(connection, "train")
    X_val, y_val = load_split(connection, "validation")
    models = candidates()
    validation = {}
    for name, model in models.items():
        model.fit(X, y)
        validation[name] = scores(y_val, model.predict(X_val))
    # Stable insertion order favors the simplest approach on an exact MAE tie.
    winner = min(validation, key=lambda name: validation[name]["all"]["mae"])
    selection = {"selected": winner, "train_n": len(y), "validation": validation}
    write_json(output / "selection.json", selection)
    with (output / "model.pkl").open("wb") as stream:
        pickle.dump(models[winner], stream, protocol=5)
    schema = {"source_fields": SOURCE_FIELDS, "features_in_order": FEATURES,
              "categorical": CATEGORICAL, "numeric": NUMERIC, "target": TARGET,
              "calendar": "BTS service date, Monday=0, month=1..12",
              "clock": "Scheduled local HHMM, 2400 becomes hour 0 and minute 0",
              "unseen_category": "Encoded as -1 and handled as missing by the tree",
              "sklearn_version": sklearn.__version__}
    write_json(output / "feature_schema.json", schema)

    sample = X_val.sample(n=min(3000, len(X_val)), random_state=SEED)
    imp = permutation_importance(models["hist_gradient_boosting"], sample, y_val.loc[sample.index],
                                 scoring="neg_mean_absolute_error", n_repeats=5, random_state=SEED)
    importance = dict(zip(FEATURES, imp.importances_mean.tolist()))
    X_test, y_test = load_split(connection, "test")
    with (output / "model.pkl").open("rb") as stream:
        pred = pickle.load(stream).predict(X_test)
    report = {**selection, "test": {winner: scores(y_test, pred)}, "validation_tree_importance": importance,
              "importance_n": len(sample), "importance_repeats": 5, "seed": SEED, "split_windows": WINDOWS}
    charts(output, y_test, pred, importance, winner)
    write_json(output / "metrics.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/airflow.duckdb"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/phase3"))
    args = parser.parse_args()
    with duckdb.connect(str(args.database), read_only=True) as connection:
        print(json.dumps(train(connection, args.output), indent=2))


if __name__ == "__main__":
    main()
