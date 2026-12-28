"""Reading of the exports of the simulations of several cars, those of the version 1.0 included."""

from __future__ import annotations

import csv
import gzip
import zlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

import numpy as np
from numpy.typing import NDArray

from chrono._version import MULTICAR_FORMAT_VERSION
from chrono.core.config import read_config
from chrono.core.errors import ConfigurationError
from chrono.multicar.result import MULTICAR_CHANNELS
from chrono.telemetry.schema import Channel

_WHOLE = ("lap", "position")
_TEXT = ("car", "state")


@dataclass(frozen=True, eq=False)
class MultiCarExport:
    """A simulation read from its directory."""

    directory: Path
    #: Content of ``multicar.json``.
    summary: dict[str, Any]

    def positions(self) -> dict[str, NDArray[Any]]:
        """Columns of the positions. The version 1.0 has no ``heading_rad``: it is left out."""
        return read_columns(self.directory, MULTICAR_CHANNELS)


def read_multicar(directory: str | Path) -> MultiCarExport:
    """Read an exported simulation. Another format, or a later one, is refused."""
    path = Path(directory) / "multicar.json"
    summary = read_config(path)
    version = str(summary.get("version", ""))
    if summary.get("format") != "chrono-multicar":
        raise ConfigurationError(f"{path} : ce n'est pas un export à plusieurs voitures")
    if version.split(".")[0] != MULTICAR_FORMAT_VERSION.split(".")[0]:
        raise ConfigurationError(f"{path} : version inconnue : {version}")
    return MultiCarExport(Path(directory), summary)


def read_columns(directory: Path, channels: Sequence[Channel]) -> dict[str, NDArray[Any]]:
    """Positions of a directory, from the text, the compressed text or the binary file."""
    names = [channel.name for channel in channels]
    path = directory / "positions.csv"
    try:
        if path.is_file():
            with path.open(encoding="utf-8", newline="") as file:
                return _parse(file, names, path)
        path = directory / "positions.csv.gz"
        if path.is_file():
            with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
                return _parse(file, names, path)
        path = directory / "positions.npz"
        if path.is_file():
            with path.open("rb") as raw, np.load(raw, allow_pickle=False) as data:
                return {name: data[name] for name in names if name in data}
    except (OSError, ValueError, EOFError, zlib.error, BadZipFile) as error:
        raise ConfigurationError(f"{path} : lecture impossible ({error})") from error
    raise ConfigurationError(f"{directory} : aucun fichier de positions")


def _parse(file: Iterable[str], names: Sequence[str], path: Path) -> dict[str, NDArray[Any]]:
    rows = csv.reader(file)
    header = next(rows, [])
    if "time_s" not in header or "car" not in header:
        raise ConfigurationError(f"{path} : colonnes « time_s » et « car » attendues")
    columns = list(zip(*rows, strict=True)) or [() for _ in header]
    result = {}
    for name, values in zip(header, columns, strict=True):
        if name not in names:
            continue
        kind: Any = np.str_ if name in _TEXT else np.intp if name in _WHOLE else np.float64
        result[name] = np.array(values, dtype=kind)
    return result
