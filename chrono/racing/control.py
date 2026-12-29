"""Runs a race: what links the cars, and what the race keeps of them.

It follows :class:`~chrono.multicar.simulation.Interactions`. Before each move it observes all the
cars, lets the drivers decide (:mod:`chrono.racing.tactics`) and gives each car its limit behind the
others and its wake. After the move it times the cars, updates the order, shows the flag and hands
the positions to the monitor of the contacts. It never touches the state of a car.
"""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, NamedTuple

import numpy as np

from chrono.core.errors import SolverError
from chrono.drivers.car import CarStatus, DrivenCar
from chrono.drivers.model import Driver
from chrono.drivers.plan import DrivingPlan
from chrono.racing.car import RacePace, RacingCar
from chrono.racing.classification import (
    RaceOrder,
    RaceStatus,
    Standing,
    TimingLoops,
)
from chrono.racing.events import EventType, RaceEvent
from chrono.racing.grid import GridSlot
from chrono.racing.lines import RaceLines
from chrono.racing.monitor import ContactMonitor, Pose
from chrono.racing.observation import STRAY_M, CarView, Field
from chrono.racing.overtaking import Attempt, Outcome
from chrono.racing.settings import RaceSettings
from chrono.racing.start import reaction_time
from chrono.racing.tactics import FAR_M, Mode, Tactics, off_axis
from chrono.racing.traffic import Motion, Trail, following_limit
from chrono.vehicles.model import Body, Vehicle

#: Time (s) without danger after which a hard braking behind another car is a new one.
_CALM_S = 2.0
#: Time (s) during which the motion of a car remains known to the others.
_TRAIL_S = 12.0
#: Distance (m) over which a driver sees the queue in front of the car ahead.
_QUEUE_M = 80.0
#: Time (s) to the car ahead under which a driver is behind it, for the analyses.
_BEHIND_S = 1.5


@dataclass(frozen=True, slots=True)
class Entrant:
    """One car entered in the race."""

    #: Name of the car in the results: it does not depend on the order of the entries.
    id: str
    number: int
    vehicle: Vehicle
    body: Body
    driver: Driver
    seed: int
    slot: GridSlot
    #: Distance, in laps, after which the car gives up. A scenario, never a draw.
    retires_after: float | None = None


class SpanKind(StrEnum):
    """What the traffic did to a car during some time."""

    #: Another car ahead at less than 1.5 s.
    BEHIND = "behind"
    #: The driver goes slower than he would alone, because of the car ahead.
    HELD = "held"
    SLIPSTREAM = "slipstream"
    #: The car is off the axis: attempt to pass, way back, or wait for the room to come back.
    ASIDE = "aside"
    #: The driver leaves his own line for the clean axis, because another car is aside near him.
    BESIDE = "beside"
    #: The driver brakes hard to avoid the car ahead.
    DANGER = "danger"


class Span(NamedTuple):
    """Part of a race during which something held for one car."""

    kind: SpanKind
    started_s: float
    ended_s: float
    #: Distance along the axis over the laps, zero on the start line.
    start_m: float
    end_m: float


#: What a car can be doing at a recorded instant, in the order of the codes kept in memory.
STATES = (
    "grid",
    "launch",
    "return",
    "attack",
    "free",
    "behind",
    "held",
    "finished",
    "retired",
)
_CODES = {name: code for code, name in enumerate(STATES)}


