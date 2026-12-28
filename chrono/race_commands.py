"""Commands of the races: ``chrono race``."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from chrono.console import format_lap_time, print_end, print_table
from chrono.core.errors import ConfigurationError
from chrono.engineer import engineer_report
from chrono.racing import (
    RaceResult,
    RaceSimulation,
    list_races,
    load_race,
    race_from_dict,
    read_race,
)
from chrono.racing.context import LapKind
from chrono.racing.export import POSITION_FORMATS
from chrono.racing.scenarios import SCENARIOS, run_scenarios

EXIT_OK, EXIT_FAILED_CHECK = 0, 1
_RACE_HELP = "course fournie, fichier YAML/JSON, ou répertoire d'une course exportée"
_STATUS = {
    "running": "en course",
    "finished": "terminé",
    "classified": "classé",
    "retired": "abandon",
    "not_started": "non-partant",
    "not_classified": "non classé",
}
_LAP_KIND = {LapKind.FREE: "libre", LapKind.HINDERED: "gêné", LapKind.INFLUENCED: "sous influence"}


def add_race_commands(commands: Any) -> None:
    """Declare the commands on the parser of the command line."""
    group = commands.add_parser("race", help="préparer, simuler et relire une course")
    races = group.add_subparsers(title="commandes de course", required=True, metavar="ACTION")

    command = races.add_parser("list", help="lister les courses fournies")
    command.set_defaults(run=_list)

    command = races.add_parser("grid", help="afficher la grille de départ")
    command.add_argument("race", help=_RACE_HELP)
    command.add_argument("--json", action="store_true", help="afficher la grille en JSON")
    command.set_defaults(run=_grid)

    command = races.add_parser("run", help="simuler une course")
    command.add_argument("race", help=_RACE_HELP)
    command.add_argument(
        "-n", "--laps", type=int, help="nombre de tours (défaut : ceux du fichier)"
    )
    command.add_argument("--seed", type=int, help="graine (défaut : le fichier)")
    _add_export(command)
    command.add_argument("--events", action="store_true", help="afficher les événements marquants")
    command.set_defaults(run=_run)

    command = races.add_parser("show", help="relire une course exportée")
    command.add_argument("directory", type=Path, help="répertoire de la course")
    command.add_argument("--events", action="store_true", help="afficher les événements marquants")
    command.set_defaults(run=_show)

    command = races.add_parser("replay", help="refaire une course exportée et comparer")
    command.add_argument("directory", type=Path, help="répertoire de la course")
    _add_export(command)
    command.set_defaults(run=_replay)

    command = races.add_parser("engineer", help="analyser une voiture d'une course")
    command.add_argument("race", help=_RACE_HELP)
    command.add_argument("number", type=int, help="numéro de la voiture")
    command.add_argument(
        "--alone", action="store_true", help="refaire la course sans les autres, pour comparer"
    )
    command.add_argument("-o", "--output", type=Path, help="répertoire du rapport")
    command.set_defaults(run=_engineer)

    command = races.add_parser("validate", help="exécuter les scénarios de validation")
    command.add_argument(
        "scenarios", nargs="*", metavar="SCÉNARIO", help=f"parmi {', '.join(SCENARIOS)}"
    )
    command.set_defaults(run=_validate)


def _add_export(command: argparse.ArgumentParser) -> None:
    command.add_argument("-o", "--output", type=Path, help="répertoire d'export")
    command.add_argument(
        "--positions",
        choices=POSITION_FORMATS,
        default="csv",
        help="format des positions : texte, texte compressé, binaire ou aucun (défaut : csv)",
    )


def _list(_: argparse.Namespace) -> int:
    rows = []
    for name in list_races():
        race = load_race(name)
        rows.append([name, race.name, race.track.id, str(race.laps), str(len(race.entries))])
    print_table(["identifiant", "nom", "circuit", "tours", "voitures"], rows)
    return EXIT_OK


def _grid(options: argparse.Namespace) -> int:
    race = load_race(options.race)
    slots = race.grid()
    if options.json:
        places = [
            {"number": entry.number} | slot.to_dict()
            for entry, slot in zip(race.starters(), slots, strict=True)
        ]
        print(json.dumps(places, ensure_ascii=False, indent=2))
        return EXIT_OK
    print(f"{race.track.name}, {len(slots)} voitures\n")
    print_table(
        ["position", "numéro", "véhicule", "pilote", "rangée", "distance", "écart à l'axe"],
        [
            [
                str(slot.position),
                str(entry.number),
                entry.vehicle.name,
                entry.driver.name,
                str(slot.row),
                f"{slot.distance_m:.1f} m",
                f"{slot.lateral_m:+.2f} m",
            ]
            for entry, slot in zip(race.starters(), slots, strict=True)
        ],
    )
    return EXIT_OK


def _run(options: argparse.Namespace) -> int:
    race = load_race(options.race)
    if options.laps is not None or options.seed is not None:
        data = race.to_dict()
        if options.laps is not None:
            data["laps"] = options.laps
        if options.seed is not None:
            data["seed"] = options.seed
        race = race_from_dict(data)
    _finish(options, race, race.run())
    return EXIT_OK


def _finish(options: argparse.Namespace, race: RaceSimulation, result: RaceResult) -> None:
    title = f"{race.name}, {race.track.name}" if race.name else race.track.name
    print(f"{title}, {race.laps} tours, graine {race.seed}\n")
    _print_race(result.summary())
    print(
        f"\nCalcul : {result.preparation_s:.1f} s de préparation, {result.compute_time_s:.1f} s de "
        f"course pour {result.cars.clock_s:.0f} s simulées"
    )
    if getattr(options, "events", False):
        numbered = [event.to_dict(rank) for rank, event in enumerate(result.events, start=1)]
        _print_events(numbered)
    print_end(options, (), lambda path: result.export(path, positions=options.positions))


def _show(options: argparse.Namespace) -> int:
    export = read_race(options.directory)
    data = export.result
    print(f"{data['track']['name']}, {data['laps']} tours\n")
    _print_race(data)
    if options.events:
        _print_events(export.events)
    return EXIT_OK


def _print_race(data: Mapping[str, Any]) -> None:
    """Classification and counts, from the content of ``race_result.json``."""
    rows = []
    for line in data["classification"]:
        total, gap, best = line["total_time_s"], line["gap_s"], line["best_lap_s"]
        if line["position"] == 1:
            behind = ""
        elif gap is not None:
            behind = f"+{gap:.3f} s"
        else:
            down = line["laps_down"]
            behind = f"+{down} tour{'s' if down > 1 else ''}" if total is not None else ""
        rows.append(
            [
                "-" if line["position"] is None else str(line["position"]),
                str(line["number"]),
                line["driver"],
                line["vehicle"],
                "-" if line["grid"] is None else str(line["grid"]),
                str(line["laps"]),
                "" if total is None else format_lap_time(total),
                behind,
                "" if best is None else format_lap_time(best),
                str(line["overtakes"]),
                _STATUS[line["status"]],
            ]
        )
    header = ["pos.", "n°", "pilote", "véhicule", "départ", "tours", "temps", "écart", "meilleur"]
    print_table([*header, "dépassements", "statut"], rows)
    counts = data["statistics"]
    tries = counts["attempts"]
    print(
        f"\nDépassements réussis : {tries['success']} sur {sum(tries.values())} tentatives, dont "
        f"{counts['lapping_attempts']} tentatives sur des attardés"
    )
    closest = counts["closest_m"]
    near = "" if closest is None else f", {closest:.2f} m au plus près"
    print(f"Contacts : {counts['contacts']}{near}")
    print(f"Freinages de sécurité : {counts['safety_braking']}")
    print(f"Identifiant : {data['race_id']}, empreinte du résultat : {data['digest']}")


_SHOWN = {
    "overtake": "dépasse",
    "overtake_failed": "renonce à dépasser",
    "best_lap": "meilleur tour",
    "retirement": "abandon",
    "contact": "contact",
    "off_track": "hors piste",
    "finish": "arrivée",
}


def _print_events(events: Sequence[Mapping[str, Any]]) -> None:
    print()
    rows = [
        [
            f"{event['time_s']:.2f} s",
            "" if event["lap"] is None else str(event["lap"]),
            event["cars"][0],
            _SHOWN[event["type"]],
            " ".join(event["cars"][1:]),
        ]
        for event in events
        if event["type"] in _SHOWN
    ]
    print_table(["temps", "tour", "voiture", "événement", "autre"], rows)


def _replay(options: argparse.Namespace) -> int:
    before = read_race(options.directory).result
    race = load_race(options.directory)
    result = race.run()
    _finish(options, race, result)
    same = result.digest == before["digest"]
    print(f"\nEmpreinte attendue : {before['digest']}, {'identique' if same else 'DIFFÉRENTE'}")
    if result.race_id != before["race_id"]:
        print("L'identifiant diffère : la version du modèle n'est plus celle de l'export.")
    return EXIT_OK if same else EXIT_FAILED_CHECK


def _engineer(options: argparse.Namespace) -> int:
    race = load_race(options.race, telemetry=True)
    name = next((entry.id for entry in race.starters() if entry.number == options.number), None)
    if name is None:
        raise ConfigurationError(f"aucune voiture n° {options.number} au départ")
    result = race.run()
    alone = result.alone(name).lap_times_s(name) if options.alone else ()
    header = ["tour", "temps", "situation", "derrière", "retenu", "aspiration", "hors ligne"]
    rows = []
    for rank, lap in enumerate(result.traffic(name)):
        row = [
            str(lap.lap),
            format_lap_time(lap.lap_time_s),
            _LAP_KIND[lap.kind],
            *(f"{value:.1f} s" for value in (lap.behind_s, lap.held_s, lap.slipstream_s)),
            f"{lap.aside_s:.1f} s",
        ]
        if alone:
            row.append(f"{lap.lap_time_s - alone[rank]:+.3f} s" if rank < len(alone) else "")
        rows.append(row)
    print(f"Voiture n° {options.number} : effet des autres voitures\n")
    print_table([*header, "écart sans trafic"] if alone else header, rows)
    print()
    report = engineer_report(result.session(name))
    print(report.markdown())
    print_end(options, (), report.export)
    return EXIT_OK


def _validate(options: argparse.Namespace) -> int:
    checks = run_scenarios(options.scenarios)
    print_table(
        ["scénario", "contrôle", "verdict", "détail"],
        [
            [check.scenario, check.name, "ok" if check.passed else "ÉCHEC", check.detail]
            for check in checks
        ],
    )
    failed = sum(not check.passed for check in checks)
    print(f"\n{len(checks) - failed} contrôles réussis sur {len(checks)}")
    return EXIT_FAILED_CHECK if failed else EXIT_OK
