"""Several cars on the same clock. Without interactions, each must drive as if it were alone."""

from __future__ import annotations

import csv
import dataclasses
import itertools
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from chrono import (
    Environment,
    SessionResult,
    SimulationSettings,
    load_driver,
    load_track,
    load_vehicle,
)
from chrono.analysis import analyze_session
from chrono.core.errors import ConfigurationError, ExportError
from chrono.diagnostics import diagnose_session
from chrono.drivers import CarStatus, DrivenCar
from chrono.drivers.plan import DrivingPlan, LapIntention
from chrono.drivers.session import lap_generator, split_lap
from chrono.engineer import engineer_report
from chrono.multicar import (
    MULTICAR_CHANNELS,
    CarEntry,
    CarResult,
    MultiCarResult,
    MultiCarSimulation,
    TrackFrame,
    read_multicar,
    simulate_together,
)
from chrono.tracks.layout import track_layout
from chrono.trajectories import constant_offset

DRIVERS = ("cautious", "attacker", "erratic", "reference")
CARS = ("touring_race", "prototype", "club_sport", "touring_race")


def entries(count: int, track: str = "technical") -> list[CarEntry]:
    """Different cars, drivers, lines and seeds."""
    path = load_track(track)
    lines = (path, constant_offset(path, 1.5), path, constant_offset(path, -1.0))
    return [
        CarEntry(load_vehicle(CARS[i]), lines[i], load_driver(DRIVERS[i]), seed=10 + i)
        for i in range(count)
    ]


def drive_alone(entry: CarEntry, laps: int) -> DrivenCar:
    """The car without any orchestrator: its own loop, its own clock."""
    seed = entry.seed if entry.seed is not None else entry.driver.seed
    plan = DrivingPlan(entry.vehicle, entry.path, entry.driver, Environment(), SimulationSettings())

    def renew(lap: int, previous: LapIntention) -> LapIntention:
        return plan.intend(lap_generator(seed, lap), previous)

    car = DrivenCar(
        plan,
        plan.intend(lap_generator(seed, 1)),
        time_step_s=0.01,
        sectors=split_lap(plan, None)[0],
        laps=laps,
        renew=renew,
    )
    while car.status is CarStatus.RUNNING:
        car.step()
    return car


def same(one: CarResult, two: CarResult) -> None:
    """Exactly the same laps and the same positions, up to the start delay."""
    assert one.run_id == two.run_id
    assert one.status is two.status
    assert [lap.lap_time_s for lap in one.laps] == [lap.lap_time_s for lap in two.laps]
    assert one.laps == two.laps
    for field in dataclasses.fields(one.positions):
        if field.name != "time_s":
            a, b = getattr(one.positions, field.name), getattr(two.positions, field.name)
            assert np.array_equal(a, b), field.name


# Equivalence --------------------------------------------------------------------------------------


@pytest.mark.parametrize("count", [1, 2, 4])
def test_together_or_apart(count: int) -> None:
    grid = entries(count)
    together = simulate_together(grid, laps=2)
    assert [car.id for car in together.cars] == list(DRIVERS[:count])
    for entry, car in zip(grid, together.cars, strict=True):
        same(car, simulate_together([entry], laps=2).cars[0])
        # And without the orchestrator.
        alone = drive_alone(entry, 2)
        assert [lap.lap_time_s for lap in car.laps] == [drive.lap_time_s for drive in alone.drives]
        assert [lap.events for lap in car.laps] == [drive.events for drive in alone.drives]
        assert car.positions.driven_m[-1] == alone.driven_m


def test_identical_cars_share_their_preparation(monkeypatch: pytest.MonkeyPatch) -> None:
    """The plan depends on the parameters of the car, not on the file being read once or twice."""
    prepared = []

    def plan(*arguments: Any) -> DrivingPlan:
        prepared.append(arguments[0].id)
        return DrivingPlan(*arguments)

    monkeypatch.setattr("chrono.multicar.simulation.DrivingPlan", plan)
    track, driver = load_track("oval"), load_driver("cautious")
    other = load_vehicle("club_sport").with_overrides({"mass_kg": 1000.0})
    cars = [load_vehicle("club_sport"), load_vehicle("club_sport"), other]
    MultiCarSimulation([CarEntry(car, track, driver, seed=i) for i, car in enumerate(cars)])
    assert len(prepared) == 2


