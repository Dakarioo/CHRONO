"""Fastest speed profile that respects the physical limits along a path.

The unknown is ``u = v²`` at the nodes of a mesh whose segments have the lengths ``h[i]``. The
acceleration is constant on each segment, so ``a[i] = (u[i+1] - u[i]) / (2 h[i])`` exactly. The
constraints are:

* ``u[i] <= cap[i]``: lateral grip and top speed, at every node;
* ``drive_excess(u[i+1], k[i], a[i]) <= 0`` on every segment;
* ``brake_excess(u[i], k[i], a[i]) <= 0`` on every segment,

where ``k[i]`` is the mean curvature of the segment. The excess functions belong to the physical
model. With loads that depend on the acceleration, speed and acceleration are then solved together.

The speed used in a limit is the one that the sweep is computing (implicit Euler). Close to the
lateral limit, the longitudinal grip left by the friction ellipse varies infinitely fast with the
speed: explicit schemes overshoot and centred schemes ring there. The implicit scheme is stable and
monotone: a higher speed at one node never lowers the speed allowed at the next one. The discrete
problem therefore has one largest solution, which the sweeps reach from above and which does not
depend on the node they start from. The price is a first-order accuracy.

The curvature must not be taken at that same end. At the entry of a tight corner it would be the
lowest of the segment, and braking would be overestimated (0.4 % on the lap time with h = 1 m).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from chrono.core.errors import ConvergenceError, SolverError
from chrono.core.roots import last_feasible
from chrono.physics.dynamics import VehicleDynamics, check_step
from chrono.simulation.settings import SimulationSettings
from chrono.tracks.geometry import FloatArray

#: Excess of a state (u, curvature, acceleration) over a limit, in m/s².
Excess = Callable[[float, float, float], float]

#: Residual (m/s²) accepted when solving one implicit step.
_STEP_TOLERANCE = 1e-10
#: Largest accepted violation (m/s²) of the acceleration limits in the final profile.
VIOLATION_TOLERANCE = 1e-6


@dataclass(frozen=True, slots=True)
class SolverDiagnostics:
    """Evidence that the profile converged and respects its constraints."""

    forward_sweeps: int
    backward_sweeps: int
    #: Largest excess (m/s²) over the acceleration and braking limits where they are enforced.
    max_acceleration_violation: float
    #: Largest lateral demand divided by the lateral grip, over the nodes.
    max_lateral_usage: float
    #: Largest use of the friction ellipse at the nodes, with the acceleration of either adjacent
    #: segment. The excess over 1 is a discretisation error, proportional to the step.
    max_nodal_grip_usage: float


@dataclass(frozen=True, slots=True)
class SpeedProfile:
    """Solution on the nodes. Closed profiles have as many segments as nodes."""

    #: Mean length of the segments.
    step_m: float
    #: Length of the segment that follows each node.
    segment_length_m: FloatArray
    curvature_1pm: FloatArray
    speed_mps: FloatArray
    #: Mean curvature of the segment that follows each node.
    segment_curvature_1pm: FloatArray
    #: Speed allowed by the lateral grip and the top speed alone.
    speed_cap_mps: FloatArray
    #: Constant acceleration on the segment that follows each node.
    acceleration_mps2: FloatArray
    #: Duration of the segment that follows each node.
    duration_s: FloatArray
    #: What fixes the speed of each node: 0 for the cap, 1 for the previous node through the driving
    #: limits, -1 for the next node through the braking limits.
    origin: NDArray[np.int8]
    diagnostics: SolverDiagnostics

    @property
    def total_time_s(self) -> float:
        """Time needed to travel all the segments."""
        return float(np.cumsum(self.duration_s)[-1])


def solve_closed_profile(
    dynamics: VehicleDynamics,
    curvature: FloatArray,
    step_m: float | FloatArray,
    settings: SimulationSettings | None = None,
) -> SpeedProfile:
    """Periodic profile of a flying lap: the speed at the end of the lap is the one at the start.

    ``step_m`` is the length of every segment, or one length per segment.
    """
    settings = settings or SimulationSettings()
    kappa = _checked_curvature(curvature)
    count = len(kappa)
    steps = _checked_steps(dynamics, step_m, count)
    cap = dynamics.speed_caps(np.array(kappa), dynamics.top_speed_mps**2).tolist()
    u = list(cap)
    slowest = min(range(count), key=u.__getitem__)
    forward = [(slowest + i) % count for i in range(count)]
    backward = [(slowest - i) % count for i in range(count)]

    # ``segments[i]`` joins the nodes i and i + 1; going backwards, i is reached from i + 1.
    segments = _segment_curvatures(kappa, [*kappa[1:], kappa[0]])
    origin = [0] * count
    sweeps = (
        _sweep_until_periodic(dynamics, u, origin, segments, steps, forward, 1, settings),
        _sweep_until_periodic(dynamics, u, origin, segments, steps, backward, -1, settings),
    )
    return _finish(dynamics, u, [*u[1:], u[0]], kappa, segments, cap, steps, origin, sweeps)


def solve_open_profile(
    dynamics: VehicleDynamics,
    curvature: FloatArray,
    step_m: float | FloatArray,
    *,
    initial_speed_mps: float | None = None,
    final_speed_mps: float | None = None,
) -> SpeedProfile:
    """Profile between two distinct points.

    ``curvature`` holds one value per node, so there is one segment less than nodes. Without an
    initial speed, the car enters as fast as the rest of the path allows. The final speed is an
    upper bound, free if it is not given.
    """
    kappa = _checked_curvature(curvature)
    steps = _checked_steps(dynamics, step_m, len(kappa) - 1)
    ceiling = max(dynamics.top_speed_mps, initial_speed_mps or 0.0) ** 2
    cap = dynamics.speed_caps(np.array(kappa), ceiling).tolist()
    u = list(cap)
    if final_speed_mps is not None:
        u[-1] = min(u[-1], final_speed_mps**2)
    if initial_speed_mps is not None:
        u[0] = min(u[0], initial_speed_mps**2)
    segments = _segment_curvatures(kappa[:-1], kappa[1:])
    origin = [0] * len(u)
    for i, (k, h) in enumerate(zip(segments, steps, strict=True)):
        previous, u[i + 1] = u[i + 1], _advance(dynamics, 1, u[i], u[i + 1], k, h)
        if u[i + 1] < previous:
            origin[i + 1] = 1
    for i, (k, h) in reversed(list(enumerate(zip(segments, steps, strict=True)))):
        previous, u[i] = u[i], _advance(dynamics, -1, u[i + 1], u[i], k, h)
        if u[i] < previous:
            origin[i] = -1
    if initial_speed_mps is not None and math.sqrt(u[0]) < initial_speed_mps - 1e-6:
        raise SolverError(
            f"vitesse initiale de {initial_speed_mps:.2f} m/s trop élevée : "
            f"au plus {math.sqrt(u[0]):.2f} m/s pour respecter la suite du parcours"
        )
    return _finish(dynamics, u[:-1], u[1:], kappa, segments, cap, steps, origin, (1, 1))


def braking_profile(
    dynamics: VehicleDynamics,
    curvature: FloatArray,
    step_m: float | FloatArray,
    *,
    ceiling_mps: float,
    final_speed_mps: float | None = None,
) -> FloatArray:
    """Highest speed at each node from which the car can still take everything that follows.

    Only the lateral grip and the brakes limit it, not the engine: it holds for a car that comes
    faster than it could alone, or slower. The path is closed if ``step_m`` holds as many lengths as
    there are nodes, or a single one; with one length less it is open, and ``final_speed_mps``
    bounds the last speed. ``ceiling_mps`` is the speed allowed on a straight.
    """
    kappa = _checked_curvature(curvature)
    count = len(kappa)
    closed = np.ndim(step_m) == 0 or len(np.asarray(step_m)) == count
    steps = _checked_steps(dynamics, step_m, count if closed else count - 1)
    u = dynamics.speed_caps(np.array(kappa), ceiling_mps**2).tolist()
    if final_speed_mps is not None and not closed:
        u[-1] = min(u[-1], final_speed_mps**2)
    segments = _segment_curvatures(kappa, [*kappa[1:], kappa[0]])
    # On a closed path, nothing that follows can lower the slowest node: one turn is enough.
    start = min(range(count), key=u.__getitem__) if closed else count - 1
    for i in range(1, count):
        node = (start - i) % count
        after = (node + 1) % count
        u[node] = _advance(dynamics, -1, u[after], u[node], segments[node], steps[node])
    return np.sqrt(np.array(u))


def _checked_steps(
    dynamics: VehicleDynamics, step_m: float | FloatArray, count: int
) -> list[float]:
    steps = np.broadcast_to(np.asarray(step_m, dtype=np.float64), (count,))
    if not (np.isfinite(steps).all() and (steps > 0).all()):
        raise SolverError("longueur des segments : valeurs finies et positives attendues")
    check_step(dynamics, float(steps.max()))
    return [float(step) for step in steps]


def _checked_curvature(curvature: FloatArray) -> list[float]:
    values = np.asarray(curvature, dtype=np.float64)
    if values.ndim != 1 or len(values) < 2 or not np.isfinite(values).all():
        raise SolverError("courbure : au moins deux valeurs finies sont attendues")
    return [float(value) for value in values]


def _segment_curvatures(start: Sequence[float], end: Sequence[float]) -> list[float]:
    """Mean curvature of each segment, which is its change of direction divided by its length."""
    return [0.5 * (k0 + k1) for k0, k1 in zip(start, end, strict=True)]


def _sweep_until_periodic(
    dynamics: VehicleDynamics,
    u: list[float],
    origin: list[int],
    segments: Sequence[float],
    steps: Sequence[float],
    order: Sequence[int],
    direction: int,
    settings: SimulationSettings,
) -> int:
    """Lower ``u`` in place, lap after lap, until the closure no longer changes it.

    From the second lap on, a node that keeps its value ends the work: everything after it was
    already consistent with it.
    """
    count = len(u)
    change = math.inf
    for sweep in range(1, settings.max_sweeps + 1):
        for node in order:
            target = (node + direction) % count
            previous = u[target]
            segment = node if direction > 0 else target
            u[target] = _advance(
                dynamics, direction, u[node], previous, segments[segment], steps[segment]
            )
            change = previous - u[target]
            if change > 0.0:
                origin[target] = direction
            if sweep > 1 and change <= settings.closure_tolerance:
                return sweep
        # The last target is the first node: if it did not move, the lap is periodic.
        if change <= settings.closure_tolerance:
            return sweep
    raise ConvergenceError(
        f"passage {'avant' if direction > 0 else 'arrière'} non convergé après "
        f"{settings.max_sweeps} tours pour {dynamics.vehicle.id} : v² varie encore de "
        f"{change:.3e} m²/s² au raccord (tolérance {settings.closure_tolerance:.1e})"
    )


def _advance(
    dynamics: VehicleDynamics,
    direction: int,
    start: float,
    ceiling: float,
    kappa: float,
    step_m: float,
) -> float:
    """Largest admissible ``u <= ceiling`` at the other end of a segment entered with ``start``.

    Forwards, the segment is limited by the driving force; backwards, by the brakes. In both cases
    the limit is evaluated at the unknown end. The states met by the search lie on a straight line
    of the plane (u, a), on which the admissible ones form a single interval.
    """
    limit: Excess = dynamics.drive_excess if direction > 0 else dynamics.brake_excess
    scale = direction / (2.0 * step_m)

    def excess(u: float) -> float:
        return limit(u, kappa, scale * (u - start))

    high, above = ceiling, excess(ceiling)
    if above <= 0.0:
        return ceiling
    low = min(start, ceiling)
    below = excess(low)
    if below > 0.0:
        # Even full throttle slows the car down: resistances bound the loss of speed.
        high, above = low, below
        low = max(0.0, low - 2.0 * step_m * dynamics.resistance(ceiling) / dynamics.mass_kg)
        below = excess(low)
        if below > 0.0:
            raise SolverError(
                f"{dynamics.vehicle.id} : le véhicule s'arrête, la force motrice ne compense plus "
                "les résistances"
            )
    return last_feasible(excess, low, below, high, above, _STEP_TOLERANCE)


def _finish(
    dynamics: VehicleDynamics,
    start: Sequence[float],
    end: Sequence[float],
    kappa: Sequence[float],
    segments: Sequence[float],
    cap: Sequence[float],
    steps: Sequence[float],
    origin: Sequence[int],
    sweeps: tuple[int, int],
) -> SpeedProfile:
    """Check the solution against every constraint, then derive accelerations and durations."""
    end_kappa = [*kappa[1:], kappa[0]] if len(start) == len(kappa) else kappa[1:]
    violation = 0.0
    lateral = 0.0
    usage = 0.0
    acceleration = []
    duration = []
    for u0, u1, k0, k1, k, h in zip(start, end, kappa, end_kappa, segments, steps, strict=False):
        a = (u1 - u0) / (2.0 * h)
        violation = max(violation, dynamics.drive_excess(u1, k, a), dynamics.brake_excess(u0, k, a))
        lateral = max(lateral, dynamics.lateral_usage(u0, k0), dynamics.lateral_usage(u1, k1))
        usage = max(usage, dynamics.grip_usage(u0, k0, a), dynamics.grip_usage(u1, k1, a))
        acceleration.append(a)
        mean_speed = 0.5 * (math.sqrt(u0) + math.sqrt(u1))
        if mean_speed <= 0.0:
            raise SolverError("le véhicule reste à l'arrêt : temps de parcours infini")
        duration.append(h / mean_speed)
    if violation > VIOLATION_TOLERANCE or lateral > 1.0 + 1e-9:
        raise ConvergenceError(
            f"profil inadmissible pour {dynamics.vehicle.id} : excès de {violation:.3e} m/s², "
            f"utilisation latérale de {lateral:.9f}"
        )
    nodes = list(start) if len(start) == len(kappa) else [*start, end[-1]]
    return SpeedProfile(
        step_m=sum(steps) / len(steps),
        segment_length_m=np.array(steps),
        curvature_1pm=np.array(kappa),
        segment_curvature_1pm=np.array(segments),
        speed_mps=np.sqrt(np.array(nodes)),
        speed_cap_mps=np.sqrt(np.array(cap)),
        acceleration_mps2=np.array(acceleration),
        duration_s=np.array(duration),
        origin=np.array(origin, dtype=np.int8),
        diagnostics=SolverDiagnostics(
            forward_sweeps=sweeps[0],
            backward_sweeps=sweeps[1],
            max_acceleration_violation=max(0.0, violation),
            max_lateral_usage=lateral,
            max_nodal_grip_usage=usage,
        ),
    )
