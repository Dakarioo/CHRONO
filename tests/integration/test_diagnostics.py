"""Diagnostics of drivers whose only imperfection is known."""

from __future__ import annotations

import csv
import dataclasses
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from chrono import (
    LapResult,
    SessionResult,
    load_driver,
    load_track,
    load_vehicle,
    simulate_session,
)
from chrono.analysis import explain_session, session_data
from chrono.core.errors import ConfigurationError
from chrono.diagnostics import (
    Diagnosis,
    DiagnosticThresholds,
    Evidence,
    Finding,
    FindingKind,
    Reliability,
    diagnose_performance,
    diagnose_session,
    diagnose_setup,
)
from chrono.telemetry import lap_trace

Driven = Callable[..., SessionResult]
PLACES = [("touring_race", "technical"), ("prototype", "fast"), ("club_sport", "oval")]


def main_kind(diagnosis: Diagnosis) -> FindingKind:
    """Most expensive problem, all corners together."""
    costs: dict[FindingKind, float] = {}
    for item in diagnosis.findings:
        costs[item.kind] = costs.get(item.kind, 0.0) + item.loss_per_lap_s
    for pattern in diagnosis.patterns:
        costs[pattern.kind] = pattern.loss_per_lap_s
    return max(costs, key=lambda kind: costs[kind])


def check_sums(diagnosis: Diagnosis) -> None:
    parts = diagnosis.reported_s + diagnosis.occasional_s + diagnosis.unexplained_s
    assert parts == pytest.approx(diagnosis.gap_s, abs=1e-12)


@pytest.mark.parametrize(("vehicle", "track"), PLACES)
def test_a_perfect_driver_has_no_problem(driven: Driven, vehicle: str, track: str) -> None:
    diagnosis = diagnose_session(driven(vehicle, track, "reference", 6))
    assert diagnosis.findings == ()
    assert diagnosis.patterns == ()
    assert diagnosis.irregularities == ()
    assert abs(diagnosis.gap_s) < 0.01
    check_sums(diagnosis)


@pytest.mark.parametrize(("vehicle", "track"), PLACES)
@pytest.mark.parametrize(
    ("defect", "kind"),
    [
        (("braking_bias_s", -0.15), FindingKind.EARLY_BRAKING),
        (("braking_bias_s", 0.03), FindingKind.LATE_BRAKING),
        (("grip_usage", 0.94), FindingKind.UNUSED_GRIP),
    ],
    ids=["early", "late", "grip"],
)
def test_the_only_imperfection_is_the_main_problem(
    driven: Driven, vehicle: str, track: str, defect: tuple[str, float], kind: FindingKind
) -> None:
    diagnosis = diagnose_session(driven(vehicle, track, "reference", 6, defect))
    assert main_kind(diagnosis) is kind
    # Most of the loss is named, and never blamed on the opposite defect.
    named = [p.loss_per_lap_s for p in diagnosis.patterns if p.kind is kind] + [
        f.loss_per_lap_s
        for f in diagnosis.findings
        if f.kind is kind and kind not in {p.kind for p in diagnosis.patterns}
    ]
    assert sum(named) > 0.65 * diagnosis.gap_s
    opposite = {FindingKind.EARLY_BRAKING, FindingKind.LATE_BRAKING} - {kind}
    assert not opposite & {item.kind for item in diagnosis.findings}
    check_sums(diagnosis)


def test_a_lateral_imprecision_is_seen_but_not_costed(driven: Driven) -> None:
    session = driven("touring_race", "technical", "reference", 10, ("lateral_precision_m", 0.3))
    diagnosis = diagnose_session(session)
    (irregular,) = diagnosis.irregularities
    assert irregular.name == "apex_offset"
    assert irregular.confirmation is None
    assert "ne peut pas être tiré" in irregular.statement
    known = diagnose_session(session, counterfactual=explain_session(session))
    (irregular,) = known.irregularities
    assert irregular.confirmation is not None
    assert irregular.confirmation.dimension == "lateral"


@pytest.fixture(scope="module")
def early(driven: Driven) -> SessionResult:
    return driven("touring_race", "technical", "reference", 6, ("braking_bias_s", -0.15))


