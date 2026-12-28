import numpy as np
import pytest

from chrono import SimulationSettings, load_track, load_vehicle
from chrono.core.errors import ConfigurationError, ConvergenceError, SolverError
from chrono.physics import VehicleDynamics
from chrono.physics.selection import create_dynamics
from chrono.simulation import braking_profile, solve_closed_profile, solve_open_profile


@pytest.fixture(scope="module")
def dynamics() -> VehicleDynamics:
    return VehicleDynamics(load_vehicle("prototype"))


def test_result_does_not_depend_on_the_first_node(dynamics: VehicleDynamics) -> None:
    mesh = load_track("technical").mesh(1.0)
    reference = solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m)
    for shift in (1, 137, 1200):
        shifted = solve_closed_profile(dynamics, np.roll(mesh.curvature_1pm, shift), mesh.step_m)
        np.testing.assert_allclose(
            shifted.speed_mps, np.roll(reference.speed_mps, shift), rtol=1e-9
        )


def test_mirrored_track_gives_the_same_lap(dynamics: VehicleDynamics) -> None:
    mesh = load_track("technical").mesh(1.0)
    left = solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m)
    right = solve_closed_profile(dynamics, -mesh.curvature_1pm, mesh.step_m)
    assert left.total_time_s == right.total_time_s


def test_no_node_can_go_faster(dynamics: VehicleDynamics) -> None:
    """The profile is the largest admissible one: raising any single node breaks a limit."""
    mesh = load_track("technical").mesh(2.0)
    profile = solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m)
    u, cap = profile.speed_mps**2, profile.speed_cap_mps**2
    k = profile.segment_curvature_1pm
    count, h = len(u), mesh.step_m
    for i in range(count):
        faster = float(u[i]) * (1 + 1e-6)
        before, after = float(u[i - 1]), float(u[(i + 1) % count])
        assert (
            faster > cap[i]
            or (faster - before) / (2 * h) > dynamics.max_acceleration(faster, float(k[i - 1]))
            or (faster - after) / (2 * h) > dynamics.max_deceleration(faster, float(k[i]))
        ), f"node {i} could be faster"


def test_constant_curvature_needs_several_laps_to_settle() -> None:
    """Without any slowest point, the steady speed is only reached lap after lap."""
    vehicle = load_vehicle("club_sport").with_overrides({"tires.friction_coefficient": 2.5})
    dynamics = VehicleDynamics(vehicle)
    curvature = np.full(16, 1 / 64)  # Laps much shorter than the distance needed to settle.
    profile = solve_closed_profile(dynamics, curvature, 1.0)
    assert profile.diagnostics.forward_sweeps > 2
    assert np.ptp(profile.speed_mps) < 1e-6
    u = float(profile.speed_mps[0]) ** 2
    assert dynamics.max_acceleration(u, float(curvature[0])) == pytest.approx(0, abs=1e-6)
    with pytest.raises(ConvergenceError, match="non convergé"):
        solve_closed_profile(dynamics, curvature, 1.0, SimulationSettings(max_sweeps=2))


def test_straight_line_is_stable(dynamics: VehicleDynamics) -> None:
    profile = solve_closed_profile(dynamics, np.zeros(1000), 1.0)
    np.testing.assert_allclose(profile.speed_mps, dynamics.top_speed_mps, rtol=1e-9)
    from_rest = solve_open_profile(dynamics, np.zeros(5001), 1.0, initial_speed_mps=0.0)
    assert np.all(np.diff(from_rest.speed_mps) >= 0)
    assert from_rest.speed_mps[-1] < dynamics.top_speed_mps
    assert np.isfinite(from_rest.duration_s).all()


def test_tiny_curvatures_change_nothing(dynamics: VehicleDynamics) -> None:
    noise = np.random.default_rng(0).normal(0, 1e-9, 1000)
    profile = solve_closed_profile(dynamics, noise, 1.0)
    np.testing.assert_allclose(profile.speed_mps, dynamics.top_speed_mps, rtol=1e-6)


def test_abrupt_curvature_steps_are_handled(dynamics: VehicleDynamics) -> None:
    curvature = np.zeros(1500)
    curvature[700:760] = 1 / 15
    curvature[760:800] = -1 / 12
    profile = solve_closed_profile(dynamics, curvature, 1.0)
    assert np.isfinite(profile.speed_mps).all()
    assert profile.speed_mps.min() > 0
    assert profile.diagnostics.max_acceleration_violation < 1e-6


def test_open_path_respects_its_ends(dynamics: VehicleDynamics) -> None:
    profile = solve_open_profile(
        dynamics, np.zeros(401), 1.0, initial_speed_mps=30.0, final_speed_mps=10.0
    )
    assert profile.speed_mps[0] == pytest.approx(30.0)
    assert profile.speed_mps[-1] == pytest.approx(10.0)
    assert len(profile.speed_mps) == len(profile.duration_s) + 1 == 401


def test_impossible_braking_is_reported(dynamics: VehicleDynamics) -> None:
    with pytest.raises(SolverError, match="trop élevée"):
        solve_open_profile(dynamics, np.zeros(21), 1.0, initial_speed_mps=80.0, final_speed_mps=5.0)


@pytest.mark.parametrize("curvature", [np.zeros(1), np.array([0.0, np.nan]), np.zeros((3, 3))])
def test_invalid_curvatures_are_refused(dynamics: VehicleDynamics, curvature: np.ndarray) -> None:
    with pytest.raises(SolverError):
        solve_closed_profile(dynamics, curvature, 1.0)


def test_mesh_too_coarse_for_the_scheme_is_refused(dynamics: VehicleDynamics) -> None:
    with pytest.raises(ConfigurationError, match="trop grand"):
        solve_closed_profile(dynamics, np.zeros(100), 50.0)


@pytest.mark.parametrize(
    "values",
    [
        {"step_m": 0},
        {"step_m": 51},
        {"closure_tolerance": 0},
        {"max_sweeps": 1},
        {"max_sweeps": 2.5},
    ],
)
def test_invalid_settings_are_refused(values: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError):
        SimulationSettings(**values)  # type: ignore[arg-type]


def test_the_braking_profile_only_forgets_the_engine() -> None:
    """It bounds the profile of a lap from above, and meets it wherever the brakes decide."""
    dynamics = create_dynamics(load_vehicle("touring_race"))
    mesh = load_track("technical").mesh(1.0)
    top = dynamics.powertrain.maximum_speed_mps
    lap = solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m)
    fastest = braking_profile(dynamics, mesh.curvature_1pm, mesh.step_m, ceiling_mps=top)
    assert (fastest >= lap.speed_mps - 1e-9).all()
    braking = lap.origin == -1
    assert braking.sum() > 50
    assert fastest[braking] == pytest.approx(lap.speed_mps[braking], rel=1e-6)
    # An open part of the lap, ended at the speed of the lap, has the same solution.
    part = slice(100, 401)
    opened = braking_profile(
        dynamics,
        mesh.curvature_1pm[part],
        np.full(300, mesh.step_m),
        ceiling_mps=top,
        final_speed_mps=float(fastest[400]),
    )
    assert opened == pytest.approx(fastest[part], rel=1e-9)
