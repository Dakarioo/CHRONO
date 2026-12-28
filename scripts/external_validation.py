"""Comparison of the engine with laps measured on a real car, in two separate steps.

``calibrate`` reads the sessions of the first driver only. It estimates the parameters of the car
that the database does not give, and writes them with the criteria of acceptance. ``evaluate`` reads
that file without changing it, and compares the engine with the laps of the second driver.

The car follows the line that the driver really took, given by the satellites. Nothing is adjusted
on the laps of the second driver. The engine drives perfectly on a flat track: both differences with
the reality are measured and none is corrected.

The columns named ``relief`` are a diagnostic, outside the engine: the same parameters with the
slopes, the vertical curvature and the banking of the real track.

``explain`` measures, once the evaluation is done, what the prediction depends on (on laps of the
calibration) and how regular the real drivers are, next to the virtual ones.

The data comes from ``scripts/fetch_revs.py``. Usage::

    uv run python scripts/external_validation.py calibrate DATA [reports/benchmarks/phase_03]
    uv run python scripts/external_validation.py evaluate DATA [reports/benchmarks/phase_03]
    uv run python scripts/external_validation.py explain DATA [reports/benchmarks/phase_03]
"""

from __future__ import annotations

import copy
import csv
import json
import math
import os
import sys
from collections.abc import Iterable, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import savgol_filter

from chrono import (
    SimulationSettings,
    load_driver,
    load_track,
    load_vehicle,
    simulate_lap,
    simulate_session,
)
from chrono.analysis.corners import CornerCriteria, corner_metrics, decompose
from chrono.telemetry.trace import LapTrace, build_trace, lap_trace
from chrono.tracks import Track
from chrono.tracks.layout import TrackLayout, track_layout
from chrono.tracks.loader import track_from_dict
from chrono.vehicles import Vehicle

CALIBRATION = ("20130810_01_01_01", "20130810_02_01_01", "20130811_01_01_01", "20130811_02_01_01")
EVALUATION = ("20130815_01_01_02", "20130816_01_01_02", "20130817_01_01_02", "20130817_02_01_02")
#: Timing line of this study: a point of the main straight and the direction of travel. It is not
#: the official line, which changes nothing to the time of a flying lap.
GATE_LATITUDE, GATE_LONGITUDE, GATE_EAST, GATE_NORTH = 36.5851466, -121.7574887, -0.34203, -0.93969
#: A lap counts if it is within 3 % of the best one of its session: neither traffic nor slow laps.
REPRESENTATIVE = 1.03
GRAVITY, AIR_DENSITY = 9.80665, 1.225
PERIOD_S, POINT_SPACING_M, STEP_M = 0.01, 5.0, 1.0
#: Share of the measured efforts taken as the limit of the car. Chosen before any prediction.
LIMIT_PERCENTILE = 99.0

#: Parameter file of the database, ``grandsport.csv``.
DOCUMENTED = {
    "mass_kg": 1014.0,
    "wheel_radius_m": 2.01 / (2 * math.pi),
    "gear_ratios": [2.43, 1.61, 1.23, 1.0],
    "final_drive_ratio": 3.77,
    "wheelbase_m": 2.49,
    "front_weight_fraction": 526.0 / 1014.0,
}
#: Neither documented nor measurable here. Common values, whose effect is measured separately.
ASSUMED = {
    "rolling_resistance_coefficient": 0.015,
    "efficiency": 0.92,
    "center_of_gravity_height_m": 0.45,
    "front_brake_fraction": 0.65,
    "tire_load_sensitivity": 0.10,
    "downforce_coefficient": 0.0,
    "frontal_area_m2": 1.8,
}
#: Written before any prediction was computed. Compared with the laps of the evaluation.
CRITERIA = {
    "share_of_laps_not_slower_than_measured_min": 0.95,
    "mean_lap_time_error_percent_max": 5.0,
    "median_speed_rms_mps_max": 3.0,
    "corner_minimum_speed_bias_mps_max": 1.0,
    "corner_minimum_speed_rms_mps_max": 2.0,
    "median_braking_point_error_m_max": 15.0,
}
RPM_KNOTS = np.arange(4000.0, 7001.0, 500.0)

Array = np.ndarray


# Measured laps --------------------------------------------------------------------------------


@dataclass(frozen=True)
class MeasuredLap:
    """One lap, from the timing line to the timing line. The two ends are interpolated."""

    session: str
    number: int
    lap_time_s: float
    data: dict[str, Array]

    @property
    def name(self) -> str:
        return f"{self.session}/{self.number}"


def plane(latitude: Array, longitude: Array) -> tuple[Array, Array]:
    """Local plane coordinates (m) around the timing line, on the WGS 84 ellipsoid."""
    phi = math.radians(GATE_LATITUDE)
    north = 111132.954 - 559.822 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi)
    east = 111412.84 * math.cos(phi) - 93.5 * math.cos(3 * phi)
    return (longitude - GATE_LONGITUDE) * east, (latitude - GATE_LATITUDE) * north


