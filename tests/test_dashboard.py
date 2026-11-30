from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from airflow_optimizer import dashboard as data


def app():
    return AppTest.from_file(str(data.ROOT / "app.py"), default_timeout=20).run()


def page(at,name):
    at.sidebar.radio[0].set_value(name).run()
    assert not at.exception and not at.error


def test_overview_prediction_and_impact(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Dashboard pages must use bundled data and the frozen estimator")

    # Release guard: rendering must not fetch data or fit a replacement estimator.
    monkeypatch.setattr("urllib.request.urlopen", forbidden)
    monkeypatch.setattr("requests.sessions.Session.request", forbidden)
    monkeypatch.setattr("sklearn.ensemble.HistGradientBoostingRegressor.fit", forbidden)
    at = app()
    assert not at.exception and not at.error
    assert [m.value for m in at.metric[:4]] == ["85,083","70.09%","20.65 min","0.77%"]
    page(at,"Delay Prediction")
    assert [m.value for m in at.metric] == ["18.56 min","47.04 min","26,878"]
    assert at.dataframe[0].value["September MAE"].tolist() == [19.42,19.27,18.56]
    page(at,"Business Impact")
    assert "INFEASIBLE" in at.dataframe[0].value["Solver"].values


def test_optimizer_click_and_changed_settings():
    at = app()
    page(at,"Schedule Optimizer")
    assert not at.dataframe
    at.button[0].click().run()
    assert not at.exception
    table = at.dataframe[0].value.set_index("Metric")
    assert table.loc["Peak slot load"].tolist() == ["76","51"]
    assert table.loc["Squared overload (Q)", "Assigned"] == "481"
    assert table.loc["Total adjustment (min)", "Assigned"] == "793"
    at.number_input[0].set_value(15).run()
    assert not at.dataframe
    at.main.radio[0].set_value("Hard").run()
    at.button[0].click().run()
    assert at.warning and not at.exception
    assert "Assigned" not in at.dataframe[0].value.columns


def test_missing_data_and_empty_day(tmp_path):
    with pytest.raises(FileNotFoundError, match="Missing dashboard artifact"):
        with data.connection(tmp_path/"absent.parquet"):
            pass
    assert data.schedule(date(2025,1,1)).empty


def test_displayed_slot_series_and_displacement_match_saved_assignments():
    import pandas as pd
    from airflow_optimizer.optimize import Settings, solve, slot_figure

    folder = data.SCENARIOS.parent/"congested"
    saved = pd.read_csv(folder/"assignments.csv", parse_dates=["assigned_local","scheduled_departure_local"])
    r,_ = solve(data.schedule(date(2026,8,5)),Settings(capacity=40))
    fig = slot_figure(r)
    for trace, field in zip(fig.data, ["scheduled_departure_local","assigned_local"], strict=True):
        times = saved[field].dt
        loads = (2*times.hour + times.minute//30).value_counts().reindex(range(48),fill_value=0)
        assert list(trace.y) == loads.tolist()
        assert list(trace.x) == [f"{s//2:02}:{30*(s%2):02}" for s in range(48)]
    shift = (saved.assigned_local-saved.scheduled_departure_local).dt.total_seconds()/60
    assert r["optimized"]["total_shift"] == shift.abs().sum()


def test_model_checksum_rejected_before_deserialization(tmp_path, monkeypatch):
    import json

    raw = bytearray((data.MODEL / "model.pkl").read_bytes())
    manifest = json.loads((data.ROOT / "artifacts/deployment_manifest.json").read_text())
    raw[0] ^= 1  # Same length, wrong bytes: the SHA-256 check must reject this.
    model_dir = tmp_path / "artifacts/phase3"
    model_dir.mkdir(parents=True)
    (model_dir / "model.pkl").write_bytes(raw)
    (tmp_path / "artifacts/deployment_manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(data, "ROOT", tmp_path)
    monkeypatch.setattr(data, "MODEL", model_dir)

    def forbidden(*args, **kwargs):
        raise AssertionError("Deserialization must not run for a mismatched artifact")

    monkeypatch.setattr(data.pickle, "loads", forbidden)
    with pytest.raises(ValueError, match="checksum mismatch"):
        data._load_frozen_model()


def test_impact_panels_align_scenarios_without_dropping_values():
    import json

    at = app()
    page(at, "Business Impact")
    figure = json.loads(at.get("plotly_chart")[0].proto.spec)
    saved = data.scenarios().query("schedule == 'optimized'").set_index("scenario")
    names = ["congested", "higher_penalty", "hard_feasible"]
    for trace, field in zip(figure["data"], ["congestion", "total_shift"], strict=True):
        assert trace["x"] == saved.loc[names, field].tolist()
        assert len(trace["y"]) == len(names)
        assert "%{y}" in trace["hovertemplate"]
    assert figure["data"][0]["y"] == figure["data"][1]["y"]
    assert figure["layout"]["yaxis2"]["matches"] == "y"
    assert figure["layout"]["yaxis2"]["showticklabels"] is False
