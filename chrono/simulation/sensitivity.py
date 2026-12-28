"""Derivatives of the lap time with respect to the path.

The solver fixes the squared speed ``u`` of each node either by the cap, which depends on the
curvature there, or by an implicit relation with one neighbour::

    E(u_i, k, a) = 0        a = ± (u_i - u_neighbour) / 2 h

where ``E`` is the excess function of the limit that is reached. Differentiating these relations and
going through them in reverse order (adjoint method) gives the exact derivatives of the discrete lap
time, for all the curvatures and all the lengths at once, at the cost of a fraction of a lap.

The lap time results from several competing limits. It is continuous, but its derivative jumps when
a node goes from one limit to another: the value given here is the one of the current side. With the
model 1.0, the longitudinal grip has an infinite slope at the lateral limit, so the derivatives with
respect to the curvature are only approximate. The model 2.0 does not have this defect.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import numpy as np

from chrono.physics.dynamics import VehicleDynamics
from chrono.simulation.speed_profile import SpeedProfile
from chrono.tracks.geometry import FloatArray

#: Step of the finite differences on the squared speed, relative to it.
_RELATIVE_STEP = 1e-6


class LapTimeGradient(NamedTuple):
    """Derivatives of the lap time (s) of a closed profile."""

    #: With respect to the curvature of each node (s·m).
    curvature: FloatArray
    #: With respect to the length of the segment that follows each node (s/m).
    segment_length: FloatArray


def lap_time_gradient(dynamics: VehicleDynamics, profile: SpeedProfile) -> LapTimeGradient:
    """Differentiate the lap time of a closed profile."""
    count = len(profile.duration_s)
    v = profile.speed_mps
    u = (v**2).tolist()
    k = profile.segment_curvature_1pm.tolist()
    a = profile.acceleration_mps2.tolist()
    h = profile.segment_length_m.tolist()
    origin = profile.origin.tolist()

    # T = Σ 2 h / (v_i + v_{i+1})
    pair = v + np.roll(v, -1)
    by_length = (2.0 / pair).tolist()
    to_next = -2.0 * profile.segment_length_m / pair**2
    adjoint = ((to_next + np.roll(to_next, 1)) / (2.0 * v)).tolist()
    by_segment = [0.0] * count

    slowest = min(range(count), key=u.__getitem__)
    order = [(slowest + i) % count for i in range(count)]
    for direction, nodes in ((1, reversed(order)), (-1, order)):
        # The nodes that depend on others come first: from the end of each chain to its start.
        limit = dynamics.drive_excess if direction > 0 else dynamics.brake_excess
        for i in nodes:
            weight = adjoint[i]
            if origin[i] != direction or weight == 0.0:
                continue
            neighbour = (i - direction) % count
            segment = neighbour if direction > 0 else i
            by_u, by_k, by_a = _partials(limit, u[i], k[segment], a[segment])
            slope = direction * by_a / (2.0 * h[segment])
            total = by_u + slope
            adjoint[neighbour] += weight * slope / total
            by_segment[segment] -= weight * by_k / total
            by_length[segment] += weight * by_a * a[segment] / (h[segment] * total)
            adjoint[i] = 0.0

    ceiling = dynamics.top_speed_mps**2
    step = 1e-7
    kappa = profile.curvature_1pm
    cap_slope = (
        dynamics.speed_caps(kappa + step, ceiling) - dynamics.speed_caps(kappa - step, ceiling)
    ) / (2.0 * step)
    half = 0.5 * np.array(by_segment)
    curvature = np.array(adjoint) * cap_slope + half + np.roll(half, 1)
    return LapTimeGradient(curvature, np.array(by_length))


def _partials(
    limit: Callable[[float, float, float], float], u: float, k: float, a: float
) -> tuple[float, float, float]:
    """Central differences of an excess function."""
    du, dk, da = _RELATIVE_STEP * max(u, 1.0), 1e-8, 1e-6
    return (
        (limit(u + du, k, a) - limit(u - du, k, a)) / (2.0 * du),
        (limit(u, k + dk, a) - limit(u, k - dk, a)) / (2.0 * dk),
        (limit(u, k, a + da) - limit(u, k, a - da)) / (2.0 * da),
    )
