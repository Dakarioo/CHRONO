"""Numerical accuracy: mesh refinement, replay in time and reference laps."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from chrono import LapResult, load_track, load_vehicle, replay_lap
from chrono.physics import PHYSICS_MODELS
from chrono.validation import run_convergence

REFERENCES = Path(__file__).parent


@pytest.mark.parametrize("track", ["oval", "technical", "fast"])
@pytest.mark.parametrize("vehicle", ["club_sport", "touring_race", "prototype"])
def test_lap_time_converges_with_the_mesh(vehicle: str, track: str) -> None:
    rows = run_convergence(
        [load_vehicle(vehicle)], [load_track(track)], steps=(2.0, 0.5, 0.25), reference_step=0.125
    )
    coarse, default, fine = (abs(row.relative_difference) for row in rows)
    assert coarse < 2e-3
    assert default < 5e-4
    assert fine < 1.5e-4
    usage = [row.max_nodal_grip_usage - 1 for row in rows]
    assert usage == sorted(usage, reverse=True), "the excess at the nodes must shrink"
    assert usage[-1] < 0.35 * usage[0]


def test_a_car_driven_in_time_follows_the_profile(any_lap: LapResult) -> None:
    report = replay_lap(any_lap)
    assert abs(report.relative_difference) < 1e-3
    assert report.rms_speed_difference_mps < 0.1
    assert report.max_lateral_usage < 1.03
    assert report.lap_time_s == pytest.approx(any_lap.lap_time_s + report.lap_time_difference_s)


def test_reference_laps_are_unchanged(any_lap: LapResult) -> None:
    """Non-regression. A deliberate change of the physics needs a new version and a new file."""
    version = any_lap.physics_model_version
    path = REFERENCES / f"reference_laps_{version}.json"
    reference = json.loads(path.read_text(encoding="utf-8"))
    assert reference["physics_model_version"] == version
    assert version in PHYSICS_MODELS
    expected = reference["lap_time_s"][any_lap.track.id][any_lap.vehicle.id]
    assert any_lap.lap_time_s == pytest.approx(expected, rel=1e-8)


def test_ranking_is_only_what_the_model_gives(
    bundled_lap: Callable[[str, str], LapResult],
) -> None:
    """The advantage of downforce must grow with the speed of the corners."""
    gain = {
        track: bundled_lap("club_sport", track).lap_time_s
        / bundled_lap("prototype", track).lap_time_s
        for track in ("technical", "fast")
    }
    assert gain["fast"] > gain["technical"] > 1
