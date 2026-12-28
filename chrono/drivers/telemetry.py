"""Telemetry of a driven lap: what the driver aimed at and what the car did.

The channels come from the simulation. Steering angle, slip angles, pedal forces, temperatures and
pressures do not exist in this model, hence are not provided.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from chrono.core.errors import ExportError
from chrono.drivers.car import RECORDED, Drive, EventKind
from chrono.drivers.plan import DrivingPlan
from chrono.telemetry.schema import Channel
from chrono.telemetry.trace import LapContext
from chrono.tracks.geometry import FloatArray

DRIVER_CHANNELS: tuple[Channel, ...] = (
    Channel("time_s", "s", "Temps écoulé depuis la ligne de départ"),
    Channel("distance_m", "m", "Distance le long de la trajectoire de référence"),
    Channel("track_distance_m", "m", "Abscisse le long de l'axe du circuit depuis le départ"),
    Channel("x_m", "m", "Position X de la voiture"),
    Channel("y_m", "m", "Position Y de la voiture"),
    Channel("reference_x_m", "m", "Position X de la trajectoire de référence, à la même distance"),
    Channel("reference_y_m", "m", "Position Y de la trajectoire de référence, à la même distance"),
    Channel("lateral_offset_m", "m", "Écart de la voiture à l'axe du circuit, positif à gauche"),
    Channel("line_deviation_m", "m", "Écart de la voiture à la trajectoire de référence"),
    Channel("speed_mps", "m/s", "Vitesse réalisée"),
    Channel("target_speed_mps", "m/s", "Vitesse visée par le pilote"),
    Channel("longitudinal_acceleration_mps2", "m/s²", "Accélération longitudinale"),
    Channel("lateral_acceleration_mps2", "m/s²", "Accélération latérale des pneus"),
    Channel("throttle", "1", "Force motrice divisée par la plus grande force du moteur"),
    Channel("brake", "1", "Force de freinage divisée par la capacité des freins"),
    Channel("grip_usage", "1", "Utilisation de l'ellipse d'adhérence (1 = limite)"),
    Channel("grip_margin", "1", "Part de l'adhérence restée libre : 1 - grip_usage"),
    Channel("gear", "1", "Rapport qui donne la plus grande force à cette vitesse"),
    Channel("engine_speed_rpm", "tr/min", "Régime moteur sur ce rapport"),
    Channel("corner", "1", "Rang du virage en cours, compté depuis le début du tour"),
    Channel("event", "", "slide : adhérence dépassée ; off_track : hors piste ; vide sinon"),
)

#: Time (s) between two rows.
SAMPLING_S = 0.05


@dataclass(frozen=True, slots=True, eq=False)
class DriverTelemetry:
    """Values of every channel at regular times, plus a last row on the finish line."""

    channels: Mapping[str, NDArray[Any]]
    #: Where the lap comes from, for the comparisons.
    context: LapContext | None = None

    def __getitem__(self, name: str) -> NDArray[Any]:
        return self.channels[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self.channels)

    def __len__(self) -> int:
        return len(self.channels["time_s"])

    def write(self, path: str | Path) -> Path:
        """Write a CSV file, with ten significant digits."""
        path = Path(path)
        columns = [self[name].tolist() for name in self]
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(self)
                for row in zip(*columns, strict=True):
                    writer.writerow([f"{v:.10g}" if isinstance(v, float) else v for v in row])
        except OSError as error:
            raise ExportError(f"export impossible vers {path} : {error}") from error
        return path


def build_telemetry(
    plan: DrivingPlan,
    drive: Drive,
    sampling_s: float = SAMPLING_S,
    context: LapContext | None = None,
) -> DriverTelemetry:
    """Sample the record of a drive at regular times, from the start line."""
    if drive.record is None:
        raise ValueError("the drive was not recorded")
    raw = dict(zip(RECORDED, drive.record.T, strict=True))
    end = drive.lap_time_s if drive.lap_time_s is not None else float(raw["time_s"][-1])
    time = np.append(np.arange(0.0, end - 1e-6, sampling_s), end)
    values = {name: np.interp(time, raw["time_s"], data) for name, data in raw.items()}

    mesh, dynamics = plan.mesh, plan.dynamics
    count, step = len(mesh.distance_m), mesh.step_m
    distance = np.clip(values["distance_m"], 0.0, count * step)
    nodes = step * np.arange(count + 1)

    def along(data: FloatArray, last: float) -> FloatArray:
        return np.asarray(np.interp(distance, nodes, np.append(data, last)))

    turn = 2.0 * np.pi * round(float(mesh.heading_rad[-1] - mesh.heading_rad[0]) / (2.0 * np.pi))
    heading = along(mesh.heading_rad, float(mesh.heading_rad[0]) + turn)
    x = along(mesh.x_m, float(mesh.x_m[0]))
    y = along(mesh.y_m, float(mesh.y_m[0]))
    _, position = mesh.closed_positions(plan.path.reference_length_m)
    track_distance = np.interp(distance, nodes, position)
    reference_offset = along(mesh.lateral_offset_m, float(mesh.lateral_offset_m[0]))
    deviation = values["deviation_m"]

    speed, lateral = values["speed_mps"], values["lateral_acceleration_mps2"]
    acceleration = values["longitudinal_acceleration_mps2"]
    squares = (speed**2).tolist()
    force = np.array(
        [
            dynamics.longitudinal_force(u, a)
            for u, a in zip(squares, acceleration.tolist(), strict=True)
        ]
    )
    engine = np.array([dynamics.powertrain.force(v) for v in speed.tolist()])
    usage = np.array(
        [
            dynamics.grip_usage(u, side / u, a)
            for u, side, a in zip(squares, lateral.tolist(), acceleration.tolist(), strict=True)
        ]
    )
    index = np.minimum((distance / step).astype(np.intp), count - 1)
    event = np.where(values["slide"] > 0.5, EventKind.SLIDE.value, "")
    if plan.limits is not None:
        lowest, highest = plan.limits
        outside = (deviation < lowest[index]) | (deviation > highest[index])
        event = np.where(outside, EventKind.OFF_TRACK.value, event)
    return DriverTelemetry(
        {
            "time_s": time,
            "distance_m": distance,
            "track_distance_m": track_distance,
            "x_m": x - deviation * np.sin(heading),
            "y_m": y + deviation * np.cos(heading),
            "reference_x_m": x,
            "reference_y_m": y,
            "lateral_offset_m": reference_offset + deviation,
            "line_deviation_m": deviation,
            "speed_mps": speed,
            "target_speed_mps": values["target_speed_mps"],
            "longitudinal_acceleration_mps2": acceleration,
            "lateral_acceleration_mps2": lateral,
            "throttle": np.clip(force / np.maximum(engine, 1e-9), 0.0, 1.0),
            "brake": np.clip(-force / dynamics.brake_force_n, 0.0, 1.0),
            "grip_usage": usage,
            "grip_margin": 1.0 - usage,
            "gear": np.array([dynamics.powertrain.gear(v) for v in speed.tolist()]),
            "engine_speed_rpm": np.array(
                [dynamics.powertrain.engine_rpm(v) for v in speed.tolist()]
            ),
            "corner": plan.corner_index[index] + 1,
            "event": event,
        },
        context,
    )
