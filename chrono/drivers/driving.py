"""One flying lap of a driven car. The car itself is in :mod:`chrono.drivers.car`."""

from __future__ import annotations

from collections.abc import Sequence

from chrono.core.errors import SolverError
from chrono.drivers.car import (
    LOST_DISTANCE_M,
    RECORDED,
    SLIDE_DEVIATION_M,
    SLIDE_USAGE,
    CarStatus,
    Drive,
    DrivenCar,
    Event,
    EventKind,
)
from chrono.drivers.plan import DrivingPlan, LapIntention

__all__ = [
    "LOST_DISTANCE_M",
    "RECORDED",
    "SLIDE_DEVIATION_M",
    "SLIDE_USAGE",
    "Drive",
    "Event",
    "EventKind",
    "drive_lap",
]

_MAXIMUM_STEPS = 2_000_000


def drive_lap(
    plan: DrivingPlan,
    intention: LapIntention,
    *,
    time_step_s: float,
    sectors: Sequence[float],
    splits: Sequence[float] = (),
    record: bool = False,
) -> Drive:
    """Drive one flying lap. ``sectors`` holds the distances of the ends of the sectors.

    The driving starts at the last corner before the line, and the clock on the line: the speed on
    the line results from the driving too. ``splits`` holds other distances to time.
    """
    car = DrivenCar(
        plan, intention, time_step_s=time_step_s, sectors=sectors, splits=splits, record=record
    )
    for _ in range(_MAXIMUM_STEPS):
        car.step()
        if car.status is not CarStatus.RUNNING:
            return car.drives[-1]
    raise SolverError(f"le pilote {plan.driver.id} n'a pas terminé le tour")