def test_everything_that_a_finding_must_hold(early: SessionResult) -> None:
    diagnosis = diagnose_session(early, counterfactual=explain_session(early))
    assert diagnosis.context.run_id == early.session_id
    for item in diagnosis.findings:
        assert (item.track_id, item.vehicle_id) == ("technical", "touring_race")
        assert (item.driver_id, item.run_id) == ("isolated", early.session_id)
        assert item.id == f"isolated/T{item.corner}/{item.kind.value}"
        assert item.laps
        assert item.laps_analysed == 6
        assert item.sector in (1, 2, 3)
        assert item.observations
        assert item.reference
        assert item.method
        assert item.hypotheses
        assert item.limits
        assert item.experiment is not None
        assert item.experiment.measure
        assert "gagn" not in item.experiment.text
        assert item.loss_per_lap_s == pytest.approx(item.loss_s * item.frequency)
    first = diagnosis.findings[0]
    assert first.evidence is Evidence.DIRECT
    assert first.reliability is Reliability.REPEATED
    assert first.interval is not None
    assert first.interval.low <= first.loss_per_lap_s <= first.interval.high
    assert first.confirmation is not None
    assert first.confirmation.dimension == "braking_point"
    assert first.confirmation.confirmed
    priorities = [item.priority for item in diagnosis.findings]
    assert priorities == sorted(priorities)
    # The loss of a corner is the one that the clock measures there.
    (pattern,) = diagnosis.patterns
    assert set(pattern.findings) == {item.id for item in diagnosis.findings}
    assert pattern.loss_per_lap_s >= sum(item.loss_per_lap_s for item in diagnosis.findings) - 1e-12


def test_measures_quoted_by_a_finding(early: SessionResult) -> None:
    diagnosis = diagnose_session(early)
    item = diagnosis.findings[0]
    shift = next(o for o in item.observations if o.name == "braking_point")
    assert shift.reference is not None
    assert shift.difference is not None
    assert shift.difference < -3.0
    assert shift.observed == pytest.approx(shift.reference + shift.difference)
    entry = next(o for o in item.observations if o.name == "entry_speed")
    trace = session_data(early).trace(item.laps[0])
    corner = session_data(early).layout.corners[(item.corner or 0) - 1]  # type: ignore[union-attr]
    speed = float(trace.speed_at(np.array(corner.start_m)))
    assert entry.observed == pytest.approx(speed, abs=0.05)


def test_one_lap_proves_nothing_about_the_others(early: SessionResult) -> None:
    diagnosis = diagnose_performance(early.reference, early.trace(1))
    assert diagnosis.findings
    assert {item.reliability for item in diagnosis.findings} == {Reliability.SINGLE_LAP}
    assert diagnosis.reliable == ()
    assert "un seul tour" in " ".join(diagnosis.findings[0].limits)
    itself = diagnose_performance(early.trace(1), early.trace(1))
    assert itself.findings == ()
    assert itself.gap_s == 0.0


def test_a_few_laps_are_not_enough(driven: Driven) -> None:
    session = driven("touring_race", "technical", "reference", 3, ("braking_bias_s", -0.15))
    diagnosis = diagnose_session(session)
    assert {item.reliability for item in diagnosis.findings} == {Reliability.INSUFFICIENT}
    assert any("trop peu" in note for note in diagnosis.notes)


def test_thresholds_hide_what_is_too_small(early: SessionResult) -> None:
    every = diagnose_session(early)
    strict = diagnose_session(early, thresholds=DiagnosticThresholds(time_loss_s=0.08))
    assert 0 < len(strict.findings) < len(every.findings)
    assert all(item.loss_per_lap_s >= 0.08 for item in strict.findings)
    assert strict.gap_s == every.gap_s
    check_sums(strict)
    blind = diagnose_session(early, thresholds=DiagnosticThresholds(time_loss_s=5.0))
    assert blind.findings == ()
    assert blind.unexplained_s == pytest.approx(every.gap_s)


def test_references(early: SessionResult) -> None:
    best = diagnose_session(early, "best")
    assert len(best.laps) == 5
    assert best.gap_s >= 0.0
    lap = diagnose_session(early, early.trace(2))
    assert lap.reference == early.trace(2).label
    with pytest.raises(ConfigurationError, match="inconnue"):
        diagnose_session(early, "fastest")


def test_telemetry_with_missing_channels(early: SessionResult) -> None:
    trace, engine = early.trace(1), lap_trace(early.reference)
    bare = dataclasses.replace(trace, channels={}, lateral_offset_m=None)
    diagnosis = diagnose_performance(engine, bare)
    assert len(diagnosis.notes) == 5
    # Without the forces, the braking point is unknown: no rule may speak of it.
    braking = {FindingKind.EARLY_BRAKING, FindingKind.LATE_BRAKING, FindingKind.LONG_BRAKING}
    assert not braking & {item.kind for item in diagnosis.findings}
    check_sums(diagnosis)


