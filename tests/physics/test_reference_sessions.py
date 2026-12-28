"""The laps driven with the version 0.2.0 must not change without a new driver model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from chrono import load_driver, load_track, load_vehicle, simulate_session
from chrono.trajectories import constant_offset

REFERENCE = json.loads(
    (Path(__file__).parent / "reference_sessions_0.2.0.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize(
    "expected",
    REFERENCE["sessions"],
    ids=lambda row: "-".join(str(row[k]) for k in ("track", "vehicle", "driver", "offset_m")),
)
def test_the_sessions_did_not_change(expected: dict[str, Any]) -> None:
    line: Any = load_track(expected["track"])
    if expected["offset_m"]:
        line = constant_offset(line, expected["offset_m"])
    session = simulate_session(
        load_vehicle(expected["vehicle"]),
        line,
        load_driver(expected["driver"]),
        REFERENCE["laps"],
        seed=REFERENCE["seed"],
        sectors=3,
    )
    assert session.session_id == expected["session_id"]
    for lap, old in zip(session.laps, expected["laps"], strict=True):
        # Identical on the computer that wrote the file, within rounding on another one.
        assert lap.lap_time_s == pytest.approx(old["lap_time_s"], abs=1e-6)
        assert lap.sector_times_s == pytest.approx(old["sector_times_s"], abs=1e-6)
        assert [[event.kind, event.corner] for event in lap.events] == [
            event[:2] for event in old["events"]
        ]