def test_the_order_and_the_delays_change_nothing() -> None:
    first, second = entries(2)
    late = dataclasses.replace(second, start_delay_s=3.4)
    one, two = simulate_together([first, late], laps=2), simulate_together([second, first], laps=2)
    same(one.car("cautious"), two.car("cautious"))
    delayed, prompt = one.car("attacker"), two.car("attacker")
    same(delayed, prompt)
    assert delayed.positions.time_s[0] == pytest.approx(3.4)
    starts = np.array(delayed.lap_starts_s) - np.array(prompt.lap_starts_s)
    assert starts == pytest.approx([3.4, 3.4])


def test_the_first_lap_is_the_one_of_a_session(driven: Callable[..., SessionResult]) -> None:
    session = driven("touring_race", "technical", "cautious", 1)
    entry = CarEntry(load_vehicle("touring_race"), load_track("technical"), load_driver("cautious"))
    car = simulate_together([dataclasses.replace(entry, seed=3)]).cars[0]
    assert car.laps == session.laps


# Clock, laps and stops ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def race() -> MultiCarResult:
    return simulate_together(entries(3), laps=3, telemetry=True)


def test_laps_follow_one_another(race: MultiCarResult) -> None:
    for car in race.cars:
        assert car.completed_laps == 3
        for (start, lap), after in zip(
            itertools.pairwise(car.lap_starts_s), car.laps[1:], strict=True
        ):
            previous = car.laps[after.number - 2]
            assert lap - start == pytest.approx(previous.lap_time_s)
        assert car.total_time_s == pytest.approx(sum(lap.lap_time_s or 0 for lap in car.laps))
        place = car.positions
        assert set(np.unique(place.lap)) == {1, 2, 3}
        # No jump on the start line, neither in progress nor in speed.
        assert np.abs(np.diff(place.progress_m)).max() < 0.1 * place.speed_mps.max() * 1.05
        assert np.abs(np.diff(place.speed_mps)).max() < 40.0 * 0.1
        assert (np.diff(place.driven_m) > 0).all()
        assert place.progress_m[-1] == pytest.approx(3 * race.track.length_m, abs=1.0)


def test_the_laps_begin_where_the_cars_cross_the_line(race: MultiCarResult) -> None:
    for car in race.cars:
        crossings = car.time_at(race.track.length_m * np.arange(3))
        # The line is crossed along the path of the car: the sampling is 0.1 s.
        assert crossings == pytest.approx(car.lap_starts_s, abs=0.02)
    assert np.isnan(race.cars[0].time_at(1e6))


def test_a_common_timestamp(race: MultiCarResult) -> None:
    times = [set(np.round(car.positions.time_s[:-1], 9)) for car in race.cars]
    assert times[0] & times[1] & times[2]
    for car in race.cars:
        assert np.diff(car.positions.time_s[:-1]) == pytest.approx(0.1)


def test_an_early_stop_can_be_resumed() -> None:
    grid = entries(2)
    whole = simulate_together(grid, laps=2)
    simulation = MultiCarSimulation(grid, laps=2)
    partial = simulation.run(until_s=40.0)
    assert partial.clock_s == 40.0
    assert simulation.running
    for car in partial.cars:
        assert car.status is CarStatus.RUNNING
        assert car.laps == ()
        assert car.finish_s is None
        assert car.positions.time_s[-1] == 40.0
    resumed = simulation.run()
    assert not simulation.running
    for one, two in zip(whole.cars, resumed.cars, strict=True):
        assert one.laps == two.laps
    done = simulation.clock_s
    simulation.run()
    assert simulation.clock_s == done


def test_stopping_before_a_delayed_start() -> None:
    first, second = entries(2)
    late = dataclasses.replace(second, start_delay_s=20.0)
    simulation = MultiCarSimulation([first, late])
    result = simulation.run(until_s=10.0)
    assert result.progress_order() == ("cautious",)
    waiting = result.car("attacker")
    assert len(waiting.positions.time_s) == 0
    assert waiting.progress_at(5.0) is None
    states = simulation.states()
    assert states[0].status is CarStatus.RUNNING
    assert states[1].status is None
    assert states[1].driven_m == 0.0


def test_an_invalid_lap_does_not_stop_the_others() -> None:
    wild = dataclasses.replace(
        load_driver("erratic"), id="wild", lateral_precision_m=1.0, mistake_probability=0.4
    )
    car, track = load_vehicle("touring_race"), load_track("technical")
    calm = CarEntry(car, track, load_driver("reference"))
    result = simulate_together([CarEntry(car, track, wild, seed=5), calm], laps=3)
    first, second = result.cars
    assert any(not lap.valid for lap in first.laps)
    same(second, simulate_together([calm], laps=3).cars[0])


