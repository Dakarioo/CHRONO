"""Fastest speed profile that respects the physical limits along a path.

The unknown is ``u = v²`` at the nodes of a uniform mesh of step ``h``. The acceleration is constant
on each segment, so ``a = (u[i+1] - u[i]) / (2 h)`` exactly. The constraints are:

* ``u[i] <= cap[i]``: lateral grip and top speed, at every node;
* ``(u[i+1] - u[i]) / 2h <= max_acceleration(u[i+1], k[i])`` on every segment;
* ``(u[i] - u[i+1]) / 2h <= max_deceleration(u[i], k[i])`` on every segment,

where ``k[i]`` is the mean curvature of the segment.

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

from chrono.core.errors import ConvergenceError, SolverError
from chrono.physics.dynamics import VehicleDynamics, check_step
from chrono.simulation.settings import SimulationSettings
from chrono.tracks.geometry import FloatArray

Limit = Callable[[float, float], float]

#: Residual (m²/s²) accepted when solving one implicit step.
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

    step_m: float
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
    diagnostics: SolverDiagnostics

    @property
    def total_time_s(self) -> float:
        """Time needed to travel all the segments."""
        return float(np.cumsum(self.duration_s)[-1])


def solve_closed_profile(
    dynamics: VehicleDynamics,
    curvature: FloatArray,
    step_m: float,
    settings: SimulationSettings | None = None,
) -> SpeedProfile:
    """Periodic profile of a flying lap: the speed at the end of the lap is the one at the start."""
    settings = settings or SimulationSettings()
    check_step(dynamics, step_m)
    kappa = _checked_curvature(curvature)
    cap = _speed_caps(dynamics, kappa, dynamics.top_speed_mps)
    u = list(cap)
    count = len(u)
    slowest = min(range(count), key=u.__getitem__)
    forward = [(slowest + i) % count for i in range(count)]
    backward = [(slowest - i) % count for i in range(count)]

    # ``segments[i]`` joins the nodes i and i + 1; going backwards, i is reached from i + 1.
    segments = _segment_curvatures(kappa, [*kappa[1:], kappa[0]])
    forward_sweeps = _sweep_until_periodic(
        "avant", dynamics, dynamics.max_acceleration, u, segments, forward, 1, step_m, settings
    )
    backward_sweeps = _sweep_until_periodic(
        "arrière", dynamics, dynamics.max_deceleration, u, segments, backward, -1, step_m, settings
    )
    return _finish(
        dynamics, u, [*u[1:], u[0]], kappa, segments, cap, step_m, (forward_sweeps, backward_sweeps)
    )


def solve_open_profile(
    dynamics: VehicleDynamics,
    curvature: FloatArray,
    step_m: float,
    *,
    initial_speed_mps: float | None = None,
    final_speed_mps: float | None = None,
) -> SpeedProfile:
    """Profile between two distinct points.

    ``curvature`` holds one value per node, so there is one segment less than nodes. Without an
    initial speed, the car enters as fast as the rest of the path allows. The final speed is an
    upper bound, free if it is not given.
    """
    check_step(dynamics, step_m)
    kappa = _checked_curvature(curvature)
    cap = _speed_caps(dynamics, kappa, max(dynamics.top_speed_mps, initial_speed_mps or 0.0))
    u = list(cap)
    if final_speed_mps is not None:
        u[-1] = min(u[-1], final_speed_mps**2)
    if initial_speed_mps is not None:
        u[0] = min(u[0], initial_speed_mps**2)
    segments = _segment_curvatures(kappa[:-1], kappa[1:])
    for i, k in enumerate(segments):
        u[i + 1] = _advance(dynamics, dynamics.max_acceleration, u[i], u[i + 1], k, step_m)
    for i, k in reversed(list(enumerate(segments))):
        u[i] = _advance(dynamics, dynamics.max_deceleration, u[i + 1], u[i], k, step_m)
    if initial_speed_mps is not None and math.sqrt(u[0]) < initial_speed_mps - 1e-6:
        raise SolverError(
            f"vitesse initiale de {initial_speed_mps:.2f} m/s trop élevée : "
            f"au plus {math.sqrt(u[0]):.2f} m/s pour respecter la suite du parcours"
        )
    return _finish(dynamics, u[:-1], u[1:], kappa, segments, cap, step_m, (1, 1))


def _checked_curvature(curvature: FloatArray) -> list[float]:
    values = np.asarray(curvature, dtype=np.float64)
    if values.ndim != 1 or len(values) < 2 or not np.isfinite(values).all():
        raise SolverError("courbure : au moins deux valeurs finies sont attendues")
    return [float(value) for value in values]


def _segment_curvatures(start: Sequence[float], end: Sequence[float]) -> list[float]:
    """Mean curvature of each segment, which is its change of direction divided by its length."""
    return [0.5 * (k0 + k1) for k0, k1 in zip(start, end, strict=True)]


def _speed_caps(dynamics: VehicleDynamics, kappa: Sequence[float], top_speed: float) -> list[float]:
    ceiling = top_speed * top_speed
    return [min(ceiling, dynamics.cornering_limit(k)) for k in kappa]


def _sweep_until_periodic(
    name: str,
    dynamics: VehicleDynamics,
    limit: Limit,
    u: list[float],
    segments: Sequence[float],
    order: Sequence[int],
    direction: int,
    step_m: float,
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
            kappa = segments[node if direction > 0 else target]
            u[target] = _advance(dynamics, limit, u[node], previous, kappa, step_m)
            change = previous - u[target]
            if sweep > 1 and change <= settings.closure_tolerance:
                return sweep
        # The last target is the first node: if it did not move, the lap is periodic.
        if change <= settings.closure_tolerance:
            return sweep
    raise ConvergenceError(
        f"passage {name} non convergé après {settings.max_sweeps} tours pour "
        f"{dynamics.vehicle.id} : v² varie encore de {change:.3e} m²/s² au raccord "
        f"(tolérance {settings.closure_tolerance:.1e})"
    )


def _advance(
    dynamics: VehicleDynamics,
    limit: Limit,
    start: float,
    ceiling: float,
    kappa: float,
    step_m: float,
) -> float:
    """Largest ``u <= ceiling`` such that ``u - 2 h limit(u, κ) <= start``.

    The left-hand side increases with ``u`` (see ``check_step``), possibly with upward jumps at gear
    changes. The bracket always keeps a feasible lower end, and that end is returned: the result
    never exceeds the limit, even across a jump.
    """
    scale = 2.0 * step_m

    def excess(u: float) -> float:
        return u - scale * limit(u, kappa) - start

    high, above = ceiling, excess(ceiling)
    if above <= 0.0:
        return ceiling
    low = min(start, ceiling)
    below = excess(low)
    if below > 0.0:
        # Even full throttle slows the car down: resistances bound the loss of speed.
        high, above = low, below
        low = max(0.0, low - scale * dynamics.resistance(ceiling) / dynamics.mass_kg)
        below = excess(low)
        if below > 0.0:
            raise SolverError(
                f"{dynamics.vehicle.id} : le véhicule s'arrête, la force motrice ne compense plus "
                "les résistances"
            )
    # Regula falsi with the Illinois correction: the weight of an end that stays twice is halved.
    # One step out of three is a bisection, so the width of the bracket always tends to zero.
    weight_low = weight_high = 1.0
    for iteration in range(1, 200):
        if below >= -_STEP_TOLERANCE:
            return low
        f_low, f_high = weight_low * below, weight_high * above
        middle = high - f_high * (high - low) / (f_high - f_low)
        if iteration % 3 == 0 or not low < middle < high:
            middle = 0.5 * (low + high)
            if not low < middle < high:  # The bounds are neighbouring floats: a jump.
                return low
        value = excess(middle)
        if value <= 0.0:
            weight_high = 0.5 * weight_high if weight_low == 1.0 else 1.0
            low, below, weight_low = middle, value, 1.0
        else:
            weight_low = 0.5 * weight_low if weight_high == 1.0 else 1.0
            high, above, weight_high = middle, value, 1.0
    raise SolverError("la résolution d'un pas implicite n'a pas convergé")


def _finish(
    dynamics: VehicleDynamics,
    start: Sequence[float],
    end: Sequence[float],
    kappa: Sequence[float],
    segments: Sequence[float],
    cap: Sequence[float],
    step_m: float,
    sweeps: tuple[int, int],
) -> SpeedProfile:
    """Check the solution against every constraint, then derive accelerations and durations."""
    end_kappa = [*kappa[1:], kappa[0]] if len(start) == len(kappa) else kappa[1:]
    violation = 0.0
    lateral = 0.0
    usage = 0.0
    acceleration = []
    duration = []
    for u0, u1, k0, k1, k in zip(start, end, kappa, end_kappa, segments, strict=False):
        a = (u1 - u0) / (2.0 * step_m)
        violation = max(
            violation,
            a - dynamics.max_acceleration(u1, k),
            -a - dynamics.max_deceleration(u0, k),
        )
        lateral = max(lateral, dynamics.lateral_usage(u0, k0), dynamics.lateral_usage(u1, k1))
        usage = max(usage, dynamics.grip_usage(u0, k0, a), dynamics.grip_usage(u1, k1, a))
        acceleration.append(a)
        mean_speed = 0.5 * (math.sqrt(u0) + math.sqrt(u1))
        if mean_speed <= 0.0:
            raise SolverError("le véhicule reste à l'arrêt : temps de parcours infini")
        duration.append(step_m / mean_speed)
    if violation > VIOLATION_TOLERANCE or lateral > 1.0 + 1e-9:
        raise ConvergenceError(
            f"profil inadmissible pour {dynamics.vehicle.id} : excès de {violation:.3e} m/s², "
            f"utilisation latérale de {lateral:.9f}"
        )
    nodes = list(start) if len(start) == len(kappa) else [*start, end[-1]]
    return SpeedProfile(
        step_m=step_m,
        curvature_1pm=np.array(kappa),
        segment_curvature_1pm=np.array(segments),
        speed_mps=np.sqrt(np.array(nodes)),
        speed_cap_mps=np.sqrt(np.array(cap)),
        acceleration_mps2=np.array(acceleration),
        duration_s=np.array(duration),
        diagnostics=SolverDiagnostics(
            forward_sweeps=sweeps[0],
            backward_sweeps=sweeps[1],
            max_acceleration_violation=max(0.0, violation),
            max_lateral_usage=lateral,
            max_nodal_grip_usage=usage,
        ),
    )
