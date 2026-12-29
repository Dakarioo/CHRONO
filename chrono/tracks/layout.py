"""Sectors and corners of a track: where a lap is won or lost.

All the positions are measured along the centerline **from the start line**, like the channel
``track_distance_m`` of the telemetry. The lap is periodic: a corner may go through the start line.

The corners come from the file of the track or, failing that, from its geometry alone. They do not
depend on any car: a fast bend taken flat out is still a corner.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from typing import Any, Literal

import numpy as np
from scipy.ndimage import maximum_filter1d, minimum_filter1d
from scipy.signal import find_peaks

from chrono.core.checks import check_number
from chrono.core.config import check_keys
from chrono.core.errors import ConfigurationError
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import STRAIGHT_RADIUS_M, CornerMark, Track, check_sectors

Direction = Literal["left", "right"]
Origin = Literal["track", "equal", "detected"]
ZoneKind = Literal["corner", "straight"]

#: Number of sectors of a track that does not define any.
DEFAULT_SECTORS = 3
_SAMPLING_M = 0.5


@dataclass(frozen=True, slots=True)
class CornerDetection:
    """Criteria of :func:`detect_corners`."""

    #: Length (m) over which the direction change is averaged. It hides the noise of the points.
    window_m: float = 8.0
    #: Radius (m) from which the track counts as straight.
    straight_radius_m: float = STRAIGHT_RADIUS_M
    #: Smallest change of direction (deg) of a corner. Less is a kink.
    minimum_angle_deg: float = 10.0
    #: Two bends of the same direction closer than this (m) are one corner.
    merge_gap_m: float = 15.0
    #: Two peaks of curvature are two corners if it falls below this share of the lower one between
    #: them, for ``merge_gap_m`` at least.
    split_ratio: float = 0.5

    def __post_init__(self) -> None:
        check_number("window_m", self.window_m, gt=0, le=100)
        check_number("straight_radius_m", self.straight_radius_m, gt=0)
        check_number("minimum_angle_deg", self.minimum_angle_deg, gt=0, le=180)
        check_number("merge_gap_m", self.merge_gap_m, ge=0, le=500)
        check_number("split_ratio", self.split_ratio, gt=0, lt=1)


@dataclass(frozen=True, slots=True)
class TrackCorner:
    """One corner. Its rank follows the position of its apex from the start line."""

    number: int
    id: str
    name: str
    direction: Direction
    start_m: float
    #: Where half of the direction change is done, unless the track gives another point.
    apex_m: float
    end_m: float
    length_m: float
    #: Middle part of the corner: between one third and two thirds of the direction change, extended
    #: if needed to hold the apex.
    apex_start_m: float
    apex_end_m: float
    angle_deg: float
    #: Largest curvature of the centerline, averaged over the window of the detection.
    curvature_1pm: float

    @property
    def radius_m(self) -> float:
        return 1.0 / self.curvature_1pm

    def contains(self, position_m: float, lap_m: float) -> bool:
        return (position_m - self.start_m) % lap_m < self.length_m


@dataclass(frozen=True, slots=True)
class Sector:
    """Part of the lap between two timing lines."""

    number: int
    start_m: float
    end_m: float


@dataclass(frozen=True, slots=True)
class Zone:
    """A corner or a straight. The zones of a layout cover the lap exactly once."""

    name: str
    kind: ZoneKind
    #: Rank of the corner, or of the corner that a straight follows. 0 without any corner.
    corner: int
    #: One interval, or two for a zone that goes through the start line: the end of the lap and its
    #: beginning.
    intervals: tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class TrackLayout:
    """Sectors and corners of one lap."""

    track_id: str
    length_m: float
    sectors: tuple[Sector, ...]
    corners: tuple[TrackCorner, ...]
    #: Whether the sectors come from the track or are equal parts.
    sectors_origin: Origin
    #: Whether the corners come from the track or from its geometry.
    corners_origin: Origin

    @property
    def sector_ends_m(self) -> tuple[float, ...]:
        return tuple(sector.end_m for sector in self.sectors)

    def corner_at(self, position_m: float) -> TrackCorner | None:
        """Corner at a position, if there is one."""
        for corner in self.corners:
            if corner.contains(position_m, self.length_m):
                return corner
        return None

    def nearest_corner(self, position_m: float) -> TrackCorner | None:
        """Corner at a position, or else the one with the closest apex."""
        half = 0.5 * self.length_m

        def away_m(corner: TrackCorner) -> float:
            return abs((corner.apex_m - position_m + half) % self.length_m - half)

        return self.corner_at(position_m) or min(self.corners, key=away_m, default=None)

    def sector_at(self, position_m: float) -> Sector:
        """Sector at a position. The finish line belongs to the first one."""
        position = position_m % self.length_m
        return next((s for s in self.sectors if position < s.end_m), self.sectors[-1])

    def zones(self) -> tuple[Zone, ...]:
        """Corners and straights in the order of the lap: a complete partition of it."""
        length = self.length_m
        if not self.corners:
            return (Zone("tour", "straight", 0, ((0.0, length),)),)
        result = []
        for corner, following in pairwise([*self.corners, self.corners[0]]):
            start, end = corner.start_m, corner.end_m
            whole = corner.length_m >= length
            result.append(
                Zone(
                    f"T{corner.number}",
                    "corner",
                    corner.number,
                    periodic(start, end, length, whole),
                )
            )
            # Two linked corners leave no straight between them.
            if not whole and (following.start_m - end) % length > 1e-6:
                result.append(
                    Zone(
                        f"T{corner.number}-T{following.number}",
                        "straight",
                        corner.number,
                        periodic(end, following.start_m, length),
                    )
                )
        return tuple(result)

    def to_dict(self) -> dict[str, Any]:
        """Plain values, accepted back by :meth:`from_dict`."""
        return dataclasses.asdict(self) | {
            "sectors": [dataclasses.asdict(sector) for sector in self.sectors],
            "corners": [
                dataclasses.asdict(corner) | {"radius_m": corner.radius_m}
                for corner in self.corners
            ],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TrackLayout:
        """Read the ``layout`` section of an export."""
        fields = {field.name for field in dataclasses.fields(cls)}
        check_keys(data, "layout", required=fields)

        def items(name: str, kind: type, extra: tuple[str, ...]) -> tuple[Any, ...]:
            names = {field.name for field in dataclasses.fields(kind)}
            result = []
            for item in data[name]:
                check_keys(item, name, required=names, optional=extra)
                result.append(kind(**{key: item[key] for key in names}))
            return tuple(result)

        # The exports add the times of the lap to each sector and corner.
        return cls(
            **{key: data[key] for key in fields - {"sectors", "corners"}},
            sectors=items("sectors", Sector, ("time_s",)),
            corners=items("corners", TrackCorner, ("radius_m", "time_s")),
        )


def periodic(
    start: float, end: float, length: float, whole: bool = False
) -> tuple[tuple[float, float], ...]:
    """Intervals of ``[0, length]`` covered from ``start`` to ``end``, through the start line."""
    if whole:
        return ((0.0, length),)
    if start < end:
        return ((start, end),)
    return tuple(piece for piece in ((start, length), (0.0, end)) if piece[1] > piece[0])


def track_layout(
    track: Track,
    sectors: int | None = None,
    detection: CornerDetection | None = None,
) -> TrackLayout:
    """Sectors and corners of a track.

    The sectors are those of the track, or ``sectors`` equal parts if this number is given. A track
    without sectors is split into three equal parts, and its corners are detected.
    """
    if sectors is not None:
        check_number("sectors", sectors, ge=1, le=100)
        if not isinstance(sectors, int):
            raise ConfigurationError(f"sectors : entier attendu, reçu {sectors!r}")
    return _layout(track, sectors, detection or CornerDetection())


@lru_cache(maxsize=64)
def _layout(track: Track, sectors: int | None, detection: CornerDetection) -> TrackLayout:
    length = track.length_m
    if sectors is None and track.sectors_m is not None:
        check_sectors(track.sectors_m, length)
        bounds, sectors_origin = [0.0, *track.sectors_m, length], "track"
    else:
        count = sectors or DEFAULT_SECTORS
        bounds, sectors_origin = [length * i / count for i in range(count + 1)], "equal"
    return TrackLayout(
        track_id=track.id,
        length_m=length,
        sectors=tuple(Sector(i, a, b) for i, (a, b) in enumerate(pairwise(bounds), start=1)),
        corners=(
            detect_corners(track, detection)
            if track.corners is None
            else _described(track, track.corners, detection)
        ),
        sectors_origin=sectors_origin,  # type: ignore[arg-type]
        corners_origin="detected" if track.corners is None else "track",
    )


class _Turning:
    """Direction of the centerline, sampled over one periodic lap from the start line."""

    def __init__(self, track: Track, window_m: float) -> None:
        mesh = track.mesh(_SAMPLING_M)
        self.length = track.length_m
        self.step = mesh.step_m
        self.position = mesh.distance_m
        self.curvature = mesh.curvature_1pm
        turn = math.copysign(2.0 * math.pi, float(mesh.heading_rad[-1] - mesh.heading_rad[0]))
        heading = mesh.heading_rad
        self._heading = np.concatenate(
            [heading - turn, heading, heading + turn, [heading[0] + 2 * turn]]
        )
        self._position = self.step * np.arange(-len(heading), 2 * len(heading) + 1)
        half = 0.5 * min(window_m, 0.25 * self.length)
        ahead, behind = self.heading(self.position + half), self.heading(self.position - half)
        #: Curvature averaged over the window.
        self.mean = (ahead - behind) / (2.0 * half)

    def heading(self, position: FloatArray | float) -> FloatArray:
        return np.asarray(np.interp(position, self._position, self._heading))

    def corner(
        self, start: float, end: float, apex: float | None, whole: bool = False
    ) -> dict[str, Any]:
        """Properties of the part of the track between two positions."""
        length = self.length if whole else (end - start) % self.length
        first = float(self.heading(start))
        angle = float(self.heading(start + length)) - first
        around = np.linspace(0.0, length, max(3, round(length / self.step) + 1))
        turned = np.maximum.accumulate(
            math.copysign(1.0, angle) * (self.heading(start + around) - first)
        )

        def reached(share: float) -> float:
            """Distance after which a share of the direction change is done."""
            # Any point would do for a bend without direction change; it is not a corner.
            return float(np.interp(share * turned[-1], turned, around)) if turned[-1] > 0 else 0.0

        if apex is None:
            apex = (start + reached(0.5)) % self.length
        middle = (apex - start) % self.length
        inside = (self.position - start) % self.length <= length
        return {
            "direction": "left" if angle > 0 else "right",
            "start_m": start,
            "apex_m": apex,
            "end_m": end,
            "length_m": length,
            "apex_start_m": (start + min(reached(1.0 / 3.0), middle)) % self.length,
            "apex_end_m": (start + max(reached(2.0 / 3.0), middle)) % self.length,
            "angle_deg": math.degrees(abs(angle)),
            "curvature_1pm": max(1e-12, float(np.abs(self.mean[inside]).max(initial=0.0))),
        }


def _described(
    track: Track, marks: tuple[CornerMark, ...], detection: CornerDetection
) -> tuple[TrackCorner, ...]:
    """Corners given by the track, completed with what its geometry says of them."""
    turning = _Turning(track, detection.window_m)
    return tuple(
        TrackCorner(
            number=number,
            id=mark.id,
            name=mark.name,
            **turning.corner(mark.start_m, mark.end_m, mark.apex_m),
        )
        for number, mark in enumerate(sorted(marks, key=lambda mark: mark.apex_m), start=1)
    )


def detect_corners(
    track: Track, detection: CornerDetection | None = None
) -> tuple[TrackCorner, ...]:
    """Find the corners of a track from its curvature, whatever the car.

    1. The curvature is averaged over ``window_m`` and compared with that of the largest radius that
       counts as a corner. Each part of constant sign beyond it is a bend.
    2. Bends of the same direction less than ``merge_gap_m`` apart are merged.
    3. A bend whose curvature has several separate peaks is split between them.
    4. What turns by less than ``minimum_angle_deg`` is left out.
    """
    detection = detection or CornerDetection()
    turning = _Turning(track, detection.window_m)
    mean = turning.mean
    count, threshold = len(mean), 1.0 / detection.straight_radius_m
    straightest = int(np.abs(mean).argmin())
    if abs(mean[straightest]) >= threshold:
        found = [turning.corner(0.0, turning.length, None, whole=True)]
    else:
        # Starting from a straight, no bend goes through the ends of the arrays.
        mean = np.roll(mean, -straightest)
        raw = np.roll(turning.curvature, -straightest)
        spans = [
            span
            for sign in (1.0, -1.0)
            for span in _bends(sign * mean, sign * raw, turning.step, threshold, detection)
        ]
        found = []
        for first, last in spans:
            start, end = (
                turning.position[(index + straightest) % count] for index in (first, last)
            )
            corner = turning.corner(float(start), float(end), None)
            if corner["angle_deg"] >= detection.minimum_angle_deg:
                found.append(corner)
    found.sort(key=lambda corner: corner["apex_m"])
    return tuple(
        TrackCorner(number=number, id=f"t{number}", name=f"Virage {number}", **corner)
        for number, corner in enumerate(found, start=1)
    )


def _bends(
    mean: FloatArray, raw: FloatArray, step: float, threshold: float, detection: CornerDetection
) -> list[tuple[int, int]]:
    """First and last nodes of the bends of one direction, for which the curvature is positive."""
    positive = np.maximum(mean, 0.0)
    size = 2 * int(0.5 * detection.merge_gap_m / step) + 1
    # A morphological closing fills the valleys narrower than its size, and nothing else.
    closed = minimum_filter1d(maximum_filter1d(positive, size, mode="wrap"), size, mode="wrap")
    # A bend in the other direction is never swallowed.
    closed = np.where(mean < -threshold, 0.0, np.maximum(closed, positive))
    inside = np.concatenate([[False], closed >= threshold, [False]])
    edges = np.flatnonzero(np.diff(inside.astype(np.int8)))
    spans = []
    for first, after in edges.reshape(-1, 2).tolist():
        # The average spreads each bend by half a window: come back to where it really turns.
        turning = np.flatnonzero(raw[first:after] >= threshold)
        if not len(turning):
            continue
        low, high = first + int(turning[0]), first + int(turning[-1])
        cuts = _cuts(closed[low : high + 1], positive[low : high + 1] * step, detection)
        bounds = [low, *(low + cut for cut in cuts), high]
        spans += [(a, b) for a, b in pairwise(bounds) if b > a]
    return spans


def _cuts(curvature: FloatArray, turned: FloatArray, detection: CornerDetection) -> list[int]:
    """Nodes that separate the corners of one bend, at the lowest curvature between two peaks."""
    padded = np.concatenate([[0.0], curvature, [0.0]])
    peaks = (find_peaks(padded)[0] - 1).tolist()
    kept: list[int] = []
    for peak in peaks:
        # Without a real valley since the last peak, only the higher of the two counts.
        while kept:
            valley = float(curvature[kept[-1] : peak + 1].min())
            lower = min(curvature[kept[-1]], curvature[peak])
            if valley < detection.split_ratio * lower:
                break
            if curvature[peak] <= curvature[kept[-1]]:
                peak = kept[-1]
            kept.pop()
        kept.append(peak)
    cuts = []
    for a, b in pairwise(kept):
        valley_nodes = curvature[a : b + 1]
        lowest = np.flatnonzero(valley_nodes <= valley_nodes.min() * (1.0 + 1e-9))
        cuts.append(a + int(lowest[len(lowest) // 2]))
    smallest = math.radians(detection.minimum_angle_deg)
    while cuts:
        angles = [float(part.sum()) for part in np.split(turned, cuts)]
        weakest = int(np.argmin(angles))
        if angles[weakest] >= smallest:
            break
        # Too small to be a corner: join it to the neighbour from which it is the least separated.
        sides = [i for i in (weakest - 1, weakest) if 0 <= i < len(cuts)]
        del cuts[max(sides, key=lambda i: curvature[cuts[i]])]
    return cuts
