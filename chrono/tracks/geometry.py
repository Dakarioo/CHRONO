"""Continuous description of a closed centerline as a function of the travelled distance.

Two sources are supported and give the same interface:

* :class:`SegmentCenterline` integrates a curvature that is linear on each piece (straight, arc,
  clothoid). The curvature is exact by construction.
* :class:`SplineCenterline` interpolates reference points with a periodic cubic spline. It is the
  natural choice for measured points. Its curvature is continuous, but it amplifies the noise of
  the points because it comes from second derivatives.

Coordinates are local and in metres. A positive curvature turns left.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, NamedTuple, Protocol

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import CubicSpline, make_interp_spline

from chrono.core.checks import check_number
from chrono.core.errors import TrackGeometryError

FloatArray = NDArray[np.float64]

#: Largest accepted distance (m) between the end and the start of a loop.
CLOSURE_TOLERANCE_M = 1e-3
#: Largest accepted difference (rad) between the total turning angle and one full turn.
HEADING_TOLERANCE_RAD = 1e-6
#: Reference points closer than this (m) are considered identical.
MINIMUM_SPACING_M = 0.05
#: A tighter radius (m) than this one reveals a kink rather than a corner.
MINIMUM_RADIUS_M = 3.0

# 24 nodes integrate the cosine of a quadratic phase over half a turn to machine precision.
_GAUSS_X, _GAUSS_W = np.polynomial.legendre.leggauss(24)


class PathPoints(NamedTuple):
    """Position, direction and curvature at several distances."""

    x: FloatArray
    y: FloatArray
    heading: FloatArray
    curvature: FloatArray
    #: Derivative of the curvature with respect to the distance (1/m²).
    curvature_rate: FloatArray


class Centerline(Protocol):
    """Closed curve parameterised by its arc length."""

    @property
    def length_m(self) -> float: ...

    @property
    def closure_gap_m(self) -> float: ...

    @property
    def breaks(self) -> FloatArray:
        """Distances where the curvature may lose its smoothness, from 0 to the length."""
        ...

    def evaluate(self, distance: FloatArray) -> PathPoints:
        """Evaluate the curve at distances within ``[0, length_m]``."""
        ...

    def bend(self, distance: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Curvature and its derivative only, which costs less than :meth:`evaluate`."""
        ...

    def __hash__(self) -> int:
        """Curves never change after their creation: they can be used as keys."""
        ...


@dataclass(frozen=True, slots=True)
class CurvaturePiece:
    """Part of a centerline along which the curvature varies linearly."""

    length_m: float
    start_curvature: float
    end_curvature: float

    @property
    def turning(self) -> float:
        """Change of direction (rad) along the piece."""
        return 0.5 * (self.start_curvature + self.end_curvature) * self.length_m

    @property
    def curvature_rate(self) -> float:
        """Change of curvature per metre."""
        return (self.end_curvature - self.start_curvature) / self.length_m


def integrate_direction(
    heading: FloatArray, curvature: FloatArray, rate: FloatArray, length: FloatArray
) -> tuple[FloatArray, FloatArray]:
    """Displacement along curves of linearly varying curvature, by Gauss-Legendre quadrature.

    Each curve starts in the direction ``heading`` with the given curvature, which then changes by
    ``rate`` per metre.
    """
    t = 0.5 * length[:, None] * (_GAUSS_X + 1.0)
    phase = heading[:, None] + curvature[:, None] * t + 0.5 * rate[:, None] * t * t
    return 0.5 * length * (np.cos(phase) @ _GAUSS_W), 0.5 * length * (np.sin(phase) @ _GAUSS_W)


