"""Search space of the trajectory optimisation and the geometry seen by the objectives."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property
from typing import NamedTuple

import numpy as np
from scipy.sparse import csr_matrix

from chrono.core.checks import check_number
from chrono.core.errors import TrackGeometryError
from chrono.tracks.geometry import FloatArray, SplineCenterline
from chrono.tracks.model import Track
from chrono.trajectories.model import (
    DEFAULT_MARGIN_M,
    DEFAULT_SPACING_M,
    Trajectory,
    offset_bounds,
    parameter_count,
    smooth_axis,
)
from chrono.trajectories.offset import MINIMUM_STRETCH, LateralOffset

#: Largest accepted jump (1/m) of the curvature of the centerline.
_CURVATURE_JUMP_1PM = 1e-6


class PathGeometry(NamedTuple):
    """Trajectory at the stations of the problem."""

    curvature: FloatArray
    #: Length of the segment that follows each station.
    segment_length: FloatArray
    # Intermediate values, for the derivatives.
    offset: FloatArray
    slope: FloatArray
    second: FloatArray
    stretch: FloatArray
    speed: FloatArray


@dataclass(frozen=True, eq=False)
class TrajectoryProblem:
    """Lateral offsets that keep the car on the track.

    The unknowns are the coefficients of the periodic spline ``n(s)``. The track limits become
    simple bounds on them. The closure and the continuity of the curvature are built in.
    """

    track: Track
    margin_m: float = DEFAULT_MARGIN_M
    #: Largest distance between two unknowns. It sets the regularity of the trajectory.
    spacing_m: float = DEFAULT_SPACING_M
    #: Distance between two stations along the centerline.
    step_m: float = 2.0

    def __post_init__(self) -> None:
        check_number("spacing_m", self.spacing_m, ge=5, le=200)
        check_number("step_m", self.step_m, gt=0, le=0.5 * self.spacing_m)
        breaks = self.track.centerline.breaks
        inside = np.clip(breaks[:, None] + [-1e-6, 1e-6], 0.0, None) % self.track.length_m
        around = self.track.centerline.bend(np.sort(inside.ravel()))[0]
        order = np.argsort(np.argsort(inside.ravel()))
        jump = float(np.abs(np.diff(around[order].reshape(-1, 2), axis=1)).max())
        if jump > _CURVATURE_JUMP_1PM + 1e-4 * float(np.abs(around).max()):
            raise TrackGeometryError(
                f"circuit {self.track.id} : la courbure de l'axe saute de {jump:.4f} 1/m. "
                "L'optimisation demande des transitions (« transition_m ») dans les virages"
            )

    @cached_property
    def size(self) -> int:
        """Number of unknowns."""
        return parameter_count(self.track, self.spacing_m)

    @cached_property
    def bounds(self) -> tuple[FloatArray, FloatArray]:
        """Lowest and highest value of each unknown."""
        return offset_bounds(self.track, self.margin_m, self.size)

    @cached_property
    def axis(self) -> SplineCenterline:
        """Smooth version of the centerline, from which the offsets are measured."""
        return smooth_axis(self.track.centerline)

    @cached_property
    def stations(self) -> FloatArray:
        """Uniform positions along the axis."""
        count = math.ceil(self.axis.length_m / self.step_m)
        return self.axis.length_m / count * np.arange(count, dtype=np.float64)

    @cached_property
    def _interval(self) -> float:
        return self.axis.length_m / len(self.stations)

    @cached_property
    def _base(self) -> tuple[FloatArray, FloatArray]:
        return self.axis.bend(self.stations)

    @cached_property
    def _matrices(self) -> tuple[csr_matrix, csr_matrix, csr_matrix]:
        spline = LateralOffset(self.axis.length_m, np.zeros(self.size))
        first, second, third = (csr_matrix(spline.basis(self.stations, d)) for d in range(3))
        return first, second, third

    def clip(self, unknowns: FloatArray) -> FloatArray:
        """Closest point that satisfies the bounds."""
        return np.asarray(np.clip(unknowns, *self.bounds), dtype=np.float64)

    def geometry(self, unknowns: FloatArray) -> PathGeometry:
        """Curvature and lengths of a trajectory (see :mod:`chrono.trajectories.offset`)."""
        n, first, second = (matrix @ unknowns for matrix in self._matrices)
        kappa, rate = self._base
        stretch = 1.0 - n * kappa
        if stretch.min() < MINIMUM_STRETCH:
            raise TrackGeometryError("trajectoire trop proche du centre de courbure de l'axe")
        speed = np.hypot(stretch, first)
        curvature = (
            stretch * (stretch * kappa + second) + first * (2.0 * first * kappa + n * rate)
        ) / speed**3
        length = 0.5 * self._interval * (speed + np.roll(speed, -1))
        return PathGeometry(curvature, length, n, first, second, stretch, speed)

    def curvature_partials(self, path: PathGeometry) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Derivatives of the curvature with respect to the offset, its slope and its second one."""
        kappa, rate = self._base
        cubed, squared = path.speed**3, path.speed**2
        by_offset = (
            -kappa * (path.stretch * kappa + path.second)
            - path.stretch * kappa**2
            + path.slope * rate
        ) / cubed + 3.0 * path.curvature * path.stretch * kappa / squared
        by_slope = (
            4.0 * path.slope * kappa + path.offset * rate
        ) / cubed - 3.0 * path.curvature * path.slope / squared
        return by_offset, by_slope, path.stretch / cubed

    def pull_back(
        self, path: PathGeometry, by_curvature: FloatArray, by_length: FloatArray
    ) -> FloatArray:
        """Turn derivatives with respect to curvature and lengths into those of the unknowns."""
        kappa, _ = self._base
        by_offset, by_slope, by_second = self.curvature_partials(path)
        by_speed = 0.5 * self._interval * (by_length + np.roll(by_length, 1))
        value, slope, second = self._matrices
        return np.asarray(
            value.T @ (by_curvature * by_offset - by_speed * kappa * path.stretch / path.speed)
            + slope.T @ (by_curvature * by_slope + by_speed * path.slope / path.speed)
            + second.T @ (by_curvature * by_second),
            dtype=np.float64,
        )

    def curvature_jacobian(self, path: PathGeometry) -> csr_matrix:
        """Derivatives of the curvature of each station with respect to the unknowns."""
        partials = self.curvature_partials(path)
        return csr_matrix(
            sum(
                matrix.multiply(partial[:, None])
                for matrix, partial in zip(self._matrices, partials, strict=True)
            )
        )

    def trajectory(self, unknowns: FloatArray, method: str, **metadata: object) -> Trajectory:
        """Trajectory defined by the unknowns."""
        return Trajectory(self.track, np.array(unknowns), self.margin_m, method, metadata)
