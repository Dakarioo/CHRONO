from __future__ import annotations

import csv
import json
import math
import pickle
from pathlib import Path

import numpy as np
import pytest

from chrono import (
    Driver,
    SessionResult,
    list_drivers,
    load_driver,
    load_track,
    load_vehicle,
    simulate_session,
)
from chrono.core.errors import ConfigurationError, ResourceNotFoundError
from chrono.drivers import DRIVER_CHANNELS, EventKind
from chrono.drivers.telemetry import SAMPLING_S
from chrono.tracks import SegmentCenterline, Track, track_from_dict
from chrono.tracks.geometry import CurvaturePiece
from chrono.trajectories import constant_offset

PERFECT = Driver("perfect", "Parfait")


def session(driver: Driver, laps: int = 1, track: str = "oval", **options: object) -> SessionResult:
    return simulate_session(
        load_vehicle("touring_race"),
        load_track(track),
        driver,
        laps,
        **options,  # type: ignore[arg-type]
    )


@pytest.fixture(scope="module")
def attacker() -> SessionResult:
    return session(load_driver("attacker"), 12, "technical", seed=42)


# Parameters -----------------------------------------------------------------------------------


def test_bundled_drivers_are_valid() -> None:
    lone = {"reference", "cautious", "attacker", "erratic"}
    racers = {"racer_steady", "racer_bold", "racer_patient", "racer_rookie"}
    assert set(list_drivers()) == lone | racers
    assert {name for name in list_drivers() if load_driver(name).pace_variation} == racers
    for name in list_drivers():
        driver = load_driver(name)
        assert driver.id == name
        assert Driver.from_dict(driver.to_dict()) == driver
    assert load_driver("reference").with_overrides(
        id="perfect", name="Parfait", description=""
    ) == (PERFECT)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"grip_usage": 1.2}, "grip_usage"),
        ({"grip_usage": 0.1}, "grip_usage"),
        ({"grip_variation": -0.1}, "grip_variation"),
        ({"reaction_time_s": 3.0}, "reaction_time_s"),
        ({"command_time_s": float("nan")}, "command_time_s"),
        ({"seed": -1}, "seed"),
        ({"seed": 1.5}, "seed"),
        ({"id": "Un Pilote"}, "id"),
        ({"name": 3}, "name"),
        ({"mistake_probability": 0.5}, "mistake_delay_s"),
        ({"speed_factor": 0.9}, "speed_factor"),
    ],
)
def test_incoherent_drivers_are_refused(values: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        PERFECT.with_overrides(**values)


def test_incomplete_or_unknown_driver(tmp_path: Path) -> None:
    file = tmp_path / "pilote.yaml"
    file.write_text("id: someone\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match=r"pilote\.yaml.*name"):
        load_driver(file)
    with pytest.raises(ResourceNotFoundError, match="attacker"):
        load_driver("nobody")


@pytest.mark.parametrize(
    "options",
    [{"laps": 0}, {"laps": 2.5}, {"sectors": 0}, {"seed": -3}, {"time_step_s": 0.5}],
)
def test_invalid_session_options(options: dict[str, object]) -> None:
    with pytest.raises(ConfigurationError, match=next(iter(options))):
        session(PERFECT, **options)  # type: ignore[arg-type]


# Behaviour ------------------------------------------------------------------------------------


@pytest.mark.parametrize("track", ["oval", "technical", "fast"])
@pytest.mark.parametrize("vehicle", ["club_sport", "touring_race", "prototype"])
def test_a_perfect_driver_gets_the_time_of_the_engine(vehicle: str, track: str) -> None:
    result = simulate_session(load_vehicle(vehicle), load_track(track), PERFECT, 1)
    lap = result.laps[0]
    assert lap.lap_time_s == pytest.approx(result.reference.lap_time_s, rel=5e-4)
    assert lap.valid
    assert not lap.events
    assert lap.rms_deviation_m < 0.01


def test_the_gap_of_the_perfect_driver_comes_from_the_time_step() -> None:
    gaps = []
    for step in (0.04, 0.01):
        result = session(PERFECT, track="technical", time_step_s=step)
        gaps.append(abs(result.laps[0].lap_time_s - result.reference.lap_time_s))
    assert gaps[1] < 0.5 * gaps[0]


def test_less_grip_used_costs_time() -> None:
    times = [
        session(PERFECT.with_overrides(grip_usage=g)).laps[0].lap_time_s for g in (1, 0.95, 0.9)
    ]
    assert times == sorted(times)
    assert times[2] - times[0] > 0.5


def test_a_steady_margin_gives_the_lap_of_a_car_with_less_grip() -> None:
    """The lap time comes from the driving of a slower plan, not from a factor."""
    driven = session(PERFECT.with_overrides(grip_usage=0.9)).laps[0].lap_time_s
    grip = load_vehicle("touring_race").tires.friction_coefficient
    car = load_vehicle("touring_race").with_overrides({"tires.friction_coefficient": 0.9 * grip})
    slower = simulate_session(car, load_track("oval"), PERFECT, 1).reference.lap_time_s
    assert driven == pytest.approx(slower, rel=5e-4)


@pytest.mark.parametrize(
    "values",
    [
        {"grip_variation": 0.02},
        {"braking_precision_s": 0.08},
        {"lateral_precision_m": 0.3},
        {"mistake_probability": 0.5, "mistake_delay_s": 0.1},
    ],
)
def test_each_imprecision_makes_the_laps_irregular(values: dict[str, float]) -> None:
    driver = PERFECT.with_overrides(grip_usage=0.95, **values)
    times = session(driver, 8).lap_times_s
    assert len(times) >= 6
    assert times.std() > 1e-4


def test_slow_commands_cost_time() -> None:
    base = PERFECT.with_overrides(grip_usage=0.95)
    times = [
        session(base.with_overrides(command_time_s=value), track="technical").laps[0].lap_time_s
        for value in (0.0, 0.3, 0.8)
    ]
    assert times == sorted(times)
    assert times[2] - times[0] > 0.05


def test_braking_too_late_makes_the_car_run_wide() -> None:
    driver = PERFECT.with_overrides(mistake_probability=1.0, mistake_delay_s=0.1)
    result = session(driver, 3, "technical")
    events = [event for lap in result.laps for event in lap.events]
    assert sum(event.kind == EventKind.SLIDE for event in events) >= 3
    assert all(lap.errors > 0 for lap in result.laps)
    assert result.reference.lap_time_s < min(
        lap.lap_time_s for lap in result.laps if lap.lap_time_s is not None
    )


def test_a_hopeless_driver_does_not_finish_and_breaks_nothing(tmp_path: Path) -> None:
    driver = PERFECT.with_overrides(mistake_probability=1.0, mistake_delay_s=1.0)
    result = session(driver, 4, "technical")
    assert any(not lap.completed for lap in result.laps)
    assert not result.valid_laps
    statistics = result.statistics()
    assert statistics["best_s"] is statistics["mean_s"] is statistics["std_s"] is None
    assert statistics["events"]["retired"] > 0
    assert result.best_lap is None
    result.export(tmp_path, telemetry="all")
    json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    given_up = next(lap.number for lap in result.laps if not lap.completed)
    assert len(result.telemetry(given_up)) > 1


def test_a_track_without_corner_to_brake_for() -> None:
    line = SegmentCenterline([CurvaturePiece(160 * math.pi, 1 / 80, 1 / 80)])
    circle = Track("circle", "Cercle", line, width_m=10.0)
    result = simulate_session(load_vehicle("club_sport"), circle, load_driver("cautious"), 3)
    assert len(result.valid_laps) == 3
    assert result.telemetry(1)["corner"].max() == 1


def test_track_limits_need_a_width() -> None:
    data = dict(load_track("oval").source)
    del data["width_m"]
    driver = PERFECT.with_overrides(mistake_probability=1.0, mistake_delay_s=0.3)
    unknown = simulate_session(load_vehicle("club_sport"), track_from_dict(data), driver, 4)
    known = simulate_session(load_vehicle("club_sport"), load_track("oval"), driver, 4)
    assert unknown.statistics()["events"]["off_track"] == 0
    assert known.statistics()["events"]["off_track"] > 0


# Reproducibility ------------------------------------------------------------------------------


def test_same_inputs_same_session(attacker: SessionResult) -> None:
    again = session(load_driver("attacker"), 12, "technical", seed=42)
    assert again.laps == attacker.laps
    assert again.session_id == attacker.session_id


def test_a_lap_does_not_depend_on_the_others(attacker: SessionResult) -> None:
    shorter = session(load_driver("attacker"), 5, "technical", seed=42)
    assert shorter.laps == attacker.laps[:5]


def test_another_seed_gives_another_session(attacker: SessionResult) -> None:
    other = session(load_driver("attacker"), 5, "technical", seed=43)
    assert all(
        a.lap_time_s != b.lap_time_s for a, b in zip(other.laps, attacker.laps, strict=False)
    )
    assert other.session_id != attacker.session_id


def test_the_global_generator_is_left_alone() -> None:
    np.random.seed(5)  # noqa: NPY002
    expected = np.random.random()  # noqa: NPY002
    np.random.seed(5)  # noqa: NPY002
    session(load_driver("erratic"), 2)
    assert np.random.random() == expected  # noqa: NPY002


def test_the_default_seed_is_the_one_of_the_driver() -> None:
    driver = load_driver("erratic")
    assert session(driver, 2).laps == session(driver, 2, seed=driver.seed).laps


# Statistics and telemetry ---------------------------------------------------------------------


def test_statistics(attacker: SessionResult) -> None:
    times = np.array([lap.lap_time_s for lap in attacker.laps if lap.valid])
    statistics = attacker.statistics()
    assert statistics["laps"] == 12
    assert statistics["valid_laps"] == len(times) > 5
    assert statistics["best_s"] == times.min() == attacker.best_lap.lap_time_s
    assert statistics["mean_s"] == pytest.approx(times.mean()) == attacker.mean_lap_time_s
    assert statistics["median_s"] == pytest.approx(np.median(times))
    assert statistics["std_s"] == pytest.approx(times.std(ddof=1))
    assert sum(statistics["distribution"]["counts"]) == len(times)
    assert statistics["quantiles_s"]["0.05"] <= statistics["quantiles_s"]["0.95"]
    assert statistics["sum_of_best_sectors_s"] <= statistics["best_s"]
    for lap in attacker.valid_laps:
        assert sum(lap.sector_times_s) == pytest.approx(lap.lap_time_s)


def test_telemetry_is_the_one_of_the_lap(attacker: SessionResult) -> None:
    for lap in attacker.valid_laps[:3]:
        data = attacker.telemetry(lap.number)
        assert list(data) == [channel.name for channel in DRIVER_CHANNELS]
        assert data["time_s"][0] == 0
        assert data["time_s"][-1] == lap.lap_time_s
        assert np.diff(data["time_s"])[:-1] == pytest.approx(SAMPLING_S)
        assert data["speed_mps"].max() <= lap.max_speed_mps + 1e-9
        assert data["track_distance_m"][[0, -1]] == pytest.approx(
            [0, attacker.reference.track.length_m], abs=1e-6
        )
    with pytest.raises(ConfigurationError, match="13"):
        attacker.telemetry(13)


def test_the_car_never_exceeds_its_grip(attacker: SessionResult) -> None:
    """Even when the driver asks for more. The samples lie between the steps: hence 1 %."""
    for lap in attacker.laps:
        data = attacker.telemetry(lap.number)
        assert data["grip_usage"].max() < 1.01
        assert data["throttle"].min() >= 0
        assert data["brake"].max() <= 1
        assert not ((data["throttle"] > 0) & (data["brake"] > 0)).any()
        assert data["grip_margin"] == pytest.approx(1 - data["grip_usage"])


def test_the_positions_agree_with_the_speeds(attacker: SessionResult) -> None:
    """The path drawn by the coordinates is as long as the speed says, line deviations included."""
    lap = max(attacker.valid_laps, key=lambda lap: lap.rms_deviation_m)
    data = attacker.telemetry(lap.number)
    drawn = np.hypot(np.diff(data["x_m"]), np.diff(data["y_m"])).sum()
    time, speed = data["time_s"], data["speed_mps"]
    travelled = (0.5 * (speed[1:] + speed[:-1]) * np.diff(time)).sum()
    assert drawn == pytest.approx(travelled, rel=1e-3)
    gap = np.hypot(data["x_m"] - data["reference_x_m"], data["y_m"] - data["reference_y_m"])
    assert gap == pytest.approx(np.abs(data["line_deviation_m"]), abs=1e-9)


def test_a_driver_can_follow_a_trajectory() -> None:
    line = constant_offset(load_track("oval"), 2.0)
    result = simulate_session(load_vehicle("club_sport"), line, load_driver("cautious"), 2)
    data = result.telemetry(1)
    assert np.median(data["lateral_offset_m"]) == pytest.approx(2.0, abs=0.2)
    assert result.summary()["trajectory"]["method"] == "constant"


def test_session_export(attacker: SessionResult, tmp_path: Path) -> None:
    attacker.export(tmp_path)
    data = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    assert data["session_id"] == attacker.session_id
    assert data["driver"] == attacker.driver.to_dict()
    assert data["seed"] == 42
    with (tmp_path / "laps.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [int(row["lap"]) for row in rows] == list(range(1, 13))
    assert float(rows[0]["lap_time_s"]) == pytest.approx(attacker.laps[0].lap_time_s, abs=1e-6)
    with (tmp_path / "events.csv").open(encoding="utf-8", newline="") as file:
        assert len(list(csv.DictReader(file))) == sum(len(lap.events) for lap in attacker.laps)
    best = attacker.best_lap.number
    assert [path.name for path in tmp_path.glob("lap_*.csv")] == [f"lap_{best:03d}.csv"]
    with pytest.raises(ConfigurationError, match="telemetry"):
        attacker.export(tmp_path, telemetry="some")  # type: ignore[arg-type]


def test_results_can_be_sent_to_another_process() -> None:
    """Users compute many cases in parallel. Nothing in a result may then be a local function."""
    line = constant_offset(load_track("oval"), 1.0)
    result = simulate_session(load_vehicle("club_sport"), line, load_driver("erratic"), 2)
    copy = pickle.loads(pickle.dumps(result))  # noqa: S301
    assert copy.laps == result.laps
    assert copy.session_id == result.session_id
    assert copy.telemetry(2)["x_m"].tolist() == result.telemetry(2)["x_m"].tolist()
