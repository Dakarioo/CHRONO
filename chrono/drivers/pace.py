"""Slow drift of the pace of a driver, on top of what he draws in each corner.

The drift is a bounded autoregressive process of the first order, with one value ``x`` on the line
at the start of each lap::

    x[1] = e[1]        x[n+1] = ρ x[n] + √(1 - ρ²) e[n+1]        |x| <= LARGEST_DRIFT

``ρ`` is ``pace_memory`` and the ``e`` are independent standard normal draws: whatever ``ρ``, the
standard deviation of ``x`` stays the same and nothing builds up over the laps. Inside a lap, the
drift goes in a straight line from one value to the next: it never jumps. It is multiplied by
``pace_variation`` and added to the share of the grip that the driver aims at.

This is a hypothesis on the shape of the irregularity of a driver, not a measured law.
"""

from __future__ import annotations

import math

import numpy as np

from chrono.drivers.model import Driver
from chrono.tracks.geometry import FloatArray

#: Largest drift, in standard deviations. A larger value is brought back to it.
LARGEST_DRIFT = 2.5
#: Added to the seed: the drift and the draws of the corners come from different generators.
_STREAM = 0x9ACE


def drift_values(seed: int, memory: float, count: int) -> FloatArray:
    """The ``count`` first values of the drift. More values begin with the same ones."""
    generator = np.random.default_rng(np.random.SeedSequence([seed, 0, _STREAM]))
    draws = generator.standard_normal(count).tolist()
    fresh = math.sqrt(1.0 - memory * memory)
    values: list[float] = []
    for draw in draws:
        value = memory * values[-1] + fresh * draw if values else draw
        values.append(min(LARGEST_DRIFT, max(-LARGEST_DRIFT, value)))
    return np.array(values)


def lap_drift(driver: Driver, seed: int, lap: int) -> tuple[float, float]:
    """Drift at the start and at the end of a lap, counted from 1. Zero without variation."""
    if not driver.pace_variation:
        return 0.0, 0.0
    start, end = drift_values(seed, driver.pace_memory, lap + 1)[-2:]
    return float(start), float(end)
