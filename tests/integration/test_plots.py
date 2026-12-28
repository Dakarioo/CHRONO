from collections.abc import Callable

import numpy as np
import pytest

from chrono import LapResult, load_track
from chrono.validation.benchmark import BenchmarkRow, ConvergenceRow

pytest.importorskip("matplotlib")
from chrono.validation import plots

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
