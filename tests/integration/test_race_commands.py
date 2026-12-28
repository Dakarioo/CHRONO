"""``chrono race``, from the grid to the report of the engineer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chrono.cli import main
from chrono.racing import read_race

Capture = pytest.CaptureFixture[str]
EXAMPLE = str(Path(__file__).parents[2] / "examples" / "races" / "lake_duel.yaml")

pytestmark = pytest.mark.xdist_group("race_commands")


@pytest.fixture(scope="module")
def directory(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("duel")
    assert main(["race", "run", EXAMPLE, "-o", str(path), "--positions", "npz"]) == 0
    return path


def test_the_list(capsys: Capture) -> None:
    assert main(["race", "list"]) == 0
    output = capsys.readouterr().out
    assert "full_race" in output
    assert "standing_start" in output


def test_the_grid(capsys: Capture) -> None:
    assert main(["race", "grid", "full_race"]) == 0
    assert "20 voitures" in capsys.readouterr().out
    assert main(["race", "grid", EXAMPLE, "--json"]) == 0
    slots = json.loads(capsys.readouterr().out)
    assert [(slot["position"], slot["number"]) for slot in slots] == [(1, 7), (2, 12), (3, 31)]
    assert slots[0]["side"] == "right"
    assert slots[1]["distance_m"] == pytest.approx(slots[0]["distance_m"] - 9.0)


def test_a_race(capsys: Capture) -> None:
    arguments = ["race", "run", EXAMPLE, "--laps", "1", "--seed", "3", "--events"]
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert "1 tours, graine 3" in output
    assert "non-partant" in output
    assert "Contacts : 0" in output
    assert "arrivée" in output


def test_reading_a_race(directory: Path, capsys: Capture) -> None:
    assert main(["race", "show", str(directory), "--events"]) == 0
    output = capsys.readouterr().out
    assert "Le Lac, 2 tours" in output
    assert "Invité" in output or "guest" in output
    assert read_race(directory).result["digest"] in output
    assert main(["race", "show", str(directory.parent)]) == 2
    assert "Erreur" in capsys.readouterr().err


def test_replaying_a_race(directory: Path, tmp_path: Path, capsys: Capture) -> None:
    before = read_race(directory)
    assert main(["race", "replay", str(directory), "-o", str(tmp_path / "again")]) == 0
    assert "identique" in capsys.readouterr().out
    again = read_race(tmp_path / "again")
    for left in (before.result, again.result):
        left.pop("runtime")
    assert again.result == before.result
    assert again.events == before.events


def test_a_replay_that_differs(directory: Path, tmp_path: Path, capsys: Capture) -> None:
    for name in ("race_result.json", "race_events.json"):
        data = json.loads((directory / name).read_text(encoding="utf-8"))
        if "digest" in data:
            data["digest"] = "0" * 16
        data["race_id"] = "1" * 16
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")
    assert main(["race", "replay", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert "DIFFÉRENTE" in output
    assert "L'identifiant diffère" in output


def test_the_engineer(directory: Path, tmp_path: Path, capsys: Capture) -> None:
    arguments = ["race", "engineer", str(directory), "12", "--alone", "-o", str(tmp_path)]
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert "Voiture n° 12 : effet des autres voitures" in output
    assert "écart sans trafic" in output
    assert (tmp_path / "report.json").is_file()
    assert main(["race", "engineer", str(directory), "99"]) == 2
    assert "aucune voiture n° 99" in capsys.readouterr().err


def test_the_scenarios(monkeypatch: pytest.MonkeyPatch, capsys: Capture) -> None:
    assert main(["race", "validate", "slipstream"]) == 0
    output = capsys.readouterr().out
    assert "slipstream" in output
    assert "ÉCHEC" not in output
    assert main(["race", "validate", "rain"]) == 2
    assert "scénario inconnu" in capsys.readouterr().err
    # Without any slipstream, the scenario must fail, and the command must say it.
    monkeypatch.setattr("chrono.racing.scenarios.WAKE_TOLERANCE", 0.0)
    assert main(["race", "validate", "slipstream"]) == 1
    assert "ÉCHEC" in capsys.readouterr().out