class SegmentCenterline:
    """Centerline defined by straights, arcs and clothoids."""

    def __init__(self, pieces: list[CurvaturePiece]) -> None:
        if not pieces:
            raise TrackGeometryError("au moins un segment est nécessaire")
        for piece in pieces:
            check_number("segment : longueur", piece.length_m, gt=0)
            for curvature in (piece.start_curvature, piece.end_curvature):
                _check_radius(abs(curvature))
        self.pieces = tuple(pieces)
        self._length = np.array([piece.length_m for piece in pieces])
        self._k0 = np.array([piece.start_curvature for piece in pieces])
        self._rate = np.array([piece.curvature_rate for piece in pieces])
        self._start = np.concatenate([[0.0], np.cumsum(self._length)])
        self._heading = np.concatenate([[0.0], np.cumsum([piece.turning for piece in pieces])])

        dx, dy = integrate_direction(self._heading[:-1], self._k0, self._rate, self._length)
        self._x = np.concatenate([[0.0], np.cumsum(dx)])
        self._y = np.concatenate([[0.0], np.cumsum(dy)])

        turning = abs(float(self._heading[-1]))
        if abs(turning - 2.0 * math.pi) > HEADING_TOLERANCE_RAD:
            raise TrackGeometryError(
                f"circuit non fermé : les virages totalisent {math.degrees(turning):.4f}° "
                "au lieu de 360°"
            )
        if self.closure_gap_m > CLOSURE_TOLERANCE_M:
            raise TrackGeometryError(
                f"circuit non fermé : écart de {self.closure_gap_m:.4f} m entre l'arrivée et le "
                "départ"
            )

    @property
    def length_m(self) -> float:
        return float(self._start[-1])

    @property
    def closure_gap_m(self) -> float:
        return math.hypot(self._x[-1], self._y[-1])

    @property
    def breaks(self) -> FloatArray:
        return self._start

    def evaluate(self, distance: FloatArray) -> PathPoints:
        index = np.clip(
            np.searchsorted(self._start, distance, side="right") - 1, 0, len(self.pieces) - 1
        )
        local = distance - self._start[index]
        dx, dy = integrate_direction(
            self._heading[index], self._k0[index], self._rate[index], local
        )
        curvature, rate = self.bend(distance)
        heading = self._heading[index] + 0.5 * (self._k0[index] + curvature) * local
        return PathPoints(self._x[index] + dx, self._y[index] + dy, heading, curvature, rate)

    def bend(self, distance: FloatArray) -> tuple[FloatArray, FloatArray]:
        index = np.clip(
            np.searchsorted(self._start, distance, side="right") - 1, 0, len(self.pieces) - 1
        )
        rate = self._rate[index]
        return self._k0[index] + rate * (distance - self._start[index]), rate


class ArcLength:
    """Distance travelled along a curve of known parametric speed, and its inverse.

    The speed must be smooth between two consecutive knots, on which ``nodes`` values of it are
    enough to integrate it.
    """

    def __init__(
        self, knots: FloatArray, speed: Callable[[FloatArray], FloatArray], nodes: int = 24
    ) -> None:
        self._gauss = np.polynomial.legendre.leggauss(nodes)
        self._knots = knots
        self._speed = speed
        lengths = self._partial(np.arange(len(knots) - 1), knots[1:])
        self._start = np.concatenate([[0.0], np.cumsum(lengths)])

    @property
    def total(self) -> float:
        return float(self._start[-1])

    def _partial(self, index: NDArray[np.intp], end: FloatArray) -> FloatArray:
        """Arc length from the start of the knot intervals ``index`` to the parameters ``end``."""
        half = 0.5 * (end - self._knots[index])
        abscissae, weights = self._gauss
        t = self._knots[index, None] + half[:, None] * (abscissae + 1.0)
        speed = self._speed(t.ravel()).reshape(t.shape)
        return np.asarray(half * (speed @ weights), dtype=np.float64)

    def distance(self, parameter: FloatArray) -> FloatArray:
        """Distance travelled at each parameter."""
        last = len(self._start) - 2
        index = np.clip(np.searchsorted(self._knots, parameter, side="right") - 1, 0, last)
        return np.asarray(self._start[index] + self._partial(index, parameter), dtype=np.float64)

    def parameter(self, distance: FloatArray) -> FloatArray:
        """Invert the arc length with Newton iterations inside each knot interval."""
        last = len(self._start) - 2
        index = np.clip(np.searchsorted(self._start, distance, side="right") - 1, 0, last)
        target = distance - self._start[index]
        low, high = self._knots[index], self._knots[index + 1]
        t = low + (high - low) * target / (self._start[index + 1] - self._start[index])
        for _ in range(20):
            error = self._partial(index, t) - target
            t = np.clip(t - error / self._speed(t), low, high)
            if np.abs(error).max() < 1e-10:
                return np.asarray(t, dtype=np.float64)
        raise TrackGeometryError("le paramétrage par la distance n'a pas convergé")


