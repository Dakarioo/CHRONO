"""Bracketed search for the last admissible value of a scalar constraint."""

from __future__ import annotations

from collections.abc import Callable

from chrono.core.errors import SolverError


def last_feasible(
    excess: Callable[[float], float],
    low: float,
    below: float,
    high: float,
    above: float,
    tolerance: float,
) -> float:
    """Largest value of ``[low, high]`` where ``excess`` is not positive.

    ``below = excess(low)`` must not be positive and ``above = excess(high)`` must be. The function
    crosses zero once and may jump there. The admissible end of the bracket is returned, so the
    constraint is never exceeded.

    Regula falsi with the Illinois correction: the weight of an end that stays twice is halved. One
    step out of three is a bisection, so the width of the bracket always tends to zero.
    """
    weight_low = weight_high = 1.0
    for iteration in range(1, 200):
        if below >= -tolerance:
            return low
        f_low, f_high = weight_low * below, weight_high * above
        middle = high - f_high * (high - low) / (f_high - f_low)
        if iteration % 3 == 0 or not low < middle < high:
            middle = 0.5 * (low + high)
            if not low < middle < high:  # The bounds are neighbouring floats: a jump.
                return low
        value = excess(middle)
        if value <= 0.0:
            weight_high = 0.5 * weight_high if weight_low == 1.0 else 1.0
            low, below, weight_low = middle, value, 1.0
        else:
            weight_low = 0.5 * weight_low if weight_high == 1.0 else 1.0
            high, above, weight_high = middle, value, 1.0
    raise SolverError("la recherche d'une limite n'a pas convergé")
