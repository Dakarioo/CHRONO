"""Statistics of the laps, checked against closed forms and simulated populations."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
import pytest

from chrono.analysis import describe, difference_interval, mean_interval, median_interval
from chrono.analysis.statistics import Interval, autocorrelation
from chrono.core.errors import ConfigurationError


def test_description_of_a_known_series() -> None:
    result = describe([4.0, 1.0, 3.0, 2.0, 5.0])
    assert result is not None
    assert (result.count, result.mean, result.median) == (5, 3.0, 3.0)
    assert result.variance == pytest.approx(2.5)
    assert result.std == pytest.approx(math.sqrt(2.5))
    assert (result.minimum, result.maximum) == (1.0, 5.0)
    assert result.quantiles["0.25"] == 2.0
    assert result.quantiles["0.75"] == 4.0
    assert result.to_dict()["count"] == 5


def test_nothing_is_said_of_too_few_values() -> None:
    assert describe([]) is None
    one = describe([60.0])
    assert one is not None
    assert (one.mean, one.std, one.variance, one.mean_interval) == (60.0, None, None, None)
    assert mean_interval([1.0, 2.0, 3.0, 4.0]) is None
    assert difference_interval([1.0] * 4, [2.0] * 9) is None
    # The two extreme values of five hold the median 94 % of the time only.
    assert median_interval([1.0, 2.0, 3.0, 4.0, 5.0]) is None
    assert median_interval([1.0, 2.0, 3.0, 4.0, 5.0], level=0.9) is not None


@pytest.mark.parametrize(
    ("values", "options"),
    [
        ([1.0, math.nan], {}),
        ([1.0, math.inf], {}),
        ([[1.0], [2.0]], {}),
        ([1.0, 2.0], {"level": 1.0}),
        ([1.0, 2.0], {"level": 0.2}),
        ([1.0, 2.0], {"block": 0}),
    ],
)
def test_invalid_series(values: list[float], options: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError):
        describe(values, **options)  # type: ignore[arg-type]


def test_equal_values_have_no_dispersion() -> None:
    values = [63.123456789] * 8
    interval = mean_interval(values)
    assert interval is not None
    assert interval.low == interval.high == pytest.approx(values[0])
    gap = difference_interval(values, values)
    assert gap is not None
    assert not gap.excludes_zero()


def test_an_interval_moves_and_scales_with_the_series() -> None:
    values = np.random.default_rng(1).normal(size=12)
    base = mean_interval(values)
    moved = mean_interval(100.0 + 3.0 * values)
    assert base is not None
    assert moved is not None
    assert moved.low == pytest.approx(100.0 + 3.0 * base.low)
    assert moved.high == pytest.approx(100.0 + 3.0 * base.high)
    assert mean_interval(values) == base


def test_the_difference_of_two_series_changes_of_sign_with_their_order() -> None:
    generator = np.random.default_rng(2)
    first, second = generator.normal(size=10), generator.normal(1.0, 2.0, size=14)
    one, two = difference_interval(first, second), difference_interval(second, first)
    assert one is not None
    assert two is not None
    center = float(second.mean() - first.mean())
    assert one.low < center < one.high
    assert two.low < -center < two.high
    # Two independent draws of the same distribution: equal up to the resampling error.
    assert one.low == pytest.approx(-two.high, abs=0.1)


def test_an_interval_that_only_excludes_zero_by_rounding() -> None:
    assert not Interval(1e-13, 1e-12, 0.95, "").excludes_zero()
    assert Interval(1e-3, 2e-3, 0.95, "").excludes_zero()
    assert Interval(-2e-3, -1e-3, 0.95, "").excludes_zero()


@pytest.mark.parametrize(
    "draw",
    [
        lambda generator, size: generator.normal(size=size),
        lambda generator, size: generator.exponential(size=size) - 1.0,
    ],
    ids=["normal", "exponential"],
)
def test_the_true_mean_is_in_the_interval_as_often_as_announced(
    draw: Callable[[np.random.Generator, int], np.ndarray],
) -> None:
    generator = np.random.default_rng(3)
    trials = 300
    inside = 0
    for _ in range(trials):
        interval = mean_interval(draw(generator, 10))
        assert interval is not None
        inside += interval.low <= 0.0 <= interval.high
    # Three standard errors around 95 %, and the known lack of cover of very skewed series.
    assert 0.90 <= inside / trials <= 0.99


def test_the_median_is_in_its_interval_as_often_as_announced() -> None:
    generator = np.random.default_rng(4)
    trials = 1000
    inside = 0
    for _ in range(trials):
        interval = median_interval(generator.exponential(size=15))
        assert interval is not None
        inside += interval.low <= math.log(2.0) <= interval.high
    assert inside / trials >= 0.93


def test_dependent_laps() -> None:
    generator = np.random.default_rng(5)
    noise = generator.normal(size=400)
    series = np.empty(400)
    series[0] = noise[0]
    for index in range(1, 400):
        series[index] = 0.7 * series[index - 1] + noise[index]
    assert autocorrelation(series) == pytest.approx(0.7, abs=0.1)
    assert autocorrelation(series[:5]) is None
    plain, blocks = mean_interval(series), mean_interval(series, block=20)
    assert plain is not None
    assert blocks is not None
    # The independence that the first one assumes makes it far too narrow.
    assert blocks.high - blocks.low > 1.6 * (plain.high - plain.low)
    assert "blocs de 20 tours" in blocks.method
    assert mean_interval(series[:8], block=2) is None
