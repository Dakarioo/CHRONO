"""Reading of the packages, to check them. The viewer has its own reader."""

from __future__ import annotations

import hashlib
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from chrono._version import REPLAY_FORMAT_VERSION
from chrono.core.errors import ConfigurationError
from chrono.replay.codec import Column, decode
from chrono.replay.package import FORMAT, MANIFEST_FILE, files_of
from chrono.tracks.geometry import FloatArray


@dataclass(frozen=True, eq=False)
class ReplayPackage:
    """A package whose files have all been read and compared with their SHA-256."""

    path: Path
    manifest: dict[str, Any]
    #: Content of the JSON files, by name: ``track``, ``race``, ``result``, ``events``, ``laps``.
    documents: dict[str, Any]
    _tables: dict[str, bytes]

    @property
    def starters(self) -> list[str]:
        """Cars of the tables, in the order of their groups."""
        return [car["id"] for car in self.manifest["cars"] if car["starts"]]

    def history(self) -> dict[str, dict[str, FloatArray]]:
        """Provisional classification of each car, column by column."""
        entry, names = self.manifest["history"], self.starters
        sizes = [entry["rows_per_car"]] * len(names)
        return self._by_car(decode(_columns(entry), self._tables[entry["path"]], sizes), sizes)

    def slices(self) -> list[dict[str, dict[str, FloatArray]]]:
        """Positions of each car in each slice of time."""
        entry = self.manifest["positions"]
        columns = _columns(entry)
        return [
            self._by_car(decode(columns, self._tables[chunk["path"]], chunk["rows"]), chunk["rows"])
            for chunk in entry["chunks"]
        ]

    def positions(self) -> dict[str, dict[str, FloatArray]]:
        """Positions of each car over the race, without the rows that two slices share."""
        slices = self.slices()
        cars: dict[str, dict[str, FloatArray]] = {}
        for name in self.starters:
            parts = [part[name] for part in slices]
            times = np.concatenate([part["time_s"] for part in parts])
            _, kept = np.unique(times, return_index=True)
            cars[name] = {
                key: np.concatenate([part[key] for part in parts])[kept] for key in parts[0]
            }
        return cars

    def _by_car(
        self, columns: dict[str, FloatArray], sizes: list[int]
    ) -> dict[str, dict[str, FloatArray]]:
        ends = np.cumsum(sizes)
        return {
            name: {key: values[end - size : end] for key, values in columns.items()}
            for name, size, end in zip(self.starters, sizes, ends, strict=True)
        }


def _columns(entry: dict[str, Any]) -> list[Column]:
    return [Column(**column) for column in entry["columns"]]


def read_replay(path: str | Path) -> ReplayPackage:
    """Read a package, directory or archive. A missing or altered file is refused."""
    path = Path(path)
    files = _Files(path)
    manifest = _document(files.read(MANIFEST_FILE), path, MANIFEST_FILE)
    version = str(manifest.get("version", ""))
    if manifest.get("format") != FORMAT:
        raise ConfigurationError(f"{path} : ce n'est pas un paquet de relecture")
    if version.split(".")[0] != REPLAY_FORMAT_VERSION.split(".")[0]:
        raise ConfigurationError(f"{path} : version de paquet inconnue : {version}")
    files_of(manifest)
    contents = {}
    chunks = manifest["positions"]["chunks"]
    for entry in (*manifest["files"].values(), manifest["history"], *chunks):
        content = files.read(entry["path"])
        if hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ConfigurationError(f"{path} : {entry['path']} est abîmé ou modifié")
        contents[entry["path"]] = content
    documents = {
        name: _document(contents.pop(entry["path"]), path, entry["path"])
        for name, entry in manifest["files"].items()
    }
    return ReplayPackage(path, manifest, documents, contents)


class _Files:
    """Files of a directory or of an archive."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self, name: str) -> bytes:
        try:
            if self._path.is_dir():
                return (self._path / name).read_bytes()
            with zipfile.ZipFile(self._path) as archive:
                return archive.read(name)
        except (OSError, KeyError, zipfile.BadZipFile) as error:
            raise ConfigurationError(f"{self._path} : {name} illisible ({error})") from error


def _document(content: bytes, path: Path, name: str) -> Any:
    try:
        return json.loads(content)
    except ValueError as error:
        raise ConfigurationError(f"{path} : {name} : syntaxe invalide ({error})") from error
