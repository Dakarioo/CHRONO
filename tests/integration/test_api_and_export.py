import csv
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import jsonschema
import numpy as np
import pytest

from chrono import (
    Environment,
    LapResult,
    SimulationSettings,
    load_driver,
    load_track,
    load_vehicle,
    simulate_lap,
    simulate_session,
)
from chrono.core.errors import ExportError
from chrono.drivers import DRIVER_CHANNELS
from chrono.telemetry import CHANNELS, DrivingState
from chrono.trajectories import constant_offset

DOCS = Path(__file__).parents[2] / "docs"


def _schema(name: str) -> dict[str, Any]:
    schema = json.loads((DOCS / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    return dict(schema)


def test_documented_example(tmp_path: Path) -> None:
    vehicle = load_vehicle("prototype")
    track = load_track("technical")
    result = simulate_lap(vehicle=vehicle, track=track)
    assert 50 < result.lap_time_s < 60
    result.export(tmp_path / "outputs" / "session_001")
    names = sorted(path.name for path in (tmp_path / "outputs" / "session_001").iterdir())
    assert names == ["summary.json", "telemetry.csv"]


def test_identical_inputs_give_identical_files(tmp_path: Path) -> None:
    texts, summaries = [], []
    for run in ("a", "b"):
        result = simulate_lap(load_vehicle("club_sport"), load_track("fast"))
        telemetry, summary = result.export(tmp_path / run)
        texts.append(telemetry.read_bytes())
        summaries.append(json.loads(summary.read_text(encoding="utf-8")))
        summaries[-1].pop("runtime")
    assert texts[0] == texts[1]
    assert summaries[0] == summaries[1]


def test_simulation_id_follows_every_input() -> None:
    vehicle, track = load_vehicle("club_sport"), load_track("oval")
    settings = SimulationSettings(step_m=5.0)
    reference = simulate_lap(vehicle, track, settings=settings)
    variants = [
        simulate_lap(vehicle.with_overrides({"mass_kg": 981.0}), track, settings=settings),
        simulate_lap(vehicle, load_track("technical"), settings=settings),
        simulate_lap(vehicle, track, settings=SimulationSettings(step_m=4.0)),
        simulate_lap(
            vehicle, track, settings=settings, environment=Environment(grip_multiplier=0.9)
        ),
    ]
    identifiers = {result.simulation_id for result in [reference, *variants]}
    assert len(identifiers) == 5
    assert reference.simulation_id == simulate_lap(vehicle, track, settings=settings).simulation_id


def test_csv_gives_back_the_telemetry(
    bundled_lap: Callable[[str, str], LapResult], tmp_path: Path
) -> None:
    result = bundled_lap("touring_race", "oval")
    path, _ = result.export(tmp_path)
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert list(rows[0]) == [channel.name for channel in CHANNELS]
    assert len(rows) == len(result.telemetry)
    for name in result.telemetry:
        column = [row[name] for row in rows]
        if name == "state":
            assert set(column) <= {state.value for state in DrivingState}
        else:
            values = np.array(column, dtype=float)
            assert np.isfinite(values).all(), name
            np.testing.assert_allclose(values, result.telemetry[name], rtol=1e-9, atol=1e-12)


def test_summary_follows_its_schema(any_lap: LapResult, tmp_path: Path) -> None:
    _, path = any_lap.export(tmp_path)
    summary = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.validate(summary, _schema("summary"))
    assert summary["results"]["lap_time_s"] == any_lap.lap_time_s
    durations = summary["results"]["duration_by_state_s"]
    assert sum(durations.values()) == pytest.approx(any_lap.lap_time_s)


def test_the_summary_of_a_trajectory_follows_the_same_schema(tmp_path: Path) -> None:
    line = constant_offset(load_track("oval"), 1.5)
    result = simulate_lap(load_vehicle("prototype"), line, settings=SimulationSettings(step_m=2.0))
    _, path = result.export(tmp_path)
    summary = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.validate(summary, _schema("summary"))
    assert summary["trajectory"]["method"] == "constant"


@pytest.mark.parametrize("laps", [1, 6])
@pytest.mark.parametrize("track", ["oval", "line"])
def test_sessions_follow_their_schema(laps: int, track: str, tmp_path: Path) -> None:
    path = load_track("oval")
    session = simulate_session(
        load_vehicle("club_sport"),
        path if track == "oval" else constant_offset(path, 1.5),
        load_driver("erratic"),
        laps,
        settings=SimulationSettings(step_m=2.0),
    )
    session.export(tmp_path)
    data = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    jsonschema.validate(data, _schema("session"))


def test_every_channel_is_documented() -> None:
    text = (DOCS / "TELEMETRY.md").read_text(encoding="utf-8")
    for channel in (*CHANNELS, *DRIVER_CHANNELS):
        assert f"| `{channel.name}` | {channel.unit or 'texte'} |" in text, channel.name
    for state in DrivingState:
        assert f"`{state.value}`" in text


def test_unwritable_directory_is_reported(
    bundled_lap: Callable[[str, str], LapResult], tmp_path: Path
) -> None:
    obstacle = tmp_path / "file"
    obstacle.write_text("", encoding="utf-8")
    with pytest.raises(ExportError):
        bundled_lap("club_sport", "oval").export(obstacle)


def test_suspicious_inputs_give_warnings() -> None:
    geared_down = load_vehicle("prototype").with_overrides({"transmission.final_drive_ratio": 6.0})
    warnings = simulate_lap(geared_down, load_track("fast")).warnings
    assert any("rupteur" in warning for warning in warnings)
    sticky = load_vehicle("prototype").with_overrides(
        {"tires.friction_coefficient": 2.8, "brakes.max_force_n": 90000.0}
    )
    assert any("décélération" in w for w in simulate_lap(sticky, load_track("technical")).warnings)