def read_session(directory: Path, session: str) -> list[MeasuredLap]:
    """All the complete laps of a session whose position is known everywhere."""
    path = directory / f"{session}_grandsport_100hz.csv"
    with path.open(encoding="utf-8") as file:
        names = file.readline().strip().split(",")
    table = np.loadtxt(path, delimiter=",", skiprows=1)
    data = {name: table[:, i] for i, name in enumerate(names)}
    time = data["time"]
    if not np.allclose(np.diff(time), PERIOD_S, atol=1e-6):
        raise SystemExit(f"{path.name} : échantillonnage irrégulier")
    x, y = plane(data["latitude"], data["longitude"])
    signals = {
        "x_m": x,
        "y_m": y,
        "altitude_m": smooth(data["altitude"], 0.5),
        "speed_mps": smooth(data["horizontalSpeed"], 0.3),
        "forward_mps2": smooth(data["axCG"], 0.3),
        "left_mps2": smooth(data["ayCG"], 0.3),
        "up_mps2": smooth(data["azCG"], 0.3),
        "yaw_rate_radps": np.radians(smooth(data["yawRate"], 0.3)),
        "roll_rad": np.radians(smooth(data["rollAngle"], 0.3)),
        "throttle": data["throttle"] / 100.0,
        "brake": data["brake"] / 100.0,
        "clutch": data["clutch"] / 100.0,
        "engine_rpm": data["engineSpeed"],
    }
    along = x * GATE_EAST + y * GATE_NORTH
    across = y * GATE_EAST - x * GATE_NORTH
    crossed = (along[:-1] < 0) & (along[1:] >= 0) & (np.abs(across[:-1]) < 20)
    starts = np.nonzero(crossed & (data["horizontalSpeed"][:-1] > 10))[0]
    shares = -along[starts] / (along[starts + 1] - along[starts])
    laps = []
    for number, (a, b, f, g) in enumerate(
        zip(starts[:-1], starts[1:], shares[:-1], shares[1:], strict=True), start=1
    ):
        cut = {}
        for name, values in signals.items():
            first = values[a] + f * (values[a + 1] - values[a])
            last = values[b] + g * (values[b + 1] - values[b])
            cut[name] = np.concatenate([[first], values[a + 1 : b + 1], [last]])
        begin, end = (time[a] + f * PERIOD_S, time[b] + g * PERIOD_S)
        cut["time_s"] = np.concatenate([[0.0], time[a + 1 : b + 1] - begin, [end - begin]])
        if np.isfinite(cut["x_m"]).all():
            laps.append(MeasuredLap(session, number, float(end - begin), cut))
    return laps


def smooth(values: Array, window_s: float) -> Array:
    """Local parabola over a short window. The gaps of the positions stay gaps."""
    count = 2 * round(window_s / PERIOD_S / 2) + 1
    return np.asarray(savgol_filter(values, count, 2, mode="nearest"))


def representative(laps: list[MeasuredLap]) -> list[MeasuredLap]:
    limit = REPRESENTATIVE * min(lap.lap_time_s for lap in laps)
    return [lap for lap in laps if lap.lap_time_s <= limit]


# Calibration ----------------------------------------------------------------------------------


