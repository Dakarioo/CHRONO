"""What happens in a race, as dated events with their data.

An event is only written when the simulation has just done what it describes. Nothing is added
afterwards to make a race look livelier.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class EventType(StrEnum):
    GRID = "grid"
    #: The signal.
    START = "start"
    #: First move of a car.
    START_REACTION = "start_reaction"
    OVERTAKE_ATTEMPT = "overtake_attempt"
    OVERTAKE = "overtake"
    #: Attempt given up or cancelled, with the reason.
    OVERTAKE_FAILED = "overtake_failed"
    POSITION_CHANGE = "position_change"
    LINE_CROSSING = "line_crossing"
    BEST_LAP = "best_lap"
    #: A driver brakes hard to avoid the car ahead.
    SAFETY = "safety"
    #: Two cars at the same place: a failure of the simulation, never hidden.
    CONTACT = "contact"
    OFF_TRACK = "off_track"
    RETIREMENT = "retirement"
    FINISH = "finish"
    RACE_END = "race_end"


@dataclass(frozen=True, slots=True)
class RaceEvent:
    """One event of the race."""

    type: EventType
    time_s: float
    #: Cars concerned, the main one first.
    cars: tuple[str, ...]
    #: Lap in progress of the main car, from 1, and its provisional position.
    lap: int | None = None
    position: int | None = None
    #: Distance along the axis, from the start line.
    place_m: float | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, number: int) -> dict[str, Any]:
        return {
            "id": number,
            "type": self.type.value,
            "time_s": self.time_s,
            "lap": self.lap,
            "position": self.position,
            "place_m": self.place_m,
            "cars": list(self.cars),
            "data": self.data,
        }


def in_order(events: Sequence[RaceEvent]) -> tuple[RaceEvent, ...]:
    """Events by time. Those of the same instant keep the order in which they were written."""
    return tuple(sorted(events, key=lambda event: event.time_s))
