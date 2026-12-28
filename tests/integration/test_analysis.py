"""Analysis of whole sessions: statistics, comparisons and counterfactuals."""

from __future__ import annotations

import csv
import dataclasses
import json
import shutil
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from chrono import (
    Environment,
    LapResult,
    SessionResult,
    load_driver,
    load_track,
    load_vehicle,
    simulate_session,
)
from chrono.analysis import (
    analyze_session,
    compare_many,
    compare_sessions,
    explain_session,
    paired_gain,
    pick_lap,
    restore_session,
    session_data,
)
from chrono.core.errors import ConfigurationError, ExportError

OLD = Path(__file__).parents[1] / "data" / "v0.2.0" / "session"
Driven = Callable[..., SessionResult]


@pytest.fixture(scope="module")
def session(driven: Driven) -> SessionResult:
    """Some laps count and some do not."""
    result = driven("touring_race", "technical", "erratic", 12)
    valid = sum(lap.valid for lap in result.laps)
    assert 5 <= valid < 12
    return result


@pytest.fixture(scope="module")
def exported(session: SessionResult, tmp_path_factory: pytest.TempPathFactory) -> Path:
    return session.export(tmp_path_factory.mktemp("session"), telemetry="all")


# Statistics -----------------------------------------------------------------------------------


def test_the_laps_of_a_driver_who_drifts_are_grouped(driven: Driven, tmp_path: Path) -> None:
    session = driven("touring_race", "oval", "racer_steady", 16)
    steady = analyze_session(driven("touring_race", "oval", "cautious", 16))
    for source in (session, session.export(tmp_path / "session")):
        analysis = analyze_session(source)
        valid = sum(lap.valid for lap in session.laps)
        assert valid >= 15
        assert analysis.block == valid // 5
        assert analysis.lap_times is not None
        assert analysis.lap_times.mean_interval is not None
        assert "blocs de 3 tours" in analysis.lap_times.mean_interval.method
        assert any("dérive" in text for text in analysis.warnings)
        assert analyze_session(source, block=1).block == 1
    assert steady.block == 1
    assert not any("dérive" in text for text in steady.warnings)
    gap = compare_sessions(session, driven("touring_race", "oval", "cautious", 16))
    assert any("dérive" in text for text in gap.warnings)


def test_only_valid_laps_count(session: SessionResult) -> None:
    analysis = analyze_session(session)
    times = np.array([lap.lap_time_s for lap in session.laps if lap.valid])
    assert analysis.lap_times is not None
    assert analysis.lap_times.count == len(times)
    assert analysis.lap_times.mean == pytest.approx(times.mean())
    assert analysis.lap_times.std == pytest.approx(times.std(ddof=1))
    assert analysis.invalid_rate == pytest.approx(1 - len(times) / 12)
    low, high = analysis.invalid_rate_interval.low, analysis.invalid_rate_interval.high
    assert 0.0 < low < analysis.invalid_rate < high < 1.0
    assert analysis.best_lap is not None
    assert analysis.best_lap.lap_time_s == times.min()
    assert analysis.reference_lap == analysis.best_lap.number
    assert analysis.gaps_s.min() == 0.0


def test_the_parts_of_the_lap(session: SessionResult) -> None:
    analysis = analyze_session(session, "engine")
    assert analysis.lap_times is not None
    for parts in (analysis.sector_statistics, analysis.zone_statistics):
        assert sum(part.times.mean for part in parts) == pytest.approx(analysis.lap_times.mean)
        assert sum(part.reference_s or 0.0 for part in parts) == pytest.approx(
            session.reference.lap_time_s
        )
        for part in parts:
            lap = analysis.data.lap(part.best_lap)
            values = lap.sector_times_s if part.kind == "sector" else lap.zone_times_s
            assert part.times.minimum == pytest.approx(values[parts.index(part)])


def test_the_theoretical_best(session: SessionResult) -> None:
    analysis = analyze_session(session)
    sectors, zones = analysis.theoretical_best, analysis.theoretical_best_by_zone
    assert sectors is not None
    assert zones is not None
    assert analysis.lap_times is not None
    # More parts can only lower a sum of minima.
    assert zones.time_s <= sectors.time_s <= analysis.lap_times.minimum
    assert sectors.gain_s == pytest.approx(analysis.lap_times.minimum - sectors.time_s)
    assert len(sectors.limits) == 3


