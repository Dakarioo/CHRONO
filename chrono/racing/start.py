"""Standing start: when each driver reacts to the signal.

The race clock is zero at the signal. A driver moves off after a time drawn around his usual one
(``race.start_reaction_s``), with his own seed. Nobody leaves before the signal: there is no false
start. The car then accelerates with the equations of any other moment of the race, see
:class:`~chrono.racing.car.RacingCar`.
"""

from __future__ import annotations

import numpy as np

from chrono.drivers.model import Driver

#: Shortest reaction (s) to the signal: a shorter one would be a guess.
SHORTEST_REACTION_S = 0.1
#: Draws beyond this number of standard deviations are brought back to it.
_LARGEST_DRAW = 2.5
#: Added to the seed: this draw does not come from the generator of a lap.
_STREAM = 0x57A7


def reaction_time(driver: Driver, seed: int) -> float:
    """Time (s) between the signal and the first move of the car."""
    craft = driver.craft
    draw = np.random.default_rng(np.random.SeedSequence([seed, 0, _STREAM])).standard_normal()
    bounded = min(_LARGEST_DRAW, max(-_LARGEST_DRAW, float(draw)))
    return max(SHORTEST_REACTION_S, craft.start_reaction_s + craft.start_variation_s * bounded)
