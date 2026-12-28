import json
import subprocess
import sys
from pathlib import Path

import pytest

from chrono.cli import format_lap_time, main

EXAMPLES = Path(__file__).parents[2] / "examples"


def test_lists(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["vehicles"]) == 0
    assert main(["tracks"]) == 0
    assert main(["drivers"]) == 0
    output = capsys.readouterr().out
    for name in ("club_sport", "touring_race", "prototype", "oval", "technical", "fast"):
        assert name in output
    for name in ("reference", "cautious", "attacker", "erratic"):
        assert name in output


@pytest.mark.parametrize(
    ("options", "lap_time"), [(["--physics", "1.0.0"], "0:55.771"), ([], "0:56.438")]
)
def test_simulation_with_export(
    options: list[str], lap_time: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["simulate", "prototype", "technical", "--replay", "-o", str(tmp_path / "run")]
    assert main([*arguments, *options]) == 0
    output = capsys.readouterr().out
    assert lap_time in output
    assert "Relecture temporelle" in output
    assert (tmp_path / "run" / "telemetry.csv").is_file()


def test_json_output_reflects_the_options(capsys: pytest.CaptureFixture[str]) -> None:
    options = ["--set", "mass_kg=1000", "--grip", "0.8", "--air-density", "1.1", "--step", "2"]
    assert main(["simulate", "club_sport", "oval", "--json", "--replay", *options]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["vehicle"]["mass_kg"] == 1000
    assert summary["environment"]["grip_multiplier"] == 0.8
    assert summary["environment"]["air_density_kgpm3"] == 1.1
    assert summary["settings"]["step_m"] == 2
    assert summary["replay"]["lap_time_s"] > 0


def test_example_files_can_be_simulated(capsys: pytest.CaptureFixture[str]) -> None:
    vehicle = EXAMPLES / "vehicles" / "hill_climb.json"
    track = EXAMPLES / "tracks" / "points_loop.yaml"
    assert main(["simulate", str(vehicle), str(track)]) == 0
    assert "Hill Climb" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        (["simulate", "nope", "oval"], 2),
        (["simulate", "prototype", "oval", "--set", "mass_kg"], 2),
        (["simulate", "prototype", "oval", "--set", "mass_kg=[1"], 2),
        (["simulate", "prototype", "oval", "--set", "mass=1"], 2),
        (["simulate", "prototype", "oval", "--step", "0"], 2),
        (["simulate", "prototype", "oval", "--set", "engine.max_power_kw=0.1"], 3),
        (["validate", "--step", "-1"], 2),
        (["drive", "prototype", "oval", "nobody"], 2),
        (["session", "prototype", "oval", "cautious", "-n", "0"], 2),
        (["optimize", "prototype", "oval", "--margin", "20"], 2),
        (["compare", "nowhere", "nowhere"], 2),
    ],
)
def test_errors_have_a_message_and_a_code(
    arguments: list[str], code: int, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(arguments) == code
    captured = capsys.readouterr()
    assert captured.err.startswith("Erreur")
    assert "Traceback" not in captured.err


def test_validation_command_reports_failures(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate"]) == 0
    assert "12 contrôles réussis sur 12" in capsys.readouterr().out
    # A coarse mesh must be reported as insufficient, not hidden.
    assert main(["validate", "--step", "5"]) == 1
    assert "ÉCHEC" in capsys.readouterr().out


def test_from_the_trajectory_to_the_comparison(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The files written by a command are the inputs of the next ones."""
    car = ["touring_race", "oval", "--step", "2"]
    assert main(["simulate", *car, "-o", str(tmp_path / "axe")]) == 0
    options = ["--evaluations", "20", "--spacing", "40", "-o", str(tmp_path / "line")]
    assert main(["optimize", *car, *options]) == 0
    output = capsys.readouterr().out
    assert "Retenue : minimum_time" in output
    assert "Optimum local au mieux" in output

    drive = ["drive", "touring_race", str(tmp_path / "line"), "cautious", "--step", "2"]
    assert main([*drive, "--seed", "4", "-o", str(tmp_path / "drive")]) == 0
    assert "graine 4" in capsys.readouterr().out
    lap = tmp_path / "drive" / "lap_001.csv"
    assert main(["compare", str(tmp_path / "axe"), str(lap), "-o", str(tmp_path / "gap")]) == 0
    output = capsys.readouterr().out
    assert "axe" in output
    assert "drive/lap_001" in output
    # Even a cautious driver on the optimised line beats the engine on the centerline.
    gap = json.loads((tmp_path / "gap" / "comparison.json").read_text(encoding="utf-8"))
    assert gap["lap_time_difference_s"] < 0

    laps = [str(tmp_path / "line"), str(lap)]
    assert main(["compare", str(tmp_path / "axe"), *laps, "-o", str(tmp_path / "gaps")]) == 0
    output = capsys.readouterr().out
    assert "Référence : axe" in output
    assert "écart S3" in output
    folders = sorted(path.name for path in (tmp_path / "gaps").iterdir() if path.is_dir())
    assert folders == ["01_line", "02_drive_lap_001"]
    # The second folder holds the comparison written above.
    text = (tmp_path / "gaps" / folders[1] / "comparison.csv").read_bytes()
    assert text == (tmp_path / "gap" / "comparison.csv").read_bytes()


def test_curvature_objective(capsys: pytest.CaptureFixture[str]) -> None:
    options = ["--objective", "curvature", "--step", "2", "--spacing", "40"]
    assert main(["optimize", "touring_race", "oval", *options]) == 0
    assert "Retenue : minimum_curvature" in capsys.readouterr().out


def test_setup_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    options = ["--evaluations", "20", "--step", "4", "-o", str(tmp_path)]
    assert main(["setup", "prototype", "oval", *options]) == 0
    output = capsys.readouterr().out
    assert "final_drive_ratio" in output
    assert "budget d'évaluations épuisé" in output
    assert main(["simulate", str(tmp_path / "vehicle.json"), "oval", "--step", "4"]) == 0


def test_session_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arguments = ["session", "club_sport", "oval", "erratic", "--step", "2"]
    assert main([*arguments, "-n", "4", "--sectors", "2", "-o", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "S2" in output
    assert "S3" not in output
    assert "Écart type" in output
    assert (tmp_path / "laps.csv").is_file()
    assert main([*arguments, "-n", "21"]) == 0
    assert "tour  temps" not in capsys.readouterr().out


def test_benchmark_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["benchmark", "-o", str(tmp_path)]) == 0
    assert len((tmp_path / "benchmark.csv").read_text(encoding="utf-8").splitlines()) == 10
    assert "relecture" in capsys.readouterr().out


def test_module_entry_point_writes_utf8() -> None:
    run = subprocess.run(
        [sys.executable, "-m", "chrono", "vehicles"], capture_output=True, check=True, timeout=60
    )
    assert "légère" in run.stdout.decode("utf-8")


@pytest.mark.parametrize(
    ("seconds", "text"), [(55.7708, "0:55.771"), (59.9996, "1:00.000"), (125.0, "2:05.000")]
)
def test_lap_time_format(seconds: float, text: str) -> None:
    assert format_lap_time(seconds) == text
