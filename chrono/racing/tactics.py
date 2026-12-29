"""Decisions of the drivers: which car to follow, when to change line, when to try a pass.

They are taken together, at regular times, in three stages:

1. **requests**: each driver decides from the same :class:`~chrono.racing.observation.Field` and
   from his own memory. No request depends on another one;
2. **arbitration**: the requests are examined from the first car of the race to the last. A change
   of line is granted if it leaves enough room to all the others, changes just granted included.
   This order settles the manoeuvres that cannot go together: the car ahead goes first;
3. **following**: with the lines now known, each driver gets the cars that he has to stay behind.

A driver is in one of four modes. On the straight after the start he keeps the column of his slot
(``LAUNCH``). He then goes back to the axis when there is room (``RETURN``). There he follows the
car ahead (``RUN``) and may leave the axis to pass it (``ATTACK``), before he returns to it.

Two rules keep the cars apart:

* two cars are side by side only on two lines of :class:`~chrono.racing.lines.RaceLines` with
  enough space between them. A driver on his own line first goes back to the clean axis;
* a driver who returns to the axis waits until the cars ahead and behind leave him a safe gap. The
  one just behind lets him in.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

import numpy as np

from chrono.drivers.model import RaceCraft
from chrono.racing.car import OWN, LineChange, RacingCar
from chrono.racing.lines import RaceLines
from chrono.racing.observation import STRAY_M, CarView, Field, bumpers, clashes, side_by_side
from chrono.racing.overtaking import Attempt, Outcome, Runner, foresee
from chrono.tracks.layout import track_layout

AXIS = RaceLines.AXIS

#: Time (s) and distances (m) over which a car goes from the axis to a side line or back.
_WAY_S, _SHORTEST_WAY_M, _LONGEST_WAY_M = 2.2, 30.0, 150.0
#: Same time between the own line of the driver and the axis: they are close.
_SMALL_WAY_S = 1.0
#: Distance (m) to a car on another line under which a driver keeps to the clean axis, and distance
#: from which he forgets it.
_NEAR_M, FAR_M = 70.0, 100.0
#: Distance (m) from the axis from which a car leaves no doubt that it is on another line.
_ASIDE_M = 1.0
#: Time (s) during which a driver waits for a comfortable gap before he accepts a merely safe one.
_PATIENCE_S = 4.0
#: Share of the braking capacity counted on to absorb a difference of speed.
_SOFT_SHARE = 0.8
#: Shortest headway (s), for a driver who is about to pass or to fall back, and the one that he
#: asks for to change line in front of another car or behind it.
_TIGHT_S = 0.4
_MERGE_S = 0.3
#: Time (s) between two studies of the same opportunity.
_LOOK_S = 0.5
#: Longest attempt (s), and longest time (s) stuck behind a third car during an attempt.
_LONGEST_ATTEMPT_S, _LONGEST_STUCK_S = 30.0, 1.5
#: Share of the curvature of the apex under which a corner is over.
_EXIT_SHARE = 0.3


class Mode(StrEnum):
    """What a driver is doing."""

    LAUNCH = "launch"
    RUN = "run"
    ATTACK = "attack"
    RETURN = "return"


class Leader(NamedTuple):
    """A car to stay behind."""

    car: int
    #: Distance (m) to keep between the centres, and the one at which the cars would touch.
    distance_m: float
    bumpers_m: float
    #: Time (s) to keep on top of the distance.
    headway_s: float
    #: Place (over the laps) from which the lines are apart: the car does not count beyond it.
    until_m: float
    #: Whether the car is on another line, far enough: there is no contact to avoid.
    apart: bool = False


class Turn(NamedTuple):
    """A corner, as a driver uses it to prepare a pass. Distances in the lap, along the axis."""

    #: Number of the corner in the layout of the track: the one of the maps. 0 without any.
    number: int
    #: Rank among the braking zones of this driver, from 1. A corner taken flat out has none.
    zone: int
    braking_m: float
    apex_m: float
    exit_m: float
    #: Inside of the corner: 1 on the left, -1 on the right.
    side: int


@dataclass(slots=True)
class Memory:
    """What one driver remembers from one decision to the next."""

    mode: Mode
    #: Time when the mode began.
    since_s: float = 0.0
    next_look_s: float = 0.0
    attempt: Attempt | None = None
    #: Car behind which the driver goes back after an attempt that failed.
    behind: int | None = None
    #: Place of the last corner for which he already tried, over the laps.
    tried_m: float = -math.inf
    #: Time since which a third car holds him back during an attempt.
    stuck_s: float | None = None


class _Request(NamedTuple):
    car: int
    line: int
    length_m: float
    attack: Attempt | None = None


class Tactics:
    """Decisions of all the drivers of a race."""

    def __init__(
        self,
        cars: Sequence[RacingCar],
        lines: RaceLines,
        holds_m: Sequence[float],
        *,
        overtaking: bool,
    ) -> None:
        """``holds_m`` is the place of the first lap up to which each car keeps its column."""
        self._cars, self._lines = cars, lines
        self._holds_m, self._overtaking = holds_m, overtaking
        self._crafts: list[RaceCraft] = [car.plan.driver.craft for car in cars]
        self._turns = [_turns(car, lines) for car in cars]
        self.memories = [
            Memory(Mode.RUN if car.line in (OWN, AXIS) else Mode.LAUNCH) for car in cars
        ]
        #: Cars to stay behind, for each driver.
        self.leaders: list[tuple[Leader, ...]] = [() for _ in cars]
        self.attempts: list[Attempt] = []
        #: Pairs (behind, ahead) where the first one lets the second one in.
        self._yields: set[tuple[int, int]] = set()

    def decide(self, clock_s: float, field: Field, order: Sequence[int]) -> None:
        """Take the decisions of one instant. ``order`` goes from the first car to the last."""
        present = [car for car in order if car in field.views]
        requests = []
        for i in present:
            self._review(i, field, clock_s)
        for i in present:
            request = self._request(i, field, clock_s)
            if request is not None:
                requests.append(request)
        now = dict(field.views)
        self._yields = set()
        for request in requests:
            self._arbitrate(request, field, now, clock_s)
        for i in present:
            self.leaders[i] = self._leaders(i, field, now)

    # Attempts in progress -------------------------------------------------------------------------

    def _review(self, i: int, field: Field, clock_s: float) -> None:
        """Move from one mode to the next when what the driver waited for has happened."""
        memory, view = self.memories[i], field.views[i]
        place = view.motion.progress_m
        if memory.mode is Mode.LAUNCH and place >= self._holds_m[i]:
            self._enter(i, Mode.RETURN, clock_s)
        elif memory.mode is Mode.RETURN and view.line == AXIS and not view.moving:
            self._enter(i, Mode.RUN, clock_s)
        elif memory.behind is not None and memory.behind in field.views:
            j = memory.behind
            if field.gap(i, j) <= -self._distance(j, i, field.views):
                # He gave up too late and is clear ahead: he will not wait for the other car.
                memory.behind = None
        elif memory.mode is Mode.ATTACK:
            assert memory.attempt is not None  # noqa: S101 - set with the mode
            verdict = self._judge(i, memory.attempt, field, clock_s)
            if verdict is not None:
                self._end(i, *verdict, field, clock_s)

    def _enter(self, i: int, mode: Mode, clock_s: float) -> None:
        memory = self.memories[i]
        memory.mode, memory.since_s, memory.stuck_s = mode, clock_s, None
        if mode is not Mode.RETURN:
            memory.behind = None

    def _judge(
        self, i: int, attempt: Attempt, field: Field, clock_s: float
    ) -> tuple[Outcome, str] | None:
        """Outcome of an attempt, if it is known."""
        j, memory = attempt.target, self.memories[i]
        if j not in field.views:
            return Outcome.UNFINISHED, "target_left"
        own, other = field.views[i], field.views[j]
        gap = field.gap(i, j)
        clear = self._distance(j, i, field.views)
        if gap <= -clear:
            return Outcome.SUCCESS, "clear_ahead"
        if gap <= 0.0 and attempt.level_s is None:
            attempt.level_s = clock_s
        place = own.motion.progress_m
        if place >= attempt.last_m:
            return Outcome.ABANDONED, "not_clear"
        if gap > 0.0 and place >= attempt.corner_m:
            return Outcome.ABANDONED, "still_behind"
        slower = own.motion.speed_mps < other.motion.speed_mps - 0.5
        if gap > clear and slower and not own.moving and clock_s - attempt.started_s > _WAY_S:
            return Outcome.ABANDONED, "losing_ground"
        if clock_s - attempt.started_s > _LONGEST_ATTEMPT_S:
            return Outcome.ABANDONED, "too_long"
        third = any(leader.car != j for leader in self.leaders[i]) and self._cars[i].held
        if not third:
            memory.stuck_s = None
        elif memory.stuck_s is None:
            memory.stuck_s = clock_s
        elif clock_s - memory.stuck_s > _LONGEST_STUCK_S:
            return Outcome.CANCELLED, "no_room"
        return None

    def _end(self, i: int, outcome: Outcome, reason: str, field: Field, clock_s: float) -> None:
        memory = self.memories[i]
        attempt = memory.attempt
        assert attempt is not None  # noqa: S101 - only called during an attempt
        motion = field.views[i].motion
        other = field.views.get(attempt.target)
        speeds = (motion.speed_mps, other.motion.speed_mps if other else None)
        attempt.close(outcome, reason, clock_s, motion.progress_m, speeds)
        memory.attempt = None
        self._enter(i, Mode.RETURN, clock_s)
        memory.next_look_s = clock_s + _LOOK_S
        if outcome is not Outcome.SUCCESS and other is not None:
            memory.behind = attempt.target

    def leave(self, i: int, clock_s: float, place_m: float, speed_mps: float) -> None:
        """Forget a car that has finished or retired."""
        memory = self.memories[i]
        if memory.attempt is not None:
            speeds = (speed_mps, None)
            memory.attempt.close(Outcome.UNFINISHED, "race_over", clock_s, place_m, speeds)
            memory.attempt = None
        self.leaders[i] = ()

    # Requests -------------------------------------------------------------------------------------

    def _request(self, i: int, field: Field, clock_s: float) -> _Request | None:
        memory, view = self.memories[i], field.views[i]
        speed = view.motion.speed_mps
        if view.moving or memory.mode in (Mode.LAUNCH, Mode.ATTACK):
            return None
        if self._overtaking and clock_s >= memory.next_look_s and memory.behind is None:
            attack = self._opportunity(i, field, clock_s)
            if attack is not None:
                return attack
        if memory.mode is Mode.RETURN:
            return _Request(i, AXIS, _way(speed, _WAY_S))
        reach = _NEAR_M if view.line == OWN else FAR_M
        beside = any(off_axis(field.views[j]) for _, j in field.around(i, reach))
        wanted = AXIS if beside else OWN
        return None if wanted == view.line else _Request(i, wanted, _way(speed, _SMALL_WAY_S))

    def _opportunity(self, i: int, field: Field, clock_s: float) -> _Request | None:
        """Look for a pass on the car ahead before the next corner."""
        views, memory, craft = field.views, self.memories[i], self._crafts[i]
        own = views[i]
        place, speed = own.motion.progress_m, own.motion.speed_mps
        reach = 30.0 + (craft.following_time_s + 1.0) * speed
        ahead = [(gap, j) for gap, j in field.ahead(i, reach) if views[j].on_axis]
        if not ahead:
            return None
        gap, j = ahead[0]
        other = views[j]
        distance = self._distance(i, j, views)
        comfort = distance + (craft.following_time_s + 0.6) * speed + 5.0
        hindered = self._cars[i].held or speed > other.motion.speed_mps + 0.3
        if gap > comfort or not hindered:
            return None
        turn, lap_m = self._next_turn(i, place)
        length = _way(speed, _WAY_S)
        if turn is None or place + 0.7 * length > lap_m + turn.braking_m:
            return None
        if memory.tried_m == lap_m + turn.apex_m:
            return None
        memory.next_look_s = clock_s + _LOOK_S
        line = self._lines.side[turn.side]
        if line is None or (not own.on_axis and own.line != line):
            return None
        if off_axis(other) or self.memories[j].mode is not Mode.RUN or self._targeted(j):
            return None
        if len(ahead) > 1:
            third = ahead[1][1]
            room = self._distance(i, third, views) + self._distance(j, i, views)
            if ahead[1][0] - gap < room:
                return None
        aside = own.line == line
        foresight = foresee(
            Runner.on_line(self._cars[i].pace, line, place, speed),
            Runner.on_line(self._cars[j].pace, AXIS, place + gap, other.motion.speed_mps),
            clear_m=place if aside else place + 0.6 * length,
            behind_m=distance,
            braking_m=lap_m + turn.braking_m,
            corner_m=lap_m + turn.apex_m,
        )
        if foresight.lead_m < craft.overtaking_lead_m:
            return None
        after, after_lap_m = self._next_turn(i, lap_m + turn.exit_m)
        attempt = Attempt(
            id=0,
            attacker=i,
            target=j,
            line=line,
            side=turn.side,
            kind="straight" if foresight.braking_lead_m >= 0.0 else "braking",
            started_s=clock_s,
            start_m=place,
            corner=turn.number,
            braking_zone=turn.zone,
            corner_m=lap_m + turn.exit_m,
            last_m=after_lap_m + after.exit_m if after else math.inf,
            start_gap_m=gap,
            attacker_speed_mps=speed,
            target_speed_mps=other.motion.speed_mps,
            foreseen_lead_m=foresight.lead_m,
            lapping=own.motion.progress_m + gap - other.motion.progress_m
            > 0.5 * self._lines.geometry.length_m,
        )
        return _Request(i, line, length, attempt)

    def _targeted(self, j: int) -> bool:
        return any(m.attempt is not None and m.attempt.target == j for m in self.memories)

    def _next_turn(self, i: int, place_m: float) -> tuple[Turn | None, float]:
        """First corner whose exit is ahead, and start of the lap in which it is."""
        length = self._lines.geometry.length_m
        lap_m = math.floor(place_m / length) * length
        turns = self._turns[i]
        for start in (lap_m, lap_m + length):
            for turn in turns:
                if start + turn.exit_m > place_m:
                    return turn, start
        return None, lap_m

    # Arbitration ----------------------------------------------------------------------------------

    def _arbitrate(
        self, request: _Request, field: Field, now: dict[int, CarView], clock_s: float
    ) -> None:
        """Grant a request if the lines already granted leave room for it."""
        i, attempt, memory = request.car, request.attack, self.memories[request.car]
        if attempt is not None and (
            self._targeted(attempt.target) or not self._clean(attempt.target, now)
        ):
            return
        if request.line != now[i].line:
            change = self._cars[i].sketch_line(request.line, request.length_m)
            if not (now[i].on_axis and request.line in (OWN, AXIS)):
                blockers = self._blockers(i, change, request.length_m, field, now, clock_s)
                if blockers:
                    if memory.mode is Mode.RETURN:
                        self._yields |= {
                            (j, i) for gap, j in blockers if gap < 0.0 and j != memory.behind
                        }
                    return
            if not self._grant(i, change, now):
                return
        if attempt is not None:
            attempt.id = len(self.attempts) + 1
            self.attempts.append(attempt)
            memory.attempt = attempt
            memory.tried_m = attempt.corner_m
            turn, lap_m = self._next_turn(i, attempt.start_m)
            if turn is not None:
                memory.tried_m = lap_m + turn.apex_m
            self._enter(i, Mode.ATTACK, clock_s)

    def _grant(self, i: int, change: LineChange, now: dict[int, CarView]) -> bool:
        car = self._cars[i]
        if not car.take(change):
            return False
        now[i] = now[i]._replace(line=change.line, moving=True, table=car.table)
        return True

    def _clean(self, j: int, now: dict[int, CarView]) -> bool:
        """Bring a car that is about to be passed back to the clean axis, if it is not there."""
        if now[j].line != OWN:
            return now[j].line == AXIS
        change = self._cars[j].sketch_line(AXIS, _way(now[j].motion.speed_mps, _SMALL_WAY_S))
        return self._grant(j, change, now)

    def _blockers(
        self,
        i: int,
        change: LineChange,
        length_m: float,
        field: Field,
        now: dict[int, CarView],
        clock_s: float,
    ) -> list[tuple[float, int]]:
        """Cars to which a new line would not leave enough room, with their gaps."""
        memory, own = self.memories[i], now[i]
        place, speed = own.motion.progress_m, own.motion.speed_mps
        waited = (clock_s - memory.since_s) / _PATIENCE_S
        comfort = max(0.0, 1.0 - waited) if memory.mode is Mode.RETURN else 0.0
        found = []
        for gap, j in field.around(i, length_m + 60.0):
            other = now[j]
            start = place if gap < 0.0 else place + gap - self._distance(i, j, now)
            end = max(place + length_m, place + gap) + 60.0
            new = clashes(own, other, start, end, change)
            if not new or set(new) <= set(clashes(own, other, start, end)):
                continue
            first, second = (i, j) if gap >= 0.0 else (j, i)
            follower, leader = now[first].motion.speed_mps, now[second].motion.speed_mps
            braking = _SOFT_SHARE * self._cars[first].pace.braking_at(follower)
            # The car ahead may brake too: what counts is the difference of the stopping distances.
            stop = max(0.0, follower * follower - leader * leader) / (2.0 * braking)
            room = abs(gap) - self._distance(first, second, now)
            headway = max(_MERGE_S, comfort * self._crafts[first].following_time_s)
            if room < stop + headway * speed:
                found.append((gap, j))
        return found

    # Following ------------------------------------------------------------------------------------

    def _leaders(self, i: int, field: Field, now: dict[int, CarView]) -> tuple[Leader, ...]:
        """Cars that a driver has to stay behind until the next decision."""
        own, memory, craft = now[i], self.memories[i], self._crafts[i]
        speed = own.motion.speed_mps
        found: list[Leader] = []
        returning = memory.mode is Mode.RETURN and not own.moving
        for gap, j in field.ahead(i, 40.0 + 2.5 * speed):
            other = now[j]
            tight = memory.attempt is not None and memory.attempt.target == j
            until = self._until(own, other, gap, self._distance(i, j, now))
            apart = returning and other.on_axis and until == -math.inf
            if returning and other.on_axis and until < math.inf:
                # On his way back, a driver does not look for another car to pass.
                until, tight = math.inf, True
            if until == -math.inf:
                continue
            headway = min(_TIGHT_S, craft.following_time_s) if tight else craft.following_time_s
            found.append(self._leader(i, j, now, headway, until, apart=apart))
            if len(found) == 2:
                break
        known = {leader.car for leader in found}
        asked = {ahead for behind, ahead in self._yields if behind == i}
        if memory.behind is not None and memory.behind in now:
            asked.add(memory.behind)
        found += [
            self._leader(i, j, now, _TIGHT_S, math.inf, apart=True)
            for j in sorted(asked)
            if j not in known
        ]
        return tuple(found)

    def _leader(
        self,
        i: int,
        j: int,
        now: dict[int, CarView],
        headway_s: float,
        until_m: float,
        *,
        apart: bool,
    ) -> Leader:
        return Leader(
            j,
            self._distance(i, j, now),
            bumpers(now[i], now[j]),
            max(headway_s, self._cars[i].plan.driver.reaction_time_s),
            until_m,
            apart,
        )

    def _distance(self, i: int, j: int, views: dict[int, CarView]) -> float:
        """Distance along the axis that the car ``i`` keeps behind the car ``j``, at rest."""
        a, b = views[i], views[j]
        return bumpers(a, b) + self._crafts[i].minimum_gap_m / min(a.stretch, b.stretch, 1.0)

    @staticmethod
    def _until(own: CarView, other: CarView, gap: float, distance: float) -> float:
        """Place up to which a car must stay behind another one: everywhere, or nowhere."""
        together = own.on_axis and other.on_axis
        if together or OWN in (own.line, other.line):
            return math.inf
        needed = side_by_side(own, other)
        if not own.moving and not other.moving:
            if own.line == other.line:
                return math.inf
            place = own.motion.progress_m
            apart = abs(own.table.offset_at(place) - other.table.offset_at(place + gap)) >= needed
            strays = abs(other.aside_m) > STRAY_M or abs(own.aside_m) > STRAY_M
            if apart and (not strays or abs(own.offset_m - other.offset_m) >= needed):
                return -math.inf
            return math.inf
        place, speed = own.motion.progress_m, own.motion.speed_mps
        start, end = max(place, place + gap - distance), place + gap + 150.0
        found = clashes(own, other, start, end)
        if not found:
            return -math.inf
        release = found[-1] + 10.0
        if release >= end:
            return math.inf
        # The lines are apart further on. Would the car be there before the other one is gone?
        time = (release - place) / max(speed, 1.0)
        expected = gap + (other.motion.speed_mps - speed) * time
        return -math.inf if expected >= distance else release


def off_axis(view: CarView) -> bool:
    """Whether a car is on another line than the axis, or still far from it on its way back."""
    return not view.on_axis or abs(view.offset_m - view.aside_m) > _ASIDE_M


def _way(speed_mps: float, time_s: float) -> float:
    """Distance (m) over which a car changes line."""
    return min(_LONGEST_WAY_M, max(_SHORTEST_WAY_M, time_s * speed_mps))


def _turns(car: RacingCar, lines: RaceLines) -> tuple[Turn, ...]:
    """Corners of a lap, as the driver knows them."""
    geometry, step = lines.geometry, lines.geometry.step_m
    kappa, count = geometry.curvature_1pm, geometry.count
    layout = track_layout(geometry.track)
    turns = []
    for zone, corner in enumerate(car.plan.corners, start=1):
        peak = float(kappa[corner.apex])
        after = np.sign(peak) * np.roll(kappa, -corner.apex) < _EXIT_SHARE * abs(peak)
        exit_node = corner.apex + int(after.argmax())
        braking = corner.braking if corner.braking <= corner.apex else corner.braking - count
        side = 1 if peak > 0 else -1
        apex_m = corner.apex * step
        mapped = layout.nearest_corner(apex_m)
        number = mapped.number if mapped else 0
        turns.append(Turn(number, zone, braking * step, apex_m, exit_node * step, side))
    return tuple(sorted(turns, key=lambda turn: turn.apex_m))
