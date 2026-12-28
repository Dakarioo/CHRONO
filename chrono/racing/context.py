"""What the other cars did to the laps of one car: free lap, hindered lap, wake, manoeuvres.

The race records when a driver is held back, in a wake, off his line or in danger. These records
come from the simulation itself: nothing is guessed from the lap times. They tell where a lap says
nothing about the driving. What the traffic cost is another question, answered by driving the same
car alone: see :meth:`chrono.racing.results.RaceResult.alone`.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from chrono.analysis.influence import Influence
from chrono.racing.control import Span, SpanKind
from chrono.racing.overtaking import Attempt

#: Time (s) held back from which a lap is called hindered.
HINDERED_S = 0.5
#: Overlap (m) under which a record says nothing about a part of a lap.
_SMALL_M = 5.0
_CAUSES = {
    SpanKind.HELD: Influence.TRAFFIC,
    SpanKind.DANGER: Influence.TRAFFIC,
    SpanKind.ASIDE: Influence.MANOEUVRE,
    SpanKind.BEHIND: Influence.UNCERTAIN,
    SpanKind.BESIDE: Influence.UNCERTAIN,
    SpanKind.SLIPSTREAM: Influence.UNCERTAIN,
}


class LapKind(StrEnum):
    #: No other car had any effect on the lap.
    FREE = "free"
    #: The driver had to slow down, or left his line.
    HINDERED = "hindered"
    #: Another car was close or its wake was felt, without holding the driver back.
    INFLUENCED = "influenced"


@dataclass(frozen=True, slots=True)
class LapTraffic:
    """One lap of one car among the others. The first one starts at the signal."""

    lap: int
    lap_time_s: float
    #: Durations (s) of each situation. They may overlap.
    behind_s: float
    held_s: float
    slipstream_s: float
    aside_s: float
    beside_s: float
    danger_s: float
    #: Identifiers of the attempts made and suffered that began in this lap.
    attempts: tuple[int, ...]
    attacked: tuple[int, ...]
    #: Parts of the lap concerned: kind, start and end along the axis (m).
    zones: tuple[tuple[SpanKind, float, float], ...]

    @property
    def kind(self) -> LapKind:
        if self.held_s >= HINDERED_S or self.danger_s > 0.0 or self.aside_s > 0.0:
            return LapKind.HINDERED
        if max(self.behind_s, self.beside_s, self.slipstream_s, self.held_s) > 0.0:
            return LapKind.INFLUENCED
        return LapKind.FREE

    def cause(self, intervals: Sequence[tuple[float, float]]) -> Influence | None:
        """Main influence over parts of the lap."""
        lengths = dict.fromkeys(Influence, 0.0)
        for kind, start, end in self.zones:
            for low, high in intervals:
                lengths[_CAUSES[kind]] += max(0.0, min(end, high) - max(start, low))
        first = max((Influence.TRAFFIC, Influence.MANOEUVRE), key=lengths.__getitem__)
        if lengths[first] >= _SMALL_M:
            return first
        return Influence.UNCERTAIN if lengths[Influence.UNCERTAIN] >= _SMALL_M else None

    def to_dict(self) -> dict[str, Any]:
        zones = [[kind.value, start, end] for kind, start, end in self.zones]
        return dataclasses.asdict(self) | {"kind": self.kind.value, "zones": zones}


def lap_traffic(
    spans: Sequence[Span],
    crossings_s: Sequence[float],
    made: Sequence[Attempt],
    suffered: Sequence[Attempt],
    length_m: float,
) -> tuple[LapTraffic, ...]:
    """Split the records of one car into its completed laps."""
    result = []
    start_s = 0.0
    for lap, end_s in enumerate(crossings_s, start=1):
        durations = dict.fromkeys(SpanKind, 0.0)
        zones = []
        origin = (lap - 1) * length_m
        for span in spans:
            lasted = min(span.ended_s, end_s) - max(span.started_s, start_s)
            if lasted <= 0.0:
                continue
            durations[span.kind] += lasted
            low, high = max(0.0, span.start_m - origin), min(length_m, span.end_m - origin)
            if high > low:
                zones.append((span.kind, low, high))
        inside = (start_s, end_s)
        result.append(
            LapTraffic(
                lap=lap,
                lap_time_s=end_s - start_s,
                behind_s=durations[SpanKind.BEHIND],
                held_s=durations[SpanKind.HELD],
                slipstream_s=durations[SpanKind.SLIPSTREAM],
                aside_s=durations[SpanKind.ASIDE],
                beside_s=durations[SpanKind.BESIDE],
                danger_s=durations[SpanKind.DANGER],
                attempts=_begun(made, inside),
                attacked=_begun(suffered, inside),
                zones=tuple(zones),
            )
        )
        start_s = end_s
    return tuple(result)


def _begun(attempts: Sequence[Attempt], inside: tuple[float, float]) -> tuple[int, ...]:
    return tuple(a.id for a in attempts if inside[0] <= a.started_s < inside[1])


@dataclass(frozen=True, slots=True)
class RaceInfluences:
    """Influence of the traffic on the laps of one car, for the diagnostics."""

    laps: dict[int, LapTraffic]

    def cause(self, lap: int, intervals: Sequence[tuple[float, float]]) -> Influence | None:
        known = self.laps.get(lap)
        return None if known is None else known.cause(intervals)

    def notes(self, laps: Sequence[int]) -> tuple[str, ...]:
        """Which laps the traffic touched."""
        kinds = {lap: self.laps[lap].kind for lap in laps if lap in self.laps}
        hindered = [str(lap) for lap, kind in kinds.items() if kind is LapKind.HINDERED]
        close = [str(lap) for lap, kind in kinds.items() if kind is LapKind.INFLUENCED]
        if not hindered and not close:
            return ()
        texts = ["tours de course : les temps comprennent l'effet des autres voitures"]
        if hindered:
            texts.append(f"tours gênés par le trafic : {', '.join(hindered)}")
        if close:
            texts.append(f"tours avec une voiture proche ou son aspiration : {', '.join(close)}")
        return tuple(texts)