def test_incompatible_laps(early: SessionResult, bundled_lap: Callable[..., LapResult]) -> None:
    with pytest.raises(ConfigurationError, match="circuit"):
        diagnose_performance(bundled_lap("touring_race", "oval"), early.trace(1))
    unknown = dataclasses.replace(early.trace(1), context=type(early.trace(1).context)())
    with pytest.raises(ConfigurationError, match="virages inconnus"):
        diagnose_performance(unknown, unknown)


def test_a_counterfactual_of_another_session(early: SessionResult, driven: Driven) -> None:
    other = explain_session(driven("touring_race", "oval", "reference", 3))
    with pytest.raises(ConfigurationError, match="autre session"):
        diagnose_session(early, counterfactual=other)


def test_memory_and_files_give_the_same_findings(early: SessionResult, tmp_path: Path) -> None:
    early.export(tmp_path / "session", telemetry="all")
    computed, read = diagnose_session(early), diagnose_session(tmp_path / "session")
    # Samples 0.05 s apart move the braking points by up to 1 m: a loss may change of name at the
    # threshold, neither of place nor of size.
    assert [item.corner for item in read.findings] == [item.corner for item in computed.findings]
    for a, b in zip(computed.findings, read.findings, strict=True):
        assert b.loss_per_lap_s == pytest.approx(a.loss_per_lap_s, abs=1e-3)
    assert main_kind(read) is main_kind(computed)
    # Only the best lap was kept: the diagnosis says it.
    early.export(tmp_path / "light")
    light = diagnose_session(tmp_path / "light")
    assert len(light.laps) == 1
    assert "1 tours valides sur 6" in light.notes[0]


def test_the_export_of_a_diagnosis(early: SessionResult, tmp_path: Path) -> None:
    diagnosis = diagnose_session(early)
    diagnosis.export(tmp_path)
    data = json.loads((tmp_path / "diagnosis.json").read_text(encoding="utf-8"))
    assert (data["format"], data["version"]) == ("chrono-diagnosis", "1.0.0")
    assert data["thresholds"] == diagnosis.thresholds.to_dict()
    assert [item["id"] for item in data["findings"]] == [item.id for item in diagnosis.findings]
    with (tmp_path / "findings.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["id"] for row in rows] == [item.id for item in diagnosis.findings]


def test_another_car_is_not_a_defect_of_the_driver(
    bundled_lap: Callable[..., LapResult],
) -> None:
    car = load_vehicle("touring_race")
    weak = car.with_overrides({"engine.max_power_kw": 0.8 * car.engine.max_power_kw})
    session = simulate_session(weak, load_track("fast"), load_driver("reference"), 5)
    diagnosis = diagnose_session(session, lap_trace(bundled_lap("touring_race", "fast")))
    assert {item.kind for item in diagnosis.findings} == {
        FindingKind.POWER_LIMITED,
        FindingKind.CARRIED_SPEED,
    }
    assert main_kind(diagnosis) is FindingKind.POWER_LIMITED
    for item in diagnosis.findings:
        if item.kind is FindingKind.POWER_LIMITED:
            assert item.evidence is Evidence.HYPOTHESIS
            assert not item.correctable


# Setup --------------------------------------------------------------------------------------------


def test_setup_findings_come_from_computed_laps(driven: Driven) -> None:
    session = driven("prototype", "oval", "reference", 5)
    findings = diagnose_setup(load_vehicle("prototype"), load_track("oval"), session=session)
    assert findings
    for item in findings:
        assert isinstance(item, Finding)
        assert item.kind is FindingKind.SETUP
        assert item.evidence is Evidence.HYPOTHESIS
        assert item.reliability is Reliability.COMPUTED
        assert item.loss_s >= DiagnosticThresholds().time_loss_s
        assert item.confirmation is not None
        assert item.run_id == session.session_id
        # The driver is perfect: he gains what the engine announces.
        assert item.confirmation.gain_s == pytest.approx(item.loss_s, rel=0.1)
    strict = DiagnosticThresholds(time_loss_s=5.0)
    assert diagnose_setup(load_vehicle("prototype"), load_track("oval"), thresholds=strict) == ()
