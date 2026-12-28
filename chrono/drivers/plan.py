"""What a driver intends to do: target speeds, braking points and line.

The target speeds come from the solver of the engine, for a car that would only have the grip that
the driver believes in. The perfect driver therefore aims exactly at the profile of the engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from chrono.core.errors import ConfigurationError
from chrono.drivers.model import MAXIMUM_BELIEVED_GRIP, Driver
from chrono.drivers.pace import LARGEST_DRIFT
from chrono.physics.dynamics import VehicleDynamics
from chrono.physics.environment import Environment
from chrono.physics.selection import create_dynamics
from chrono.simulation.settings import SimulationSettings
from chrono.simulation.speed_profile import solve_closed_profile
from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import LapPath, track_of
from chrono.trajectories.offset import LateralOffset
from chrono.vehicles.model import Vehicle

#: Levels of grip for which the speeds are computed. The others are interpolated.
_LEVELS = 5
#: Draws beyond this number of standard deviations are brought back to it.
_LARGEST_DRAW = 3.0
#: A corner is a minimum of the target speed at least this deep (m/s).
_CORNER_DEPTH_MPS = 1.0
#: Time (s) between two independent draws of the distance to the line: a car moves sideways slowly.
_LATERAL_PERIOD_S = 3.0
#: Mean square of a uniform cubic spline whose coefficients are independent with unit variance.
_SPLINE_VARIANCE = 151.0 / 315.0


@dataclass(frozen=True, slots=True)
class Corner:
    """Indices of the mesh, the braking point first. The lap is periodic."""

    braking: int
    apex: int


@dataclass(frozen=True, eq=False)
class LapIntention:
    """Decisions of a driver for one lap, at the nodes of the mesh."""

    #: Square of the target speed.
    target_u: FloatArray
    #: Curvature of the intended line, and its distance to the reference line.
    curvature_1pm: FloatArray
    deviation_m: FloatArray
    #: For each corner: believed grip, delay of the braking, and part of this delay that comes from
    #: a mistake.
    grip: FloatArray
    braking_shift_s: FloatArray
    mistake_s: FloatArray
    #: Zone of each node, and grip believed in each zone. The zones are the corners, plus one for
    #: the end of the previous lap when a car goes on: see :meth:`DrivingPlan.intend`.
    zone: NDArray[np.intp]
    zone_grip: FloatArray
    #: Distance to the reference line and its first two derivatives with respect to the time.
    lateral: FloatArray
    #: The same, as drawn for this lap, without the way from the line of the lap before. The next
    #: lap starts from there.
    drawn: FloatArray
    #: For each corner, number of nodes by which the braking point was really moved.
    moved: FloatArray
    #: Node where these decisions start to apply, and the target, curvature and deviation that they
    #: give there one lap later, when they stop to apply. The arrays hold those of the start.
    origin: int
    end: tuple[float, float, float]


class DrivingPlan:
    """Everything that does not change from lap to lap for one driver, one car and one line."""

    def __init__(
        self,
        vehicle: Vehicle,
        path: LapPath,
        driver: Driver,
        environment: Environment,
        settings: SimulationSettings,
    ) -> None:
        self.vehicle, self.path, self.driver = vehicle, path, driver
        self.dynamics = create_dynamics(vehicle, environment, settings.physics_model)
        self.mesh = path.mesh(settings.step_m)
        spread = _LARGEST_DRAW * driver.grip_variation + LARGEST_DRIFT * driver.pace_variation
        highest = min(MAXIMUM_BELIEVED_GRIP, driver.grip_usage + spread)
        self.levels = (
            np.linspace(driver.grip_usage - spread, highest, _LEVELS)
            if spread
            else np.array([driver.grip_usage])
        )
        #: Physical limits of the car as the driver sees them, one for each level of grip.
        self.believed: list[VehicleDynamics] = []
        profiles = []
        for level in self.levels.tolist():
            dynamics = self.dynamics
            if level != 1.0:
                grip = vehicle.tires.friction_coefficient * level
                car = vehicle.with_overrides({"tires.friction_coefficient": grip})
                dynamics = create_dynamics(car, environment, settings.physics_model)
            profile = solve_closed_profile(
                dynamics, self.mesh.curvature_1pm, self.mesh.step_m, settings
            )
            self.believed.append(dynamics)
            profiles.append(profile)
        self._u = np.array([profile.speed_mps**2 for profile in profiles])
        #: Squared speeds that the lateral grip allows, for each level.
        self._caps = np.array([profile.speed_cap_mps**2 for profile in profiles])
        usual = profiles[len(profiles) // 2]
        self._speed = usual.speed_mps
        self._acceleration = usual.acceleration_mps2
        self._time = np.concatenate([[0.0], np.cumsum(usual.duration_s)])
        self.corners = _find_corners(self._speed)
        #: Fastest change of the command (m/s³), infinite if it is immediate.
        self.command_rate = (
            float(-self._acceleration.min()) / driver.command_time_s
            if driver.command_time_s > 0
            else math.inf
        )
        self.limits = _limits(path, self.mesh.track_distance_m, self.mesh.lateral_offset_m)
        self.corner_index = self._corner_index()
        #: Distance from the start line at which a car that goes on takes its decisions for the next
        #: lap: halfway between the last apex and the first braking point, negative if this is
        #: before the line. No braking point is ever moved beyond it.
        self.renewal_m = self._renewal_node() * self.mesh.step_m

    def _renewal_node(self) -> int:
        if not self.corners:
            return 0
        first, last = self.corners[0], self.corners[-1]
        room = (first.braking - last.apex) % len(self._speed) or len(self._speed)
        return first.braking - room // 2

    def _corner_index(self) -> NDArray[np.intp]:
        """Corner to which each node belongs: from its braking point to the next one."""
        starts = np.array([corner.braking for corner in self.corners] or [0])
        nodes = np.arange(len(self._speed))
        return np.asarray((np.searchsorted(np.sort(starts), nodes, side="right") - 1) % len(starts))

    @property
    def draws(self) -> tuple[int, int]:
        """Numbers of random draws of each kind in a lap: by corner, and for the line.

        Two plans with the same numbers turn the same generator into the same events.
        """
        knots = max(4, round(float(self._time[-1]) / _LATERAL_PERIOD_S))
        return max(1, len(self.corners)), knots

    def intend(
        self,
        generator: np.random.Generator,
        previous: LapIntention | None = None,
        drift: tuple[float, float] = (0.0, 0.0),
    ) -> LapIntention:
        """Draw the decisions of one lap.

        The number of draws only depends on the car and the line: two drivers with the same seed
        meet the same random events, scaled by their own parameters.

        ``previous`` holds the decisions of the lap before, for a car that goes on. What the driver
        decided for his last corner then stays valid until the first braking point, and he moves
        smoothly from his previous line to the new one.

        ``drift`` is the slow drift of the pace at the start and at the end of the lap, in standard
        deviations (see :func:`~chrono.drivers.pace.lap_drift`).
        """
        driver, mesh = self.driver, self.mesh
        count, knots = self.draws
        level, shift, chance, size = (
            generator.standard_normal(count),
            generator.standard_normal(count),
            generator.random(count),
            generator.standard_exponential(count),
        )
        sideways = generator.standard_normal(knots)

        bounded = np.clip(level, -_LARGEST_DRAW, _LARGEST_DRAW)
        aimed = driver.grip_usage + driver.grip_variation * bounded
        if driver.pace_variation:
            aimed = aimed + driver.pace_variation * self._drift(drift)
        grip = np.clip(aimed, self.levels[0], self.levels[-1])
        mistake = np.where(
            chance < driver.mistake_probability,
            driver.mistake_delay_s * np.minimum(size, _LARGEST_DRAW),
            0.0,
        )
        shift = driver.braking_precision_s * np.clip(shift, -_LARGEST_DRAW, _LARGEST_DRAW) + mistake
        if driver.braking_bias_s:
            shift = shift + driver.braking_bias_s

        zone, zone_grip = self.corner_index, grip
        if previous is not None and self.corners:
            before = self.corners[0].braking - np.arange(1, 1 + self._straight_nodes())
            zone = zone.copy()
            zone[before % len(zone)] = len(grip)
            zone_grip = np.append(grip, previous.grip[-1])
        u, moved = self._speeds(zone_grip, zone), np.zeros(len(shift))
        if self.corners and shift.any():
            starts = [corner.braking for corner in self.corners]
            u, moved = self._move_braking(u, grip, shift * self._speed[starts] / mesh.step_m)
        if driver.command_time_s > 0:
            u = self._soften(u)

        drawn = np.zeros((3, len(u)))
        if driver.lateral_precision_m > 0:
            scale = driver.lateral_precision_m / math.sqrt(_SPLINE_VARIANCE)
            spline = LateralOffset(float(self._time[-1]), scale * sideways)
            drawn = np.array(spline.evaluate(self._time[:-1]))
        lateral = drawn if previous is None else self._join(previous.drawn, drawn)
        deviation, curvature = self._line(lateral)
        origin = self._renewal_node() % len(u)
        end = (float(u[origin]), float(curvature[origin]), float(deviation[origin]))
        if previous is not None:
            usual = self._speeds(grip, self.corner_index)
            line = self._line(drawn)
            end = (
                float(u[origin - 1] + usual[origin] - usual[origin - 1]),
                float(line[1][origin]),
                float(line[0][origin]),
            )
        return LapIntention(
            target_u=u,
            curvature_1pm=curvature,
            deviation_m=deviation,
            grip=grip,
            braking_shift_s=shift,
            mistake_s=mistake,
            zone=zone,
            zone_grip=zone_grip,
            lateral=lateral,
            drawn=drawn,
            moved=moved,
            origin=origin,
            end=end,
        )

    def _line(self, lateral: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Distance to the reference line, and curvature of the line that this distance gives."""
        deviation, _, bend = self.along(lateral)
        kappa = self.mesh.curvature_1pm
        return deviation, kappa + bend + kappa**2 * deviation

    def along(self, lateral: FloatArray) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Distance to the line and its derivatives along it, from those in time."""
        deviation, rate, second = lateral
        slope = rate / self._speed
        return deviation, slope, (second - slope * self._acceleration) / self._speed**2

    def _drift(self, drift: tuple[float, float]) -> FloatArray:
        """Drift of the pace at each corner, from its values on the line."""
        shares = np.array([corner.apex for corner in self.corners] or [0]) / len(self._speed)
        return np.asarray(drift[0] + shares * (drift[1] - drift[0]))

    def _straight_nodes(self) -> int:
        """Nodes between the place where the decisions are renewed and the first braking point."""
        return self.corners[0].braking - self._renewal_node()

    def _join(self, old: FloatArray, new: FloatArray) -> FloatArray:
        """Go from one line to the next in the time that a car takes to move sideways.

        The weight of the new line grows as ``6x⁵ - 15x⁴ + 10x³``: position, direction and
        curvature are continuous.
        """
        start, total = self._renewal_node(), float(self._time[-1])
        period = min(_LATERAL_PERIOD_S, 0.5 * total)
        elapsed = (self._time[:-1] - self._time[start % len(self._speed)]) % total
        x = np.minimum(elapsed / period, 1.0)
        weight = x**3 * (10.0 - 15.0 * x + 6.0 * x**2)
        first = 30.0 * x**2 * (1.0 - x) ** 2 / period
        second = 60.0 * x * (1.0 - x) * (1.0 - 2.0 * x) / period**2
        gap = new - old
        return np.array(
            [
                old[0] + weight * gap[0],
                old[1] + weight * gap[1] + first * gap[0],
                old[2] + weight * gap[2] + 2.0 * first * gap[1] + second * gap[0],
            ]
        )

    def believed_dynamics(self, grip: float) -> VehicleDynamics:
        """Limits of the car at the first computed level that reaches ``grip``."""
        index = int(np.searchsorted(self.levels, grip - 1e-12))
        return self.believed[min(index, len(self.believed) - 1)]

    def cornering_speeds(self, intention: LapIntention) -> FloatArray:
        """Squared speeds that the grip believed in each zone allows, whatever the engine does."""
        return self._speeds(intention.zone_grip, intention.zone, self._caps)

    def _speeds(
        self, grip: FloatArray, which: NDArray[np.intp] | int, table: FloatArray | None = None
    ) -> FloatArray:
        """Squared speeds at each node, ``which`` giving the grip believed there."""
        values = self._u if table is None else table
        if len(self.levels) == 1:
            return np.array(values[0])
        spacing = self.levels[1] - self.levels[0]
        wanted = (grip - self.levels[0]) / spacing
        low = np.minimum(wanted.astype(np.intp), len(self.levels) - 2)
        ratio = wanted - low
        nodes = np.arange(values.shape[1])
        below, above = values[low[which], nodes], values[low[which] + 1, nodes]
        return np.asarray(below + ratio[which] * (above - below))

    def _move_braking(
        self, u: FloatArray, grip: FloatArray, shift: FloatArray
    ) -> tuple[FloatArray, FloatArray]:
        """Shift the braking points, the apex speeds being unchanged. Return the shifts obtained.

        Between the shifted braking point and the apex, the planned speeds are compressed or
        stretched. Braking late thus demands a harder braking, which the car may not be able to do.
        """
        count = len(u)
        result, obtained = u.copy(), np.zeros(len(shift))
        for k, corner in enumerate(self.corners):
            planned = self._speeds(grip, k)
            length = (corner.apex - corner.braking) % count
            previous = self.corners[k - 1].apex
            room = (corner.braking - previous) % count or count
            moved = float(np.clip(shift[k], -0.5 * room, 0.8 * length))
            obtained[k] = moved
            first = math.ceil(min(moved, 0.0))
            offset = np.arange(first, length)
            nodes = (corner.braking + offset) % count
            source = (offset - moved) * length / (length - moved)
            start, before = planned[corner.braking], planned[corner.braking - 1]
            around = np.arange(length + 1)
            values = np.interp(source, around, planned[(corner.braking + around) % count])
            # Until a late braking point, the car keeps accelerating as it did just before.
            still = start + offset * max(0.0, float(start - before))
            result[nodes] = np.where(offset < moved, still, values)
        return result, obtained

    def _soften(self, u: FloatArray) -> FloatArray:
        """Anticipate the progressive commands: average the speed over the time they take.

        The average is the distance covered in that time, divided by it. The original speed is kept
        where it is lower, so that the driver does not enter a corner faster because of this.
        """
        speed = np.sqrt(u)
        count, step = len(u), self.mesh.step_m
        duration = 2.0 * step / (speed + np.roll(speed, -1))
        time = np.concatenate([[0.0], np.cumsum(duration)])
        total = float(time[-1])
        distance = step * np.arange(count + 1)
        half = 0.5 * self.driver.command_time_s
        extended_time = np.concatenate([time[:-1] - total, time, time[1:] + total])
        length = step * count
        extended = np.concatenate([distance[:-1] - length, distance, distance[1:] + length])
        ahead = np.interp(time[:-1] + half, extended_time, extended)
        behind = np.interp(time[:-1] - half, extended_time, extended)
        return np.asarray(np.minimum(speed, (ahead - behind) / (2.0 * half)) ** 2)


def _find_corners(speed: FloatArray) -> tuple[Corner, ...]:
    """Minima of the speed, each with the maximum that precedes it, sorted by braking point.

    A minimum counts if the speed falls and then rises by ``_CORNER_DEPTH_MPS`` at least.
    """
    count = len(speed)
    start = int(speed.argmax())
    values = np.append(np.roll(speed, -start), speed[start]).tolist()
    corners = []
    highest, lowest = 0, 0
    falling = False
    for i, value in enumerate(values):
        if not falling:
            # The last of equal maxima: a car held by the rev limiter only brakes at the end.
            if value >= values[highest] - 1e-9:
                highest = i
            elif value < values[highest] - _CORNER_DEPTH_MPS:
                falling, lowest = True, i
        elif value < values[lowest] - 1e-6:
            lowest = i
        elif value > values[lowest] + _CORNER_DEPTH_MPS:
            corners.append(Corner((highest + start) % count, (lowest + start) % count))
            falling, highest = False, i
    return tuple(sorted(corners, key=lambda corner: corner.braking))


def _limits(
    path: LapPath, position: FloatArray, offset: FloatArray
) -> tuple[FloatArray, FloatArray] | None:
    """Lowest and highest distances to the line that keep the centre of the car on the track."""
    track = track_of(path)
    if track is None:
        return None
    try:
        left, right = track.widths(np.mod(position + track.start_line_m, track.length_m))
    except ConfigurationError:  # Unknown width.
        return None
    return -right - offset, left - offset
