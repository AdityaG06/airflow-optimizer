import duckdb
import pickle
import numpy as np
import pandas as pd

from airflow_optimizer.features import FEATURES, make_features
from airflow_optimizer.train import candidates, load_split, scores


def rows():
    return pd.DataFrame({
        "airline": ["UA", "WN", "UA"], "destination": ["SFO", "DFW", "SFO"],
        "distance_miles": [967., 641., 967.], "scheduled_departure_hhmm": [5, 2359, 2400],
        "flight_date": ["2026-07-01", "2026-07-02", "2026-07-31"],
    })


def test_features_ignore_outcomes_and_future_information():
    raw = rows()
    expected = make_features(raw)
    enriched = raw.assign(departure_delay_minutes=4380, model_eligible=True, cancelled=1,
                          diverted=1, source_row=55, actual_departure="2359", slot_demand=200,
                          full_quarter_route_delay=555)
    pd.testing.assert_frame_equal(make_features(enriched), expected)
    assert list(expected) == ["airline", "destination", "distance_miles", "scheduled_hour",
                              "scheduled_minute", "day_of_week", "month"]
    assert expected.scheduled_hour.tolist() == [0, 23, 0]
    assert expected.scheduled_minute.tolist() == [5, 59, 0]
    assert expected.day_of_week.tolist() == [2, 3, 4]
    assert expected.month.tolist() == [7, 7, 7]


def test_split_uses_service_date_boundaries_and_eligibility():
    data = pd.concat([rows().iloc[:1]] * 7, ignore_index=True)
    data["flight_date"] = pd.to_datetime(["2026-06-30", "2026-07-31", "2026-08-01",
                                         "2026-08-31", "2026-09-01", "2026-09-30", "2026-10-01"])
    data = data.assign(departure_delay_minutes=[0,-6,12,30,4380,100,7],
                       model_eligible=[True,True,True,False,True,True,True],
                       source_file="fixture", source_row=range(7))
    with duckdb.connect() as con:
        con.register("den_departures", data)
        for split, targets in [("train", [-6]), ("validation", [12]), ("test", [4380, 100])]:
            X, y = load_split(con, split)
            assert tuple(X) == FEATURES
            assert y.tolist() == targets


def test_training_medians_unknowns_and_reload(tmp_path):
    X = make_features(rows())
    y = pd.Series([-10., 70., 4.])
    future = X.iloc[:2].assign(airline="MQ", destination="PVD", scheduled_hour=[0, 12])
    models = candidates()
    for model in models.values():
        model.fit(X, y)
    np.testing.assert_array_equal(models["global_median"].predict(future), [4., 4.])
    np.testing.assert_array_equal(models["hour_median"].predict(future), [-3., 4.])
    tree = models["hist_gradient_boosting"]
    encoded = tree.named_steps["features"].transform(future)
    assert (encoded[:, :2] == -1).all()
    path = tmp_path / "tree.pkl"
    path.write_bytes(pickle.dumps(tree, protocol=5))
    pred = pickle.loads(path.read_bytes()).predict(future)
    assert np.isfinite(pred).all()
    np.testing.assert_allclose(pred, tree.predict(future))
    subset = scores(pd.Series([59., 60.]), np.array([59., 55.]))["delay_ge_60"]
    assert subset == {"n": 1, "mae": 5., "rmse": 5.}