def test_a_car_that_gives_up() -> None:
    lost = dataclasses.replace(
        load_driver("erratic"),
        id="lost",
        braking_bias_s=0.5,
        mistake_probability=1.0,
        mistake_delay_s=1.0,
    )
    car, track = load_vehicle("prototype"), load_track("fast")
    result = simulate_together(
        [CarEntry(car, track, lost), CarEntry(car, track, load_driver("reference"))], 2
    )
    first, second = result.cars
    assert first.status is CarStatus.RETIRED
    assert first.finish_s is None
    assert not first.laps[-1].completed
    assert second.status is CarStatus.FINISHED
    assert result.progress_order() == ("reference", "lost")


# Common frame -------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["oval", "technical", "fast"])
def test_the_frame_finds_back_any_point(name: str) -> None:
    track = load_track(name)
    frame = TrackFrame(track)
    generator = np.random.default_rng(1)
    position = generator.uniform(-track.length_m, 3 * track.length_m, 400)
    lateral = generator.uniform(-6.0, 6.0, 400)
    x, y = frame.point(position, lateral)
    found, aside = frame.locate(x, y, position + generator.uniform(-8.0, 8.0, 400))
    assert found == pytest.approx(position, abs=1e-6)
    assert aside == pytest.approx(lateral, abs=1e-6)
    # The centerline of the frame is the one of the track.
    mesh = track.mesh(3.7)
    x, y = frame.point(mesh.distance_m)
    assert np.hypot(x - mesh.x_m, y - mesh.y_m).max() < 1e-3


def test_two_lines_side_by_side_have_the_same_position() -> None:
    """The distance along each line differs; the longitudinal position does not."""
    track, car, driver = load_track("oval"), load_vehicle("club_sport"), load_driver("reference")
    lines = [constant_offset(track, offset) for offset in (3.0, -3.0)]
    result = simulate_together(
        [CarEntry(car, line, driver, id=name) for line, name in zip(lines, "ab", strict=True)]
    )
    for car_, offset in zip(result.cars, (3.0, -3.0), strict=True):
        place = car_.positions
        assert np.abs(place.lateral_offset_m - offset).max() < 0.02
        # A lap of the line, whatever its length, is a lap of the track.
        begin, end = np.interp(
            [car_.lap_starts_s[0], car_.finish_s or 0.0], place.time_s, place.progress_m
        )
        assert end - begin == pytest.approx(track.length_m, abs=0.05)
        driven = np.interp(
            [car_.lap_starts_s[0], car_.finish_s or 0.0], place.time_s, place.driven_m
        )
        assert driven[1] - driven[0] == pytest.approx(car_.path.length_m, rel=1e-3)
    assert abs(lines[0].length_m - lines[1].length_m) > 30.0


def test_the_state_of_the_cars(race: MultiCarResult) -> None:
    simulation = MultiCarSimulation(entries(3), laps=3)
    simulation.run(until_s=50.0)
    frame = TrackFrame(race.track)
    for state, car in zip(simulation.states(), race.cars, strict=True):
        assert (state.car, state.time_s, state.status) == (car.id, 50.0, CarStatus.RUNNING)
        assert state.progress_m == pytest.approx(car.progress_at(50.0), abs=1e-6)
        x, y = frame.point(np.array(state.track_distance_m), state.lateral_offset_m)
        assert (float(x), float(y)) == pytest.approx((state.x_m, state.y_m), abs=1e-6)
        assert state.speed_mps > 0.0
        assert state.lap in (1, 2)


def test_leading_is_not_being_further_along_the_track(race: MultiCarResult) -> None:
    fast, slow = "attacker", "club"
    grid = [
        CarEntry(load_vehicle("prototype"), load_track("oval"), load_driver("attacker")),
        CarEntry(load_vehicle("club_sport"), load_track("oval"), load_driver("cautious"), id=slow),
    ]
    result = simulate_together(grid, laps=4)
    lapped = [
        time
        for time in np.arange(5.0, 100.0, 0.5).tolist()
        if [name for name, _ in result.spatial_order(time)][-1:] == [slow]
    ]
    # The slow car is sometimes further along the lap, but it never leads.
    assert lapped
    for time in lapped:
        assert result.progress_order(time)[0] == fast
    assert result.progress_order() == (fast, slow)
    gap = result.gap_s(fast, slow, np.array([0.0, 1600.0, 3200.0]))
    assert (np.diff(gap) > 0).all()
    assert race.progress_order(-1.0) == ()


# From the simulation to the analyses --------------------------------------------------------------


