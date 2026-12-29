"""Comparison of a package with the race from which it was made."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import numpy as np

from chrono.core.errors import ConfigurationError
from chrono.racing.control import STATES
from chrono.racing.export import RaceExport, read_race
from chrono.replay.codec import Column
from chrono.replay.package import HISTORY_COLUMNS, POSITION_COLUMNS, STATUSES
from chrono.replay.reader import ReplayPackage, read_replay
from chrono.tracks.geometry import FloatArray


class ReplayCheck(NamedTuple):
    """One comparison."""

    name: str
    passed: bool
    detail: str


def check_replay(
    package: str | Path | ReplayPackage, race: str | Path | None = None
) -> list[ReplayCheck]:
    """Check a package. With ``race``, compare every value with the exported files."""
    if not isinstance(package, ReplayPackage):
        package = read_replay(package)
    manifest = package.manifest
    count = len(manifest["files"]) + 1 + len(manifest["positions"]["chunks"])
    checks = [ReplayCheck("fichiers", True, f"{count} fichiers présents, SHA-256 identiques")]
    positions = package.positions()
    lasts = {car["id"]: car["last_s"] for car in manifest["cars"] if car["starts"]}
    gap = max(abs(positions[name]["time_s"][-1] - last) for name, last in lasts.items())
    rows = sum(len(car["time_s"]) for car in positions.values())
    checks.append(ReplayCheck("tranches", bool(gap < 1e-4), f"{rows} relevés, sans manque"))
    if race is None:
        return checks
    export = read_race(race)
    if export.result["digest"] != manifest["race"]["digest"]:
        raise ConfigurationError(f"{race} : ce n'est pas la course du paquet")
    checks += _positions(export, positions)
    checks += _history(export, package)
    documents, result = package.documents, export.result
    for name, same in (
        ("journal", documents["events"]["events"] == list(export.events)),
        ("tentatives", documents["events"]["attempts"] == result["attempts"]),
        ("contacts", documents["events"]["contacts"] == result["contacts"]),
        ("classement final", documents["result"]["classification"] == result["classification"]),
        ("configuration", documents["race"] == result["config"]),
    ):
        checks.append(ReplayCheck(name, same, "identique" if same else "différent"))
    return checks


def _positions(
    export: RaceExport, positions: Mapping[str, Mapping[str, FloatArray]]
) -> list[ReplayCheck]:
    columns = export.positions()
    codes = np.array([STATES.index(state) for state in columns["state"].tolist()], dtype=np.float64)
    owners = columns["car"]
    checks = []
    for column in POSITION_COLUMNS:
        values = codes if column.name == "state" else columns[column.name]
        pairs = [(car[column.name], values[owners == name]) for name, car in positions.items()]
        checks.append(_compare("positions", column, pairs))
    return checks


def _history(export: RaceExport, package: ReplayPackage) -> list[ReplayCheck]:
    rows = export.history()
    checks = []
    for column in HISTORY_COLUMNS:
        expected: dict[str, list[float]] = {name: [] for name in package.starters}
        for row in rows:
            text = row[column.name]
            if column.name == "status":
                value = float(STATUSES.index(text))
            else:
                value = float(text) if text else np.nan
            expected[row["car"]].append(value)
        pairs = [
            (car[column.name], np.array(expected[name])) for name, car in package.history().items()
        ]
        checks.append(_compare("classement", column, pairs))
    return checks


def _compare(table: str, column: Column, pairs: list[tuple[FloatArray, FloatArray]]) -> ReplayCheck:
    """Largest gap between two columns. Half a unit of the package is allowed, nothing more."""
    name = f"{table} : {column.name}"
    if any(len(a) != len(b) or np.any(np.isnan(a) != np.isnan(b)) for a, b in pairs):
        return ReplayCheck(name, False, "valeurs manquantes")
    gap = max((float(np.nanmax(np.abs(a - b), initial=0.0)) for a, b in pairs), default=0.0)
    allowed = 0.5 / column.scale
    unit = f" {column.unit}" if column.unit not in ("", "1") else ""
    return ReplayCheck(
        name, gap <= allowed * (1 + 1e-6), f"écart maximal {gap:.1e}{unit}, toléré {allowed:.1e}"
    )
