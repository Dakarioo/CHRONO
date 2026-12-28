"""Several cars on the same track and the same clock, without any interaction yet."""

from chrono.multicar.frame import TrackFrame
from chrono.multicar.result import (
    MULTICAR_CHANNELS,
    CarResult,
    MultiCarResult,
    Positions,
)
from chrono.multicar.simulation import CarEntry, CarState, MultiCarSimulation, simulate_together

__all__ = [
    "MULTICAR_CHANNELS",
    "CarEntry",
    "CarResult",
    "CarState",
    "MultiCarResult",
    "MultiCarSimulation",
    "Positions",
    "TrackFrame",
    "simulate_together",
]
