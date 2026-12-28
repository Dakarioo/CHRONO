"""Race files, in YAML or JSON: track, laps, settings and entries.

``track``, ``car`` and ``driver`` accept the identifier of a bundled resource, a file (relative to
the race file) or the whole definition. The configuration kept with every result uses the last form:
it is enough to run the race again, whatever becomes of the files.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, TypeVar

from chrono.core.config import (
    ResourceKind,
    as_mapping,
    check_keys,
    list_bundled,
    read_config,
    resolve_resource,
)
from chrono.core.errors import ConfigurationError
from chrono.drivers.loader import load_driver
from chrono.drivers.model import Driver
from chrono.physics.environment import Environment
from chrono.racing.export import RESULT_FILE, read_race
from chrono.racing.race import RaceSimulation
from chrono.racing.settings import RaceSettings
from chrono.simulation.settings import SimulationSettings
from chrono.tracks.loader import load_track, track_from_dict
from chrono.vehicles.loader import load_vehicle
from chrono.vehicles.model import Vehicle

_Resource = TypeVar("_Resource")
_Part = TypeVar("_Part", Environment, SimulationSettings)


def list_races() -> list[str]:
    """Identifiers of the races delivered with CHRONO."""
    return list_bundled("races")


def load_race(reference: str | Path, *, telemetry: bool = False) -> RaceSimulation:
    """Load a race from a bundled identifier, a file, or the directory of an exported race."""
    if Path(reference, RESULT_FILE).is_file():
        return race_from_dict(read_race(reference).result["config"], telemetry=telemetry)
    path = resolve_resource(reference, "races")
    data = read_config(path)
    try:
        return race_from_dict(data, path.parent, telemetry=telemetry)
    except ConfigurationError as error:
        raise type(error)(f"{path.name} : {error}") from error


def race_from_dict(
    data: Mapping[str, Any], directory: Path | None = None, *, telemetry: bool = False
) -> RaceSimulation:
    """Build a race. The files that it names are looked for from ``directory``."""
    check_keys(
        data,
        "course",
        required=("track", "laps", "entries"),
        optional=("name", "description", "seed", "environment", "simulation", "settings"),
    )
    race = RaceSimulation(
        _resource(data["track"], "tracks", load_track, track_from_dict, directory),
        data["laps"],
        data.get("seed", 0),
        settings=RaceSettings.from_dict(as_mapping(data.get("settings", {}), "settings")),
        environment=_part(Environment, data, "environment"),
        simulation=_part(SimulationSettings, data, "simulation"),
        telemetry=telemetry,
        name=str(data.get("name", "")),
    )
    entries = data["entries"]
    if not isinstance(entries, list) or not entries:
        raise ConfigurationError("entries : liste non vide attendue")
    vehicles: dict[str, Vehicle] = {}
    drivers: dict[str, Driver] = {}
    for rank, item in enumerate(entries, start=1):
        where = f"entries[{rank}]"
        entry = as_mapping(item, where)
        check_keys(
            entry,
            where,
            required=("number", "car", "driver"),
            optional=("grid", "starts", "retires_after"),
        )
        car = _once(vehicles, entry["car"], "vehicles", load_vehicle, Vehicle.from_dict, directory)
        driver = _once(
            drivers, entry["driver"], "drivers", load_driver, Driver.from_dict, directory
        )
        starts = entry.get("starts", True)
        if not isinstance(starts, bool):
            raise ConfigurationError(f"{where}.starts : vrai ou faux attendu")
        race.add_entry(
            car,
            driver,
            entry["number"],
            grid=entry.get("grid"),
            starts=starts,
            retires_after=entry.get("retires_after"),
        )
    return race


def _part(kind: type[_Part], data: Mapping[str, Any], name: str) -> _Part:
    values = as_mapping(data.get(name, {}), name)
    check_keys(values, name, required=(), optional=[f.name for f in dataclasses.fields(kind)])
    return kind(**values)


def _once(
    known: dict[str, _Resource],
    value: Any,
    kind: ResourceKind,
    load: Callable[[str | Path], _Resource],
    build: Callable[[Mapping[str, Any]], _Resource],
    directory: Path | None,
) -> _Resource:
    """Load each resource named in a race only once."""
    if not isinstance(value, str):
        return _resource(value, kind, load, build, directory)
    if value not in known:
        known[value] = _resource(value, kind, load, build, directory)
    return known[value]


def _resource(
    value: Any,
    kind: ResourceKind,
    load: Callable[[str | Path], _Resource],
    build: Callable[[Mapping[str, Any]], _Resource],
    directory: Path | None,
) -> _Resource:
    if isinstance(value, Mapping):
        return build(value)
    if not isinstance(value, str):
        raise ConfigurationError(f"identifiant, fichier ou définition attendu, reçu {value!r}")
    if directory is None or value in list_bundled(kind):
        return load(value)
    return load(directory / value)