def estimate(laps: Iterable[MeasuredLap]) -> dict[str, Any]:
    """Power, drag and grip of the car, from the accelerations felt by its body.

    These accelerations include the weight projected by the slope and by the banking. They give the
    forces of the tyres directly, without knowing the track.
    """
    d = {name: np.concatenate([lap.data[name] for lap in laps]) for name in LAP_CHANNELS}
    mass, speed = DOCUMENTED["mass_kg"], d["speed_mps"]
    forward, left = d["forward_mps2"], d["left_mps2"]
    normal = np.maximum(d["up_mps2"], 1.0)
    rolling = ASSUMED["rolling_resistance_coefficient"]

    # Full throttle, away from the gear changes: m a v + Cr N v = P(rpm) - ½ ρ S Cx v³.
    full = (d["throttle"] > 0.85) & (d["brake"] < 0.03) & (d["clutch"] < 0.05)
    full &= (np.abs(left) < 3.0) & (speed > 18.0)
    full &= (d["engine_rpm"] > RPM_KNOTS[0]) & (d["engine_rpm"] < RPM_KNOTS[-1])
    margin = round(0.15 / PERIOD_S)
    full &= np.roll(full, margin) & np.roll(full, -margin)
    rpm = d["engine_rpm"][full]
    knots = np.eye(len(RPM_KNOTS))
    columns = [np.interp(rpm, RPM_KNOTS, row) for row in knots] + [-(speed[full] ** 3)]
    target = (forward[full] + rolling * normal[full]) * speed[full]
    solution = np.linalg.lstsq(np.column_stack(columns), target, rcond=None)[0]
    wheel_power = mass * solution[:-1]
    drag_area = 2.0 * mass * solution[-1] / AIR_DENSITY

    # Limits of the tyres and of the brakes: a high share of what the driver really used.
    cornering = (np.abs(forward) < 0.15 * normal) & (np.abs(left) > 0.5 * normal)
    cornering &= (speed > 14.0) & (speed < 36.0)
    lateral = np.percentile((np.abs(left) / normal)[cornering], LIMIT_PERCENTILE)
    drag = 0.5 * AIR_DENSITY * drag_area * speed**2 / mass
    braking = (d["brake"] > 0.5) & (np.abs(left) < 0.3 * normal) & (speed > 20.0)
    brakes = np.percentile((-forward - drag - rolling * normal)[braking], LIMIT_PERCENTILE)
    leaving = (d["throttle"] > 0.6) & (np.abs(left) < 0.4 * normal) & (speed > 16.0)
    leaving &= speed < 26.0
    pull = ((forward + drag) / normal + rolling)[leaving]
    traction = float(np.percentile(pull, LIMIT_PERCENTILE))
    height = ASSUMED["center_of_gravity_height_m"] / DOCUMENTED["wheelbase_m"]
    rear = 1.0 - DOCUMENTED["front_weight_fraction"] + traction * height
    return {
        "wheel_power_kw": [round(float(value) / 1e3, 1) for value in wheel_power],
        "drag_area_m2": round(float(drag_area), 4),
        "lateral_grip": round(float(lateral), 4),
        "longitudinal_grip": round(traction / rear, 4),
        "brake_force_n": round(float(brakes * mass), 0),
        "samples": {
            "power": int(full.sum()),
            "cornering": int(cornering.sum()),
            "braking": int(braking.sum()),
            "traction": int(leaving.sum()),
        },
    }


LAP_CHANNELS = (
    "speed_mps",
    "forward_mps2",
    "left_mps2",
    "up_mps2",
    "throttle",
    "brake",
    "clutch",
    "engine_rpm",
)


def vehicle_data(found: Mapping[str, Any]) -> dict[str, Any]:
    """File of the car for the engine: documented, estimated and assumed values together."""
    power = np.array(found["wheel_power_kw"]) / ASSUMED["efficiency"]
    largest = float(power.max())
    # Below the first knot, the torque is taken as constant.
    low = 2500.0
    curve = [[low, float(power[0]) * low / RPM_KNOTS[0] / largest]]
    curve += [[float(r), float(p) / largest] for r, p in zip(RPM_KNOTS, power, strict=True)]
    weight = DOCUMENTED["mass_kg"] * GRAVITY
    return {
        "id": "measured_grand_sport",
        "name": "Corvette Grand Sport 1963, calée sur des mesures",
        "mass_kg": DOCUMENTED["mass_kg"],
        "wheel_radius_m": DOCUMENTED["wheel_radius_m"],
        "aerodynamics": {
            "drag_coefficient": found["drag_area_m2"] / ASSUMED["frontal_area_m2"],
            "frontal_area_m2": ASSUMED["frontal_area_m2"],
            "downforce_coefficient": ASSUMED["downforce_coefficient"],
        },
        "tires": {
            "friction_coefficient": found["lateral_grip"],
            "longitudinal_friction_ratio": found["longitudinal_grip"] / found["lateral_grip"],
            "rolling_resistance_coefficient": ASSUMED["rolling_resistance_coefficient"],
        },
        "engine": {"max_power_kw": largest, "power_curve": curve},
        "transmission": {
            "efficiency": ASSUMED["efficiency"],
            "gear_ratios": DOCUMENTED["gear_ratios"],
            "final_drive_ratio": DOCUMENTED["final_drive_ratio"],
            "driven_load_fraction": 0.6,
        },
        "brakes": {"max_force_n": found["brake_force_n"]},
        "chassis": {
            "wheelbase_m": DOCUMENTED["wheelbase_m"],
            "center_of_gravity_height_m": ASSUMED["center_of_gravity_height_m"],
            "front_weight_fraction": DOCUMENTED["front_weight_fraction"],
            "front_downforce_fraction": 0.5,
            "front_drive_fraction": 0.0,
            "front_brake_fraction": ASSUMED["front_brake_fraction"],
            "tire_load_sensitivity": ASSUMED["tire_load_sensitivity"],
            "tire_reference_load_n": weight / 4.0,
        },
    }


# Line and comparison --------------------------------------------------------------------------


def closed_line(lap: MeasuredLap) -> tuple[Array, Array]:
    """Points of the line every few metres, and distance of each sample. The loop is closed.

    The two ends of a lap are not at the same place across the track. The gap, a few metres at most,
    is spread over the whole lap.
    """
    x, y = lap.data["x_m"], lap.data["y_m"]
    distance = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    share = distance / distance[-1]
    x, y = x - share * (x[-1] - x[0]), y - share * (y[-1] - y[0])
    count = round(distance[-1] / POINT_SPACING_M)
    at = distance[-1] * np.arange(count) / count
    return np.column_stack([np.interp(at, distance, x), np.interp(at, distance, y)]), share


