"""Optimised trajectories on the bundled tracks."""

import csv
import json
from functools import cache
from pathlib import Path

import numpy as np
import pytest

from chrono import SimulationSettings, load_track, load_vehicle, simulate_lap
from chrono.core.errors import ConfigurationError
from chrono.optimization import OptimizationResult, optimize_trajectory
from chrono.trajectories import load_trajectory

CASES = [("club_sport", "oval"), ("prototype", "technical"), ("touring_race", "fast")]


@cache
def optimised(vehicle: str, track: str, objective: str = "lap_time") -> OptimizationResult:
    return optimize_trajectory(
        load_vehicle(vehicle),
        load_track(track),
        objective,  # type: ignore[arg-type]
        max_evaluations=60,
    )


@pytest.fixture(params=CASES, ids="-".join)
def result(request: pytest.FixtureRequest) -> OptimizationResult:
    return optimised(*request.param)


def test_every_guarantee_holds(result: OptimizationResult) -> None:
    assert result.improved
    assert result.trajectory.report.valid
    assert result.trajectory.report.min_edge_distance_m >= 1.2 - 1e-3
    assert result.evaluations <= 60 + result.searches["minimum_curvature"].evaluations
    assert {c.name for c in result.candidates} == set(result.searches)
    # The best known solution is kept, whatever the order of the searches.
    times = [c.lap_time_s for c in result.candidates if c.lap_time_s]
    assert result.lap.lap_time_s == min(times)


def test_gain_does_not_come_from_the_mesh(result: OptimizationResult) -> None:
    """Same gain with a step four times smaller than the one of the search."""
    vehicle, line = result.lap.vehicle, result.trajectory
    for step in (1.0, 0.25):
        settings = SimulationSettings(step_m=step)
        reference, lap = (
            simulate_lap(vehicle, path, settings=settings).lap_time_s for path in (line.track, line)
        )
        assert reference - lap == pytest.approx(result.gain_s, rel=0.02)
    reference, lap = result.confirmation_s
    assert reference - lap == pytest.approx(result.gain_s, rel=0.01)


def test_faster_lap_respects_the_same_limits(result: OptimizationResult) -> None:
    lap = result.lap
    assert lap.profile.diagnostics.max_lateral_usage <= 1 + 1e-9
    assert lap.telemetry["grip_usage"].max() <= 1 + 1e-3
    assert np.isfinite(lap.telemetry["speed_mps"]).all()


def test_least_curvature_beats_the_centerline_but_not_the_least_time() -> None:
    curvature = optimised("prototype", "technical", "curvature")
    fastest = optimised("prototype", "technical")
    assert curvature.trajectory.method == "minimum_curvature"
    assert curvature.improved
    assert fastest.lap.lap_time_s < curvature.lap.lap_time_s
    assert set(curvature.searches) == {"minimum_curvature"}


def test_same_seed_same_result() -> None:
    first = optimised("club_sport", "oval")
    again = optimised.__wrapped__("club_sport", "oval")
    assert again.lap.simulation_id == first.lap.simulation_id
    np.testing.assert_array_equal(again.trajectory.coefficients, first.trajectory.coefficients)


def test_export(tmp_path: Path) -> None:
    result = optimised("club_sport", "oval")
    result.export(tmp_path)
    summary = json.loads((tmp_path / "optimization.json").read_text(encoding="utf-8"))
    assert summary["result"]["gain_s"] == result.gain_s
    assert summary["result"]["global_optimum"] is False
    assert summary["search"]["evaluations"] == result.evaluations
    with (tmp_path / "convergence.csv").open(encoding="utf-8", newline="") as file:
        assert len(list(csv.DictReader(file))) == result.evaluations
    again = simulate_lap(load_vehicle("club_sport"), load_trajectory(tmp_path))
    assert again.lap_time_s == result.lap.lap_time_s
    assert again.simulation_id == result.lap.simulation_id


def test_nothing_to_gain_keeps_the_centerline() -> None:
    """With almost no room, the centerline stays the reference and the result says so."""
    result = optimize_trajectory(
        load_vehicle("club_sport"), load_track("oval"), margin_m=6.99, max_evaluations=10
    )
    if not result.improved:
        assert result.trajectory.method == "centerline"
        assert any("axe du circuit est conservé" in warning for warning in result.warnings)
    assert abs(result.gain_s) < 0.05


def test_invalid_requests() -> None:
    vehicle, track = load_vehicle("club_sport"), load_track("oval")
    with pytest.raises(ConfigurationError, match="objectif inconnu"):
        optimize_trajectory(vehicle, track, "comfort")  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match="max_evaluations"):
        optimize_trajectory(vehicle, track, max_evaluations=1)
    with pytest.raises(ConfigurationError, match="trop étroit"):
        optimize_trajectory(vehicle, track, margin_m=8.0)


def test_starts_take_turns_until_the_budget_is_used() -> None:
    """The first start is never cut short to try another one."""
    car, track = load_vehicle("touring_race"), load_track("oval")
    settings = SimulationSettings(step_m=2.0)
    options = {"settings": settings, "search_step_m": 5.0, "spacing_m": 40.0}
    short = optimize_trajectory(car, track, max_evaluations=20, **options)
    assert set(short.searches) == {"minimum_curvature", "from_curvature"}
    assert not short.converged
    long = optimize_trajectory(car, track, max_evaluations=400, **options)
    names = list(long.searches)
    assert names[:3] == ["minimum_curvature", "from_curvature", "from_centerline"]
    assert long.searches["from_curvature"].converged
    # The first search goes through the same points, then further.
    first = long.searches["from_curvature"].history
    assert first[:20] == short.searches["from_curvature"].history
    assert long.lap.lap_time_s <= short.lap.lap_time_s
    assert long.converged
