"""Several cars on the same track and the same clock. The races are in :mod:`chrono.racing`."""

from chrono.multicar.frame import TrackFrame
from chrono.multicar.reader import MultiCarExport, read_multicar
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
    "MultiCarExport",
    "MultiCarResult",
    "MultiCarSimulation",
    "Positions",
    "TrackFrame",
    "read_multicar",
    "simulate_together",
]
