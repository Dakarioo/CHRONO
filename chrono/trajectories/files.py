"""Reading and writing of the trajectories."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from chrono.core.checks import check_number
from chrono.core.config import as_mapping, check_keys, read_config
from chrono.core.errors import ConfigurationError, ExportError
from chrono.tracks.loader import load_track, track_from_dict
from chrono.tracks.model import Track
from chrono.trajectories.model import Trajectory

FORMAT = "chrono-trajectory"
#: Version of ``trajectory.json`` and ``trajectory.csv``.
TRAJECTORY_FORMAT_VERSION = "1.0.0"
TRAJECTORY_FILE = "trajectory.json"
POINTS_FILE = "trajectory.csv"
_POINTS_STEP_M = 1.0


class Column(NamedTuple):
    """One column of ``trajectory.csv``."""

    name: str
    unit: str
    description: str


COLUMNS: tuple[Column, ...] = (
    Column("distance_m", "m", "Distance le long de la trajectoire depuis la ligne de départ"),
    Column("track_distance_m", "m", "Abscisse le long de l'axe du circuit"),
    Column("lateral_offset_m", "m", "Écart à l'axe, positif à gauche"),
    Column("x_m", "m", "Position X de la trajectoire"),
    Column("y_m", "m", "Position Y de la trajectoire"),
    Column("heading_rad", "rad", "Direction de la trajectoire"),
    Column("curvature_1pm", "1/m", "Courbure de la trajectoire, positive à gauche"),
    Column("center_x_m", "m", "Position X de l'axe à la même abscisse"),
    Column("center_y_m", "m", "Position Y de l'axe à la même abscisse"),
    Column("left_x_m", "m", "Position X du bord gauche"),
    Column("left_y_m", "m", "Position Y du bord gauche"),
    Column("right_x_m", "m", "Position X du bord droit"),
    Column("right_y_m", "m", "Position Y du bord droit"),
)


def trajectory_to_dict(trajectory: Trajectory) -> dict[str, Any]:
    """Self-contained definition: it holds the definition of the track as well."""
    if not trajectory.track.source:
        raise ExportError(
            f"circuit {trajectory.track.id} construit sans définition : trajectoire non exportable"
        )
    return {
        "format": FORMAT,
        "version": TRAJECTORY_FORMAT_VERSION,
        "method": trajectory.method,
        "margin_m": trajectory.margin_m,
        "metadata": dict(trajectory.metadata),
        "axis": trajectory.axis,
        "offset_m": trajectory.coefficients.tolist(),
        "track": dict(trajectory.track.source),
    }


def trajectory_from_dict(data: dict[str, Any]) -> Trajectory:
    """Build a trajectory and check it against the limits of its track."""
    check_keys(
        data,
        "trajectoire",
        required=("format", "version", "method", "margin_m", "offset_m", "track"),
        optional=("metadata", "axis"),
    )
    if data["format"] != FORMAT or str(data["version"]).split(".")[0] != "1":
        raise ConfigurationError(
            f"format de trajectoire non reconnu : {data['format']} {data['version']}"
        )
    offsets = data["offset_m"]
    if not isinstance(offsets, list):
        raise ConfigurationError("offset_m : liste de nombres attendue")
    for index, value in enumerate(offsets):
        check_number(f"offset_m[{index}]", value)
    track = track_from_dict(as_mapping(data["track"], "track"))
    return Trajectory(
        track=track,
        coefficients=np.array(offsets, dtype=np.float64),
        margin_m=data["margin_m"],
        method=data["method"],
        metadata=dict(as_mapping(data.get("metadata", {}), "metadata")),
        axis=data.get("axis", "smooth"),
    ).check()


def load_trajectory(path: str | Path) -> Trajectory:
    """Load a ``trajectory.json`` file, or the one of an export directory."""
    path = Path(path)
    if path.is_dir():
        path = path / TRAJECTORY_FILE
    data = read_config(path)
    try:
        return trajectory_from_dict(data)
    except ConfigurationError as error:
        raise type(error)(f"{path.name} : {error}") from error


def load_path(reference: str | Path) -> Track | Trajectory:
    """Load what a car can follow: a track, or a trajectory from its file or export directory."""
    path = Path(reference)
    if path.is_dir() or (path.is_file() and read_config(path).get("format") == FORMAT):
        return load_trajectory(path)
    return load_track(reference)


def trajectory_points(trajectory: Trajectory, step_m: float = _POINTS_STEP_M) -> np.ndarray:
    """Values of ``COLUMNS`` at regular distances, plus a last row that closes the loop."""
    track, line = trajectory.track, trajectory.line
    mesh = trajectory.mesh(step_m)
    position = np.mod(mesh.track_distance_m + track.start_line_m, track.length_m)
    center = track.centerline.evaluate(position)
    left, right = track.widths(position)
    normal_x, normal_y = -np.sin(center.heading), np.cos(center.heading)
    rows = np.column_stack(
        [
            mesh.distance_m,
            mesh.track_distance_m,
            mesh.lateral_offset_m,
            mesh.x_m,
            mesh.y_m,
            mesh.heading_rad,
            mesh.curvature_1pm,
            center.x,
            center.y,
            center.x + left * normal_x,
            center.y + left * normal_y,
            center.x - right * normal_x,
            center.y - right * normal_y,
        ]
    )
    last = rows[0].copy()
    last[0], last[1] = line.length_m, track.length_m
    last[5] += math.copysign(2.0 * math.pi, rows[-1, 5] - rows[0, 5])
    return np.vstack([rows, last])


def export_trajectory(trajectory: Trajectory, directory: Path) -> tuple[Path, Path]:
    """Write the definition of the trajectory and its points, ready to be drawn."""
    definition = json.dumps(
        trajectory_to_dict(trajectory), ensure_ascii=False, indent=2, allow_nan=False
    )
    definition_path, points_path = directory / TRAJECTORY_FILE, directory / POINTS_FILE
    try:
        directory.mkdir(parents=True, exist_ok=True)
        definition_path.write_text(definition + "\n", encoding="utf-8", newline="\n")
        with points_path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(column.name for column in COLUMNS)
            writer.writerows(
                [f"{value:.10g}" for value in row] for row in trajectory_points(trajectory).tolist()
            )
    except OSError as error:
        raise ExportError(f"export impossible dans {directory} : {error}") from error
    return definition_path, points_path
