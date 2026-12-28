"""CHRONO: experimental engine for the simulation of racing laps.

>>> from chrono import load_track, load_vehicle, simulate_lap
>>> result = simulate_lap(load_vehicle("prototype"), load_track("technical"))
>>> result.export("outputs/session_001")  # doctest: +SKIP
"""

import logging

from chrono._version import PHYSICS_MODEL_VERSION, __version__
from chrono.core.errors import ChronoError
from chrono.physics import Environment
from chrono.simulation import SimulationSettings, replay_lap, simulate_lap
from chrono.telemetry import LapResult
from chrono.tracks import Track, list_tracks, load_track
from chrono.vehicles import Vehicle, list_vehicles, load_vehicle

logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "PHYSICS_MODEL_VERSION",
    "ChronoError",
    "Environment",
    "LapResult",
    "SimulationSettings",
    "Track",
    "Vehicle",
    "__version__",
    "list_tracks",
    "list_vehicles",
    "load_track",
    "load_vehicle",
    "replay_lap",
    "simulate_lap",
]
