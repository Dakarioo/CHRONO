"""Comparison of two laps of the same track, position by position.

Laps on different lines do not cover the same distance. They are therefore compared at the same
position along the centerline of the track.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from chrono._version import __version__
from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError, ExportError
from chrono.telemetry.result import LapResult
from chrono.tracks.geometry import FloatArray

COMPARISON_FORMAT_VERSION = "1.0.0"
#: Largest accepted relative difference between the lengths of the two tracks.
_LENGTH_TOLERANCE = 1e-3


class Channels(Protocol):
    """Any telemetry: the one of a computed lap or the one of a driven lap."""

    def __getitem__(self, name: str) -> Any: ...


@dataclass(frozen=True, eq=False)
class LapTrace:
    """What the comparison needs from a lap."""

    label: str
    #: Position along the centerline, from 0 to the length of the track.
    position_m: FloatArray
    time_s: FloatArray
    speed_mps: FloatArray
    #: ``None`` for the files older than the version 1.1.0, whose laps followed the centerline.
    lateral_offset_m: FloatArray | None

    @property
    def lap_time_s(self) -> float:
        return float(self.time_s[-1])


@dataclass(frozen=True, slots=True)
class SectorDelta:
    """Time of both laps in one part of the track."""

    end_m: float
    reference_s: float
    other_s: float

    @property
    def delta_s(self) -> float:
        return self.other_s - self.reference_s


@dataclass(frozen=True, eq=False)
class LapComparison:
    """Differences between two laps, always ``other`` minus ``reference``."""

    reference: LapTrace
    other: LapTrace
    position_m: FloatArray
    reference_time_s: FloatArray
    other_time_s: FloatArray
    reference_speed_mps: FloatArray
    other_speed_mps: FloatArray
    #: Holds ``nan`` if one of the two laps does not give it.
    lateral_offset_difference_m: FloatArray
    sectors: tuple[SectorDelta, ...]

    @property
    def delta_s(self) -> FloatArray:
        """Time lost by the other lap since the start line."""
        return self.other_time_s - self.reference_time_s

    @property
    def lap_time_difference_s(self) -> float:
        return self.other.lap_time_s - self.reference.lap_time_s

    def summary(self) -> dict[str, Any]:
        """Content of ``comparison.json``."""
        speed = self.other_speed_mps - self.reference_speed_mps
        delta = self.delta_s
        return {
            "format": "chrono-comparison",
            "version": COMPARISON_FORMAT_VERSION,
            "chrono_version": __version__,
            "reference": {"label": self.reference.label, "lap_time_s": self.reference.lap_time_s},
            "other": {"label": self.other.label, "lap_time_s": self.other.lap_time_s},
            "lap_time_difference_s": self.lap_time_difference_s,
            "largest_lead_s": float(-delta.min()),
            "largest_delay_s": float(delta.max()),
            "largest_speed_gain_mps": float(speed.max()),
            "largest_speed_gain_position_m": float(self.position_m[speed.argmax()]),
            "largest_speed_loss_mps": float(-speed.min()),
            "largest_speed_loss_position_m": float(self.position_m[speed.argmin()]),
            "sectors": [
                {
                    "end_m": sector.end_m,
                    "reference_s": sector.reference_s,
                    "other_s": sector.other_s,
                    "delta_s": sector.delta_s,
                }
                for sector in self.sectors
            ],
        }

    def export(self, directory: str | Path) -> Path:
        """Write ``comparison.json`` and ``comparison.csv``."""
        directory = Path(directory)
        columns = {
            "track_distance_m": self.position_m,
            "reference_time_s": self.reference_time_s,
            "other_time_s": self.other_time_s,
            "delta_s": self.delta_s,
            "reference_speed_mps": self.reference_speed_mps,
            "other_speed_mps": self.other_speed_mps,
            "lateral_offset_difference_m": self.lateral_offset_difference_m,
        }
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            (directory / "comparison.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            with (directory / "comparison.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(columns)
                for row in np.column_stack(list(columns.values())).tolist():
                    writer.writerow("" if value != value else f"{value:.10g}" for value in row)
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def read_trace(path: str | Path) -> LapTrace:
    """Read an exported lap: ``telemetry.csv`` of any version, or a lap of a session."""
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
    try:
        data = {name: np.array([float(row[name]) for row in rows]) for name in names}
    except (TypeError, ValueError) as error:
        raise ConfigurationError(f"{path} : valeur numérique illisible ({error})") from error
    if not recent:
        data["track_distance_m"] = data["distance_m"]
    label = path.parent.name if path.name == "telemetry.csv" else f"{path.parent.name}/{path.stem}"
    return _trace(label, data, data.get("lateral_offset_m"))


def lap_trace(lap: LapResult | Channels | str | Path, label: str | None = None) -> LapTrace:
    """Trace of a computed lap, of the telemetry of a driven lap, or of an exported file."""
    if isinstance(lap, str | Path):
        trace = read_trace(lap)
        return trace if label is None else LapTrace(label, *_values(trace))
    if isinstance(lap, LapResult):
        name = f"{lap.vehicle.id}, {lap.track.id}"
        return _trace(label or name, lap.telemetry, lap.telemetry["lateral_offset_m"])
    return _trace(label or "tour", lap, lap["lateral_offset_m"])


def compare_laps(
    reference: LapTrace | LapResult | Channels | str | Path,
    other: LapTrace | LapResult | Channels | str | Path,
    *,
    step_m: float = 1.0,
    sectors: int = 3,
) -> LapComparison:
    """Compare two laps of the same track. ``sectors`` parts of equal length are detailed."""
    first, second = (
        lap if isinstance(lap, LapTrace) else lap_trace(lap) for lap in (reference, other)
    )
    length = float(first.position_m[-1])
    if abs(float(second.position_m[-1]) - length) > _LENGTH_TOLERANCE * length:
        raise ConfigurationError(
            f"tours de circuits différents : {length:.1f} m et {second.position_m[-1]:.1f} m"
        )
    check_number("step_m", step_m, gt=0, le=0.1 * length)
    check_number("sectors", sectors, ge=1, le=100)
    share = np.linspace(0.0, 1.0, max(2, round(length / step_m) + 1))

    def sample(trace: LapTrace, values: FloatArray, at: FloatArray = share) -> FloatArray:
        return np.asarray(np.interp(at * trace.position_m[-1], trace.position_m, values))

    offsets = [
        np.full(len(share), np.nan)
        if trace.lateral_offset_m is None
        else sample(trace, trace.lateral_offset_m)
        for trace in (first, second)
    ]
    ends = np.linspace(0.0, 1.0, sectors + 1)
    split = [np.diff(sample(trace, trace.time_s, ends)).tolist() for trace in (first, second)]
    return LapComparison(
        reference=first,
        other=second,
        position_m=share * length,
        reference_time_s=sample(first, first.time_s),
        other_time_s=sample(second, second.time_s),
        reference_speed_mps=sample(first, first.speed_mps),
        other_speed_mps=sample(second, second.speed_mps),
        lateral_offset_difference_m=offsets[1] - offsets[0],
        sectors=tuple(
            SectorDelta(float(end) * length, a, b)
            for end, a, b in zip(ends[1:], *split, strict=True)
        ),
    )


def _values(trace: LapTrace) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray | None]:
    return trace.position_m, trace.time_s, trace.speed_mps, trace.lateral_offset_m


def _trace(
    label: str, data: Channels | Mapping[str, FloatArray], offset: FloatArray | None
) -> LapTrace:
    position, time, speed = (data[name] for name in ("track_distance_m", "time_s", "speed_mps"))
    if not all(np.isfinite(values).all() for values in (position, time, speed)):
        raise ConfigurationError(f"{label} : valeurs finies attendues")
    length = float(position[-1])
    if not length > 0 or not (np.diff(time) > 0).all():
        raise ConfigurationError(f"{label} : ce n'est pas un tour complet")
    # The first position may be the end of the previous lap, up to rounding.
    position = np.unwrap(position, period=length)
    position = position - length * round(float(position[0]) / length)
    # A car that slides across the track may go back a little along its axis.
    position = np.maximum.accumulate(position)
    if position[-1] < (1.0 - _LENGTH_TOLERANCE) * length:
        raise ConfigurationError(f"{label} : ce n'est pas un tour complet")
    return LapTrace(label, position, time, speed, offset)
