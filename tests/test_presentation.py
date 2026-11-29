import plotly.graph_objects as go

from airflow_optimizer.presentation import style_figure


def test_error_zoom_retains_extreme_observations_and_full_range_control():
    errors = [-4380, -120, -10, 0, 8, 90]
    fig = go.Figure(go.Histogram(x=errors, nbinsx=120))

    style_figure(fig, 340, "errors")

    assert list(fig.data[0].x) == errors
    assert fig.data[0].nbinsx == 120
    assert list(fig.layout.xaxis.range) == [-60, 60]
    buttons = {button.label: button for button in fig.layout.updatemenus[0].buttons}
    assert buttons["Full range"].method == "relayout"
    assert buttons["Full range"].args[0]["xaxis.autorange"] is True
