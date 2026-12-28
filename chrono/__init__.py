"""CHRONO: experimental engine for the simulation of racing laps.

>>> from chrono import load_track, load_vehicle, simulate_lap
>>> result = simulate_lap(load_vehicle("prototype"), load_track("technical"))
>>> result.export("outputs/session_001")  # doctest: +SKIP

The package also searches faster lines and setups, and simulates imperfect drivers:
:func:`optimize_trajectory`, :func:`optimize_setup`, :func:`simulate_session`.
"""

import logging

from chrono._version import PHYSICS_MODEL_VERSION, __version__
from chrono.core.errors import ChronoError
from chrono.drivers import Driver, SessionResult, list_drivers, load_driver, simulate_session
from chrono.optimization import (
    OptimizationResult,
    SetupResult,
    optimize_setup,
    optimize_trajectory,
)
from chrono.physics import Environment
from chrono.simulation import SimulationSettings, replay_lap, simulate_lap
from chrono.telemetry import LapComparison, LapResult, compare_laps
from chrono.tracks import (
    Track,
    TrackLayout,
    detect_corners,
    list_tracks,
    load_track,
    track_layout,
)
from chrono.trajectories import Trajectory, load_trajectory
from chrono.vehicles import Vehicle, list_vehicles, load_vehicle

logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "PHYSICS_MODEL_VERSION",
    "ChronoError",
    "Driver",
    "Environment",
    "LapComparison",
    "LapResult",
    "OptimizationResult",
    "SessionResult",
    "SetupResult",
    "SimulationSettings",
    "Track",
    "TrackLayout",
    "Trajectory",
    "Vehicle",
    "__version__",
    "compare_laps",
    "detect_corners",
    "list_drivers",
    "list_tracks",
    "list_vehicles",
    "load_driver",
    "load_track",
    "load_trajectory",
    "load_vehicle",
    "optimize_setup",
    "optimize_trajectory",
    "replay_lap",
    "simulate_lap",
    "simulate_session",
    "track_layout",
]
