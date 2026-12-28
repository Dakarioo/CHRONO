"""Following another car, and its wake, on simple cars whose motion is known.

The cars of these tests are points that apply the accelerations they are given: they check the law
that the drivers follow, without the rest of a race.
"""

from __future__ import annotations

import math
from itertools import pairwise

import numpy as np
import pytest

from chrono.core.errors import ConfigurationError
from chrono.racing.slipstream import Slipstream
from chrono.racing.traffic import (
    OPENING_BRAKING_MPS2,
    Limit,
    Motion,
    Trail,
    closing_speed,
    following_limit,
)

DT = 0.01
LENGTH_M = 4.6
KEPT_M = LENGTH_M + 1.5
BRAKING = 14.0
#: Delay of the answer of the pedals.
PEDALS_S = 0.1


def limit_behind(
    own: Motion, trail: Trail, *, headway_s: float = 0.6, lowest_mps: float = 0.0, dt: float = DT
) -> Limit:
    return following_limit(
        own,
        trail,
        0.0,
        headway=round(headway_s / dt),
        reaction=round(0.25 / dt),
        pedals=round(PEDALS_S / dt),
        dt=dt,
        distance_m=KEPT_M,
        bumpers_m=LENGTH_M,
        braking_mps2=BRAKING,
        lowest_mps=lowest_mps,
    )