class RaceControl:
    """Everything that is common to the cars of one race."""

    def __init__(
        self,
        entrants: Sequence[Entrant],
        lines: RaceLines,
        laps: int,
        settings: RaceSettings,
        race_id: str,
    ) -> None:
        self.entrants, self.lines, self.laps = tuple(entrants), lines, laps
        self.race_id = race_id
        self.settings, self.dt = settings, settings.time_step_s
        self._length = lines.geometry.length_m
        self._ranks = {entrant.id: k for k, entrant in enumerate(entrants)}
        self._paces: dict[int, RacePace] = {}
        self._every = {
            name: settings.steps(name) for name in ("decision_period_s", "sampling_s", "history_s")
        }
        self.cars: list[RacingCar] = []
        self.reactions_s: list[float] = []
        self.events: list[RaceEvent] = []
        #: Position in the race and state of each car, at the instants where the simulation records
        #: its place.
        self.marks: list[tuple[array[int], array[int]]] = [
            (array("H"), array("B")) for _ in entrants
        ]
        #: Classification at regular times, from the first car to the last.
        self.history: list[tuple[float, tuple[Standing, ...]]] = []
        self.spans: list[list[Span]] = [[] for _ in entrants]
        count = len(entrants)
        self.laps_done = [0] * count
        #: Race time at each crossing of the line that completes a lap.
        self.crossings_s: list[list[float]] = [[] for _ in entrants]
        self.over_s: dict[int, float] = {}
        self.retired: dict[int, str] = {}
        #: Race time when the winner finished.
        self.flag_s: float | None = None
        self.best_lap: tuple[float, int, int] | None = None

    # Preparation ----------------------------------------------------------------------------------

    def identity(self) -> str:
        return self.race_id

    def enter(self, name: str, plan: DrivingPlan, create: Callable[..., DrivenCar]) -> RacingCar:
        """Place a car on its slot."""
        entrant = self.entrants[self._ranks[name]]
        if id(plan) not in self._paces:
            self._paces[id(plan)] = RacePace(plan, self.lines)
        pace = self._paces[id(plan)]
        reaction = reaction_time(entrant.driver, entrant.seed)
        car = create(
            RacingCar,
            pace=pace,
            slot=(self.lines.at(entrant.slot.lateral_m), entrant.slot.distance_m),
            reaction_s=reaction,
        )
        assert isinstance(car, RacingCar)  # noqa: S101 - built just above
        self.cars.append(car)
        self.reactions_s.append(reaction)
        if len(self.cars) == len(self.entrants):
            self._begin()
        return car

    def _begin(self) -> None:
        """Get ready once all the cars are there."""
        cars, bodies = self.cars, [entrant.body for entrant in self.entrants]
        share = self.settings.hold_share
        holds = [
            share * min((c.braking * car.plan.mesh.step_m for c in car.plan.corners), default=0.0)
            for car in cars
        ]
        self.tactics = Tactics(cars, self.lines, holds, overtaking=self.settings.overtaking)
        grid = sorted(range(len(cars)), key=lambda k: self.entrants[k].slot.position)
        clear = {
            (i, j): 0.5 * (bodies[i].length_m + bodies[j].length_m)
            for i in range(len(cars))
            for j in range(i + 1, len(cars))
        }
        self.order = RaceOrder(grid, clear)
        self.loops = TimingLoops(len(cars))
        self.monitor = ContactMonitor(
            self.lines.geometry,
            np.array([0.5 * body.length_m for body in bodies]),
            np.array([0.5 * body.width_m for body in bodies]),
            self.dt,
        )
        self._areas = [entrant.vehicle.aerodynamics.frontal_area_m2 for entrant in self.entrants]
        self._past = [Trail(round(_TRAIL_S / self.dt)) for _ in cars]
        self._near: list[list[int]] = [[] for _ in cars]
        #: Lowest speed among the cars close ahead of each one.
        self._queues = [math.inf] * len(cars)
        self._places = [car.path_position_m for car in cars]
        self._moved = [False] * len(cars)
        self._valid = [True] * len(cars)
        self._calm_until = [-math.inf] * len(cars)
        self._open: list[dict[SpanKind, tuple[float, float]]] = [{} for _ in cars]
        self._behind = [False] * len(cars)
        #: Whether each car has reached the axis since the start.
        self._settled = [False] * len(cars)
        #: Attempts whose outcome is not known yet.
        self._pending: list[Attempt] = []
        self._reported = 0
        self.events.append(
            RaceEvent(
                EventType.GRID,
                0.0,
                tuple(self.entrants[k].id for k in grid),
                data={"slots": [self.entrants[k].slot.to_dict() for k in grid]},
            )
        )
        self.events.append(RaceEvent(EventType.START, 0.0, (), data={"laps": self.laps}))
        self.monitor.record(self._poses())

    # Before the cars move -------------------------------------------------------------------------

    def decide(self, steps: int) -> None:
        """Observe the cars, then give each of them its limit and its wake."""
        clock, cars = steps * self.dt, self.cars
        active = [k for k, car in enumerate(cars) if car.status is CarStatus.RUNNING]
        for k in active:
            car = cars[k]
            self._past[k].add(Motion(car.path_position_m, car.speed, car.acceleration))
        if steps % self._every["decision_period_s"] == 0:
            self._observe_and_decide(active, clock)
        if steps % self._every["sampling_s"] == 0:
            for k in active:
                self._note(k)
        if steps % self._every["history_s"] == 0:
            self.history.append((clock, self.standings()))
        offsets = {k: cars[k].deviation for k in active}
        for k in active:
            limit, danger = self._limit(k)
            share = self._share(k, offsets)
            car = cars[k]
            car.limit_mps2 = limit
            car.set_drag_share(share)
            if danger is not None:
                self._warn(k, danger, clock)
            self._mark(k, SpanKind.SLIPSTREAM, share < 0.99, clock)
            self._mark(k, SpanKind.DANGER, danger is not None, clock)
            self._mark(k, SpanKind.HELD, car.held, clock)

    def _observe_and_decide(self, active: list[int], clock: float) -> None:
        field = Field([self._view(k) for k in active], self._length)
        self.tactics.decide(clock, field, self.order.order)
        attempts = self.tactics.attempts
        for attempt in attempts[self._reported :]:
            self._tell(attempt, EventType.OVERTAKE_ATTEMPT, attempt.started_s, attempt.start_m)
            self._pending.append(attempt)
        self._reported = len(attempts)
        reach = self.settings.slipstream.length_m + 20.0
        for k in active:
            ahead = field.ahead(k, reach)
            self._queues[k] = min(
                (field.views[j].motion.speed_mps for gap, j in ahead if gap <= _QUEUE_M),
                default=math.inf,
            )
            self._near[k] = [j for _, j in ahead[:3]]
            speed = field.views[k].motion.speed_mps
            close = field.ahead(k, 10.0 + _BEHIND_S * speed)
            self._behind[k] = bool(close) and self._moved[k]
            self._mark(k, SpanKind.BEHIND, self._behind[k], clock)
            view = field.views[k]
            aside = off_axis(view)
            self._settled[k] |= not aside
            # The slot of the grid is nobody's fault, unless the car has to wait to leave it.
            waits = self.tactics.memories[k].mode is Mode.RETURN and not self.cars[k].moving_aside
            self._mark(k, SpanKind.ASIDE, aside and (self._settled[k] or waits), clock)
            beside = view.line == RaceLines.AXIS and any(
                off_axis(field.views[j]) for _, j in field.around(k, FAR_M)
            )
            self._mark(k, SpanKind.BESIDE, beside and not aside, clock)

    def _view(self, k: int) -> CarView:
        car, body = self.cars[k], self.entrants[k].body
        table, place = car.table, car.path_position_m
        stretch = 1.0
        if table.stretch is not None:
            node = (int(place // table.step) - table.origin) % table.count
            stretch = table.stretch[node]
        return CarView(
            car=k,
            motion=self._past[k].now,
            offset_m=car.deviation,
            aside_m=car.aside,
            line=car.line,
            moving=car.moving_aside,
            table=table,
            half_length_m=0.5 * body.length_m,
            half_width_m=0.5 * body.width_m,
            stretch=stretch,
        )

    def _limit(self, k: int) -> tuple[float, int | None]:
        """Largest acceleration that the cars ahead leave, and the one that is dangerously close."""
        limit, danger = math.inf, None
        leaders = self.tactics.leaders[k]
        if not leaders:
            return limit, danger
        own, car, length = self._past[k].now, self.cars[k], self._length
        lag = round(car.plan.driver.reaction_time_s / self.dt)
        # From one end to the other, the pedals move at a constant rate: half of the time counts.
        pedals = round(0.5 * car.plan.driver.command_time_s / self.dt)
        braking = car.pace.braking_at(own.speed_mps)
        for leader in leaders:
            trail, other = self._past[leader.car], self.cars[leader.car]
            if own.progress_m >= leader.until_m or other.status is not CarStatus.RUNNING:
                continue
            there = trail.now.progress_m
            found = following_limit(
                own,
                trail,
                length * round((own.progress_m - there) / length),
                headway=round(leader.headway_s / self.dt),
                reaction=lag,
                pedals=pedals,
                dt=self.dt,
                distance_m=leader.distance_m,
                bumpers_m=leader.bumpers_m,
                braking_mps2=braking,
                lowest_mps=min(other.pace.lowest_at(there), self._queues[leader.car]),
                apart=leader.apart,
            )
            if found.acceleration_mps2 < limit:
                limit = found.acceleration_mps2
            if found.danger:
                danger = leader.car
        return limit, danger

    def _share(self, k: int, offsets: dict[int, float]) -> float:
        """Share of its drag that a car keeps, in the closest wake."""
        share, own = 1.0, self._past[k].now.progress_m
        for j in self._near[k]:
            if j not in offsets:
                continue
            gap = (self._past[j].now.progress_m - own) % self._length
            if gap > 0.5 * self._length:
                continue
            body = self.entrants[j].body
            gap -= 0.5 * (body.length_m + self.entrants[k].body.length_m)
            share = min(
                share,
                self.settings.slipstream.drag_share(
                    gap,
                    offsets[j] - offsets[k],
                    body.width_m,
                    self._areas[j] / self._areas[k],
                ),
            )
        return share

    # After the move -------------------------------------------------------------------------------

    def settle(self, steps: int) -> None:
        """Time the cars, update the order and end the race of those that are done."""
        clock = steps * self.dt
        crossed: dict[int, float] = {}
        retired: list[int] = []
        for k, car in enumerate(self.cars):
            if k in self.over_s or k in self.retired:
                continue
            place = car.path_position_m
            self.loops.cross(k, clock, self.dt, self._places[k], place)
            self._places[k] = place
            if not self._moved[k] and car.speed > 0.0:
                self._moved[k] = True
                self._add(EventType.START_REACTION, clock - self.dt, k, place)
            if car.completed_laps > self.laps_done[k]:
                drive = car.drives[-1]
                crossed[k] = drive.started_s + (drive.lap_time_s or 0.0)
                self.laps_done[k] += 1
                self.crossings_s[k].append(crossed[k])
            quits = self.entrants[k].retires_after
            if quits is not None and place >= quits * self._length and not crossed.get(k):
                car.withdraw()
            if car.status is CarStatus.RETIRED:
                given_up = quits is not None and place >= quits * self._length
                self.retired[k] = "scenario" if given_up else "lost_control"
                retired.append(k)
            elif self._valid[k] != car.on_track:
                self._valid[k] = car.on_track
                if not car.on_track:
                    self._add(EventType.OFF_TRACK, clock, k, place)
        self._show_flag(crossed)
        self._update_order(crossed, clock)
        for k in sorted(crossed, key=lambda k: (crossed[k], k)):
            self._cross_line(k, crossed[k])
        for k in retired:
            self._add(
                EventType.RETIREMENT, clock, k, self._places[k], data={"reason": self.retired[k]}
            )
        for k in (*crossed, *retired):
            if self.cars[k].status is not CarStatus.RUNNING:
                self._leave(k, clock)
        self._tell_outcomes()
        self.monitor.record(self._poses())

    def _show_flag(self, crossed: dict[int, float]) -> None:
        """End the race of the cars that cross the line after the winner."""
        ended = [time for k, time in crossed.items() if self.laps_done[k] >= self.laps]
        if self.flag_s is None and ended:
            self.flag_s = min(ended)
        for k, time in crossed.items():
            flagged = self.flag_s is not None and time >= self.flag_s
            if self.laps_done[k] >= self.laps or (flagged and self.settings.rules.flag_for_all):
                self.over_s[k] = time
                self.cars[k].finish()

    def _update_order(self, crossed: dict[int, float], clock: float) -> None:
        progress = dict(enumerate(self._places))
        laps = dict(enumerate(self.laps_done))
        for k, passed in self.order.update(progress, laps, crossed, self.over_s):
            cause, attempt = self._cause(k, passed)
            data: dict[str, Any] = {"cause": cause, "to": self.order.position(k)}
            if attempt is not None:
                data["attempt"] = attempt
            time = crossed.get(k, clock)
            self._add(EventType.POSITION_CHANGE, time, k, self._places[k], passed, data=data)

    def _cause(self, k: int, passed: int) -> tuple[str, int | None]:
        """Why a car has just gained a place on another one."""
        for attempt in reversed(self.tactics.attempts):
            if attempt.attacker == k and attempt.target == passed:
                if attempt.outcome in (None, Outcome.SUCCESS):
                    return "overtake", attempt.id
                break
        if passed in self.retired:
            return "retirement", None
        own = self.tactics.memories[k]
        if own.attempt is not None:
            # A second car passed during the same attempt.
            return "same_attempt", own.attempt.id
        modes = {own.mode, self.tactics.memories[passed].mode}
        if Mode.LAUNCH in modes or (self.laps_done[k] == 0 and Mode.RETURN in modes):
            return "start", None
        if abs(self.cars[passed].aside) > STRAY_M:
            return "error", None
        if Mode.RETURN in modes:
            # One of them was waiting beside the axis for the room to come back.
            return "return", None
        return "other", None

    def _cross_line(self, k: int, time: float) -> None:
        """Record a completed lap. The first one is timed from the signal."""
        times, laps = self.crossings_s[k], self.laps_done[k]
        lap_time = time - (times[-2] if laps > 1 else 0.0)
        done = {"laps": laps, "lap_time_s": lap_time}
        self._add(EventType.LINE_CROSSING, time, k, 0.0, lap=laps, data=done)
        self._check_order(k)
        if self.best_lap is None or lap_time < self.best_lap[0]:
            self.best_lap = (lap_time, k, laps)
            self._add(EventType.BEST_LAP, time, k, 0.0, lap=laps, data={"lap_time_s": lap_time})
        if k in self.over_s:
            done = {"laps": laps, "total_time_s": time}
            self._add(EventType.FINISH, time, k, 0.0, lap=laps, data=done)

    def _check_order(self, k: int) -> None:
        """Stop everything if the order contradicts the laps completed: it would be a defect."""
        laps, rank = self.laps_done, self.order.position(k) - 1
        ahead, behind = self.order.order[:rank], self.order.order[rank + 1 :]
        running = [j for j in behind if j not in self.over_s and j not in self.retired]
        if any(laps[j] < laps[k] for j in ahead) or any(laps[j] > laps[k] for j in running):
            raise SolverError(
                f"classement incohérent : {self.entrants[k].id} après {laps[k]} tours, en position "
                f"{rank + 1}"
            )

    def _leave(self, k: int, clock: float) -> None:
        """Take a car off the track: it finished or retired."""
        car = self.cars[k]
        self.tactics.leave(k, clock, self._places[k], car.speed)
        for kind in SpanKind:
            self._mark(k, kind, False, clock)
        self._note(k)
        if len(self.over_s) + len(self.retired) == len(self.cars):
            self.history.append((clock, self.standings()))
            self._end(clock)

    def _end(self, clock: float) -> None:
        self._tell_outcomes()
        self.monitor.record(self._poses())
        self.monitor.finish()
        names = [entrant.id for entrant in self.entrants]
        for contact in self.monitor.contacts:
            self.events.append(
                RaceEvent(
                    EventType.CONTACT,
                    contact.started_s,
                    (names[contact.cars[0]], names[contact.cars[1]]),
                    place_m=contact.place_m,
                    data={"duration_s": contact.ended_s - contact.started_s}
                    | {"depth_m": contact.depth_m},
                )
            )
        self.events.append(RaceEvent(EventType.RACE_END, clock, ()))

    # Records --------------------------------------------------------------------------------------

    def _poses(self) -> dict[int, Pose]:
        return {
            k: (car.path_position_m, car.deviation, car.direction)
            for k, car in enumerate(self.cars)
            if car.status is CarStatus.RUNNING
        }

    def _add(
        self,
        kind: EventType,
        time: float,
        k: int,
        place: float,
        other: int | None = None,
        *,
        lap: int | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        cars = [self.entrants[k].id]
        if other is not None:
            cars.append(self.entrants[other].id)
        self.events.append(
            RaceEvent(
                kind,
                time,
                tuple(cars),
                lap=self.laps_done[k] + 1 if lap is None else lap,
                position=self.order.position(k),
                place_m=place % self._length,
                data=data or {},
            )
        )

    def _tell(self, attempt: Attempt, kind: EventType, time: float, place: float) -> None:
        data: dict[str, Any] = {
            "attempt": attempt.id,
            "kind": attempt.kind,
            "side": "left" if attempt.side > 0 else "right",
            "corner": attempt.corner,
            "braking_zone": attempt.braking_zone,
            "lapping": attempt.lapping,
        }
        if attempt.outcome is None:
            data |= {
                "gap_m": attempt.start_gap_m,
                "speed_difference_mps": attempt.attacker_speed_mps - attempt.target_speed_mps,
                "foreseen_lead_m": attempt.foreseen_lead_m,
            }
        else:
            data |= {"outcome": attempt.outcome.value, "reason": attempt.reason}
        self._add(kind, time, attempt.attacker, place, attempt.target, data=data)

    def _tell_outcomes(self) -> None:
        """Write the events of the attempts that have just ended."""
        for attempt in [item for item in self._pending if item.outcome is not None]:
            self._pending.remove(attempt)
            assert attempt.ended_s is not None  # noqa: S101 - set with the outcome
            kind = (
                EventType.OVERTAKE
                if attempt.outcome is Outcome.SUCCESS
                else EventType.OVERTAKE_FAILED
            )
            self._tell(attempt, kind, attempt.ended_s, attempt.end_m or 0.0)

    def _warn(self, k: int, ahead: int, clock: float) -> None:
        if clock >= self._calm_until[k]:
            gap = (self._places[ahead] - self._places[k]) % self._length
            self._add(EventType.SAFETY, clock, k, self._places[k], ahead, data={"gap_m": gap})
        self._calm_until[k] = clock + _CALM_S

    def _mark(self, k: int, kind: SpanKind, on: bool, clock: float) -> None:
        """Open or close a span."""
        spans = self._open[k]
        if on:
            if kind not in spans:
                spans[kind] = (clock, self._places[k])
        elif kind in spans:
            started, place = spans.pop(kind)
            self.spans[k].append(Span(kind, started, clock, place, self._places[k]))

    def _note(self, k: int) -> None:
        positions, states = self.marks[k]
        positions.append(self.order.position(k))
        states.append(_CODES[self._state(k)])

    def _state(self, k: int) -> str:
        """What the car is doing, in one word."""
        car = self.cars[k]
        if car.status is not CarStatus.RUNNING:
            return car.status.value
        if not self._moved[k]:
            return "grid"
        mode = self.tactics.memories[k].mode
        if mode is not Mode.RUN:
            return mode.value
        if car.held:
            return "held"
        return "behind" if self._behind[k] else "free"

    def progress_m(self, k: int) -> float:
        """Distance of a car along the axis since the start line, the last one if it stopped."""
        return self._places[k]

    def _laps_down(self, k: int, leader: int) -> int:
        """Laps that a car is behind the leader, as the final classification counts them.

        On the track, whole laps between the two cars. A car that has finished or retired will not
        go further: only the laps that it completed count. The distance would be wrong there, since
        the cars stop a few decimetres after the line, and not all at the same place.
        """
        if k in self.over_s or k in self.retired:
            return max(0, self.laps_done[leader] - self.laps_done[k])
        return max(0, int((self._places[leader] - self._places[k]) // self._length))

    def standings(self) -> tuple[Standing, ...]:
        """Provisional classification, now."""
        order, result = self.order.order, []
        lead = self._places[order[0]] if order else 0.0
        for rank, k in enumerate(order):
            ahead = order[rank - 1] if rank else None
            behind = order[rank + 1] if rank + 1 < len(order) else None
            status = RaceStatus.RUNNING
            if k in self.over_s:
                status = RaceStatus.FINISHED
            elif k in self.retired:
                status = RaceStatus.RETIRED
            result.append(
                Standing(
                    position=rank + 1,
                    car=self.entrants[k].id,
                    laps=self.laps_done[k],
                    progress_m=self._places[k],
                    status=status,
                    gap_leader_s=self.loops.gap(order[0], k) if rank else 0.0,
                    gap_ahead_s=None if ahead is None else self.loops.gap(ahead, k),
                    gap_behind_s=None if behind is None else self.loops.gap(k, behind),
                    laps_down=self._laps_down(k, order[0]),
                    behind_leader_m=max(0.0, lead - self._places[k]),
                )
            )
        return tuple(result)
