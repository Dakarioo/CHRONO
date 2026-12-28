"""Rules that name a loss, on gaps written by hand."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from chrono.core.errors import ConfigurationError
from chrono.diagnostics import (
    CornerGap,
    DiagnosticThresholds,
    FindingKind,
    classify,
    load_thresholds,
)
from chrono.diagnostics.wording import WORDINGS, number

THRESHOLDS = DiagnosticThresholds()


def gap(**values: object) -> CornerGap:
    """A corner without any difference, except the given ones."""
    losses = dict.fromkeys(("approach", "entry", "apex", "exit", "straight"), 0.0)
    losses |= values.pop("losses", {})  # type: ignore[operator]
    neutral = CornerGap(
        corner=1,
        losses_s=losses,  # type: ignore[arg-type]
        braking_shift_m=0.0,
        braking_duration_s=0.0,
        needless_braking=False,
        same_car=True,
        flat_out=False,
        entry_speed_mps=0.0,
        minimum_speed_mps=0.0,
        exit_speed_mps=0.0,
        top_speed_mps=0.0,
        acceleration_shift_m=0.0,
        apex_offset_m=0.0,
        grip_usage=0.0,
        curvature=0.0,
        power_limited=0.2,
        traction_limited=0.2,
    )
    return dataclasses.replace(neutral, **values)  # type: ignore[arg-type]


BEFORE, MIDDLE, AFTER = {"approach": 0.05}, {"apex": 0.05}, {"exit": 0.02, "straight": 0.03}
SLOW = {"minimum_speed_mps": -1.0, "losses": MIDDLE}
CASES = [
    (FindingKind.EARLY_BRAKING, {"braking_shift_m": -8.0, "losses": BEFORE}),
    (
        FindingKind.EARLY_BRAKING,
        {"braking_shift_m": None, "needless_braking": True, "losses": BEFORE},
    ),
    (FindingKind.LONG_BRAKING, {"braking_duration_s": 0.4, "losses": BEFORE}),
    (FindingKind.SLOW_ENTRY, {"entry_speed_mps": -1.0, "losses": BEFORE}),
    (FindingKind.LATE_BRAKING, SLOW | {"braking_shift_m": 5.0}),
    (FindingKind.LATE_BRAKING, SLOW | {"entry_speed_mps": 1.0}),
    (FindingKind.LATE_BRAKING, SLOW | {"braking_shift_m": 1.5, "braking_duration_s": 0.4}),
    (FindingKind.LONG_BRAKING, SLOW | {"braking_duration_s": 0.4}),
    (FindingKind.UNUSED_GRIP, SLOW | {"grip_usage": -0.05}),
    (FindingKind.UNFAVOURABLE_LINE, SLOW | {"curvature": 0.05}),
    (FindingKind.UNFAVOURABLE_LINE, {"curvature": 0.05, "losses": MIDDLE}),
    (FindingKind.MISSED_APEX, SLOW | {"apex_offset_m": -0.8}),
    (FindingKind.MISSED_APEX, {"apex_offset_m": 0.8, "losses": MIDDLE}),
    (FindingKind.LOW_MINIMUM_SPEED, SLOW),
    (
        FindingKind.CARRIED_SPEED,
        SLOW | {"flat_out": True, "entry_speed_mps": -1.0, "braking_shift_m": None},
    ),
    (FindingKind.LATE_ACCELERATION, {"acceleration_shift_m": 9.0, "losses": AFTER}),
    (
        FindingKind.POOR_EXIT,
        {"exit_speed_mps": -1.0, "top_speed_mps": -0.4, "losses": AFTER},
    ),
    (
        FindingKind.TRACTION_LIMITED,
        {"top_speed_mps": -1.0, "traction_limited": 0.8, "losses": AFTER},
    ),
    (
        FindingKind.POWER_LIMITED,
        {"top_speed_mps": -1.0, "power_limited": 0.8, "same_car": False, "losses": AFTER},
    ),
    (
        FindingKind.SLOW_ACCELERATION,
        {"top_speed_mps": -1.0, "power_limited": 0.8, "losses": AFTER},
    ),
    (FindingKind.SLOW_ACCELERATION, {"top_speed_mps": -1.0, "losses": AFTER}),
]


@pytest.mark.parametrize(("kind", "values"), CASES, ids=[str(kind) for kind, _ in CASES])
def test_each_problem_has_its_own_signature(kind: FindingKind, values: dict[str, object]) -> None:
    found = classify(gap(**values), THRESHOLDS)
    assert [item.kind for item in found] == [kind]
    assert found[0].loss_s == pytest.approx(0.05)


def test_no_loss_no_problem() -> None:
    assert classify(gap(), THRESHOLDS) == ()
    # Everything differs, but nothing is lost.
    different = gap(braking_shift_m=-20.0, entry_speed_mps=-3.0, minimum_speed_mps=-3.0)
    assert classify(different, THRESHOLDS) == ()
    small = gap(braking_shift_m=-20.0, losses={"approach": 0.99 * THRESHOLDS.time_loss_s})
    assert classify(small, THRESHOLDS) == ()
    # A loss without any sign is left unexplained.
    assert classify(gap(losses=BEFORE), THRESHOLDS) == ()


def test_problems_of_separate_phases_are_all_reported() -> None:
    both = gap(braking_shift_m=-8.0, acceleration_shift_m=9.0, losses=BEFORE | AFTER)
    found = classify(both, THRESHOLDS)
    assert [item.kind for item in found] == [
        FindingKind.EARLY_BRAKING,
        FindingKind.LATE_ACCELERATION,
    ]
    phases = [name for item in found for name in item.phases]
    assert len(phases) == len(set(phases))
    assert sum(item.loss_s for item in found) == pytest.approx(both.total_s)


def test_missing_channels_are_not_guessed() -> None:
    unknown = gap(
        **SLOW,
        grip_usage=None,
        curvature=None,
        apex_offset_m=None,
        braking_shift_m=None,
        braking_duration_s=None,
        power_limited=None,
        traction_limited=None,
    )
    assert [item.kind for item in classify(unknown, THRESHOLDS)] == [FindingKind.LOW_MINIMUM_SPEED]


def test_every_kind_has_a_wording() -> None:
    assert set(WORDINGS) == set(FindingKind) - {FindingKind.SETUP}


def test_numbers_in_french() -> None:
    assert number(0.1234, "s") == "0,123 s"
    assert number(-0.0001, "s") == "0,000 s"
    assert number(10.0, "m/s") == "36,0 km/h"
    assert number(0.056, "%") == "5,6 %"
    assert number(1.5, "") == "1,50"


def test_thresholds_can_be_set(tmp_path: Path) -> None:
    file = tmp_path / "seuils.yaml"
    file.write_text("time_loss_s: 0.06\nminimum_laps: 8\n", encoding="utf-8")
    thresholds = load_thresholds(file)
    assert (thresholds.time_loss_s, thresholds.minimum_laps) == (0.06, 8)
    assert thresholds.speed_mps == THRESHOLDS.speed_mps
    assert DiagnosticThresholds.from_dict(thresholds.to_dict()) == thresholds
    assert classify(gap(braking_shift_m=-8.0, losses=BEFORE), thresholds) == ()


@pytest.mark.parametrize(
    "text", ["time_loss_s: 0", "frequency: 1.5", "minimum_laps: 1", "minimum_laps: 5.5", "loss: 1"]
)
def test_invalid_thresholds(tmp_path: Path, text: str) -> None:
    file = tmp_path / "seuils.yaml"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigurationError, match=r"seuils\.yaml"):
        load_thresholds(file)
