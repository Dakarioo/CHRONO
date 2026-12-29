"""Overtaking: what a driver foresees before he tries, and the record of each attempt.

An attempt is never won or lost by a draw. The driver compares two quick simulations, his car on
the line beside the axis and the other one on the axis, up to the next corner. If the lead that he
foresees is enough for him, he pulls out. The race then goes on with the usual equations: the pass
succeeds if his car really gets clear ahead, and only then.

He only tries on the inside of the next corner, on the straight or under braking. There are no
attempts around the outside, no feints and no defence from the car ahead.

The foresight ignores what the driver cannot know: the draws of the other one, his wake, a third
car. It is sometimes wrong, and the attempt is then given up.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, NamedTuple

from chrono.racing.car import RacePace

#: Time step (s) of the foresight, and longest time that a driver looks ahead.
_STEP_S = 0.1
_LONGEST_S = 20.0
#: Anticipation (s) of the corners in the foresight.
_VIEW_S = 0.3


class Runner(NamedTuple):
    """A car in the foresight: where it is and what it can do on its line."""

    progress_m: float
    speed_mps: float
    #: Squared ceiling of the speeds and length driven per metre of axis, at each node.
    ceiling_u: Sequence[float]
    stretch: Sequence[float]
    #: Largest acceleration at 0, 1, 2... m/s.
    acceleration: Sequence[float]
    step_m: float

    @classmethod
    def on_line(cls, pace: RacePace, line: int, progress_m: float, speed_mps: float) -> Runner:
        return cls(
            progress_m,
            speed_mps,
            *pace.quick[line],
            pace.acceleration,
            pace.lines.geometry.step_m,
        )

    def moved(self) -> Runner:
        """The same car one step later."""
        speed, place, count = self.speed_mps, self.progress_m, len(self.ceiling_u)
        ahead = int((place + speed * _VIEW_S) / self.step_m) % count
        wanted = (math.sqrt(self.ceiling_u[ahead]) - speed) / _VIEW_S
        change = min(wanted, self.acceleration[min(int(speed), len(self.acceleration) - 1)])
        new = max(0.0, speed + change * _STEP_S)
        length = self.stretch[int(place / self.step_m) % count]
        return self._replace(
            progress_m=float(place + 0.5 * (speed + new) * _STEP_S / length), speed_mps=float(new)
        )


class Foresight(NamedTuple):
    """Outcome expected by the attacker."""

    #: Lead (m) over the other car, centre to centre, when the first of the two is at the corner.
    lead_m: float
    #: The same when the first one starts to brake: negative if the pass is made under braking.
    braking_lead_m: float
    duration_s: float


def foresee(
    attacker: Runner,
    target: Runner,
    *,
    clear_m: float,
    behind_m: float,
    braking_m: float,
    corner_m: float,
) -> Foresight:
    """Drive both cars to the corner.

    Until ``clear_m``, the attacker is not beside the other car yet and stays ``behind_m`` behind.
    ``braking_m`` and ``corner_m`` are the places where the braking starts and ends. The positions
    count the distance along the axis over the laps.
    """
    time, braking_lead = 0.0, None
    while time < _LONGEST_S:
        time += _STEP_S
        attacker, target = attacker.moved(), target.moved()
        room = target.progress_m - behind_m - attacker.progress_m
        if attacker.progress_m < clear_m and room < 0.0:
            attacker = attacker._replace(
                progress_m=attacker.progress_m + room,
                speed_mps=min(attacker.speed_mps, target.speed_mps),
            )
        lead = attacker.progress_m - target.progress_m
        front = max(attacker.progress_m, target.progress_m)
        if braking_lead is None and front >= braking_m:
            braking_lead = lead
        if front >= corner_m:
            break
    return Foresight(lead, lead if braking_lead is None else braking_lead, time)


class Outcome(StrEnum):
    """How an attempt ended."""

    SUCCESS = "success"
    #: The attacker is still behind, or not clear, once the corner is over.
    ABANDONED = "abandoned"
    #: The space or the other car was not there any more: the attacker went back behind.
    CANCELLED = "cancelled"
    #: The race ended first, for one of the two cars.
    UNFINISHED = "unfinished"


@dataclass(slots=True)
class Attempt:
    """One attempt to pass another car, from the decision to the outcome."""

    id: int
    attacker: int
    target: int
    #: Line taken beside the axis, and side of the track: 1 on the left, -1 on the right.
    line: int
    side: int
    #: ``straight`` if the pass is expected before the braking, else ``braking``.
    kind: str
    started_s: float
    start_m: float
    #: Number of the corner on the map of the track, rank of its braking zone in the plan of the
    #: attacker, both from 1, and place where the corner is over.
    corner: int
    braking_zone: int
    corner_m: float
    #: Same place for the corner after it: the attempt cannot go beyond.
    last_m: float
    start_gap_m: float
    attacker_speed_mps: float
    target_speed_mps: float
    foreseen_lead_m: float
    #: Whether the target is a lap behind, or more.
    lapping: bool
    ended_s: float | None = None
    end_m: float | None = None
    end_speed_mps: float | None = None
    target_end_speed_mps: float | None = None
    #: Time when the attacker first came level with the other car, if he did.
    level_s: float | None = None
    outcome: Outcome | None = None
    reason: str = ""

    def close(
        self,
        outcome: Outcome,
        reason: str,
        time_s: float,
        place_m: float,
        speeds_mps: tuple[float, float | None],
    ) -> None:
        """Record the outcome, with the speeds of the attacker and of the other car."""
        self.outcome, self.reason = outcome, reason
        self.ended_s, self.end_m = time_s, place_m
        self.end_speed_mps, self.target_end_speed_mps = speeds_mps

    def to_dict(self, names: Sequence[str], lap_m: float) -> dict[str, Any]:
        """Plain values, with the names of the cars and the places in the lap."""
        ended = self.end_m
        return {
            "id": self.id,
            "attacker": names[self.attacker],
            "target": names[self.target],
            "kind": self.kind,
            "side": "left" if self.side > 0 else "right",
            "corner": self.corner,
            "braking_zone": self.braking_zone,
            "lapping": self.lapping,
            "started_s": self.started_s,
            "start_m": self.start_m % lap_m,
            "start_gap_m": self.start_gap_m,
            "attacker_speed_mps": self.attacker_speed_mps,
            "target_speed_mps": self.target_speed_mps,
            "foreseen_lead_m": self.foreseen_lead_m,
            "level_s": self.level_s,
            "ended_s": self.ended_s,
            "end_m": None if ended is None else ended % lap_m,
            "end_speed_mps": self.end_speed_mps,
            "target_end_speed_mps": self.target_end_speed_mps,
            "outcome": None if self.outcome is None else self.outcome.value,
            "reason": self.reason,
        }
