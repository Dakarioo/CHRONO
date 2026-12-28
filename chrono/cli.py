"""Command line interface. It reads options, calls the engine and prints: no physics here."""

from __future__ import annotations

import argparse
import dataclasses
import io
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

from chrono._version import PHYSICS_MODEL_VERSION, __version__
from chrono.core.errors import ChronoError, ConfigurationError
from chrono.physics import AUTO, PHYSICS_MODELS, Environment, create_dynamics
from chrono.simulation import ReplayReport, SimulationSettings, replay_lap, simulate_lap
from chrono.telemetry import LapResult
from chrono.tracks import list_tracks, load_track
from chrono.trajectories import load_path
from chrono.validation import run_analytic_checks, run_benchmark, run_convergence
from chrono.validation.benchmark import write_rows
from chrono.vehicles import Vehicle, list_vehicles, load_vehicle

EXIT_OK, EXIT_FAILED_CHECK, EXIT_USAGE, EXIT_ENGINE = 0, 1, 2, 3
_KMH = 3.6
_PATH_HELP = "identifiant ou fichier du circuit, ou trajectoire exportée (fichier ou répertoire)"


def main(arguments: Sequence[str] | None = None) -> int:
    """Run a command and return its exit code."""
    for stream in (sys.stdout, sys.stderr):
        # A redirected output would otherwise use the legacy encoding of Windows.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    options = _parser().parse_args(arguments)
    logging.basicConfig(
        level=logging.INFO if options.verbose else logging.ERROR, format="%(name)s : %(message)s"
    )
    try:
        return int(options.run(options))
    except ConfigurationError as error:
        print(f"Erreur de configuration : {error}", file=sys.stderr)
        return EXIT_USAGE
    except ChronoError as error:
        print(f"Erreur : {error}", file=sys.stderr)
        return EXIT_ENGINE


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chrono",
        description="Moteur expérimental de simulation de tours de circuit.",
        epilog="Codes de sortie : 0 succès, 1 contrôle échoué, 2 configuration, 3 calcul/export.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"chrono {__version__} (modèle physique {PHYSICS_MODEL_VERSION})",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="afficher le journal")
    commands = parser.add_subparsers(title="commandes", required=True, metavar="COMMANDE")

    command = commands.add_parser("vehicles", help="lister les véhicules fournis")
    command.set_defaults(run=_vehicles)

    command = commands.add_parser("tracks", help="lister les circuits fournis")
    command.set_defaults(run=_tracks)

    command = commands.add_parser("simulate", help="simuler un tour lancé")
    command.add_argument("vehicle", help="identifiant ou fichier YAML/JSON du véhicule")
    command.add_argument("track", help=_PATH_HELP)
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export (CSV et JSON)")
    _add_vehicle_options(command)
    command.add_argument("--replay", action="store_true", help="ajouter la relecture temporelle")
    command.add_argument("--json", action="store_true", help="afficher le résumé complet en JSON")
    command.set_defaults(run=_simulate)

    command = commands.add_parser("validate", help="comparer le moteur à des solutions exactes")
    command.add_argument("--step", type=float, default=SimulationSettings().step_m, help="pas (m)")
    command.set_defaults(run=_validate)

    command = commands.add_parser("benchmark", help="comparer les véhicules sur les circuits")
    command.add_argument("-o", "--output", type=Path, help="répertoire des tableaux CSV")
    command.add_argument("--convergence", action="store_true", help="ajouter l'étude du maillage")
    command.set_defaults(run=_benchmark)
    return parser


def _add_vehicle_options(command: argparse.ArgumentParser) -> None:
    """Options shared by the commands that simulate a vehicle."""
    command.add_argument("--step", type=float, default=SimulationSettings().step_m, help="pas (m)")
    command.add_argument("--grip", type=float, default=1.0, help="multiplicateur d'adhérence")
    command.add_argument(
        "--air-density",
        type=float,
        default=Environment().air_density_kgpm3,
        help="masse volumique de l'air (kg/m³)",
    )
    command.add_argument(
        "--physics",
        choices=(AUTO, *PHYSICS_MODELS),
        default=AUTO,
        help="version du modèle physique (auto : 2.x si le véhicule a une section chassis)",
    )
    command.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="PARAMÈTRE=VALEUR",
        help="modifier un paramètre du véhicule, par exemple mass_kg=900 (répétable)",
    )


def _vehicle(options: argparse.Namespace) -> Vehicle:
    vehicle = load_vehicle(options.vehicle)
    if options.overrides:
        vehicle = vehicle.with_overrides(dict(map(_parse_override, options.overrides)))
    return vehicle


def _conditions(options: argparse.Namespace) -> dict[str, Any]:
    return {
        "environment": Environment(
            air_density_kgpm3=options.air_density, grip_multiplier=options.grip
        ),
        "settings": SimulationSettings(step_m=options.step, physics_model=options.physics),
    }


def _vehicles(_: argparse.Namespace) -> int:
    rows = []
    for name in list_vehicles():
        vehicle = load_vehicle(name)
        rows.append(
            [
                name,
                f"{vehicle.mass_kg:.0f} kg",
                f"{vehicle.engine.max_power_kw:.0f} kW",
                f"{create_dynamics(vehicle).top_speed_mps * _KMH:.0f} km/h",
                vehicle.description,
            ]
        )
    _table(["identifiant", "masse", "puissance", "pointe", "description"], rows)
    return EXIT_OK


