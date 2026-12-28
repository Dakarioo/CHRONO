"""Slipstream: a car behind another one meets less drag. Experimental model, not calibrated.

The drag of the car behind is multiplied by::

    1 - reduction × along(gap) × aside(offset) × size

* ``along`` is 1 for a gap, bumper to bumper, up to ``core_m``, then goes smoothly down to 0 at
  ``length_m``;
* ``aside`` is 1 when the cars are in line and goes smoothly down to 0 once their centres are
  ``width_share`` car widths apart;
* ``size`` compares the frontal areas: a small car hides a large one less.

The result is used in the equation of motion in place of the usual drag. The gain in speed is a
consequence: it grows with the speed, like the drag, and with the time spent behind. There is no
bonus on the speed anywhere. Only the closest wake counts, not the sum of those of a whole queue.

The coefficients are orders of magnitude chosen by hand. The loss of downforce behind another car,
which makes following harder in corners, is not modelled.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any

from chrono.core.checks import check_number

#: Distance (m) over which the wake vanishes when a car comes alongside the other one.
_NOSE_M = 1.0


@dataclass(frozen=True, slots=True)
class Slipstream:
    """Parameters of the wakes."""

    enabled: bool = True
    #: Largest share of the drag removed, right behind a car of the same size.
    reduction: float = 0.3
    #: Gap (m) up to which the effect is whole, and gap at which it is over.
    core_m: float = 5.0
    length_m: float = 60.0
    #: Distance between the centres, in widths of the car ahead, at which the effect is over.
    width_share: float = 1.0

    def __post_init__(self) -> None:
        check_number("slipstream.reduction", self.reduction, ge=0, le=0.6)
        check_number("slipstream.core_m", self.core_m, ge=0, le=100)
        check_number("slipstream.length_m", self.length_m, gt=self.core_m, le=500)
        check_number("slipstream.width_share", self.width_share, gt=0, le=3)

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    def drag_share(self, gap_m: float, offset_m: float, width_m: float, size: float = 1.0) -> float:
        """Share of its drag that a car keeps, ``gap_m`` behind another one of ``width_m``.

        ``size`` is the frontal area of the car ahead divided by the one of the car behind.
        """
        if not self.enabled or gap_m >= self.length_m or gap_m <= -_NOSE_M:
            return 1.0
        aside = _fade(abs(offset_m) / (self.width_share * width_m))
        along = _fade((gap_m - self.core_m) / (self.length_m - self.core_m))
        if gap_m < 0.0:
            along = _fade(-gap_m / _NOSE_M)
        return 1.0 - self.reduction * along * aside * min(1.0, size)


def _fade(x: float) -> float:
    """From 1 at 0 and below to 0 at 1 and above, with a slope of zero at both ends."""
    x = min(1.0, max(0.0, x))
    return 1.0 - x * x * (3.0 - 2.0 * x)
