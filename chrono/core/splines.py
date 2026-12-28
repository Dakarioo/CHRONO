"""Periodic B-splines shared by the smoothing of points and by the trajectories."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import BSpline

FloatArray = NDArray[np.float64]


def periodic_basis(
    knots: FloatArray, parameter: FloatArray, *, derivative: int, degree: int
) -> FloatArray:
    """Values at ``parameter`` of the periodic B-splines built on ``knots``, one per column.

    ``knots`` goes from the start to the end of the period, both included, so there is one spline
    less than knots. The parameters must lie within them.
    """
    count, period = len(knots) - 1, knots[-1] - knots[0]
    extended = np.concatenate(
        [knots[-degree - 1 : -1] - period, knots, knots[1 : degree + 1] + period]
    )
    open_basis = BSpline(extended, np.eye(count + degree), degree)(parameter, derivative)
    periodic = np.array(open_basis[:, :count])
    periodic[:, :degree] += open_basis[:, count:]
    return periodic
