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
from typing import Any, get_args

import yaml

from chrono._version import PHYSICS_MODEL_VERSION, __version__
from chrono.analysis import compare_many
from chrono.commands import add_analysis_commands
from chrono.console import format_lap_time, print_end, print_table
from chrono.core.errors import ChronoError, ConfigurationError
from chrono.drivers import SessionResult, list_drivers, load_driver, simulate_session
from chrono.drivers.session import Kept
from chrono.optimization import ObjectiveName, optimize_setup, optimize_trajectory
from chrono.physics import AUTO, PHYSICS_MODELS, Environment, create_dynamics
from chrono.race_commands import add_race_commands
from chrono.replay_commands import add_replay_commands
from chrono.simulation import ReplayReport, SimulationSettings, replay_lap, simulate_lap
from chrono.telemetry import LapComparison, LapResult, compare_laps
from chrono.tracks import list_tracks, load_track
from chrono.trajectories import DEFAULT_MARGIN_M, DEFAULT_SPACING_M, load_path
from chrono.validation import run_analytic_checks, run_benchmark, run_convergence
from chrono.validation.benchmark import write_rows
from chrono.vehicles import Vehicle, list_vehicles, load_vehicle

EXIT_OK, EXIT_FAILED_CHECK, EXIT_USAGE, EXIT_ENGINE = 0, 1, 2, 3
_KMH = 3.6
_VEHICLE_HELP = "identifiant ou fichier YAML/JSON du véhicule"
_SECTORS_HELP = "nombre de secteurs égaux (défaut : ceux du circuit, sinon 3)"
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

    command = commands.add_parser("drivers", help="lister les pilotes virtuels fournis")
    command.set_defaults(run=_drivers)

    command = commands.add_parser("simulate", help="simuler un tour lancé")
    command.add_argument("vehicle", help=_VEHICLE_HELP)
    command.add_argument("track", help=_PATH_HELP)
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export (CSV et JSON)")
    _add_vehicle_options(command)
    command.add_argument("--replay", action="store_true", help="ajouter la relecture temporelle")
    command.add_argument("--json", action="store_true", help="afficher le résumé complet en JSON")
    command.set_defaults(run=_simulate)

    command = commands.add_parser("optimize", help="chercher une trajectoire plus rapide que l'axe")
    command.add_argument("vehicle", help=_VEHICLE_HELP)
    command.add_argument("track", help="identifiant ou fichier du circuit")
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
    command.add_argument(
        "--objective",
        choices=get_args(ObjectiveName),
        default="lap_time",
        help="temps au tour (défaut) ou courbure",
    )
    command.add_argument(
        "--margin", type=float, default=DEFAULT_MARGIN_M, help="distance aux bords (m)"
    )
    command.add_argument(
        "--spacing", type=float, default=DEFAULT_SPACING_M, help="écart entre paramètres (m)"
    )
    command.add_argument("--evaluations", type=int, default=300, help="budget d'évaluations")
    command.add_argument("--seed", type=int, default=0, help="graine du départ perturbé")
    _add_vehicle_options(command)
    command.set_defaults(run=_optimize)

    command = commands.add_parser("setup", help="chercher le réglage le plus rapide")
    command.add_argument("vehicle", help=_VEHICLE_HELP)
    command.add_argument("track", help=_PATH_HELP)
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
    command.add_argument("--evaluations", type=int, default=200, help="budget d'évaluations")
    _add_vehicle_options(command)
    command.set_defaults(run=_setup)

    for name, laps, text in (
        ("drive", 1, "faire rouler un pilote virtuel sur un tour"),
        ("session", 10, "faire rouler un pilote virtuel sur plusieurs tours"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("vehicle", help=_VEHICLE_HELP)
        command.add_argument("track", help=_PATH_HELP)
        command.add_argument("driver", help="identifiant ou fichier YAML/JSON du pilote")
        if name == "session":
            command.add_argument("-n", "--laps", type=int, default=laps, help="nombre de tours")
        else:
            command.set_defaults(laps=laps)
        command.add_argument("--seed", type=int, help="graine (défaut : celle du pilote)")
        command.add_argument("--sectors", type=int, help=_SECTORS_HELP)
        command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
        command.add_argument(
            "--telemetry",
            choices=get_args(Kept),
            default="best" if name == "session" else "all",
            help="tours dont la télémétrie est exportée",
        )
        _add_vehicle_options(command)
        command.set_defaults(run=_session)

    command = commands.add_parser("compare", help="comparer des tours exportés, mètre par mètre")
    command.add_argument(
        "reference",
        help="répertoire d'export ou fichier CSV d'un tour, ou « best » ou « median » pour choisir "
        "la référence parmi les tours donnés",
    )
    command.add_argument("other", type=Path, nargs="+", help="tours comparés à la référence")
    command.add_argument("--sectors", type=int, help=_SECTORS_HELP)
    command.add_argument("--corners", action="store_true", help="détailler les virages")
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
    command.set_defaults(run=_compare)

    add_analysis_commands(commands)
    add_race_commands(commands)
    add_replay_commands(commands)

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
    print_table(["identifiant", "masse", "puissance", "pointe", "description"], rows)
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
    print_table(["identifiant", "longueur", "virages", "rayon min.", "description"], rows)
    return EXIT_OK


def _drivers(_: argparse.Namespace) -> int:
    rows = []
    for name in list_drivers():
        driver = load_driver(name)
        rows.append([name, driver.name, f"{100 * driver.grip_usage:.1f} %", driver.description])
    print_table(["identifiant", "nom", "adhérence visée", "description"], rows)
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


def _optimize(options: argparse.Namespace) -> int:
    result = optimize_trajectory(
        _vehicle(options),
        load_track(options.track),
        options.objective,
        margin_m=options.margin,
        spacing_m=options.spacing,
        max_evaluations=options.evaluations,
        seed=options.seed,
        **_conditions(options),
    )
    reference = result.reference
    rows = [
        [
            "axe du circuit",
            f"{reference.lap_time_s:.3f} s",
            "",
            f"{reference.distance_m:.1f} m",
            f"{abs(reference.profile.curvature_1pm).max():.4f} 1/m",
            "",
        ]
    ]
    for candidate in result.candidates:
        time = candidate.lap_time_s
        rows.append(
            [
                candidate.name,
                "refusée" if time is None else f"{time:.3f} s",
                "" if time is None else f"{time - reference.lap_time_s:+.3f} s",
                f"{candidate.length_m:.1f} m",
                f"{candidate.max_curvature_1pm:.4f} 1/m",
                str(candidate.evaluations),
            ]
        )
    print_table(["trajectoire", "tour", "écart", "longueur", "courbure max.", "évaluations"], rows)
    fine = result.confirmation_s
    print(
        f"\nRetenue : {result.trajectory.method}, gain de {result.gain_s:.3f} s "
        f"({result.gain_percent:.2f} %), {fine[0] - fine[1]:.3f} s avec un pas divisé par deux.\n"
        f"Optimum local au mieux. {result.evaluations} évaluations, {result.compute_time_s:.1f} s."
    )
    print_end(options, result.warnings, result.export)
    return EXIT_OK


def _setup(options: argparse.Namespace) -> int:
    result = optimize_setup(
        _vehicle(options),
        load_path(options.track),
        max_evaluations=options.evaluations,
        **_conditions(options),
    )
    print_table(
        ["réglage", "initial", "retenu"],
        [
            [name, f"{value:.3f}", f"{result.setup[name]:.3f}"]
            for name, value in result.initial.items()
        ]
        + [
            [
                "vitesse max. (km/h)",
                f"{result.reference.max_speed_mps * _KMH:.1f}",
                f"{result.lap.max_speed_mps * _KMH:.1f}",
            ],
            [
                "temps au tour (s)",
                f"{result.reference.lap_time_s:.3f}",
                f"{result.lap.lap_time_s:.3f}",
            ],
        ],
    )
    print(
        f"\nGain de {result.gain_s:.3f} s, meilleur des {result.evaluations} réglages essayés, "
        f"{result.compute_time_s:.1f} s."
    )
    print_end(options, result.warnings, result.export)
    return EXIT_OK


def _session(options: argparse.Namespace) -> int:
    result = simulate_session(
        _vehicle(options),
        load_path(options.track),
        load_driver(options.driver),
        options.laps,
        seed=options.seed,
        sectors=options.sectors,
        **_conditions(options),
    )
    _print_session(result)
    print_end(options, (), lambda directory: result.export(directory, telemetry=options.telemetry))
    return EXIT_OK


def _print_session(result: SessionResult) -> None:
    statistics = result.statistics()
    print(
        f"Session {result.session_id} : {result.driver.name} ({result.driver.id}), "
        f"{result.reference.vehicle.name}, {result.reference.track.name}, graine {result.seed}\n"
    )
    if len(result.laps) <= 20:
        print_table(
            ["tour", "temps", *(f"S{i + 1}" for i in range(len(result.sector_ends_m))), "erreurs"],
            [
                [
                    str(lap.number),
                    "abandonné" if lap.lap_time_s is None else format_lap_time(lap.lap_time_s),
                    *(f"{time:.3f}" for time in lap.sector_times_s),
                    *[""] * (len(result.sector_ends_m) - len(lap.sector_times_s)),
                    ", ".join(f"{e.kind.value} (virage {e.corner})" for e in lap.events),
                ]
                for lap in result.laps
            ],
        )
        print()
    print(
        f"Tours valides : {statistics['valid_laps']} sur {statistics['laps']}, "
        f"{statistics['errors']} erreurs"
    )
    engine = statistics["reference_lap_time_s"]
    print(f"Moteur (pilote parfait) : {engine:.3f} s")
    if statistics["mean_gap_s"] is not None:
        print(f"Écart moyen au moteur : {statistics['mean_gap_s']:+.3f} s")
    if len(result.laps) == 1:
        return
    for label, key in (("Meilleur", "best_s"), ("Moyenne", "mean_s"), ("Médiane", "median_s")):
        if statistics[key] is not None:
            print(f"{label} : {statistics[key]:.3f} s")
    if statistics["std_s"] is not None:
        print(f"Écart type : {statistics['std_s']:.3f} s")
    print(f"Calcul : {result.compute_time_s:.1f} s")


def _compare(options: argparse.Namespace) -> int:
    chosen = options.reference in ("best", "median")
    if len(options.other) == 1 and not chosen:
        only = compare_laps(options.reference, options.other[0], sectors=options.sectors)
        _print_pair(only, options.corners)
        print_end(options, only.warnings, only.export)
        return EXIT_OK
    result = compare_many(options.other, options.reference, sectors=options.sectors)
    print(f"Référence : {result.reference.label}, {result.reference.lap_time_s:.3f} s\n")
    corners = options.corners
    names = [zone.zone.name for zone in result.comparisons[0].zones]
    if not corners:
        names = [f"S{i}" for i in range(1, len(result.comparisons[0].sectors) + 1)]
    print_table(
        ["tour", "temps", "écart", *(f"écart {name}" for name in names)],
        [
            [
                item.other.label,
                f"{item.other.lap_time_s:.3f} s",
                f"{item.lap_time_difference_s:+.3f} s",
                *(f"{part.delta_s:+.3f} s" for part in (item.zones if corners else item.sectors)),
            ]
            for item in result.comparisons
        ],
    )

    def export(directory: Path) -> None:
        result.export(directory)
        for index, item in enumerate(result.comparisons, start=1):
            item.export(directory / f"{index:02d}_{item.other.label.replace('/', '_')}")

    print_end(options, result.warnings, export)
    return EXIT_OK


def _print_pair(result: LapComparison, corners: bool) -> None:
    first, second = result.reference, result.other
    rows: list[tuple[str, str, float, float]] = [
        (str(i), f"{part.end_m:.0f} m", part.reference_s, part.other_s)
        for i, part in enumerate(result.sectors, start=1)
    ]
    if corners:
        rows += [
            (
                part.zone.name,
                f"{part.zone.intervals[-1][1]:.0f} m",
                part.reference_s,
                part.other_s,
            )
            for part in result.zones
        ]
    rows.append(("tour", "", first.lap_time_s, second.lap_time_s))
    print_table(
        ["partie" if corners else "secteur", "fin", first.label, second.label, "écart"],
        [[name, end, f"{a:.3f} s", f"{b:.3f} s", f"{b - a:+.3f} s"] for name, end, a, b in rows],
    )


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


def _validate(options: argparse.Namespace) -> int:
    SimulationSettings(step_m=options.step)  # Same bounds as a simulation.
    checks = run_analytic_checks(options.step)
    print_table(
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
    print_table(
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
        print_table(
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
