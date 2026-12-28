"""Physics of the races: standing start, wake, and a car that nobody disturbs."""

from __future__ import annotations

import numpy as np
import pytest

from chrono import RaceSettings, RaceSimulation, load_vehicle
from chrono.physics import VehicleDynamics
from chrono.racing import GridSettings, Slipstream
from chrono.racing.control import RaceControl
from chrono.racing.scenarios import (
    START_TOLERANCE,
    WAKE_TOLERANCE,
    run_scenarios,
    start_ratio,
    wake_error,
)
from chrono.tracks.loader import track_from_dict
from chrono.vehicles import Vehicle

CALM = "racer_steady"


def one_column(spacing_m: float = 8.0, **options: object) -> RaceSettings:
    grid = GridSettings(columns=1, spacing_m=spacing_m)
    return RaceSettings(grid=grid, **options)  # type: ignore[arg-type]


# A car that nobody disturbs -----------------------------------------------------------------------


def test_a_car_of_the_races_drives_the_laps_of_the_other_simulations() -> None:
    checks = run_scenarios(["regression"])
    assert len(checks) == 3
    assert all(check.passed for check in checks), checks


def test_a_car_far_from_the_others_drives_as_if_it_were_alone() -> None:
    """Two cars that are never close, and the same race with each of them alone, bit for bit."""
    race = RaceSimulation("fast", 1, seed=3, settings=one_column(100.0))
    race.add_entry("prototype", CALM, 1)
    race.add_entry("club_sport", CALM, 2)
    together = race.run()
    for name in ("car01", "car02"):
        alone = together.alone(name)
        assert alone.names == (name,)
        assert alone.lap_times_s(name) == together.lap_times_s(name)
        for channel in ("time_s", "progress_m", "lateral_offset_m", "speed_mps"):
            a, b = together.positions(name)[channel], alone.positions(name)[channel]
            assert np.array_equal(a, b)
        assert together.traffic(name)[0].kind.value == "free"


# Standing start -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("track", "car"),
    [("technical", "touring_race"), ("oval", "prototype"), ("fast", "club_sport")],
)
def test_a_perfect_start_is_close_to_the_ideal_one(track: str, car: str) -> None:
    ratio = start_ratio(track, car)
    assert 0.0 <= ratio - 1.0 <= START_TOLERANCE


def test_a_standing_start_respects_the_limits_of_the_car() -> None:
    settings = RaceSettings(sampling_s=0.01, slipstream=Slipstream(enabled=False))
    race = RaceSimulation("technical", 1, seed=5, settings=settings)
    for number, car in enumerate(("touring_race", "prototype", "club_sport", "touring_race"), 1):
        race.add_entry(car, "racer_bold", number)
    result = race.run()
    slots = {f"car{k:02d}": slot for k, slot in enumerate(race.grid(), start=1)}
    for name, car in zip(result.names, result.cars.cars, strict=True):
        place, slot = result.positions(name), slots[name]
        reaction = result.reactions_s[result.rank(name)]
        waiting = place["time_s"] <= reaction
        assert waiting.sum() >= 10
        # The car does not move before its driver reacts, then leaves its slot from rest.
        assert not place["speed_mps"][waiting].any()
        assert np.ptp(place["progress_m"][waiting]) == 0.0
        assert place["progress_m"][0] == pytest.approx(slot.distance_m, abs=1e-9)
        assert place["lateral_offset_m"][0] == pytest.approx(slot.lateral_m, abs=1e-9)
        assert (place["x_m"][0], place["y_m"][0]) == pytest.approx((slot.x_m, slot.y_m), abs=0.02)
        assert set(place["state"][waiting][:-1].tolist()) == {"grid"}
        # On the straight, the engine and the tyres bound the acceleration at every instant, from
        # the speed that the car had just before.
        dynamics = car.plan.dynamics
        straight = place["progress_m"] < 150.0
        speeds = place["speed_mps"][straight]
        found = place["acceleration_mps2"][straight][1:]
        bounds = [dynamics.max_acceleration(max(0.25, v * v), 0.0) for v in speeds[:-1].tolist()]
        assert (found <= np.array(bounds) + 1e-6).all()
        assert found.max() > 0.9 * bounds[0]
        # The speed only comes from the acceleration: no jump from the speeds of a flying lap.
        assert np.abs(np.diff(speeds) - found * 0.01).max() < 1e-6


def test_the_reactions_order_the_starts() -> None:
    race = RaceSimulation("technical", 1, seed=8)
    for number in range(1, 7):
        race.add_entry("touring_race", CALM, number)
    result = race.run()
    moves = {e.cars[0]: e.time_s for e in result.events if e.type.value == "start_reaction"}
    expected = dict(zip(result.names, result.reactions_s, strict=True))
    assert len(set(expected.values())) == 6
    for name, reaction in expected.items():
        assert reaction - 1e-9 <= moves[name] <= reaction + 0.015
    assert race.run().reactions_s == result.reactions_s


