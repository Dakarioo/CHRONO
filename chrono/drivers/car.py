"""A car driven step by step: its state, the reactions of its driver, and the log of its laps.

:meth:`DrivenCar.step` moves one car by one time step. At every step the driver

* follows the target speed of his plan, known in advance, and corrects the speed error that he saw
  one reaction time ago;
* moves the brake and the throttle at a limited rate, and does not accelerate beyond the grip he
  believes in;
* steers along the intended line and corrects the lateral deviation seen one reaction time ago.

The car then does what its real limits allow. In a corner taken too fast, the tyres cannot provide
the lateral force of the line: the car runs wide. Once the driver notices, he gives up a part of the
lateral force to brake. The path driven off the line is longer or shorter, and its cost in time is
the consequence of all this.

The lateral motion is the one of a point: ``ẅ = a_lateral - v² κ``, ``w`` being the distance to the
intended line. The yaw of the car, its slip angles and the drag of sliding tyres are not modelled.

A car can drive one flying lap or go on for several. It then keeps its speed, its position and the
memory of its driver on the line; only the decisions of the driver are renewed, on the straight
before the first braking point (see :attr:`DrivingPlan.renewal_m`).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from chrono.core.errors import SolverError
from chrono.drivers.plan import DrivingPlan, LapIntention
from chrono.tracks.geometry import FloatArray

#: Demand of lateral grip above which the car slides. The lateral limit of the model 2.0, evaluated
#: while coasting, is itself up to 1.5 % too low in speed.
SLIDE_USAGE = 1.01
#: Unwanted deviation (m) from which a slide counts as an error.
SLIDE_DEVIATION_M = 0.5
#: Share of the lateral grip kept by a driver who brakes to stop a slide.
_RECOVERY_SHARE = 0.9
#: Share of the lateral grip, at most, for which a driver slows down to come back to the line.
_CORRECTION_SHARE = 0.3
#: Time (s) in which a car comes back to its line, before the effect of the reaction time.
_RETURN_TIME_S = 0.7
#: Distance (m) to the line beyond which the lap is given up. Neither the grip out of the track nor
#: a position given relative to the line would make sense there.
LOST_DISTANCE_M = 15.0
#: Speed below which the car is considered as stopped.
LOWEST_SPEED_MPS = 0.5
#: Lowest ratio between the radius of the path and the one of the line, inside a corner.
_LOWEST_STRETCH = 0.1


class EventKind(StrEnum):
    """What can go wrong in a corner."""

    LATE_BRAKING = "late_braking"
    #: The car moves away from the intended line, for lack of grip.
    SLIDE = "slide"
    OFF_TRACK = "off_track"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class Event:
    """One error of a driver."""

    kind: EventKind
    #: Rank, from 1, of the braking zone of the plan in which it happened.
    corner: int
    distance_m: float
    #: Delay of the braking (s), distance beyond the edge (m) or, for the slides and the laps given
    #: up, distance to the intended line (m).
    value: float


@dataclass(frozen=True, eq=False)
class Drive:
    """Raw result of one lap."""

    #: ``None`` if the car went too far from the line for the lap to go on.
    lap_time_s: float | None
    #: Completed sectors only.
    sector_times_s: tuple[float, ...]
    events: tuple[Event, ...]
    max_speed_mps: float
    rms_deviation_m: float
    #: One row per time step, if asked for: see ``RECORDED``.
    record: FloatArray | None
    #: Time since the start line at each distance timed, sectors included. Only those reached.
    split_times_s: Mapping[float, float] = field(default_factory=dict)
    #: Clock of the car when the lap began.
    started_s: float = 0.0


#: Columns of ``Drive.record``.
RECORDED = (
    "time_s",
    "distance_m",
    "speed_mps",
    "target_speed_mps",
    "deviation_m",
    "longitudinal_acceleration_mps2",
    "lateral_acceleration_mps2",
    "slide",
)


class CarStatus(StrEnum):
    """What a car is doing."""

    RUNNING = "running"
    #: Completed the laps it had to do.
    FINISHED = "finished"
    #: Went too far from its line.
    RETIRED = "retired"


class DecisionTable:
    """Decisions of a driver for one lap, as plain lists: they are read at every time step.

    The lists begin at the node ``origin``, where the driver takes his decisions, and end at the
    same place one lap later: their last value is not the first one.
    """

    __slots__ = (
        "believed",
        "count",
        "curvature",
        "deviation",
        "origin",
        "step",
        "stretch",
        "target",
        "zone",
    )

    def __init__(self, plan: DrivingPlan, intention: LapIntention) -> None:
        self.step = plan.mesh.step_m
        self.count = len(intention.target_u)
        self.origin = start = intention.origin
        self.target, self.curvature, self.deviation = (
            [*values[start:].tolist(), *values[:start].tolist(), last]
            for values, last in zip(
                (intention.target_u, intention.curvature_1pm, intention.deviation_m),
                intention.end,
                strict=True,
            )
        )
        self.zone = intention.zone.tolist()
        #: Limits of the car as the driver sees them in each zone, ``None`` where they are the real
        #: ones.
        self.believed = [
            None if (own := plan.believed_dynamics(grip)) is plan.dynamics else own
            for grip in intention.zone_grip.tolist()
        ]
        #: Length of the intended line for each metre of the reference line, ``None`` to deduce it
        #: from the deviation: enough for a driver who only wanders around the line.
        self.stretch: list[float] | None = None

    def speed_at(self, distance: float) -> float:
        """Target speed at any distance from the start line."""
        index, ratio = divmod(distance / self.step, 1.0)
        i = (int(index) - self.origin) % self.count
        return math.sqrt(self.target[i] + ratio * (self.target[i + 1] - self.target[i]))


class Reactions:
    """What a driver sees, one reaction time late, and the strength of his corrections."""

    __slots__ = ("gain", "largest_change", "pulse", "seen")

    def __init__(self, plan: DrivingPlan, time_step_s: float) -> None:
        driver = plan.driver
        delay = round(driver.reaction_time_s / time_step_s)
        # Gains with a good stability margin whatever the delay: critical damping of the speed.
        self.gain = 1.0 / (
            time_step_s + math.e * (driver.reaction_time_s + 0.5 * driver.command_time_s)
        )
        self.pulse = 1.0 / (_RETURN_TIME_S + 2.0 * driver.reaction_time_s)
        self.seen: deque[tuple[float, float, float, bool]] = deque([(0.0, 0.0, 0.0, False)] * delay)
        #: Largest change of the command (m/s²) in one time step.
        self.largest_change = plan.command_rate * time_step_s

    def look(
        self, missing: float, aside: float, drift: float, lacking: bool
    ) -> tuple[float, float, float, bool]:
        """Remember the present situation and return the one that the driver reacts to."""
        self.seen.append((missing, aside, drift, lacking))
        return self.seen.popleft()


class LapLog:
    """Times, errors and extremes of the lap in progress."""

    __slots__ = (
        "crossings",
        "ends",
        "rows",
        "slide_corner",
        "squares",
        "started",
        "steps",
        "top",
        "worst",
    )

    def __init__(self, ends: Sequence[float], record: bool) -> None:
        #: Distances of the start line and of the splits.
        self.ends = ends
        self.crossings: list[float] = []
        self.worst: dict[tuple[EventKind, int], tuple[float, float]] = {}
        self.top = self.squares = 0.0
        self.steps = 0
        #: Corner where the current slide began, 0 without slide.
        self.slide_corner = 0
        self.rows: list[tuple[float, ...]] | None = [] if record else None

    def keep(self, kind: EventKind, corner: int, distance: float, value: float) -> None:
        """Remember where an event starts and its largest value in the corner."""
        start, largest = self.worst.get((kind, corner), (distance, value))
        self.worst[(kind, corner)] = (start, max(largest, value))

    def observe(
        self,
        distance: float,
        speed: float,
        deviation: float,
        aside: float,
        corner: int,
        limits: tuple[float, float] | None,
    ) -> None:
        """Update the extremes and look for errors at one time step."""
        self.steps += 1
        self.top = max(self.top, speed)
        self.squares += deviation * deviation
        if abs(aside) <= SLIDE_DEVIATION_M:
            self.slide_corner = 0
        else:
            self.slide_corner = self.slide_corner or corner
            self.keep(EventKind.SLIDE, self.slide_corner, distance, abs(aside))
        if limits is not None and not limits[0] <= deviation <= limits[1]:
            beyond = max(limits[0] - deviation, deviation - limits[1])
            self.keep(EventKind.OFF_TRACK, corner, distance, beyond)

    def cross(self, clock: float, dt: float, distance: float, travelled: float) -> bool:
        """Time the splits passed during a step. Return whether the lap is complete."""
        crossings, ends = self.crossings, self.ends
        while len(crossings) < len(ends) and distance + travelled >= ends[len(crossings)]:
            crossings.append(clock + dt * (ends[len(crossings)] - distance) / travelled)
        return len(crossings) == len(ends)

    def close(
        self,
        clock: float,
        sectors: Sequence[float],
        mistakes: Sequence[tuple[int, float, float]],
    ) -> Drive:
        """Result of the lap. ``mistakes``: corner, distance and delay of those drawn."""
        crossings, ends = self.crossings, self.ends
        for corner, start, late in mistakes:
            self.worst[(EventKind.LATE_BRAKING, corner)] = (start, late)
        events = [Event(kind, corner, *found) for (kind, corner), found in self.worst.items()]
        started = crossings[0] if crossings else clock
        reached = dict(zip(ends, crossings, strict=False))
        lines = [reached[end] for end in (0.0, *sectors) if end in reached]
        data = None
        if self.rows is not None:
            data = np.array(self.rows)
            data[:, 0] -= started
        return Drive(
            lap_time_s=crossings[-1] - crossings[0] if len(crossings) == len(ends) else None,
            sector_times_s=tuple(np.diff(lines).tolist()),
            events=tuple(sorted(events, key=lambda event: (event.distance_m, event.kind))),
            max_speed_mps=self.top,
            rms_deviation_m=math.sqrt(self.squares / max(1, self.steps)),
            record=data,
            split_times_s={end: time - started for end, time in reached.items()},
            started_s=started,
        )


class DrivenCar:
    """One car, its driver and their state. ``step`` moves them by one time step.

    The driving starts at the last corner before the line: the speed on the line results from the
    driving too. ``clock`` counts the time since that start.
    """

    def __init__(
        self,
        plan: DrivingPlan,
        intention: LapIntention,
        *,
        time_step_s: float,
        sectors: Sequence[float],
        splits: Sequence[float] = (),
        record: bool = False,
        laps: int = 1,
        renew: Callable[[int, LapIntention], LapIntention] | None = None,
    ) -> None:
        """``sectors`` and ``splits`` hold distances along the line; the last sector ends the lap.

        ``renew`` gives the decisions of a lap from its rank and from the previous ones. It is
        needed beyond one lap.
        """
        if laps > 1 and renew is None:
            raise ValueError("several laps need new decisions")
        self.plan = plan
        self.intention = intention
        self.time_step_s = time_step_s
        self.laps = laps
        self.status = CarStatus.RUNNING
        #: Rank of the lap in progress, from 1. The run-up to the line belongs to the first one.
        self.lap = 1
        #: Results of the laps that ended, completed or not.
        self.drives: list[Drive] = []

        self._renew = renew
        self._sectors = tuple(sectors)
        self._ends = [0.0, *sorted({*sectors, *splits})]
        self._record = record
        self._dynamics = plan.dynamics
        self._length = plan.mesh.step_m * len(plan.mesh.distance_m)
        self._corner_index = plan.corner_index.tolist()
        self._limits = (
            None
            if plan.limits is None
            else list(zip(*(side.tolist() for side in plan.limits), strict=True))
        )
        self._reactions = Reactions(plan, time_step_s)
        self._table = self._read(intention)
        self._log = LapLog(self._ends, record)
        #: Decisions of the lap in progress, for the errors drawn at random.
        self._lap_intention = intention
        #: Lap whose decisions come next, and distance in that lap where they start to apply.
        self._renewed = 1

        last_apex = max((corner.apex for corner in plan.corners), default=0)
        count = self._table.count
        # State of the car.
        self.clock = 0.0
        #: Distance from the start line along the reference line, negative during the run-up.
        self.distance = (last_apex - count) * plan.mesh.step_m if last_apex else 0.0
        self.speed = self._table.speed_at(self.distance)
        #: Unwanted lateral deviation (m) and direction relative to the line (rad).
        self.aside = self.angle = 0.0
        #: Force of the tyres divided by the mass (m/s²), ``None`` before the first step.
        self.command: float | None = None
        #: Whether the tyres cannot give the lateral force that the driver wants.
        self.lacking = False
        self.acceleration = 0.0
        #: Distance really driven (m) since the start, wandering around the line included.
        self.driven_m = 0.0

    @property
    def path_position_m(self) -> float:
        """Distance along the reference line since the start line of the first lap."""
        # The distance is not brought back at the end of the last lap.
        return (self.lap - 1) * self._length + self.distance

    @property
    def on_track(self) -> bool:
        """Whether the lap in progress still counts: the car has not left the track in it."""
        return all(kind is not EventKind.OFF_TRACK for kind, _ in self._log.worst)

    @property
    def completed_laps(self) -> int:
        return sum(drive.lap_time_s is not None for drive in self.drives)

    @property
    def deviation(self) -> float:
        """Distance (m) to the reference line, wanted or not."""
        table = self._table
        index, ratio = divmod(self.distance / table.step, 1.0)
        return self._planned((int(index) - table.origin) % table.count, ratio) + self.aside

    @property
    def direction(self) -> float:
        """Direction of the car (rad) relative to the reference line, positive to the left."""
        table = self._table
        i = (int(self.distance // table.step) - table.origin) % table.count
        slope = (table.deviation[i + 1] - table.deviation[i]) / table.step
        return math.atan(slope) + self.angle

    def _read(self, intention: LapIntention) -> DecisionTable:
        """Put the decisions of a lap in the form used at every step."""
        return DecisionTable(self.plan, intention)

    def _planned(self, i: int, ratio: float) -> float:
        intended = self._table.deviation
        return intended[i] + ratio * (intended[i + 1] - intended[i])

    def step(self) -> None:
        """Move the car by one time step. Does nothing once the car has finished or retired."""
        if self.status is not CarStatus.RUNNING:
            return
        table, dt = self._table, self.time_step_s
        distance, speed, aside, angle = self.distance, self.speed, self.aside, self.angle
        index, ratio = divmod(distance / table.step, 1.0)
        i = int(index) % table.count
        j = (i - table.origin) % table.count
        # The formulas divide by the speed. A driven lap never goes as slow as this bound.
        moving = max(speed, LOWEST_SPEED_MPS)
        u = moving * moving
        kappa = table.curvature[j] + ratio * (table.curvature[j + 1] - table.curvature[j])
        planned = self._planned(j, ratio)
        # Motion relative to the intended line. Beside it, the radius of the corner is different.
        stretch = max(_LOWEST_STRETCH, 1.0 - kappa * aside)
        progress = moving * math.cos(angle) / stretch
        needed = kappa * moving * progress
        aimed = table.speed_at(distance)
        lateral, wanted = self._decide(i, u, aimed, needed, speed * math.sin(angle))
        acceleration = self._press(u, lateral / u, wanted)

        corner = self._corner_index[i] + 1
        if distance >= 0.0:
            limits = None if self._limits is None else self._limits[i]
            self._log.observe(distance, speed, planned + aside, aside, corner, limits)
        if self._log.rows is not None:
            self._log.rows.append(
                (
                    self.clock,
                    distance,
                    speed,
                    aimed,
                    planned + aside,
                    acceleration,
                    lateral,
                    float(self.lacking),
                )
            )

        if table.stretch is None:
            share = progress / moving / (1.0 - kappa * planned)
        else:
            lengths = table.stretch
            share = progress / moving / (lengths[j] + ratio * (lengths[j + 1] - lengths[j]))
        driven = speed * dt + 0.5 * acceleration * dt * dt
        reached = speed + acceleration * dt
        if reached < 0.0:  # The brakes stop the car, they do not push it backwards.
            driven, reached = 0.5 * speed * speed / -acceleration, 0.0
        travelled = driven * share
        self.angle = angle + (lateral - needed) / moving * dt
        self.aside = aside + speed * math.sin(self.angle) * dt
        complete = self._log.cross(self.clock, dt, distance, travelled)
        self.distance = distance + travelled
        self.speed = reached
        self.driven_m += driven
        self.clock += dt
        self.acceleration = acceleration
        if complete:
            self._finish_lap()
        elif abs(self.aside) > LOST_DISTANCE_M:
            self._log.worst[(EventKind.RETIRED, corner)] = (
                max(0.0, self.distance),
                abs(self.aside),
            )
            self.status = CarStatus.RETIRED
            self._close_lap()
        elif reached < LOWEST_SPEED_MPS:
            self._crawl()
        if self.laps > 1 and self.status is CarStatus.RUNNING:
            self._renew_decisions()

    def _crawl(self) -> None:
        """What to do of a car that hardly moves: nothing should stop the one that drives alone."""
        raise SolverError(f"le pilote {self.plan.driver.id} s'arrête à {self.distance:.0f} m")

    def _decide(
        self, i: int, u: float, aimed: float, needed: float, drift: float
    ) -> tuple[float, float]:
        """Lateral and longitudinal accelerations that the driver asks for."""
        table, dynamics, reactions = self._table, self._dynamics, self._reactions
        available = u / dynamics.lateral_usage(u, 1.0)
        missing, seen_aside, seen_drift, noticed = reactions.look(
            aimed - self.speed, self.aside, drift, self.lacking
        )
        correction = -reactions.pulse * (reactions.pulse * seen_aside + 2.0 * seen_drift)
        reserve = _CORRECTION_SHARE * available
        lateral = needed + correction
        self.lacking = (
            abs(needed + min(reserve, max(-reserve, correction))) > SLIDE_USAGE * available
        )
        # Braking goes on until the grip is enough to follow the line and also to come back to it.
        recovering = self.lacking and noticed
        limit = _RECOVERY_SHARE * available if recovering else available
        lateral = min(limit, max(-limit, lateral))
        followed = lateral / u
        if recovering:
            return lateral, -dynamics.max_deceleration(u, followed)
        wanted = self._wish(aimed, missing)
        own = table.believed[table.zone[i]]
        if own is not None and wanted > 0.0 and own.drive_excess(u, followed, wanted) > 0.0:
            wanted = own.max_acceleration(u, followed)
        return lateral, wanted

    def _wish(self, aimed: float, missing: float) -> float:
        """Acceleration that follows the target speed, ``aimed`` here, and corrects its error."""
        ahead = self._table.speed_at(self.distance + self.speed * self.time_step_s)
        return (ahead - aimed) / self.time_step_s + self._reactions.gain * missing

    def _press(self, u: float, followed: float, wanted: float) -> float:
        """Acceleration obtained, given the speed of the pedals and the limits of the car."""
        dynamics = self._dynamics
        rolling = dynamics.resistance(u) / dynamics.mass_kg
        if self.command is not None:
            # The command is the force of the tyres divided by the mass.
            change = self._reactions.largest_change
            request = min(self.command + change, max(self.command - change, wanted + rolling))
            wanted = request - rolling
        acceleration = dynamics.clip_acceleration(u, followed, wanted)
        self.command = acceleration + rolling
        return acceleration

    # From lap to lap ----------------------------------------------------------------------------

    def _renew_decisions(self) -> None:
        """Take new decisions on the straight that leads to the first corner of the next lap.

        The driver does it in his last lap too: it ends as it would in a longer run.
        """
        coming = self._renewed + 1
        start = self.plan.renewal_m + (coming - self.lap) * self._length
        if coming > self.laps + 1 or self.distance < start:
            return
        assert self._renew is not None  # noqa: S101 - checked by the constructor
        self.intention = self._renew(coming, self.intention)
        self._table = self._read(self.intention)
        self._renewed = coming
        if coming == self.lap:
            self._lap_intention = self.intention

    def _finish_lap(self) -> None:
        """Close the lap on the line and start the next one, if there is one."""
        end, log = self._log.crossings[-1], self._log
        self._close_lap()
        if self.lap >= self.laps:
            self.status = CarStatus.FINISHED
            return
        self.lap += 1
        self.distance -= self._length
        self._log = LapLog(self._ends, self._record)
        self._log.crossings.append(end)
        self._log.slide_corner = log.slide_corner
        self._lap_intention = self.intention
        if self._log.rows is not None and log.rows is not None:
            # The telemetry of the next lap starts from the last step before the line.
            time, distance, *others = log.rows[-2]
            self._log.rows.append((time, distance - self._length, *others))

    def _close_lap(self) -> None:
        intention, plan, log = self._lap_intention, self.plan, self._log
        mistakes = [
            (k + 1, plan.corners[k].braking * plan.mesh.step_m, late)
            for k, late in enumerate(intention.mistake_s.tolist())
            if late > 0.0 and plan.corners
        ]
        if log.rows is not None:
            # A last row, on the state reached at the end of the step.
            aimed = self._table.speed_at(self.distance)
            log.rows.append((self.clock, self.distance, self.speed, aimed, *log.rows[-1][4:]))
        self.drives.append(log.close(self.clock, self._sectors, mistakes))
