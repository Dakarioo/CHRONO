from __future__ import annotations

from collections.abc import Callable
from functools import cache

import pytest

from chrono import LapResult, load_track, load_vehicle, simulate_lap

VEHICLES = ("club_sport", "touring_race", "prototype")
TRACKS = ("oval", "technical", "fast")


@cache
def _lap(vehicle: str, track: str) -> LapResult:
    return simulate_lap(load_vehicle(vehicle), load_track(track))


@pytest.fixture(scope="session")
def bundled_lap() -> Callable[[str, str], LapResult]:
    """Laps with the default settings, each computed once for the whole session."""
    return _lap


@pytest.fixture(params=[(v, t) for t in TRACKS for v in VEHICLES], ids=lambda p: "-".join(p))
def any_lap(request: pytest.FixtureRequest) -> LapResult:
    return _lap(*request.param)
