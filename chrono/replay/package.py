"""Preparation of a package from the directory of an exported race.

==================== ===============================================================================
``manifest.json``    versions, race, cars, columns, and the size and SHA-256 of every other file
``track.json``       axis, edges, start line, sectors, corners and grid, in the plane of the track
``race.json``        the race file: enough to run the same race again
``result.json``      final classification and counts, as exported
``events.json``      events, attempts and contacts, as exported
``laps.json``        laps of each car, with its sectors, its mistakes and what the traffic did
``history.bin``      provisional classification at regular times
``positions/N.bin``  positions, one file for each slice of time
==================== ===============================================================================

Nothing is computed about the race itself. The only new values are the coordinates of the track,
given by the same functions as the ones that the engine uses.
"""

from __future__ import annotations

import csv
import hashlib
import json
import zipfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
from numpy.typing import NDArray

from chrono._version import REPLAY_FORMAT_VERSION, __version__
from chrono.core.checks import check_number
from chrono.core.config import read_config
from chrono.core.errors import ConfigurationError, ExportError
from chrono.multicar.frame import TrackFrame
from chrono.multicar.reader import read_multicar
from chrono.racing.classification import RaceStatus
from chrono.racing.control import STATES
from chrono.racing.export import RaceExport, read_race
from chrono.replay.codec import Column, encode
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import track_layout
from chrono.tracks.loader import track_from_dict
from chrono.tracks.model import Track

FORMAT = "chrono-replay"
MANIFEST_FILE = "manifest.json"
#: Duration (s) of a slice of the positions.
CHUNK_S = 30.0
STATUSES = tuple(status.value for status in RaceStatus)
#: Distance (m) between two nodes of the axis and of the edges.
_STEP_M = 1.0
#: Largest distance (m) between a recorded position and the same one placed again from the axis. The
#: exports round to the millimetre. More means that the track is not the one of the race.
PLACE_TOLERANCE_M = 0.01

POSITION_COLUMNS = (
    Column("time_s", "s", 10_000, "Temps depuis le signal"),
    Column("x_m", "m", 1_000, "Position X"),
    Column("y_m", "m", 1_000, "Position Y"),
    Column("heading_rad", "rad", 100_000, "Cap, sens trigonométrique depuis l'axe X"),
    Column("progress_m", "m", 1_000, "Position le long de l'axe, tours compris"),
    Column("lateral_offset_m", "m", 10_000, "Écart à l'axe, positif à gauche"),
    Column("speed_mps", "m/s", 1_000, "Vitesse"),
    Column("acceleration_mps2", "m/s²", 1_000, "Accélération longitudinale"),
    Column("lap", "1", 1, "Tour en cours, à partir de 1"),
    Column("position", "1", 1, "Position provisoire dans la course"),
    Column("state", "", 1, "Situation, rang dans states"),
)
HISTORY_COLUMNS = (
    Column("time_s", "s", 10_000, "Temps depuis le signal"),
    Column("position", "1", 1, "Position provisoire"),
    Column("laps", "1", 1, "Tours terminés"),
    Column("progress_m", "m", 1_000, "Distance le long de l'axe depuis la ligne, tours compris"),
    Column("status", "", 1, "Statut, rang dans statuses"),
    Column("gap_leader_s", "s", 10_000, "Écart au premier"),
    Column("gap_ahead_s", "s", 10_000, "Écart à la voiture de devant"),
    Column("gap_behind_s", "s", 10_000, "Écart à la voiture de derrière"),
    Column("laps_down", "1", 1, "Tours de retard sur le premier"),
    Column("behind_leader_m", "m", 1_000, "Distance au premier le long de l'axe"),
)


