"""Races from the grid to the flag: order, manoeuvres, rules, and results that can be repeated."""

from __future__ import annotations

import dataclasses
import itertools
import math
from collections import Counter
from typing import Any

import numpy as np
import pytest

from chrono import RaceResult, RaceSettings, RaceSimulation, load_driver, load_race, load_track
from chrono.core.errors import ConfigurationError, SolverError
from chrono.racing import (
    EventType,
    GridSettings,
    LapKind,
    Outcome,
    RaceRules,
    RaceStatus,
    SpanKind,
)
from chrono.racing import control as control_module
from chrono.racing import tactics as tactics_module
from chrono.racing.lines import CLEARANCE_M
from chrono.racing.overtaking import Foresight
from chrono.racing.scenarios import SCENARIOS, run_scenarios
from chrono.racing.traffic import Limit
from chrono.tracks.layout import track_layout
from chrono.tracks.loader import track_from_dict

shared = pytest.mark.xdist_group("race")

RACERS = ("racer_steady", "racer_bold", "racer_patient", "racer_rookie")


def field(
    count: int, laps: int = 1, *, track: str = "technical", seed: int = 1, **settings: object
) -> RaceSimulation:
    """Cars of three kinds, the slow ones ahead of the fast ones."""
    race = RaceSimulation(track, laps, seed, settings=RaceSettings(**settings))  # type: ignore[arg-type]
    cars = ("club_sport", "touring_race", "prototype")
    for k in range(count):
        race.add_entry(cars[k % 3], RACERS[k % 4], k + 1)
    return race


def duel(track: str = "fast", laps: int = 1, **settings: object) -> RaceSimulation:
    """A fast car that starts just behind a slow one, in a single column."""
    options = RaceSettings(grid=GridSettings(columns=1), **settings)  # type: ignore[arg-type]
    race = RaceSimulation(track, laps, 13, settings=options)
    race.add_entry("club_sport", "racer_steady", 1)
    race.add_entry("touring_race", "racer_steady", 2)
    return race


# Same race, same result ---------------------------------------------------------------------------


def test_the_same_race_gives_the_same_bits_whatever_the_order_of_the_entries() -> None:
    reference = field(5)
    first = reference.run()
    np.random.seed(0)  # noqa: NPY002 - the global generator must not matter
    np.random.random(1000)  # noqa: NPY002
    assert reference.run().digest == first.digest
    shuffled = RaceSimulation("technical", 1, 1)
    entries = list(enumerate(reference.entries, start=1))
    for place, entry in (entries[k] for k in (3, 0, 4, 2, 1)):
        shuffled.add_entry(entry.vehicle, entry.driver, entry.number, grid=place)
    assert shuffled.race_id == reference.race_id
    other = shuffled.run()
    assert other.digest == first.digest
    assert other.classification == first.classification
    assert other.events == first.events
    # Another seed gives other reactions, and another race.
    again = field(5, seed=2)
    assert again.race_id != reference.race_id
    assert again.run().digest != first.digest


def test_the_draws_of_a_car_only_depend_on_its_number_and_on_the_seed() -> None:
    race = field(3)
    seeds = [race.car_seed(number) for number in range(200)]
    assert len(set(seeds)) == 200
    assert field(9).car_seed(2) == race.car_seed(2)
    assert field(3, seed=2).car_seed(2) != race.car_seed(2)


def test_the_name_of_the_track_plays_no_part() -> None:
    source = dict(load_track("fast").source) | {"id": "autre", "name": "Autre nom"}
    named = duel()
    renamed = RaceSimulation(track_from_dict(source), 1, 13, settings=named.settings)
    for entry in named.entries:
        renamed.add_entry(entry.vehicle, entry.driver, entry.number)
    assert renamed.race_id == named.race_id
    assert renamed.run().digest == named.run().digest


@pytest.mark.parametrize("period", [0.02, 0.05, 0.2])
def test_the_period_of_the_decisions_does_not_make_the_race(period: float) -> None:
    usual, other = duel().run(), duel(decision_period_s=period).run()
    assert not other.contacts
    assert [a.outcome for a in other.attempts] == [a.outcome for a in usual.attempts]
    order = [line.number for line in usual.classification]
    assert [line.number for line in other.classification] == order == [2, 1]
    for a, b in zip(usual.classification, other.classification, strict=True):
        assert a.total_time_s == pytest.approx(b.total_time_s, abs=0.5)


