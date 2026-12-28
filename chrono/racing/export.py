"""Files of a race, and their reading.

A race directory holds:

* ``race_result.json``: rules, classification, attempts, traffic of each lap, and everything needed
  to run the race again;
* ``classification.csv`` and ``classification_history.csv``: the final order, and the provisional
  one every second;
* ``race_events.json``: the events, in the order of time;
* ``positions.csv``, ``positions.csv.gz`` or ``positions.npz``: where every car is, 10 times per
  second by default;
* ``multicar.json``, ``laps.csv`` and ``events.csv``: those of any simulation of several cars.

The positions are by far the largest file. They are written in blocks, so the export never holds
their text in memory.
"""

from __future__ import annotations

import csv
import dataclasses
import gzip
import json
import platform
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

import numpy as np
from numpy.typing import NDArray

from chrono._version import RACE_FORMAT_VERSION, RACE_MODEL_VERSION, __version__
from chrono.core.config import read_config
from chrono.core.errors import ConfigurationError, ExportError
from chrono.multicar.reader import read_columns
from chrono.multicar.result import MULTICAR_CHANNELS
from chrono.racing.classification import Classified, Standing
from chrono.racing.control import STATES
from chrono.telemetry.schema import Channel

if TYPE_CHECKING:
    from chrono.racing.results import RaceResult

RESULT_FILE = "race_result.json"
EVENTS_FILE = "race_events.json"
POSITION_FORMATS = ("csv", "csv.gz", "npz", "none")
#: Rows of the positions written at once.
_BLOCK = 20_000

RACE_CHANNELS: tuple[Channel, ...] = (
    *MULTICAR_CHANNELS,
    Channel("position", "1", "Position provisoire dans la course"),
    Channel("state", "", f"Situation de la voiture : {', '.join(STATES)}"),
)
#: Digits after the point: a tenth of a millisecond, a millimetre, a millimetre per second.
_DIGITS = {
    "time_s": 4,
    "x_m": 3,
    "y_m": 3,
    "track_distance_m": 3,
    "lateral_offset_m": 4,
    "progress_m": 3,
    "driven_m": 3,
    "speed_mps": 3,
    "acceleration_mps2": 3,
    "heading_rad": 5,
}


def describe_race(result: RaceResult) -> dict[str, Any]:
    """Content of ``race_result.json``, without the runtime section."""
    names = list(result.names)
    length = result.cars.track.length_m
    return {
        "format": "chrono-race",
        "version": RACE_FORMAT_VERSION,
        "chrono_version": __version__,
        "race_model_version": RACE_MODEL_VERSION,
        "race_id": result.race_id,
        "digest": result.digest,
        **result.cars.track.describe(),
        "laps": result.laps,
        "race_time_s": result.cars.clock_s,
        "classification": [line.to_dict() for line in result.classification],
        "statistics": result.statistics,
        "attempts": [attempt.to_dict(names, length) for attempt in result.attempts],
        "contacts": [contact.to_dict(names) for contact in result.contacts],
        "cars": [
            {
                "id": name,
                "reaction_s": result.reactions_s[rank],
                "laps": [lap.to_dict() for lap in result.traffic(name)],
            }
            for rank, name in enumerate(names)
        ],
        "columns": [channel._asdict() for channel in RACE_CHANNELS],
        "config": result.config,
    }