def test_the_laps_in_a_row_can_be_analysed(race: MultiCarResult) -> None:
    session = race.session("cautious")
    assert not session.independent
    analysis = analyze_session(session, "engine")
    assert analysis.block == 2
    assert analysis.lap_times is not None
    assert analysis.lap_times.count == len(session.valid_laps)
    for lap in session.laps:
        assert session.trace(lap.number).lap_time_s == pytest.approx(lap.lap_time_s)
    assert diagnose_session(session).gap_s > 0
    assert "preuves" not in engineer_report(session).markdown()[:20]
    light = simulate_together(entries(1), laps=1).session("cautious")
    assert not light.has_trace(1)


def test_the_export(race: MultiCarResult, tmp_path: Path) -> None:
    race.export(tmp_path)
    data = json.loads((tmp_path / "multicar.json").read_text(encoding="utf-8"))
    assert (data["format"], data["version"]) == ("chrono-multicar", "1.1.0")
    assert data["interactions"] is False
    assert [car["id"] for car in data["cars"]] == [car.id for car in race.cars]
    with (tmp_path / "positions.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert list(rows[0]) == [channel.name for channel in MULTICAR_CHANNELS]
    assert len(rows) == sum(len(car.positions.time_s) for car in race.cars)
    times = [float(row["time_s"]) for row in rows]
    assert times == sorted(times)
    with (tmp_path / "laps.csv").open(encoding="utf-8", newline="") as file:
        laps = list(csv.DictReader(file))
    assert len(laps) == 9
    assert float(laps[0]["lap_time_s"]) == pytest.approx(race.cars[0].laps[0].lap_time_s, abs=1e-6)
    with (tmp_path / "events.csv").open(encoding="utf-8", newline="") as file:
        errors = list(csv.DictReader(file))
    assert errors
    layout = track_layout(race.track)
    for row in errors:
        corner = layout.corner_at(float(row["distance_m"]))
        assert row["track_corner"] == (str(corner.number) if corner else "")
    read = read_multicar(tmp_path)
    assert read.summary["progress_order"] == list(race.progress_order())
    positions = read.positions()
    assert list(positions) == [channel.name for channel in MULTICAR_CHANNELS]
    own = positions["car"] == "attacker"
    assert positions["heading_rad"][own] == pytest.approx(
        race.car("attacker").positions.heading_rad
    )
    (tmp_path / "file").write_text("", encoding="utf-8")
    with pytest.raises(ExportError):
        race.export(tmp_path / "file")


def test_the_heading_follows_the_movement(race: MultiCarResult) -> None:
    for car in race.cars:
        place = car.positions
        dx, dy = np.gradient(place.x_m), np.gradient(place.y_m)
        moving = np.hypot(dx, dy) > 0.5
        error = np.angle(np.exp(1j * (np.arctan2(dy, dx) - place.heading_rad)))
        assert np.abs(error[moving][1:-1]).max() < 0.1


# Refusals -----------------------------------------------------------------------------------------


def test_what_cannot_be_simulated() -> None:
    one, two = entries(2)
    with pytest.raises(ConfigurationError, match="interactions"):
        MultiCarSimulation([one, two], interactions=True)
    with pytest.raises(ConfigurationError, match="au moins une voiture"):
        MultiCarSimulation([])
    with pytest.raises(ConfigurationError, match="circuits différents"):
        MultiCarSimulation([one, dataclasses.replace(two, path=load_track("oval"))])
    with pytest.raises(ConfigurationError, match="en double"):
        MultiCarSimulation([dataclasses.replace(car, id="a") for car in (one, two)])
    with pytest.raises(ConfigurationError, match="identifiant"):
        MultiCarSimulation([dataclasses.replace(one, id="Voiture 1")])
    with pytest.raises(ConfigurationError, match=r"pas de 0\.01 s"):
        MultiCarSimulation([dataclasses.replace(one, start_delay_s=0.015)])
    with pytest.raises(ConfigurationError, match="sampling_s"):
        MultiCarSimulation([one], sampling_s=0.0)
    with pytest.raises(ConfigurationError, match="laps"):
        MultiCarSimulation([one], laps=1.5)  # type: ignore[arg-type]
    result = MultiCarSimulation([one, one]).run(until_s=1.0)
    assert [car.id for car in result.cars] == ["cautious", "cautious_2"]
    with pytest.raises(ConfigurationError, match="absente"):
        result.car("inconnue")
    with pytest.raises(ConfigurationError, match="aucun tour terminé"):
        result.session("cautious")
