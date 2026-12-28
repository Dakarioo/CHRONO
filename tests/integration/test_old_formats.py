"""Files written by CHRONO 0.2.0 stay readable. ``tests/data/v0.2.0`` comes from that version."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest

from chrono import (
    SimulationSettings,
    load_driver,
    load_track,
    load_vehicle,
    simulate_lap,
    simulate_session,
    track_layout,
)
from chrono.core.errors import ConfigurationError
from chrono.telemetry import compare_laps, lap_trace
from chrono.telemetry.trace import read_context
from chrono.trajectories import load_path

OLD = Path(__file__).parents[1] / "data" / "v0.2.0"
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


def test_an_unknown_major_version_is_refused(tmp_path: Path) -> None:
    (tmp_path / "telemetry.csv").write_text("", encoding="utf-8")
    (tmp_path / "summary.json").write_text('{"schema_version": "2.0.0"}', encoding="utf-8")
    with pytest.raises(ConfigurationError, match="version de format inconnue"):
        read_context(tmp_path / "telemetry.csv")