@pytest.mark.parametrize("reference", ["engine", "best", "median", 2])
def test_every_reference(session: SessionResult, reference: str | int) -> None:
    analysis = analyze_session(session, reference)
    if reference == "engine":
        assert analysis.reference_lap is None
        assert analysis.reference_s == session.reference.lap_time_s
    if reference == 2:
        assert analysis.reference_lap == 2
        assert analysis.reference_choice == "lap"
    if reference == "median":
        assert (analysis.gaps_s < 0).sum() <= 0.5 * len(analysis.gaps_s)
    with pytest.raises(ConfigurationError, match="référence"):
        analyze_session(session, "fastest")
    with pytest.raises(ConfigurationError, match="tour 99"):
        analyze_session(session, 99)


def test_a_session_and_its_export_say_the_same(session: SessionResult, exported: Path) -> None:
    computed, read = analyze_session(session, "engine"), analyze_session(exported, "engine")
    assert read.data.context.identity() == computed.data.context.identity()
    assert read.reference_s == pytest.approx(computed.reference_s, abs=1e-6)
    assert read.lap_times is not None
    assert computed.lap_times is not None
    assert read.lap_times.mean == pytest.approx(computed.lap_times.mean, abs=1e-6)
    assert read.lap_times.mean_interval is not None
    assert computed.lap_times.mean_interval is not None
    assert read.lap_times.mean_interval.low == pytest.approx(
        computed.lap_times.mean_interval.low, abs=1e-5
    )
    for a, b in zip(computed.zone_statistics, read.zone_statistics, strict=True):
        assert (a.name, a.best_lap) == (b.name, b.best_lap)
        assert a.times.mean == pytest.approx(b.times.mean, abs=1e-6)
        assert a.reference_s == pytest.approx(b.reference_s, abs=1e-5)


def test_a_session_without_any_valid_lap(session: SessionResult, tmp_path: Path) -> None:
    laps = tuple(lap for lap in session.laps if not lap.valid)
    empty = dataclasses.replace(session, laps=laps)
    analysis = analyze_session(empty)
    assert analysis.lap_times is None
    assert analysis.best_lap is None
    assert analysis.theoretical_best is None
    assert analysis.reference_choice == "engine"
    assert analysis.invalid_rate == 1.0
    assert any("aucun tour valide" in text for text in analysis.warnings)
    summary = json.loads((analysis.export(tmp_path) / "analysis.json").read_text(encoding="utf-8"))
    assert summary["lap_times"] is None
    with pytest.raises(ConfigurationError, match="aucun tour valide"):
        compare_sessions(empty, session)


def test_few_laps_are_flagged(driven: Driven) -> None:
    analysis = analyze_session(driven("touring_race", "oval", "cautious", 3))
    assert analysis.lap_times is not None
    assert analysis.lap_times.mean_interval is None
    assert any("trop peu" in text for text in analysis.warnings)


def test_the_export_of_an_analysis(session: SessionResult, tmp_path: Path) -> None:
    analysis = analyze_session(session)
    analysis.export(tmp_path)
    data = json.loads((tmp_path / "analysis.json").read_text(encoding="utf-8"))
    assert (data["format"], data["version"]) == ("chrono-analysis", "1.0.0")
    assert data["session"]["run_id"] == session.session_id
    assert data["session"]["seed"] == session.seed
    with (tmp_path / "parts.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 3 + len(analysis.zone_statistics)
    assert float(rows[0]["best_s"]) == pytest.approx(
        analysis.sector_statistics[0].times.minimum, abs=1e-6
    )
    (tmp_path / "file").write_text("", encoding="utf-8")
    with pytest.raises(ExportError):
        analysis.export(tmp_path / "file")


# Sessions written on disk -----------------------------------------------------------------------


def test_an_export_of_the_previous_version() -> None:
    analysis = analyze_session(OLD)
    assert analysis.data.engine is None
    assert analysis.zone_statistics == ()
    assert any("virages inconnus" in text for text in analysis.warnings)
    assert analysis.lap_times is not None
    engine = analyze_session(OLD, "engine")
    assert engine.reference_s == analysis.data.engine_lap_time_s


@pytest.mark.parametrize(
    ("file", "old", "new", "message"),
    [
        ("session.json", '"chrono-session"', '"other"', "pas une session"),
        ("session.json", '"session_id"', '"identifier"', "illisible"),
        ("laps.csv", "\n2,", "\ndeux,", "illisible"),
        ("events.csv", None, None, "lecture impossible"),
    ],
)
def test_damaged_exports(
    exported: Path, tmp_path: Path, file: str, old: str | None, new: str | None, message: str
) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(exported, copy)
    if old is None or new is None:
        (copy / file).unlink()
    else:
        text = (copy / file).read_text(encoding="utf-8")
        assert old in text
        (copy / file).write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ConfigurationError, match=message):
        session_data(copy)


