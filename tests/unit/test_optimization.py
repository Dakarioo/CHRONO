"""Building blocks of the optimisation: derivatives, methods and problems of known solution."""

import math
from typing import Any

import numpy as np
import pytest
from scipy.optimize import lsq_linear

from chrono import SimulationSettings, Track, load_track, load_vehicle
from chrono.core.errors import ConfigurationError, ConvergenceError, TrackGeometryError
from chrono.optimization import (
    LapTime,
    SquaredCurvature,
    TrajectoryProblem,
    minimise_curvature,
    minimise_with_metric,
    objectives,
)
from chrono.optimization.methods import minimise_quadratic
from chrono.physics import create_dynamics
from chrono.simulation import solve_closed_profile
from chrono.simulation.sensitivity import lap_time_gradient
from chrono.tracks import SegmentCenterline, track_from_dict
from chrono.tracks.geometry import CurvaturePiece
from chrono.validation.analytic import FRICTION, GRAVITY, axle_vehicle, reference_vehicle

TRACKS = ("oval", "technical", "fast")


def circle(radius: float = 60.0, width: float = 12.4) -> Track:
    line = SegmentCenterline([CurvaturePiece(2 * math.pi * radius, 1 / radius, 1 / radius)])
    return Track("circle", "Cercle", line, width_m=width)


def square(radius: float = 30.0, width: float = 10.4) -> Track:
    """Four identical 90° corners, far enough from each other to be independent."""
    corner = {"type": "corner", "radius_m": radius, "angle_deg": 90.0, "transition_m": 10.0}
    straight = {"type": "straight", "length_m": 200.0}
    return track_from_dict(
        {"id": "square", "name": "Carré", "width_m": width, "segments": [straight, corner] * 4}
    )


@pytest.mark.parametrize("track", TRACKS)
@pytest.mark.parametrize("vehicle", ["club_sport", "prototype"])
def test_lap_time_gradient_matches_finite_differences(vehicle: str, track: str) -> None:
    dynamics = create_dynamics(load_vehicle(vehicle))
    mesh = load_track(track).mesh(2.0)
    count = len(mesh.curvature_1pm)
    lengths = np.full(count, mesh.step_m)
    profile = solve_closed_profile(dynamics, mesh.curvature_1pm, lengths)
    gradient = lap_time_gradient(dynamics, profile)
    random = np.random.default_rng(0)
    phase = 2 * np.pi * np.arange(count) / count
    for _ in range(3):
        order, shift = random.integers(1, 40), random.uniform(0, 2 * np.pi)
        direction = np.cos(order * phase + shift)

        def time(by_curvature: float, by_length: float, direction=direction) -> float:
            return solve_closed_profile(
                dynamics,
                mesh.curvature_1pm + by_curvature * direction,
                lengths + by_length * direction,
            ).total_time_s

        # A larger difference would cross the points where a node changes of limit.
        expected = (time(1e-7, 0) - time(-1e-7, 0)) / 2e-7
        assert gradient.curvature @ direction == pytest.approx(expected, rel=1e-3, abs=0.05)
        expected = (time(0, 1e-5) - time(0, -1e-5)) / 2e-5
        assert gradient.segment_length @ direction == pytest.approx(expected, rel=1e-2, abs=1e-3)


def test_gradient_of_the_model_1_is_usable() -> None:
    """Less accurate, as documented, but of the right sign and size."""
    dynamics = create_dynamics(load_vehicle("club_sport"), model="1.0.0")
    mesh = load_track("technical").mesh(2.0)
    gradient = lap_time_gradient(
        dynamics, solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m)
    )
    direction = 1e-5 * np.abs(mesh.curvature_1pm)
    times = [
        solve_closed_profile(dynamics, mesh.curvature_1pm + s * direction, mesh.step_m).total_time_s
        for s in (-1, 1)
    ]
    assert gradient.curvature @ direction * 2 == pytest.approx(times[1] - times[0], rel=0.2)


@pytest.mark.parametrize("objective", ["curvature", "lap_time"])
def test_objectives_give_their_own_gradient(objective: str) -> None:
    problem = TrajectoryProblem(load_track("technical"))
    function = (
        SquaredCurvature(problem)
        if objective == "curvature"
        else LapTime(problem, load_vehicle("touring_race"))
    )
    assert function.name == objective
    random = np.random.default_rng(3)
    point = problem.clip(random.normal(0, 1, problem.size))
    direction = random.normal(size=problem.size)
    step = 1e-6
    difference = function(point + step * direction)[0] - function(point - step * direction)[0]
    assert function(point)[1] @ direction == pytest.approx(difference / (2 * step), rel=1e-3)


