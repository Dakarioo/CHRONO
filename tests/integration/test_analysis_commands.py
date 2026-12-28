"""Commands of the analyses, and the schemas of the files that they write."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import jsonschema
import pytest

from chrono import SessionResult, load_track
from chrono.cli import main
from chrono.tracks import TrackLayout, track_layout

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
EXAMPLES = Path(__file__).parents[2] / "examples"
OLD = Path(__file__).parents[1] / "data" / "v0.2.0" / "session"
Capture = pytest.CaptureFixture[str]


def check(file: Path, name: str) -> dict[str, object]:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    data = json.loads(file.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)
    return dict(data)


@pytest.fixture(scope="module")
def session(driven: Callable[..., SessionResult], tmp_path_factory: pytest.TempPathFactory) -> Path:
    result = driven("touring_race", "oval", "cautious", 6)
    return result.export(tmp_path_factory.mktemp("session"), telemetry="all")


def test_the_layout_of_a_track(capsys: Capture) -> None:
    assert main(["sectors", "fast"]) == 0
    output = capsys.readouterr().out
    assert "définis par le circuit" in output
    assert "S3" in output
    assert main(["sectors", "oval", "--sectors", "4", "--json"]) == 0
    layout = TrackLayout.from_dict(json.loads(capsys.readouterr().out))
    assert layout == track_layout(load_track("oval"), 4)
    assert main(["corners", "technical"]) == 0
    output = capsys.readouterr().out
    assert output.count("Virage") == 9
    assert main(["corners", "oval", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["corners"]) == 2


def test_named_corners_of_an_example(capsys: Capture) -> None:
    assert main(["corners", str(EXAMPLES / "tracks" / "named_corners.yaml")]) == 0
    output = capsys.readouterr().out
    assert "définis par le circuit" in output
    assert "Épingle du lac" in output


def test_analysis(session: Path, tmp_path: Path, capsys: Capture) -> None:
    arguments = ["analyze", str(session), "--reference", "engine", "--corners"]
    assert main([*arguments, "-o", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "Référence : le moteur" in output
    assert "T1-T2" in output
    data = check(tmp_path / "analysis.json", "analysis")
    assert data["laps"] == 6
    assert main(["analyze", str(session), "--reference", "2"]) == 0
    assert "le tour n° 2" in capsys.readouterr().out
    # A session of the previous version, whose corners are not known.
    assert main(["analyze", str(OLD), "-o", str(tmp_path / "old")]) == 0
    assert "virages inconnus" in capsys.readouterr().out
    check(tmp_path / "old" / "analysis.json", "analysis")


def test_comparison_of_many_laps(session: Path, tmp_path: Path, capsys: Capture) -> None:
    laps = [str(path) for path in sorted(session.glob("lap_*.csv"))]
    assert main(["compare", "best", *laps, "--corners", "-o", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "écart T1-T2" in output
    assert "+0.000 s" in output
    data = check(tmp_path / "comparisons.json", "comparisons")
    assert data["reference_choice"] == "best"
    assert main(["compare", str(session / "engine"), laps[0], "--corners"]) == 0
    assert "T2" in capsys.readouterr().out


def test_diagnosis_with_its_causes(session: Path, tmp_path: Path, capsys: Capture) -> None:
    options = ["--causes", "--setup", "-o", str(tmp_path)]
    assert main(["diagnose", str(session), *options]) == 0
    output = capsys.readouterr().out
    assert "adhérence disponible non exploitée" in output
    assert "en rejouant la session sans" in output
    assert "À essayer" in output
    assert "Les effets ne s'additionnent pas" in output
    check(tmp_path / "diagnosis.json", "diagnosis")
    check(tmp_path / "counterfactual.json", "counterfactual")
    assert json.loads((tmp_path / "setup_findings.json").read_text(encoding="utf-8"))


def test_diagnosis_of_one_lap(session: Path, tmp_path: Path, capsys: Capture) -> None:
    lap, engine = str(session / "lap_001.csv"), str(session / "engine")
    assert main(["diagnose", lap, "--against", engine]) == 0
    assert "observé sur un seul tour" in capsys.readouterr().out
    assert main(["diagnose", str(session), "--against", lap]) == 0
    capsys.readouterr()
    assert main(["diagnose", lap, "--against", lap]) == 0
    assert "Aucun problème justifié" in capsys.readouterr().out
    file = tmp_path / "seuils.yaml"
    file.write_text("time_loss_s: 3.0\n", encoding="utf-8")
    assert main(["diagnose", str(session), "--thresholds", str(file)]) == 0
    assert "[" not in capsys.readouterr().out.split("Limite")[0].split("\n\n")[1]


def test_engineer(session: Path, tmp_path: Path, capsys: Capture) -> None:
    assert main(["engineer", str(session), str(OLD), "-o", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "# Rapport d'ingénieur" in output
    assert "## Expériences à réaliser" in output
    check(tmp_path / "report.json", "report")
    assert (tmp_path / "report.md").read_text(encoding="utf-8") in output.replace("\r\n", "\n")


def test_several_cars(tmp_path: Path, capsys: Capture) -> None:
    cars = ["--car", "touring_race:cautious", "--car", "touring_race:attacker:4:2.5"]
    assert main(["multicar", "oval", *cars, "-n", "2", "-o", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "2 voitures sans interaction" in output
    assert "pas un classement de course" in output
    data = check(tmp_path / "multicar.json", "multicar")
    assert data["laps"] == 2
    assert main(["multicar", "oval", *cars, "--until", "2"]) == 0
    assert "Pas encore parties : attacker" in capsys.readouterr().out


@pytest.mark.parametrize(
    "arguments",
    [
        ["corners", "nowhere"],
        ["analyze", "nowhere"],
        ["diagnose", "nowhere"],
        ["diagnose", "nowhere", "--against", "a", "--reference", "best"],
        ["engineer", "nowhere"],
        ["engineer", "a", "b", "--path", "c"],
        ["multicar", "oval", "--car", "touring_race"],
        ["multicar", "oval", "--car", "touring_race:cautious:x"],
        ["multicar", "oval", "--car", "touring_race:cautious:1:0.001"],
        ["multicar", "oval", "--car", "touring_race:cautious:1:1:1"],
    ],
)
def test_errors(arguments: list[str], capsys: Capture) -> None:
    assert main(arguments) == 2
    assert capsys.readouterr().err.startswith("Erreur de configuration")
