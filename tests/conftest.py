from __future__ import annotations

import dataclasses
from collections.abc import Callable
from functools import cache

import pytest

from chrono import (
    LapResult,
    SessionResult,
    SimulationSettings,
    load_driver,
    load_track,
    load_vehicle,
    simulate_lap,
    simulate_session,
)

VEHICLES = ("club_sport", "touring_race", "prototype")
TRACKS = ("oval", "technical", "fast")
MODELS = ("1.0.0", "2.0.0")
LAPS = [(v, t) for t in TRACKS for v in VEHICLES]


@cache
def _lap(vehicle: str, track: str, model: str = "auto") -> LapResult:
    settings = SimulationSettings(physics_model=model)
    return simulate_lap(load_vehicle(vehicle), load_track(track), settings=settings)


@pytest.fixture(scope="session")
def bundled_lap() -> Callable[..., LapResult]:
    """Laps with the default settings, each computed once for the whole session."""
    return _lap


@cache
def _session(
    vehicle: str, track: str, driver: str, laps: int, *defects: tuple[str, float]
) -> SessionResult:
    pilot = load_driver(driver)
    if defects:
        pilot = dataclasses.replace(pilot, id="isolated", **dict(defects))
    return simulate_session(load_vehicle(vehicle), load_track(track), pilot, laps, seed=3)


@pytest.fixture(scope="session")
def driven() -> Callable[..., SessionResult]:
    """Sessions computed once. ``defects`` are the only imperfections added to the driver."""
    return _session


@pytest.fixture(params=LAPS, ids="-".join)
def historical_lap(request: pytest.FixtureRequest) -> LapResult:
    """Lap of the model 1.0, which stays available and must not change."""
    return _lap(*request.param, "1.0.0")


@pytest.fixture(params=LAPS, ids="-".join)
def axle_lap(request: pytest.FixtureRequest) -> LapResult:
    """Lap of the model 2.0."""
    return _lap(*request.param, "2.0.0")


@pytest.fixture(params=[(*lap, m) for m in MODELS for lap in LAPS], ids="-".join)
def any_lap(request: pytest.FixtureRequest) -> LapResult:
    """Lap of either model, for what must hold whatever the physics."""
    return _lap(*request.param)