def lap_track(lap: MeasuredLap, corners: list[dict[str, Any]] | None = None) -> Track:
    """The line of the driver as a track of the engine, with the usual smoothing of points."""
    points, _ = closed_line(lap)
    data: dict[str, Any] = {
        "id": "measured_line",
        "name": "Ligne mesurée",
        "points": points.tolist(),
        "points_noise_m": "auto",
    }
    if corners is None:
        return track_from_dict(data)
    length = track_from_dict(data).length_m
    data["corners"] = [
        {k: v * length if k.endswith("_m") else v for k, v in corner.items()} for corner in corners
    ]
    return track_from_dict(data)


def corner_shares(track: Track) -> list[dict[str, Any]]:
    """Corners detected on one line, as shares of the lap, to find them again on the others."""
    return [
        {
            "id": corner.id,
            "name": corner.name,
            "start_m": corner.start_m / track.length_m,
            "apex_m": corner.apex_m / track.length_m,
            "end_m": corner.end_m / track.length_m,
        }
        for corner in track_layout(track).corners
    ]


def measured_trace(lap: MeasuredLap, track: Track) -> LapTrace:
    """The measured lap in the format of the analyses of CHRONO."""
    _, share = closed_line(lap)
    d = lap.data
    return build_trace(
        lap.name,
        {
            "track_distance_m": share * track.length_m,
            "time_s": d["time_s"],
            "speed_mps": d["speed_mps"],
            "longitudinal_acceleration_mps2": np.gradient(d["speed_mps"], d["time_s"]),
            "throttle": np.clip(d["throttle"], 0.0, 1.0),
            "brake": np.clip(d["brake"], 0.0, 1.0),
        },
    )


def compare(
    lap: MeasuredLap, vehicle: Mapping[str, Any], corners: list[dict[str, Any]], role: str
) -> dict[str, Any]:
    """The engine against one measured lap, on the line of that lap."""
    track = lap_track(lap, corners)
    settings = SimulationSettings(step_m=STEP_M)
    result = simulate_lap(Vehicle.from_dict(vehicle), track, settings=settings)
    measured, computed = measured_trace(lap, track), lap_trace(result, "moteur")
    layout = track_layout(track)
    at = np.linspace(0.0, track.length_m, 2001)[:-1]
    real, engine = measured.speed_at(at), computed.speed_at(at)
    with_relief = relief_lap(lap, track, vehicle, relief=True)
    flat = relief_lap(lap, track, vehicle, relief=False)
    gap = engine - real
    position = np.linspace(0.0, 1.0, 2001)[:-1]
    relief_speed = np.interp(position, with_relief[0], with_relief[1])
    split = decompose(measured, computed, layout)
    phases: dict[str, float] = {}
    for part in split.phases:
        phases[part.phase.name] = phases.get(part.phase.name, 0.0) + part.delta_s
    row: dict[str, Any] = {
        "role": role,
        "session": lap.session,
        "lap": lap.number,
        "measured_s": lap.lap_time_s,
        "engine_s": result.lap_time_s,
        "error_percent": 100.0 * (result.lap_time_s / lap.lap_time_s - 1.0),
        "speed_bias_mps": float(gap.mean()),
        "speed_rms_mps": float(np.sqrt((gap**2).mean())),
        "speed_correlation": float(np.corrcoef(real, engine)[0, 1]),
        "measured_top_mps": float(real.max()),
        "engine_top_mps": float(engine.max()),
        "relief_s": with_relief[2],
        "relief_error_percent": 100.0 * (with_relief[2] / lap.lap_time_s - 1.0),
        "relief_speed_rms_mps": float(np.sqrt(((relief_speed - real) ** 2).mean())),
        "flat_check_s": flat[2],
        "curvature_rms_1pm": curvature_error(lap, track),
        **{f"{name}_delta_s": value for name, value in sorted(phases.items())},
    }
    return {
        "row": row,
        "corners": corner_rows(
            lap, role, layout, measured, computed, relief_trace(with_relief, track)
        ),
        "profile": np.column_stack([real, engine, relief_speed]),
    }


def corner_rows(
    lap: MeasuredLap,
    role: str,
    layout: TrackLayout,
    measured: LapTrace,
    computed: LapTrace,
    relief: LapTrace,
) -> list[dict[str, Any]]:
    """Speeds and braking points of the driver and of the engine in each corner."""
    criteria = CornerCriteria()
    rows = []
    for corner, real, engine, sloped in zip(
        layout.corners,
        corner_metrics(measured, layout, criteria),
        corner_metrics(computed, layout, criteria),
        corner_metrics(relief, layout, criteria),
        strict=True,
    ):
        braking = None
        if real.braking and engine.braking:
            half = layout.length_m / 2
            shift = engine.braking.start_m - real.braking.start_m
            braking = (shift + half) % layout.length_m - half
        rows.append(
            {
                "role": role,
                "session": lap.session,
                "lap": lap.number,
                "corner": corner.number,
                "measured_min_mps": real.minimum_speed_mps,
                "engine_min_mps": engine.minimum_speed_mps,
                "relief_min_mps": sloped.minimum_speed_mps,
                "measured_braking_m": real.braking.start_m if real.braking else None,
                "engine_braking_m": engine.braking.start_m if engine.braking else None,
                "braking_error_m": braking,
            }
        )
    return rows


