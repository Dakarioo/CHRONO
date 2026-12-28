"""Effect of one parameter at a time, all other things being equal."""

import math

import numpy as np
import pytest

from chrono import Environment, SimulationSettings, Vehicle, load_track, load_vehicle, simulate_lap
from chrono.physics import VehicleDynamics
from chrono.simulation import solve_closed_profile, solve_open_profile

COARSE = SimulationSettings(step_m=2.0, physics_model="1.0.0")
STRAIGHT = np.zeros(1001)


def scaled(vehicle: Vehicle, parameter: str, factor: float) -> Vehicle:
    group, name = parameter.split(".") if "." in parameter else (None, parameter)
    value = getattr(getattr(vehicle, group) if group else vehicle, name)
    return vehicle.with_overrides({parameter: value * factor})


@pytest.mark.parametrize("track", ["oval", "technical", "fast"])
@pytest.mark.parametrize("vehicle", ["club_sport", "touring_race", "prototype"])
@pytest.mark.parametrize(
    ("parameter", "factor"),
    [
        ("engine.max_power_kw", 1.15),
        ("tires.friction_coefficient", 1.1),
        ("mass_kg", 0.9),
        ("aerodynamics.drag_coefficient", 0.8),
        ("aerodynamics.downforce_coefficient", 1.1),
        ("tires.rolling_resistance_coefficient", 0.5),
        ("transmission.driven_load_fraction", 1.2),
    ],
)
def test_an_improvement_never_costs_time(
    vehicle: str, track: str, parameter: str, factor: float
) -> None:
    base = load_vehicle(vehicle)
    layout = load_track(track)
    reference = simulate_lap(base, layout, settings=COARSE).lap_time_s
    improved = simulate_lap(scaled(base, parameter, factor), layout, settings=COARSE).lap_time_s
    if parameter == "aerodynamics.downforce_coefficient":
        # Downforce also adds rolling resistance: a small loss is possible on fast tracks.
        assert improved < reference * 1.001
    else:
        assert improved < reference


class TestAcceleration:
    def test_power_helps_only_when_grip_allows_it(self) -> None:
        base = load_vehicle("touring_race")
        weak, strong = (
            VehicleDynamics(base),
            VehicleDynamics(scaled(base, "engine.max_power_kw", 1.3)),
        )
        # Rolling start in first gear: the driven wheels are at the limit of grip in both cases.
        assert weak.max_acceleration(12.0**2, 0) == strong.max_acceleration(12.0**2, 0)
        assert strong.max_acceleration(60.0**2, 0) > weak.max_acceleration(60.0**2, 0)

    def test_acceleration_fades_with_speed_and_never_exceeds_grip(self) -> None:
        vehicle = load_vehicle("club_sport")
        profile = solve_open_profile(VehicleDynamics(vehicle), STRAIGHT, 1.0, initial_speed_mps=0)
        acceleration = profile.acceleration_mps2
        grip = 1.05 * 9.80665 * 0.58 * (1 + 0.05 * 1.85 * 0.5 * 1.225 * 64**2 / (980 * 9.80665))
        assert acceleration.max() < grip
        assert (acceleration > 0).all()
        assert acceleration[-1] < 0.15 * acceleration.max()
        assert (profile.speed_mps >= 0).all()

    def test_standing_start_has_a_plausible_duration(self) -> None:
        """0 to 100 km/h between 5 and 8 s: 163 hp for 980 kg, with ideal gear changes."""
        dynamics = VehicleDynamics(load_vehicle("club_sport"))
        profile = solve_open_profile(dynamics, STRAIGHT, 0.5, initial_speed_mps=0)
        index = int(np.searchsorted(profile.speed_mps, 100 / 3.6))
        assert 5 < profile.duration_s[:index].sum() < 8


