from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from chrono import (
    LapResult,
    OptimizationResult,
    SimulationSettings,
    load_driver,
    load_track,
    load_vehicle,
    optimize_setup,
    optimize_trajectory,
    simulate_session,
)
from chrono.validation.benchmark import BenchmarkRow, ConvergenceRow

pytest.importorskip("matplotlib")
from chrono.validation import driving_plots, plots

NAMES = {"a": "Voiture A", "b": "Voiture B", "oval": "Ovale"}


def test_profiles_show_the_telemetry(
    bundled_lap: Callable[[str, str], LapResult], tmp_path
) -> None:  # type: ignore[no-untyped-def]
    results = [bundled_lap(name, "oval") for name in ("club_sport", "prototype")]
    figure = plots.plot_profiles(results)
    speed, acceleration = figure.axes
    for line, result in zip(speed.lines, results, strict=True):
        np.testing.assert_allclose(line.get_ydata(), 3.6 * result.telemetry["speed_mps"])
    assert len(acceleration.lines) == 2
    assert [text.get_text() for text in figure.legends[0].get_texts()] == [
        "Club Sport",
        "Prototype",
    ]
    figure.savefig(tmp_path / "profiles.png")
    assert (tmp_path / "profiles.png").stat().st_size > 10_000


def test_tracks_and_curvature_have_one_panel_per_track() -> None:
    tracks = [load_track("oval"), load_track("technical")]
    for figure in (plots.plot_tracks(tracks), plots.plot_curvature(tracks)):
        assert len(figure.axes) == 2


def test_studies_show_every_row() -> None:
    benchmark = [
        BenchmarkRow("oval", vehicle, time, 40.0, 60.0, 30.0, 1.0, 0.0, 0.1)
        for vehicle, time in (("a", 42.5), ("b", 31.25))
    ]
    bars = plots.plot_lap_times(benchmark, NAMES).axes[0]
    assert [bar.get_width() for bar in bars.patches] == [42.5, 31.25]
    study = [
        ConvergenceRow("oval", vehicle, step, 40.0, step * 1e-4, 1.0)
        for vehicle in "ab"
        for step in (1.0, 0.5)
    ]
    lines = plots.plot_convergence(study, NAMES).axes[0].lines
    assert [list(line.get_ydata()) for line in lines] == [pytest.approx([0.01, 0.005])] * 2


@pytest.fixture(scope="module")
def optimised() -> OptimizationResult:
    return optimize_trajectory(
        load_vehicle("touring_race"),
        load_track("oval"),
        settings=SimulationSettings(step_m=2.0),
        search_step_m=5.0,
        spacing_m=40.0,
        max_evaluations=18,
    )


def test_trajectory_figures(optimised: OptimizationResult, tmp_path: Path) -> None:
    lines = [optimised.candidates[0].trajectory, optimised.trajectory]
    whole, detail = driving_plots.plot_trajectories(lines).axes
    # Two edges, the centerline and the two trajectories.
    assert len(whole.lines) == len(detail.lines) == 5
    figure = driving_plots.plot_line_effect(optimised.reference, optimised.lap)
    curvature, speed, gain = figure.axes
    assert len(curvature.lines) == len(speed.lines) == 2
    assert gain.lines[0].get_ydata()[-1] == pytest.approx(optimised.gain_s)
    figure.savefig(tmp_path / "line.png")
    assert (tmp_path / "line.png").stat().st_size > 10_000


def test_search_figure(optimised: OptimizationResult) -> None:
    (panel,) = driving_plots.plot_search([optimised]).axes
    # The budget is too small for a second start.
    assert len(panel.lines) == 1
    assert panel.lines[0].get_ydata()[-1] == optimised.searches["from_curvature"].value


def test_setup_figure() -> None:
    result = optimize_setup(
        load_vehicle("club_sport"),
        load_track("oval"),
        settings=SimulationSettings(step_m=4.0),
        search_step_m=4.0,
        max_evaluations=20,
    )
    figure = driving_plots.plot_setups([result], {"club_sport": "Club Sport"})
    assert len(figure.axes) == 4
    assert figure.axes[3].patches[0].get_width() == result.gain_s


def test_driver_figure() -> None:
    sessions = [
        simulate_session(load_vehicle("club_sport"), load_track("oval"), load_driver(name), 5)
        for name in ("cautious", "erratic")
    ]
    (panel,) = driving_plots.plot_drivers([sessions]).axes
    dots = [line for line in panel.lines if line.get_marker() == "o"]
    for line, session in zip(dots, sessions, strict=True):
        np.testing.assert_allclose(line.get_xdata(), session.lap_times_s)
