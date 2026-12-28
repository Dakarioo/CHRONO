"""What every driver can see of the others at one instant, and the space that their lines leave.

All the decisions of a time step are taken from the same :class:`Field`. It is built before any car
moves and never changes: the order in which the cars are looked at plays no part.

A driver sees the position and the speed of the others, and the line that they are taking: a car
that starts to change line makes its intention clear. He knows nothing of their random draws.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from chrono.racing.car import OWN, LineChange, RaceTable
from chrono.racing.lines import CLEARANCE_M, RaceLines
from chrono.racing.traffic import Motion

#: Distance (m) between the points where two lines are compared.
_SAMPLE_M = 6.0
#: Unwanted deviation (m) from which a car is considered as out of its line.
STRAY_M = 0.3


class CarView(NamedTuple):
    """One car at one instant."""

    #: Rank of the car in the race file, by order of its identifier: it never changes.
    car: int
    motion: Motion
    #: Distance to the axis of the track, and part of it that the driver did not want.
    offset_m: float
    aside_m: float
    #: Line that the car follows or to which it goes, and whether it is on its way.
    line: int
    moving: bool
    #: Line and speeds ahead.
    table: RaceTable
    half_length_m: float
    half_width_m: float
    #: Length driven for each metre of axis.
    stretch: float

    @property
    def on_axis(self) -> bool:
        """Whether the car follows the axis, on its own line or on the clean one."""
        return self.line in (OWN, RaceLines.AXIS)


class Field:
    """All the cars on the track at one instant."""

    def __init__(self, views: Sequence[CarView], length_m: float) -> None:
        self.views = {view.car: view for view in views}
        self.length_m = length_m

    def gap(self, i: int, j: int) -> float:
        """Distance along the axis from the car ``i`` to the car ``j``, at most half a lap.

        Positive when ``j`` is ahead on the track, whatever their laps.
        """
        length = self.length_m
        gap = (self.views[j].motion.progress_m - self.views[i].motion.progress_m) % length
        return gap if gap <= 0.5 * length else gap - length

    def ahead(self, i: int, reach_m: float) -> list[tuple[float, int]]:
        """Cars ahead of a car up to a distance, from the closest one. Ties go by index."""
        found = []
        for j in self.views:
            if j != i:
                gap = self.gap(i, j)
                if 0.0 <= gap <= reach_m and (gap > 0.0 or i < j):
                    found.append((gap, j))
        found.sort()
        return found

    def around(self, i: int, reach_m: float) -> list[tuple[float, int]]:
        """Cars on both sides of a car up to a distance, from the furthest behind."""
        found = [(self.gap(i, j), j) for j in self.views if j != i]
        return sorted((gap, j) for gap, j in found if abs(gap) <= reach_m)


def bumpers(a: CarView, b: CarView) -> float:
    """Distance (m) along the axis between the centres of two cars that touch, one behind."""
    return (a.half_length_m + b.half_length_m) / min(a.stretch, b.stretch, 1.0)


def side_by_side(a: CarView, b: CarView) -> float:
    """Distance (m) to keep between the centres of two cars side by side."""
    return a.half_width_m + b.half_width_m + CLEARANCE_M


def clashes(
    a: CarView, b: CarView, start_m: float, end_m: float, change: LineChange | None = None
) -> list[float]:
    """Places between two distances where the lines of two cars are too close to be side by side.

    ``change`` replaces the line of ``a``, to try a new one. A driver who follows his own line keeps
    no promise on the space that he uses: nobody comes beside him, see :mod:`chrono.racing.tactics`.
    """
    first, second = change or a.table, b.table
    needed = side_by_side(a, b)
    shifts = {0.0} | {b.aside_m if abs(b.aside_m) > STRAY_M else 0.0}
    count = max(1, round((end_m - start_m) / _SAMPLE_M))
    found = []
    for k in range(count + 1):
        place = start_m + k * _SAMPLE_M
        gap = first.offset_at(place) - second.offset_at(place)
        if any(abs(gap - shift) < needed for shift in shifts):
            found.append(place)
    return found
