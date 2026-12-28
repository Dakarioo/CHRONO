"""Search for contacts between the cars, on their real shape and at every time step.

The monitor takes no part in the race. It receives the state of all the cars after each step and
looks at every pair with the geometry of :mod:`chrono.racing.footprint`, motion between two steps
included. Nothing hides a contact: it is reported with its place, its duration and its depth.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np

from chrono.racing.footprint import Boxes, first_contact, separation
from chrono.racing.lines import PathGeometry
from chrono.tracks.geometry import FloatArray

#: Number of time steps looked at together.
_CHUNK = 256
#: Distance (m) along the axis, added to the lengths of the cars, beyond which nothing is computed.
_MARGIN_M = 6.0

#: State of a car for the monitor: distance over the laps, distance to the axis and direction.
Pose = tuple[float, float, float]


@dataclass(slots=True)
class Contact:
    """Two cars that were at the same place for some time."""

    cars: tuple[int, int]
    started_s: float
    ended_s: float
    #: Distance along the axis, in the lap, where it began.
    place_m: float
    #: Largest depth (m) of the overlap at the time steps.
    depth_m: float

    def to_dict(self, names: list[str]) -> dict[str, Any]:
        return {
            "cars": [names[k] for k in self.cars],
            "started_s": self.started_s,
            "ended_s": self.ended_s,
            "place_m": self.place_m,
            "depth_m": self.depth_m,
        }


class ContactMonitor:
    """Watches every pair of cars."""

    def __init__(
        self,
        geometry: PathGeometry,
        half_lengths_m: FloatArray,
        half_widths_m: FloatArray,
        time_step_s: float,
    ) -> None:
        self._geometry, self._dt = geometry, time_step_s
        self._sizes = np.array([half_lengths_m, half_widths_m])
        count = len(half_lengths_m)
        self._absent: Pose = (np.nan, np.nan, np.nan)
        self._pairs = np.array(list(combinations(range(count), 2)), dtype=np.intp).reshape(-1, 2)
        self._rows: list[list[Pose]] = []
        self._first = 0
        self._open: dict[tuple[int, int], Contact] = {}
        self.contacts: list[Contact] = []
        #: Smallest distance seen between two cars, with its time and the cars.
        self.closest: tuple[float, float, tuple[int, int]] | None = None

    def record(self, poses: dict[int, Pose]) -> None:
        """Add the state of the cars on the track after one more time step."""
        count = self._sizes.shape[1]
        self._rows.append([poses.get(k, self._absent) for k in range(count)])
        if len(self._rows) > _CHUNK:
            self._look()

    def finish(self) -> None:
        """Look at the last time steps."""
        if self._rows:
            self._look()
            self._rows = []
        self.contacts.sort(key=lambda contact: (contact.started_s, contact.cars))

    def _look(self) -> None:
        poses = np.array(self._rows)
        first, dt = self._first, self._dt
        # The last step is kept: the next chunk needs the motion that starts from it.
        self._first, self._rows = first + len(poses) - 1, self._rows[-1:]
        if not len(self._pairs):
            return
        a, b = self._pairs.T
        length = self._geometry.length_m
        gap = np.abs(np.mod(poses[:, b, 0] - poses[:, a, 0] + 0.5 * length, length) - 0.5 * length)
        reach = self._sizes[0][a] + self._sizes[0][b] + _MARGIN_M
        with np.errstate(invalid="ignore"):
            near = np.flatnonzero((gap < reach).any(axis=0))
        if not len(near):
            return
        x, y, heading = self._geometry.place(poses[..., 0], poses[..., 1])
        heading = heading + poses[..., 2]
        one, two = (
            Boxes(x[:, k], y[:, k], heading[:, k], self._sizes[0][k], self._sizes[1][k])
            for k in (a[near], b[near])
        )
        apart = separation(one, two)
        before, after = slice(None, -1), slice(1, None)
        touch = first_contact(
            _part(one, before), _part(one, after), _part(two, before), _part(two, after)
        )
        if np.isfinite(apart).any():
            row, best = divmod(int(np.nanargmin(apart)), apart.shape[1])
            smallest = float(apart[row, best])
            if self.closest is None or smallest < self.closest[0]:
                pair = (int(a[near[best]]), int(b[near[best]]))
                self.closest = (smallest, (first + row) * dt, pair)
        columns = np.flatnonzero((~np.isnan(touch)).any(axis=0))
        for column in columns.tolist():
            pair = (int(a[near[column]]), int(b[near[column]]))
            for step in np.flatnonzero(~np.isnan(touch[:, column])).tolist():
                time = (first + step + float(touch[step, column])) * dt
                depth = max(0.0, -float(np.nanmin(apart[step : step + 2, column])))
                self._keep(pair, time, (first + step + 1) * dt, poses[step, pair[0], 0], depth)

    def _keep(
        self, pair: tuple[int, int], start: float, end: float, place: float, depth: float
    ) -> None:
        known = self._open.get(pair)
        if known is not None and start <= known.ended_s + 1.5 * self._dt:
            known.ended_s, known.depth_m = end, max(known.depth_m, depth)
            return
        contact = Contact(pair, start, end, place % self._geometry.length_m, depth)
        self._open[pair] = contact
        self.contacts.append(contact)


def _part(boxes: Boxes, rows: slice) -> Boxes:
    """Some time steps of the motion of cars whose sizes do not change."""
    return boxes._replace(
        x_m=boxes.x_m[rows], y_m=boxes.y_m[rows], heading_rad=boxes.heading_rad[rows]
    )
