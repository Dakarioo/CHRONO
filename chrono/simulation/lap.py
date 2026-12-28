"""Simulation of a flying lap: from the inputs to the telemetry."""

from __future__ import annotations

import logging
import math
import time

import numpy as np

from chrono.physics.dynamics import VehicleDynamics
from chrono.physics.environment import Environment
from chrono.physics.selection import create_dynamics
from chrono.simulation.settings import SimulationSettings
from chrono.simulation.speed_profile import SpeedProfile, solve_closed_profile
from chrono.telemetry.result import LapResult
from chrono.telemetry.schema import DrivingState, Telemetry
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import LapPath, TrackMesh
from chrono.vehicles.model import Vehicle

logger = logging.getLogger(__name__)

#: Deceleration (in g) above which the parameters of the vehicle deserve a second look.
_HIGH_DECELERATION_G = 6.0
#: Share of the lateral grip from which cornering is reported as the limiting factor. At this level,
#: the ellipse leaves less than 15 % of the longitudinal grip.
_CORNERING_USAGE = 0.99


def simulate_lap(
    vehicle: Vehicle,
    track: LapPath,
    *,
    environment: Environment | None = None,
    settings: SimulationSettings | None = None,
) -> LapResult:
    """Compute the fastest flying lap of one car along a given path.

    ``track`` is a track, whose centerline is then followed, or a trajectory on a track.
    """
    environment = environment or Environment()
    settings = settings or SimulationSettings()
    started = time.perf_counter()
    dynamics = create_dynamics(vehicle, environment, settings.physics_model)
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
    return LapResult(
        vehicle=vehicle,
        track=track,
        environment=environment,
        settings=settings,
        profile=profile,
        telemetry=telemetry,
        physics_model_version=dynamics.model_version,
        warnings=warnings,
        compute_time_s=elapsed,
    )


def _close(values: FloatArray, last: float | None = None) -> FloatArray:
    """Append the row that closes the lap: the first value again, unless ``last`` is given."""
    return np.append(values, values[0] if last is None else last)


def _build_telemetry(
    dynamics: VehicleDynamics, track: LapPath, mesh: TrackMesh, profile: SpeedProfile
) -> Telemetry:
    speed = _close(profile.speed_mps)
    curvature = _close(profile.curvature_1pm)
    acceleration = _close(profile.acceleration_mps2)
    u = speed**2
    squares = u.tolist()
    turn = math.copysign(2.0 * math.pi, mesh.heading_rad[-1] - mesh.heading_rad[0])
    time_s = np.concatenate([[0.0], np.cumsum(profile.duration_s)])

    states, usage, axles = _segment_states(dynamics, profile)
    usages = np.array([*axles, axles[0]])
    loads = np.array(
        [dynamics.axle_loads(v, a) for v, a in zip(squares, acceleration.tolist(), strict=True)]
    )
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
            "front_axle_load_n": loads[:, 0],
            "rear_axle_load_n": loads[:, 1],
            "front_axle_usage": usages[:, 0],
            "rear_axle_usage": usages[:, 1],
            "track_distance_m": _close(mesh.track_distance_m, track.reference_length_m),
            "lateral_offset_m": _close(mesh.lateral_offset_m),
        }
    )


def _segment_states(
    dynamics: VehicleDynamics, profile: SpeedProfile
) -> tuple[list[str], list[float], list[tuple[float, float]]]:
    """Limiting factor, grip usage and usage of the axles on each segment.

    They are evaluated in the state where the solver limits the segment.
    """
    u = (profile.speed_mps**2).tolist()
    rev_limit = dynamics.powertrain.maximum_speed_mps**2 * (1 - 1e-9)
    states, usages, axles = [], [], []
    segments = zip(
        profile.acceleration_mps2.tolist(), profile.segment_curvature_1pm.tolist(), strict=True
    )
    for i, (a, kappa) in enumerate(segments):
        j = (i + 1) % len(u)
        fastest = max(u[i], u[j])
        usages.append(dynamics.grip_usage(fastest, kappa, a))
        axles.append(dynamics.axle_usages(fastest, kappa, a))
        if dynamics.lateral_usage(fastest, kappa) >= _CORNERING_USAGE:
            state = DrivingState.CORNERING_LIMITED
        elif dynamics.longitudinal_force(fastest, a) < -1e-6 * dynamics.weight_n:
            state = DrivingState.BRAKING
        elif dynamics.drive_excess(u[j], kappa, a) >= -1e-6:
            # The driving force is at its limit: the engine if it gives all it can, else the grip.
            unused = dynamics.powertrain.force(math.sqrt(u[j])) - dynamics.longitudinal_force(
                u[j], a
            )
            state = (
                DrivingState.TRACTION_LIMITED
                if unused > 1e-6 * dynamics.weight_n
                else DrivingState.POWER_LIMITED
            )
        elif u[j] >= rev_limit:
            state = DrivingState.REV_LIMITED
        else:
            state = DrivingState.PARTIAL_THROTTLE
        states.append(state.value)
    return states, usages, axles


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
