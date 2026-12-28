"""Comparison of several laps with a common reference."""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from chrono._version import ANALYSIS_FORMAT_VERSION, __version__
from chrono.core.errors import ConfigurationError, ExportError
from chrono.telemetry.comparison import LapComparison, compare_laps
from chrono.telemetry.result import LapResult
from chrono.telemetry.trace import Channels, LapTrace, lap_trace
from chrono.tracks.geometry import FloatArray
from chrono.tracks.layout import TrackLayout

AnyLap = LapTrace | LapResult | Channels | str | Path


@dataclass(frozen=True, eq=False)
class MultiComparison:
    """Several laps, each compared with the same one."""

    reference: LapTrace
    #: How the reference was chosen.
    choice: str
    comparisons: tuple[LapComparison, ...]

    @property
    def position_m(self) -> FloatArray:
        return self.comparisons[0].position_m

    @property
    def gaps_s(self) -> FloatArray:
        """Gap of each lap at the finish line."""
        return np.array([item.lap_time_difference_s for item in self.comparisons])

    @property
    def delta_s(self) -> FloatArray:
        """Cumulative gaps: one row for each lap, one column for each position."""
        return np.array([item.delta_s for item in self.comparisons])

    @property
    def warnings(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(text for item in self.comparisons for text in item.warnings))

    def spread(self, quantiles: Sequence[float] = (0.05, 0.5, 0.95)) -> Mapping[float, FloatArray]:
        """Quantiles over the laps of the cumulative gap, at each position."""
        delta = self.delta_s
        return {q: np.asarray(np.quantile(delta, q, axis=0)) for q in quantiles}

    def summary(self) -> dict[str, Any]:
        """Content of ``comparisons.json``."""
        return {
            "format": "chrono-comparisons",
            "version": ANALYSIS_FORMAT_VERSION,
            "chrono_version": __version__,
            "reference_choice": self.choice,
            "comparisons": [item.summary() for item in self.comparisons],
            "warnings": list(self.warnings),
        }

    def export(self, directory: str | Path) -> Path:
        """Write ``comparisons.json`` and ``deltas.csv``, with one column for each lap."""
        directory = Path(directory)
        header = ["track_distance_m"]
        for index in range(1, len(self.comparisons) + 1):
            header += [f"delta_{index}_s", f"speed_difference_{index}_mps"]
        columns = [self.position_m]
        for item in self.comparisons:
            columns += [item.delta_s, item.other_speed_mps - item.reference_speed_mps]
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            (directory / "comparisons.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            with (directory / "deltas.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(header)
                for row in np.column_stack(columns).tolist():
                    writer.writerow(f"{value:.8g}" for value in row)
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def compare_many(
    laps: Sequence[AnyLap],
    reference: AnyLap = "best",
    *,
    step_m: float = 1.0,
    sectors: int | None = None,
    layout: TrackLayout | None = None,
) -> MultiComparison:
    """Compare several laps with a common reference.

    ``reference`` is a lap, ``"best"`` for the fastest valid one, or ``"median"`` for the valid lap
    whose time is the closest to the median: a real lap, not an average of several ones. A path is
    a lap too, so a file named ``best`` must be given as ``./best``.
    """
    if not laps:
        raise ConfigurationError("comparaison : au moins un tour attendu")
    traces = [lap if isinstance(lap, LapTrace) else lap_trace(lap) for lap in laps]
    if reference in ("best", "median"):
        choice = str(reference)
        chosen = pick_lap(traces, choice)
    else:
        choice = "lap"
        chosen = reference if isinstance(reference, LapTrace) else lap_trace(reference)
    return MultiComparison(
        reference=chosen,
        choice=choice,
        comparisons=tuple(
            compare_laps(chosen, trace, step_m=step_m, sectors=sectors, layout=layout)
            for trace in traces
        ),
    )


def pick_lap(traces: Sequence[LapTrace], choice: str) -> LapTrace:
    """Fastest valid lap, or valid lap in the middle of the ranking."""
    valid = [trace for trace in traces if trace.context.valid is not False]
    if not valid:
        raise ConfigurationError(f"référence « {choice} » : aucun tour valide")
    return valid[rank_of([trace.lap_time_s for trace in valid], choice)]


def rank_of(times: Sequence[float], choice: str) -> int:
    """Index of the lap chosen as a reference among valid ones. The first one wins a tie."""
    if choice == "best":
        return int(np.argmin(times))
    return int(np.argmin(np.abs(np.asarray(times) - float(np.median(times)))))
