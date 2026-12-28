"""Commands of the analyses: layout of a track, sessions, diagnostics, engineer, several cars."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from chrono.analysis import (
    CounterfactualAnalysis,
    Interval,
    SessionData,
    analyze_session,
    explain_session,
    restore_session,
    session_data,
)
from chrono.analysis.session import PartStatistics
from chrono.console import format_lap_time, print_end, print_table
from chrono.core.errors import ConfigurationError
from chrono.diagnostics import (
    Diagnosis,
    DiagnosticThresholds,
    Finding,
    diagnose_performance,
    diagnose_session,
    diagnose_setup,
    load_thresholds,
)
from chrono.diagnostics.wording import EVIDENCE, RELIABILITY
from chrono.drivers import SessionResult, load_driver
from chrono.engineer import engineer_report
from chrono.multicar import CarEntry, simulate_together
from chrono.telemetry import lap_trace
from chrono.tracks import TrackLayout, load_track, track_layout
from chrono.trajectories import load_path
from chrono.vehicles import load_vehicle

EXIT_OK = 0
_SESSION_HELP = "répertoire d'une session exportée"
_REFERENCE_HELP = "« engine » (tour du moteur), « best », « median » ou un numéro de tour"
_MOST_WORKERS = 8


def add_analysis_commands(commands: Any) -> None:
    """Declare the commands on the parser of the command line."""
    for name, text, run in (
        ("sectors", "afficher les secteurs d'un circuit", _sectors),
        ("corners", "afficher les virages d'un circuit", _corners),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("track", help="identifiant ou fichier du circuit")
        if name == "sectors":
            command.add_argument("--sectors", type=int, help="nombre de secteurs égaux")
        command.add_argument("--json", action="store_true", help="afficher la description en JSON")
        command.set_defaults(run=run)

    command = commands.add_parser("analyze", help="analyser une session exportée")
    command.add_argument("session", type=Path, help=_SESSION_HELP)
    command.add_argument("--reference", default="best", help=f"{_REFERENCE_HELP} (défaut : best)")
    command.add_argument("--corners", action="store_true", help="détailler les virages")
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
    command.set_defaults(run=_analyze)

    command = commands.add_parser("diagnose", help="expliquer les pertes de temps")
    command.add_argument("target", type=Path, help=f"{_SESSION_HELP}, ou tour exporté")
    command.add_argument(
        "--against", type=Path, help="tour exporté pris comme référence (défaut : --reference)"
    )
    command.add_argument("--reference", help=f"{_REFERENCE_HELP} (défaut : engine)")
    _add_diagnostic_options(command)
    command.set_defaults(run=_diagnose)

    command = commands.add_parser("engineer", help="produire un rapport d'ingénieur")
    command.add_argument("sessions", type=Path, nargs="+", help="répertoires de sessions exportées")
    command.add_argument(
        "--reference",
        choices=("engine", "best", "median"),
        default="engine",
        help="référence des diagnostics",
    )
    _add_diagnostic_options(command)
    command.set_defaults(run=_engineer)

    command = commands.add_parser(
        "multicar", help="faire rouler plusieurs voitures ensemble, sans interaction"
    )
    command.add_argument("track", help="identifiant ou fichier du circuit")
    command.add_argument(
        "--car",
        dest="cars",
        action="append",
        required=True,
        metavar="VÉHICULE:PILOTE[:GRAINE[:DÉPART]]",
        help="une voiture, avec sa graine et son retard au départ en secondes (répétable)",
    )
    command.add_argument("-n", "--laps", type=int, default=3, help="nombre de tours")
    command.add_argument("--until", type=float, help="arrêt anticipé, en secondes")
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
    command.set_defaults(run=_multicar)


def _add_diagnostic_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--thresholds", type=Path, help="fichier YAML/JSON des seuils")
    command.add_argument(
        "--causes",
        action="store_true",
        help="rejouer la session sans chaque imperfection, pour confirmer les causes",
    )
    command.add_argument(
        "--setup", action="store_true", help="chercher les réglages que le moteur trouve meilleurs"
    )
    command.add_argument(
        "--path",
        type=Path,
        help="circuit ou trajectoire de la session, s'il n'est pas fourni",
    )
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")


# Layout of a track --------------------------------------------------------------------------------


def _layout(options: argparse.Namespace, sectors: int | None = None) -> TrackLayout:
    return track_layout(load_track(options.track), sectors)


def _sectors(options: argparse.Namespace) -> int:
    layout = _layout(options, options.sectors)
    if options.json:
        print(json.dumps(layout.to_dict(), ensure_ascii=False, indent=2))
        return EXIT_OK
    origin = "définis par le circuit" if layout.sectors_origin == "track" else "parts égales"
    print(f"{layout.track_id}, {layout.length_m:.1f} m, secteurs : {origin}\n")
    print_table(
        ["secteur", "début", "fin", "longueur", "virages"],
        [
            [
                f"S{sector.number}",
                f"{sector.start_m:.1f} m",
                f"{sector.end_m:.1f} m",
                f"{sector.end_m - sector.start_m:.1f} m",
                ", ".join(
                    corner.name
                    for corner in layout.corners
                    if layout.sector_at(corner.apex_m) == sector
                ),
            ]
            for sector in layout.sectors
        ],
    )
    return EXIT_OK


def _corners(options: argparse.Namespace) -> int:
    layout = _layout(options)
    if options.json:
        print(json.dumps(layout.to_dict(), ensure_ascii=False, indent=2))
        return EXIT_OK
    origin = "définis par le circuit" if layout.corners_origin == "track" else "détectés"
    print(f"{layout.track_id}, {layout.length_m:.1f} m, virages : {origin}\n")
    print_table(
        ["virage", "nom", "sens", "début", "corde", "fin", "longueur", "angle", "rayon", "secteur"],
        [
            [
                str(corner.number),
                corner.name,
                "gauche" if corner.direction == "left" else "droite",
                f"{corner.start_m:.1f} m",
                f"{corner.apex_m:.1f} m",
                f"{corner.end_m:.1f} m",
                f"{corner.length_m:.1f} m",
                f"{corner.angle_deg:.0f}°",
                f"{corner.radius_m:.1f} m",
                f"S{layout.sector_at(corner.apex_m).number}",
            ]
            for corner in layout.corners
        ],
    )
    return EXIT_OK


# Sessions -----------------------------------------------------------------------------------------


def _reference(text: str) -> str | int:
    return int(text) if text.isdigit() else text


def _range(interval: Interval | None) -> str:
    return "" if interval is None else f"{interval.low:.3f} à {interval.high:.3f} s"


def _analyze(options: argparse.Namespace) -> int:
    result = analyze_session(options.session, _reference(options.reference))
    data, times = result.data, result.lap_times
    known = "le moteur" if result.reference_lap is None else f"le tour n° {result.reference_lap}"
    print(f"{data.label}, session {data.context.run_id}")
    print(
        f"Tours : {len(data.laps)}, dont {len(data.valid_laps)} valides. "
        f"Référence : {known}, {format_lap_time(result.reference_s)}\n"
    )
    if times is not None:
        rows = [
            ["meilleur", format_lap_time(times.minimum), ""],
            ["moyenne", format_lap_time(times.mean), _range(times.mean_interval)],
            ["médiane", format_lap_time(times.median), _range(times.median_interval)],
            ["plus lent", format_lap_time(times.maximum), ""],
        ]
        if times.std is not None:
            rows.append(["écart type", f"{times.std:.3f} s", ""])
        if result.theoretical_best is not None:
            best = result.theoretical_best
            rows.append(["somme des meilleurs secteurs", format_lap_time(best.time_s), ""])
        print_table(["tours valides", "temps", f"intervalle à {100 * result.level:g} %"], rows)
        print()
        _print_parts(result.sector_statistics)
        if options.corners and result.zone_statistics:
            print()
            _print_parts(result.zone_statistics)
        print()
    interval = result.invalid_rate_interval
    print(
        f"Tours non valides : {100 * result.invalid_rate:.0f} % "
        f"(entre {100 * interval.low:.0f} et {100 * interval.high:.0f} %)"
    )
    if result.theoretical_best is not None:
        print("La somme des meilleurs secteurs n'a été réalisée dans aucun tour.")
    print_end(options, result.warnings, result.export)
    return EXIT_OK


def _print_parts(parts: Sequence[PartStatistics]) -> None:
    print_table(
        ["partie", "meilleur", "tour", "moyenne", "écart type", "écart à la référence"],
        [
            [
                part.name,
                f"{part.times.minimum:.3f} s",
                str(part.best_lap),
                f"{part.times.mean:.3f} s",
                "" if part.times.std is None else f"{part.times.std:.3f} s",
                "" if part.mean_gap_s is None else f"{part.mean_gap_s:+.3f} s",
            ]
            for part in parts
        ],
    )


# Diagnostics --------------------------------------------------------------------------------------


def _again(options: argparse.Namespace, data: SessionData) -> SessionResult:
    """The session driven again, for what its files do not hold."""
    if data.directory is None:
        raise ConfigurationError("session exportée attendue")
    return restore_session(data.directory, load_path(options.path) if options.path else None)


def _details(
    options: argparse.Namespace, data: SessionData, thresholds: DiagnosticThresholds
) -> tuple[SessionData, CounterfactualAnalysis | None, tuple[Finding, ...]]:
    """Causes and setup, if they are asked for. The session is then driven again."""
    if not options.causes and not options.setup:
        return data, None, ()
    session = _again(options, data)
    causes = None
    if options.causes:
        causes = explain_session(session, workers=min(_MOST_WORKERS, os.cpu_count() or 1))
    setup: tuple[Finding, ...] = ()
    if options.setup:
        reference = session.reference
        setup = diagnose_setup(
            reference.vehicle,
            session.plan.path,
            session=session,
            thresholds=thresholds,
            environment=reference.environment,
            settings=reference.settings,
        )
    return session_data(session), causes, setup


def _diagnose(options: argparse.Namespace) -> int:
    thresholds = load_thresholds(options.thresholds) if options.thresholds else None
    target: Path = options.target
    causes: CounterfactualAnalysis | None = None
    setup: tuple[Finding, ...] = ()
    if options.against is not None and options.reference is not None:
        raise ConfigurationError("--against et --reference : une seule référence attendue")
    if (target / "session.json").is_file():
        data, causes, setup = _details(
            options, session_data(target), thresholds or DiagnosticThresholds()
        )
        reference: Any = _reference(options.reference or "engine")
        if options.against is not None:
            reference = lap_trace(options.against)
        result = diagnose_session(data, reference, thresholds=thresholds, counterfactual=causes)
    elif options.against is None or options.causes or options.setup:
        raise ConfigurationError(
            f"{target} : un tour seul se diagnostique avec --against, sans --causes ni --setup"
        )
    else:
        result = diagnose_performance(options.against, target, thresholds=thresholds)
    _print_diagnosis(result, setup)
    if causes is not None:
        _print_causes(causes)

    def export(directory: Path) -> None:
        result.export(directory)
        if causes is not None:
            causes.export(directory)
        if setup:
            text = json.dumps([item.to_dict() for item in setup], ensure_ascii=False, indent=2)
            file = directory / "setup_findings.json"
            file.write_text(text + "\n", encoding="utf-8", newline="\n")

    print_end(options, result.warnings, export)
    return EXIT_OK


def _print_diagnosis(result: Diagnosis, setup: Sequence[Finding]) -> None:
    print(
        f"Référence : {result.reference}, {format_lap_time(result.reference_s)}\n"
        f"Écart moyen : {result.gap_s:+.3f} s sur {len(result.laps)} tours, dont "
        f"{result.reported_s:.3f} s rattachés à un problème, {result.occasional_s:.3f} s "
        f"occasionnels, {result.unexplained_s:+.3f} s inexpliqués\n"
    )
    findings = (*result.findings, *setup)
    for item in findings:
        print(f"- {item.statement}")
        marks = [EVIDENCE[item.evidence], RELIABILITY[item.reliability]]
        if item.confirmation is not None:
            word = "confirmé" if item.confirmation.confirmed else "non confirmé"
            marks.append(
                f"{word} en rejouant la session avec ce réglage"
                if item in setup
                else f"{word} en rejouant la session sans « {item.confirmation.name} »"
            )
        print(f"  [{item.id}] {' ; '.join(marks)}")
        if item.experiment is not None:
            print(f"  À essayer : {item.experiment.text}")
    for irregular in result.irregularities:
        print(f"- {irregular.statement}")
    if not findings and not result.irregularities:
        print("Aucun problème justifié par les mesures.")
    for note in result.notes:
        print(f"Limite : {note}")


def _print_causes(causes: CounterfactualAnalysis) -> None:
    rows = []
    for item in causes.ranked():
        if item.gain is None:
            continue
        interval = item.gain.mean_interval
        between = f"{interval.low:+.3f} à {interval.high:+.3f} s" if interval else ""
        rows.append([item.name, f"{item.gain.mean:+.3f} s", between, str(item.gain.count)])
    if not rows:
        return
    print()
    print_table(["sans cette imperfection", "gain par tour", "intervalle à 95 %", "tours"], rows)
    if causes.total is not None and causes.residual_s is not None:
        print(
            f"\nSans aucune : {causes.total.mean:+.3f} s. Les effets ne s'additionnent pas : "
            f"{causes.residual_s:+.3f} s ne reviennent à aucune imperfection seule."
        )


def _engineer(options: argparse.Namespace) -> int:
    thresholds = load_thresholds(options.thresholds) if options.thresholds else None
    if options.path and len(options.sessions) > 1:
        raise ConfigurationError("--path : une seule session attendue")
    gathered = [
        _details(options, session_data(path), thresholds or DiagnosticThresholds())
        for path in options.sessions
    ]
    report = engineer_report(
        [data for data, _, _ in gathered],
        reference=options.reference,
        counterfactuals=[causes for _, causes, _ in gathered if causes is not None],
        setup=[item for _, _, setup in gathered for item in setup],
        thresholds=thresholds,
    )
    print(report.markdown())
    print_end(options, (), report.export)
    return EXIT_OK


# Several cars -------------------------------------------------------------------------------------


def _entry(text: str, track: Any) -> CarEntry:
    vehicle, driver, seed, delay, *others = [*text.split(":"), "", "", ""]
    if not vehicle or not driver or any(others):
        raise ConfigurationError(f"--car {text} : VÉHICULE:PILOTE[:GRAINE[:DÉPART]] attendu")
    try:
        entry = CarEntry(
            load_vehicle(vehicle),
            track,
            load_driver(driver),
            seed=int(seed) if seed else None,
            start_delay_s=float(delay) if delay else 0.0,
        )
    except ConfigurationError:
        raise
    except ValueError as error:
        raise ConfigurationError(f"--car {text} : graine ou retard illisible") from error
    return entry


def _multicar(options: argparse.Namespace) -> int:
    track = load_track(options.track)
    # Cars of the same model share one object, hence one plan.
    known: dict[str, Any] = {}
    entries = []
    for text in options.cars:
        entry = _entry(text, track)
        vehicle = known.setdefault(text.split(":")[0], entry.vehicle)
        entries.append(dataclasses.replace(entry, vehicle=vehicle))
    result = simulate_together(entries, options.laps, until_s=options.until)
    print(
        f"{track.name}, {len(result.cars)} voitures sans interaction, horloge arrêtée à "
        f"{result.clock_s:.2f} s\n"
    )
    order = result.progress_order()
    rows = []
    for rank, name in enumerate(order, start=1):
        car = result.car(name)
        progress = car.progress_at(result.clock_s) or 0.0
        best = min((lap.lap_time_s for lap in car.laps if lap.valid and lap.lap_time_s), default=0)
        rows.append(
            [
                str(rank),
                name,
                car.vehicle.name,
                car.status.value,
                str(car.completed_laps),
                f"{progress:.1f} m",
                format_lap_time(best) if best else "",
                "" if car.total_time_s is None else format_lap_time(car.total_time_s),
            ]
        )
    print_table(
        ["ordre", "voiture", "véhicule", "état", "tours", "progression", "meilleur", "total"], rows
    )
    waiting = [car.id for car in result.cars if car.id not in order]
    if waiting:
        print(f"\nPas encore parties : {', '.join(waiting)}")
    print("\nOrdre de progression sur l'axe du circuit : ce n'est pas un classement de course.")
    print_end(options, (), result.export)
    return EXIT_OK