class TestBraking:
    @staticmethod
    def distance(vehicle: Vehicle, start: float = 50.0, **environment: float) -> float:
        """Distance needed to slow down from ``start`` to 5 m/s, read on a long braking zone."""
        dynamics = VehicleDynamics(vehicle, Environment(**environment))
        profile = solve_open_profile(dynamics, np.zeros(2001), 0.25, final_speed_mps=5.0)
        assert np.isfinite(profile.speed_mps).all()
        return 0.25 * float((profile.speed_mps < start).sum())

    def test_grip_shortens_braking(self) -> None:
        vehicle = load_vehicle("club_sport")
        distances = [self.distance(vehicle, grip_multiplier=grip) for grip in (0.4, 0.7, 1.0)]
        assert distances == sorted(distances, reverse=True)
        # Mostly friction: the distance is nearly inversely proportional to the grip.
        assert distances[0] / distances[2] == pytest.approx(1 / 0.4, rel=0.1)

    def test_grip_is_useless_when_the_brakes_are_the_limit(self) -> None:
        vehicle = load_vehicle("club_sport").with_overrides({"brakes.max_force_n": 3000.0})
        assert self.distance(vehicle) == self.distance(vehicle, grip_multiplier=1.5)

    def test_downforce_makes_fast_braking_stronger(self) -> None:
        dynamics = VehicleDynamics(load_vehicle("prototype"))
        fast, slow = dynamics.max_deceleration(80.0**2, 0), dynamics.max_deceleration(20.0**2, 0)
        assert slow < fast < 6 * 9.80665

    def test_turning_reduces_braking(self) -> None:
        dynamics = VehicleDynamics(load_vehicle("touring_race"))
        values = [dynamics.max_deceleration(30.0**2, k) for k in (0, 0.005, 0.01, 0.015)]
        assert values == sorted(values, reverse=True)
        assert len(set(values)) == 4


class TestCorners:
    @staticmethod
    def speed(vehicle: Vehicle, radius: float, grip: float = 1.0) -> float:
        dynamics = VehicleDynamics(vehicle, Environment(grip_multiplier=grip))
        return float(solve_closed_profile(dynamics, np.full(300, 1 / radius), 1.0).speed_mps.min())

    @pytest.mark.parametrize("name", ["club_sport", "touring_race", "prototype"])
    def test_tighter_corners_are_slower(self, name: str) -> None:
        speeds = [self.speed(load_vehicle(name), radius) for radius in (15, 30, 60, 120, 240)]
        assert speeds == sorted(speeds)
        assert speeds[0] < speeds[-1]

    @pytest.mark.parametrize("name", ["club_sport", "touring_race", "prototype"])
    def test_more_grip_is_never_slower(self, name: str) -> None:
        speeds = [self.speed(load_vehicle(name), 60, grip) for grip in (0.5, 0.75, 1.0, 1.25)]
        assert speeds == sorted(speeds)

    def test_mass_does_not_matter_without_aerodynamics(self) -> None:
        """Grip and inertia are both proportional to the mass: ``v² = μ g R`` holds for any mass."""
        vehicle = load_vehicle("club_sport").with_overrides(
            {
                "aerodynamics.downforce_coefficient": 0,
                "aerodynamics.drag_coefficient": 0,
                "tires.rolling_resistance_coefficient": 0,
            }
        )
        speeds = [self.speed(scaled(vehicle, "mass_kg", factor), 40) for factor in (0.8, 1, 1.5)]
        assert speeds == pytest.approx([math.sqrt(1.05 * 9.80665 * 40)] * 3)

    def test_mass_hurts_a_car_with_downforce(self) -> None:
        vehicle = load_vehicle("prototype")
        assert self.speed(scaled(vehicle, "mass_kg", 1.2), 100) < self.speed(vehicle, 100)


def test_thinner_air_raises_the_top_speed() -> None:
    vehicle = load_vehicle("prototype")
    altitude = VehicleDynamics(vehicle, Environment(air_density_kgpm3=1.0))
    assert altitude.top_speed_mps > VehicleDynamics(vehicle).top_speed_mps


@pytest.mark.parametrize("track", ["oval", "technical", "fast"])
@pytest.mark.parametrize("name", ["club_sport", "touring_race", "prototype"])
@pytest.mark.parametrize(
    ("parameter", "factor"),
    [
        ("engine.max_power_kw", 1.15),
        ("tires.friction_coefficient", 1.1),
        ("mass_kg", 0.9),
        ("aerodynamics.drag_coefficient", 0.8),
        ("aerodynamics.downforce_coefficient", 1.1),
        ("chassis.tire_reference_load_n", 1.2),
    ],
)
def test_axle_model_reacts_in_the_right_direction(
    name: str, track: str, parameter: str, factor: float
) -> None:
    base, layout = load_vehicle(name), load_track(track)
    settings = SimulationSettings(step_m=2.0, physics_model="2.0.0")
    reference = simulate_lap(base, layout, settings=settings).lap_time_s
    improved = simulate_lap(scaled(base, parameter, factor), layout, settings=settings).lap_time_s
    if parameter == "aerodynamics.downforce_coefficient":
        assert improved < reference * 1.001
    else:
        assert improved < reference
