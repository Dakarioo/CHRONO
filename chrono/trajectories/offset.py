"""Curves shifted sideways from a centerline.

A point of the curve is ``p(s) = c(s) + n(s) N(s)``, with ``s`` the position along the centerline,
``N`` its left normal and ``n`` the lateral offset. With ``κ`` the curvature of the centerline and
``α = 1 - n κ``, the Frenet formulas give::

    p'  = α T + n' N                                  speed:  σ = hypot(α, n')
    κp = [α (α κ + n'') + n' (2 n' κ + n κ')] / σ³

The curvature is therefore exact: no derivative of coordinates is needed. ``α`` must stay positive,
otherwise the curve goes back and forth around the centre of a corner.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from chrono.core.errors import TrackGeometryError
from chrono.core.splines import periodic_basis
from chrono.tracks.geometry import ArcLength, Centerline, FloatArray, PathPoints

_DEGREE = 3
#: Smallest accepted value of ``1 - n κ``.
MINIMUM_STRETCH = 0.05
#: Largest interval (m) on which the length is integrated.
_INTEGRATION_STEP_M = 2.0


@dataclass(frozen=True, slots=True, eq=False)
class LateralOffset:
    """Periodic cubic spline ``n(s)`` with uniform knots, positive to the left (m).

    Around a position, the spline stays between the smallest and the largest of the coefficients
    that act there. Bounds on the coefficients are thus bounds on the offset itself.
    """

    period_m: float
    coefficients: FloatArray

    def __post_init__(self) -> None:
        if self.coefficients.ndim != 1 or len(self.coefficients) < 4:
            raise TrackGeometryError("décalage latéral : au moins quatre coefficients attendus")
        if not np.isfinite(self.coefficients).all():
            raise TrackGeometryError("décalage latéral : valeurs finies attendues")

    @property
    def spacing_m(self) -> float:
        """Distance between two knots."""
        return self.period_m / len(self.coefficients)

    @property
    def knots(self) -> FloatArray:
        """Positions of the knots, both ends of the period included."""
        return np.linspace(0.0, self.period_m, len(self.coefficients) + 1)

    def basis(self, position: FloatArray, derivative: int = 0) -> FloatArray:
        """Matrix that turns the coefficients into the offset or one of its derivatives."""
        return periodic_basis(self.knots, position, derivative=derivative, degree=_DEGREE)

    def evaluate(self, position: FloatArray) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Offset and its first two derivatives with respect to the position."""
        # Only four splines differ from zero at each position: no need for the whole matrix.
        u = position / self.spacing_m
        index = np.floor(u).astype(np.intp)
        f = u - index
        # The spline j covers the knots j - 3 to j + 1, hence the four that act on the interval.
        a, b, c, d = (
            self.coefficients[(index + shift) % len(self.coefficients)] for shift in range(4)
        )
        value = (
            a * (1 - f) ** 3
            + b * (3 * f**3 - 6 * f**2 + 4)
            + c * (-3 * f**3 + 3 * f**2 + 3 * f + 1)
            + d * f**3
        ) / 6
        first = (
            -a * (1 - f) ** 2 + b * (3 * f**2 - 4 * f) + c * (-3 * f**2 + 2 * f + 1) + d * f**2
        ) / (2 * self.spacing_m)
        second = (a * (1 - f) + b * (3 * f - 2) + c * (1 - 3 * f) + d * f) / self.spacing_m**2
        return value, first, second


class OffsetState(NamedTuple):
    """Shifted curve at several positions along the centerline."""

    position: FloatArray
    offset: FloatArray
    slope: FloatArray
    #: ``1 - n κ``.
    stretch: FloatArray
    #: Distance travelled per metre of centerline.
    speed: FloatArray
    curvature: FloatArray


def shifted_curve(
    kappa: FloatArray, rate: FloatArray, n: FloatArray, first: FloatArray, second: FloatArray
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Values of ``α``, ``σ`` and ``κp`` for a curve shifted by ``n`` (see the module).

    ``kappa`` and ``rate`` are the curvature of the base line and its derivative, ``first`` and
    ``second`` the derivatives of ``n``.
    """
    stretch = 1.0 - n * kappa
    speed = np.hypot(stretch, first)
    numerator = stretch * (stretch * kappa + second) + first * (2.0 * first * kappa + n * rate)
    return stretch, speed, numerator / speed**3


class OffsetCenterline:
    """Curve at a variable distance from a centerline, parameterised by its own length."""

    def __init__(self, base: Centerline, offset: LateralOffset) -> None:
        if not math.isclose(base.length_m, offset.period_m, rel_tol=1e-9):
            raise TrackGeometryError(
                f"le décalage latéral couvre {offset.period_m:.3f} m pour un axe de "
                f"{base.length_m:.3f} m"
            )
        self.base = base
        self.offset = offset
        count = math.ceil(base.length_m / _INTEGRATION_STEP_M)
        uniform = np.linspace(0.0, base.length_m, count + 1)
        knots = np.unique(np.concatenate([uniform, base.breaks, offset.knots]))
        knots = np.append(knots[:-1][np.diff(knots) > 1e-6], base.length_m)
        state = self.state(np.linspace(0.0, base.length_m, 4 * count + 1))
        if state.stretch.min() < MINIMUM_STRETCH:
            index = int(state.stretch.argmin())
            raise TrackGeometryError(
                f"décalage de {state.offset[index]:.2f} m trop proche du centre de courbure de "
                f"l'axe, à {base.length_m * index / (4 * count):.0f} m"
            )
        self._arc = ArcLength(knots, self._speed, nodes=4)

    @property
    def length_m(self) -> float:
        return self._arc.total

    @property
    def breaks(self) -> FloatArray:
        return self.distance(self.base.breaks)

    @property
    def closure_gap_m(self) -> float:
        points = self.points(self.state(np.array([0.0, self.base.length_m])))
        return math.hypot(points.x[1] - points.x[0], points.y[1] - points.y[0])

    def state(self, position: FloatArray) -> OffsetState:
        """Evaluate the curve at positions along the centerline."""
        kappa, rate = self.base.bend(position)
        n, first, second = self.offset.evaluate(position)
        stretch, speed, curvature = shifted_curve(kappa, rate, n, first, second)
        return OffsetState(position, n, first, stretch, speed, curvature)

    def _speed(self, position: FloatArray) -> FloatArray:
        return self.state(position).speed

    def bend(self, distance: FloatArray) -> tuple[FloatArray, FloatArray]:
        curvature = self.state(self.position(distance)).curvature
        return curvature, np.full_like(curvature, np.nan)

    def points(self, state: OffsetState) -> PathPoints:
        """Coordinates of the curve. Its rate of curvature is not computed (``nan``)."""
        base = self.base.evaluate(state.position)
        return PathPoints(
            x=base.x - state.offset * np.sin(base.heading),
            y=base.y + state.offset * np.cos(base.heading),
            heading=base.heading + np.arctan2(state.slope, state.stretch),
            curvature=state.curvature,
            curvature_rate=np.full_like(state.curvature, np.nan),
        )

    def position(self, distance: FloatArray) -> FloatArray:
        """Positions along the centerline of the points at the given distances along the curve."""
        return self._arc.parameter(distance)

    def distance(self, position: FloatArray) -> FloatArray:
        """Distances along the curve of the points at the given positions of the centerline."""
        return self._arc.distance(position)

    def evaluate(self, distance: FloatArray) -> PathPoints:
        return self.points(self.state(self.position(distance)))