def test_missing_laps_and_telemetry(exported: Path, tmp_path: Path) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(exported, copy)
    (copy / "lap_002.csv").unlink()
    data = session_data(copy)
    assert not data.has_trace(2)
    assert data.has_trace(1)
    with pytest.raises(ConfigurationError, match="télémétrie du tour 2 absente"):
        data.trace(2)
    lines = (copy / "laps.csv").read_text(encoding="utf-8").splitlines()
    (copy / "laps.csv").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="11 tours"):
        session_data(copy)


# Comparisons ------------------------------------------------------------------------------------


def test_many_laps(session: SessionResult, tmp_path: Path) -> None:
    data = session_data(session)
    traces = [data.trace(lap.number) for lap in session.laps if lap.completed]
    result = compare_many(traces)
    times = [trace.lap_time_s for trace in traces]
    valid = [trace.lap_time_s for trace in traces if trace.context.valid]
    assert result.reference.lap_time_s == min(valid)
    assert result.gaps_s == pytest.approx(np.array(times) - min(valid), abs=1e-9)
    assert result.delta_s.shape == (len(traces), len(result.position_m))
    assert np.abs(result.delta_s[times.index(min(valid))]).max() < 1e-12
    spread = result.spread()
    assert (spread[0.05] <= spread[0.95]).all()
    result.export(tmp_path)
    summary = json.loads((tmp_path / "comparisons.json").read_text(encoding="utf-8"))
    assert summary["reference_choice"] == "best"
    assert len(summary["comparisons"]) == len(traces)
    with (tmp_path / "deltas.csv").open(encoding="utf-8") as file:
        assert file.readline().count(",") == 2 * len(traces)


def test_median_and_given_references(session: SessionResult) -> None:
    data = session_data(session)
    traces = [data.trace(lap.number) for lap in data.valid_laps]
    median = pick_lap(traces, "median")
    assert abs(median.lap_time_s - float(np.median(data.lap_times_s))) == pytest.approx(
        np.abs(data.lap_times_s - np.median(data.lap_times_s)).min()
    )
    given = compare_many(traces[:2], session.reference)
    assert given.choice == "lap"
    assert (given.gaps_s > 0).all()
    with pytest.raises(ConfigurationError, match="au moins un tour"):
        compare_many([])
    invalid = dataclasses.replace(
        traces[0], context=dataclasses.replace(traces[0].context, valid=False)
    )
    with pytest.raises(ConfigurationError, match="aucun tour valide"):
        pick_lap([invalid], "best")


def test_two_drivers(driven: Driven) -> None:
    first = driven("touring_race", "technical", "reference", 6)
    second = driven("touring_race", "technical", "cautious", 10)
    gap, back = compare_sessions(first, second), compare_sessions(second, first)
    assert gap.total.gap_s == pytest.approx(-back.total.gap_s)
    assert gap.total.reliable
    assert gap.warnings == ()
    for parts in (gap.sectors, gap.zones):
        assert sum(part.gap_s for part in parts) == pytest.approx(gap.total.gap_s)
    same = compare_sessions(second, second)
    assert same.total.gap_s == 0.0
    assert not same.total.reliable
    assert json.dumps(gap.to_dict(), allow_nan=False)


def test_incompatible_sessions(driven: Driven) -> None:
    base = driven("touring_race", "oval", "cautious", 3)
    with pytest.raises(ConfigurationError, match="circuit"):
        compare_sessions(base, driven("touring_race", "technical", "cautious", 3))
    other_car = compare_sessions(base, driven("club_sport", "oval", "cautious", 3))
    assert any("voitures différentes" in text for text in other_car.warnings)
    wet = simulate_session(
        load_vehicle("touring_race"),
        load_track("oval"),
        load_driver("cautious"),
        3,
        environment=Environment(grip_multiplier=0.8),
    )
    assert any("conditions" in text for text in compare_sessions(base, wet).warnings)