def relief_trace(lap: tuple[Array, Array, float], track: Track) -> LapTrace:
    share, speed, _ = lap
    steps = 2.0 * np.diff(share) * track.length_m / (speed[1:] + speed[:-1])
    return build_trace(
        "relief",
        {
            "track_distance_m": share * track.length_m,
            "time_s": np.concatenate([[0.0], np.cumsum(steps)]),
            "speed_mps": speed,
        },
    )


def curvature_error(lap: MeasuredLap, track: Track) -> float:
    """Difference with the curvature seen by the gyroscope, which does not use the satellites."""
    _, share = closed_line(lap)
    inertial = smooth(lap.data["yaw_rate_radps"] / np.maximum(lap.data["speed_mps"], 5.0), 0.5)
    line = track.centerline.evaluate(np.mod(share * track.length_m, track.length_m)).curvature
    return float(np.sqrt(np.mean((inertial - line) ** 2)))


# Relief, outside the engine -------------------------------------------------------------------


def relief_lap(
    lap: MeasuredLap, track: Track, vehicle: Mapping[str, Any], *, relief: bool
) -> tuple[Array, Array, float]:
    """Share of the lap, speed and lap time of the same car with the slopes of the real track.

    Quasi-static, two axles, explicit steps of 1 m. Without relief, it must give the time of the
    engine back: that is its only validation. The banking comes from the roll angle of the body,
    which also leans on its springs: it is somewhat underestimated.
    """
    count = round(track.length_m / STEP_M)
    step = track.length_m / count
    at = step * np.arange(count)
    curvature = track.centerline.evaluate(at + 0.5 * step).curvature
    slope, bend, bank = (np.zeros(count) for _ in range(3))
    if relief:
        _, share = closed_line(lap)
        where = share * track.length_m
        altitude = np.interp(at, where, lap.data["altitude_m"])
        slope = np.asarray(savgol_filter(altitude, 41, 3, deriv=1, delta=step, mode="wrap"))
        bend = np.asarray(savgol_filter(altitude, 41, 3, deriv=2, delta=step, mode="wrap"))
        roll = np.interp(at, where, lap.data["roll_rad"])
        bank = np.asarray(savgol_filter(roll, 41, 2, mode="wrap"))
    car = _Car(vehicle)
    caps = [car.cap(*values) for values in zip(curvature, slope, bend, bank, strict=True)]
    slowest = int(np.argmin(caps))
    u = np.array(caps)
    for _ in range(2):
        for i in range(slowest, slowest + count):
            j, k = i % count, (i + 1) % count
            a = car.longitudinal(u[j], curvature[j], slope[j], bend[j], bank[j], 1.0)
            u[k] = min(u[k], max(u[j] + 2.0 * step * a, 1.0))
        for i in range(slowest + count, slowest, -1):
            j, k = i % count, (i - 1) % count
            a = car.longitudinal(u[j], curvature[k], slope[k], bend[k], bank[k], -1.0)
            u[k] = min(u[k], max(u[j] - 2.0 * step * a, 1.0))
    speed = np.sqrt(u)
    closed = np.append(speed, speed[0])
    time = float((2.0 * step / (closed[1:] + closed[:-1])).sum())
    return np.linspace(0.0, 1.0, count + 1), closed, time


