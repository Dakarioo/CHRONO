"""Channels of the telemetry. This table is the reference for the CSV files and their docs.

Any change of name, unit or meaning must increase ``EXPORT_SCHEMA_VERSION``. New channels are added
at the end. A channel that the physical model does not compute holds ``nan``, exported as an empty
field.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, NamedTuple

import numpy as np
from numpy.typing import NDArray


class Channel(NamedTuple):
    """One column of the telemetry."""

    name: str
    unit: str
    description: str


class DrivingState(StrEnum):
    """What limits the car on the segment that follows a node."""

    # Priority order: cornering first, then braking, then the limits of the driving force.

    POWER_LIMITED = "power_limited"
    TRACTION_LIMITED = "traction_limited"
    REV_LIMITED = "rev_limited"
    CORNERING_LIMITED = "cornering_limited"
    PARTIAL_THROTTLE = "partial_throttle"
    BRAKING = "braking"


CHANNELS: tuple[Channel, ...] = (
    Channel("time_s", "s", "Temps écoulé depuis la ligne de départ"),
    Channel("distance_m", "m", "Distance parcourue depuis la ligne de départ"),
    Channel("x_m", "m", "Position X dans le repère local du circuit"),
    Channel("y_m", "m", "Position Y dans le repère local du circuit"),
    Channel("heading_rad", "rad", "Direction de la trajectoire, continue sur le tour"),
    Channel("curvature_1pm", "1/m", "Courbure de la trajectoire, positive à gauche"),
    Channel("speed_mps", "m/s", "Vitesse"),
    Channel(
        "speed_cap_mps", "m/s", "Vitesse permise par l'adhérence latérale et la vitesse de pointe"
    ),
    Channel(
        "longitudinal_acceleration_mps2",
        "m/s²",
        "Accélération longitudinale, constante jusqu'au nœud suivant",
    ),
    Channel("lateral_acceleration_mps2", "m/s²", "Accélération latérale, positive à gauche"),
    Channel(
        "longitudinal_force_n",
        "N",
        "Force longitudinale des pneus, négative au freinage",
    ),
    Channel("lateral_force_n", "N", "Force latérale des pneus, positive à gauche"),
    Channel("drag_force_n", "N", "Traînée aérodynamique"),
    Channel("rolling_resistance_n", "N", "Résistance au roulement"),
    Channel("downforce_n", "N", "Appui aérodynamique"),
    Channel(
        "grip_usage",
        "1",
        "Utilisation de l'ellipse d'adhérence sur le segment suivant, à sa vitesse la plus élevée "
        "et à sa courbure moyenne (1 = limite)",
    ),
    Channel("gear", "1", "Rapport qui donne la plus grande force à cette vitesse"),
    Channel("engine_speed_rpm", "tr/min", "Régime moteur sur ce rapport"),
    Channel("state", "", "Facteur limitant sur le segment suivant (voir DrivingState)"),
    # Added by the version 1.1.0 of the schema, after the historical columns.
    Channel("front_axle_load_n", "N", "Charge verticale de l'essieu avant (modèle 2.x)"),
    Channel("rear_axle_load_n", "N", "Charge verticale de l'essieu arrière (modèle 2.x)"),
    Channel(
        "front_axle_usage",
        "1",
        "Utilisation de l'ellipse de l'essieu avant, dans l'état de grip_usage (modèle 2.x)",
    ),
    Channel(
        "rear_axle_usage",
        "1",
        "Utilisation de l'ellipse de l'essieu arrière, dans l'état de grip_usage (modèle 2.x)",
    ),
    Channel("track_distance_m", "m", "Abscisse le long de l'axe du circuit depuis le départ"),
    Channel("lateral_offset_m", "m", "Écart à l'axe du circuit, positif à gauche"),
)


@dataclass(frozen=True, slots=True, eq=False)
class Telemetry:
    """Values of every channel at each node, plus a last row that closes the lap."""

    channels: Mapping[str, NDArray[Any]]

    def __post_init__(self) -> None:
        if list(self.channels) != [channel.name for channel in CHANNELS]:
            raise ValueError("telemetry channels do not match the schema")
        if len({len(values) for values in self.channels.values()}) != 1:
            raise ValueError("telemetry channels have different lengths")

    def __getitem__(self, name: str) -> NDArray[Any]:
        return self.channels[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self.channels)

    def __len__(self) -> int:
        return len(self.channels["time_s"])

    def duration_by_state(self) -> dict[str, float]:
        """Time (s) spent in each driving state."""
        durations = np.diff(self["time_s"])
        states = self["state"][:-1]
        return {
            state.value: float(durations[states == state.value].sum()) for state in DrivingState
        }
