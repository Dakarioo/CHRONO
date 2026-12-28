"""CHRONO: experimental engine for the simulation of racing laps.

>>> from chrono import load_track, load_vehicle, simulate_lap
>>> result = simulate_lap(load_vehicle("prototype"), load_track("technical"))
>>> result.export("outputs/session_001")  # doctest: +SKIP

The package also searches faster lines and setups, and simulates imperfect drivers:
:func:`optimize_trajectory`, :func:`optimize_setup`, :func:`simulate_session`.

It then explains the results: :func:`analyze_session`, :func:`diagnose_session`,
:func:`explain_session`, :func:`engineer_report`. :class:`MultiCarSimulation` drives several cars on
the same clock without any interaction, and :class:`RaceSimulation` runs whole races.
"""

import logging

from chrono._version import PHYSICS_MODEL_VERSION, __version__
from chrono.analysis import (
    analyze_session,
    compare_many,
    compare_sessions,
    explain_session,
    restore_session,
)
from chrono.core.errors import ChronoError
from chrono.diagnostics import (
    DiagnosticThresholds,
    diagnose_performance,
    diagnose_session,
    diagnose_setup,
)
from chrono.drivers import Driver, SessionResult, list_drivers, load_driver, simulate_session
from chrono.engineer import engineer_report
from chrono.multicar import CarEntry, MultiCarSimulation, read_multicar, simulate_together
from chrono.optimization import (
    OptimizationResult,
    SetupResult,
    optimize_setup,
    optimize_trajectory,
)
from chrono.physics import Environment
from chrono.racing import (
    GridSettings,
    RaceResult,
    RaceRules,
    RaceSettings,
    RaceSimulation,
    Slipstream,
    list_races,
    load_race,
    read_race,
)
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
    "CarEntry",
    "ChronoError",
    "DiagnosticThresholds",
    "Driver",
    "Environment",
    "GridSettings",
    "LapComparison",
    "LapResult",
    "MultiCarSimulation",
    "OptimizationResult",
    "RaceResult",
    "RaceRules",
    "RaceSettings",
    "RaceSimulation",
    "SessionResult",
    "SetupResult",
    "SimulationSettings",
    "Slipstream",
    "Track",
    "TrackLayout",
    "Trajectory",
    "Vehicle",
    "__version__",
    "analyze_session",
    "compare_laps",
    "compare_many",
    "compare_sessions",
    "detect_corners",
    "diagnose_performance",
    "diagnose_session",
    "diagnose_setup",
    "engineer_report",
    "explain_session",
    "list_drivers",
    "list_races",
    "list_tracks",
    "list_vehicles",
    "load_driver",
    "load_race",
    "load_track",
    "load_trajectory",
    "load_vehicle",
    "optimize_setup",
    "optimize_trajectory",
    "read_multicar",
    "read_race",
    "replay_lap",
    "restore_session",
    "simulate_lap",
    "simulate_session",
    "simulate_together",
    "track_layout",
]
