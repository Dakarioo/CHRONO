"""A driven car, step by step: state, laps in a row, renewed decisions."""

from __future__ import annotations

import math

import numpy as np
import pytest

from chrono import Driver, Environment, SimulationSettings, load_driver, load_track, load_vehicle
from chrono.core.errors import ConfigurationError
from chrono.drivers import CarStatus, DrivenCar
from chrono.drivers.driving import drive_lap
from chrono.drivers.plan import DrivingPlan, LapIntention
from chrono.drivers.session import lap_generator, simulate_session, split_lap

DT = 0.01


def plan_of(driver: Driver, track: str = "oval", vehicle: str = "touring_race") -> DrivingPlan:
    return DrivingPlan(
        load_vehicle(vehicle), load_track(track), driver, Environment(), SimulationSettings()
    )


def car_of(plan: DrivingPlan, laps: int = 1, seed: int = 4, record: bool = False) -> DrivenCar:
    def renew(lap: int, previous: LapIntention) -> LapIntention:
        return plan.intend(lap_generator(seed, lap), previous)

    ends, _ = split_lap(plan, 3)
    return DrivenCar(
        plan,
        plan.intend(lap_generator(seed, 1)),
        time_step_s=DT,
        sectors=ends,
        laps=laps,
        renew=renew,
        record=record,
    )


def run(car: DrivenCar) -> DrivenCar:
    while car.status is CarStatus.RUNNING:
        car.step()
    return car


def test_the_state_moves_by_one_step() -> None:
    car = car_of(plan_of(load_driver("cautious")))
    # The run-up starts at the last corner before the line.
    assert car.distance < 0
    assert car.clock == 0
    for count in range(1, 200):
        distance, speed = car.distance, car.speed
        car.step()
        assert car.clock == pytest.approx(count * DT)
        assert car.speed == pytest.approx(speed + car.acceleration * DT)
        assert car.distance - distance == pytest.approx(speed * DT, rel=0.02)
        assert math.isfinite(car.deviation)


def test_a_stopped_car_does_not_move() -> None:
    car = run(car_of(plan_of(load_driver("cautious"))))
    assert car.status is CarStatus.FINISHED
    assert (car.completed_laps, car.lap) == (1, 1)
    clock, distance = car.clock, car.distance
    car.step()
    assert (car.clock, car.distance) == (clock, distance)


def test_step_by_step_or_all_at_once() -> None:
    plan = plan_of(load_driver("erratic"), "technical")
    ends, _ = split_lap(plan, 3)
    at_once = drive_lap(plan, plan.intend(lap_generator(4, 1)), time_step_s=DT, sectors=ends)
    (drive,) = run(car_of(plan)).drives
    assert drive.lap_time_s == at_once.lap_time_s
    assert drive.sector_times_s == at_once.sector_times_s
    assert drive.events == at_once.events


def test_several_laps_need_new_decisions() -> None:
    plan = plan_of(load_driver("cautious"))
    with pytest.raises(ValueError, match="new decisions"):
        DrivenCar(plan, plan.intend(lap_generator(0, 1)), time_step_s=DT, sectors=(1671.0,), laps=2)


