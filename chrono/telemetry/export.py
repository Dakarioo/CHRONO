"""Export of the results: CSV for the time series, JSON for the summary and the metadata."""

from __future__ import annotations

import csv
import json
import math
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from chrono.core.errors import ExportError
from chrono.telemetry.schema import Telemetry

if TYPE_CHECKING:
    from chrono.telemetry.result import LapResult

TELEMETRY_FILE = "telemetry.csv"
SUMMARY_FILE = "summary.json"


def export_result(result: LapResult, directory: Path) -> tuple[Path, Path]:
    """Write both files, replacing those of a previous export in the same directory.

    The telemetry only depends on the inputs. Date, duration and versions of the environment are
    kept apart in the ``runtime`` section of the summary.
    """
    runtime = {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "compute_time_s": result.compute_time_s,
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    telemetry_path, summary_path = directory / TELEMETRY_FILE, directory / SUMMARY_FILE
    try:
        directory.mkdir(parents=True, exist_ok=True)
        write_telemetry(result.telemetry, telemetry_path)
        summary = json.dumps(
            result.summary() | {"runtime": runtime}, ensure_ascii=False, indent=2, allow_nan=False
        )
        summary_path.write_text(summary + "\n", encoding="utf-8", newline="\n")
    except OSError as error:
        raise ExportError(f"export impossible dans {directory} : {error}") from error
    return telemetry_path, summary_path


def write_telemetry(telemetry: Telemetry, path: Path) -> None:
    """Write one row per node, with ten significant digits."""
    columns = [[_text(value) for value in telemetry[name].tolist()] for name in telemetry]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(telemetry)
        writer.writerows(zip(*columns, strict=True))


def _text(value: Any) -> str:
    if isinstance(value, float):
        return "" if math.isnan(value) else f"{value:.10g}"
    return str(value)