def check_points(points: FloatArray) -> FloatArray:
    """Reference points of a closed line, as an array of distinct finite positions."""
    points = np.asarray(points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 4:
        raise TrackGeometryError("au moins quatre points [x, y] sont nécessaires")
    if not np.isfinite(points).all():
        raise TrackGeometryError("points : valeurs finies attendues")
    chords = np.hypot(*(np.roll(points, -1, axis=0) - points).T)
    if chords.min() < MINIMUM_SPACING_M:
        index = int(chords.argmin())
        raise TrackGeometryError(
            f"segment de longueur nulle ou presque après le point {index} "
            f"({chords[index]:.4f} m). La boucle est refermée automatiquement : ne pas répéter "
            "le premier point"
        )
    return points


class SplineCenterline:
    """Periodic spline through reference points, re-parameterised by arc length.

    The curvature of a cubic spline is continuous. That of a quintic one is also smooth.
    """

    def __init__(self, points: FloatArray, degree: Literal[3, 5] = 3) -> None:
        points = check_points(points)
        closed = np.vstack([points, points[:1]])
        # The chord length as a parameter keeps the parametric speed close to 1.
        chords = np.hypot(*np.diff(closed, axis=0).T)
        self._knots = np.concatenate([[0.0], np.cumsum(chords)])
        self._spline = (
            CubicSpline(self._knots, closed, bc_type="periodic")
            if degree == 3
            else make_interp_spline(self._knots, closed, k=degree, bc_type="periodic")
        )
        self._velocity = self._spline.derivative(1)
        self._second = self._spline.derivative(2)
        self._third = self._spline.derivative(3)
        self._arc = ArcLength(self._knots, self._speed)

        fine = np.linspace(0.0, self._knots[-1], 20 * len(points) + 1)
        _check_radius(float(np.abs(self._curvature(fine)).max()))

    @property
    def length_m(self) -> float:
        return self._arc.total

    @property
    def closure_gap_m(self) -> float:
        ends = self._spline(self._knots[[0, -1]])
        return math.hypot(*(ends[1] - ends[0]))

    @property
    def breaks(self) -> FloatArray:
        return self._arc.distance(self._knots)

    def _speed(self, parameter: FloatArray) -> FloatArray:
        return np.asarray(np.hypot(*self._velocity(parameter).T), dtype=np.float64)

    def _curvature(self, parameter: FloatArray) -> FloatArray:
        velocity, second = self._velocity(parameter), self._second(parameter)
        cross = velocity[:, 0] * second[:, 1] - velocity[:, 1] * second[:, 0]
        return np.asarray(cross / np.hypot(velocity[:, 0], velocity[:, 1]) ** 3, dtype=np.float64)

    def evaluate(self, distance: FloatArray) -> PathPoints:
        t = self._arc.parameter(distance)
        position, velocity = self._spline(t), self._velocity(t)
        heading = np.unwrap(np.arctan2(velocity[:, 1], velocity[:, 0]))
        return PathPoints(position[:, 0], position[:, 1], heading, *self._bend(t))

    def bend(self, distance: FloatArray) -> tuple[FloatArray, FloatArray]:
        return self._bend(self._arc.parameter(distance))

    def _bend(self, t: FloatArray) -> tuple[FloatArray, FloatArray]:
        curvature, velocity = self._curvature(t), self._velocity(t)
        second, third = self._second(t), self._third(t)
        speed = np.hypot(velocity[:, 0], velocity[:, 1])
        cross = velocity[:, 0] * third[:, 1] - velocity[:, 1] * third[:, 0]
        rate = cross / speed**4 - 3.0 * curvature * (velocity * second).sum(axis=1) / speed**3
        return curvature, np.asarray(rate, dtype=np.float64)


def _check_radius(largest_curvature: float) -> None:
    if largest_curvature * MINIMUM_RADIUS_M > 1.0:
        raise TrackGeometryError(
            f"rayon de courbure de {1.0 / largest_curvature:.2f} m : point anguleux probable "
            f"(minimum accepté : {MINIMUM_RADIUS_M} m)"
        )
