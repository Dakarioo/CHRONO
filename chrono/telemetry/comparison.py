"""Comparison of two laps of the same track, position by position.

Laps on different lines do not cover the same distance, and two cars are never at the same place at
the same time. Laps are therefore compared at the same position along the centerline of the track.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from chrono._version import __version__
from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError, ExportError
from chrono.telemetry.result import LapResult
from chrono.telemetry.trace import LENGTH_TOLERANCE, Channels, LapTrace, lap_trace
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import DEFAULT_SECTORS, TrackLayout, Zone

COMPARISON_FORMAT_VERSION = "1.1.0"


@dataclass(frozen=True, slots=True)
class SectorDelta:
    """Time of both laps in one part of the track."""

    end_m: float
    reference_s: float
    other_s: float

    @property
    def delta_s(self) -> float:
        return self.other_s - self.reference_s


@dataclass(frozen=True, slots=True)
class ZoneDelta:
    """Time of both laps in one corner or straight."""

    zone: Zone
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
    #: Corners and straights, a complete partition of the lap. Empty if the corners are not known.
    zones: tuple[ZoneDelta, ...] = ()
    layout: TrackLayout | None = None
    #: What makes the two laps not fully comparable.
    warnings: tuple[str, ...] = field(default=())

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
            "reference": {"label": self.reference.label, "lap_time_s": self.reference.lap_time_s}
            | self.reference.context.identity(),
            "other": {"label": self.other.label, "lap_time_s": self.other.lap_time_s}
            | self.other.context.identity(),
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
            "zones": [
                {
                    "name": item.zone.name,
                    "kind": item.zone.kind,
                    "corner": item.zone.corner,
                    "reference_s": item.reference_s,
                    "other_s": item.other_s,
                    "delta_s": item.delta_s,
                }
                for item in self.zones
            ],
            "warnings": list(self.warnings),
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


def check_comparable(reference: LapTrace, other: LapTrace) -> tuple[str, ...]:
    """Refuse two laps that cannot be compared, and say what makes the others doubtful.

    Two cars, two drivers or two lines are what comparisons are for. Two tracks are an error. Two
    physical models or two environments give a difference that is not due to the driving.
    """
    a, b = reference.context, other.context
    names = f"{reference.label} et {other.label}"
    different = abs(other.length_m - reference.length_m) > LENGTH_TOLERANCE * reference.length_m
    if different or (a.track_id and b.track_id and a.track_id != b.track_id):
        raise ConfigurationError(
            f"tours de circuits différents : {a.track_id or names} ({reference.length_m:.1f} m) et "
            f"{b.track_id or names} ({other.length_m:.1f} m)"
        )
    warnings = []
    if a.kind is None or b.kind is None:
        unknown = " et ".join(t.label for t in (reference, other) if t.context.kind is None)
        warnings.append(f"origine inconnue pour {unknown} : modèles et voitures non vérifiés")
    for name, text in (
        ("physics_model_version", "modèles physiques"),
        ("driver_model_version", "modèles de pilote"),
        ("environment", "conditions"),
    ):
        first, second = getattr(a, name), getattr(b, name)
        if first is not None and second is not None and first != second:
            details = "" if name == "environment" else f" ({first} et {second})"
            warnings.append(f"{text} différents{details} entre {names}")
    warnings += [
        f"{trace.label} : tour non valide, son temps n'a pas de portée"
        for trace in (reference, other)
        if trace.context.valid is False
    ]
    return tuple(warnings)


def compare_laps(
    reference: LapTrace | LapResult | Channels | str | Path,
    other: LapTrace | LapResult | Channels | str | Path,
    *,
    step_m: float = 1.0,
    sectors: int | None = None,
    layout: TrackLayout | None = None,
) -> LapComparison:
    """Compare two laps of the same track, sector by sector and corner by corner.

    ``layout`` gives the sectors and the corners; by default, those that the laps know. With
    ``sectors``, the lap is split into that many equal parts instead of the sectors of the track.
    """
    first, second = (
        lap if isinstance(lap, LapTrace) else lap_trace(lap) for lap in (reference, other)
    )
    warnings = check_comparable(first, second)
    length = first.length_m
    second = second.scaled(length)
    check_number("step_m", step_m, gt=0, le=0.1 * length)
    layout = layout or first.context.layout or second.context.layout
    if layout is not None and abs(layout.length_m - length) > LENGTH_TOLERANCE * length:
        raise ConfigurationError(
            f"secteurs et virages d'un autre circuit : {layout.track_id} ({layout.length_m:.1f} m)"
        )
    if sectors is None and layout is not None:
        ends = np.array([0.0, *layout.sector_ends_m]) * (length / layout.length_m)
    else:
        count = DEFAULT_SECTORS if sectors is None else sectors
        check_number("sectors", count, ge=1, le=100)
        ends = np.linspace(0.0, length, count + 1)
    position = np.linspace(0.0, length, max(2, round(length / step_m) + 1))
    offsets = [
        np.full(len(position), np.nan)
        if trace.lateral_offset_m is None
        else trace.value_at("lateral_offset_m", position)
        for trace in (first, second)
    ]
    split = [np.diff(trace.time_at(ends)).tolist() for trace in (first, second)]
    zones = []
    for zone in layout.zones() if layout else ():
        scale = length / layout.length_m if layout else 1.0
        intervals = tuple((a * scale, b * scale) for a, b in zone.intervals)
        zones.append(ZoneDelta(zone, first.duration(intervals), second.duration(intervals)))
    return LapComparison(
        reference=first,
        other=second,
        position_m=position,
        reference_time_s=first.time_at(position),
        other_time_s=second.time_at(position),
        reference_speed_mps=first.speed_at(position),
        other_speed_mps=second.speed_at(position),
        lateral_offset_difference_m=offsets[1] - offsets[0],
        sectors=tuple(
            SectorDelta(float(end), a, b) for end, a, b in zip(ends[1:], *split, strict=True)
        ),
        zones=tuple(zones),
        layout=layout,
        warnings=warnings,
    )
