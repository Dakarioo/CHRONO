"""Following another car: the acceleration that a driver allows himself behind it.

The driver aims at being, at every instant, where the car ahead was ``h`` seconds before, one car
length and a small gap further back. ``e`` is the distance left to that aim. Two references give
the speed ``v`` and the acceleration ``a`` of the car ahead, and the least demanding one counts:

* at that earlier **time**: useful behind a car that has just started or that accelerates;
* at that same **place**: a driver further back than his aim brakes where the other one braked, not
  when it did.

A driver closer than his aim refers to what the other one did more recently, one reaction time ago
at the latest.

Around the reference, the driver closes in at the speed ``p(e)``, which leaves him the time to slow
down with a moderate braking, and the limit follows::

    limit = a + g (v + p(e) - own speed) + p'(e) (speed of the aim - own speed)

``h`` is longer than the reaction time of the driver: he only uses what he had time to see. He
also knows how long his pedals take to answer, and reads the acceleration ``a`` that much earlier.
Without this, each car of a queue would brake a little harder than the one ahead of it.

A second limit keeps him an escape. The driver imagines that the car ahead brakes as hard as his own
can, down to the lowest speed ``w`` that the track or the queue in front of it asks for, and that he
answers with a little less than his full braking ``b``. From what he saw one reaction time ``r``
ago, and once his pedals have answered, after ``p``, the distance left between the cars would be::

    spare = room + r w - p (own speed - w) + (v - w)² / 2b - (own speed - w)² / 2b

This distance may shrink, but not faster than in proportion to itself: ``d spare/dt >= -k spare``,
which gives the limit. It asks for a soft braking when a slow car is still far, and for all the
brakes only when nothing else would do. Below zero, the driver is in danger.

Behind a car on another line, to let it in or to come back after it, there is nothing to avoid: the
second limit does not apply and the braking stays moderate.

None of these limits is a guarantee. The contacts are looked for separately, on the real shape of
the cars: see :mod:`chrono.racing.monitor`.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from typing import NamedTuple

#: Gain (1/s) on the speed, and gain (1/s) on the distance once close to the aim.
_SPEED_GAIN = 2.0
_GAP_GAIN = 0.5
#: Braking (m/s²) that a driver counts on to close in.
CLOSING_BRAKING_MPS2 = 5.0
#: Largest braking (m/s²) asked for only to open a gap that is already safe.
OPENING_BRAKING_MPS2 = 2.5
#: Distance (m) between the bumpers that even a hard braking must keep.
_LAST_GAP_M = 0.5
#: Share of his braking capacity that a driver counts on to avoid the car ahead.
_USUAL_SHARE = 0.95
#: Gain (1/s) of the limit that keeps this escape open.
_ESCAPE_GAIN = 2.0
#: Speed (m/s) above the lowest one of the car ahead under which there is nothing to avoid.
_STILL_MPS = 0.01
#: Distance (m) under which the driver closes in at a speed proportional to the distance.
_NEAR_M = CLOSING_BRAKING_MPS2 / _GAP_GAIN**2


class Motion(NamedTuple):
    """Position over the laps, speed and acceleration of a car at one instant."""

    progress_m: float
    speed_mps: float
    acceleration_mps2: float


class Trail:
    """Recent motion of a car, at every time step."""

    def __init__(self, memory: int) -> None:
        self._memory = memory
        self._motions: list[Motion] = []
        self._places: list[float] = []

    def add(self, motion: Motion) -> None:
        self._motions.append(motion)
        self._places.append(motion.progress_m)
        if len(self._motions) >= 2 * self._memory:
            del self._motions[: -self._memory], self._places[: -self._memory]

    @property
    def now(self) -> Motion:
        return self._motions[-1]

    def ago(self, steps: int) -> Motion:
        """Motion some steps earlier, or the oldest one known."""
        return self._motions[-1 - min(steps, len(self._motions) - 1)]

    def at(self, place_m: float) -> Motion | None:
        """Motion when the car passed a place, ``None`` if it is not known."""
        after = bisect_right(self._places, place_m)
        if not 0 < after < len(self._places):
            return None
        first, second = self._motions[after - 1], self._motions[after]
        ratio = (place_m - first.progress_m) / (second.progress_m - first.progress_m)
        return Motion(*(a + ratio * (b - a) for a, b in zip(first, second, strict=True)))


class Limit(NamedTuple):
    acceleration_mps2: float
    #: Whether this car could not avoid the one ahead if it braked as hard as possible.
    danger: bool


def closing_speed(distance_m: float) -> tuple[float, float]:
    """Speed at which a driver closes in on his aim, and its derivative along the distance."""
    if distance_m <= _NEAR_M:
        return _GAP_GAIN * distance_m, _GAP_GAIN
    speed = math.sqrt(2.0 * CLOSING_BRAKING_MPS2 * (distance_m - 0.5 * _NEAR_M))
    return speed, CLOSING_BRAKING_MPS2 / speed


def following_limit(
    own: Motion,
    trail: Trail,
    shift_m: float,
    *,
    headway: int,
    reaction: int,
    pedals: int,
    dt: float,
    distance_m: float,
    bumpers_m: float,
    braking_mps2: float,
    lowest_mps: float,
    apart: bool = False,
) -> Limit:
    """Largest acceleration behind another car.

    ``shift_m`` puts the ``trail`` of the car ahead on the lap of this one. ``headway`` and
    ``reaction`` are the following time and the reaction time, ``pedals`` the time that the pedals
    take to answer, in steps of ``dt``. ``distance_m`` is the distance to keep between the centres,
    ``bumpers_m`` the one at which the cars touch.
    ``braking_mps2`` is the braking capacity of the car behind and ``lowest_mps`` the lowest speed
    to expect from the car ahead over the next metres. ``apart`` tells that the two cars are on
    lines far enough from each other.
    """
    speed, place = own.speed_mps, own.progress_m + distance_m - shift_m
    aim, seen, there = trail.ago(headway), trail.ago(reaction), trail.at(place)
    error, drift = aim.progress_m - place, aim.speed_mps - speed
    if error < 0.0:
        # Too close: what the car ahead did a whole following time ago is out of date.
        last = seen if there is None or there.progress_m > seen.progress_m else there
        drift = last.speed_mps - speed
        limit = last.acceleration_mps2 + _SPEED_GAIN * drift
        limit += max(-OPENING_BRAKING_MPS2, _GAP_GAIN * (_SPEED_GAIN * error + drift))
    else:
        limit = trail.ago(max(reaction, headway - pedals)).acceleration_mps2 + _SPEED_GAIN * drift
        if there is not None and there.speed_mps > 1.0:
            # Along the track, its speed there changes as fast as this car moves.
            soon = trail.at(min(place + pedals * dt * speed, seen.progress_m)) or there
            change = soon.acceleration_mps2 * speed / max(1.0, soon.speed_mps)
            limit = max(limit, change + _SPEED_GAIN * (there.speed_mps - speed))
        closing, slope = closing_speed(error)
        limit += _SPEED_GAIN * closing + slope * drift
    # What would be left between the bumpers after the hardest braking of both cars.
    if apart:
        return Limit(max(limit, -CLOSING_BRAKING_MPS2), False)
    lowest = min(lowest_mps, seen.speed_mps)
    ahead, over = seen.speed_mps - lowest, speed - lowest
    room = seen.progress_m + shift_m - own.progress_m - bumpers_m - _LAST_GAP_M
    room += reaction * dt * lowest - pedals * dt * over
    left = room + ahead * ahead / (2.0 * braking_mps2)
    usual = _USUAL_SHARE * braking_mps2
    if over > _STILL_MPS:
        spare = left - over * over / (2.0 * usual)
        change = seen.speed_mps - speed + _ESCAPE_GAIN * spare
        reserve = (usual * change + _USUAL_SHARE * ahead * seen.acceleration_mps2) / over
        limit = min(limit, reserve)
    danger = over * over > 2.0 * braking_mps2 * max(left, 0.0) and speed > seen.speed_mps
    return Limit(max(limit, -2.0 * braking_mps2), danger)