# Traffic ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("dt", [0.01, 0.02])
@pytest.mark.parametrize(("track", "seed"), [("technical", 7), ("oval", 3)])
def test_a_field_never_touches(track: str, seed: int, dt: float) -> None:
    """Two columns that converge, a slow first corner, fast cars behind slow ones, and the line."""
    result = field(10, track=track, seed=seed, time_step_s=dt).run()
    assert result.contacts == ()
    assert result.closest is not None
    # Side by side, the lines leave a minimum: the search for the closest cars agrees.
    assert result.closest[0] >= CLEARANCE_M - 0.02
    assert result.statistics["contacts"] == 0
    assert all(line.status is not RaceStatus.RUNNING for line in result.classification)


def test_a_queue_keeps_its_order_and_its_distances() -> None:
    race = RaceSimulation("technical", 2, 2, settings=RaceSettings(overtaking=False))
    for number in range(1, 9):
        race.add_entry("touring_race", RACERS[number % 4], number)
    result = race.run()
    assert all(line.status is RaceStatus.FINISHED for line in result.classification)
    assert not result.attempts
    assert not result.contacts
    # Once the field is in single file, everybody stays there.
    orders = {
        tuple(line.car for line in lines)
        for time, lines in result.history
        if time > 60.0 and all(line.status is RaceStatus.RUNNING for line in lines)
    }
    assert len(orders) == 1
    # Until the first car reaches the flag.
    times = np.arange(70.0, result.classification[0].total_time_s or 0.0, 0.1)
    assert len(times) > 500
    order = next(iter(orders))
    places = {
        name: np.interp(times, p["time_s"], p["progress_m"])
        for name in order
        for p in (result.positions(name),)
    }
    speeds = {
        name: np.interp(times, p["time_s"], p["speed_mps"])
        for name in order
        for p in (result.positions(name),)
    }
    for ahead, behind in itertools.pairwise(order):
        craft = load_driver(
            next(line.driver for line in result.classification if line.car == behind)
        ).craft
        gap = places[ahead] - places[behind] - 4.65
        assert gap.min() > 0.5 * craft.minimum_gap_m
        # In time, a driver never comes much closer than the headway that he aims at.
        moving = speeds[behind] > 20.0
        headway = (gap - craft.minimum_gap_m)[moving] / speeds[behind][moving]
        assert np.quantile(headway, 0.05) > 0.6 * craft.following_time_s


