"""Order of the cars and gaps between them, on progresses written by hand."""

from __future__ import annotations

from itertools import combinations, pairwise

import numpy as np
import pytest

from chrono.core.errors import ConfigurationError
from chrono.racing.classification import LOOP_M, RaceOrder, RaceRules, TimingLoops

CLEAR_M = 4.6


def order_of(count: int) -> RaceOrder:
    return RaceOrder(range(count), dict.fromkeys(combinations(range(count), 2), CLEAR_M))


def update(
    order: RaceOrder,
    progress: list[float],
    laps: list[int] | None = None,
    crossed: dict[int, float] | None = None,
    over: dict[int, float] | None = None,
) -> list[tuple[int, int]]:
    done = laps or [0] * len(progress)
    return order.update(dict(enumerate(progress)), dict(enumerate(done)), crossed or {}, over or {})


def test_a_place_is_gained_once_the_car_is_clear_ahead() -> None:
    order = order_of(2)
    # Side by side, then slightly ahead: the pass is not over.
    assert update(order, [100.0, 100.0]) == []
    assert update(order, [100.0, 104.5]) == []
    assert order.position(1) == 2
    assert update(order, [100.0, 104.7]) == [(1, 0)]
    assert (order.position(1), order.position(0)) == (1, 2)
    # The same rule on the way back: no flutter around the limit.
    assert update(order, [104.7, 104.7]) == []


def test_the_distance_counts_not_the_place_on_the_track() -> None:
    order = order_of(3)
    # The last car is ahead on the track of 1,000 m, one lap behind.
    assert update(order, [2100.0, 2050.0, 1300.0], [2, 2, 1]) == []
    assert order.order == [0, 1, 2]


def test_two_cars_that_cross_the_line_side_by_side() -> None:
    order = order_of(2)
    # The second one is 1 m ahead at the line: it completes the lap first.
    changes = update(order, [1000.5, 1001.5], [1, 1], {0: 60.02, 1: 60.01})
    assert changes == [(1, 0)]
    # At the same instant, the order does not change.
    order = order_of(2)
    assert update(order, [1000.5, 1000.5], [1, 1], {0: 60.0, 1: 60.0}) == []
    # One of them has not crossed yet.
    order = order_of(2)
    assert update(order, [999.9, 1000.5], [0, 1], {1: 60.0}) == [(1, 0)]


def test_a_car_that_took_the_flag_keeps_its_place() -> None:
    order = order_of(3)
    over = {0: 600.0}
    # The others go on beyond the distance at which the winner stopped.
    assert update(order, [10_000.0, 9_990.0, 9_000.0], [10, 9, 9], over=over) == []
    # A lapped car takes the flag before one that has done as many laps but still runs.
    over |= {2: 601.0}
    assert update(order, [10_000.0, 9_995.0, 9_000.0], [10, 9, 9], over=over) == []
    assert order.order == [0, 1, 2]
    over |= {1: 602.0}
    update(order, [10_000.0, 10_000.0, 9_000.0], [10, 10, 9], {1: 602.0}, over)
    assert order.order == [0, 1, 2]


def test_a_retired_car_goes_down_as_the_others_pass() -> None:
    order = order_of(3)
    assert update(order, [500.0, 480.0, 470.0]) == []
    assert update(order, [500.0, 505.0, 495.0]) == [(1, 0)]
    assert update(order, [500.0, 600.0, 590.0]) == [(2, 0)]
    assert order.order == [1, 2, 0]


@pytest.mark.parametrize("seed", range(8))
def test_the_order_never_contradicts_the_distances(seed: int) -> None:
    """Random races: nobody is behind a car that is more than a car length behind him."""
    generator = np.random.default_rng(seed)
    count, length = 8, 300.0
    order = order_of(count)
    progress = -8.0 * np.arange(count)
    speeds = generator.uniform(40.0, 44.0, count)
    laps, passes = [0] * count, 0
    for step in range(3000):
        before = progress.copy()
        speeds = np.clip(speeds + generator.normal(0.0, 0.3, count), 35.0, 50.0)
        progress += speeds * 0.1
        crossed = {}
        for car in range(count):
            line = (laps[car] + 1) * length
            if progress[car] >= line:
                laps[car] += 1
                share = (line - before[car]) / (progress[car] - before[car])
                crossed[car] = 0.1 * (step + share)
        previous = list(order.order)
        changes = update(order, progress.tolist(), laps, crossed)
        passes += len(changes)
        # The pairs that are returned lead from the previous order to the new one.
        for car, passed in changes:
            rank = previous.index(passed)
            assert previous[rank + 1] == car
            previous[rank : rank + 2] = [car, passed]
        assert previous == order.order
        for front, back in pairwise(order.order):
            assert laps[front] >= laps[back]
            if laps[front] == laps[back]:
                assert progress[back] - progress[front] <= CLEAR_M + 1e-9
    assert passes > 10


# Gaps in time -------------------------------------------------------------------------------------


def test_the_gaps_are_read_at_the_same_place() -> None:
    loops = TimingLoops(3)
    assert loops.gap(0, 1) is None
    # Two cars at 50 m/s, 1.2 s apart, then the first one slows down: the gap at the line of the
    # second one does not depend on what the first one does further on.
    place, time = [-10.0, -70.0], 0.0
    for _ in range(1000):
        time += 0.01
        speeds = [50.0 if place[0] < 300.0 else 10.0, 50.0]
        moved = [p + v * 0.01 for p, v in zip(place, speeds, strict=True)]
        for car in range(2):
            loops.cross(car, time, 0.01, place[car], moved[car])
        place = moved
        if place[1] >= 250.0:
            break
    assert loops.gap(0, 1) == pytest.approx(1.2, abs=1e-6)
    assert loops.gap(1, 0) is None or loops.gap(1, 0) == pytest.approx(-1.2, abs=1e-6)
    assert loops.gap(0, 2) is None


def test_a_line_passed_within_a_step_is_timed_inside_it() -> None:
    loops = TimingLoops(2)
    loops.cross(0, 1.0, 0.5, LOOP_M - 10.0, LOOP_M + 10.0)
    # Several lines in one step.
    loops.cross(1, 3.0, 1.0, LOOP_M - 50.0, 3 * LOOP_M)
    loops.cross(0, 9.0, 0.5, 3 * LOOP_M - 5.0, 3 * LOOP_M + 5.0)
    assert loops.gap(0, 1) == pytest.approx(3.0 - 8.75)
    assert loops.gap(1, 0) == pytest.approx(8.75 - 3.0)


def test_the_rules_are_checked() -> None:
    assert RaceRules(classified_share=0.5).to_dict() == {
        "classified_share": 0.5,
        "flag_for_all": True,
    }
    with pytest.raises(ConfigurationError, match="classified_share"):
        RaceRules(classified_share=1.5)
    with pytest.raises(ConfigurationError, match="flag_for_all"):
        RaceRules(flag_for_all=1)  # type: ignore[arg-type]
