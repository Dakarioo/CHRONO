"""Trajectories: lines that a car can follow on a track instead of its centerline."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any, Literal, get_args

import numpy as np

from chrono.core.checks import check_identifier, check_number
from chrono.core.errors import ConfigurationError, TrackGeometryError
from chrono.tracks.geometry import (
    MINIMUM_RADIUS_M,
    Centerline,
    FloatArray,
    PathPoints,
    SplineCenterline,
)
from chrono.tracks.model import Track, TrackMesh, without_labels
from chrono.trajectories.offset import LateralOffset, OffsetCenterline, OffsetState

Axis = Literal["smooth", "exact"]

#: Default distance (m) between the centre of the car and the edge of the track: half of the width
#: of a car, about 0.95 m, and 0.25 m of safety.
DEFAULT_MARGIN_M = 1.2
#: Default distance (m) between two parameters of the lateral offset.
DEFAULT_SPACING_M = 20.0
#: Distance (m) between the points of the centerline that define its smooth version.
AXIS_SPACING_M = 5.0
#: Tolerance (m) on the distance to the edges.
_LIMIT_TOLERANCE_M = 1e-3
#: Direction change (rad) not explained by the curvature, above which a line has a kink.
_KINK_TOLERANCE_RAD = 2e-3
_CHECK_STEP_M = 0.25


@dataclass(frozen=True, slots=True)
class GeometryReport:
    """Measured properties of a trajectory, checked on a mesh of 0.25 m."""

    length_m: float
    #: Smallest distance between the centre of the car and an edge.
    min_edge_distance_m: float
    max_curvature_1pm: float
    #: Smallest value of ``1 - n κ``, which vanishes at the centre of curvature of the centerline.
    min_stretch: float
    closure_gap_m: float
    #: Largest change of direction between two nodes that the curvature does not explain.
    max_kink_rad: float
    #: Largest change of curvature between two nodes.
    max_curvature_step_1pm: float
    #: Number of times the line crosses itself, minus the same number for the centerline.
    extra_crossings: int
    #: Reasons to refuse the trajectory, empty if it is valid.
    problems: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not self.problems


@lru_cache(maxsize=32)
def smooth_axis(centerline: Centerline) -> SplineCenterline:
    """Quintic spline through the centerline, a few millimetres away from it at most.

    The curvature of a shifted line contains ``n n' κ'``, with ``κ'`` the slope of the curvature of
    the axis. A clothoid starts with a jump of ``κ'``: shifted from the exact centerline, a line
    would get small jumps of curvature that no driver makes and that depend on the mesh.
    """
    count = max(16, math.ceil(centerline.length_m / AXIS_SPACING_M))
    nodes = centerline.evaluate(centerline.length_m / count * np.arange(count, dtype=np.float64))
    return SplineCenterline(np.column_stack([nodes.x, nodes.y]), degree=5)


@dataclass(frozen=True, eq=False)
class Trajectory:
    """Lateral offset along a track. It can replace the track in :func:`chrono.simulate_lap`."""

    track: Track
    #: Coefficients (m) of the spline ``n(s)``: see :class:`LateralOffset`.
    coefficients: FloatArray
    #: Smallest distance kept between the centre of the car and the edges.
    margin_m: float = DEFAULT_MARGIN_M
    #: How the trajectory was obtained.
    method: str = "manual"
    #: Free information on its origin: vehicle, evaluations, gain...
    metadata: Mapping[str, Any] = field(default_factory=dict)
    #: Line from which the offset is measured: ``smooth`` (see :func:`smooth_axis`), or ``exact``
    #: for the centerline itself, meant for the parallel lines.
    axis: Axis = "smooth"

    def __post_init__(self) -> None:
        if self.axis not in get_args(Axis):
            raise ConfigurationError(f"axis : « smooth » ou « exact » attendu, reçu {self.axis!r}")
        check_identifier("method", self.method)
        check_number("margin_m", self.margin_m, ge=0, le=50)

    # Interface of LapPath ---------------------------------------------------------------------

    @property
    def id(self) -> str:
        return f"{self.track.id}-{self.method}"

    @property
    def name(self) -> str:
        return f"{self.track.name}, trajectoire {self.method}"

    @cached_property
    def line(self) -> OffsetCenterline:
        """The curve followed by the centre of the car."""
        base: Centerline = self.track.centerline
        if self.axis == "smooth":
            base = smooth_axis(base)
        return OffsetCenterline(base, LateralOffset(base.length_m, self.coefficients))

    def _on_track(self, state: OffsetState, points: PathPoints) -> tuple[FloatArray, FloatArray]:
        """Position along the centerline of the track and distance to it."""
        position = state.position * (self.track.length_m / self.line.base.length_m)
        if self.axis == "exact":
            return position, state.offset
        center = self.track.centerline.evaluate(position)
        dx, dy = points.x - center.x, points.y - center.y
        return position, dy * np.cos(center.heading) - dx * np.sin(center.heading)

    @property
    def length_m(self) -> float:
        return self.line.length_m

    @property
    def reference_length_m(self) -> float:
        return self.track.length_m

    @property
    def source(self) -> Mapping[str, Any]:
        """Definition of the track and of the offset. The origin of the trajectory is left out."""
        if not self.track.source:
            return {}
        return {
            "track": without_labels(self.track.source),
            "axis": self.axis,
            "offset_m": self.coefficients.tolist(),
        }

    def describe(self) -> dict[str, Any]:
        report = self.report
        return self.track.describe() | {
            "trajectory": {
                "id": self.id,
                "method": self.method,
                "margin_m": self.margin_m,
                "axis": self.axis,
                "parameters": len(self.coefficients),
                "length_m": report.length_m,
                "min_edge_distance_m": report.min_edge_distance_m,
                "max_curvature_1pm": report.max_curvature_1pm,
                "metadata": dict(self.metadata),
            }
        }

    def mesh(self, step_m: float) -> TrackMesh:
        """Sample one lap uniformly along the trajectory, from the start line of the track."""
        check_number("step_m", step_m, gt=0)
        count = math.ceil(self.length_m / step_m - 1e-9)
        if count < 16:
            raise ConfigurationError(f"pas de {step_m} m trop grand pour le circuit {self.id}")
        step = self.length_m / count
        distance = step * np.arange(count, dtype=np.float64)
        scale = self.line.base.length_m / self.track.length_m
        start = float(self.line.distance(np.array([self.track.start_line_m * scale]))[0])
        state = self.line.state(self.line.position(np.mod(distance + start, self.length_m)))
        points = self.line.points(state)
        position, offset = self._on_track(state, points)
        return TrackMesh(
            step_m=step,
            distance_m=distance,
            x_m=points.x,
            y_m=points.y,
            heading_rad=np.unwrap(points.heading),
            curvature_1pm=state.curvature,
            track_distance_m=np.mod(position - self.track.start_line_m, self.track.length_m),
            lateral_offset_m=offset,
        )

    # Checks -----------------------------------------------------------------------------------

    @cached_property
    def report(self) -> GeometryReport:
        """Check the line against the edges of the track and look for singular points."""
        track, line = self.track, self.line
        count = math.ceil(track.length_m / _CHECK_STEP_M)
        nodes = line.base.length_m / count * np.arange(count, dtype=np.float64)
        state = line.state(nodes)
        points = line.points(state)
        position, offset = self._on_track(state, points)
        left, right = track.widths(position)
        edge = float(np.minimum(left - offset, right + offset).min())
        after = np.roll(state.curvature, -1)
        distance = np.diff(line.distance(np.append(nodes, line.base.length_m)))
        turn = np.roll(points.heading, -1) - points.heading
        turn = (turn + math.pi) % (2.0 * math.pi) - math.pi
        # A jump of the curvature between two nodes leaves an uncertainty of half its effect.
        unexplained = np.abs(turn - 0.5 * (state.curvature + after) * distance)
        kink = float((unexplained - 0.5 * np.abs(after - state.curvature) * distance).max())
        largest = float(np.abs(state.curvature).max())
        centre = track.centerline.evaluate(position[::8])
        crossings = _crossings(points.x[::8], points.y[::8]) - _crossings(centre.x, centre.y)
        problems = []
        if edge < self.margin_m - _LIMIT_TOLERANCE_M:
            problems.append(
                f"la trajectoire passe à {edge:.2f} m d'un bord (marge de {self.margin_m} m)"
            )
        if largest * MINIMUM_RADIUS_M > 1.0:
            problems.append(f"rayon de courbure de {1.0 / largest:.2f} m")
        if kink > _KINK_TOLERANCE_RAD:
            problems.append(f"point anguleux de {math.degrees(kink):.2f}°")
        if line.closure_gap_m > 1e-3:
            problems.append(f"boucle non fermée ({line.closure_gap_m:.4f} m)")
        if crossings:
            problems.append(f"{crossings} croisements de plus que l'axe")
        return GeometryReport(
            length_m=self.length_m,
            min_edge_distance_m=edge,
            max_curvature_1pm=largest,
            min_stretch=float(state.stretch.min()),
            closure_gap_m=line.closure_gap_m,
            max_kink_rad=max(0.0, kink),
            max_curvature_step_1pm=float(np.abs(after - state.curvature).max()),
            extra_crossings=crossings,
            problems=tuple(problems),
        )

    def check(self) -> Trajectory:
        """Return the trajectory itself, or raise an error if it is not valid."""
        if not self.report.valid:
            raise TrackGeometryError(
                f"trajectoire {self.id} invalide : " + " ; ".join(self.report.problems)
            )
        return self

    def export(self, directory: str | Path) -> tuple[Path, Path]:
        """Write ``trajectory.json`` and ``trajectory.csv`` and return their paths."""
        from chrono.trajectories.files import export_trajectory

        return export_trajectory(self, Path(directory))


def constant_offset(
    track: Track, offset_m: float = 0.0, *, margin_m: float = DEFAULT_MARGIN_M
) -> Trajectory:
    """Line parallel to the centerline. Without offset, it is the centerline itself."""
    check_number("offset_m", offset_m)
    count = parameter_count(track, DEFAULT_SPACING_M)
    method = "centerline" if offset_m == 0 else "constant"
    values = np.full(count, float(offset_m))
    return Trajectory(track, values, margin_m, method, axis="exact").check()


def parameter_count(track: Track, spacing_m: float) -> int:
    """Number of parameters that gives at most the requested spacing."""
    check_number("spacing_m", spacing_m, gt=0)
    return max(8, math.ceil(track.length_m / spacing_m))


def offset_bounds(track: Track, margin_m: float, count: int) -> tuple[FloatArray, FloatArray]:
    """Bounds of each coefficient that keep the car at ``margin_m`` from the edges.

    The distance between the centerline and its smooth version is deducted from the width.

    Each spline spans four intervals. Its coefficient gets the tightest limits met there, so the
    offset itself respects the edges everywhere.
    """
    check_number("margin_m", margin_m, ge=0, le=50)
    spacing = track.length_m / count
    knots = spacing * np.arange(count, dtype=np.float64)
    # The widths are linear between these positions: their extremes are met there.
    corners = np.array(
        [
            position
            for width in (track.width_left_m, track.width_right_m)
            if isinstance(width, tuple)
            for position, _ in width
        ],
        dtype=np.float64,
    )
    left, right = track.widths(np.concatenate([knots, corners]))
    interval = np.minimum(corners / spacing, count - 1).astype(np.intp)
    margin_m += _axis_deviation(track.centerline)
    if min(left.min(), right.min()) <= margin_m:
        raise TrackGeometryError(
            f"circuit {track.id} trop étroit : {min(left.min(), right.min()):.2f} m entre l'axe et "
            f"un bord pour une marge de {margin_m:.2f} m"
        )

    def tightest(side: FloatArray) -> FloatArray:
        by_interval = np.minimum(side[:count], np.roll(side[:count], -1))
        np.minimum.at(by_interval, interval, side[count:])
        return np.asarray(
            np.min([np.roll(by_interval, shift) for shift in range(4)], axis=0), dtype=np.float64
        )

    return -(tightest(right) - margin_m), tightest(left) - margin_m


@lru_cache(maxsize=32)
def _axis_deviation(centerline: Centerline) -> float:
    """Largest distance (m) between a centerline and its smooth version."""
    axis = smooth_axis(centerline)
    share = np.linspace(0.0, 1.0, 8 * len(axis.breaks), endpoint=False)
    exact, smooth = (
        line.evaluate(np.asarray(share * line.length_m)) for line in (centerline, axis)
    )
    return float(np.hypot(exact.x - smooth.x, exact.y - smooth.y).max())


def _crossings(x: FloatArray, y: FloatArray) -> int:
    """Number of pairs of non-adjacent segments of a closed polygon that cross each other."""
    points = np.column_stack([x, y])
    ends = np.roll(points, -1, axis=0)
    count = len(points)
    total = 0
    for i in range(count - 2):
        others = slice(i + 2, count if i else count - 1)
        start, end = points[others], ends[others]
        a, b = _side(points[i], ends[i], start), _side(points[i], ends[i], end)
        c, d = _side(start, end, points[i]), _side(start, end, ends[i])
        total += int(((a * b < 0) & (c * d < 0)).sum())
    return total


def _side(start: FloatArray, end: FloatArray, point: FloatArray) -> FloatArray:
    """Positive when ``point`` lies on the left of the line from ``start`` to ``end``."""
    along, across = end - start, point - start
    return np.asarray(along[..., 0] * across[..., 1] - along[..., 1] * across[..., 0])
