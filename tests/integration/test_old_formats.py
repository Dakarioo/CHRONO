"""Files written by older versions stay readable.

``tests/data/v0.2.0``, ``v0.3.0`` and ``v0.5.0`` were written by these versions.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from chrono import (
    CarEntry,
    SimulationSettings,
    load_driver,
    load_race,
    load_track,
    load_vehicle,
    read_multicar,
    simulate_lap,
    simulate_session,
    simulate_together,
    track_layout,
)
from chrono.core.errors import ConfigurationError
from chrono.racing.export import read_race
from chrono.replay import check_replay, prepare_replay, read_replay
from chrono.telemetry import compare_laps, lap_trace
from chrono.telemetry.trace import read_context
from chrono.trajectories import load_path

OLD = Path(__file__).parents[1] / "data" / "v0.2.0"
OLD_CARS = Path(__file__).parents[1] / "data" / "v0.3.0" / "multicar"
OLD_RACE = Path(__file__).parents[1] / "data" / "v0.5.0" / "race"
#: Package prepared from this race by the same version.
OLD_PACKAGE = Path(__file__).parents[2] / "replay" / "tests" / "fixtures" / "format_1_0"
SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"


def test_a_computed_lap() -> None:
    trace = lap_trace(OLD / "lap")
    summary = json.loads((OLD / "lap" / "summary.json").read_text(encoding="utf-8"))
    assert summary["chrono_version"] == "0.2.0"
    assert trace.context.layout is None
    assert trace.context.kind == "engine"
    assert trace.lap_time_s == pytest.approx(summary["results"]["lap_time_s"], abs=1e-6)
    # The same lap computed today has the same identifier and the same times.
    settings = SimulationSettings(step_m=summary["settings"]["step_m"])
    lap = simulate_lap(load_vehicle("prototype"), load_track("oval"), settings=settings)
    assert lap.simulation_id == summary["simulation_id"] == trace.context.run_id
    comparison = compare_laps(lap, trace)
    assert np.abs(comparison.delta_s).max() < 1e-7
    assert comparison.warnings == ()
    assert len(comparison.zones) == 4


def test_a_session() -> None:
    summary = json.loads((OLD / "session" / "session.json").read_text(encoding="utf-8"))
    trace = lap_trace(OLD / "session" / "lap_004.csv")
    context = trace.context
    assert (context.kind, context.lap, context.driver_id) == ("driver", 4, "erratic")
    assert context.driver_model_version == "1.0.0"
    assert context.valid is not None
    session = simulate_session(
        load_vehicle(summary["vehicle"]["id"]),
        load_track(summary["track"]["id"]),
        load_driver("erratic"),
        summary["statistics"]["laps"],
        seed=summary["seed"],
        sectors=3,
        settings=SimulationSettings(step_m=summary["settings"]["step_m"]),
    )
    assert session.session_id == summary["session_id"]
    comparison = compare_laps(session.telemetry(4), trace)
    assert np.abs(comparison.delta_s).max() < 1e-7


def test_a_trajectory() -> None:
    path = load_path(OLD / "line")
    assert path.length_m > 0
    data = json.loads((OLD / "line" / "trajectory.json").read_text(encoding="utf-8"))
    assert path.source is not None
    assert "sectors_m" not in path.source["track"]
    assert track_layout(load_track(data["track"]["id"])).corners


@pytest.mark.parametrize(("name", "file"), [("summary", "lap"), ("session", "session")])
def test_the_schemas_accept_the_old_files(name: str, file: str) -> None:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    data = json.loads((OLD / file / f"{name}.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)


def test_a_race() -> None:
    """Read as it was written. Run again, it is the same race, with the corners of the map."""
    before = read_race(OLD_RACE)
    assert (before.result["version"], before.result["chrono_version"]) == ("1.0.0", "0.5.0")
    events = json.loads((OLD_RACE / "race_events.json").read_text(encoding="utf-8"))
    for name, data in (("race_result", before.result), ("race_events", events)):
        schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(data, schema)
    race = load_race(OLD_RACE)
    result = race.run()
    assert result.race_id == before.result["race_id"]
    # Not the digest: another machine rounds a sine otherwise, and the digest counts every bit.
    times = {line["car"]: line["total_time_s"] for line in before.result["classification"]}
    again = {line.car: line.total_time_s for line in result.classification}
    assert list(again) == list(times)
    assert again == pytest.approx(times, abs=1e-6)
    corners = [(attempt.braking_zone, attempt.corner) for attempt in result.attempts]
    assert corners == [(2, 3), (3, 4), (4, 5)]
    old = before.result["attempts"]
    assert [attempt["corner"] for attempt in old] == [zone for zone, _ in corners]
    assert not any("braking_zone" in attempt for attempt in old)


def test_the_package_of_an_old_race(tmp_path: Path) -> None:
    """An old race can be prepared today, and a package prepared by then can still be read."""
    prepare_replay(OLD_RACE, tmp_path / "package")
    manifest = read_replay(tmp_path / "package").manifest
    assert (manifest["version"], manifest["race"]["format_version"]) == ("1.1.0", "1.0.0")
    assert read_replay(OLD_PACKAGE).manifest["version"] == "1.0.0"
    for package in (tmp_path / "package", OLD_PACKAGE):
        checks = check_replay(package, OLD_RACE)
        assert [check.name for check in checks if not check.passed] == []
        for name in ("laps", "manifest", "track"):
            path = SCHEMAS / f"replay_{name}.schema.json"
            data = json.loads((package / f"{name}.json").read_text(encoding="utf-8"))
            jsonschema.validate(data, json.loads(path.read_text(encoding="utf-8")))


def test_several_cars() -> None:
    schema = json.loads((SCHEMAS / "multicar.schema.json").read_text(encoding="utf-8"))
    read = read_multicar(OLD_CARS)
    assert (read.summary["version"], read.summary["chrono_version"]) == ("1.0.0", "0.3.0")
    jsonschema.validate(read.summary, schema)
    old = read.positions()
    assert "heading_rad" not in old
    # The same cars driven today are at the same places, at the same times.
    track = load_track("oval")
    entries = [
        CarEntry(
            load_vehicle(car["vehicle"]["id"]),
            track,
            load_driver(car["driver"]["id"]),
            seed=car["seed"],
            start_delay_s=car["start_delay_s"],
        )
        for car in read.summary["cars"]
    ]
    result = simulate_together(
        entries, laps=read.summary["laps"], sampling_s=read.summary["settings"]["sampling_s"]
    )
    for car, before in zip(result.cars, read.summary["cars"], strict=True):
        # The line has been continuous between two laps since the version 0.4: a change that starts
        # to show at the very end of the second lap, and that gives another identifier to laps
        # driven in a row.
        assert car.run_id != before["run_id"]
        assert car.finish_s == pytest.approx(before["finish_s"], abs=0.02)
        own = old["car"] == car.id
        same = old["progress_m"][own] < 1.8 * track.length_m
        for name in ("time_s", "x_m", "y_m", "speed_mps", "progress_m"):
            now = getattr(car.positions, name)[: len(same)][same]
            assert old[name][own][same] == pytest.approx(now, rel=1e-8, abs=1e-6)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('{"format": "other"}', "ce n'est pas un export"),
        ('{"format": "chrono-multicar", "version": "2.0.0"}', "version inconnue"),
    ],
)
def test_other_files_of_several_cars_are_refused(
    content: str, message: str, tmp_path: Path
) -> None:
    (tmp_path / "multicar.json").write_text(content, encoding="utf-8")
    with pytest.raises(ConfigurationError, match=message):
        read_multicar(tmp_path)


def test_damaged_positions_are_refused(tmp_path: Path) -> None:
    text = (OLD_CARS / "multicar.json").read_text(encoding="utf-8")
    (tmp_path / "multicar.json").write_text(text, encoding="utf-8")
    read = read_multicar(tmp_path)
    with pytest.raises(ConfigurationError, match="aucun fichier de positions"):
        read.positions()
    for content, message in (
        ("x_m,y_m\n1,2\n", "colonnes"),
        ("time_s,car,x_m\n1,a,oops\n", "lecture impossible"),
        ("time_s,car,x_m\n1,a\n1,a,2\n", "lecture impossible"),
    ):
        (tmp_path / "positions.csv").write_text(content, encoding="utf-8")
        with pytest.raises(ConfigurationError, match=message):
            read.positions()


def test_an_unknown_major_version_is_refused(tmp_path: Path) -> None:
    (tmp_path / "telemetry.csv").write_text("", encoding="utf-8")
    (tmp_path / "summary.json").write_text('{"schema_version": "2.0.0"}', encoding="utf-8")
    with pytest.raises(ConfigurationError, match="version de format inconnue"):
        read_context(tmp_path / "telemetry.csv")
