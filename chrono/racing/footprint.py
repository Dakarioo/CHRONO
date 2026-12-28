"""Space taken by the cars: oriented rectangles, their distances and their contacts.

Two convex shapes are apart if, and only if, a straight line separates them. For two rectangles it
is enough to look along their four sides (separating axis theorem). The largest separation found is
positive when they are apart: it is then a lower bound of their distance, exact unless their closest
points are two corners. It is negative when they overlap, by the depth of the overlap.

Between two time steps, :func:`first_contact` follows the relative motion of the cars, assumed to be
straight and without rotation: two cars that cross each other within a step do not go unnoticed.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from chrono.tracks.geometry import FloatArray


class Boxes(NamedTuple):
    """Rectangles, one per element of the arrays. The sizes are broadcast to the other arrays."""

    x_m: FloatArray
    y_m: FloatArray
    heading_rad: FloatArray
    half_length_m: FloatArray
    half_width_m: FloatArray

    def corners(self) -> FloatArray:
        """Corners, counterclockwise from the front left: the last axis holds X and Y."""
        along = np.stack([np.cos(self.heading_rad), np.sin(self.heading_rad)], axis=-1)
        aside = np.stack([-along[..., 1], along[..., 0]], axis=-1)
        centre = np.stack([self.x_m, self.y_m], axis=-1)
        length = np.asarray(self.half_length_m)[..., None] * along
        width = np.asarray(self.half_width_m)[..., None] * aside
        signs = ((1, 1), (-1, 1), (-1, -1), (1, -1))
        return np.stack([centre + a * length + b * width for a, b in signs], axis=-2)


def _projections(a: Boxes, b: Boxes) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Directions of the four sides, in two arrays, and sum of the half sizes along each."""
    cos_a, sin_a = np.cos(a.heading_rad), np.sin(a.heading_rad)
    cos_b, sin_b = np.cos(b.heading_rad), np.sin(b.heading_rad)
    cosine = np.abs(cos_a * cos_b + sin_a * sin_b)
    sine = np.abs(sin_b * cos_a - cos_b * sin_a)
    reach = np.stack(
        [
            a.half_length_m + b.half_length_m * cosine + b.half_width_m * sine,
            a.half_width_m + b.half_length_m * sine + b.half_width_m * cosine,
            b.half_length_m + a.half_length_m * cosine + a.half_width_m * sine,
            b.half_width_m + a.half_length_m * sine + a.half_width_m * cosine,
        ]
    )
    return np.stack([cos_a, -sin_a, cos_b, -sin_b]), np.stack([sin_a, cos_a, sin_b, cos_b]), reach


def separation(a: Boxes, b: Boxes) -> FloatArray:
    """Distance (m) left between two cars, negative if they overlap."""
    ux, uy, reach = _projections(a, b)
    gaps = np.abs(ux * (b.x_m - a.x_m) + uy * (b.y_m - a.y_m)) - reach
    return np.asarray(gaps.max(axis=0))


def first_contact(a0: Boxes, a1: Boxes, b0: Boxes, b1: Boxes) -> FloatArray:
    """Share of the step, from 0 to 1, at which two cars first touch; ``nan`` if they never do.

    ``a0`` and ``a1`` are the same car at the start and at the end of the step.
    """
    middle_a = a0._replace(heading_rad=0.5 * (a0.heading_rad + a1.heading_rad))
    middle_b = b0._replace(heading_rad=0.5 * (b0.heading_rad + b1.heading_rad))
    ux, uy, reach = _projections(middle_a, middle_b)
    start = ux * (b0.x_m - a0.x_m) + uy * (b0.y_m - a0.y_m)
    end = ux * (b1.x_m - a1.x_m) + uy * (b1.y_m - a1.y_m)
    move = end - start
    with np.errstate(divide="ignore", invalid="ignore"):
        first = (-reach - start) / move
        second = (reach - start) / move
    enter, leave = np.minimum(first, second), np.maximum(first, second)
    # Without motion along an axis, the cars overlap there all the time or never.
    still = move == 0.0
    inside = np.abs(start) < reach
    enter = np.where(still, np.where(inside, -np.inf, np.inf), enter).max(axis=0)
    leave = np.where(still, np.where(inside, np.inf, -np.inf), leave).min(axis=0)
    touching = (enter < leave) & (enter <= 1.0) & (leave > 0.0)
    return np.where(touching, np.maximum(enter, 0.0), np.nan)
