"""What the analyses need from a lap, wherever it comes from.

A trace gives the time and the speed of a lap at any position along the centerline of the track. It
is built from a computed lap, from the telemetry of a driven lap or from an exported file.

**Exact times.** Between two samples the acceleration is taken as constant. A position reached
after a share ``f`` of the distance between them is then reached after a share ``θ`` of the time::

    v(f)² = v0² + f (v1² - v0²)        θ = f (v0 + v1) / (v0 + v(f))

This is exact for the laps of the engine, whose acceleration is constant on each segment. For the
driven laps, the acceleration changes little between two samples. Since ``θ`` goes from 0 to 1, the
times of the parts of a complete partition always add up to the lap time.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from chrono.core.config import read_config
from chrono.core.errors import ConfigurationError
from chrono.telemetry.result import LapResult
from chrono.telemetry.schema import DrivingState
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import TrackLayout
from chrono.vehicles.model import lap_parameters

#: Largest accepted relative difference between the lengths of the two tracks.
LENGTH_TOLERANCE = 1e-3
#: Channels that a trace may hold besides time, speed and position.
OPTIONAL_CHANNELS = (
    "acceleration_mps2",
    "path_curvature_1pm",
    "grip_usage",
    "effort",
    "power_limited",
    "traction_limited",
)
#: Share of the driving force of the engine from which the throttle counts as fully open, and share
#: of the grip from which the tyres count as the limit.
FULL_THROTTLE, FULL_GRIP = 0.99, 0.97


class Channels(Protocol):
    """Any telemetry: the one of a computed lap or the one of a driven lap."""

    def __getitem__(self, name: str) -> Any: ...


@dataclass(frozen=True, slots=True)
class LapContext:
    """Where a lap comes from. ``None`` stands for what is not known."""

    track_id: str | None = None
    vehicle_id: str | None = None
    #: Hash of the parameters of the car: two setups of the same car have different ones.
    vehicle_key: str | None = None
    #: ``None`` for the engine too: see ``kind``.
    driver_id: str | None = None
    #: ``engine``, ``driver``, or ``None`` if unknown.
    kind: str | None = None
    lap: int | None = None
    #: Identifier of the simulation or of the session.
    run_id: str | None = None
    physics_model_version: str | None = None
    driver_model_version: str | None = None
    environment: Mapping[str, Any] | None = None
    layout: TrackLayout | None = None
    #: Whether the lap stayed on the track.
    valid: bool | None = None

    def identity(self) -> dict[str, Any]:
        """What the exports say of the lap."""
        return {
            name: getattr(self, name)
            for name in (
                "kind",
                "track_id",
                "vehicle_id",
                "vehicle_key",
                "driver_id",
                "lap",
                "run_id",
                "physics_model_version",
                "driver_model_version",
                "valid",
            )
        }


@dataclass(frozen=True, eq=False)
class LapTrace:
    """One complete lap, as a function of the position along the centerline."""

    label: str
    #: Position along the centerline, from 0 to the length of the track.
    position_m: FloatArray
    time_s: FloatArray
    speed_mps: FloatArray
    #: ``None`` for the files older than the version 1.1.0, whose laps followed the centerline.
    lateral_offset_m: FloatArray | None
    #: Some of ``OPTIONAL_CHANNELS``. ``effort`` is the longitudinal force of the tyres divided by
    #: its largest value in the lap: 1 at the hardest acceleration, -1 at the hardest braking.
    channels: Mapping[str, FloatArray] = field(default_factory=dict)
    context: LapContext = field(default_factory=LapContext)

    @property
    def lap_time_s(self) -> float:
        return float(self.time_s[-1])

    @property
    def length_m(self) -> float:
        return float(self.position_m[-1])

    def _locate(self, position: FloatArray) -> tuple[Any, FloatArray, FloatArray]:
        """Interval of each position, share of its distance covered and speed there."""
        x = self.position_m
        index = np.clip(np.searchsorted(x, position, side="right") - 1, 0, len(x) - 2)
        width = x[index + 1] - x[index]
        share = np.where(width > 0, (position - x[index]) / np.where(width > 0, width, 1.0), 0.0)
        share = np.clip(share, 0.0, 1.0)
        before, after = self.speed_mps[index] ** 2, self.speed_mps[index + 1] ** 2
        return index, share, np.sqrt(before + share * (after - before))

    def time_at(self, position: FloatArray) -> FloatArray:
        """Time since the start line at each position."""
        index, share, speed = self._locate(np.asarray(position, dtype=np.float64))
        v0, v1 = self.speed_mps[index], self.speed_mps[index + 1]
        t0, t1 = self.time_s[index], self.time_s[index + 1]
        ratio = np.where(share > 0, share * (v0 + v1) / np.maximum(v0 + speed, 1e-12), 0.0)
        # Exactly the recorded time at the nodes, hence no rounding in the sums.
        return np.asarray(np.where(share >= 1.0, t1, t0 + ratio * (t1 - t0)))

    def speed_at(self, position: FloatArray) -> FloatArray:
        return np.asarray(self._locate(np.asarray(position, dtype=np.float64))[2])

    def channel(self, name: str) -> FloatArray:
        """Samples of an optional channel. Refuses a channel that the lap does not have."""
        if name == "lateral_offset_m" and self.lateral_offset_m is not None:
            return self.lateral_offset_m
        if name not in self.channels:
            raise ConfigurationError(f"{self.label} : grandeur absente de la télémétrie : {name}")
        return self.channels[name]

    def value_at(self, name: str, position: FloatArray) -> FloatArray:
        """Optional channel at each position, by linear interpolation."""
        return np.asarray(np.interp(position, self.position_m, self.channel(name)))

    def duration(self, intervals: tuple[tuple[float, float], ...]) -> float:
        """Time spent in one or several parts of the lap."""
        times = self.time_at(np.array(intervals, dtype=np.float64))
        return float((times[:, 1] - times[:, 0]).sum())

    def scaled(self, length_m: float) -> LapTrace:
        """Same lap on a centerline of a slightly different length."""
        if self.length_m == length_m:
            return self
        return replace(self, position_m=self.position_m * (length_m / self.length_m))


def lap_trace(lap: LapResult | Channels | str | Path, label: str | None = None) -> LapTrace:
    """Trace of a computed lap, of the telemetry of a driven lap, or of an exported file."""
    if isinstance(lap, str | Path):
        trace = read_trace(lap)
        return trace if label is None else replace(trace, label=label)
    if isinstance(lap, LapResult):
        name = f"{lap.vehicle.id}, {lap.track.id}"
        return build_trace(label or name, lap.telemetry, engine_context(lap))
    # The telemetry of a driven lap knows where it comes from, unless it was built by hand.
    context = getattr(lap, "context", None) or LapContext()
    return build_trace(label or "tour", lap, context)


def engine_context(lap: LapResult) -> LapContext:
    layout = lap.layout
    return LapContext(
        track_id=layout.track_id if layout else lap.track.id,
        vehicle_id=lap.vehicle.id,
        vehicle_key=vehicle_key(lap.vehicle.to_dict()),
        kind="engine",
        run_id=lap.simulation_id,
        physics_model_version=lap.physics_model_version,
        environment=lap.environment.to_dict(),
        layout=layout,
        valid=True,
    )


def vehicle_key(parameters: Mapping[str, Any]) -> str:
    """Identify a car by the parameters that may change its laps."""
    text = json.dumps(lap_parameters(parameters), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def build_trace(
    label: str, data: Channels | Mapping[str, FloatArray], context: LapContext | None = None
) -> LapTrace:
    """Check that the samples describe a complete lap and gather them."""
    position, time, speed = (data[name] for name in ("track_distance_m", "time_s", "speed_mps"))
    if not all(np.isfinite(values).all() for values in (position, time, speed)):
        raise ConfigurationError(f"{label} : valeurs finies attendues")
    length = float(position[-1])
    if not length > 0 or not (np.diff(time) > 0).all():
        raise ConfigurationError(f"{label} : ce n'est pas un tour complet")
    # The first positions may be the end of the previous lap, up to rounding.
    before = int(position.argmin()) if position[0] > 0.5 * length else 0
    position = np.concatenate([position[:before] - length, position[before:]])
    # A car that slides across the track may go back a little along its axis.
    position = np.maximum.accumulate(position)
    if max(position[0], length - position[-1]) > LENGTH_TOLERANCE * length:
        raise ConfigurationError(f"{label} : ce n'est pas un tour complet")
    # The first and last samples are taken on the line: no time is lost before or after them.
    position[0], position[-1] = 0.0, length
    offset = _optional(data, "lateral_offset_m")
    return LapTrace(
        label, position, time, speed, offset, _channels(data, speed), context or LapContext()
    )


def _channels(data: Channels | Mapping[str, FloatArray], speed: FloatArray) -> dict[str, Any]:
    """The optional channels that the telemetry allows to compute."""
    lateral = _optional(data, "lateral_acceleration_mps2")
    force = _optional(data, "longitudinal_force_n")
    throttle, brake = _optional(data, "throttle"), _optional(data, "brake")
    effort = None
    if force is not None:
        effort = _share(np.maximum(force, 0.0)) - _share(np.maximum(-force, 0.0))
    elif throttle is not None and brake is not None:
        effort = _share(throttle) - _share(brake)
    power, traction = _limits(data, effort)
    found = {
        "acceleration_mps2": _optional(data, "longitudinal_acceleration_mps2"),
        "path_curvature_1pm": None if lateral is None else lateral / np.maximum(speed, 0.1) ** 2,
        "grip_usage": _optional(data, "grip_usage"),
        "effort": effort,
        "power_limited": power,
        "traction_limited": traction,
    }
    return {name: values for name, values in found.items() if values is not None}


def _limits(
    data: Channels | Mapping[str, FloatArray], effort: FloatArray | None
) -> tuple[FloatArray | None, FloatArray | None]:
    """Where the car can only accelerate less than its driver may want: 1 there, 0 elsewhere.

    The engine says it directly. For a driven lap, the engine is the limit when the throttle is
    fully open, and the tyres are when the whole grip is used while accelerating.
    """
    try:
        state = np.asarray(data["state"])
    except KeyError:
        throttle, grip = _optional(data, "throttle"), _optional(data, "grip_usage")
        if throttle is None or grip is None or effort is None:
            return None, None
        full = throttle >= FULL_THROTTLE
        sliding = ~full & (grip >= FULL_GRIP) & (effort > 0.0)
        return full.astype(np.float64), sliding.astype(np.float64)
    power = np.isin(state, (DrivingState.POWER_LIMITED, DrivingState.REV_LIMITED))
    return power.astype(np.float64), (state == DrivingState.TRACTION_LIMITED).astype(np.float64)


def _optional(data: Channels | Mapping[str, FloatArray], name: str) -> FloatArray | None:
    try:
        values = np.asarray(data[name], dtype=np.float64)
    except KeyError:
        return None
    return values if np.isfinite(values).all() else None


def _share(values: FloatArray) -> FloatArray:
    largest = float(values.max())
    return values / largest if largest > 0 else values


# Files ----------------------------------------------------------------------------------------


def read_trace(path: str | Path) -> LapTrace:
    """Read an exported lap: ``telemetry.csv`` of any version, or a lap of a session.

    The summary written beside it, if it is there, tells which car, track and models it comes from.
    """
    path = Path(path)
    if path.is_dir():
        path = path / "telemetry.csv"
    try:
        with path.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise ConfigurationError(f"{path} : lecture impossible ({error})") from error
    if len(rows) < 2:
        raise ConfigurationError(f"{path} : au moins deux lignes de télémétrie attendues")
    names = ["time_s", "speed_mps"]
    # Before the version 1.1.0, every lap followed the centerline.
    recent = "track_distance_m" in rows[0]
    names += ["track_distance_m", "lateral_offset_m"] if recent else ["distance_m"]
    missing = [name for name in names if name not in rows[0]]
    if missing:
        raise ConfigurationError(f"{path} : colonne absente : {', '.join(missing)}")
    extra = (
        "longitudinal_acceleration_mps2",
        "lateral_acceleration_mps2",
        "longitudinal_force_n",
        "throttle",
        "brake",
        "grip_usage",
    )
    names += [name for name in extra if name in rows[0]]
    try:
        data: dict[str, Any] = {
            name: np.array([float(row[name]) for row in rows]) for name in names
        }
    except (TypeError, ValueError) as error:
        raise ConfigurationError(f"{path} : valeur numérique illisible ({error})") from error
    if "state" in rows[0]:
        data["state"] = np.array([row["state"] for row in rows])
    if not recent:
        data["track_distance_m"] = data["distance_m"]
    label = path.parent.name if path.name == "telemetry.csv" else f"{path.parent.name}/{path.stem}"
    return build_trace(label, data, read_context(path))


def read_context(path: Path) -> LapContext:
    """Context of an exported lap, from the JSON file of its directory. Empty without such file."""
    session = path.parent / "session.json"
    summary = path.parent / "summary.json"
    if path.name == "telemetry.csv" and summary.is_file():
        data = read_config(summary)
        check_version(summary, data.get("schema_version"))
        return LapContext(
            track_id=_get(data, "track", "id"),
            vehicle_id=_get(data, "vehicle", "id"),
            vehicle_key=vehicle_key(data["vehicle"]) if "vehicle" in data else None,
            kind="engine",
            run_id=data.get("simulation_id"),
            physics_model_version=data.get("physics_model_version"),
            environment=data.get("environment"),
            layout=read_layout(data),
            valid=True,
        )
    if path.stem.startswith("lap_") and session.is_file():
        data = read_config(session)
        check_version(session, data.get("version"))
        number = int(path.stem[4:]) if path.stem[4:].isdigit() else None
        return LapContext(
            track_id=_get(data, "track", "id"),
            vehicle_id=_get(data, "vehicle", "id"),
            vehicle_key=vehicle_key(data["vehicle"]) if "vehicle" in data else None,
            driver_id=_get(data, "driver", "id"),
            kind="driver",
            lap=number,
            run_id=data.get("session_id"),
            physics_model_version=data.get("physics_model_version"),
            driver_model_version=data.get("driver_model_version"),
            environment=data.get("environment"),
            layout=read_layout(data),
            valid=_validity(path.parent / "laps.csv", number),
        )
    return LapContext()


def read_layout(data: Mapping[str, Any]) -> TrackLayout | None:
    """Sectors and corners written in an export. Those of the version 0.2 do not have them."""
    layout = data.get("layout")
    return TrackLayout.from_dict(layout) if layout else None


def check_version(path: Path, version: object) -> None:
    """Refuse the exports of an unknown major version instead of misreading them."""
    if str(version).split(".")[0] != "1":
        raise ConfigurationError(f"{path} : version de format inconnue : {version}")


def _validity(path: Path, number: int | None) -> bool | None:
    try:
        with path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("lap") == str(number):
                    return row.get("valid") == "1"
    except (OSError, UnicodeDecodeError, csv.Error, json.JSONDecodeError):
        return None
    return None


def _get(data: Mapping[str, Any], section: str, name: str) -> Any:
    value = data.get(section)
    return value.get(name) if isinstance(value, Mapping) else None
