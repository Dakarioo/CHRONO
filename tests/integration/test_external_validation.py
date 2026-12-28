"""The method of the external validation, on laps whose car is known.

The measured laps are not in the repository. Here the engine plays the real car: the calibration
must find its parameters back, and the comparison must find no gap.
"""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from chrono import SimulationSettings, load_track, simulate_lap
from chrono.telemetry.schema import DrivingState
from chrono.vehicles import Vehicle

SCRIPT = Path(__file__).parents[2] / "scripts" / "external_validation.py"
KNOWN = {
    "wheel_power_kw": [180.0, 200.0, 215.0, 230.0, 240.0, 235.0, 215.0],
    "drag_area_m2": 0.80,
    "lateral_grip": 1.15,
    "longitudinal_grip": 1.20,
    "brake_force_n": 9500.0,
}


@pytest.fixture(scope="module")
def study() -> ModuleType:
    spec = importlib.util.spec_from_file_location("external_validation", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # The dataclasses of the script look their module up.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def laps(study: ModuleType):
    """One lap with fast bends, and one with slow exits where the tyres limit the acceleration."""
    return {track: synthetic_lap(study, track) for track in ("fast", "technical")}


def synthetic_lap(study: ModuleType, track: str):
    """A lap of the known car on a flat track, as the sensors would see it."""
    vehicle = Vehicle.from_dict(study.vehicle_data(KNOWN))
    result = simulate_lap(vehicle, load_track(track), settings=SimulationSettings(step_m=0.5))
    data = result.telemetry
    time = np.arange(0.0, result.lap_time_s, study.PERIOD_S)
    time[-1] = result.lap_time_s

    def at(name: str) -> np.ndarray:
        return np.interp(time, data["time_s"], np.asarray(data[name], dtype=float))

    # The driver only opens the throttle fully where the tyres hold the whole power.
    state = np.asarray(data["state"])
    pedal = 1.0 * (state == DrivingState.POWER_LIMITED) + 0.8 * (
        state == DrivingState.TRACTION_LIMITED
    )
    force = at("longitudinal_force_n")
    speed = at("speed_mps")
    return study.MeasuredLap(
        "synthetic",
        1,
        result.lap_time_s,
        {
            "time_s": time,
            "x_m": at("x_m"),
            "y_m": at("y_m"),
            "altitude_m": np.zeros(len(time)),
            "speed_mps": speed,
            "forward_mps2": at("longitudinal_acceleration_mps2"),
            "left_mps2": at("lateral_acceleration_mps2"),
            "up_mps2": np.full(len(time), study.GRAVITY),
            "yaw_rate_radps": at("lateral_acceleration_mps2") / speed,
            "roll_rad": np.zeros(len(time)),
            "throttle": np.interp(time, data["time_s"], pedal),
            "brake": (force < 0).astype(float),
            "clutch": np.zeros(len(time)),
            "engine_rpm": at("engine_speed_rpm"),
        },
    )


def test_calibration_finds_the_known_car(study: ModuleType, laps) -> None:
    found = study.estimate(laps.values())
    used = found["samples"]
    assert used["power"] > 500
    # The perfect driver changes gear early enough never to use the lowest speeds of the engine.
    power = found["wheel_power_kw"][2:]
    assert power == pytest.approx(KNOWN["wheel_power_kw"][2:], rel=0.02)
    assert found["drag_area_m2"] == pytest.approx(KNOWN["drag_area_m2"], rel=0.05)
    # The lateral grip of the car depends on the load: the static load is its reference.
    assert found["lateral_grip"] == pytest.approx(KNOWN["lateral_grip"], rel=0.02)
    assert found["longitudinal_grip"] == pytest.approx(KNOWN["longitudinal_grip"], rel=0.05)
    assert found["brake_force_n"] == pytest.approx(KNOWN["brake_force_n"], rel=0.03)


def test_comparison_of_the_engine_with_itself(study: ModuleType, laps) -> None:
    lap = laps["fast"]
    corners = study.corner_shares(study.lap_track(lap))
    result = study.compare(lap, study.vehicle_data(KNOWN), corners, "check")
    row = result["row"]
    assert abs(row["error_percent"]) < 0.3
    assert row["speed_rms_mps"] < 0.5
    assert row["curvature_rms_1pm"] < 1e-3
    gaps = [corner["engine_min_mps"] - corner["measured_min_mps"] for corner in result["corners"]]
    assert np.abs(gaps).max() < 0.5
    # Without any slope, the separate computation gives the lap of the engine back.
    assert row["flat_check_s"] == pytest.approx(row["engine_s"], rel=0.012)
    assert row["relief_s"] == pytest.approx(row["flat_check_s"], abs=1e-6)


def test_slopes_change_the_speeds(study: ModuleType) -> None:
    """A climb slows the car down, a bank and a compression hold it in a corner."""
    car = study._Car(study.vehicle_data(KNOWN))
    flat = car.longitudinal(1600.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    climb = car.longitudinal(1600.0, 0.0, 0.1, 0.0, 0.0, 1.0)
    assert flat - climb == pytest.approx(0.1 * study.GRAVITY, rel=0.02)
    level = car.cap(0.02, 0.0, 0.0, 0.0)
    assert car.cap(0.02, 0.0, 0.0, -0.05) > level
    assert car.cap(0.02, 0.0, 0.002, 0.0) > level
    # Turning right, the same roll angle leans the wrong way.
    assert car.cap(-0.02, 0.0, 0.0, -0.05) < level


def test_verdict_uses_the_sign_of_the_limits(study: ModuleType) -> None:
    limits = {"share_min": 0.9, "error_max": 2.0}
    result = study.verdict({"share": 0.8, "error": -1.0}, limits)
    assert not result["share"]["passed"]
    assert result["error"]["passed"]
    assert not study.verdict({"share": 1.0, "error": -3.0}, limits)["error"]["passed"]
