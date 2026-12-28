"""Statistics of series of lap times, without assuming that they are normally distributed.

**Confidence interval of the mean.** Lap times are skewed by the mistakes, and sessions are short.
The interval is a *studentised bootstrap*: the laps are drawn again with replacement, and the mean
of each draw is compared with the original one in units of its own standard error. On sessions of
5 to 50 laps of the virtual drivers, it covers the true mean 94 to 96 times out of 100, against 82
to 94 for the usual percentile bootstrap, which is too narrow for short sessions. See
``docs/STATISTICS.md``.

**Dependence.** The bootstrap assumes that the values are independent. This holds for the laps of
:func:`~chrono.drivers.session.simulate_session`, each drawn from its own generator. For laps in a
row, ``block`` averages the values by groups of consecutive laps first, and draws the groups.

**Confidence interval of the median.** It lies between two order statistics whose ranks come from
the binomial distribution: exact for any continuous distribution of independent values.

The draws use a fixed seed: the same laps always give the same interval.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.special import bdtr

from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError
from chrono.tracks.geometry import FloatArray

QUANTILES = (0.05, 0.25, 0.75, 0.95)
CONFIDENCE = 0.95
#: Fewest values for which the bootstrap means something.
MINIMUM_SAMPLE = 5
RESAMPLES = 4000
_SEED = 20_260_101
#: Values drawn at once, to bound the memory.
_CHUNK = 4_000_000


@dataclass(frozen=True, slots=True)
class Interval:
    """Confidence interval, with the method that gave it."""

    low: float
    high: float
    level: float
    method: str

    def excludes_zero(self, tolerance: float = 1e-9) -> bool:
        """Whether the sign is known. Rounding errors on equal values are not a difference."""
        return self.low > tolerance or self.high < -tolerance


@dataclass(frozen=True, slots=True)
class Distribution:
    """Description of a series of values, in their order."""

    count: int
    mean: float
    median: float
    #: Unbiased variance and its square root, ``None`` for a single value.
    variance: float | None
    std: float | None
    quantiles: dict[str, float]
    minimum: float
    maximum: float
    #: ``None`` below ``MINIMUM_SAMPLE`` values, or groups of values.
    mean_interval: Interval | None
    #: ``None`` if there are too few values for the level asked for.
    median_interval: Interval | None
    #: Correlation between consecutive values, ``None`` below ten values.
    autocorrelation: float | None

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def describe(
    values: Sequence[float] | FloatArray, *, level: float = CONFIDENCE, block: int = 1
) -> Distribution | None:
    """Describe a series. ``None`` for an empty one: there is nothing to say."""
    data = _checked(values, level, block)
    if not len(data):
        return None
    spread = len(data) > 1
    return Distribution(
        count=len(data),
        mean=float(data.mean()),
        median=float(np.median(data)),
        variance=float(data.var(ddof=1)) if spread else None,
        std=float(data.std(ddof=1)) if spread else None,
        quantiles={f"{q:g}": float(np.quantile(data, q)) for q in QUANTILES},
        minimum=float(data.min()),
        maximum=float(data.max()),
        mean_interval=mean_interval(data, level=level, block=block),
        median_interval=median_interval(data, level=level),
        autocorrelation=autocorrelation(data),
    )


def mean_interval(
    values: Sequence[float] | FloatArray, *, level: float = CONFIDENCE, block: int = 1
) -> Interval | None:
    """Studentised bootstrap interval of the mean, ``None`` if there are too few values."""
    data = _checked(values, level, block)
    if block > 1:
        groups = len(data) // block
        # The first values are left out if the last group would not be full.
        data = data[len(data) - groups * block :].reshape(groups, block).mean(axis=1)
    if len(data) < MINIMUM_SAMPLE:
        return None
    method = "bootstrap studentisé" + (f", blocs de {block} tours" if block > 1 else "")
    center, error = float(data.mean()), _standard_error(data)
    if error == 0.0:
        return Interval(center, center, level, method)
    ratios = _studentised(data, np.random.default_rng(_SEED))
    return _interval(center, error, ratios, level, method)


def difference_interval(
    reference: Sequence[float] | FloatArray,
    other: Sequence[float] | FloatArray,
    *,
    level: float = CONFIDENCE,
) -> Interval | None:
    """Interval of the mean of ``other`` minus the mean of ``reference``, two separate series."""
    first, second = (_checked(values, level, 1) for values in (reference, other))
    if min(len(first), len(second)) < MINIMUM_SAMPLE:
        return None
    method = "bootstrap studentisé de deux séries"
    center = float(second.mean() - first.mean())
    error = math.hypot(_standard_error(first), _standard_error(second))
    if error == 0.0:
        return Interval(center, center, level, method)
    generator = np.random.default_rng(_SEED)
    gaps, squares = np.zeros(RESAMPLES), np.zeros(RESAMPLES)
    for sign, data in ((-1.0, first), (1.0, second)):
        means, errors = _resample(data, generator)
        gaps += sign * means
        squares += errors**2
    kept = squares > 0
    return _interval(center, error, (gaps[kept] - center) / np.sqrt(squares[kept]), level, method)


def median_interval(
    values: Sequence[float] | FloatArray, *, level: float = CONFIDENCE
) -> Interval | None:
    """Interval of the median between two order statistics, ``None`` if there are too few values."""
    data = np.sort(_checked(values, level, 1))
    # Largest rank such that each side leaves out less than half of the risk.
    ranks = np.arange(len(data) + 1)
    rank = int(np.searchsorted(bdtr(ranks, len(data), 0.5), 0.5 * (1.0 - level)))
    if rank < 1:
        return None
    low, high = float(data[rank - 1]), float(data[len(data) - rank])
    return Interval(low, high, level, "statistiques d'ordre")


def autocorrelation(values: FloatArray) -> float | None:
    """Correlation between each value and the next one."""
    centred = values - values.mean() if len(values) else values
    power = float((centred**2).sum())
    if len(values) < 10 or power <= 0.0:
        return None
    return float((centred[1:] * centred[:-1]).sum() / power)


def _checked(values: Sequence[float] | FloatArray, level: float, block: int) -> FloatArray:
    check_number("level", level, gt=0.5, lt=1)
    check_number("block", block, ge=1)
    data = np.asarray(values, dtype=np.float64)
    if data.ndim != 1 or not np.isfinite(data).all():
        raise ConfigurationError("statistiques : série de valeurs finies attendue")
    return data


def _standard_error(data: FloatArray) -> float:
    spread = float(data.std(ddof=1))
    # Rounding errors on equal values are not a dispersion.
    return (
        0.0 if spread <= 1e-12 * max(1.0, float(np.abs(data).max())) else spread / len(data) ** 0.5
    )


def _resample(data: FloatArray, generator: np.random.Generator) -> tuple[FloatArray, FloatArray]:
    """Means and standard errors of series drawn from ``data`` with replacement."""
    size = max(1, min(RESAMPLES, _CHUNK // len(data)))
    means, errors = [], []
    for start in range(0, RESAMPLES, size):
        rows = min(size, RESAMPLES - start)
        drawn = data[generator.integers(0, len(data), (rows, len(data)))]
        means.append(drawn.mean(axis=1))
        errors.append(drawn.std(axis=1, ddof=1) / len(data) ** 0.5)
    return np.concatenate(means), np.concatenate(errors)


def _studentised(data: FloatArray, generator: np.random.Generator) -> FloatArray:
    means, errors = _resample(data, generator)
    kept = errors > 1e-9 * _standard_error(data)
    return np.asarray((means[kept] - data.mean()) / errors[kept])


def _interval(
    center: float, error: float, ratios: FloatArray, level: float, method: str
) -> Interval:
    low, high = np.quantile(ratios, [0.5 * (1.0 - level), 0.5 * (1.0 + level)]).tolist()
    return Interval(center - high * error, center - low * error, level, method)
