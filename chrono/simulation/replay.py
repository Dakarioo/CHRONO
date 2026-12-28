"""Independent replay of a lap by time integration.

The speed profile is solved in space on a mesh. Here, a car is driven along the same path with a
fixed time step: at each step it asks for the acceleration that would reach the reference speed at
the next position, and gets what its physical limits allow at its actual state. The path is sampled
on its own, finer mesh.

The two computations share the force model but neither the integration variable, the scheme nor the
sampling. Their difference therefore measures the numerical error of the lap, not the realism of
the model.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass

from chrono.core.checks import check_number
from chrono.core.errors import SolverError
from chrono.physics.dynamics import VehicleDynamics
from chrono.telemetry.result import LapResult

_MAXIMUM_STEPS = 5_000_000


@dataclass(frozen=True, slots=True)
class ReplayReport:
    """Differences between the replayed lap and the reference profile."""

    time_step_s: float
    lap_time_s: float
    #: Replay minus reference.
    lap_time_difference_s: float
    max_speed_difference_mps: float
    rms_speed_difference_mps: float
    #: Highest lateral demand met during the replay, divided by the available grip.
    max_lateral_usage: float

    @property
    def relative_difference(self) -> float:
        """Difference of lap time divided by the reference lap time."""
        return self.lap_time_difference_s / (self.lap_time_s - self.lap_time_difference_s)


def replay_lap(result: LapResult, *, time_step_s: float = 0.002) -> ReplayReport:
    """Drive the lap again in the time domain and compare it with the profile."""
    check_number("time_step_s", time_step_s, gt=0, le=0.1)
    dynamics = VehicleDynamics(result.vehicle, result.environment)
    reference = result.telemetry["distance_m"].tolist()
    squares = (result.telemetry["speed_mps"] ** 2).tolist()
    length = result.distance_m
    fine = result.track.mesh(min(0.25, 0.5 * result.profile.step_m))
    curvature = [*fine.curvature_1pm.tolist(), float(fine.curvature_1pm[0])]

    def reference_speed(distance: float) -> float:
        # The reference has a constant acceleration on each segment: v² is linear in between.
        distance %= length
        i = min(bisect_right(reference, distance), len(reference) - 1)
        ratio = (distance - reference[i - 1]) / (reference[i] - reference[i - 1])
        return math.sqrt(squares[i - 1] + ratio * (squares[i] - squares[i - 1]))

    def path_curvature(distance: float) -> float:
        index, ratio = divmod(distance / fine.step_m, 1.0)
        i = min(int(index), len(curvature) - 2)
        return curvature[i] + ratio * (curvature[i + 1] - curvature[i])

    dt = time_step_s
    distance, elapsed = 0.0, 0.0
    speed = reference_speed(0.0)
    largest = squared_sum = usage = 0.0
    for step in range(1, _MAXIMUM_STEPS):
        u = speed * speed
        kappa = path_curvature(distance)
        usage = max(usage, dynamics.lateral_usage(u, kappa))
        wanted = (reference_speed(distance + speed * dt) - speed) / dt
        acceleration = max(
            -dynamics.max_deceleration(u, kappa), min(dynamics.max_acceleration(u, kappa), wanted)
        )
        travelled = speed * dt + 0.5 * acceleration * dt * dt
        if distance + travelled >= length:
            # Root of the constant-acceleration motion, in the form that remains valid for a = 0.
            missing = length - distance
            root = math.sqrt(u + 2.0 * acceleration * missing)
            elapsed += 2.0 * missing / (speed + root)
            return ReplayReport(
                time_step_s=dt,
                lap_time_s=elapsed,
                lap_time_difference_s=elapsed - result.lap_time_s,
                max_speed_difference_mps=largest,
                rms_speed_difference_mps=math.sqrt(squared_sum / step),
                max_lateral_usage=usage,
            )
        distance += travelled
        speed += acceleration * dt
        elapsed += dt
        difference = speed - reference_speed(distance)
        largest = max(largest, abs(difference))
        squared_sum += difference * difference
        if speed <= 0.0:
            break
    raise SolverError(
        f"la relecture temporelle s'est arrêtée à {distance:.1f} m sur {length:.1f} m"
    )
