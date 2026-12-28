"""Simulation of a flying lap: from the inputs to the telemetry."""

from __future__ import annotations

import logging
import math
import time

import numpy as np

from chrono.physics.dynamics import VehicleDynamics
from chrono.physics.environment import Environment
from chrono.simulation.settings import SimulationSettings
from chrono.simulation.speed_profile import SpeedProfile, solve_closed_profile
from chrono.telemetry.result import LapResult
from chrono.telemetry.schema import DrivingState, Telemetry
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import Track, TrackMesh
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

#: Deceleration (in g) above which the parameters of the vehicle deserve a second look.
_HIGH_DECELERATION_G = 6.0
#: Share of the lateral grip from which cornering is reported as the limiting factor. At this level,
#: the ellipse leaves less than 15 % of the longitudinal grip.
_CORNERING_USAGE = 0.99


def simulate_lap(
    vehicle: Vehicle,
    track: Track,
    *,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
) -> LapResult:
    """Compute the fastest flying lap of one car on the centerline of a closed track."""
    environment = environment or Environment()
    settings = settings or SimulationSettings()
    started = time.perf_counter()
    dynamics = VehicleDynamics(vehicle, environment)
    mesh = track.mesh(settings.step_m)
    profile = solve_closed_profile(dynamics, mesh.curvature_1pm, mesh.step_m, settings)
    telemetry = _build_telemetry(dynamics, track, mesh, profile)
    warnings = _find_warnings(dynamics, mesh, profile)
    elapsed = time.perf_counter() - started
    logger.info(
        "%s sur %s : %.3f s au tour, calcul en %.3f s",
        vehicle.id,
        track.id,
        profile.total_time_s,
        elapsed,
    )
    for warning in warnings:
        logger.warning("%s sur %s : %s", vehicle.id, track.id, warning)
    return LapResult(vehicle, track, environment, settings, profile, telemetry, warnings, elapsed)


def _close(values: FloatArray, last: float | None = None) -> FloatArray:
    """Append the row that closes the lap: the first value again, unless ``last`` is given."""
    return np.append(values, values[0] if last is None else last)


def _build_telemetry(
    dynamics: VehicleDynamics, track: Track, mesh: TrackMesh, profile: SpeedProfile
) -> Telemetry:
    speed = _close(profile.speed_mps)
    curvature = _close(profile.curvature_1pm)
    acceleration = _close(profile.acceleration_mps2)
    u = speed**2
    squares = u.tolist()
    turn = math.copysign(2.0 * math.pi, mesh.heading_rad[-1] - mesh.heading_rad[0])
    time_s = np.concatenate([[0.0], np.cumsum(profile.duration_s)])

    states, usage = _segment_states(dynamics, profile)
    return Telemetry(
        {
            "time_s": time_s,
            "distance_m": _close(mesh.distance_m, track.length_m),
            "x_m": _close(mesh.x_m),
            "y_m": _close(mesh.y_m),
            "heading_rad": _close(mesh.heading_rad, mesh.heading_rad[0] + turn),
            "curvature_1pm": curvature,
            "speed_mps": speed,
            "speed_cap_mps": _close(profile.speed_cap_mps),
            "longitudinal_acceleration_mps2": acceleration,
            "lateral_acceleration_mps2": u * curvature,
            "longitudinal_force_n": np.array(
                [
                    dynamics.longitudinal_force(value, a)
                    for value, a in zip(squares, acceleration.tolist(), strict=True)
                ]
            ),
            "lateral_force_n": dynamics.mass_kg * u * curvature,
            "drag_force_n": dynamics.drag_factor * u,
            "rolling_resistance_n": np.array(
                [dynamics.rolling_resistance(value) for value in squares]
            ),
            "downforce_n": dynamics.downforce_factor * u,
            "grip_usage": np.array([*usage, usage[0]]),
            "gear": np.array([dynamics.powertrain.gear(v) for v in speed.tolist()]),
            "engine_speed_rpm": np.array(
                [dynamics.powertrain.engine_rpm(v) for v in speed.tolist()]
            ),
            "state": np.array([*states, states[0]]),
        }
    )


def _segment_states(
    dynamics: VehicleDynamics, profile: SpeedProfile
) -> tuple[list[str], list[float]]:
    """Limiting factor and grip usage of each segment, in the state where the solver limits them."""
    u = (profile.speed_mps**2).tolist()
    rev_limit = dynamics.powertrain.maximum_speed_mps**2 * (1 - 1e-9)
    states, usages = [], []
    segments = zip(
        profile.acceleration_mps2.tolist(), profile.segment_curvature_1pm.tolist(), strict=True
    )
    for i, (a, kappa) in enumerate(segments):
        j = (i + 1) % len(u)
        fastest = max(u[i], u[j])
        usages.append(dynamics.grip_usage(fastest, kappa, a))
        if dynamics.lateral_usage(fastest, kappa) >= _CORNERING_USAGE:
            state = DrivingState.CORNERING_LIMITED
        elif dynamics.longitudinal_force(fastest, a) < -1e-6 * dynamics.weight_n:
            state = DrivingState.BRAKING
        elif a >= dynamics.max_acceleration(u[j], kappa) - 1e-6:
            traction = dynamics.traction_limit(u[j], kappa)
            state = (
                DrivingState.TRACTION_LIMITED
                if traction < dynamics.powertrain.force(math.sqrt(u[j]))
                else DrivingState.POWER_LIMITED
            )
        elif u[j] >= rev_limit:
            state = DrivingState.REV_LIMITED
        else:
            state = DrivingState.PARTIAL_THROTTLE
        states.append(state.value)
    return states, usages


def _find_warnings(
    dynamics: VehicleDynamics, mesh: TrackMesh, profile: SpeedProfile
) -> tuple[str, ...]:
    """Point out results that are valid for the model but deserve attention."""
    warnings = []
    curvature = mesh.curvature_1pm
    jump = float(np.abs(np.diff(curvature, append=curvature[:1])).max())
    if jump > 0.5 * float(np.abs(curvature).max()):
        warnings.append(
            f"la courbure varie de {jump:.4f} 1/m entre deux nœuds : virage sans transition ou pas "
            "trop grand"
        )
    if profile.speed_mps.max() >= dynamics.powertrain.maximum_speed_mps * (1 - 1e-9):
        warnings.append("le rupteur limite la vitesse sur le dernier rapport")
    peak_g = -float(profile.acceleration_mps2.min()) / dynamics.environment.gravity_mps2
    if peak_g > _HIGH_DECELERATION_G:
        warnings.append(
            f"décélération maximale de {peak_g:.1f} g : vérifier l'appui, l'adhérence et les freins"
        )
    return tuple(warnings)
