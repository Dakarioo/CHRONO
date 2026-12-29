"""Packages of CHRONO Replay: contents, faithfulness to the race, refusals, commands."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import jsonschema
import numpy as np
import pytest

from chrono import RaceResult, RaceSimulation, load_race, load_track
from chrono.cli import main
from chrono.core.errors import ConfigurationError
from chrono.multicar.frame import TrackFrame
from chrono.racing import list_races, race_from_dict
from chrono.replay import check_replay, prepare_replay, read_replay
from chrono.replay.package import POSITION_COLUMNS, describe_track
from chrono.tracks.layout import track_layout

ROOT = Path(__file__).parents[2]
SCHEMAS = ROOT / "docs" / "schemas"
FIXTURE = ROOT / "replay" / "tests" / "fixtures" / "incidents"
Capture = pytest.CaptureFixture[str]

#: The tests that share the exported race run in the same process.
shared = pytest.mark.xdist_group("race")


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def validate(name: str, data: Any) -> None:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(data)


@pytest.fixture(scope="module")
def exported(race: RaceResult, tmp_path_factory: pytest.TempPathFactory) -> Path:
    return race.export(tmp_path_factory.mktemp("race"))


@pytest.fixture(scope="module")
def package(exported: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("package") / "race"
    prepare_replay(exported, path)
    return path


@pytest.fixture
def copy(package: Path, tmp_path: Path) -> Path:
    return shutil.copytree(package, tmp_path / "copy")


# Faithfulness -------------------------------------------------------------------------------------


@shared
def test_every_value_is_the_one_of_the_race(package: Path, exported: Path) -> None:
    checks = check_replay(package, exported)
    assert {check.name for check in checks if not check.passed} == set()
    names = {check.name for check in checks}
    assert {f"positions : {column.name}" for column in POSITION_COLUMNS} <= names
    assert {"journal", "tentatives", "contacts", "classement final", "configuration"} <= names


@shared
def test_the_positions_read_one_by_one(race: RaceResult, package: Path) -> None:
    """Without the comparison of the package: straight from the result of the engine."""
    positions = read_replay(package).positions()
    assert list(positions) == list(race.names)
    for name, car in positions.items():
        told = race.positions(name)
        assert len(car["time_s"]) == len(told["time_s"])
        for column in POSITION_COLUMNS[:8]:
            gap = np.abs(car[column.name] - told[column.name]).max()
            # The exports round to the micrometre or to the millimetre, then the package does.
            assert gap <= 1.1e-3, (name, column.name)


@shared
def test_the_slices_hold_what_their_instants_need(package: Path) -> None:
    """At any time, the slice of this time has the row before and the row after."""
    read = read_replay(package)
    chunk = read.manifest["positions"]["chunk_s"]
    slices, whole = read.slices(), read.positions()
    duration = read.manifest["race"]["race_time_s"]
    assert len(slices) == int(np.ceil(duration / chunk))
    for time in np.arange(0.0, duration, 3.37):
        for name, car in whole.items():
            if time > car["time_s"][-1]:
                continue
            times = slices[int(time // chunk)][name]["time_s"]
            before, after = car["time_s"][car["time_s"] <= time][-1], car["time_s"] >= time
            assert before in times
            assert car["time_s"][after][0] in times


@shared
def test_the_documents_follow_their_schemas(package: Path, copy: Path) -> None:
    for name in ("manifest", "track", "laps"):
        data = json.loads((package / f"{name}.json").read_text(encoding="utf-8"))
        validate(f"replay_{name}", data)
    manifest = json.loads((copy / "manifest.json").read_text(encoding="utf-8"))
    for change in ({"format": "other"}, {"version": "2.0.0"}, {"cars": []}, {"luck": 1}):
        with pytest.raises(jsonschema.ValidationError):
            validate("replay_manifest", manifest | change)


@shared
def test_the_race_can_be_run_again_from_its_package(package: Path, race: RaceResult) -> None:
    assert race_from_dict(read_replay(package).documents["race"]).race_id == race.race_id


@shared
def test_the_laps_end_when_the_cars_cross_the_line(package: Path) -> None:
    documents = read_replay(package).documents
    crossings = {
        (event["cars"][0], event["data"]["laps"]): event["time_s"]
        for event in documents["events"]["events"]
        if event["type"] == "line_crossing"
    }
    laps = {(car["car"], lap["lap"]): lap for car in documents["laps"] for lap in car["laps"]}
    assert set(crossings) == set(laps)
    for key, lap in laps.items():
        assert lap["end_s"] == pytest.approx(crossings[key], abs=1e-3)


@shared
def test_the_same_race_gives_the_same_bytes(exported: Path, package: Path, tmp_path: Path) -> None:
    prepare_replay(exported, tmp_path / "again")
    names = sorted(p.relative_to(package) for p in package.rglob("*") if p.is_file())
    for name in names:
        assert (tmp_path / "again" / name).read_bytes() == (package / name).read_bytes()
    for name in ("a.zip", "b.zip"):
        prepare_replay(exported, tmp_path / name)
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()


# Track --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["oval", "technical", "fast"])
def test_the_drawing_of_a_track(name: str) -> None:
    track = load_track(name)
    drawing = describe_track(track, [])
    validate("replay_track", drawing)
    axis, left, right = (
        np.array([drawing[key]["x_m"], drawing[key]["y_m"]]) for key in ("axis", "left", "right")
    )
    width = np.hypot(*(left - right))
    half = np.array(track.widths(np.arange(axis.shape[1]) * drawing["step_m"] + track.start_line_m))
    np.testing.assert_allclose(width, half.sum(axis=0), atol=1e-3)
    # The left edge is on the left of someone who drives along the axis.
    ahead = np.roll(axis, -1, axis=1) - axis
    beside = left - axis
    assert np.all(ahead[0] * beside[1] - ahead[1] * beside[0] > 0)
    np.testing.assert_allclose(drawing["start_line"][0], left[:, 0], atol=1e-3)
    frame = TrackFrame(track)
    for corner, shown in zip(track_layout(track).corners, drawing["corners"], strict=True):
        middle = np.array(frame.point(np.array([corner.apex_m]), np.zeros(1)))[:, 0]
        (ax, ay), (bx, by) = shown["apex"]
        # The apex of the axis is on the line drawn across the track.
        area = (bx - ax) * (middle[1] - ay) - (by - ay) * (middle[0] - ax)
        assert abs(area) / np.hypot(bx - ax, by - ay) < 1e-3


# Refusals -----------------------------------------------------------------------------------------


@shared
def test_an_altered_file_is_found(copy: Path) -> None:
    path = copy / "events.json"
    path.write_bytes(path.read_bytes().replace(b"overtake", b"overtook", 1))
    with pytest.raises(ConfigurationError, match=r"events\.json est abîmé ou modifié"):
        read_replay(copy)


@shared
def test_a_missing_file_is_found(copy: Path) -> None:
    (copy / "positions" / "0001.bin").unlink()
    with pytest.raises(ConfigurationError, match=r"0001\.bin illisible"):
        read_replay(copy)


@shared
def test_other_versions_and_formats(copy: Path) -> None:
    path = copy / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for change, message in (
        ({"version": "2.0.0"}, "version de paquet inconnue : 2.0.0"),
        ({"format": "chrono-race"}, "ce n'est pas un paquet"),
        ({"positions": {}}, "contenu incomplet"),
        ({"history": manifest["history"] | {"path": "../secret.bin"}}, "chemin refusé"),
        ({"history": manifest["history"] | {"path": "C:/secret.bin"}}, "chemin refusé"),
    ):
        path.write_text(json.dumps(manifest | change), encoding="utf-8")
        with pytest.raises(ConfigurationError, match=message):
            read_replay(copy)
    # A later minor version is read.
    path.write_text(json.dumps(manifest | {"version": "1.9.0"}), encoding="utf-8")
    read_replay(copy)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="syntaxe invalide"):
        read_replay(copy)


@shared
def test_a_value_changed_on_purpose_is_found(copy: Path, exported: Path) -> None:
    """Even with the right SHA-256: the comparison looks at the values."""
    path, manifest_path = copy / "result.json", copy / "manifest.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    result["classification"][0]["laps"] += 1
    path.write_text(json.dumps(result), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["result"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    failed = [check.name for check in check_replay(copy, exported) if not check.passed]
    assert failed == ["classement final"]


@shared
def test_a_race_that_cannot_be_shown(race: RaceResult, exported: Path, tmp_path: Path) -> None:
    race.export(tmp_path / "bare", positions="none")
    with pytest.raises(ConfigurationError):
        prepare_replay(tmp_path / "bare", tmp_path / "package")
    assert not (tmp_path / "package").exists()
    with pytest.raises(ConfigurationError):
        prepare_replay(tmp_path / "nothing", tmp_path / "package")
    # The positions of another race, or moved: the track would not fit under the cars.
    moved = shutil.copytree(exported, tmp_path / "moved")
    lines = rows(moved / "positions.csv")
    lines[500]["x_m"] = str(float(lines[500]["x_m"]) + 0.5)
    with (moved / "positions.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, list(lines[0]))
        writer.writeheader()
        writer.writerows(lines)
    with pytest.raises(ConfigurationError, match="de sa place sur le circuit"):
        prepare_replay(moved, tmp_path / "package")


@shared
def test_the_output_never_replaces_other_files(exported: Path, tmp_path: Path) -> None:
    precious = tmp_path / "mine" / "notes.txt"
    precious.parent.mkdir()
    precious.write_text("important", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="autre chose qu'un paquet"):
        prepare_replay(exported, precious.parent)
    assert precious.read_text(encoding="utf-8") == "important"
    # An older package is replaced, even with fewer slices, and what was added to it stays.
    prepare_replay(exported, tmp_path / "package", chunk_s=20)
    (tmp_path / "package" / "notes.txt").write_text("mine", encoding="utf-8")
    prepare_replay(exported, tmp_path / "package", chunk_s=60)
    found = sorted(path.name for path in (tmp_path / "package" / "positions").iterdir())
    assert len(found) == len(read_replay(tmp_path / "package").slices())
    assert (tmp_path / "package" / "notes.txt").exists()


# Commands and provided files ----------------------------------------------------------------------


@shared
def test_the_commands(exported: Path, tmp_path: Path, capsys: Capture) -> None:
    archive = tmp_path / "race.zip"
    assert main(["replay", "prepare", str(exported), "-o", str(archive)]) == 0
    output = capsys.readouterr().out
    assert "Course de test, " in output
    assert read_replay(archive).manifest["race"]["digest"] in output
    assert main(["replay", "check", str(archive), "--race", str(exported)]) == 0
    assert "28 contrôles réussis sur 28" in capsys.readouterr().out
    assert main(["replay", "check", str(archive)]) == 0
    assert "2 contrôles réussis sur 2" in capsys.readouterr().out
    assert main(["replay", "check", str(tmp_path)]) == 2
    assert "manifest.json illisible" in capsys.readouterr().err
    assert main(["replay", "prepare", str(exported), "-o", str(archive), "--chunk", "0"]) == 2
    assert "chunk_s" in capsys.readouterr().err


@shared
def test_the_command_reports_a_failed_check(copy: Path, exported: Path, capsys: Capture) -> None:
    result = json.loads((exported / "race_result.json").read_text(encoding="utf-8"))
    result["classification"][0]["laps"] += 1
    altered = shutil.copytree(exported, copy.parent / "altered")
    (altered / "race_result.json").write_text(json.dumps(result), encoding="utf-8")
    assert main(["replay", "check", str(copy), "--race", str(altered)]) == 1
    assert "ÉCHEC" in capsys.readouterr().out


def test_the_race_of_the_tests_of_the_viewer() -> None:
    """The package used by the tests in TypeScript is the one of its exported race."""
    assert [
        c.name for c in check_replay(FIXTURE / "package", FIXTURE / "race") if not c.passed
    ] == []
    package = read_replay(FIXTURE / "package")
    kinds = {event["type"] for event in package.documents["events"]["events"]}
    assert {"retirement", "off_track", "overtake", "position_change", "finish"} <= kinds


def test_the_races_that_come_with_the_viewer() -> None:
    directory = ROOT / "replay" / "public" / "demos"
    demos = json.loads((directory / "index.json").read_text(encoding="utf-8"))["demos"]
    assert {(demo["cars"], demo["laps"]) for demo in demos} == {(8, 5), (20, 10)}
    for demo in demos:
        package = read_replay(directory / demo["id"])
        assert all(check.passed for check in check_replay(package))
        race = package.manifest["race"]
        assert (race["digest"], race["laps"]) == (demo["digest"], demo["laps"])
        assert race["race_time_s"] == demo["race_time_s"]
        # Still the race file of the project: a change there asks for new packages.
        assert race["race_id"] == load_race(demo["id"]).race_id
        size = sum(path.stat().st_size for path in (directory / demo["id"]).rglob("*.*"))
        assert size == demo["bytes"]


def short_races() -> list[str]:
    return [*list_races(), str(ROOT / "examples" / "races" / "lake_duel.yaml")]


@pytest.mark.parametrize("name", short_races())
def test_every_provided_race_has_a_package(name: str, tmp_path: Path) -> None:
    """On one lap: the entries, the track and the start are those of the race."""
    settings = load_race(name).to_dict()
    race = race_from_dict(settings | {"laps": 1})
    race.run().export(tmp_path / "race", positions="npz")
    prepare_replay(tmp_path / "race", tmp_path / "package")
    checks = check_replay(tmp_path / "package", tmp_path / "race")
    assert [check.name for check in checks if not check.passed] == []


# Two defects of the engine, found by the viewer in the phase 05 and corrected since.


def turns_of(track: str) -> list[tuple[int, int]]:
    """Number given by the engine and number on the map of each corner where a car brakes."""
    race = RaceSimulation(track, 1, 1)
    for number in (1, 2):
        race.add_entry("touring_race", "racer_steady", number)
    _, control = race.prepare()
    corners = track_layout(race.track).corners
    pairs = []
    for turn in control.tactics._turns[0]:
        shown = min(corners, key=lambda corner: abs(corner.apex_m - turn.apex_m))
        pairs.append((turn.number, shown.number))
    return pairs


@pytest.mark.parametrize("track", ["technical", "fast", "oval"])
def test_the_engine_numbers_the_corners_like_the_map(track: str) -> None:
    pairs = turns_of(track)
    assert pairs
    assert all(number == shown for number, shown in pairs)


@pytest.mark.parametrize("name", ["sprint", "full_race", "incidents"])
def test_the_last_provisional_classification_agrees_with_the_result(name: str) -> None:
    """Cars at the flag, or stopped: the last record counts the laps like the result."""
    directory = ROOT / "replay" / "public" / "demos" / name
    if name == "incidents":
        directory = ROOT / "replay" / "tests" / "fixtures" / name / "package"
    package = read_replay(directory)
    history = package.history()
    lines = [line for line in package.documents["result"]["classification"] if line["grid"]]
    assert len(lines) == len(history)
    for line in lines:
        assert history[line["car"]]["laps_down"][-1] == line["laps_down"], line["car"]
        assert history[line["car"]]["laps"][-1] == line["laps"], line["car"]
