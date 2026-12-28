"""Regularisation of measured reference points.

Interpolating noisy points amplifies their noise: the curvature is a second derivative. Here a
periodic quintic spline ``p(t)``, with one knot per point ``q_i``, minimises::

    Σ |p(t_i) - q_i|² + λ ∫ |p'''(t)|² dt

The third derivative is close to the rate of change of the curvature, so straights, arcs and
clothoids are penalised little. ``λ`` minimises an estimate of the error made on the true points
(see :func:`_strength`), hence no manual tuning. The parameter ``t`` is the cumulated chord length.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import BSpline
from scipy.linalg import eigh

FloatArray = NDArray[np.float64]

_DEGREE = 5
_PENALISED_DERIVATIVE = 3
#: Points returned for each measured point, enough for the cubic spline that follows.
_DENSITY = 3
_GAUSS_X, _GAUSS_W = np.polynomial.legendre.leggauss(3)


def smooth_points(points: FloatArray, noise_m: float | None) -> FloatArray:
    """Smooth the points of a closed line and resample it three times more finely.

    ``noise_m`` is the standard deviation of the error on each coordinate. With ``None``, the noise
    is estimated by cross-validation, which is less accurate.
    """
    chords = np.hypot(*(np.roll(points, -1, axis=0) - points).T)
    knots = np.concatenate([[0.0], np.cumsum(chords)])
    data = _basis(knots, knots[:-1], 0)
    middle, half = 0.5 * (knots[1:] + knots[:-1]), 0.5 * chords
    nodes = (middle[:, None] + half[:, None] * _GAUSS_X).ravel()
    weights = (half[:, None] * _GAUSS_W).ravel()
    third = _basis(knots, nodes, _PENALISED_DERIVATIVE) * np.sqrt(weights)[:, None]

    # In the generalised eigenbasis, smoothing multiplies each component by 1 / (1 + λ e).
    values, vectors = eigh(third.T @ third, data.T @ data)
    values = np.maximum(values, 0.0)
    components = vectors.T @ (data.T @ points)
    strength = _strength(values, (components**2).sum(axis=1), noise_m)
    coefficients = vectors @ (components / (1.0 + strength * values)[:, None])
    count = _DENSITY * len(points)
    smoothed: FloatArray = _basis(knots, knots[-1] / count * np.arange(count), 0) @ coefficients
    return smoothed


def _strength(values: FloatArray, energy: FloatArray, noise_m: float | None) -> float:
    """Regularisation that minimises the estimated error of the smoothed points.

    With ``RSS`` the squared residuals and ``D`` the degrees of freedom left to each coordinate:

    * known noise σ: ``RSS / 2N + 2 σ² D / N`` (unbiased predictive risk, Mallows' Cp);
    * unknown noise: ``RSS / (1 - D / N)²`` (generalised cross-validation).
    """
    count = len(values)
    typical = float(np.median(values[values > 1e-12 * values.max()]))
    strengths = np.logspace(-8, 14, 551) / typical
    keep = 1.0 / (1.0 + strengths[:, None] * values)
    residuals = ((1.0 - keep) ** 2 @ energy) / (2 * count)
    freedom = keep.sum(axis=1) / count
    if noise_m is None:
        score = residuals / np.maximum(1.0 - freedom, 1e-9) ** 2
    else:
        score = residuals + 2.0 * noise_m**2 * freedom
    return float(strengths[int(np.argmin(score))])


def _basis(knots: FloatArray, parameter: FloatArray, derivative: int) -> FloatArray:
    """Values at ``parameter`` of the periodic B-splines built on the knots, one per column."""
    count, period = len(knots) - 1, knots[-1]
    extended = np.concatenate(
        [knots[-_DEGREE - 1 : -1] - period, knots, knots[1 : _DEGREE + 1] + period]
    )
    open_basis = BSpline(extended, np.eye(count + _DEGREE), _DEGREE)(parameter, derivative)
    periodic = np.array(open_basis[:, :count])
    periodic[:, :_DEGREE] += open_basis[:, count:]
    return periodic
