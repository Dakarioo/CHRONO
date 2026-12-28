"""A car in a race: the driven car of :mod:`chrono.drivers`, which can also start and change line.

Alone on its own line, the car drives exactly the laps of :class:`~chrono.drivers.car.DrivenCar`,
bit for bit. What a race adds:

* a **standing start**: the car waits on its slot, then accelerates as much as its engine, its tyres
  and its driver allow. The speeds of a flying lap play no part in it;
* **lines** other than its own. Beside another car, a driver aims at a little less grip than usual
  and draws no error: see :class:`RacePace`;
* a **limit** on the acceleration, set by the traffic;
* a **wake**, which reduces the drag of the car in the equations of motion.

A target speed computed for a lone car is of no use to one that comes slower, after a start or some
traffic, or faster, thanks to a wake. The car then aims at a ceiling: the highest speed from which
its driver can still take the corners that follow. It goes back to its usual target once it has
caught up with it.
"""

from __future__ import annotations

import copy
import math
from typing import Any, NamedTuple

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from chrono.drivers.car import CarStatus, DecisionTable, DrivenCar
from chrono.drivers.plan import DrivingPlan, LapIntention
from chrono.physics.dynamics import VehicleDynamics
from chrono.racing.lines import RaceLines, Shape, blend
from chrono.simulation.speed_profile import braking_profile
from chrono.tracks.geometry import FloatArray

#: The line that the driver draws around the axis, by opposition to those of :class:`RaceLines`.
OWN = -1
#: Share of his usual grip that a driver aims at beside another car or while changing line.
CAREFUL_SHARE = 0.98
#: Share of the braking capacity on which a driver counts to slow down before his usual point.
_EARLY_BRAKING_SHARE = 0.9
#: Distance (m) over which the others foresee the lowest speed of a car, and share of its usual
#: speed that they count on.
_LOOK_AHEAD_M = 150.0
_SLOWEST_SHARE = 0.9
#: Shortest anticipation (s) of a driver who does not follow his usual target. He looks ahead by
#: the time that his pedals take to move over their whole range.
_SHORTEST_VIEW_S = 0.03
#: Difference (m/s²) with the limit of the traffic under which a car is held back by it.
_HELD_MPS2 = 0.3
#: Speed (m/s) under which the difference with the usual target is forgotten.
_CAUGHT_UP_MPS = 0.05