class _Car:
    def __init__(self, data: Mapping[str, Any]) -> None:
        self.mass = data["mass_kg"]
        aero, tires, chassis = data["aerodynamics"], data["tires"], data["chassis"]
        self.drag = 0.5 * AIR_DENSITY * aero["drag_coefficient"] * aero["frontal_area_m2"]
        self.grip, self.ratio = tires["friction_coefficient"], tires["longitudinal_friction_ratio"]
        self.rolling = tires["rolling_resistance_coefficient"]
        self.front = chassis["front_weight_fraction"]
        self.transfer = chassis["center_of_gravity_height_m"] / chassis["wheelbase_m"]
        self.balance = chassis["front_brake_fraction"]
        self.k, self.load = chassis["tire_load_sensitivity"], chassis["tire_reference_load_n"]
        self.brakes = data["brakes"]["max_force_n"]
        engine, box = data["engine"], data["transmission"]
        self.rpm, share = np.array(engine["power_curve"]).T
        self.power = 1e3 * engine["max_power_kw"] * box["efficiency"] * share
        self.turns = [
            30.0 / math.pi * ratio * box["final_drive_ratio"] / data["wheel_radius_m"]
            for ratio in box["gear_ratios"]
        ]

    def capacity(self, load: float) -> float:
        ratio = max(load / (2.0 * self.load), 0.25)
        return max(load, 0.0) * self.grip * float(ratio**-self.k)

    def cap(self, curvature: float, slope: float, bend: float, bank: float) -> float:
        """Highest squared speed in the corner, by bisection."""
        low, high = 1.0, 80.0**2
        for _ in range(40):
            middle = 0.5 * (low + high)
            load = self.mass * (GRAVITY / math.hypot(1.0, slope) + middle * bend)
            side = self.mass * abs(middle * curvature + GRAVITY * math.sin(bank))
            fine = all(
                part * side <= self.capacity(part * load) for part in (self.front, 1 - self.front)
            )
            low, high = (middle, high) if fine and load > 0 else (low, middle)
        return low

    def drive(self, speed: float) -> float:
        """Force of the engine at the wheels, in the best gear."""
        best = 0.0
        for turns in self.turns:
            rpm = max(turns * speed, float(self.rpm[0]))
            if rpm <= self.rpm[-1]:
                force = float(np.interp(rpm, self.rpm, self.power)) / (rpm / turns)
                best = max(best, force)
        return best

    def longitudinal(
        self, u: float, curvature: float, slope: float, bend: float, bank: float, way: float
    ) -> float:
        """Largest acceleration (``way`` = 1) or deceleration (-1), as a signed acceleration."""
        weight = GRAVITY / math.hypot(1.0, slope)
        load = self.mass * max(weight + u * bend, 0.0)
        side = self.mass * abs(u * curvature + GRAVITY * math.sin(bank))
        resistance = self.drag * u + self.rolling * load + self.mass * weight * slope
        force = 0.0
        for _ in range(4):
            shift = force * self.transfer
            axles = [
                (self.front * load - shift, self.front),
                ((1 - self.front) * load + shift, 1 - self.front),
            ]
            room = [
                self.ratio * math.sqrt(max(self.capacity(n) ** 2 - (part * side) ** 2, 0.0))
                for n, part in axles
            ]
            if way > 0:
                force = min(self.drive(math.sqrt(u)), room[1])
            else:
                shared = min(room[0] / self.balance, room[1] / (1 - self.balance))
                force = -min(self.brakes, shared)
        return (force - resistance) / self.mass


# Steps ----------------------------------------------------------------------------------------


def _compare(job: tuple[MeasuredLap, dict[str, Any], list[dict[str, Any]], str]) -> dict[str, Any]:
    return compare(*job)


def read_all(directory: Path, sessions: tuple[str, ...]) -> dict[str, list[MeasuredLap]]:
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        found = pool.map(read_session, [directory] * len(sessions), sessions)
        return dict(zip(sessions, found, strict=True))


def run(
    laps: list[MeasuredLap], vehicle: dict[str, Any], corners: list[dict[str, Any]], role: str
) -> list[dict[str, Any]]:
    jobs = [(lap, vehicle, corners, role) for lap in laps]
    with ProcessPoolExecutor(min(12, os.cpu_count() or 1)) as pool:
        return list(pool.map(_compare, jobs))


def calibrate(directory: Path, output: Path) -> None:
    sessions = read_all(directory, CALIBRATION)
    kept = {name: representative(laps) for name, laps in sessions.items()}
    laps = [lap for group in kept.values() for lap in group]
    found = estimate(laps)
    best = min(laps, key=lambda lap: lap.lap_time_s)
    data = {
        "source": "https://purl.stanford.edu/tt103jr6546",
        "license": "ODC-By 1.0",
        "calibration_sessions": list(CALIBRATION),
        "evaluation_sessions": list(EVALUATION),
        "representative_laps": {
            name: [lap.number for lap in group] for name, group in kept.items()
        },
        "limit_percentile": LIMIT_PERCENTILE,
        "criteria": CRITERIA,
        "documented": DOCUMENTED,
        "assumed": ASSUMED,
        "estimated": found,
        "estimated_by_session": {name: estimate(group) for name, group in kept.items()},
        "corners": corner_shares(lap_track(best)),
        "vehicle": vehicle_data(found),
    }
    output.mkdir(parents=True, exist_ok=True)
    path = output / "external_calibration.json"
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({k: data[k] for k in ("estimated", "estimated_by_session")}, indent=1))
    print(f"{len(laps)} tours de calage, {len(data['corners'])} virages, {path}")


