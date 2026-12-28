from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from chrono import LapResult, compare_laps, load_driver, load_track, load_vehicle, simulate_session
from chrono.core.errors import ConfigurationError
from chrono.telemetry import lap_trace

HISTORICAL_COLUMNS = 19


@pytest.fixture
def laps(bundled_lap) -> tuple[LapResult, LapResult]:  # type: ignore[no-untyped-def]
    return bundled_lap("prototype", "oval"), bundled_lap("club_sport", "oval")


def test_a_lap_compared_with_itself(laps: tuple[LapResult, LapResult]) -> None:
    comparison = compare_laps(laps[0], laps[0])
    assert not comparison.delta_s.any()
    assert comparison.lap_time_difference_s == 0
    assert not comparison.lateral_offset_difference_m.any()


def test_the_delay_adds_up_to_the_difference(laps: tuple[LapResult, LapResult]) -> None:
    comparison = compare_laps(*laps, sectors=4)
    expected = laps[1].lap_time_s - laps[0].lap_time_s
    assert comparison.lap_time_difference_s == expected > 0
    assert comparison.delta_s[0] == 0
    assert comparison.delta_s[-1] == pytest.approx(expected)
    assert sum(sector.delta_s for sector in comparison.sectors) == pytest.approx(expected)
    # The slower car is slower everywhere: the delay only grows.
    assert (np.diff(comparison.delta_s) > 0).all()
    reverse = compare_laps(laps[1], laps[0], sectors=4)
    assert reverse.delta_s == pytest.approx(-comparison.delta_s)


def test_an_exported_lap_gives_the_same_comparison(
    laps: tuple[LapResult, LapResult], tmp_path: Path
) -> None:
    for name, lap in zip(("a", "b"), laps, strict=True):
        lap.export(tmp_path / name)
    comparison = compare_laps(tmp_path / "a", tmp_path / "b" / "telemetry.csv")
    assert comparison.delta_s == pytest.approx(compare_laps(*laps).delta_s, abs=1e-7)
    assert comparison.reference.label == "a"


def test_files_of_the_first_schema_are_read(
    laps: tuple[LapResult, LapResult], tmp_path: Path
) -> None:
    lap = laps[0]
    lap.export(tmp_path / "new")
    with (tmp_path / "new" / "telemetry.csv").open(encoding="utf-8", newline="") as file:
        rows = [row[:HISTORICAL_COLUMNS] for row in csv.reader(file)]
    assert rows[0][-1] == "state"
    old = tmp_path / "old.csv"
    with old.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(rows)
    trace = lap_trace(old, label="ancien")
    assert trace.label == "ancien"
    assert trace.lateral_offset_m is None
    comparison = compare_laps(lap, trace)
    assert np.abs(comparison.delta_s).max() < 1e-7
    assert np.isnan(comparison.lateral_offset_difference_m).all()
    comparison.export(tmp_path / "out")
    with (tmp_path / "out" / "comparison.csv").open(encoding="utf-8", newline="") as file:
        assert next(csv.DictReader(file))["lateral_offset_difference_m"] == ""


def test_a_driven_lap_is_compared_with_the_engine(tmp_path: Path) -> None:
    session = simulate_session(
        load_vehicle("club_sport"), load_track("oval"), load_driver("cautious"), 2
    )
    comparison = compare_laps(session.reference, session.telemetry(1))
    gap = session.laps[0].lap_time_s - session.reference.lap_time_s
    assert comparison.lap_time_difference_s == pytest.approx(gap)
    comparison.export(tmp_path)
    data = json.loads((tmp_path / "comparison.json").read_text(encoding="utf-8"))
    assert data["lap_time_difference_s"] == pytest.approx(gap)
    assert len(data["sectors"]) == 3


def test_laps_of_different_tracks_are_refused(bundled_lap) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ConfigurationError, match="circuits différents"):
        compare_laps(bundled_lap("prototype", "oval"), bundled_lap("prototype", "fast"))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("time_s,speed_mps,distance_m\n0,10,0\n", "deux lignes"),
        ("time_s,speed_mps\n0,10\n1,10\n", "distance_m"),
        ("time_s,speed_mps,distance_m\n0,10,0\n1,vite,10\n", "illisible"),
        ("time_s,speed_mps,distance_m\n0,10,0\n1,10,\n", "illisible"),
        ("time_s,speed_mps,distance_m\n0,10,0\n1,nan,10\n", "finies"),
        ("time_s,speed_mps,distance_m\n0,10,0\n0,10,10\n", "tour complet"),
        ("time_s,speed_mps,distance_m\n0,10,0\n1,10,0\n", "tour complet"),
    ],
)
def test_incomplete_files_are_refused(tmp_path: Path, text: str, message: str) -> None:
    file = tmp_path / "lap.csv"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigurationError, match=message):
        lap_trace(file)
    with pytest.raises(ConfigurationError, match="lecture impossible"):
        lap_trace(tmp_path / "absent.csv")
