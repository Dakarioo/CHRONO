"""Starting grid: two staggered columns behind the start line, or a single one."""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Literal, get_args

import numpy as np

from chrono.core.checks import check_number
from chrono.core.errors import ConfigurationError
from chrono.racing.footprint import Boxes, separation
from chrono.racing.lines import EDGE_MARGIN_M, PathGeometry, RaceLines
from chrono.vehicles.model import Body

Side = Literal["left", "right"]

#: Smallest distance (m) accepted between two cars on the grid.
MINIMUM_CLEARANCE_M = 0.5
#: Share of the lap that a grid may cover.
_LARGEST_SHARE = 0.5


@dataclass(frozen=True, slots=True)
class GridSettings:
    """Geometry of the grid. No sporting rule is reproduced here."""

    #: Distance (m) along the track between two consecutive positions.
    spacing_m: float = 8.0
    #: Distance (m) between the start line and the front of the first car.
    first_slot_m: float = 1.0
    columns: int = 2
    #: Distance (m) between the axis of the track and each column. By default, the one of the lines
    #: on which the cars pass each other.
    lateral_m: float | None = None
    #: Side of the first position.
    pole_side: Side = "left"

    def __post_init__(self) -> None:
        check_number("grid.spacing_m", self.spacing_m, gt=0, le=100)
        check_number("grid.first_slot_m", self.first_slot_m, ge=0, le=100)
        if self.lateral_m is not None:
            check_number("grid.lateral_m", self.lateral_m, gt=0, le=50)
        if self.columns not in (1, 2):
            raise ConfigurationError(f"grid.columns : 1 ou 2 attendu, reçu {self.columns!r}")
        if self.pole_side not in get_args(Side):
            raise ConfigurationError(
                f"grid.pole_side : « left » ou « right » attendu, reçu {self.pole_side!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass(frozen=True, slots=True)
class GridSlot:
    """Place of one car on the grid."""

    #: Start position, from 1.
    position: int
    #: Row, from 1, and side of the track.
    row: int
    side: Literal["left", "right", "middle"]
    #: Distance (m) from the start line to the centre of the car, negative before the line.
    distance_m: float
    #: Distance (m) to the axis of the track, positive on the left.
    lateral_m: float
    x_m: float
    y_m: float
    heading_rad: float

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def column_offsets(
    geometry: PathGeometry, widest_m: float, settings: GridSettings
) -> tuple[float, ...]:
    """Distances to the axis of the columns, from the one of the first position."""
    if settings.columns == 1:
        return (0.0,)
    lines = RaceLines(geometry, widest_m)
    sides = []
    for sign in (1, -1) if settings.pole_side == "left" else (-1, 1):
        rank = lines.side[sign]
        if settings.lateral_m is not None:
            sides.append(sign * settings.lateral_m)
        elif rank is None:
            raise ConfigurationError(
                f"grille impossible sur {geometry.track.id} : la piste est trop étroite pour deux "
                f"colonnes de voitures de {widest_m:.2f} m ; essayez « columns: 1 »"
            )
        else:
            sides.append(lines.offsets_m[rank])
    return tuple(sides)


def build_grid(
    geometry: PathGeometry, bodies: Sequence[Body], settings: GridSettings | None = None
) -> tuple[GridSlot, ...]:
    """Place the cars, given from the first position to the last. An impossible grid is refused."""
    settings = settings or GridSettings()
    if not bodies:
        raise ConfigurationError("grille : au moins une voiture")
    offsets = column_offsets(geometry, max(body.width_m for body in bodies), settings)
    front = settings.first_slot_m + 0.5 * bodies[0].length_m
    distances = [-(front + rank * settings.spacing_m) for rank in range(len(bodies))]
    length = settings.spacing_m * (len(bodies) - 1) + front
    if length > _LARGEST_SHARE * geometry.length_m:
        raise ConfigurationError(
            f"grille impossible : {len(bodies)} voitures occupent {length:.0f} m d'un circuit de "
            f"{geometry.length_m:.0f} m"
        )
    right, left = geometry.edges()
    names = {1: "left", -1: "right", 0: "middle"}
    slots = []
    for rank, (body, distance) in enumerate(zip(bodies, distances, strict=True)):
        offset = offsets[rank % len(offsets)]
        room = left - offset if offset > 0 else right + offset
        if min(room, left - offset, right + offset) < 0.5 * body.width_m + EDGE_MARGIN_M - 1e-9:
            raise ConfigurationError(
                f"grille impossible : la voiture en position {rank + 1} dépasserait du bord de la "
                f"piste à {abs(offset):.2f} m de l'axe"
            )
        x, y, heading = geometry.place(np.array([distance]), np.array([offset]))
        slots.append(
            GridSlot(
                position=rank + 1,
                row=rank // len(offsets) + 1,
                side=names[int(np.sign(offset))],  # type: ignore[arg-type]
                distance_m=distance,
                lateral_m=offset,
                x_m=float(x[0]),
                y_m=float(y[0]),
                heading_rad=float(heading[0]),
            )
        )
    _check_overlaps(slots, bodies)
    return tuple(slots)


def _check_overlaps(slots: Sequence[GridSlot], bodies: Sequence[Body]) -> None:
    def box(k: int) -> Boxes:
        slot, body = slots[k], bodies[k]
        values = (slot.x_m, slot.y_m, slot.heading_rad, 0.5 * body.length_m, 0.5 * body.width_m)
        return Boxes(*(np.array(value) for value in values))

    boxes = [box(k) for k in range(len(slots))]
    for a, b in combinations(range(len(slots)), 2):
        gap = float(separation(boxes[a], boxes[b]))
        if gap < MINIMUM_CLEARANCE_M:
            raise ConfigurationError(
                f"grille impossible : {gap:.2f} m entre les positions {a + 1} et {b + 1}, au moins "
                f"{MINIMUM_CLEARANCE_M} m attendus"
            )