def _tracks(_: argparse.Namespace) -> int:
    rows = []
    for name in list_tracks():
        track = load_track(name)
        corners = [s for s in track.sections() if s.kind != "straight"]
        tightest = min(corner.minimum_radius_m for corner in corners)
        rows.append(
            [
                name,
                f"{track.length_m:.1f} m",
                str(len(corners)),
                f"{tightest:.0f} m",
                track.description,
            ]
        )
    _table(["identifiant", "longueur", "virages", "rayon min.", "description"], rows)
    return EXIT_OK


def _simulate(options: argparse.Namespace) -> int:
    result = simulate_lap(_vehicle(options), load_path(options.track), **_conditions(options))
    replay = replay_lap(result) if options.replay else None
    if options.json:
        summary = result.summary()
        if replay:
            summary["replay"] = dataclasses.asdict(replay)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        _print_summary(result, replay)
    if options.output:
        paths = result.export(options.output)
        if not options.json:
            print("\nExport : " + ", ".join(str(path) for path in paths))
    return EXIT_OK


def _parse_override(text: str) -> tuple[str, Any]:
    name, separator, value = text.partition("=")
    if not separator:
        raise ConfigurationError(f"--set {text} : PARAMÈTRE=VALEUR attendu")
    try:
        return name.strip(), yaml.safe_load(value)
    except yaml.YAMLError as error:
        raise ConfigurationError(f"--set {text} : valeur illisible") from error


def _print_summary(result: LapResult, replay: ReplayReport | None) -> None:
    diagnostics = result.profile.diagnostics
    acceleration = result.telemetry["longitudinal_acceleration_mps2"]
    lines = [
        ("Simulation", result.simulation_id),
        ("Véhicule", f"{result.vehicle.name} ({result.vehicle.id})"),
        ("Circuit", f"{result.track.name} ({result.track.id}), {result.distance_m:.1f} m"),
        ("Modèle physique", result.physics_model_version),
        ("Temps au tour", f"{format_lap_time(result.lap_time_s)} ({result.lap_time_s:.3f} s)"),
        ("Vitesse moyenne", f"{result.average_speed_mps * _KMH:.1f} km/h"),
        (
            "Vitesse min. / max.",
            f"{result.min_speed_mps * _KMH:.1f} / {result.max_speed_mps * _KMH:.1f} km/h",
        ),
        (
            "Accélération / freinage",
            f"{acceleration.max():.2f} / {-acceleration.min():.2f} m/s²",
        ),
        (
            "Ellipse d'adhérence",
            f"{100 * diagnostics.max_nodal_grip_usage:.2f} % au plus, aux nœuds",
        ),
        ("Calcul", f"{result.compute_time_s:.3f} s, {len(result.telemetry)} points"),
    ]
    if replay:
        lines.append(
            (
                "Relecture temporelle",
                f"{replay.lap_time_difference_s:+.4f} s "
                f"({100 * replay.relative_difference:+.4f} %)",
            )
        )
    width = max(len(label) for label, _ in lines)
    for label, value in lines:
        print(f"{label:<{width}}  {value}")
    for warning in result.warnings:
        print(f"Avertissement : {warning}")


def format_lap_time(seconds: float) -> str:
    """Usual notation, ``1:23.456``."""
    minutes, milliseconds = divmod(round(seconds * 1000), 60_000)
    return f"{minutes}:{milliseconds / 1000:06.3f}"


def _validate(options: argparse.Namespace) -> int:
    SimulationSettings(step_m=options.step)  # Same bounds as a simulation.
    checks = run_analytic_checks(options.step)
    _table(
        ["contrôle", "grandeur", "attendu", "calculé", "écart relatif", "tolérance", "verdict"],
        [
            [
                check.name,
                check.quantity,
                f"{check.expected:.6f}",
                f"{check.computed:.6f}",
                f"{check.relative_error:.1e}",
                f"{check.tolerance:.0e}",
                "ok" if check.passed else "ÉCHEC",
            ]
            for check in checks
        ],
    )
    failed = sum(not check.passed for check in checks)
    print(f"\n{len(checks) - failed} contrôles réussis sur {len(checks)}")
    return EXIT_FAILED_CHECK if failed else EXIT_OK


def _benchmark(options: argparse.Namespace) -> int:
    vehicles = [load_vehicle(name) for name in list_vehicles()]
    tracks = [load_track(name) for name in list_tracks()]
    rows = run_benchmark(vehicles, tracks)
    _table(
        ["circuit", "véhicule", "tour", "moyenne", "max.", "min.", "relecture", "calcul"],
        [
            [
                row.track,
                row.vehicle,
                format_lap_time(row.lap_time_s),
                f"{row.average_speed_mps * _KMH:.1f} km/h",
                f"{row.max_speed_mps * _KMH:.1f} km/h",
                f"{row.min_speed_mps * _KMH:.1f} km/h",
                f"{row.replay_difference_s:+.4f} s",
                f"{row.compute_time_s:.3f} s",
            ]
            for row in rows
        ],
    )
    if options.output:
        write_rows(options.output / "benchmark.csv", rows)
    if options.convergence:
        study = run_convergence(vehicles, tracks)
        print()
        _table(
            ["circuit", "véhicule", "pas", "tour", "écart au maillage fin", "ellipse"],
            [
                [
                    row.track,
                    row.vehicle,
                    f"{row.step_m} m",
                    f"{row.lap_time_s:.4f} s",
                    f"{100 * row.relative_difference:+.4f} %",
                    f"{100 * row.max_nodal_grip_usage:.2f} %",
                ]
                for row in study
            ],
        )
        if options.output:
            write_rows(options.output / "convergence.csv", study)
    return EXIT_OK


def _table(header: list[str], rows: list[list[str]]) -> None:
    widths = [max(map(len, column)) for column in zip(header, *rows, strict=True)]
    for row in [header, ["-" * width for width in widths], *rows]:
        print(
            "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        )