def test_failed_laps_are_penalised_and_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failure of the solver never stops a search and never becomes its solution."""
    problem = TrajectoryProblem(load_track("oval"))
    function = LapTime(problem, load_vehicle("club_sport"), penalty=999.0)
    solve, calls = objectives.solve_closed_profile, []

    def unreliable(*arguments: Any) -> Any:
        calls.append(1)
        if len(calls) % 3 == 2:
            raise ConvergenceError("panne simulée")
        return solve(*arguments)

    monkeypatch.setattr(objectives, "solve_closed_profile", unreliable)
    start = np.zeros(problem.size)
    search = minimise_with_metric(function, problem, start, max_evaluations=12)
    assert function.failures == 4
    assert search.value < search.history[0] < 999.0
    assert search.history == sorted(search.history, reverse=True)


class TestQuadratic:
    @pytest.mark.parametrize("seed", range(20))
    def test_agrees_with_scipy(self, seed: int) -> None:
        random = np.random.default_rng(seed)
        size = int(random.integers(2, 60))
        root = random.normal(size=(size + 5, size))
        hessian, gradient = root.T @ root + 0.01 * np.eye(size), random.normal(size=size) * 10
        low, high = -random.uniform(0, 0.5, size), random.uniform(0, 0.5, size)
        found = minimise_quadratic(hessian, gradient, low, high)
        factor = np.linalg.cholesky(hessian)
        expected = lsq_linear(
            factor.T, -np.linalg.solve(factor, gradient), (low, high + 1e-12), "bvls"
        ).x
        np.testing.assert_allclose(found, expected, atol=1e-7)
        assert (found >= low).all()
        assert (found <= high).all()

    def test_without_active_bound(self) -> None:
        solution = minimise_quadratic(
            np.diag([2.0, 4.0]), np.array([-2.0, 4.0]), np.full(2, -9.0), np.full(2, 9.0)
        )
        assert solution == pytest.approx([1.0, -1.0])


class TestCircle:
    """Without aerodynamics, ``T = 2 π sqrt(r / μ g)`` on a circle of radius ``r``."""

    def test_least_curvature_is_the_outer_edge(self) -> None:
        problem = TrajectoryProblem(circle(), margin_m=1.2)
        search = minimise_curvature(problem)
        assert search.converged
        assert search.unknowns == pytest.approx(np.full(problem.size, -5.0), abs=1e-3)
        assert search.value == pytest.approx(2 * math.pi / 65.0, rel=1e-5)

    def test_least_time_is_the_inner_edge(self) -> None:
        problem = TrajectoryProblem(circle(), margin_m=1.2)
        vehicle = reference_vehicle(resistances=False, downforce=False)
        function = LapTime(problem, vehicle, settings=SimulationSettings(physics_model="1.0.0"))
        start = np.zeros(problem.size)
        search = minimise_with_metric(function, problem, start, max_evaluations=60)
        assert search.unknowns == pytest.approx(np.full(problem.size, 5.0), abs=1e-3)
        expected = 2 * math.pi * math.sqrt(55.0 / (FRICTION * GRAVITY))
        assert search.value == pytest.approx(expected, rel=1e-5)
        assert search.history == sorted(search.history, reverse=True)
        assert search.converged


class TestIsolatedCorner:
    def test_radius_stays_below_the_geometric_maximum(self) -> None:
        """Largest arc from outer edge to outer edge that touches the inner one."""
        problem = TrajectoryProblem(square(), margin_m=1.2, spacing_m=10.0, step_m=1.0)
        line = problem.trajectory(minimise_curvature(problem).unknowns, "minimum_curvature")
        assert line.report.valid
        # The transitions move the arc of the centerline inwards by L² / 24 R.
        radius, half = 30.0 + 10.0**2 / (24 * 30.0), 4.0
        largest = (math.sqrt(2) * (radius + half) - (30.0 - half)) / (math.sqrt(2) - 1)
        found = 1 / line.report.max_curvature_1pm
        assert 1.2 * 30.0 < found < largest

    def test_line_goes_outside_inside_outside(self) -> None:
        problem = TrajectoryProblem(square(), margin_m=1.2, spacing_m=10.0)
        start = minimise_curvature(problem).unknowns
        function = LapTime(problem, axle_vehicle())
        search = minimise_with_metric(function, problem, start, max_evaluations=60)
        assert search.value < function(start)[0] < function(np.zeros(problem.size))[0]
        line = problem.trajectory(search.unknowns, "minimum_time").check()
        mesh = line.mesh(1.0)
        apex = 200.0 + 0.5 * (30.0 * math.pi / 2 + 10.0)
        offset = np.interp(
            [apex - 45.0, apex, apex + 45.0], mesh.track_distance_m, mesh.lateral_offset_m
        )
        assert offset[0] < -2.5
        assert offset[1] > 3.5
        assert offset[2] < -2.5


class TestProblem:
    def test_curvature_must_be_continuous(self) -> None:
        data = {
            "id": "stadium",
            "name": "Stade",
            "width_m": 12.0,
            "segments": [
                {"type": "straight", "length_m": 100.0},
                {"type": "corner", "radius_m": 30.0, "angle_deg": 180.0},
            ]
            * 2,
        }
        with pytest.raises(TrackGeometryError, match="transition_m"):
            TrajectoryProblem(track_from_dict(data))

    def test_tracks_made_of_points_are_accepted(self) -> None:
        angle = 2 * np.pi * np.arange(60) / 60
        points = np.column_stack([120 * np.cos(angle), 70 * np.sin(angle)]).tolist()
        track = track_from_dict({"id": "loop", "name": "B", "points": points, "width_m": 10.0})
        problem = TrajectoryProblem(track)
        search = minimise_curvature(problem)
        assert search.value < SquaredCurvature(problem)(np.zeros(problem.size))[0]
        assert problem.trajectory(search.unknowns, "minimum_curvature").report.valid

    @pytest.mark.parametrize("values", [{"spacing_m": 1.0}, {"step_m": 0.0}, {"step_m": 15.0}])
    def test_invalid_parameters(self, values: dict[str, float]) -> None:
        with pytest.raises(ConfigurationError):
            TrajectoryProblem(load_track("oval"), **values)

    def test_same_geometry_as_the_trajectory(self) -> None:
        problem = TrajectoryProblem(load_track("technical"))
        point = problem.clip(np.random.default_rng(1).normal(0, 1, problem.size))
        path = problem.geometry(point)
        line = problem.trajectory(point, "manual")
        assert path.segment_length.sum() == pytest.approx(line.length_m, rel=1e-5)
        np.testing.assert_allclose(
            path.curvature, line.line.state(problem.stations).curvature, atol=1e-12
        )
