"""Slow drift of the pace of the drivers, and their behaviour in a race."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from itertools import pairwise

import numpy as np
import pytest

from chrono import Driver, SessionResult, load_driver
from chrono.analysis import explain_session
from chrono.core.errors import ConfigurationError
from chrono.drivers import RaceCraft
from chrono.drivers.pace import LARGEST_DRIFT, drift_values, lap_drift

RACERS = ("racer_steady", "racer_bold", "racer_patient", "racer_rookie")


def spread(session: SessionResult) -> float:
    times = session.lap_times_s
    return float(times.std(ddof=1) / times.mean())


# The process ----------------------------------------------------------------------------------


def test_the_drift_is_reproducible_and_can_be_extended() -> None:
    values = drift_values(7, 0.7, 50)
    assert (drift_values(7, 0.7, 50) == values).all()
    assert (drift_values(7, 0.7, 12) == values[:12]).all()
    assert not np.allclose(drift_values(8, 0.7, 50), values)


@pytest.mark.parametrize("memory", [0.0, 0.7, 0.95])
def test_the_drift_neither_builds_up_nor_dies_out(memory: float) -> None:
    values = drift_values(3, memory, 60_000)
    assert np.abs(values).max() <= LARGEST_DRIFT
    # The bound cuts the tails: the spread is slightly below 1, on both halves of a long run.
    for half in np.split(values, 2):
        assert half.std() == pytest.approx(0.97, abs=0.05)
        assert half.mean() == pytest.approx(0.0, abs=0.1)
    correlation = np.corrcoef(values[:-1], values[1:])[0, 1]
    assert correlation == pytest.approx(memory, abs=0.03)


def test_the_drift_goes_from_one_lap_to_the_next_without_a_jump() -> None:
    driver = load_driver("racer_rookie")
    laps = [lap_drift(driver, 5, lap) for lap in range(1, 9)]
    for (_, end), (start, _) in pairwise(laps):
        assert end == start
    assert lap_drift(load_driver("attacker"), 5, 3) == (0.0, 0.0)


# Effect on the laps ---------------------------------------------------------------------------


def test_the_drift_can_be_switched_off() -> None:
    """Without variation, the memory is not a parameter of the driver any more."""
    driver = load_driver("cautious")
    still = dataclasses.replace(driver, pace_memory=0.2)
    assert still.model_version == "1.0.0"
    assert still.to_dict() == driver.to_dict() and still.identity() == driver.identity()
    drifting = dataclasses.replace(driver, pace_variation=0.02)
    assert drifting.model_version == "1.2.0"
    assert Driver.from_dict(drifting.to_dict()) == drifting


def test_the_drift_spreads_the_laps_and_links_them(
    driven: Callable[..., SessionResult],
) -> None:
    values = (("grip_usage", 0.95), ("pace_variation", 0.02), ("pace_memory", 0.9))
    drifting = driven("touring_race", "oval", "reference", 30, *values)
    times = drifting.lap_times_s
    assert len(times) == 30
    assert 0.001 < spread(drifting) < 0.02
    # The drift lasts several laps: neighbouring laps look alike.
    assert np.corrcoef(times[:-1], times[1:])[0, 1] > 0.5
    # The laps are fast when the driver aims at more grip.
    drift = [np.mean(lap_drift(drifting.driver, drifting.seed, lap)) for lap in range(1, 31)]
    assert np.corrcoef(times, drift)[0, 1] < -0.95
    # Nothing else moves for this driver.
    assert all(not lap.events for lap in drifting.laps)


def test_the_racing_drivers_differ(driven: Callable[..., SessionResult]) -> None:
    sessions = {name: driven("touring_race", "oval", name, 25) for name in RACERS}
    spreads = {name: spread(session) for name, session in sessions.items()}
    means = {name: session.mean_lap_time_s or 0.0 for name, session in sessions.items()}
    assert spreads["racer_rookie"] == max(spreads.values())
    assert min(means, key=means.__getitem__) == "racer_bold"
    assert len({round(value, 3) for value in means.values()}) == len(RACERS)
    assert len({load_driver(name).craft for name in RACERS}) == len(RACERS)


def test_the_drift_is_one_of_the_causes_of_a_gap(driven: Callable[..., SessionResult]) -> None:
    session = driven("touring_race", "oval", "reference", 30, ("pace_variation", 0.02))
    names = {effect.dimension for effect in explain_session(session).effects}
    assert "pace" in names
    historical = driven("touring_race", "oval", "reference", 5)
    assert "pace" not in {effect.dimension for effect in explain_session(historical).effects}


# Behaviour among other cars -------------------------------------------------------------------


def test_the_race_craft_is_kept_apart_from_the_identity() -> None:
    driver = load_driver("racer_bold")
    assert driver.race is not None and driver.craft is driver.race
    assert Driver.from_dict(driver.to_dict()) == driver
    assert driver.identity() == dataclasses.replace(driver, race=None).identity()
    assert load_driver("attacker").craft == RaceCraft()


@pytest.mark.parametrize(
    "race",
    [
        {"following_time_s": 0.1},
        {"minimum_gap_m": 0},
        {"overtaking_lead_m": -10},
        {"start_reaction_s": 0.0},
        {"start_variation_s": -1},
        {"aggressiveness": 1},
    ],
)
def test_impossible_race_crafts_are_refused(race: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError, match="race"):
        load_driver("racer_bold").with_overrides(race=race)
