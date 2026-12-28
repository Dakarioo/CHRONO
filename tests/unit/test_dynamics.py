import math

import pytest

from chrono import Environment, load_vehicle
from chrono.core.errors import ConfigurationError, SolverError
from chrono.physics import VehicleDynamics


@pytest.fixture
def dynamics() -> VehicleDynamics:
    return VehicleDynamics(load_vehicle("touring_race"))


def test_forces_have_the_expected_magnitude(dynamics: VehicleDynamics) -> None:
    # 50 m/s, by hand: q = 0.5 * 1.225 * 2500 = 1531.25 Pa, S = 2.05 m².
    u = 2500.0
    downforce = 1531.25 * 2.05 * 1.20
    load = 1280 * 9.80665 + downforce
    assert dynamics.normal_load(u) == pytest.approx(load)
    assert dynamics.resistance(u) == pytest.approx(1531.25 * 2.05 * 0.48 + 0.013 * load)


@pytest.mark.parametrize("share", [0.0, 0.3, 0.8, 0.999])
def test_longitudinal_grip_lies_on_the_ellipse(dynamics: VehicleDynamics, share: float) -> None:
    u = 900.0
    load = dynamics.normal_load(u)
    curvature = share * 1.42 * load / (1280 * u)
    longitudinal = dynamics.longitudinal_grip(u, curvature) / (1.42 * 1.05 * load)
    assert longitudinal**2 + share**2 == pytest.approx(1.0)
    assert dynamics.longitudinal_grip(u, -curvature) == dynamics.longitudinal_grip(u, curvature)


def test_no_longitudinal_grip_is_left_beyond_the_lateral_limit(dynamics: VehicleDynamics) -> None:
    assert dynamics.longitudinal_grip(900.0, 0.1) == 0.0
    assert dynamics.max_acceleration(900.0, 0.1) < 0
    assert dynamics.max_deceleration(900.0, 0.1) == -dynamics.max_acceleration(900.0, 0.1)


def test_cornering_limit_uses_exactly_the_lateral_grip(dynamics: VehicleDynamics) -> None:
    limit = dynamics.cornering_limit(1 / 60)
    assert dynamics.lateral_usage(limit, 1 / 60) == pytest.approx(1.0)
    assert dynamics.cornering_limit(-1 / 60) == limit


def test_straights_and_fast_curves_have_no_cornering_limit(dynamics: VehicleDynamics) -> None:
    assert dynamics.cornering_limit(0.0) == math.inf
    assert dynamics.cornering_limit(1e-300) == math.inf
    # Downforce alone holds the car below κ = μ k / m.
    threshold = 1.42 * 0.5 * 1.225 * 2.05 * 1.20 / 1280
    assert dynamics.cornering_limit(0.99 * threshold) == math.inf
    assert math.isfinite(dynamics.cornering_limit(1.01 * threshold))


def test_brakes_can_be_the_limit_instead_of_grip() -> None:
    vehicle = load_vehicle("touring_race").with_overrides({"brakes.max_force_n": 5000.0})
    dynamics = VehicleDynamics(vehicle)
    expected = (5000.0 + dynamics.resistance(2500.0)) / 1280
    assert dynamics.max_deceleration(2500.0, 0.0) == pytest.approx(expected)


def test_top_speed_can_be_set_by_the_rev_limiter() -> None:
    vehicle = load_vehicle("prototype").with_overrides({"transmission.final_drive_ratio": 6.0})
    dynamics = VehicleDynamics(vehicle)
    assert dynamics.top_speed_mps == dynamics.powertrain.maximum_speed_mps
    assert dynamics.max_acceleration(dynamics.top_speed_mps**2 * 0.9999, 0.0) > 0


def test_a_vehicle_that_cannot_move_is_reported() -> None:
    vehicle = load_vehicle("club_sport").with_overrides({"engine.max_power_kw": 0.5})
    with pytest.raises(SolverError, match="mouvement"):
        VehicleDynamics(vehicle)


@pytest.mark.parametrize(
    "values", [{"gravity_mps2": 0}, {"air_density_kgpm3": -1}, {"grip_multiplier": math.nan}]
)
def test_invalid_environments_are_refused(values: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError):
        Environment(**values)