def evaluate(directory: Path, output: Path) -> None:
    frozen = json.loads((output / "external_calibration.json").read_text(encoding="utf-8"))
    results = []
    for role, names in (("calibration", CALIBRATION), ("evaluation", EVALUATION)):
        laps = [
            lap for group in read_all(directory, names).values() for lap in representative(group)
        ]
        results += run(laps, frozen["vehicle"], frozen["corners"], role)
    rows = [result["row"] for result in results]
    write(output / "external_laps.csv", rows)
    corners = [row for result in results for row in result["corners"]]
    write(output / "external_corners.csv", corners)
    summary = {role: summarize(rows, corners, role) for role in ("calibration", "evaluation")}
    # What a copy of the first driver would give: his mean speed at each place of the track.
    roles = np.array([row["role"] for row in rows])
    profiles = np.array([result["profile"] for result in results])
    usual = profiles[roles == "calibration", :, 0].mean(axis=0)
    others = profiles[roles == "evaluation", :, 0]
    summary["other_driver_speed_rms_mps"] = float(
        np.median(np.sqrt(((others - usual) ** 2).mean(axis=1)))
    )
    summary["verdict"] = verdict(summary["evaluation"], frozen["criteria"])
    path = output / "external_summary.json"
    path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    best = min(
        (i for i, row in enumerate(rows) if row["role"] == "evaluation"),
        key=lambda i: rows[i]["measured_s"],
    )
    names_ = ("measured_mps", "engine_mps", "relief_mps")
    write(
        output / "external_profile.csv",
        [
            {"share": index / 2000, **dict(zip(names_, values, strict=True))}
            for index, values in enumerate(profiles[best].tolist())
        ],
    )
    print(json.dumps(summary, indent=1, ensure_ascii=False))


#: Changes of one parameter at a time: a value, or a factor of the calibrated value.
VALUES = {
    "chassis.center_of_gravity_height_m": (0.35, 0.55),
    "chassis.front_brake_fraction": (0.55, 0.75),
    "chassis.tire_load_sensitivity": (0.0, 0.2),
    "tires.rolling_resistance_coefficient": (0.01, 0.02),
}
FACTORS = {
    "tires.friction_coefficient": (0.95, 0.9, 0.85),
    "tires.longitudinal_friction_ratio": (0.9,),
    "engine.max_power_kw": (0.95, 1.05),
    "aerodynamics.drag_coefficient": (0.9, 1.1),
    "brakes.max_force_n": (0.8, 1.2),
}
VIRTUAL = tuple(
    ("touring_race", track, driver)
    for track in ("technical", "fast")
    for driver in ("cautious", "attacker", "erratic")
)


def _changed(vehicle: dict[str, Any], path: str, value: float, factor: bool) -> dict[str, Any]:
    data = copy.deepcopy(vehicle)
    section, name = path.split(".")
    data[section][name] = data[section][name] * value if factor else value
    return data


def _lap_times(job: tuple[dict[str, Any], list[Track]]) -> list[float]:
    vehicle, tracks = job
    settings = SimulationSettings(step_m=STEP_M)
    return [
        simulate_lap(Vehicle.from_dict(vehicle), track, settings=settings).lap_time_s
        for track in tracks
    ]


def explain(directory: Path, output: Path) -> None:
    frozen = json.loads((output / "external_calibration.json").read_text(encoding="utf-8"))
    base = frozen["vehicle"]
    laps = representative(read_session(directory, CALIBRATION[-1]))[:4]
    tracks = [lap_track(lap) for lap in laps]
    changes = [(path, value, False) for path, values in VALUES.items() for value in values]
    changes += [(path, value, True) for path, values in FACTORS.items() for value in values]
    jobs = [(base, tracks), *((_changed(base, *change), tracks) for change in changes)]
    with ProcessPoolExecutor(min(12, os.cpu_count() or 1)) as pool:
        times = [float(np.mean(values)) for values in pool.map(_lap_times, jobs)]
        virtual = list(pool.map(_virtual_regularity, VIRTUAL))
    rows = [
        {
            "parameter": path,
            "change": f"x {value:g}" if factor else f"= {value:g}",
            "lap_time_s": time,
            "effect_s": time - times[0],
            "effect_percent": 100.0 * (time / times[0] - 1.0),
        }
        for (path, value, factor), time in zip(changes, times[1:], strict=True)
    ]
    write(output / "external_sensitivity.csv", rows)
    real = []
    for role, names in (("calibration", CALIBRATION), ("evaluation", EVALUATION)):
        for name, group in read_all(directory, names).items():
            kept = representative(group)
            if len(kept) < 5:
                continue
            corners = [lap_track(lap, frozen["corners"]) for lap in kept]
            traces = [measured_trace(lap, line) for lap, line in zip(kept, corners, strict=True)]
            layouts = [track_layout(line) for line in corners]
            real.append(regularity(f"{role} {name}", traces, layouts))
    write(output / "external_regularity.csv", real + virtual)
    for row in [*rows, *real, *virtual]:
        print(row)


def _virtual_regularity(case: tuple[str, str, str]) -> dict[str, Any]:
    vehicle, track, driver = case
    session = simulate_session(
        load_vehicle(vehicle), load_track(track), load_driver(driver), laps=20, seed=5
    )
    traces = [session.trace(lap.number) for lap in session.laps if lap.valid]
    layout = track_layout(load_track(track))
    return regularity(f"virtual {track} {driver}", traces, [layout] * len(traces))


