"""Commands of the viewer: ``chrono replay``."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from chrono.console import print_table
from chrono.replay import CHUNK_S, check_replay, prepare_replay
from chrono.replay.package import files_of

EXIT_OK, EXIT_FAILED_CHECK = 0, 1


def add_replay_commands(commands: Any) -> None:
    """Declare the commands on the parser of the command line."""
    group = commands.add_parser("replay", help="préparer une course pour CHRONO Replay")
    actions = group.add_subparsers(title="commandes de relecture", required=True, metavar="ACTION")

    command = actions.add_parser("prepare", help="écrire le paquet d'une course exportée")
    command.add_argument("race", type=Path, help="répertoire de la course (chrono race run -o)")
    command.add_argument(
        "-o", "--output", type=Path, required=True, help="répertoire du paquet, ou fichier .zip"
    )
    command.add_argument(
        "--chunk", type=float, default=CHUNK_S, help="durée d'une tranche de positions (s)"
    )
    command.set_defaults(run=_prepare)

    command = actions.add_parser("check", help="contrôler un paquet")
    command.add_argument("package", type=Path, help="répertoire ou fichier .zip du paquet")
    command.add_argument("--race", type=Path, help="course d'origine, pour comparer chaque valeur")
    command.set_defaults(run=_check)


def _prepare(options: argparse.Namespace) -> int:
    manifest = prepare_replay(options.race, options.output, chunk_s=options.chunk)
    race, positions = manifest["race"], manifest["positions"]
    entries = [*manifest["files"].values(), manifest["history"], *positions["chunks"]]
    print(f"{race['name'] or manifest['track']['name']}, {manifest['track']['name']}\n")
    print(f"Voitures    : {len(manifest['cars'])}")
    print(f"Durée       : {race['race_time_s']:.1f} s, {len(positions['chunks'])} tranches")
    print(f"Taille      : {sum(entry['bytes'] for entry in entries) / 1e6:.2f} Mo")
    print(f"Identifiant : {race['race_id']}, empreinte du résultat : {race['digest']}")
    print(f"\nPaquet : {options.output} ({len(files_of(manifest)) + 1} fichiers)")
    return EXIT_OK


def _check(options: argparse.Namespace) -> int:
    checks = check_replay(options.package, options.race)
    print_table(
        ["contrôle", "verdict", "détail"],
        [[check.name, "ok" if check.passed else "ÉCHEC", check.detail] for check in checks],
    )
    failed = sum(not check.passed for check in checks)
    print(f"\n{len(checks) - failed} contrôles réussis sur {len(checks)}")
    return EXIT_FAILED_CHECK if failed else EXIT_OK