def prepare_replay(
    directory: str | Path, output: str | Path, *, chunk_s: float = CHUNK_S
) -> dict[str, Any]:
    """Write the package of an exported race and return its manifest.

    ``output`` is a directory or, if its name ends with ``.zip``, an archive. An older package is
    replaced. Any other directory that is not empty is refused.
    """
    check_number("chunk_s", chunk_s, ge=1, le=3600)
    export = read_race(directory)
    files, manifest = _build(export, float(chunk_s))
    files[MANIFEST_FILE] = _json(manifest, indent=1)
    path = Path(output)
    try:
        if path.suffix.lower() == ".zip":
            _write_archive(path, files)
        else:
            _clear(path)
            for name, content in files.items():
                (path / name).parent.mkdir(parents=True, exist_ok=True)
                (path / name).write_bytes(content)
    except OSError as error:
        raise ExportError(f"export impossible dans {path} : {error}") from error
    return manifest


def _build(export: RaceExport, chunk_s: float) -> tuple[dict[str, bytes], dict[str, Any]]:
    result, config = export.result, export.result["config"]
    track = track_from_dict(config["track"])
    names = [car["id"] for car in result["cars"]]
    positions = _positions(export, names)
    _check_places(track, positions)
    shared = read_multicar(export.directory).summary
    files = {
        "track.json": _json(describe_track(track, export.events)),
        "race.json": _json(config),
        "result.json": _json(
            {key: result[key] for key in ("classification", "statistics", "race_time_s")}
        ),
        "events.json": _json(
            {
                "events": export.events,
                "attempts": result["attempts"],
                "contacts": result["contacts"],
            }
        ),
        "laps.json": _json(_laps(export)),
    }
    manifest: dict[str, Any] = {
        "format": FORMAT,
        "version": REPLAY_FORMAT_VERSION,
        "chrono_version": __version__,
        "race": {
            "race_id": result["race_id"],
            "digest": result["digest"],
            "name": config.get("name", ""),
            "seed": config.get("seed", 0),
            "laps": result["laps"],
            "race_time_s": result["race_time_s"],
            "format_version": result["version"],
            "chrono_version": result["chrono_version"],
            "race_model_version": result["race_model_version"],
            "physics_model_version": shared["cars"][0]["physics_model_version"],
            "sampling_s": config["settings"]["sampling_s"],
            "history_s": config["settings"]["history_s"],
            "time_step_s": config["settings"]["time_step_s"],
        },
        "track": result["track"],
        "cars": _cars(result, positions),
        "states": list(STATES),
        "statuses": list(STATUSES),
    }
    history, count = _history(export, names)
    files["history.bin"] = encode(HISTORY_COLUMNS, history, [count] * len(names))
    slices = _slices(names, positions, float(result["race_time_s"]), chunk_s)
    for rank, (content, _) in enumerate(slices):
        files[_chunk_name(rank)] = content
    manifest["files"] = {
        PurePosixPath(name).stem: _entry(name, files[name])
        for name in ("track.json", "race.json", "result.json", "events.json", "laps.json")
    }
    manifest["history"] = _entry("history.bin", files["history.bin"]) | {
        "rows_per_car": count,
        "columns": [column._asdict() for column in HISTORY_COLUMNS],
    }
    manifest["positions"] = {
        "chunk_s": chunk_s,
        "columns": [column._asdict() for column in POSITION_COLUMNS],
        "chunks": [
            _entry(_chunk_name(rank), content) | {"rows": rows}
            for rank, (content, rows) in enumerate(slices)
        ],
    }
    manifest["source"] = _source(export.directory)
    return files, manifest


def _chunk_name(rank: int) -> str:
    return f"positions/{rank:04d}.bin"


def _json(data: Any, indent: int | None = None) -> bytes:
    separators = None if indent else (",", ":")
    text = json.dumps(
        data, ensure_ascii=False, indent=indent, separators=separators, allow_nan=False
    )
    return (text + "\n").encode()


