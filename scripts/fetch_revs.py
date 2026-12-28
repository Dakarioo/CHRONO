"""Download the measured laps that the external validation uses, reduced to 100 Hz.

Source: Kegelman, John C. and Gerdes, J. Christian, *2013 Monterey Motorsports Reunion*, Revs
Vehicle Dynamics Database, Stanford Digital Repository, https://purl.stanford.edu/tt103jr6546.
License: Open Data Commons Attribution License 1.0. The files describe people driving: they must not
be used to identify them.

The eight sessions weigh 6.1 GB at 1 kHz. They are read by blocks and never stored whole: only one
row out of ten and the useful columns are kept (about 300 MB). The SHA-1 digest of each complete
file is compared with the one that the repository publishes. Nothing goes into this repository.

Usage: ``uv run python scripts/fetch_revs.py DIRECTORY [SESSION ...]``
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ITEM = "tt103jr6546"
SESSIONS = (
    "20130810_01_01_01",
    "20130810_02_01_01",
    "20130811_01_01_01",
    "20130811_02_01_01",
    "20130815_01_01_02",
    "20130816_01_01_02",
    "20130817_01_01_02",
    "20130817_02_01_02",
)
COLUMNS = (
    "time",
    "handwheelAngle",
    "throttle",
    "brake",
    "clutch",
    "engineSpeed",
    "gpsTime",
    "latitude",
    "longitude",
    "altitude",
    "horizontalSpeed",
    "vxCG",
    "vyCG",
    "axCG",
    "ayCG",
    "azCG",
    "yawAngle",
    "pitchAngle",
    "rollAngle",
    "yawRate",
    "sideSlip",
    "distance",
    "gpsPosMode",
    "posAccuracy_north",
    "posAccuracy_east",
    "velAccuracy_north",
)
KEPT_ROWS = 10
BLOCK = 8 << 20
ATTEMPTS = 40


def fetch(url: str, extra: tuple[str, ...] = ()) -> bytes:
    """Read an address with curl, which copes with the slow answers of the server."""
    curl = shutil.which("curl")
    if curl is None:
        raise SystemExit("curl est nécessaire au téléchargement")
    for attempt in range(ATTEMPTS):
        done = subprocess.run(  # noqa: S603
            [curl, "-sS", "-f", "-L", "-m", "90", *extra, url], capture_output=True, check=False
        )
        if done.returncode == 0:
            return done.stdout
        time.sleep(min(60, 3 * (attempt + 1)))
    raise SystemExit(f"{url} : abandon après {ATTEMPTS} essais")


def published(node: Any, found: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Size and digest of each file, from the description of the item."""
    if isinstance(node, dict):
        if "filename" in node and "hasMessageDigests" in node:
            digests = {item["type"]: item["digest"] for item in node["hasMessageDigests"]}
            found[node["filename"]] = {"size": node["size"], "sha1": digests["sha1"]}
        for value in node.values():
            published(value, found)
    elif isinstance(node, list):
        for value in node:
            published(value, found)
    return found


def reduce_session(session: str, expected: dict[str, Any], directory: Path) -> str:
    """Stream one session, keep the useful part and check the digest of the whole."""
    name = f"{session}_grandsport.csv"
    target = directory / f"{session}_grandsport_100hz.csv"
    digest, total, count, rest = hashlib.sha1(usedforsecurity=False), 0, -1, b""
    index: list[int] = []
    part = target.with_suffix(".part")
    with part.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        while total < expected["size"]:
            end = min(total + BLOCK, expected["size"]) - 1
            data = fetch(
                f"https://stacks.stanford.edu/file/{ITEM}/{name}", ("-r", f"{total}-{end}")
            )
            if len(data) != end - total + 1:
                raise SystemExit(f"{name} : bloc incomplet à {total}")
            digest.update(data)
            total += len(data)
            lines = (rest + data).split(b"\n")
            rest = lines.pop()
            for line in lines:
                cells = line.decode("latin-1").strip().split(",")
                if not index:
                    if cells[0] == "time":
                        index = [cells.index(column) for column in COLUMNS]
                        writer.writerow(COLUMNS)
                    continue
                # The first row after the names gives the units.
                if count >= 0 and count % KEPT_ROWS == 0:
                    writer.writerow([cells[i].strip() for i in index])
                count += 1
    if digest.hexdigest() != expected["sha1"]:
        part.unlink()
        raise SystemExit(f"{name} : somme de contrôle SHA-1 différente de celle publiée")
    part.replace(target)
    return f"{name} : {count} lignes lues, SHA-1 conforme"


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    item = json.loads(fetch(f"https://purl.stanford.edu/{ITEM}.json"))
    files = published(item, {})
    sessions = sys.argv[2:] or list(SESSIONS)
    # Two at a time: the server is slow, and it is shared.
    with ThreadPoolExecutor(2) as pool:
        jobs = [
            pool.submit(reduce_session, name, files[f"{name}_grandsport.csv"], directory)
            for name in sessions
        ]
        for job in jobs:
            print(job.result(), flush=True)


if __name__ == "__main__":
    main()