# Counterfactuals --------------------------------------------------------------------------------


def test_a_driver_without_imperfection(driven: Driven) -> None:
    result = explain_session(driven("touring_race", "oval", "reference", 3))
    assert result.ranked() == ()
    assert result.residual_s == 0.0
    assert result.total is not None
    assert result.total.mean == pytest.approx(0.0, abs=1e-12)


def test_a_single_imperfection_explains_everything(driven: Driven) -> None:
    session = driven("touring_race", "oval", "reference", 6, ("grip_usage", 0.95))
    result = explain_session(session)
    effect = result.effect("aimed_grip")
    assert [item.dimension for item in result.ranked()] == ["aimed_grip"]
    assert effect.gain is not None
    assert effect.alone is not None
    assert result.total is not None
    assert effect.gain.mean == pytest.approx(result.total.mean)
    assert effect.alone.mean == pytest.approx(effect.gain.mean)
    assert result.residual_s == pytest.approx(0.0, abs=1e-12)
    assert sum(effect.zone_gains_s) == pytest.approx(effect.gain.mean, abs=1e-9)
    # The perfect driver is the one of the reference.
    perfect = driven("touring_race", "oval", "reference", 6)
    gap = np.mean([lap.lap_time_s or 0.0 for lap in session.laps]) - np.mean(
        [lap.lap_time_s or 0.0 for lap in perfect.laps]
    )
    assert effect.gain.mean == pytest.approx(gap)


def test_effects_that_do_not_add_up(driven: Driven, tmp_path: Path) -> None:
    result = explain_session(driven("touring_race", "oval", "cautious", 6))
    assert result.total is not None
    assert result.residual_s is not None
    assert result.common_laps == 6
    gains = sum(item.gain.mean for item in result.ranked() if item.gain)
    assert result.total.mean == pytest.approx(gains + result.residual_s)
    assert abs(result.residual_s) > 0.05
    assert any("interagissent" in text for text in result.warnings)
    result.export(tmp_path)
    data = json.loads((tmp_path / "counterfactual.json").read_text(encoding="utf-8"))
    assert data["residual_s"] == result.residual_s
    with (tmp_path / "counterfactual_zones.csv").open(encoding="utf-8") as file:
        assert len(file.readline().split(",")) == 1 + len(result.zone_names)


def test_interactions_and_processes_do_not_change_the_result(driven: Driven) -> None:
    session = driven(
        "touring_race", "oval", "reference", 5, ("grip_usage", 0.96), ("command_time_s", 0.2)
    )
    alone = explain_session(session, interactions=True)
    shared = explain_session(session, interactions=True, workers=2)
    assert alone.summary() == shared.summary()
    (pair,) = alone.interactions
    assert {pair.first, pair.second} == {"aimed_grip", "commands"}
    assert pair.effect is not None
    # With two imperfections, what their own effects leave out is their interaction.
    assert pair.effect.mean == pytest.approx(alone.residual_s, abs=1e-9)


def test_an_exported_session_must_be_driven_again(session: SessionResult, exported: Path) -> None:
    with pytest.raises(ConfigurationError, match="restore_session"):
        explain_session(session_data(exported))
    restored = restore_session(exported)
    assert restored.session_id == session.session_id
    assert [lap.lap_time_s for lap in restored.laps] == [lap.lap_time_s for lap in session.laps]
    with pytest.raises(ConfigurationError):
        restore_session(exported, load_track("oval"))


def test_the_same_driver_with_another_setup(
    driven: Driven, bundled_lap: Callable[..., LapResult]
) -> None:
    session = driven("prototype", "oval", "reference", 5)
    vehicle = session.reference.vehicle
    none = paired_gain(session, vehicle)
    assert none is not None
    assert none.mean == 0.0
    lighter = vehicle.with_overrides({"mass_kg": 0.97 * vehicle.mass_kg})
    gain = paired_gain(session, lighter)
    assert gain is not None
    assert gain.mean > 0.0
    assert bundled_lap("prototype", "oval").lap_time_s == session.reference.lap_time_s
