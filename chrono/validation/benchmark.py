"""Benchmark of the vehicles on the tracks and study of the mesh refinement."""

from __future__ import annotations

import csv
import dataclasses
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from chrono.core.errors import ExportError
from chrono.simulation import SimulationSettings, replay_lap, simulate_lap
from chrono.tracks.model import Track
from chrono.vehicles.model import Vehicle

DEFAULT_STEPS = (4.0, 2.0, 1.0, 0.5, 0.25)
REFERENCE_STEP = 0.125


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    """Performance of one vehicle on one track."""

    track: str
    vehicle: str
    lap_time_s: float
    average_speed_mps: float
    max_speed_mps: float
    min_speed_mps: float
    max_nodal_grip_usage: float
    #: Lap time of the temporal replay minus the reference lap time.
    replay_difference_s: float
    #: Median duration of the computation, replay excluded.
    compute_time_s: float


@dataclass(frozen=True, slots=True)
class ConvergenceRow:
    """Lap time obtained with one mesh step."""

    track: str
    vehicle: str
    step_m: float
    lap_time_s: float
    #: Relative difference with the lap time on the reference mesh.
    relative_difference: float
    max_nodal_grip_usage: float


def run_benchmark(
    vehicles: Sequence[Vehicle],
    tracks: Sequence[Track],
    settings: SimulationSettings | None = None,
    *,
    repeat: int = 3,
) -> list[BenchmarkRow]:
    """Simulate every vehicle on every track; the duration is the median of ``repeat`` runs."""
    rows = []
    for track in tracks:
        for vehicle in vehicles:
            runs = [simulate_lap(vehicle, track, settings=settings) for _ in range(repeat)]
            result = runs[0]
            rows.append(
                BenchmarkRow(
                    track=track.id,
                    vehicle=vehicle.id,
                    lap_time_s=result.lap_time_s,
                    average_speed_mps=result.average_speed_mps,
                    max_speed_mps=result.max_speed_mps,
                    min_speed_mps=result.min_speed_mps,
                    max_nodal_grip_usage=result.profile.diagnostics.max_nodal_grip_usage,
                    replay_difference_s=replay_lap(result).lap_time_difference_s,
                    compute_time_s=statistics.median(run.compute_time_s for run in runs),
                )
            )
    return rows


def run_convergence(
    vehicles: Sequence[Vehicle],
    tracks: Sequence[Track],
    *,
    steps: Sequence[float] = DEFAULT_STEPS,
    reference_step: float = REFERENCE_STEP,
) -> list[ConvergenceRow]:
    """Compare the lap times on several meshes with the one on a much finer mesh."""
    rows = []
    for track in tracks:
        for vehicle in vehicles:
            reference = simulate_lap(
                vehicle, track, settings=SimulationSettings(step_m=reference_step)
            ).lap_time_s
            for step in steps:
                result = simulate_lap(vehicle, track, settings=SimulationSettings(step_m=step))
                rows.append(
                    ConvergenceRow(
                        track=track.id,
                        vehicle=vehicle.id,
                        step_m=step,
                        lap_time_s=result.lap_time_s,
                        relative_difference=result.lap_time_s / reference - 1.0,
                        max_nodal_grip_usage=result.profile.diagnostics.max_nodal_grip_usage,
                    )
                )
    return rows


def write_rows(path: Path, rows: Sequence[BenchmarkRow] | Sequence[ConvergenceRow]) -> None:
    """Write the rows of a study in a CSV file."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as file:
            names = [field.name for field in dataclasses.fields(rows[0])]
            writer = csv.DictWriter(file, names, lineterminator="\n")
            writer.writeheader()
            writer.writerows(dataclasses.asdict(row) for row in rows)
    except OSError as error:
        raise ExportError(f"écriture impossible de {path} : {error}") from error