def regularity(name: str, traces: list[LapTrace], layouts: list[TrackLayout]) -> dict[str, Any]:
    """Spread of the laps of one session: time, lowest speeds and braking points.

    The spreads are medians over the corners. A braking point counts if most laps have one.
    """
    times = np.array([trace.lap_time_s for trace in traces])
    metrics = [corner_metrics(trace, layout) for trace, layout in zip(traces, layouts, strict=True)]
    speeds = np.array([[corner.minimum_speed_mps for corner in lap] for lap in metrics])
    spreads = []
    for index in range(len(metrics[0])):
        length = layouts[0].length_m
        starts = [
            lap[index].braking.start_m / layout.length_m
            for lap, layout in zip(metrics, layouts, strict=True)
            if lap[index].braking
        ]
        if len(starts) > len(metrics) / 2:
            shares = np.array(starts)
            shares = np.mod(shares - shares[0] + 0.5, 1.0) - 0.5
            spreads.append(float(shares.std(ddof=1)) * length)
    return {
        "session": name,
        "laps": len(traces),
        "mean_lap_time_s": float(times.mean()),
        "lap_time_std_s": float(times.std(ddof=1)),
        "lap_time_std_percent": float(100 * times.std(ddof=1) / times.mean()),
        "minimum_speed_std_mps": float(np.median(speeds.std(axis=0, ddof=1))),
        "braking_point_std_m": float(np.median(spreads)),
    }


def summarize(
    rows: list[dict[str, Any]], corners: list[dict[str, Any]], role: str
) -> dict[str, Any]:
    mine = [row for row in rows if row["role"] == role]
    turns = [row for row in corners if row["role"] == role]
    column = {name: np.array([row[name] for row in mine]) for name in mine[0] if name != "role"}
    gap = np.array([row["engine_min_mps"] - row["measured_min_mps"] for row in turns])
    relief = np.array([row["relief_min_mps"] - row["measured_min_mps"] for row in turns])
    braking = np.array(
        [row["braking_error_m"] for row in turns if row["braking_error_m"] is not None]
    )
    return {
        "laps": len(mine),
        "measured_mean_s": float(column["measured_s"].mean()),
        "measured_std_s": float(column["measured_s"].std(ddof=1)),
        "engine_mean_s": float(column["engine_s"].mean()),
        "mean_lap_time_error_percent": float(column["error_percent"].mean()),
        "worst_lap_time_error_percent": float(np.abs(column["error_percent"]).max()),
        "share_of_laps_not_slower_than_measured": float((column["error_percent"] <= 0).mean()),
        "median_speed_rms_mps": float(np.median(column["speed_rms_mps"])),
        "mean_speed_bias_mps": float(column["speed_bias_mps"].mean()),
        "median_speed_correlation": float(np.median(column["speed_correlation"])),
        "corner_minimum_speed_bias_mps": float(gap.mean()),
        "corner_minimum_speed_rms_mps": float(np.sqrt((gap**2).mean())),
        "median_braking_point_error_m": float(np.median(np.abs(braking))),
        "median_signed_braking_point_error_m": float(np.median(braking)),
        "braking_points_compared": len(braking),
        "median_curvature_rms_1pm": float(np.median(column["curvature_rms_1pm"])),
        "relief_mean_lap_time_error_percent": float(column["relief_error_percent"].mean()),
        "relief_median_speed_rms_mps": float(np.median(column["relief_speed_rms_mps"])),
        "relief_corner_minimum_speed_bias_mps": float(relief.mean()),
        "relief_corner_minimum_speed_rms_mps": float(np.sqrt((relief**2).mean())),
        "flat_check_difference_percent": float(
            np.abs(100 * (column["flat_check_s"] / column["engine_s"] - 1)).max()
        ),
    }


def verdict(found: Mapping[str, float], criteria: Mapping[str, float]) -> dict[str, Any]:
    """Compare the evaluation with the criteria written beforehand."""
    result: dict[str, Any] = {}
    for name, limit in criteria.items():
        key, side = name.rsplit("_", 1)
        value = found[key]
        passed = value >= limit if side == "min" else abs(value) <= limit
        result[key] = {"value": value, "limit": limit, "passed": bool(passed)}
    return result


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    names = list(dict.fromkeys(name for row in rows for name in row))
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, names, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()})


def main() -> None:
    steps = {"calibrate": calibrate, "evaluate": evaluate, "explain": explain}
    if len(sys.argv) < 3 or sys.argv[1] not in steps:
        raise SystemExit(__doc__)
    output = Path(sys.argv[3] if len(sys.argv) > 3 else "reports/benchmarks/phase_03")
    steps[sys.argv[1]](Path(sys.argv[2]), output)


if __name__ == "__main__":
    main()
