"""Common frame of the cars: position along the centerline of the track, and distance to it.

Each car follows its own line, whose length is not the one of the track. Two cars side by side are
therefore not at the same distance along their lines. The point of the centerline closest to the car
does not depend on the line: it is the only longitudinal position that can be compared.
"""

from __future__ import annotations

import numpy as np

from chrono.tracks.geometry import FloatArray
from chrono.tracks.model import Track

_STEP_M = 1.0
_ITERATIONS = 8
#: Largest correction (m) in one iteration, and the one under which the projection is over.
_LARGEST_MOVE_M = 20.0
_TOLERANCE_M = 1e-9


class TrackFrame:
    """Centerline of a track, to which positions in the plane are referred."""

    def __init__(self, track: Track) -> None:
        mesh = track.mesh(_STEP_M)
        self.length_m = track.length_m
        self._step = mesh.step_m
        self._x, self._y = mesh.x_m, mesh.y_m
        self._heading, self._curvature = mesh.heading_rad, mesh.curvature_1pm
        turn = float(np.round((mesh.heading_rad[-1] - mesh.heading_rad[0]) / (2 * np.pi)))
        #: Heading, position and curvature after the last node: the ones of the first.
        self._closed = tuple(
            np.append(values, values[0] + extra)
            for values, extra in (
                (mesh.x_m, 0.0),
                (mesh.y_m, 0.0),
                (mesh.heading_rad, 2 * np.pi * turn),
                (mesh.curvature_1pm, 0.0),
            )
        )

    def point(self, position_m: FloatArray, lateral_m: FloatArray | float = 0.0) -> FloatArray:
        """Coordinates X and Y of a longitudinal and a lateral position, in two rows."""
        x, y, heading, _ = self._axis(np.asarray(position_m, dtype=np.float64))
        return np.array([x - lateral_m * np.sin(heading), y + lateral_m * np.cos(heading)])

    def locate(
        self, x: FloatArray, y: FloatArray, near: FloatArray
    ) -> tuple[FloatArray, FloatArray]:
        """Longitudinal and lateral positions of points of the plane.

        ``near`` holds approximate longitudinal positions, counted over any number of laps. The
        result stays in the same lap as them, hence without any jump on the start line. The lateral
        position is positive on the left of the centerline.
        """
        position = np.asarray(near, dtype=np.float64).copy()
        for _ in range(_ITERATIONS):
            ax, ay, heading, curvature = self._axis(position)
            cosine, sine = np.cos(heading), np.sin(heading)
            ahead = (x - ax) * cosine + (y - ay) * sine
            aside = (y - ay) * cosine - (x - ax) * sine
            # The projection moves faster than the point on the inside of a corner.
            move = ahead / np.maximum(0.2, 1.0 - curvature * aside)
            position += np.clip(move, -_LARGEST_MOVE_M, _LARGEST_MOVE_M)
            if np.all(np.abs(move) < _TOLERANCE_M):
                break
        ax, ay, heading, _ = self._axis(position)
        return position, (y - ay) * np.cos(heading) - (x - ax) * np.sin(heading)

    def _axis(self, position: FloatArray) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
        """Point, heading and curvature of the centerline, by cubic interpolation of the points."""
        ratio, node = np.modf(np.mod(position, self.length_m) / self._step)
        i = np.minimum(node.astype(np.intp), len(self._x) - 1)
        x, y, heading, curvature = self._closed
        s2, s3 = ratio * ratio, ratio * ratio * ratio
        weights = (2 * s3 - 3 * s2 + 1, -2 * s3 + 3 * s2)
        slopes = (self._step * (s3 - 2 * s2 + ratio), self._step * (s3 - s2))

        def cubic(values: FloatArray, slope: FloatArray) -> FloatArray:
            return np.asarray(
                weights[0] * values[i]
                + weights[1] * values[i + 1]
                + slopes[0] * slope[i]
                + slopes[1] * slope[i + 1]
            )

        px, py = cubic(x, np.cos(heading)), cubic(y, np.sin(heading))
        return (
            px,
            py,
            np.asarray(heading[i] + ratio * (heading[i + 1] - heading[i])),
            np.asarray(curvature[i] + ratio * (curvature[i + 1] - curvature[i])),
        )