def follow(
    leader: list[float],
    *,
    start_gap_m: float,
    speed_mps: float,
    engine_mps2: float = 6.0,
    headway_s: float = 0.6,
    dt: float = DT,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Drive a car behind another one, whose accelerations are given.

    Return the distance between the bumpers, the speed and the acceleration of the car behind. Its
    pedals answer with a delay, like those of the drivers.
    """
    trail = Trail(round(12.0 / dt))
    ahead = [start_gap_m + LENGTH_M, speed_mps]
    own, acceleration = [0.0, speed_mps], 0.0
    gaps, speeds, accelerations = [], [], []
    for command in leader:
        change = command if ahead[1] + command * dt > 0.0 else -ahead[1] / dt
        trail.add(Motion(ahead[0], ahead[1], change))
        motion = Motion(own[0], own[1], acceleration)
        found = limit_behind(motion, trail, headway_s=headway_s, dt=dt)
        wanted = max(-BRAKING, min(engine_mps2, found.acceleration_mps2))
        acceleration += (wanted - acceleration) * min(1.0, dt / PEDALS_S)
        if own[1] + acceleration * dt < 0.0:
            acceleration = -own[1] / dt
        for car, value in ((ahead, change), (own, acceleration)):
            car[0] += car[1] * dt + 0.5 * value * dt * dt
            car[1] = max(0.0, car[1] + value * dt)
        gaps.append(ahead[0] - own[0] - LENGTH_M)
        speeds.append(own[1])
        accelerations.append(acceleration)
    return np.array(gaps), np.array(speeds), np.array(accelerations)


# Memory of the motion -----------------------------------------------------------------------------


def test_the_trail_gives_the_past_motion() -> None:
    trail = Trail(100)
    for k in range(350):
        trail.add(Motion(0.5 * k, 50.0, 0.1 * k))
    assert trail.now == Motion(174.5, 50.0, pytest.approx(34.9))
    assert trail.ago(0) == trail.now
    assert trail.ago(10).progress_m == 169.5
    # Never more than what is known, at least the memory asked for.
    assert trail.ago(100).progress_m == 124.5
    assert trail.ago(10_000).progress_m <= 124.5
    there = trail.at(160.2)
    assert there is not None
    assert there.progress_m == pytest.approx(160.2)
    assert there.acceleration_mps2 == pytest.approx(32.04)
    assert trail.at(0.0) is None
    assert trail.at(174.6) is None


def test_the_closing_speed_leaves_the_room_to_brake() -> None:
    distances = np.linspace(0.0, 200.0, 2001)
    speeds = np.array([closing_speed(float(d))[0] for d in distances])
    slopes = np.array([closing_speed(float(d))[1] for d in distances])
    assert speeds[0] == 0.0
    assert (np.diff(speeds) > 0).all()
    assert np.gradient(speeds, distances)[1:-1] == pytest.approx(slopes[1:-1], abs=0.02)
    # Slowing down along this law never asks for more than the moderate braking.
    assert (speeds * slopes).max() <= 5.0 + 1e-9


# Following ----------------------------------------------------------------------------------------


def test_a_car_settles_at_its_following_time() -> None:
    for speed in (15.0, 40.0, 70.0):
        gaps, speeds, _ = follow([0.0] * 4000, start_gap_m=60.0, speed_mps=speed)
        assert speeds[-1] == pytest.approx(speed, abs=0.01)
        assert gaps[-1] == pytest.approx(KEPT_M - LENGTH_M + 0.6 * speed, abs=0.05)
        assert gaps.min() > 0.0


def test_a_fast_car_comes_smoothly_behind_a_slow_one() -> None:
    trail = Trail(1200)
    own = [0.0, 70.0]
    ahead = 250.0
    harshest, gaps = 0.0, []
    for _ in range(3000):
        trail.add(Motion(ahead, 40.0, 0.0))
        found = limit_behind(Motion(own[0], own[1], 0.0), trail)
        assert not found.danger
        change = min(3.0, found.acceleration_mps2)
        harshest = min(harshest, change)
        own = [own[0] + own[1] * DT, own[1] + change * DT]
        ahead += 40.0 * DT
        gaps.append(ahead - own[0] - LENGTH_M)
    assert harshest > -0.75 * BRAKING
    assert min(gaps) == pytest.approx(1.5 + 0.6 * 40.0, abs=0.5)
    assert own[1] == pytest.approx(40.0, abs=0.05)


def test_an_emergency_stop_of_the_car_ahead() -> None:
    for speed in (20.0, 45.0, 70.0):
        settle = [0.0] * 1500
        stop = [-BRAKING] * round(speed / BRAKING / DT)
        gaps, speeds, _ = follow(
            settle + stop + [0.0] * 800, start_gap_m=0.6 * speed + 1.5, speed_mps=speed
        )
        assert gaps.min() > 0.0
        assert speeds[-1] < 0.5


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("dt", [0.005, 0.01, 0.02])
def test_no_leader_can_be_hit(seed: int, dt: float) -> None:
    """Whatever the car ahead does within its limits, the car behind keeps some distance."""
    generator = np.random.default_rng(seed)
    commands: list[float] = []
    while len(commands) * dt < 40.0:
        value = float(generator.choice([-BRAKING, -8.0, -3.0, 0.0, 2.0, 5.0]))
        commands += [value] * round(generator.uniform(0.2, 2.5) / dt)
    speed = float(generator.uniform(10.0, 70.0))
    gaps, speeds, accelerations = follow(
        commands, start_gap_m=1.5 + 0.6 * speed, speed_mps=speed, dt=dt
    )
    assert gaps.min() > 0.4
    assert speeds.min() >= 0.0
    assert accelerations.min() >= -BRAKING - 1e-9


def test_a_queue_is_stable() -> None:
    """The braking of the first car stays bounded along the queue, then fades."""
    speed, count = 50.0, 14
    commands = [0.0] * 500 + [-6.0] * 200 + [4.0] * 300 + [0.0] * 3000
    lowest, harshest = [], []
    for _ in range(count):
        gaps, speeds, accelerations = follow(
            commands, start_gap_m=1.5 + 0.6 * speed, speed_mps=speed
        )
        assert gaps.min() > 0.5
        lowest.append(float(speeds.min()))
        harshest.append(float(accelerations.min()))
        commands = accelerations.tolist()
    # The car ahead of the queue falls to 38 m/s with a braking of 6 m/s².
    assert min(lowest) > 36.0
    assert min(harshest) > -7.5
    assert all(b > a for a, b in pairwise(lowest[7:]))
    assert all(b >= a - 0.01 for a, b in pairwise(harshest[7:]))


def test_a_driver_too_close_does_not_brake_hard_for_nothing() -> None:
    trail = Trail(100)
    for k in range(100):
        trail.add(Motion(0.4 * k, 40.0, 0.0))
    now = trail.now.progress_m
    # 6 m behind at the same speed: closer than his usual gap, but nothing to fear.
    found = limit_behind(Motion(now - LENGTH_M - 6.0, 40.0, 0.0), trail, lowest_mps=36.0)
    assert -OPENING_BRAKING_MPS2 - 1e-9 <= found.acceleration_mps2 < 0.0
    assert not found.danger
    # The same place at 15 m/s more: an emergency, that asks for all the brakes.
    late = limit_behind(Motion(now - LENGTH_M - 6.0, 55.0, 0.0), trail, lowest_mps=36.0)
    assert late.danger
    assert late.acceleration_mps2 < -BRAKING


# Wake ---------------------------------------------------------------------------------------------


def test_the_wake_fades_with_the_distance_and_to_the_side() -> None:
    wake = Slipstream()
    gaps = np.linspace(-3.0, 80.0, 8301)
    shares = np.array([wake.drag_share(float(gap), 0.0, 1.9) for gap in gaps])
    assert shares.min() == pytest.approx(1.0 - wake.reduction)
    assert shares[gaps >= wake.length_m].min() == 1.0
    assert shares[gaps <= -1.0].min() == 1.0
    # No jump on the way in or out: the drag moves by 0.5 % at most over 1 cm.
    assert np.abs(np.diff(shares)).max() < 0.005
    behind = shares[(gaps >= 0.0) & (gaps <= wake.length_m)]
    assert (np.diff(behind) >= 0.0).all()
    offsets = np.linspace(0.0, 3.0, 301)
    aside = np.array([wake.drag_share(5.0, float(offset), 1.9) for offset in offsets])
    assert (np.diff(aside) >= 0.0).all()
    assert aside[offsets >= 1.9].min() == 1.0
    mirrored = [wake.drag_share(5.0, -float(offset), 1.9) for offset in offsets]
    assert aside.tolist() == mirrored


@pytest.mark.parametrize("seed", range(4))
def test_a_wake_only_removes_drag(seed: int) -> None:
    generator = np.random.default_rng(seed)
    for _ in range(500):
        core = float(generator.uniform(0.0, 20.0))
        wake = Slipstream(
            reduction=float(generator.uniform(0.0, 0.6)),
            core_m=core,
            length_m=core + float(generator.uniform(1.0, 80.0)),
            width_share=float(generator.uniform(0.3, 2.0)),
        )
        share = wake.drag_share(
            float(generator.uniform(-5.0, 100.0)),
            float(generator.uniform(-5.0, 5.0)),
            float(generator.uniform(1.5, 2.1)),
            float(generator.uniform(0.5, 1.5)),
        )
        assert 1.0 - wake.reduction <= share <= 1.0
        assert not math.isnan(share)


def test_a_small_car_hides_a_large_one_less() -> None:
    wake = Slipstream()
    assert wake.drag_share(5.0, 0.0, 1.9, 0.5) == pytest.approx(1.0 - 0.5 * wake.reduction)
    assert wake.drag_share(5.0, 0.0, 1.9, 2.0) == pytest.approx(1.0 - wake.reduction)
    assert Slipstream(enabled=False).drag_share(5.0, 0.0, 1.9) == 1.0


@pytest.mark.parametrize(
    "values", [{"reduction": 0.7}, {"length_m": 4.0}, {"core_m": -1.0}, {"width_share": 0.0}]
)
def test_wrong_wakes(values: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError, match=r"slipstream\."):
        Slipstream(**values)  # type: ignore[arg-type]
