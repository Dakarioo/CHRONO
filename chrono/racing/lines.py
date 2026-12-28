"""Lines of a race: the axis of the track, lines parallel to it, and the way from one to another.

All the cars of a race measure their distance along the same line, the axis of the track: two cars
at the same distance are side by side, whatever the line they follow. A line is a distance ``n(s)``
to the axis. Its curvature and its length come from the formulas of
:mod:`chrono.trajectories.offset`, which are exact.

A car changes line over a given distance. The weight of the new line grows as
``6x⁵ - 15x⁴ + 10x³``: position, direction and curvature are continuous. The car never jumps.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

from chrono.core.errors import ConfigurationError
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import Track
from chrono.trajectories.offset import shifted_curve

#: Distance (m) kept between the side of a car and the edge of the track on the side lines.
EDGE_MARGIN_M = 0.25
#: Space (m) left between two cars side by side: what is needed, and what the lines aim at.
CLEARANCE_M = 0.3
_WANTED_CLEARANCE_M = 0.8
#: Offsets closer than this (m) are the same line.
_SAME_LINE_M = 0.01


class Shape(NamedTuple):
    """Distance to the axis at each node of the mesh, and its derivatives along the axis."""

    offset_m: FloatArray
    slope: FloatArray
    bend: FloatArray


class PathGeometry:
    """Axis of the track, as the cars of a race use it."""

    def __init__(self, track: Track, step_m: float) -> None:
        mesh = track.mesh(step_m)
        self.track, self.mesh = track, mesh
        self.step_m = mesh.step_m
        self.count = len(mesh.distance_m)
        self.length_m = self.step_m * self.count
        self.curvature_1pm = mesh.curvature_1pm
        #: Derivative of the curvature along the axis.
        self.rate = (np.roll(self.curvature_1pm, -1) - np.roll(self.curvature_1pm, 1)) / (
            2.0 * self.step_m
        )
        turn = 2.0 * np.pi * round((mesh.heading_rad[-1] - mesh.heading_rad[0]) / (2.0 * np.pi))
        self._nodes = self.step_m * np.arange(self.count + 1)
        self._axis = tuple(
            np.append(values, values[0] + extra)
            for values, extra in ((mesh.x_m, 0.0), (mesh.y_m, 0.0), (mesh.heading_rad, turn))
        )

    def bend(
        self, shape: Shape, nodes: slice | NDArray[np.intp] = slice(None)
    ) -> tuple[FloatArray, FloatArray]:
        """Length of a line for each metre of axis, and its curvature, at some nodes."""
        _, length, curvature = shifted_curve(self.curvature_1pm[nodes], self.rate[nodes], *shape)
        return length, curvature

    def parallel(self, offset_m: float) -> Shape:
        """Line at a constant distance from the axis."""
        flat = np.zeros(self.count)
        return Shape(flat + offset_m, flat, flat)

    def place(
        self, distance_m: FloatArray, offset_m: FloatArray
    ) -> tuple[FloatArray, FloatArray, FloatArray]:
        """X, Y and direction of the axis for points given by their distance and their offset."""
        rest = np.mod(distance_m, self.length_m)
        x, y, heading = (np.interp(rest, self._nodes, values) for values in self._axis)
        return x - offset_m * np.sin(heading), y + offset_m * np.cos(heading), heading

    def edges(self) -> tuple[float, float]:
        """Smallest distances from the axis to the right and to the left edge."""
        track = self.track
        left, right = track.widths(np.linspace(0.0, track.length_m, 4 * self.count, endpoint=False))
        return float(right.min()), float(left.min())


def blend(source: Shape, target: Shape, along_m: FloatArray, length_m: float) -> Shape:
    """Part of the way from one line to another, ``along_m`` being the distance since its start."""
    x = np.clip(along_m / length_m, 0.0, 1.0)
    weight = x**3 * (10.0 - 15.0 * x + 6.0 * x**2)
    first = 30.0 * x**2 * (1.0 - x) ** 2 / length_m
    second = 60.0 * x * (1.0 - x) * (1.0 - 2.0 * x) / length_m**2
    gap, gap_slope, gap_bend = (b - a for a, b in zip(source, target, strict=True))
    return Shape(
        source.offset_m + weight * gap,
        source.slope + weight * gap_slope + first * gap,
        source.bend + weight * gap_bend + 2.0 * first * gap_slope + second * gap,
    )


class RaceLines:
    """Lines that the cars of a race may take.

    The line 0 is the axis. The others are parallel to it: one on each side, on which a car can
    pass another one that stays on the axis, and those of the columns of the grid if they differ.
    """

    AXIS = 0

    def __init__(
        self, geometry: PathGeometry, widest_m: float, columns: Sequence[float] = ()
    ) -> None:
        """``widest_m`` is the width of the widest car, ``columns`` the offsets of the grid."""
        self.geometry = geometry
        self.widest_m = widest_m
        try:
            right, left = geometry.edges()
        except ConfigurationError as error:
            raise ConfigurationError(
                f"course sur {geometry.track.id} : largeur de piste inconnue"
            ) from error
        margin = 0.5 * widest_m + EDGE_MARGIN_M
        #: Offsets that keep the widest car on the track, on the right (negative) and on the left.
        self.bounds_m = (margin - right, left - margin)
        aimed = widest_m + _WANTED_CLEARANCE_M
        self.offsets_m = [0.0]
        #: Line on each side of the axis, ``None`` if the track is too narrow for two cars there.
        self.side: dict[int, int | None] = {-1: None, 1: None}
        for sign, room in ((-1, -self.bounds_m[0]), (1, self.bounds_m[1])):
            if room >= widest_m + CLEARANCE_M:
                self.side[sign] = self.at(sign * min(room, aimed))
        self.columns = tuple(self.at(offset) for offset in columns)
        self.shapes = [geometry.parallel(offset) for offset in self.offsets_m]

    def at(self, offset_m: float) -> int:
        """Rank of the line at this distance from the axis, added if it is a new one."""
        for rank, known in enumerate(self.offsets_m):
            if abs(known - offset_m) < _SAME_LINE_M:
                return rank
        self.offsets_m.append(offset_m)
        return len(self.offsets_m) - 1
