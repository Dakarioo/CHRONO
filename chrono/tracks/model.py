"""Tracks and their sampling on a uniform mesh."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Literal

import numpy as np

from chrono.core.checks import check_identifier, check_number
from chrono.core.errors import ConfigurationError
from chrono.tracks.geometry import Centerline, FloatArray

SectionKind = Literal["straight", "left", "right"]

#: Beyond this radius (m), a section is described as a straight. It only affects descriptions.
STRAIGHT_RADIUS_M = 1000.0


@dataclass(frozen=True, slots=True)
class TrackMesh:
    """Uniform sampling of one lap. The segment ``i`` joins the node ``i`` to the next one.

    There are as many nodes as segments: the last segment returns to the first node.
    """

    step_m: float
    distance_m: FloatArray
    x_m: FloatArray
    y_m: FloatArray
    heading_rad: FloatArray
    curvature_1pm: FloatArray
    #: Position along the centerline of the track, and distance to it, positive to the left.
    track_distance_m: FloatArray
    lateral_offset_m: FloatArray


@dataclass(frozen=True, slots=True)
class Section:
    """Straight or corner, for descriptions and reports. The solver does not use it."""

    kind: SectionKind
    start_m: float
    length_m: float
    minimum_radius_m: float


@dataclass(frozen=True, slots=True)
class Track:
    """A closed track. The car follows its centerline: there is no racing line in this version."""

    id: str
    name: str
    centerline: Centerline
    description: str = ""
    #: Position of the start line along the centerline (m).
    start_line_m: float = 0.0
    #: Stored for the later computation of racing lines, without effect today.
    width_m: float | None = None
    #: Definition the track was built from. It identifies the track in the exported results.
    source: Mapping[str, Any] = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        check_identifier("id", self.id)
        for name in ("name", "description"):
            if not isinstance(getattr(self, name), str):
                raise ConfigurationError(f"{name} : texte attendu")
        check_number("start_line_m", self.start_line_m, ge=0, le=self.length_m)
        if self.width_m is not None:
            check_number("width_m", self.width_m, gt=0, le=100)

    @property
    def length_m(self) -> float:
        """Length of one lap (m)."""
        return self.centerline.length_m

    @property
    def reference_length_m(self) -> float:
        """Length of the centerline (m), to which the positions along the track refer."""
        return self.length_m

    def mesh(self, step_m: float) -> TrackMesh:
        """Sample one lap. The step is reduced so that a whole number of segments fits exactly."""
        check_number("step_m", step_m, gt=0)
        count = math.ceil(self.length_m / step_m - 1e-9)
        if count < 16:
            raise ConfigurationError(f"pas de {step_m} m trop grand pour le circuit {self.id}")
        step = self.length_m / count
        distance = step * np.arange(count, dtype=np.float64)
        points = self.centerline.evaluate(np.mod(distance + self.start_line_m, self.length_m))
        heading = np.unwrap(points.heading)
        return TrackMesh(
            step_m=step,
            distance_m=distance,
            x_m=points.x,
            y_m=points.y,
            heading_rad=heading,
            curvature_1pm=points.curvature,
            track_distance_m=distance,
            lateral_offset_m=np.zeros(count),
        )

    def sections(self, step_m: float = 1.0) -> list[Section]:
        """Split the lap into straights and corners, from the sign and size of the curvature."""
        mesh = self.mesh(step_m)
        curvature = mesh.curvature_1pm
        code = np.where(np.abs(curvature) * STRAIGHT_RADIUS_M < 1.0, 0, np.sign(curvature))
        bounds = np.concatenate([[0], np.flatnonzero(np.diff(code)) + 1, [len(code)]])
        kinds: dict[int, SectionKind] = {0: "straight", 1: "left", -1: "right"}
        sections = []
        for start, end in pairwise(bounds.tolist()):
            peak = float(np.abs(curvature[start:end]).max())
            sections.append(
                Section(
                    kind=kinds[int(code[start])],
                    start_m=float(mesh.distance_m[start]),
                    length_m=float((end - start) * mesh.step_m),
                    minimum_radius_m=1.0 / peak if peak > 0 else math.inf,
                )
            )
        return sections