def export_race(result: RaceResult, directory: Path, positions: str) -> Path:
    """Write the files of a race."""
    if positions not in POSITION_FORMATS:
        raise ConfigurationError(
            f"positions : {', '.join(POSITION_FORMATS)} attendu, reçu {positions!r}"
        )
    runtime = {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "preparation_s": result.preparation_s,
        "compute_time_s": result.compute_time_s,
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    events = {
        "format": "chrono-race-events",
        "version": RACE_FORMAT_VERSION,
        "race_id": result.race_id,
        "events": [event.to_dict(number) for number, event in enumerate(result.events, start=1)],
    }
    result.cars.export(directory, positions=False)
    try:
        _write_json(directory / RESULT_FILE, describe_race(result) | {"runtime": runtime})
        _write_json(directory / EVENTS_FILE, events)
        _write_rows(
            directory / "classification.csv",
            [field.name for field in dataclasses.fields(Classified)],
            (line.to_dict().values() for line in result.classification),
        )
        _write_rows(
            directory / "classification_history.csv",
            ["time_s", *(field.name for field in dataclasses.fields(Standing))],
            (
                [round(time, 4), *line.to_dict().values()]
                for time, standings in result.history
                for line in standings
            ),
        )
        _write_positions(result, directory, positions)
    except OSError as error:
        raise ExportError(f"export impossible dans {directory} : {error}") from error
    return directory


def _write_json(path: Path, content: Mapping[str, Any]) -> None:
    text = json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def _write_rows(path: Path, header: Sequence[str], rows: Iterator[Any]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        for row in rows:
            writer.writerow(
                [
                    "" if value is None else round(value, 6) if isinstance(value, float) else value
                    for value in row
                ]
            )


def _write_positions(result: RaceResult, directory: Path, form: str) -> None:
    """One row for each car and each instant, in the order of time."""
    for other in POSITION_FORMATS:
        # Two versions of the positions in one directory would contradict each other.
        if other not in (form, "none"):
            (directory / f"positions.{other}").unlink(missing_ok=True)
    if form == "none":
        return
    path = directory / f"positions.{form}"
    cars = [result.positions(name) for name in result.names]
    sizes = [len(car["time_s"]) for car in cars]
    ranks = np.repeat(np.arange(len(cars)), sizes)
    order = np.lexsort((ranks, np.concatenate([car["time_s"] for car in cars])))
    columns = {
        channel.name: np.array(result.names)[ranks][order]
        if channel.name == "car"
        else np.concatenate([car[channel.name] for car in cars])[order]
        for channel in RACE_CHANNELS
    }
    if form == "npz":
        np.savez_compressed(path, **columns)  # type: ignore[arg-type]  # a column is no option
    elif form == "csv.gz":
        # Without a date nor a name in the header: the same race gives the same bytes.
        with (
            path.open("wb") as raw,
            gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as packed,
        ):
            for text in _blocks(columns):
                packed.write(text.encode())
    else:
        with path.open("w", encoding="utf-8", newline="") as file:
            _copy(columns, file)


def _copy(columns: Mapping[str, NDArray[Any]], file: TextIO) -> None:
    for text in _blocks(columns):
        file.write(text)


def _blocks(columns: Mapping[str, NDArray[Any]]) -> Iterator[str]:
    """Text of the positions, block by block."""
    yield ",".join(columns) + "\n"
    count = len(columns["time_s"])
    patterns = [f"{{:.{_DIGITS[name]}f}}" if name in _DIGITS else "{}" for name in columns]
    row = (",".join(patterns) + "\n").format
    for start in range(0, count, _BLOCK):
        # Adding zero removes the sign of the negative zeros left by the rounding.
        part = [
            (np.round(values[start : start + _BLOCK], _DIGITS[name]) + 0.0).tolist()
            if name in _DIGITS
            else values[start : start + _BLOCK].tolist()
            for name, values in columns.items()
        ]
        yield "".join(row(*values) for values in zip(*part, strict=True))


# Reading ------------------------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class RaceExport:
    """A race read from its directory."""

    directory: Path
    #: Content of ``race_result.json`` and list of the events.
    result: dict[str, Any]
    events: tuple[dict[str, Any], ...]

    def positions(self) -> dict[str, NDArray[Any]]:
        """Columns of the positions, whatever the format in which they were written."""
        return read_columns(self.directory, RACE_CHANNELS)

    def history(self) -> list[dict[str, str]]:
        """Provisional classification at regular times, as text."""
        path = self.directory / "classification_history.csv"
        try:
            with path.open(encoding="utf-8", newline="") as file:
                return list(csv.DictReader(file))
        except (OSError, UnicodeDecodeError) as error:
            raise ConfigurationError(f"{path} : lecture impossible ({error})") from error


def read_race(directory: str | Path) -> RaceExport:
    """Read an exported race. Another format, or a later one, is refused."""
    directory = Path(directory)
    result, events = read_config(directory / RESULT_FILE), read_config(directory / EVENTS_FILE)
    for name, content, expected in (
        (RESULT_FILE, result, "chrono-race"),
        (EVENTS_FILE, events, "chrono-race-events"),
    ):
        version = str(content.get("version", ""))
        if content.get("format") != expected:
            raise ConfigurationError(f"{directory / name} : ce n'est pas un export de course")
        if version.split(".")[0] != RACE_FORMAT_VERSION.split(".")[0]:
            raise ConfigurationError(f"{directory / name} : version inconnue : {version}")
    if events.get("race_id") != result.get("race_id"):
        raise ConfigurationError(f"{directory} : événements d'une autre course")
    return RaceExport(directory, result, tuple(events["events"]))
