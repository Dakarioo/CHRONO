"""Simulated driving of one lap, in the time domain.

At every time step the driver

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
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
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
_LOWEST_SPEED_MPS = 0.5
#: Lowest ratio between the radius of the path and the one of the line, inside a corner.
_LOWEST_STRETCH = 0.1
_MAXIMUM_STEPS = 2_000_000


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
    #: Rank of the corner in the lap, from 1.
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


def drive_lap(
    plan: DrivingPlan,
    intention: LapIntention,
    *,
    time_step_s: float,
    sectors: Sequence[float],
    record: bool = False,
) -> Drive:
    """Drive one flying lap. ``sectors`` holds the distances of the ends of the sectors.

    The driving starts at the last corner before the line, and the clock on the line: the speed on
    the line results from the driving too.
    """
    driver, dynamics = plan.driver, plan.dynamics
    dt, step = time_step_s, plan.mesh.step_m
    count = len(intention.target_u)
    target = [*intention.target_u.tolist(), float(intention.target_u[0])]
    kappas = [*intention.curvature_1pm.tolist(), float(intention.curvature_1pm[0])]
    intended = [*intention.deviation_m.tolist(), float(intention.deviation_m[0])]
    corner_index = plan.corner_index.tolist()
    lowest, highest = ([], []) if plan.limits is None else (side.tolist() for side in plan.limits)
    believed = [
        None if (own := plan.believed_dynamics(grip)) is dynamics else own
        for grip in intention.grip.tolist()
    ]

    delay = round(driver.reaction_time_s / dt)
    # Gains with a good stability margin whatever the delay (critical damping of the speed loop).
    gain = 1.0 / (dt + math.e * (driver.reaction_time_s + 0.5 * driver.command_time_s))
    pulse = 1.0 / (_RETURN_TIME_S + 2.0 * driver.reaction_time_s)
    seen = deque([(0.0, 0.0, 0.0, False)] * delay)
    largest_change = plan.command_rate * dt

    def speed_at(distance: float) -> float:
        index, ratio = divmod(distance / step, 1.0)
        i = int(index) % count
        return math.sqrt(target[i] + ratio * (target[i + 1] - target[i]))

    last_apex = max((corner.apex for corner in plan.corners), default=0)
    distance = (last_apex - count) * step if last_apex else 0.0
    speed = speed_at(distance)
    clock = 0.0
    aside = angle = 0.0  # Unwanted lateral deviation (m) and direction relative to the line (rad).
    command = None
    lacking = False  # The tyres cannot give the lateral force that the driver wants.
    crossings: list[float] = []
    ends = [0.0, *sectors]
    worst: dict[tuple[EventKind, int], tuple[float, float]] = {}
    rows: list[tuple[float, ...]] = []
    top = squares = 0.0
    steps = 0
    slide_corner = 0  # Corner where the current slide began, 0 without slide.

    for _ in range(_MAXIMUM_STEPS):
        index, ratio = divmod(distance / step, 1.0)
        i = int(index) % count
        u = speed * speed
        kappa = kappas[i] + ratio * (kappas[i + 1] - kappas[i])
        planned = intended[i] + ratio * (intended[i + 1] - intended[i])
        # Motion relative to the intended line. Beside it, the radius of the corner is different.
        stretch = max(_LOWEST_STRETCH, 1.0 - kappa * aside)
        progress = speed * math.cos(angle) / stretch
        drift = speed * math.sin(angle)
        needed = kappa * speed * progress
        available = u / dynamics.lateral_usage(u, 1.0)

        aimed = speed_at(distance)
        seen.append((aimed - speed, aside, drift, lacking))
        missing, seen_aside, seen_drift, noticed = seen.popleft()

        correction = -pulse * (pulse * seen_aside + 2.0 * seen_drift)
        reserve = _CORRECTION_SHARE * available
        lateral = needed + correction
        lacking = abs(needed + min(reserve, max(-reserve, correction))) > SLIDE_USAGE * available
        # Braking goes on until the grip is enough to follow the line and also to come back to it.
        recovering = lacking and noticed
        limit = _RECOVERY_SHARE * available if recovering else available
        lateral = min(limit, max(-limit, lateral))
        followed = lateral / u

        if recovering:
            wanted = -dynamics.max_deceleration(u, followed)
        else:
            wanted = (speed_at(distance + speed * dt) - aimed) / dt + gain * missing
            own = believed[corner_index[i]]
            if own is not None and wanted > 0.0 and own.drive_excess(u, followed, wanted) > 0.0:
                wanted = own.max_acceleration(u, followed)
        rolling = dynamics.resistance(u) / dynamics.mass_kg
        if command is not None:
            # The command is the force of the tyres divided by the mass.
            request = min(command + largest_change, max(command - largest_change, wanted + rolling))
            wanted = request - rolling
        acceleration = dynamics.clip_acceleration(u, followed, wanted)
        command = acceleration + rolling

        if distance >= 0.0:
            steps += 1
            top = max(top, speed)
            deviation = planned + aside
            squares += deviation * deviation
            corner = corner_index[i] + 1
            if abs(aside) <= SLIDE_DEVIATION_M:
                slide_corner = 0
            else:
                slide_corner = slide_corner or corner
                _keep(worst, EventKind.SLIDE, slide_corner, distance, abs(aside))
            if lowest and not lowest[i] <= deviation <= highest[i]:
                beyond = max(lowest[i] - deviation, deviation - highest[i])
                _keep(worst, EventKind.OFF_TRACK, corner, distance, beyond)
        if record:
            rows.append(
                (
                    clock,
                    distance,
                    speed,
                    aimed,
                    planned + aside,
                    acceleration,
                    lateral,
                    float(lacking),
                )
            )

        share = progress / speed / (1.0 - kappa * planned)
        travelled = (speed * dt + 0.5 * acceleration * dt * dt) * share
        angle += (lateral - needed) / speed * dt
        aside += speed * math.sin(angle) * dt
        while len(crossings) < len(ends) and distance + travelled >= ends[len(crossings)]:
            crossings.append(clock + dt * (ends[len(crossings)] - distance) / travelled)
        distance += travelled
        speed += acceleration * dt
        clock += dt
        if len(crossings) == len(ends):
            break
        if abs(aside) > LOST_DISTANCE_M:
            worst[(EventKind.RETIRED, corner_index[i] + 1)] = (max(0.0, distance), abs(aside))
            break
        if speed < _LOWEST_SPEED_MPS:
            raise SolverError(f"le pilote {driver.id} s'arrête à {distance:.0f} m")
    else:
        raise SolverError(f"le pilote {driver.id} n'a pas terminé le tour")

    for k, late in enumerate(intention.mistake_s.tolist()):
        if late > 0.0 and plan.corners:
            start = plan.corners[k].braking * step
            worst[(EventKind.LATE_BRAKING, k + 1)] = (start, late)
    events = [Event(kind, corner, *found) for (kind, corner), found in worst.items()]
    if record:
        rows.append((clock, distance, speed, speed_at(distance), *rows[-1][4:]))
    data = np.array(rows) if record else None
    if data is not None:
        data[:, 0] -= crossings[0] if crossings else clock
    return Drive(
        lap_time_s=crossings[-1] - crossings[0] if len(crossings) == len(ends) else None,
        sector_times_s=tuple(np.diff(crossings).tolist()),
        events=tuple(sorted(events, key=lambda event: (event.distance_m, event.kind))),
        max_speed_mps=top,
        rms_deviation_m=math.sqrt(squares / max(1, steps)),
        record=data,
    )


def _keep(
    worst: dict[tuple[EventKind, int], tuple[float, float]],
    kind: EventKind,
    corner: int,
    distance: float,
    value: float,
) -> None:
    """Remember where an event starts and its largest value in the corner."""
    start, largest = worst.get((kind, corner), (distance, value))
    worst[(kind, corner)] = (start, max(largest, value))
