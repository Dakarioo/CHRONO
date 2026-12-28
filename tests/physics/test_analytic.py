"""Problems with a closed-form solution. The expected values never come from the engine."""

import pytest

from chrono.validation.analytic import (
    CHECKS,
    AnalyticCheck,
    acceleration_at_constant_power,
    braking_distance,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda check: check.__name__)
def test_engine_matches_the_exact_solution(check) -> None:  # type: ignore[no-untyped-def]
    result = check(0.5)
    assert result.passed, f"{result.name} : écart relatif {result.relative_error:.2e}"


@pytest.mark.parametrize("check", [acceleration_at_constant_power, braking_distance])
def test_error_is_proportional_to_the_step(check) -> None:  # type: ignore[no-untyped-def]
    """The scheme is announced as first order: halving the step must halve the error."""
    errors = [check(step).relative_error for step in (1.0, 0.5, 0.25)]
    assert errors[0] / errors[1] == pytest.approx(2.0, abs=0.1)
    assert errors[1] / errors[2] == pytest.approx(2.0, abs=0.1)


def test_a_wrong_result_is_detected() -> None:
    assert not AnalyticCheck("x", "y", expected=1.0, computed=1.01, tolerance=1e-3).passed
    assert not AnalyticCheck("x", "y", expected=1.0, computed=float("nan"), tolerance=1.0).passed
