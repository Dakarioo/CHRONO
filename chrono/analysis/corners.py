"""What a driver does in each corner, and in which part of it the time is lost.

**Phases.** The lap is cut at boundaries common to all the laps compared, so that the times of the
phases always add up to the lap time, without any time counted twice:

===========  =====================================================================================
approach     from the earliest braking point of the laps compared to the start of the corner; left
             out when nobody brakes before the corner
entry        first third of the direction change
apex         second third, extended if needed to hold the apex of the track
exit         last third
straight     from the end of the corner to the approach of the next one
===========  =====================================================================================

The braking point is the one measured on each lap. A corner taken flat out has no approach, and a
braking that starts in the previous corner counts from the end of that corner.

**Position.** Everything is measured along the centerline. A lap is taken as periodic: the approach
of the first corner may begin before the finish line.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError
from chrono.telemetry.trace import LapTrace
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import TrackCorner, TrackLayout, periodic

PhaseName = Literal["approach", "entry", "apex", "exit", "straight", "lap"]


@dataclass(frozen=True, slots=True)
class CornerCriteria:
    """How the driving is measured in a corner."""

    #: Share of the hardest braking of the lap from which the car counts as braking.
    braking_effort: float = 0.1
    #: Two brakings closer than this (s) are one.
    braking_gap_s: float = 0.2
    #: Smallest speed drop (m/s) of a braking. The small corrections of a driver are left out.
    braking_drop_mps: float = 2.0
    #: The car accelerates again once it is faster than its lowest speed by this much (m/s).
    recovery_mps: float = 1.0

    def __post_init__(self) -> None:
        check_number("braking_effort", self.braking_effort, gt=0, lt=1)
        check_number("braking_gap_s", self.braking_gap_s, ge=0, le=2)
        check_number("braking_drop_mps", self.braking_drop_mps, ge=0)
        check_number("recovery_mps", self.recovery_mps, gt=0)


@dataclass(frozen=True, slots=True)
class Braking:
    """One braking zone. The end may be before the start: the lap is periodic."""

    start_m: float
    end_m: float
    duration_s: float
    start_speed_mps: float
    end_speed_mps: float


@dataclass(frozen=True, slots=True)
class CornerMetrics:
    """What one lap does in one corner. ``None`` stands for what the lap does not tell."""

    corner: int
    #: Main braking for this corner, ``None`` if the driver does not brake.
    braking: Braking | None
    entry_speed_mps: float
    minimum_speed_mps: float
    minimum_speed_m: float
    exit_speed_mps: float
    #: Last position where the speed is still close to its minimum.
    acceleration_m: float
    #: Highest speed between the reacceleration and the next braking.
    top_speed_mps: float
    #: Distance to the centerline at the apex of the track, positive on the left.
    apex_offset_m: float | None
    #: Averages over the time spent in the apex phase.
    grip_usage: float | None
    path_curvature_1pm: float | None
    #: Shares of the time, from the reacceleration to the next braking, limited by the engine and by
    #: the tyres.
    power_limited: float | None
    traction_limited: float | None


@dataclass(frozen=True, slots=True)
class Phase:
    """Part of the lap. The phases of a partition cover it exactly once."""

    corner: int
    name: PhaseName
    intervals: tuple[tuple[float, float], ...]

    @property
    def start_m(self) -> float:
        return self.intervals[0][0]

    @property
    def end_m(self) -> float:
        return self.intervals[-1][1]


@dataclass(frozen=True, slots=True)
class PhaseDelta:
    """Time of two laps in one phase."""

    phase: Phase
    reference_s: float
    other_s: float

    @property
    def delta_s(self) -> float:
        return self.other_s - self.reference_s


@dataclass(frozen=True, slots=True)
class Decomposition:
    """Gap between two laps, phase by phase. The parts add up to the gap."""

    reference: LapTrace
    other: LapTrace
    phases: tuple[PhaseDelta, ...]
    reference_metrics: tuple[CornerMetrics, ...]
    other_metrics: tuple[CornerMetrics, ...]

    @property
    def lap_time_difference_s(self) -> float:
        return self.other.lap_time_s - self.reference.lap_time_s

    def corner_delta_s(self, corner: int) -> float:
        """Gap from the approach of a corner to the approach of the next one."""
        return math.fsum(p.delta_s for p in self.phases if p.phase.corner == corner)


class _Unrolled:
    """A lap seen from any position: distances from there, over one lap."""

    def __init__(self, trace: LapTrace, start_m: float) -> None:
        self.trace, self.start, self.length = trace, start_m % trace.length_m, trace.length_m
        inside = (trace.position_m > self.start) & (trace.position_m < self.length)
        after = trace.position_m[inside] - self.start
        before = trace.position_m[(trace.position_m > 0) & (trace.position_m < self.start)]
        #: Samples of the lap, plus the two ends.
        nodes = np.concatenate([[0.0], after, before + self.length - self.start, [self.length]])
        self.distance = np.maximum.accumulate(nodes)
        self.position = np.mod(self.start + self.distance, self.length)
        self.speed = trace.speed_at(self.position)
        self._offset = float(trace.time_at(np.array(self.start)))
        self.time = self.time_at(self.distance)

    def time_at(self, distance: FloatArray | float) -> FloatArray:
        """Time from the start of this view."""
        absolute = self.start + np.asarray(distance, dtype=np.float64)
        wrapped = absolute > self.length
        position = np.where(wrapped, absolute - self.length, absolute)
        return (
            np.asarray(self.trace.time_at(position) + np.where(wrapped, self.trace.lap_time_s, 0.0))
            - self._offset
        )

    def channel(self, name: str) -> FloatArray | None:
        if name not in self.trace.channels:
            return None
        return self.trace.value_at(name, self.position)

    def mean(self, name: str, first: float, last: float) -> float | None:
        """Average over the time of a channel, between two distances."""
        values = self.channel(name)
        if values is None or not last > first:
            return None
        inner = self.distance[(self.distance > first) & (self.distance < last)]
        nodes = np.concatenate([[first], inner, [last]])
        sampled = np.abs(np.interp(nodes, self.distance, values))
        steps = np.diff(self.time_at(nodes))
        total = float(steps.sum())
        return float((0.5 * (sampled[1:] + sampled[:-1]) * steps).sum() / total) if total else None


def corner_metrics(
    trace: LapTrace, layout: TrackLayout, criteria: CornerCriteria | None = None
) -> tuple[CornerMetrics, ...]:
    """Measure the driving in every corner of one lap."""
    criteria = criteria or CornerCriteria()
    trace = _on(trace, layout)
    length = layout.length_m
    brakings = _main_brakings(trace, layout, criteria)
    result = []
    for index, corner in enumerate(layout.corners):
        previous = layout.corners[index - 1]
        following = layout.corners[(index + 1) % len(layout.corners)]
        view = _Unrolled(trace, previous.end_m)
        start, apex_start, apex_end = (
            (position - view.start) % length
            for position in (corner.start_m, corner.apex_start_m, corner.apex_end_m)
        )
        end = start + corner.length_m
        braking = brakings[corner.number]
        begin = min(start, (braking.start_m - view.start) % length) if braking else start
        lowest, speed = _lowest(view, begin, min(end, length))
        # The view ends where the previous corner does: the rest of the straight needs another one.
        ahead = _Unrolled(trace, view.start + lowest)
        coming = brakings[following.number]
        limit = (coming.start_m if coming else following.start_m) - ahead.start
        until = limit % length or length
        recovered = _recovery(ahead, speed + criteria.recovery_mps, until)
        ends = trace.speed_at(np.array([corner.start_m, corner.end_m])).tolist()
        result.append(
            CornerMetrics(
                corner=corner.number,
                braking=braking,
                entry_speed_mps=ends[0],
                minimum_speed_mps=speed,
                minimum_speed_m=(view.start + lowest) % length,
                exit_speed_mps=ends[1],
                acceleration_m=(ahead.start + recovered) % length,
                top_speed_mps=float(ahead.speed[ahead.distance <= until].max()),
                apex_offset_m=None
                if trace.lateral_offset_m is None
                else float(trace.value_at("lateral_offset_m", np.array(corner.apex_m))),
                grip_usage=view.mean("grip_usage", apex_start, apex_end),
                path_curvature_1pm=view.mean("path_curvature_1pm", apex_start, apex_end),
                power_limited=ahead.mean("power_limited", recovered, until),
                traction_limited=ahead.mean("traction_limited", recovered, until),
            )
        )
    return tuple(result)


def phase_partition(
    layout: TrackLayout, laps: Sequence[Sequence[CornerMetrics]]
) -> tuple[Phase, ...]:
    """Cut the lap into phases common to several laps, from what each does in the corners."""
    if not layout.corners:
        return (Phase(0, "lap", ((0.0, layout.length_m),)),)
    length = layout.length_m
    starts = [_approach(layout, index, laps) for index in range(len(layout.corners))]
    phases = []
    for index, corner in enumerate(layout.corners):
        bounds = (
            starts[index],
            corner.start_m,
            corner.apex_start_m,
            corner.apex_end_m,
            corner.end_m,
            starts[(index + 1) % len(starts)],
        )
        if corner.length_m >= length:  # A circle has no straight.
            bounds = (*bounds[:4], corner.start_m, corner.start_m)
        names: tuple[PhaseName, ...] = ("approach", "entry", "apex", "exit", "straight")
        for name, first, last in zip(names, bounds, bounds[1:], strict=False):
            if (last - first) % length > 1e-9:
                phases.append(Phase(corner.number, name, periodic(first, last, length)))
    return tuple(phases)


def decompose(
    reference: LapTrace,
    other: LapTrace,
    layout: TrackLayout | None = None,
    criteria: CornerCriteria | None = None,
) -> Decomposition:
    """Split the gap between two laps over the phases of the corners."""
    layout = layout or reference.context.layout or other.context.layout
    if layout is None:
        raise ConfigurationError(
            "virages inconnus : ces tours ne disent pas sur quel circuit ils ont été faits"
        )
    first, second = _on(reference, layout), _on(other, layout)
    metrics = [corner_metrics(trace, layout, criteria) for trace in (first, second)]
    return Decomposition(
        reference=first,
        other=second,
        phases=tuple(
            PhaseDelta(phase, first.duration(phase.intervals), second.duration(phase.intervals))
            for phase in phase_partition(layout, metrics)
        ),
        reference_metrics=metrics[0],
        other_metrics=metrics[1],
    )


def _on(trace: LapTrace, layout: TrackLayout) -> LapTrace:
    """The trace on the centerline of the layout. Refuses another track."""
    if abs(trace.length_m - layout.length_m) > 1e-3 * layout.length_m:
        raise ConfigurationError(
            f"{trace.label} : tour de {trace.length_m:.1f} m, circuit {layout.track_id} de "
            f"{layout.length_m:.1f} m"
        )
    return trace.scaled(layout.length_m)


def _approach(layout: TrackLayout, index: int, laps: Sequence[Sequence[CornerMetrics]]) -> float:
    """Earliest braking point of several laps for one corner, in the straight before it."""
    corner: TrackCorner = layout.corners[index]
    room = (corner.start_m - layout.corners[index - 1].end_m) % layout.length_m
    if len(layout.corners) == 1:
        room = layout.length_m - corner.length_m
    earliest = 0.0
    for metrics in laps:
        braking = metrics[index].braking
        if braking is None:
            continue
        ahead = (corner.start_m - braking.start_m) % layout.length_m
        # A braking that starts inside the corner has no approach: it would be almost one lap away.
        inside = (braking.start_m - corner.start_m) % layout.length_m < corner.length_m
        if not inside:
            earliest = max(earliest, min(ahead, room))
    return (corner.start_m - earliest) % layout.length_m


def _main_brakings(
    trace: LapTrace, layout: TrackLayout, criteria: CornerCriteria
) -> dict[int, Braking | None]:
    """For each corner, the braking with the largest speed drop."""
    result: dict[int, Braking | None] = {corner.number: None for corner in layout.corners}
    for braking in _brakings(trace, criteria):
        # A braking is meant for the first corner whose middle is still ahead.
        corner = min(
            layout.corners, key=lambda c: (c.apex_end_m - braking.start_m) % layout.length_m
        )
        known = result[corner.number]
        if known is None or _drop(braking) > _drop(known):
            result[corner.number] = braking
    return result


def _drop(braking: Braking) -> float:
    return braking.start_speed_mps - braking.end_speed_mps


def _brakings(trace: LapTrace, criteria: CornerCriteria) -> list[Braking]:
    if "effort" not in trace.channels:
        return []
    effort = trace.channels["effort"]
    # The highest speed of the lap is never inside a braking.
    view = _Unrolled(trace, float(trace.position_m[trace.speed_mps.argmax()]))
    level = np.asarray(np.interp(view.position, trace.position_m, effort)) + criteria.braking_effort
    active = np.concatenate([[False], level < 0.0, [False]])
    edges = np.flatnonzero(np.diff(active.astype(np.int8))).reshape(-1, 2)
    spans: list[list[float]] = []
    for first, after in edges.tolist():
        start = _crossing(view.distance, level, first - 1)
        end = _crossing(view.distance, level, after - 1)
        gap = float(np.diff(view.time_at(np.array([spans[-1][1], start])))[0]) if spans else 1e9
        if gap < criteria.braking_gap_s:
            spans[-1][1] = end
        else:
            spans.append([start, end])
    found = []
    for start, end in spans:
        speeds = np.interp([start, end], view.distance, view.speed).tolist()
        times = view.time_at(np.array([start, end])).tolist()
        if speeds[0] - speeds[1] >= criteria.braking_drop_mps:
            first, last = np.mod(np.array([start, end]) + view.start, view.length).tolist()
            found.append(Braking(first, last, times[1] - times[0], *speeds))
    return found


def _crossing(distance: FloatArray, level: FloatArray, index: int) -> float:
    """Where ``level`` changes of sign between two samples."""
    if index < 0:
        return float(distance[0])
    if index + 1 >= len(distance):
        return float(distance[-1])
    a, b = float(level[index]), float(level[index + 1])
    share = a / (a - b) if a != b else 0.0
    return float(distance[index] + share * (distance[index + 1] - distance[index]))


def _lowest(view: _Unrolled, first: float, last: float) -> tuple[float, float]:
    """Distance and value of the lowest speed between two distances."""
    inner = view.distance[(view.distance > first) & (view.distance < last)]
    nodes = np.concatenate([[first], inner, [last]])
    speeds = np.interp(nodes, view.distance, view.speed)
    index = int(speeds.argmin())
    return float(nodes[index]), float(speeds[index])


def _recovery(view: _Unrolled, speed: float, until: float) -> float:
    """Last distance, before ``until``, where the car is not faster than ``speed``.

    The search stops at the highest speed: slowing down again belongs to the next corner.
    """
    inside = view.distance <= until
    distance, values = view.distance[inside], view.speed[inside]
    top = int(values.argmax())
    slow = np.flatnonzero(values[: top + 1] <= speed)
    if not len(slow) or slow[-1] >= top:
        return float(distance[top]) if len(slow) else 0.0
    return _crossing(distance, values - speed, int(slow[-1]))