class TestLapsInARow:
    @pytest.mark.parametrize("track", ["oval", "technical", "fast"])
    def test_time_and_speed_are_continuous(self, track: str) -> None:
        plan = plan_of(load_driver("erratic"), track)
        car = car_of(plan, laps=4)
        speeds, clocks = [], []
        while car.status is CarStatus.RUNNING:
            car.step()
            speeds.append(car.speed)
            clocks.append(car.clock)
        assert car.completed_laps == 4
        assert np.diff(clocks) == pytest.approx(DT)
        # No jump of speed on the line: never more than the hardest braking of a race car.
        assert np.abs(np.diff(speeds)).max() < 40.0 * DT
        # Each lap starts when the previous one ends.
        for drive, following in zip(car.drives, car.drives[1:], strict=False):
            assert drive.lap_time_s is not None
            assert following.started_s == pytest.approx(drive.started_s + drive.lap_time_s)

    @pytest.mark.parametrize("name", ["cautious", "attacker", "erratic"])
    def test_the_first_lap_is_the_one_of_a_session(self, name: str) -> None:
        driver = load_driver(name)
        car = run(car_of(plan_of(driver, "technical"), laps=3))
        session = simulate_session(
            load_vehicle("touring_race"), load_track("technical"), driver, 3, seed=4, sectors=3
        )
        # The renewal comes on the straight that follows the last corner: until then, nothing
        # differs. The rest of the first lap may change by what remains of that straight.
        assert car.drives[0].sector_times_s[:2] == session.laps[0].sector_times_s[:2]
        assert car.drives[0].lap_time_s == pytest.approx(session.laps[0].lap_time_s, abs=0.05)

    def test_a_perfect_driver_repeats_the_same_lap(self) -> None:
        """Without any draw, all the laps are the one of the engine, with the same line crossing."""
        car = run(car_of(plan_of(Driver(id="parfait", name="Parfait")), laps=4))
        times = [drive.lap_time_s for drive in car.drives]
        assert times == pytest.approx([times[0]] * 4, abs=1e-4)

    def test_the_line_of_the_driver_is_continuous(self) -> None:
        plan = plan_of(load_driver("erratic"), "technical")
        first = plan.intend(lap_generator(4, 1))
        second = plan.intend(lap_generator(4, 2), first)
        node = plan._renewal_node() % len(first.deviation_m)
        for name in ("deviation_m", "curvature_1pm"):
            a, b = getattr(first, name)[node], getattr(second, name)[node]
            assert a == pytest.approx(b, abs=1e-9)
        # And the new line is the one drawn without a previous lap once the change is over.
        alone = plan.intend(lap_generator(4, 2))
        middle = (node + len(first.deviation_m) // 2) % len(first.deviation_m)
        assert second.deviation_m[middle] == alone.deviation_m[middle]

    def test_the_line_stays_continuous_over_many_laps(self) -> None:
        """Until the version 0.3, it jumped back to the first line from the third lap on."""
        car = car_of(plan_of(load_driver("erratic"), "oval"), laps=6)
        before, jumps = car.deviation, []
        while car.status is CarStatus.RUNNING:
            car.step()
            # The unwanted deviations are continuous by construction: only the line could jump.
            jumps.append(abs(car.deviation - before))
            before = car.deviation
        assert car.completed_laps == 6
        assert max(jumps) < 0.05

    def test_the_telemetry_of_every_lap_starts_on_the_line(self) -> None:
        car = run(car_of(plan_of(load_driver("erratic"), "oval"), laps=3, record=True))
        for drive in car.drives:
            assert drive.record is not None
            time, distance = drive.record[:, 0], drive.record[:, 1]
            assert time[0] <= 0 <= time[-1]
            assert np.interp(0.0, time, distance) == pytest.approx(0.0, abs=0.01)
            assert (np.diff(time) > 0).all()


class TestBrakingBias:
    def test_the_braking_points_move(self) -> None:
        engine = plan_of(Driver(id="a", name="A"), "technical")
        early = plan_of(Driver(id="b", name="B", braking_bias_s=-0.2), "technical")
        base, moved = (plan.intend(lap_generator(0, 1)).target_u for plan in (engine, early))
        for corner in engine.corners:
            length = (corner.apex - corner.braking) % len(base)
            # Slower all along the braking, for the same speed at the apex.
            braking = (corner.braking + np.arange(length)) % len(base)
            assert (moved[braking] < base[braking]).all()
            assert moved[corner.apex] == pytest.approx(base[corner.apex])

    def test_braking_early_costs_time(self) -> None:
        def lap(bias: float) -> float:
            driver = Driver(id="a", name="A", braking_bias_s=bias)
            session = simulate_session(
                load_vehicle("club_sport"), load_track("technical"), driver, 1
            )
            assert session.laps[0].lap_time_s is not None
            return session.laps[0].lap_time_s

        assert lap(0.0) < lap(-0.1) < lap(-0.2) < lap(-0.4)

    def test_the_identifiers_of_the_other_drivers_are_kept(self) -> None:
        plain = Driver(id="a", name="A")
        biased = plain.with_overrides(braking_bias_s=-0.1)
        assert "braking_bias_s" not in plain.identity()
        assert (plain.model_version, biased.model_version) == ("1.0.0", "1.1.0")
        assert biased.identity()["braking_bias_s"] == -0.1

    @pytest.mark.parametrize("value", [-0.6, 0.6, float("nan"), "tôt"])
    def test_invalid_values(self, value: object) -> None:
        with pytest.raises(ConfigurationError, match="braking_bias_s"):
            Driver(id="a", name="A", braking_bias_s=value)  # type: ignore[arg-type]
