"""Physical limits on complete laps, recomputed here from the raw parameters of the vehicles.

The formulas are written again on purpose, from the documentation and without the physics modules.
"""

import math

import numpy as np
import pytest

from chrono import LapResult

GRAVITY = 9.80665
AIR_DENSITY = 1.225
#: Excess accepted at the nodes, where a mean acceleration meets a local curvature. It is a
#: discretisation error of about 2 % at 0.5 m on the tightest corners.
NODAL_TOLERANCE = 0.025


def recomputed_forces(result: LapResult) -> dict[str, np.ndarray]:
    vehicle, lap = result.vehicle, result.telemetry
    pressure = 0.5 * AIR_DENSITY * vehicle.aerodynamics.frontal_area_m2 * lap["speed_mps"] ** 2
    load = vehicle.mass_kg * GRAVITY + pressure * vehicle.aerodynamics.downforce_coefficient
    resistance = (
        pressure * vehicle.aerodynamics.drag_coefficient
        + vehicle.tires.rolling_resistance_coefficient * load
    )
    return {
        "load": load,
        "resistance": resistance,
        "longitudinal": vehicle.mass_kg * lap["longitudinal_acceleration_mps2"] + resistance,
        "lateral": vehicle.mass_kg * lap["speed_mps"] ** 2 * lap["curvature_1pm"],
    }


@pytest.fixture
def forces(any_lap: LapResult) -> dict[str, np.ndarray]:
    return recomputed_forces(any_lap)


def test_all_values_are_finite_and_the_car_never_stops(any_lap: LapResult) -> None:
    for name in any_lap.telemetry:
        if name.startswith(("front_axle", "rear_axle")) and any_lap.physics_model_version < "2":
            assert np.isnan(any_lap.telemetry[name]).all(), "the model 1.0 knows no axle"
        elif name != "state":
            assert np.isfinite(any_lap.telemetry[name]).all(), name
    assert any_lap.telemetry["speed_mps"].min() > 5
    assert 10 < any_lap.lap_time_s < 200


def test_lateral_grip_is_never_exceeded(historical_lap: LapResult) -> None:
    forces = recomputed_forces(historical_lap)
    grip = historical_lap.vehicle.tires.friction_coefficient * forces["load"]
    assert (np.abs(forces["lateral"]) <= grip * (1 + 1e-9)).all()


def test_forces_stay_in_the_friction_ellipse(historical_lap: LapResult) -> None:
    forces = recomputed_forces(historical_lap)
    tires = historical_lap.vehicle.tires
    lateral = forces["lateral"] / (tires.friction_coefficient * forces["load"])
    capacity = tires.friction_coefficient * tires.longitudinal_friction_ratio * forces["load"]
    driving = forces["longitudinal"] > 0
    capacity = np.where(
        driving, capacity * historical_lap.vehicle.transmission.driven_load_fraction, capacity
    )
    usage = np.hypot(forces["longitudinal"] / capacity, lateral)
    assert usage.max() <= 1 + NODAL_TOLERANCE
    # The limit is reached: otherwise the car would not be at its limits.
    assert usage.max() > 0.99


def test_each_axle_stays_in_its_friction_ellipse(axle_lap: LapResult) -> None:
    """Model 2.0: loads, capacities and shares of the forces, axle by axle."""
    forces, lap = recomputed_forces(axle_lap), axle_lap.telemetry
    vehicle, chassis = axle_lap.vehicle, axle_lap.vehicle.chassis
    assert chassis is not None
    weight = vehicle.mass_kg * GRAVITY
    transfer = (
        vehicle.mass_kg
        * lap["longitudinal_acceleration_mps2"]
        * chassis.center_of_gravity_height_m
        / chassis.wheelbase_m
    )
    downforce = forces["load"] - weight
    front = chassis.front_weight_fraction * weight - transfer
    front += chassis.front_downforce_fraction * downforce
    rear = forces["load"] - front
    np.testing.assert_allclose(lap["front_axle_load_n"], front, rtol=1e-9)
    np.testing.assert_allclose(lap["rear_axle_load_n"], rear, rtol=1e-9)
    assert min(front.min(), rear.min()) > 0

    driving = forces["longitudinal"] > 0
    front_share = np.where(driving, chassis.front_drive_fraction, chassis.front_brake_fraction)
    worst = np.zeros(len(lap))
    for load, share, side in (
        (front, front_share, chassis.front_weight_fraction),
        (rear, 1 - front_share, 1 - chassis.front_weight_fraction),
    ):
        ratio = np.maximum(load / (2 * chassis.tire_reference_load_n), 0.25)
        friction = vehicle.tires.friction_coefficient * ratio**-chassis.tire_load_sensitivity
        usage = np.hypot(
            share * forces["longitudinal"] / vehicle.tires.longitudinal_friction_ratio,
            side * forces["lateral"],
        ) / (friction * load)
        worst = np.maximum(worst, usage)
    assert 0.99 < worst.max() <= 1 + NODAL_TOLERANCE
    assert max(lap["front_axle_usage"].max(), lap["rear_axle_usage"].max()) <= 1 + 1e-9
    np.testing.assert_array_equal(
        lap["grip_usage"], np.maximum(lap["front_axle_usage"], lap["rear_axle_usage"])
    )