class RacePace:
    """What a driver can do with his car on the lines of a race. Shared by identical entries."""

    def __init__(self, plan: DrivingPlan, lines: RaceLines) -> None:
        self.plan, self.lines = plan, lines
        geometry, real = lines.geometry, plan.dynamics
        grip = plan.vehicle.tires.friction_coefficient * plan.driver.grip_usage * CAREFUL_SHARE
        car = plan.vehicle.with_overrides({"tires.friction_coefficient": grip})
        #: Limits of the car as seen by a careful driver.
        self.careful: VehicleDynamics = type(real)(car, real.environment)
        #: Speed that nothing but the engine speed limits: a wake raises the top speed.
        self.highest_mps = real.powertrain.maximum_speed_mps
        #: Deceleration ``braking[0] + braking[1] u`` on a straight, for a careful driver.
        low, high = 225.0, 0.8 * self.highest_mps**2
        first, last = (self.careful.max_deceleration(u, 0.0) for u in (low, high))
        slope = max(1e-4, (last - first) / (high - low))
        self.braking = (first - slope * low, slope)
        #: Largest acceleration on a straight at 0, 1, 2... m/s.
        self.acceleration = [
            self.careful.max_acceleration(max(0.25, float(v * v)), 0.0)
            for v in range(math.ceil(self.highest_mps) + 2)
        ]
        self.bends = [geometry.bend(shape) for shape in lines.shapes]
        self.ceilings: list[FloatArray] = [
            braking_profile(
                self.careful,
                curvature,
                geometry.step_m * length,
                ceiling_mps=self.highest_mps,
            )
            ** 2
            for length, curvature in self.bends
        ]
        #: Squared ceiling and length per metre of axis of each line, as lists: they are read one
        #: value at a time by a driver who looks ahead.
        self.quick = [
            (ceiling.tolist(), length.tolist())
            for ceiling, (length, _) in zip(self.ceilings, self.bends, strict=True)
        ]
        ahead = round(_LOOK_AHEAD_M / geometry.step_m) + 1
        ceiling = self.ceilings[lines.AXIS]
        windows = sliding_window_view(np.concatenate([ceiling, ceiling[: ahead - 1]]), ahead)
        self._lowest = (_SLOWEST_SHARE * np.sqrt(windows.min(axis=1))).tolist()

    def braking_at(self, speed: float) -> float:
        """Deceleration (m/s²) that a careful driver gets on a straight."""
        return self.braking[0] + self.braking[1] * speed * speed

    def lowest_at(self, distance: float) -> float:
        """Lowest speed (m/s) that the car may need to reach over the metres that follow."""
        low: float = self._lowest[int(distance // self.plan.mesh.step_m) % len(self._lowest)]
        return low

    def own_ceiling(self, intention: LapIntention) -> FloatArray:
        """Squared ceiling of the speeds on the own line of the driver.

        In a braking zone it is his target, with what he drew there. Elsewhere, only the lateral
        grip and the next braking zone limit it: the engine does not.
        """
        plan, target = self.plan, intention.target_u
        caps = plan.cornering_speeds(intention)
        # Without a corner, the speeds of a lone car stop at its own top speed.
        free = caps >= 0.999 * plan.dynamics.top_speed_mps**2
        result = np.where(free, self.highest_mps**2, caps)
        count, step = len(target), plan.mesh.step_m
        base, slope = (_EARLY_BRAKING_SHARE * value for value in self.braking)
        early = 0.5 * plan.driver.command_time_s / step
        for k, corner in enumerate(plan.corners):
            before = plan.corners[k - 1].apex
            moved = min(0.0, float(intention.moved[k]))
            lead = math.ceil(early * math.sqrt(target[corner.braking]) - moved)
            room = (corner.braking - before) % count or count
            lead = min(lead, room - 1)
            start = corner.braking - lead
            zone = np.arange(start, start + (corner.apex - start) % count + 1) % count
            result[zone] = target[zone]
            # Before that zone, ``u`` follows du/ds = 2 (base + slope u), backwards.
            along = np.arange(room - lead + 1)
            nodes = (before + along) % count
            growth = 2.0 * slope * step * along
            reach = np.log(result[nodes] + base / slope) + growth
            reach = np.minimum.accumulate(reach[::-1])[::-1]
            result[nodes[1:-1]] = (np.exp(reach - growth) - base / slope)[1:-1]
        return np.maximum(result, target)


class RaceTable(DecisionTable):
    """Decisions along one line, with the ceiling of the speeds and the shape of the line."""

    __slots__ = ("ceiling",)

    ceiling: list[float]

    def ceiling_at(self, distance: float) -> float:
        """Highest speed at any distance from the start line."""
        index, ratio = divmod(distance / self.step, 1.0)
        i = (int(index) - self.origin) % self.count
        values = self.ceiling
        return math.sqrt(values[i] + ratio * (values[i + 1] - values[i]))

    def offset_at(self, distance: float) -> float:
        """Distance to the axis at any distance from the start line."""
        index, ratio = divmod(distance / self.step, 1.0)
        i = (int(index) - self.origin) % self.count
        values = self.deviation
        return values[i] + ratio * (values[i + 1] - values[i])

    def shape(self, first: int, count: int) -> Shape:
        """Line at ``count`` nodes from the node ``first``, counted over the laps."""
        raise NotImplementedError

    def _from_origin(self, values: FloatArray) -> list[float]:
        start = self.origin
        return [*values[start:].tolist(), *values[: start + 1].tolist()]


class _OwnTable(RaceTable):
    """Line and speeds that the driver drew for one lap."""

    __slots__ = ("_intention", "_pace", "_start", "_stretches")

    def __init__(
        self, pace: RacePace, intention: LapIntention, lap: int, views: dict[int, VehicleDynamics]
    ) -> None:
        super().__init__(pace.plan, intention)
        self.believed = [None if own is None else views[id(own)] for own in self.believed]
        self.ceiling = self._from_origin(pace.own_ceiling(intention))
        self._pace, self._intention = pace, intention
        #: Node, counted over the laps, from which these decisions apply.
        origin = intention.origin
        behind = origin - self.count if pace.plan.renewal_m < 0 else origin
        self._start = (lap - 1) * self.count + behind
        self._stretches: list[float] | None = None

    def shape(self, first: int, count: int) -> Shape:
        plan, intention = self._pace.plan, self._intention
        nodes = np.arange(first, first + count)
        inside = (nodes >= self._start) & (nodes < self._start + self.count)
        nodes %= self.count
        # Once these decisions are over, the line goes on as drawn: the next one starts from it.
        parts = (
            np.where(inside, now[nodes], later[nodes])
            for now, later in zip(
                plan.along(intention.lateral), plan.along(intention.drawn), strict=True
            )
        )
        return Shape(*parts)

    def stretches(self) -> list[float]:
        """Length of the line for each metre of axis."""
        if self._stretches is None:
            shape = Shape(*self._pace.plan.along(self._intention.lateral))
            length, _ = self._pace.lines.geometry.bend(shape)
            self._stretches = self._from_origin(length)
        return self._stretches


class _LineTable(RaceTable):
    """One of the lines of the race, driven with care."""

    __slots__ = ("_shape",)

    def __init__(self, pace: RacePace, line: int, careful: VehicleDynamics) -> None:
        length, curvature = pace.bends[line]
        self.step, self.count, self.origin = pace.plan.mesh.step_m, len(length), 0
        self._shape = pace.lines.shapes[line]
        self.ceiling = self.target = self._from_origin(pace.ceilings[line])
        self.curvature = self._from_origin(curvature)
        self.deviation = self._from_origin(self._shape.offset_m)
        self.stretch = self._from_origin(length)
        self.zone = [0] * self.count
        self.believed = [careful]

    def shape(self, first: int, count: int) -> Shape:
        nodes = np.arange(first, first + count) % self.count
        return Shape(*(values[nodes] for values in self._shape))


class _WayTable(RaceTable):
    """The way from one line to another, then the new line."""

    __slots__ = ("_base", "_first", "_shape")

    def __init__(
        self,
        base: RaceTable,
        first: int,
        shape: Shape,
        bends: tuple[FloatArray, FloatArray],
        ceiling_u: FloatArray,
        careful: VehicleDynamics,
    ) -> None:
        self.step, self.count, self.origin = base.step, base.count, base.origin
        self._base, self._first, self._shape = base, first, shape
        length, curvature = bends
        stretches = base.stretches() if isinstance(base, _OwnTable) else base.stretch
        assert stretches is not None  # noqa: S101 - only the own lines leave it out
        self.ceiling = self._patched(base.ceiling, ceiling_u)
        self.target = self._patched(base.target, ceiling_u)
        self.curvature = self._patched(base.curvature, curvature)
        self.deviation = self._patched(base.deviation, shape.offset_m)
        self.stretch = self._patched(stretches, length)
        self.believed = [*base.believed, careful]
        self.zone = list(base.zone)
        for node in range(first, first + len(length)):
            self.zone[node % self.count] = len(base.believed)

    def _patched(self, values: list[float], part: FloatArray) -> list[float]:
        """Copy of a list with the nodes of the way replaced."""
        result, new = list(values), part.tolist()
        start = (self._first - self.origin) % self.count
        room = self.count - start
        result[start : start + len(new)] = new[: room + 1]
        if len(new) > room:
            result[: len(new) - room] = new[room:]
        return result

    def shape(self, first: int, count: int) -> Shape:
        result = Shape(*(values.copy() for values in self._base.shape(first, count)))
        shift = self._first - first
        low, high = max(0, shift), min(count, shift + len(self._shape.offset_m))
        if low < high:
            for values, part in zip(result, self._shape, strict=True):
                values[low:high] = part[low - shift : high - shift]
        return result


class LineChange(NamedTuple):
    """A way from the present line to another one: where it goes, not yet at which speed."""

    line: int
    #: Table of the line that the car leaves, place where its move starts and its length.
    way: tuple[RaceTable, float, float]
    base: RaceTable
    #: First node of the way, counted over the laps, and its distances to the axis.
    first: int
    shape: Shape
    offsets_m: list[float]

    def offset_at(self, distance: float) -> float:
        """Distance to the axis at any distance from the start line."""
        index, ratio = divmod(distance / self.base.step, 1.0)
        i, values = int(index) - self.first, self.offsets_m
        if not 0 <= i < len(values) - 1:
            return self.base.offset_at(distance)
        return values[i] + ratio * (values[i + 1] - values[i])


class RacingCar(DrivenCar):
    """One car of a race."""

    _table: RaceTable

    def __init__(
        self,
        plan: DrivingPlan,
        intention: LapIntention,
        *,
        pace: RacePace,
        slot: tuple[int, float] | None = None,
        reaction_s: float = 0.0,
        **options: Any,
    ) -> None:
        """``slot`` holds the line and the distance (negative) where the car waits for the start.

        Without it, the car comes at full speed, like a lone one. ``reaction_s`` is the time that
        the driver takes to react to the start.
        """
        self.pace = pace
        # The wake changes the drag of this car only: it needs its own copy of the equations.
        views = {id(own): copy.copy(own) for own in (*plan.believed, plan.dynamics, pace.careful)}
        self._views, self._careful = views, views[id(pace.careful)]
        self._drags = [(own, own.drag_factor) for own in views.values()]
        self._tables: dict[int, RaceTable] = {}
        #: Line on which the car is or to which it goes.
        self.line = OWN
        #: Table of the line that the car leaves, and place where its move starts and its length.
        self._way: tuple[RaceTable, float, float] | None = None
        super().__init__(plan, intention, **options)
        self._dynamics = views[id(plan.dynamics)]
        #: Whether the car follows the target of a lone car.
        self.free = True
        self._calm = 0
        #: Largest acceleration (m/s²) that the traffic leaves, and whether it held the car back
        #: during the last step.
        self.limit_mps2 = math.inf
        self.held = self._capped = False
        #: Share of its drag that the car keeps in the wake of another one.
        self.drag_share = 1.0
        self.reaction_s = reaction_s
        view = max(_SHORTEST_VIEW_S, plan.driver.command_time_s)
        self._views_s = (view / 3.0, 2.0 * view / 3.0, view)
        if slot is not None:
            self.line, self.distance = slot
            self.speed, self.command, self.free = 0.0, 0.0, False
            self._table = self._base_table()

    # State ----------------------------------------------------------------------------------------

    @property
    def moving_aside(self) -> bool:
        """Whether the car is on its way from one line to another."""
        return self._way is not None

    @property
    def table(self) -> RaceTable:
        """Line and speeds ahead. The object never changes: a new decision makes a new one."""
        return self._table

    def set_drag_share(self, share: float) -> None:
        """Reduce the drag of the car, for its driver as well as in the equations of motion."""
        if share != self.drag_share:
            self.drag_share = share
            for own, drag in self._drags:
                own.drag_factor = drag * share

    def finish(self) -> None:
        """Stop the car on the line that it has just crossed, before all its laps are done."""
        self.status = CarStatus.FINISHED

    def withdraw(self) -> None:
        """Give up. The lap in progress is closed without a time."""
        self.status = CarStatus.RETIRED
        self._close_lap()

    # Lines ----------------------------------------------------------------------------------------

    def _read(self, intention: LapIntention) -> RaceTable:
        lap = self._renewed + 1 if self._tables else 1
        self._tables[OWN] = _OwnTable(self.pace, intention, lap, self._views)
        if self._way is None:
            return self._base_table()
        table = self._drive(self._sketch(self.line, self._way), forced=True)
        assert table is not None  # noqa: S101 - forced
        return table

    def _base_table(self, line: int | None = None) -> RaceTable:
        """Table of a line, the one of the car unless another one is asked for."""
        line = self.line if line is None else line
        if line not in self._tables:
            self._tables[line] = _LineTable(self.pace, line, self._careful)
        return self._tables[line]

    def sketch_line(self, line: int, length_m: float) -> LineChange:
        """Way to another line over a distance. Nothing changes until it is taken."""
        return self._sketch(line, (self._table, self.path_position_m, length_m))

    def take(self, change: LineChange) -> bool:
        """Follow a way, unless the car is too fast for it: nothing changes then."""
        table = self._drive(change, forced=False)
        if table is None:
            return False
        self.line, self._way, self._table = change.line, change.way, table
        return True

    def _sketch(self, line: int, way: tuple[RaceTable, float, float]) -> LineChange:
        source, start, length = way
        base, step = self._base_table(line), self.plan.mesh.step_m
        first = math.floor(self.path_position_m / step)
        count = math.ceil((start + length) / step) + 2 - first
        shape = blend(
            source.shape(first, count),
            base.shape(first, count),
            np.arange(first, first + count) * step - start,
            length,
        )
        return LineChange(line, way, base, first, shape, shape.offset_m.tolist())

    def _drive(self, change: LineChange, *, forced: bool) -> RaceTable | None:
        """Speeds along a way, ``None`` if the car is too fast for it."""
        base, first, shape = change.base, change.first, change.shape
        geometry, step = self.pace.lines.geometry, self.plan.mesh.step_m
        nodes = np.arange(first, first + len(shape.offset_m), dtype=np.intp)
        bends = geometry.bend(shape, nodes % geometry.count)
        speeds = braking_profile(
            self._careful,
            bends[1],
            step * bends[0][:-1],
            ceiling_mps=self.pace.highest_mps,
            final_speed_mps=base.ceiling_at(float(nodes[-1]) * step),
        )
        if not forced:
            ratio = self.path_position_m / step - first
            if self.speed > (1.0 - ratio) * speeds[0] + ratio * speeds[1]:
                return None
        return _WayTable(base, first, shape, bends, speeds**2, self._careful)

    # Driving --------------------------------------------------------------------------------------

    def step(self) -> None:
        """Move the car by one time step. It stands still until its driver reacts to the start."""
        if self.status is not CarStatus.RUNNING:
            return
        if self.clock < self.reaction_s - 1e-9:
            self.clock += self.time_step_s
            return
        self._choose_aim()
        self._capped = False
        super().step()
        # The engine may leave less than the traffic: the car ahead is not what holds the car back.
        self.held = self._capped and self.acceleration > self.limit_mps2 - _HELD_MPS2
        if self._way is not None and self.path_position_m >= self._way[1] + self._way[2]:
            self._way = None
            if self.status is CarStatus.RUNNING:
                self._table = self._base_table()

    def _choose_aim(self) -> None:
        """Follow the target of a lone car, unless the car is too far from it or in a wake."""
        usual = self.line == OWN and self._way is None and self.drag_share == 1.0
        if self.free:
            self.free = usual and not self.held
            self._calm = 0
            return
        gap = self.speed - self._table.speed_at(self.distance)
        self._calm = self._calm + 1 if usual and not self.held and abs(gap) < _CAUGHT_UP_MPS else 0
        # What the driver sees comes one reaction time late: it must have settled too.
        self.free = self._calm > len(self._reactions.seen)

    def _wish(self, aimed: float, missing: float) -> float:
        wanted = super()._wish(aimed, missing) if self.free else self._push()
        if self.limit_mps2 < wanted:
            self._capped = True
            return self.limit_mps2
        return wanted

    def _push(self) -> float:
        """Go as fast as the ceiling allows, seen a little ahead: the pedals take time to move."""
        table, speed, distance, dt = self._table, self.speed, self.distance, self.time_step_s
        pace = speed
        if table.stretch is not None:
            node = (int(distance // table.step) - table.origin) % table.count
            pace = speed / table.stretch[node]
        here, wanted = table.ceiling_at(distance), math.inf
        if speed > here:
            wanted = (table.ceiling_at(distance + pace * dt) - here) / dt
            wanted += self._reactions.gain * (here - speed)
        for view in self._views_s:
            wanted = min(wanted, (table.ceiling_at(distance + pace * view) - speed) / view)
        return wanted

    def _crawl(self) -> None:
        """A car of a race may stop, on the grid or behind another one."""