def test_a_contact_is_reported_never_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rules of the traffic are removed: the cars drive into one another, and it shows."""

    def blind(*_: object, **__: object) -> Limit:
        return Limit(math.inf, False)

    monkeypatch.setattr(control_module, "following_limit", blind)
    result = duel(overtaking=False).run()
    assert result.contacts
    assert result.closest is not None
    assert result.closest[0] < 0.0
    first = next(event for event in result.events if event.type is EventType.CONTACT)
    assert set(first.cars) == {"car01", "car02"}
    assert first.data["depth_m"] > 0.0
    assert result.statistics["contacts"] == len(result.contacts)
    # Nobody was removed to hide it.
    assert all(line.status is RaceStatus.FINISHED for line in result.classification)


def test_an_emergency_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """A driver who only reacts when it is almost too late: the safety steps in, and it shows."""
    law = control_module.following_limit

    def asleep(*args: Any, **options: Any) -> Limit:
        found = law(*args, **options)
        return found if found.danger else Limit(math.inf, False)

    monkeypatch.setattr(control_module, "following_limit", asleep)
    result = duel(overtaking=False).run()
    warned = [event for event in result.events if event.type is EventType.SAFETY]
    assert warned
    assert warned[0].cars == ("car02", "car01")
    assert warned[0].data["gap_m"] > 0.0
    assert any(span.kind is SpanKind.DANGER for span in result.spans[1])
    assert result.traffic("car02")[0].danger_s > 0.0
    assert result.statistics["safety_braking"] == len(warned)


# Overtaking ---------------------------------------------------------------------------------------


def test_a_faster_car_passes_and_gains_its_place_afterwards() -> None:
    result = duel().run()
    (attempt,) = [a for a in result.attempts if a.outcome is Outcome.SUCCESS]
    assert (attempt.attacker, attempt.target, attempt.reason) == (1, 0, "clear_ahead")
    assert attempt.attacker_speed_mps > 0.0
    assert attempt.level_s is not None
    assert attempt.ended_s is not None
    assert attempt.started_s < attempt.level_s <= attempt.ended_s
    # The place only changes once the car is clear ahead.
    (change,) = [e for e in result.events if e.type is EventType.POSITION_CHANGE]
    assert change.cars == ("car02", "car01")
    assert change.data == {"cause": "overtake", "to": 1, "attempt": attempt.id}
    assert attempt.level_s < change.time_s <= attempt.ended_s + 0.1
    a, b = (result.positions(name) for name in ("car02", "car01"))
    at = [float(np.interp(change.time_s, p["time_s"], p["progress_m"])) for p in (a, b)]
    assert at[0] - at[1] == pytest.approx(0.5 * (4.65 + 3.90), abs=0.8)
    # Side by side on two lines: the car moved over without a jump, at a moderate angle.
    aside = np.abs(np.diff(a["lateral_offset_m"]))
    assert aside.max() < 0.5
    level = int(np.searchsorted(a["time_s"], attempt.level_s))
    assert abs(a["lateral_offset_m"][level] - b["lateral_offset_m"][level]) > 2.0
    assert "attack" in a["state"].tolist()
    assert result.classification[0].overtakes == 1


def test_a_track_too_narrow_leaves_no_room_to_pass() -> None:
    """Same corners, same cars, 6 m of width: the fast car stays behind to the flag."""
    source = {key: value for key, value in load_track("fast").source.items() if key != "widths"}
    narrow = track_from_dict(source | {"id": "narrow", "width_m": 6.0})
    race = duel()
    other = RaceSimulation(narrow, 1, 13, settings=race.settings)
    for entry in race.entries:
        other.add_entry(entry.vehicle, entry.driver, entry.number)
    result = other.run()
    assert not result.attempts
    assert not result.contacts
    assert [line.number for line in result.classification] == [1, 2]
    lap = result.traffic("car02")[0]
    assert lap.kind is LapKind.HINDERED
    assert lap.held_s > 10.0


def test_identical_cars_do_not_pass_each_other() -> None:
    race = RaceSimulation("fast", 1, 6, settings=RaceSettings(grid=GridSettings(columns=1)))
    # A driver without any variation: nothing gives an advantage to one of the cars.
    same = dataclasses.replace(load_driver("reference"), race=load_driver("racer_steady").craft)
    for number in range(1, 5):
        race.add_entry("touring_race", same, number)
    result = race.run()
    assert not [a for a in result.attempts if a.outcome is Outcome.SUCCESS]
    assert [line.number for line in result.classification] == [1, 2, 3, 4]


def test_a_wrong_forecast_does_not_make_a_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """The driver always believes that he will pass. The motion of the cars decides: he fails."""
    sure = Foresight(lead_m=20.0, braking_lead_m=20.0, duration_s=5.0)
    monkeypatch.setattr(tactics_module, "foresee", lambda *_, **__: sure)
    race = RaceSimulation("fast", 2, 6, settings=RaceSettings(grid=GridSettings(columns=1)))
    same = dataclasses.replace(load_driver("reference"), race=load_driver("racer_steady").craft)
    for number in (1, 2):
        race.add_entry("touring_race", same, number)
    result = race.run()
    assert result.attempts
    assert {a.outcome for a in result.attempts} == {Outcome.ABANDONED}
    assert {a.reason for a in result.attempts} <= {"still_behind", "losing_ground"}
    assert not result.contacts
    assert not [e for e in result.events if e.type is EventType.POSITION_CHANGE]
    failed = [e.data["attempt"] for e in result.events if e.type is EventType.OVERTAKE_FAILED]
    assert failed == [a.id for a in result.attempts]
    assert [(line.number, line.overtakes) for line in result.classification] == [(1, 0), (2, 0)]


@pytest.mark.parametrize("reason", ["still_behind", "not_clear", "too_long"])
def test_an_attempt_out_of_road_or_of_time_is_abandoned(reason: str) -> None:
    """The limit of a real attempt is brought to the place, or to the time, where the cars are."""
    simulation, control = duel().prepare()
    attempts = control.tactics.attempts
    while not attempts or (reason == "not_clear" and attempts[0].level_s is None):
        simulation.step()
    (attempt,) = attempts
    if reason == "still_behind":
        attempt.corner_m = 0.0
    elif reason == "not_clear":
        attempt.last_m = 0.0
    else:
        attempt.started_s -= 31.0
    while attempt.outcome is None:
        simulation.step()
    assert (attempt.outcome, attempt.reason) == (Outcome.ABANDONED, reason)
    # The driver goes back behind the other car, without any contact, unless he is clear ahead.
    for _ in range(1500):
        simulation.step()
    assert not control.monitor.contacts
    assert [e.type for e in control.events].count(EventType.OVERTAKE_FAILED) >= 1


@pytest.mark.parametrize("track", ["technical", "fast", "oval"])
def test_an_attempt_names_the_corner_of_the_map(track: str) -> None:
    """The number of the layout, and not the rank of the braking zone, which is given beside it."""
    race = field(8, laps=2, track=track, seed=3)
    result = race.run()
    layout = track_layout(race.track)
    apexes = {corner.number: corner.apex_m for corner in layout.corners}
    assert result.attempts
    for attempt in result.attempts:
        plan = result.cars.cars[attempt.attacker].plan
        inside = layout.corner_at(plan.corners[attempt.braking_zone - 1].apex * plan.mesh.step_m)
        assert inside is not None
        assert attempt.corner == inside.number
        # The corner is over after its apex, and before the next one.
        since = (attempt.corner_m - apexes[attempt.corner]) % layout.length_m
        assert since == min((attempt.corner_m - apex) % layout.length_m for apex in apexes.values())
    told = [event for event in result.events if "corner" in event.data]
    known = {item.id: item for item in result.attempts}
    assert {event.data["attempt"] for event in told} == set(known)
    for event in told:
        attempt = known[event.data["attempt"]]
        assert event.data["corner"] == attempt.corner
        assert event.data["braking_zone"] == attempt.braking_zone


def test_a_bend_taken_flat_out_has_a_number_but_no_braking_zone() -> None:
    _, control = duel("fast").prepare()
    for car, turns in enumerate(control.tactics._turns):
        assert [turn.zone for turn in turns] == list(range(1, len(turns) + 1)), car
        numbers = [turn.number for turn in turns]
        assert numbers == sorted(set(numbers))
        assert {turn.number for turn in turns} < {1, 2, 3, 4, 5, 6, 7, 8}


def test_the_number_of_a_corner_does_not_change_the_digest_of_a_race() -> None:
    """The races of CHRONO 0.5, which numbered the corners otherwise, can still be compared."""
    result = duel("fast").run()
    digest = result.digest
    told = next(event for event in result.events if "corner" in event.data)
    told.data["corner"] += 50
    assert dataclasses.replace(result).digest == digest
    told.data["braking_zone"] += 50
    assert dataclasses.replace(result).digest != digest


def test_a_driver_who_asks_for_more_waits_for_more() -> None:
    """The attempt starts later, once the driver foresees the lead that he wants."""
    starts = []
    for lead in (-1.0, 10.0, 50.0):
        craft = dataclasses.replace(load_driver("racer_steady").craft, overtaking_lead_m=lead)
        driver = dataclasses.replace(load_driver("racer_steady"), id="attacker", race=craft)
        race = RaceSimulation("fast", 1, 13, settings=duel().settings)
        race.add_entry("club_sport", "racer_steady", 1)
        race.add_entry("touring_race", driver, 2)
        attempts = race.run().attempts
        assert attempts
        assert all(attempt.foreseen_lead_m >= lead for attempt in attempts)
        starts.append(attempts[0].started_s)
    assert starts == sorted(starts)
    assert starts[0] < starts[-1]


@pytest.fixture(scope="module")
def crowd() -> RaceResult:
    """Enough cars for several of them to want the same thing at the same time."""
    return field(9, 2, track="oval", seed=3).run()


@pytest.mark.xdist_group("crowd")
def test_two_manoeuvres_on_the_same_car_never_overlap(crowd: RaceResult) -> None:
    assert len(crowd.attempts) > 8
    assert not crowd.contacts
    for a, b in itertools.combinations(crowd.attempts, 2):
        assert a.ended_s is not None
        assert b.ended_s is not None
        together = a.started_s < b.ended_s and b.started_s < a.ended_s
        if a.target == b.target or a.attacker == b.attacker:
            assert not together
        # A car that is being passed does not pass anybody at the same time.
        if a.target == b.attacker:
            assert not a.started_s <= b.started_s < a.ended_s


@pytest.mark.xdist_group("crowd")
def test_every_success_comes_from_the_motion_of_the_cars(crowd: RaceResult) -> None:
    length = crowd.cars.track.length_m
    outcomes = Counter(a.outcome for a in crowd.attempts)
    assert outcomes[Outcome.SUCCESS] > 0
    for attempt in crowd.attempts:
        assert attempt.ended_s is not None
        a, b = (crowd.positions(crowd.names[k]) for k in (attempt.attacker, attempt.target))
        times = np.arange(attempt.started_s, attempt.ended_s + 0.05, 0.1)
        lead = np.interp(times, a["time_s"], a["progress_m"]) - np.interp(
            times, b["time_s"], b["progress_m"]
        )
        lead = np.mod(lead + 0.5 * length, length) - 0.5 * length
        assert lead[0] < 0.0
        if attempt.outcome is Outcome.SUCCESS:
            assert lead[-1] > 3.0
            # The pass takes time: nobody jumps over the other car.
            assert attempt.ended_s - attempt.started_s > 0.5
            assert np.abs(np.diff(lead)).max() < 5.0
        elif attempt.outcome in (Outcome.ABANDONED, Outcome.CANCELLED):
            assert lead[-1] < 6.0


# Rules --------------------------------------------------------------------------------------------


@shared
def test_the_classification(race: RaceResult) -> None:
    lines = race.classification
    assert [line.position for line in lines] == [1, 2, 3, 4, None, None, None]
    assert [line.status for line in lines] == [
        *[RaceStatus.FINISHED] * 4,
        RaceStatus.NOT_CLASSIFIED,
        RaceStatus.RETIRED,
        RaceStatus.NOT_STARTED,
    ]
    winner, lapped, gone, absent = lines[0], lines[4], lines[5], lines[6]
    assert race.winner == winner
    assert (winner.laps, winner.gap_s, winner.laps_down) == (4, 0.0, 0)
    times = [line.total_time_s for line in lines[:4] if line.total_time_s is not None]
    assert times == sorted(times)
    for line, time in zip(lines[:4], times, strict=True):
        assert line.gap_s == pytest.approx(time - times[0])
    # The lapped car took the flag just after the winner, one lap down.
    assert (lapped.laps, lapped.laps_down, lapped.gap_s) == (3, 1, None)
    assert lapped.total_time_s is not None
    assert lapped.total_time_s > times[0]
    assert (gone.number, gone.laps, gone.total_time_s) == (6, 1, None)
    assert (absent.number, absent.grid, absent.laps, absent.best_lap_s) == (7, None, 0, None)
    for line in lines[:6]:
        laps = race.lap_times_s(line.car)
        assert len(laps) == line.laps
        assert line.best_lap_s == min(laps)
        assert line.best_lap is not None
        assert laps[line.best_lap - 1] == line.best_lap_s
        if line.total_time_s is not None:
            assert sum(laps) == pytest.approx(line.total_time_s)


@shared
def test_the_passes_are_counted_once(race: RaceResult) -> None:
    won = [a for a in race.attempts if a.outcome is Outcome.SUCCESS]
    assert any(a.lapping for a in won)
    for line in race.classification[:6]:
        own = [a for a in won if race.names[a.attacker] == line.car]
        assert line.overtakes == sum(not a.lapping for a in own)
        assert line.lapped_cars_passed == sum(a.lapping for a in own)
    # Passing a lapped car gives no place.
    changes = [e for e in race.events if e.type is EventType.POSITION_CHANGE]
    lapping = {a.id for a in race.attempts if a.lapping}
    assert not lapping & {e.data.get("attempt") for e in changes}


@shared
def test_the_history_follows_the_race(race: RaceResult) -> None:
    times = [time for time, _ in race.history]
    assert times[:3] == [0.0, 1.0, 2.0]
    assert times == sorted(times)
    grid = [line.car for line in race.history[0][1]]
    assert grid == [f"car{k:02d}" for k in range(1, 7)]
    final = [line.car for line in race.history[-1][1]]
    assert final == [line.car for line in race.classification[:6]]
    for time, lines in race.history:
        assert [line.position for line in lines] == [1, 2, 3, 4, 5, 6]
        assert lines[0].behind_leader_m == 0.0
        assert lines[0].gap_leader_s == 0.0
        for ahead, line in itertools.pairwise(lines):
            assert line.laps <= ahead.laps
            assert line.gap_ahead_s == ahead.gap_behind_s
            if line.status is ahead.status is RaceStatus.RUNNING:
                # Ahead by less than a car length at most: two cars side by side keep their order.
                assert line.progress_m <= ahead.progress_m + 5.0
        if time < 5.0:
            continue
        # The gap in time is the one read at the same place on the recorded positions.
        line = lines[2]
        if line.gap_leader_s is None or line.status is not RaceStatus.RUNNING:
            continue
        place = math.floor(line.progress_m / 50.0) * 50.0
        clocks = [
            float(np.interp(place, p["progress_m"], p["time_s"]))
            for p in (race.positions(lines[0].car), race.positions(line.car))
        ]
        assert line.gap_leader_s == pytest.approx(clocks[1] - clocks[0], abs=0.02)


@shared
def test_the_laps_down_agree_with_the_result(race: RaceResult) -> None:
    final = {line.car: line.laps_down for line in race.history[-1][1]}
    assert final == {line.car: line.laps_down for line in race.classification[:6]}
    assert sorted(final.values()) == [0, 0, 0, 0, 1, 3]
    length = race.cars.track.length_m
    for _, lines in race.history:
        for line in lines:
            assert line.laps_down <= lines[0].laps
            if line.status is RaceStatus.RUNNING:
                # Just behind the leader, a car that has not crossed the line yet is not a lap down.
                assert line.laps_down == line.behind_leader_m // length
            else:
                assert line.laps_down == lines[0].laps - line.laps


@shared
def test_a_car_that_retires(race: RaceResult) -> None:
    (event,) = [e for e in race.events if e.type is EventType.RETIREMENT]
    assert event.cars == ("car06",)
    assert event.data == {"reason": "scenario"}
    assert event.lap == 2
    place = race.positions("car06")
    assert place["time_s"][-1] == pytest.approx(event.time_s, abs=0.11)
    assert place["progress_m"][-1] == pytest.approx(1.6 * race.cars.track.length_m, abs=1.0)
    assert place["state"][-1] == "retired"
    # The others go on, and gain a place without any pass.
    causes = {e.data["cause"] for e in race.events if e.type is EventType.POSITION_CHANGE}
    assert "retirement" in causes
    assert race.cars.car("car06").status.value == "retired"


def test_the_flag_can_let_everybody_finish() -> None:
    settings = {"rules": RaceRules(flag_for_all=False, classified_share=0.0)}
    race = RaceSimulation("oval", 3, 2, settings=RaceSettings(**settings))  # type: ignore[arg-type]
    race.add_entry("prototype", "racer_bold", 1)
    race.add_entry("club_sport", "racer_patient", 2)
    result = race.run()
    assert [line.laps for line in result.classification] == [3, 3]
    assert all(line.status is RaceStatus.FINISHED for line in result.classification)
    stopped = RaceSimulation("oval", 3, 2, settings=RaceSettings(rules=RaceRules()))
    for entry in race.entries:
        stopped.add_entry(entry.vehicle, entry.driver, entry.number)
    other = stopped.run()
    # Here the slow car is one lap down when the winner finishes.
    assert [line.laps for line in other.classification] == [3, 2]
    assert other.classification[1].status is RaceStatus.NOT_CLASSIFIED
    winner = other.classification[0].total_time_s
    last = other.classification[1].total_time_s
    assert winner is not None
    assert last is not None
    assert winner < last < winner + 40.0


def test_a_race_that_nobody_finishes() -> None:
    race = RaceSimulation("oval", 2, 3)
    race.add_entry("prototype", "racer_bold", 1, retires_after=0.4)
    race.add_entry("club_sport", "racer_patient", 2, retires_after=1.2)
    result = race.run()
    assert result.winner is None
    assert [(line.number, line.status) for line in result.classification] == [
        (2, RaceStatus.RETIRED),
        (1, RaceStatus.RETIRED),
    ]
    assert all(line.position is None for line in result.classification)
    assert result.events[-1].type is EventType.RACE_END


def test_a_car_that_covered_enough_laps_is_classified_without_the_flag() -> None:
    race = RaceSimulation("oval", 4, 3, settings=RaceSettings(rules=RaceRules(0.7)))
    race.add_entry("touring_race", "racer_bold", 1)
    race.add_entry("touring_race", "racer_patient", 2, retires_after=3.5)
    first, second = race.run().classification
    assert (first.status, second.status) == (RaceStatus.FINISHED, RaceStatus.CLASSIFIED)
    assert (second.position, second.laps, second.total_time_s) == (2, 3, None)


# Context ------------------------------------------------------------------------------------------


@shared
def test_what_the_traffic_did_to_a_lap(race: RaceResult) -> None:
    kinds = Counter(lap.kind for name in race.names for lap in race.traffic(name))
    assert set(kinds) == set(LapKind)
    attempts = {a.id for a in race.attempts}
    for name in race.names:
        laps = race.traffic(name)
        assert [lap.lap for lap in laps] == list(range(1, len(laps) + 1))
        assert [lap.lap_time_s for lap in laps] == list(race.lap_times_s(name))
        for lap in laps:
            assert set(lap.attempts) | set(lap.attacked) <= attempts
            for value in (lap.behind_s, lap.held_s, lap.slipstream_s, lap.aside_s):
                assert 0.0 <= value <= lap.lap_time_s + 1e-6
            for _, start, end in lap.zones:
                assert 0.0 <= start < end <= race.cars.track.length_m


@shared
def test_the_cost_of_the_traffic_is_measured_by_driving_alone(race: RaceResult) -> None:
    alone = race.alone("car05")
    assert alone.names == ("car05",)
    assert alone.reactions_s == (race.reactions_s[4],)
    lost = np.array(race.lap_times_s("car05")) - np.array(alone.lap_times_s("car05"))
    assert all(lap.kind is LapKind.FREE for lap in alone.traffic("car05"))
    # Behind a slower car at the start, the first lap costs time.
    assert lost[0] > 0.5


# Refusals -----------------------------------------------------------------------------------------


def test_what_cannot_be_raced() -> None:
    race = RaceSimulation("oval", 1)
    with pytest.raises(ConfigurationError, match="aucune voiture au départ"):
        race.run()
    race.add_entry("touring_race", "racer_bold", 5)
    with pytest.raises(ConfigurationError, match="numéro 5"):
        race.add_entry("touring_race", "racer_bold", 5)
    source = race.entries[0].vehicle.to_dict()
    del source["body"]
    with pytest.raises(ConfigurationError, match="body"):
        race.add_entry(type(race.entries[0].vehicle).from_dict(source), "racer_bold", 6)
    with pytest.raises(ConfigurationError, match="retires_after"):
        race.add_entry("touring_race", "racer_bold", 7, retires_after=2.0)
    with pytest.raises(ConfigurationError, match="number"):
        race.add_entry("touring_race", "racer_bold", 1.5)  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match="absente"):
        race.alone("car99")
    for laps in (0, 1.5, 1000):
        with pytest.raises(ConfigurationError, match="laps"):
            RaceSimulation("oval", laps)  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match="seed"):
        RaceSimulation("oval", 1, seed=-1)
    with pytest.raises(ConfigurationError, match="circuit"):
        RaceSimulation(3, 1)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"decision_period_s": 0.015}, "nombre entier de pas"),
        ({"decision_period_s": 0.6}, r"0\.5 s"),
        ({"time_step_s": 0.1}, "time_step_s"),
        ({"overtaking": 1}, "overtaking"),
        ({"grid": None}, "GridSettings"),
        ({"hold_share": 2.0}, "hold_share"),
    ],
)
def test_wrong_settings(values: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        RaceSettings(**values)  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match="inconnu"):
        RaceSettings.from_dict({"other": 1})


def test_a_race_that_no_longer_moves_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("chrono.racing.race._SLOWEST_MPS", 500.0)
    with pytest.raises(SolverError, match="n'avancent plus"):
        duel().run()


# Scenarios ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["overtake", "slipstream"])
def test_a_scenario(name: str) -> None:
    checks = run_scenarios([name])
    assert checks
    assert [check for check in checks if not check.passed] == []


def test_the_scenarios_are_known() -> None:
    assert {"standing_start", "queue", "full_race", "regression"} <= set(SCENARIOS)
    with pytest.raises(ConfigurationError, match="scénario inconnu"):
        run_scenarios(["other"])
    race = load_race("full_race")
    assert (len(race.entries), race.laps) == (20, 10)
