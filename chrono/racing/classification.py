"""Order of the cars, gaps between them and final classification.

The order never comes from the position on the lap alone. During the race:

* the distance covered counts, laps included;
* a car gains a place once its whole length is ahead of the other car, or when it completes a lap
  before it. Two cars side by side keep their order: a pass counts when it is over;
* the gaps in time are read at the same place, on lines drawn every ``LOOP_M`` metres.

At the end, the cars that took the flag come first, by laps then by time, followed by those that
retired, by distance covered. A car that has covered enough laps is classified, even if it retired.
The first lap and the total time start at the signal.
The rules are parameters of the race and do not copy those of any championship.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError

#: Distance (m) between two lines on which the gaps are timed.
LOOP_M = 50.0


class RaceStatus(StrEnum):
    """Where a car stands, at the end or during the race."""

    RUNNING = "running"
    #: Took the flag with enough laps.
    FINISHED = "finished"
    #: Retired after enough laps to be classified.
    CLASSIFIED = "classified"
    RETIRED = "retired"
    NOT_STARTED = "not_started"
    #: Took the flag without enough laps.
    NOT_CLASSIFIED = "not_classified"


@dataclass(frozen=True, slots=True)
class RaceRules:
    """Rules of the end of the race."""

    #: Share of the laps of the winner that a car must cover to be classified.
    classified_share: float = 0.9
    #: Once the winner has finished, whether the others stop at their next crossing of the line. If
    #: not, each of them drives all its laps.
    flag_for_all: bool = True

    def __post_init__(self) -> None:
        check_number("rules.classified_share", self.classified_share, ge=0, le=1)
        if not isinstance(self.flag_for_all, bool):
            raise ConfigurationError("rules.flag_for_all : vrai ou faux attendu")

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass(frozen=True, slots=True)
class Standing:
    """One line of the classification during the race."""

    position: int
    car: str
    #: Laps completed.
    laps: int
    #: Distance (m) along the axis since the start line, negative on the grid.
    progress_m: float
    status: RaceStatus
    #: Time behind the leader, behind the car ahead and in front of the car behind, at the last
    #: timing line of the one behind. ``None`` when one of the two never reached it.
    gap_leader_s: float | None
    gap_ahead_s: float | None
    gap_behind_s: float | None
    #: Whole laps behind the leader, and distance (m) behind him along the axis, laps included.
    laps_down: int
    behind_leader_m: float

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self) | {"status": self.status.value}


@dataclass(frozen=True, slots=True)
class Classified:
    """One line of the final classification."""

    #: ``None`` for a car that is not classified.
    position: int | None
    car: str
    number: int
    driver: str
    vehicle: str
    #: Start position, ``None`` for a car that did not start.
    grid: int | None
    status: RaceStatus
    laps: int
    #: Time from the signal to the flag, ``None`` for a car that did not take it.
    total_time_s: float | None
    #: Time behind the winner, for a car that covered as many laps, and laps behind him.
    gap_s: float | None
    laps_down: int
    best_lap_s: float | None
    best_lap: int | None
    #: Attempts that succeeded, those on lapped cars apart.
    overtakes: int
    lapped_cars_passed: int
    attempts: int

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self) | {"status": self.status.value}


class TimingLoops:
    """Time at which every car reached each timing line, laps included."""

    def __init__(self, count: int) -> None:
        self._times: list[dict[int, float]] = [{} for _ in range(count)]
        self._last: list[int | None] = [None] * count

    def cross(self, car: int, time_s: float, dt: float, before_m: float, after_m: float) -> None:
        """Record the lines passed by a car during a step that ends at ``time_s``."""
        line = int(after_m // LOOP_M)
        known = self._last[car]
        if known is None:
            known = int(before_m // LOOP_M)
        while known < line:
            known += 1
            moved = after_m - before_m
            share = (known * LOOP_M - before_m) / moved if moved > 0.0 else 1.0
            self._times[car][known] = time_s - dt * (1.0 - min(1.0, max(0.0, share)))
        self._last[car] = known

    def gap(self, ahead: int, behind: int) -> float | None:
        """Time between two cars at the last line reached by the second one."""
        line = self._last[behind]
        if line is None:
            return None
        first, second = self._times[ahead].get(line), self._times[behind].get(line)
        return None if first is None or second is None else second - first


class RaceOrder:
    """Order of the cars during the race. It only changes when a car is clear ahead of another."""

    def __init__(self, grid: Sequence[int], clear_m: Mapping[tuple[int, int], float]) -> None:
        """``clear_m`` is the distance between the centres at which one car is clear ahead."""
        self.order = list(grid)
        self._clear = clear_m

    def position(self, car: int) -> int:
        return self.order.index(car) + 1

    def update(
        self,
        progress_m: Mapping[int, float],
        laps: Mapping[int, int],
        crossed_s: Mapping[int, float],
        over: Mapping[int, float],
    ) -> list[tuple[int, int]]:
        """Bring the order up to date. Return the pairs (car, car passed), in the order found.

        ``laps`` holds the laps completed, ``crossed_s`` the time of the cars that have just crossed
        the line and ``over`` the race time of those that finished: they keep the order of their
        finish. A car that retired stays where its distance puts it.
        """
        changes = []
        moved = True
        while moved:
            moved = False
            for rank in range(len(self.order) - 1):
                front, back = self.order[rank], self.order[rank + 1]
                if self._passed(front, back, progress_m, laps, crossed_s, over):
                    self.order[rank], self.order[rank + 1] = back, front
                    changes.append((back, front))
                    moved = True
        return changes

    def _passed(
        self,
        front: int,
        back: int,
        progress_m: Mapping[int, float],
        laps: Mapping[int, int],
        crossed_s: Mapping[int, float],
        over: Mapping[int, float],
    ) -> bool:
        if laps[back] != laps[front]:
            return laps[back] > laps[front]
        if front in over or back in over:
            # With as many laps, a car still running has covered more distance than one that stopped
            # on the line.
            return front in over and back in over and over[back] < over[front]
        if front in crossed_s and back in crossed_s:
            return crossed_s[back] < crossed_s[front]
        lead = progress_m[back] - progress_m[front]
        return lead > self._clear[(min(front, back), max(front, back))]