def test_engine_and_brakes_stay_within_their_capacity(
    any_lap: LapResult, forces: dict[str, np.ndarray]
) -> None:
    vehicle = any_lap.vehicle
    power = forces["longitudinal"] * any_lap.telemetry["speed_mps"]
    wheel_power = 1000 * vehicle.engine.max_power_kw * vehicle.transmission.efficiency
    assert power.max() <= wheel_power * (1 + 1e-9)
    assert -forces["longitudinal"].min() <= vehicle.brakes.max_force_n * (1 + 1e-9)


def test_exported_forces_match_the_recomputed_ones(
    any_lap: LapResult, forces: dict[str, np.ndarray]
) -> None:
    lap = any_lap.telemetry
    np.testing.assert_allclose(lap["longitudinal_force_n"], forces["longitudinal"], atol=1e-6)
    np.testing.assert_allclose(lap["lateral_force_n"], forces["lateral"], atol=1e-6)
    np.testing.assert_allclose(
        lap["drag_force_n"] + lap["rolling_resistance_n"], forces["resistance"], rtol=1e-12
    )
    mass = any_lap.vehicle.mass_kg
    np.testing.assert_allclose(lap["downforce_n"], forces["load"] - mass * GRAVITY, atol=1e-6)
    np.testing.assert_allclose(lap["lateral_acceleration_mps2"], forces["lateral"] / mass)


def test_engine_speed_matches_the_gear(any_lap: LapResult) -> None:
    vehicle, lap = any_lap.vehicle, any_lap.telemetry
    ratios = np.array(vehicle.transmission.gear_ratios)[lap["gear"] - 1]
    wheel_rpm = lap["speed_mps"] / (2 * math.pi * vehicle.wheel_radius_m) * 60
    expected = wheel_rpm * ratios * vehicle.transmission.final_drive_ratio
    np.testing.assert_allclose(lap["engine_speed_rpm"], expected)
    assert expected.max() <= vehicle.engine.power_curve[-1][0] * (1 + 1e-9)


def test_lap_closes_without_any_speed_step(any_lap: LapResult) -> None:
    lap = any_lap.telemetry
    for name in ("x_m", "y_m", "speed_mps", "curvature_1pm"):
        assert lap[name][0] == lap[name][-1]
    turn = lap["heading_rad"][-1] - lap["heading_rad"][0]
    assert abs(turn) == pytest.approx(2 * math.pi)
    change = np.abs(np.diff(lap["speed_mps"]))
    assert change[[0, -1]].max() <= change.max()
    assert change[[0, -1]].max() < 0.1


def test_time_speed_and_distance_are_consistent(any_lap: LapResult) -> None:
    lap = any_lap.telemetry
    dt, speed = np.diff(lap["time_s"]), lap["speed_mps"]
    acceleration = lap["longitudinal_acceleration_mps2"][:-1]
    assert (dt > 0).all()
    np.testing.assert_allclose(speed[:-1] + acceleration * dt, speed[1:], rtol=1e-9)
    np.testing.assert_allclose(
        speed[:-1] * dt + 0.5 * acceleration * dt**2, np.diff(lap["distance_m"]), rtol=1e-9
    )
    assert lap["distance_m"][-1] == any_lap.track.length_m
    assert lap["time_s"][-1] == any_lap.lap_time_s


def test_energy_balance_over_the_lap(any_lap: LapResult, forces: dict[str, np.ndarray]) -> None:
    """The lap starts and ends at the same speed: engine work = resistances + braking work."""
    step = np.diff(any_lap.telemetry["distance_m"])
    # Work on each segment, with the trapezoidal rule for the resistances.
    resistance = 0.5 * (forces["resistance"][:-1] + forces["resistance"][1:]) * step
    kinetic = 0.5 * any_lap.vehicle.mass_kg * np.diff(any_lap.telemetry["speed_mps"] ** 2)
    tyre_work = kinetic + resistance
    engine, brakes = tyre_work[tyre_work > 0].sum(), -tyre_work[tyre_work < 0].sum()
    assert engine == pytest.approx(resistance.sum() + brakes, rel=1e-9)
    available = 1000 * any_lap.vehicle.engine.max_power_kw * any_lap.lap_time_s
    assert 0.2 * available < engine < available


def test_no_spurious_braking_inside_the_corners(any_lap: LapResult) -> None:
    """One braking zone per corner at most: a noisy curvature would add many more."""
    braking = any_lap.telemetry["longitudinal_acceleration_mps2"][:-1] < -1.0
    zones = int((braking & ~np.roll(braking, 1)).sum())
    corners = sum(section.kind != "straight" for section in any_lap.track.sections())
    assert 1 <= zones <= corners
