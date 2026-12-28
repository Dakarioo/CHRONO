"""Files of a race: content, schemas, reading, and refusals."""

from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path
from typing import Any

import jsonschema
import numpy as np
import pytest

from chrono import RaceResult, RaceSimulation, load_race, read_multicar, read_race
from chrono.core.errors import ConfigurationError, ExportError
from chrono.racing import race_from_dict
from chrono.racing.export import RACE_CHANNELS

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"

pytestmark = pytest.mark.xdist_group("race")


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module")
def exported(race: RaceResult, tmp_path_factory: pytest.TempPathFactory) -> Path:
    return race.export(tmp_path_factory.mktemp("race"))


@pytest.mark.parametrize("name", ["race_result", "race_events", "multicar"])
def test_the_files_follow_their_schemas(exported: Path, name: str) -> None:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    data = json.loads((exported / f"{name}.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)


def test_a_lone_car_makes_a_valid_export(tmp_path: Path) -> None:
    race = RaceSimulation("oval", 1)
    race.add_entry("club_sport", "racer_steady", 5)
    race.run().export(tmp_path)
    export = read_race(tmp_path)
    assert export.result["statistics"]["closest_cars"] is None
    for name in ("race_result", "race_events"):
        schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
        data = json.loads((tmp_path / f"{name}.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(schema).validate(data)


def test_the_schemas_refuse_what_does_not_exist(exported: Path) -> None:
    schema = json.loads((SCHEMAS / "race_events.schema.json").read_text(encoding="utf-8"))
    data = json.loads((exported / "race_events.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    attempt = next(e for e in data["events"] if e["type"] == "overtake_attempt")
    for change in ({"type": "pit_stop"}, {"data": attempt["data"] | {"luck": 1}}, {"cars": ["a"]}):
        assert not validator.is_valid(data | {"events": [attempt | change]})


def test_the_events_are_those_of_the_result(race: RaceResult, exported: Path) -> None:
    export = read_race(exported)
    assert [event["id"] for event in export.events] == list(range(1, len(race.events) + 1))
    times = [event["time_s"] for event in export.events]
    assert times == sorted(times)
    assert [event["type"] for event in export.events] == [event.type.value for event in race.events]
    names = set(race.names)
    for event in export.events:
        assert set(event["cars"]) <= names
        assert event["place_m"] is None or 0.0 <= event["place_m"] <= race.cars.track.length_m
    # Each attempt has one beginning and one end, in this order.
    for attempt in export.result["attempts"]:
        told = [
            event
            for event in export.events
            if event["type"].startswith("overtake") and event["data"]["attempt"] == attempt["id"]
        ]
        assert [event["time_s"] for event in told] == [attempt["started_s"], attempt["ended_s"]]
        assert told[0]["type"] == "overtake_attempt"
        assert told[1]["data"]["outcome"] == attempt["outcome"]
        assert (told[1]["type"] == "overtake") == (attempt["outcome"] == "success")


def test_the_classification_files(race: RaceResult, exported: Path) -> None:
    lines = rows(exported / "classification.csv")
    assert [line["car"] for line in lines] == [line.car for line in race.classification]
    assert [line["status"] for line in lines] == [line.status.value for line in race.classification]
    assert [line["position"] for line in lines[:2]] == ["1", "2"]
    assert float(lines[0]["total_time_s"]) == pytest.approx(
        race.classification[0].total_time_s, abs=1e-6
    )
    # A car that is not classified has no position, rather than a wrong one.
    assert lines[-1]["position"] == ""
    history = read_race(exported).history()
    assert len(history) == sum(len(standings) for _, standings in race.history)
    assert {"time_s", "position", "car", "laps", "gap_leader_s", "status"} <= set(history[0])
    by_time: dict[str, list[str]] = {}
    for line in history:
        by_time.setdefault(line["time_s"], []).append(line["position"])
    assert all(places == [str(k + 1) for k in range(len(places))] for places in by_time.values())


@pytest.mark.parametrize("form", ["csv", "csv.gz", "npz"])
def test_the_positions(race: RaceResult, tmp_path: Path, form: str) -> None:
    race.export(tmp_path, positions=form)
    assert [path.name for path in tmp_path.glob("positions.*")] == [f"positions.{form}"]
    read = read_race(tmp_path).positions()
    assert list(read) == [channel.name for channel in RACE_CHANNELS]
    assert np.all(np.diff(read["time_s"]) >= 0.0)
    precision = 0.0 if form == "npz" else 6e-4
    for name in race.names:
        own, expected = read["car"] == name, race.positions(name)
        for channel in RACE_CHANNELS:
            if channel.name in ("car", "state", "lap", "position"):
                continue
            assert read[channel.name][own] == pytest.approx(
                expected[channel.name], abs=precision, rel=0.0
            )
        assert np.array_equal(read["position"][own], expected["position"])
        assert np.array_equal(read["state"][own], expected["state"])
        # Ten times per second, on the common clock.
        assert np.diff(read["time_s"][own])[:-1] == pytest.approx(0.1, abs=2e-4)
    if form == "csv":
        assert "-0.000," not in (tmp_path / "positions.csv").read_text(encoding="utf-8")
        # The same directory is still an export of several cars.
        assert set(read_multicar(tmp_path).positions()) < set(read)


def test_one_version_of_the_positions(race: RaceResult, tmp_path: Path) -> None:
    race.export(tmp_path, positions="npz")
    race.export(tmp_path, positions="csv.gz")
    first = (tmp_path / "positions.csv.gz").read_bytes()
    assert not (tmp_path / "positions.npz").exists()
    race.export(tmp_path, positions="csv.gz")
    assert (tmp_path / "positions.csv.gz").read_bytes() == first
    race.export(tmp_path, positions="none")
    assert not list(tmp_path.glob("positions.*"))
    with pytest.raises(ConfigurationError, match="aucun fichier de positions"):
        read_race(tmp_path).positions()
    with pytest.raises(ConfigurationError, match="positions : csv"):
        race.export(tmp_path, positions="parquet")


def test_the_race_can_be_built_again_from_its_files(race: RaceResult, exported: Path) -> None:
    again = load_race(exported)
    assert again.race_id == race.race_id
    assert again.to_dict() == race.config
    assert [entry.number for entry in again.entries] == [1, 2, 3, 4, 5, 6, 7]
    assert race_from_dict(json.loads(json.dumps(race.config))).race_id == race.race_id


def damage(directory: Path, name: str, **changes: Any) -> None:
    path = directory / name
    data = json.loads(path.read_text(encoding="utf-8")) | changes
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "changes", "message"),
    [
        ("race_result.json", {"format": "chrono-multicar"}, "pas un export de course"),
        ("race_events.json", {"format": "chrono-race"}, "pas un export de course"),
        ("race_result.json", {"version": "2.0.0"}, "version inconnue"),
        ("race_events.json", {"race_id": "0" * 16}, "événements d'une autre course"),
    ],
)
def test_other_files_are_refused(
    race: RaceResult, tmp_path: Path, name: str, changes: dict[str, Any], message: str
) -> None:
    race.export(tmp_path, positions="none")
    # A later version that stays compatible is read.
    damage(tmp_path, "race_result.json", version="1.7.0")
    read_race(tmp_path)
    damage(tmp_path, name, **changes)
    with pytest.raises(ConfigurationError, match=message):
        read_race(tmp_path)


def test_damaged_files_are_refused(race: RaceResult, tmp_path: Path) -> None:
    race.export(tmp_path, positions="csv.gz")
    packed = tmp_path / "positions.csv.gz"
    packed.write_bytes(packed.read_bytes()[:5000])
    export = read_race(tmp_path)
    with pytest.raises(ConfigurationError, match="lecture impossible"):
        export.positions()
    packed.unlink()
    race.export(tmp_path, positions="npz")
    binary = tmp_path / "positions.npz"
    binary.write_bytes(binary.read_bytes()[:5000])
    with pytest.raises(ConfigurationError, match="lecture impossible"):
        export.positions()
    (tmp_path / "classification_history.csv").unlink()
    with pytest.raises(ConfigurationError, match="lecture impossible"):
        export.history()
    (tmp_path / "race_events.json").unlink()
    with pytest.raises(ConfigurationError):
        read_race(tmp_path)


def test_an_export_that_cannot_be_written(race: RaceResult, tmp_path: Path) -> None:
    (tmp_path / "file").write_text("", encoding="utf-8")
    with pytest.raises(ExportError):
        race.export(tmp_path / "file")
    # A directory where a file must go.
    (tmp_path / "race" / "classification.csv").mkdir(parents=True)
    with pytest.raises(ExportError, match="export impossible"):
        race.export(tmp_path / "race")


def test_every_field_of_the_classification_is_written(race: RaceResult, exported: Path) -> None:
    header = (exported / "classification.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == [f.name for f in dataclasses.fields(race.classification[0])]