def _entry(name: str, content: bytes) -> dict[str, Any]:
    return {
        "path": name,
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def _source(directory: Path) -> list[dict[str, Any]]:
    """Files of the race that the same race always writes the same way, to find them again.

    ``race_result.json`` holds the date of the export: ``race_id`` and ``digest`` identify it.
    """
    found = [directory / "race_events.json", directory / "classification_history.csv"]
    found += [directory / "laps.csv", *sorted(directory.glob("positions.*"))]
    return [_entry(path.name, path.read_bytes()) for path in found]


# Contents -----------------------------------------------------------------------------------------


def _cars(
    result: Mapping[str, Any], positions: Mapping[str, Mapping[str, NDArray[Any]]]
) -> list[dict[str, Any]]:
    """Cars entered in the race, by number, those that did not start included."""
    lines = {line["car"]: line for line in result["classification"]}
    reactions = {car["id"]: car["reaction_s"] for car in result["cars"]}
    cars = []
    for entry in sorted(result["config"]["entries"], key=lambda entry: entry["number"]):
        line = next(line for line in lines.values() if line["number"] == entry["number"])
        name, vehicle, driver = line["car"], entry["car"], entry["driver"]
        starts = name in reactions
        cars.append(
            {
                "id": name,
                "number": entry["number"],
                "driver": {key: driver.get(key, "") for key in ("id", "name", "description")},
                "vehicle": {key: vehicle.get(key, "") for key in ("id", "name", "description")}
                | {key: vehicle["body"][key] for key in ("length_m", "width_m")},
                "grid": line["grid"],
                "starts": starts,
                "reaction_s": reactions.get(name),
                "retires_after": entry.get("retires_after"),
                "last_s": float(positions[name]["time_s"][-1]) if starts else None,
            }
        )
    return cars


def describe_track(track: Track, events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Coordinates (m) of a track, in the frame of the positions: X to the right, Y upwards."""
    mesh, layout = track.mesh(_STEP_M), track_layout(track)

    def across(distance: FloatArray) -> tuple[FloatArray, FloatArray]:
        """Points of the left and right edges."""
        position = np.asarray(distance, dtype=np.float64)
        left, right = track.widths(np.mod(position + track.start_line_m, track.length_m))
        return frame.point(position, left), frame.point(position, -right)

    frame = TrackFrame(track)
    left, right = across(mesh.distance_m)

    def line(distance: float) -> list[list[float]]:
        """Line across the track."""
        return [_rounded(side[:, 0]) for side in across(np.array([distance]))]

    grid = next((event for event in events if event["type"] == "grid"), None)
    slots = grid["data"]["slots"] if grid else []
    return {
        "id": track.id,
        "name": track.name,
        "description": track.description,
        "length_m": track.length_m,
        "step_m": mesh.step_m,
        "axis": {
            "x_m": _rounded(mesh.x_m),
            "y_m": _rounded(mesh.y_m),
            "heading_rad": _rounded(mesh.heading_rad, 7),
        },
        "left": {"x_m": _rounded(left[0]), "y_m": _rounded(left[1])},
        "right": {"x_m": _rounded(right[0]), "y_m": _rounded(right[1])},
        "start_line": line(0.0),
        "sectors_origin": layout.sectors_origin,
        "sectors": [
            {"number": s.number, "start_m": s.start_m, "end_m": s.end_m, "line": line(s.start_m)}
            for s in layout.sectors
        ],
        "corners_origin": layout.corners_origin,
        "corners": [
            {
                "number": corner.number,
                "name": corner.name,
                "direction": corner.direction,
                "start_m": corner.start_m,
                "apex_m": corner.apex_m,
                "end_m": corner.end_m,
                "radius_m": corner.radius_m,
                "angle_deg": corner.angle_deg,
                "apex": line(corner.apex_m),
            }
            for corner in layout.corners
        ],
        "grid": [
            {"car": car} | slot
            for car, slot in zip(grid["cars"] if grid else [], slots, strict=True)
        ],
    }


def _rounded(values: FloatArray, digits: int = 4) -> list[float]:
    return [float(value) for value in np.round(values, digits) + 0.0]


def _laps(export: RaceExport) -> list[dict[str, Any]]:
    """Completed laps of each car. The first one is timed from the signal, like the race itself.

    The sectors of ``laps.csv`` start when the car crosses the line: on the first lap, they leave
    out the time spent before it.
    """
    sectors: dict[tuple[str, int], dict[str, Any]] = {}
    for row in _rows(export.directory / "laps.csv"):
        times = [float(v) for k, v in row.items() if k.startswith("sector_") and v]
        sectors[row["car"], int(row["lap"])] = {
            "sectors_s": times,
            "valid": row["valid"] == "1",
        }
    errors: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in _rows(export.directory / "events.csv"):
        error: dict[str, Any] = {
            "corner": int(row["corner"]),
            "kind": row["kind"],
            "distance_m": float(row["distance_m"]),
            "value": float(row["value"]),
        }
        if "track_corner" in row:
            # The races exported before CHRONO 0.6 do not have it.
            error["track_corner"] = int(row["track_corner"]) if row["track_corner"] else None
        errors[row["car"], int(row["lap"])].append(error)
    cars = []
    for car in export.result["cars"]:
        name, laps, clock = car["id"], [], 0.0
        for lap in car["laps"]:
            key = (name, lap["lap"])
            clock += lap["lap_time_s"]
            traffic = {k: lap[k] for k in ("kind", "behind_s", "held_s", "slipstream_s", "aside_s")}
            laps.append(
                {"lap": lap["lap"], "lap_time_s": lap["lap_time_s"], "end_s": clock}
                | sectors.get(key, {"sectors_s": [], "valid": None})
                | {"errors": errors.pop(key, []), "traffic": traffic}
            )
        # Mistakes of a lap that was never completed: a car that retired made them too.
        left = [
            {"lap": lap} | error
            for (owner, lap), items in sorted(errors.items())
            if owner == name
            for error in items
        ]
        cars.append({"car": name, "laps": laps, "unfinished_lap_errors": left})
    return cars


def _rows(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigurationError(f"{path} : lecture impossible ({error})") from error


def _history(export: RaceExport, names: Sequence[str]) -> tuple[dict[str, FloatArray], int]:
    """Columns of the provisional classification, car after car, and the number of instants."""
    rows: dict[str, list[dict[str, str]]] = {name: [] for name in names}
    for row in export.history():
        if row["car"] not in rows:
            raise ConfigurationError(f"classement : voiture inconnue « {row['car']} »")
        rows[row["car"]].append(row)
    count = len(rows[names[0]])
    ordered = [row for name in names for row in rows[name]]
    times = np.array([float(row["time_s"]) for row in ordered])
    if len(ordered) != count * len(names) or not count:
        raise ConfigurationError("classement : toutes les voitures attendues à chaque instant")
    if np.any(times.reshape(len(names), count) != times[:count]):
        raise ConfigurationError("classement : instants différents d'une voiture à l'autre")
    codes = {status: float(rank) for rank, status in enumerate(STATUSES)}
    columns = {}
    for column in HISTORY_COLUMNS:
        texts = [row[column.name] for row in ordered]
        if column.name == "status":
            values = [codes[text] for text in texts]
        else:
            values = [float(text) if text else np.nan for text in texts]
        columns[column.name] = np.array(values)
    return columns, count


def _positions(export: RaceExport, names: Sequence[str]) -> dict[str, dict[str, NDArray[Any]]]:
    """Columns of the positions of each car, checked."""
    columns = export.positions()
    missing = [c.name for c in POSITION_COLUMNS if c.name not in columns]
    if missing:
        raise ConfigurationError(f"positions : colonnes absentes : {', '.join(missing)}")
    if set(np.unique(columns["car"]).tolist()) != set(names):
        raise ConfigurationError("positions : les voitures ne sont pas celles du résultat")
    ranks = np.array([STATES.index(state) for state in columns["state"].tolist()], dtype=np.float64)
    cars = {}
    for name in names:
        own = columns["car"] == name
        car = {
            c.name: ranks[own] if c.name == "state" else columns[c.name][own]
            for c in POSITION_COLUMNS
        }
        if np.any(np.diff(car["time_s"]) <= 0.0):
            raise ConfigurationError(f"positions : temps non croissants pour {name}")
        cars[name] = car
    return cars


def _check_places(track: Track, positions: Mapping[str, Mapping[str, NDArray[Any]]]) -> None:
    """The positions must lie where the axis and the distance to it put them.

    The viewer moves the cars along the axis between two instants: this makes sure it can.
    """
    frame = TrackFrame(track)
    for name, car in positions.items():
        x, y = frame.point(car["progress_m"], car["lateral_offset_m"])
        gap = float(np.hypot(x - car["x_m"], y - car["y_m"]).max())
        if gap > PLACE_TOLERANCE_M:
            raise ConfigurationError(
                f"positions : {name} est à {gap:.3f} m de sa place sur le circuit {track.id}"
            )


def _slices(
    names: Sequence[str],
    positions: Mapping[str, Mapping[str, NDArray[Any]]],
    duration_s: float,
    chunk_s: float,
) -> list[tuple[bytes, list[int]]]:
    """Slices of the positions, each with its number of rows for each car.

    A slice holds what it needs to interpolate at any of its instants: from the last row before its
    beginning to the first one after its end. Two slices therefore share one or two rows per car.
    """
    slices = []
    for rank in range(max(1, int(np.ceil(duration_s / chunk_s - 1e-9)))):
        start, end = rank * chunk_s, (rank + 1) * chunk_s
        parts, rows = [], []
        for name in names:
            times = positions[name]["time_s"]
            if times[-1] < start:
                rows.append(0)
                continue
            first = max(0, int(np.searchsorted(times, start, side="right")) - 1)
            last = min(len(times), int(np.searchsorted(times, end, side="left")) + 1)
            parts.append({key: values[first:last] for key, values in positions[name].items()})
            rows.append(last - first)
        joined = {
            column.name: np.concatenate([part[column.name] for part in parts] or [np.zeros(0)])
            for column in POSITION_COLUMNS
        }
        slices.append((encode(POSITION_COLUMNS, joined, rows), rows))
    return slices


# Files --------------------------------------------------------------------------------------------


def _clear(directory: Path) -> None:
    """Remove the package that a directory holds. Refuse to write among other files."""
    if not directory.exists() or not any(directory.iterdir()):
        return
    known = directory / MANIFEST_FILE
    manifest = read_config(known) if known.is_file() else {}
    if manifest.get("format") != FORMAT:
        raise ConfigurationError(
            f"{directory} : ce répertoire contient autre chose qu'un paquet de relecture"
        )
    for name in files_of(manifest):
        (directory / name).unlink(missing_ok=True)
    known.unlink()


def files_of(manifest: Mapping[str, Any]) -> list[str]:
    """Paths of the files that a manifest lists. A path that leaves the package is refused."""
    try:
        entries = [*manifest["files"].values(), manifest["history"]]
        entries += manifest["positions"]["chunks"]
        names = [str(entry["path"]) for entry in entries]
    except (KeyError, TypeError, AttributeError) as error:
        raise ConfigurationError(f"{MANIFEST_FILE} : contenu incomplet ({error!r})") from error
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
            raise ConfigurationError(f"{MANIFEST_FILE} : chemin refusé : {name}")
    return names


def _write_archive(path: Path, files: Mapping[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            # The tables are compressed already. The date is fixed: same race, same bytes.
            kind = zipfile.ZIP_STORED if name.endswith(".bin") else zipfile.ZIP_DEFLATED
            archive.writestr(zipfile.ZipInfo(name), content, kind)
