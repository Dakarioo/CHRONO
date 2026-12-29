"""Races that come with CHRONO Replay: simulate them, then write their packages.

    uv run python scripts/build_demos.py             # both races, about two minutes
    uv run python scripts/build_demos.py sprint      # one of them
    uv run python scripts/build_demos.py --from outputs/races   # from races already exported

The races are those of ``chrono/configs/races``, unchanged. ``--from`` holds one directory for each
race, named after it, as written by ``chrono race run NAME -o DIRECTORY/NAME``.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from chrono import load_race
from chrono.replay import check_replay, prepare_replay

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ROOT / "replay" / "public" / "demos"
#: In the order of the first screen, with what each race shows.
RACES = {
    "sprint": "Huit voitures de trois modèles sur cinq tours : départ arrêté, neuf dépassements.",
    "full_race": "Vingt voitures sur dix tours : dépassements réussis et manqués, attardés, "
    "sorties de piste.",
}


def build(name: str, exported: Path | None) -> str:
    """Write one package and compare it with its race."""
    with TemporaryDirectory() as directory:
        race = exported / name if exported else Path(directory)
        if not exported:
            load_race(name).run().export(race)
        prepare_replay(race, DEMOS / name)
        failed = [check.name for check in check_replay(DEMOS / name, race) if not check.passed]
    if failed:
        raise SystemExit(f"{name} : contrôles échoués : {', '.join(failed)}")
    return f"{name} : paquet écrit, identique à la course"


def describe(name: str) -> dict[str, Any]:
    manifest = json.loads((DEMOS / name / "manifest.json").read_text(encoding="utf-8"))
    race = manifest["race"]
    return {
        "id": name,
        "name": race["name"],
        "description": RACES[name],
        "track": manifest["track"]["name"],
        "cars": len(manifest["cars"]),
        "laps": race["laps"],
        "race_time_s": race["race_time_s"],
        "bytes": sum(path.stat().st_size for path in (DEMOS / name).rglob("*") if path.is_file()),
        "digest": race["digest"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("races", nargs="*", metavar="COURSE", help=f"parmi {', '.join(RACES)}")
    parser.add_argument("--from", dest="exported", type=Path, help="courses déjà exportées")
    options = parser.parse_args()
    names = options.races or list(RACES)
    if unknown := set(names) - set(RACES):
        parser.error(f"course inconnue : {', '.join(sorted(unknown))}")
    with ProcessPoolExecutor(max_workers=2) as pool:
        for line in pool.map(build, names, [options.exported] * len(names)):
            print(line)
    known = [describe(name) for name in RACES if (DEMOS / name / "manifest.json").is_file()]
    text = json.dumps({"demos": known}, ensure_ascii=False, indent=2) + "\n"
    (DEMOS / "index.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