# Wake ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("share", [1.0, 0.85, 0.7])
def test_the_speed_in_a_wake_is_the_one_of_a_reduced_drag(share: float) -> None:
    error, top = wake_error(share)
    assert error <= WAKE_TOLERANCE
    alone = wake_error(1.0)[1]
    assert top > alone if share < 1.0 else top == alone


def straights(length_m: float) -> dict[str, object]:
    bend = {"type": "corner", "radius_m": 200.0, "angle_deg": 180.0}
    return {
        "id": "straights",
        "name": "Lignes droites",
        "width_m": 12.0,
        "segments": [{"type": "straight", "length_m": length_m}, bend] * 2,
    }


def follow(settings: RaceSettings, seconds: float) -> tuple[RaceControl, list[tuple[float, ...]]]:
    """Two identical cars on a long straight. Return the states of the second one.

    Its driver accepts to follow closer: the first one does not hold him back at once.
    """
    race = RaceSimulation(track_from_dict(straights(3000.0)), 1, seed=2, settings=settings)
    race.add_entry("touring_race", CALM, 1)
    race.add_entry("touring_race", "racer_bold", 2)
    simulation, control = race.prepare()
    first, second = control.cars
    rows = []
    while simulation.clock_s < seconds:
        before = second.speed
        gap = first.path_position_m - second.path_position_m - 4.65
        offset = first.deviation - second.deviation
        simulation.step()
        rows.append((before, second.acceleration, gap, offset, second.drag_share))
    return control, rows


def test_the_wake_enters_the_equation_of_motion() -> None:
    """The acceleration of the car behind, against the forces written by hand."""
    wake = Slipstream(reduction=0.4)
    control, rows = follow(one_column(40.0, overtaking=False, slipstream=wake), 24.0)
    speed, acceleration, gap, offset, share = np.array(rows).T
    car = load_vehicle("touring_race")
    alone = VehicleDynamics(car)
    helped = share < 0.95
    assert helped.sum() > 500
    # The share comes from the gap and from the distance between the lines, nothing else.
    expected = [wake.drag_share(float(x), float(y), 1.95) for x, y in zip(gap, offset, strict=True)]
    assert share == pytest.approx(expected, abs=1e-12)
    # Where the engine is the only limit, the gain is the drag removed divided by the mass.
    drag = 0.5 * 1.225 * car.aerodynamics.frontal_area_m2 * car.aerodynamics.drag_coefficient
    dynamics = control.cars[1].plan.dynamics
    free = np.array([dynamics.max_acceleration(v * v, 0.0) for v in speed[helped].tolist()])
    gain = (1.0 - share[helped]) * drag * speed[helped] ** 2 / alone.mass_kg
    missing = free + gain - acceleration[helped]
    assert missing.min() >= -1e-6
    # The driver uses all of it until he comes close enough to follow the other car.
    full = missing < 1e-3
    assert full.sum() > 300
    assert gain[full].max() > 0.2


def test_without_any_wake_the_car_behind_gains_nothing() -> None:
    settings = one_column(40.0, overtaking=False, slipstream=Slipstream(enabled=False))
    _, rows = follow(settings, 24.0)
    assert {row[4] for row in rows} == {1.0}
    helped = follow(one_column(40.0, overtaking=False), 24.0)[1]
    # The wake brings the second car closer at the end of the straight.
    assert helped[-1][2] < rows[-1][2] - 1.0


@pytest.mark.parametrize("seed", range(3))
def test_the_top_speed_grows_with_the_drag_removed(seed: int) -> None:
    generator = np.random.default_rng(seed)
    base = load_vehicle(("touring_race", "prototype", "club_sport")[seed])
    for _ in range(5):
        drag = float(generator.uniform(0.3, 0.9))
        tops = []
        for share in (1.0, 0.9, 0.7):
            car: Vehicle = base.with_overrides({"aerodynamics.drag_coefficient": drag * share})
            tops.append(VehicleDynamics(car).top_speed_mps)
        assert tops == sorted(tops)
        if tops[-1] < VehicleDynamics(base).powertrain.maximum_speed_mps:
            assert tops[0] < tops[1] < tops[2]


# Time steps ---------------------------------------------------------------------------------------


def test_the_time_step_barely_changes_a_race() -> None:
    times = []
    for step in (0.005, 0.01, 0.02):
        race = RaceSimulation("technical", 2, seed=4, settings=one_column(time_step_s=step))
        for number in range(1, 5):
            race.add_entry("touring_race", CALM, number)
        result = race.run()
        assert not result.contacts
        assert [line.number for line in result.classification] == [1, 2, 3, 4]
        times.append([line.total_time_s for line in result.classification])
    # The drivers draw the same things and see the same gaps: a few hundredths of a second.
    assert np.abs(np.array(times[0]) - times[1]).max() < 0.15
    assert np.abs(np.array(times[2]) - times[1]).max() < 0.15
