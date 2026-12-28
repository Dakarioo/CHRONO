"""Loading of the tracks from their configuration files."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from chrono._version import TRACK_FORMAT_VERSION
from chrono.core.checks import check_number
from chrono.core.config import (
    as_mapping,
    check_keys,
    list_bundled,
    read_config,
    resolve_resource,
)
from chrono.core.errors import ConfigurationError, TrackGeometryError
from chrono.tracks.geometry import (
    Centerline,
    CurvaturePiece,
    SegmentCenterline,
    SplineCenterline,
    check_points,
    integrate_direction,
)
from chrono.tracks.model import LABELS, CornerMark, Track
from chrono.tracks.smoothing import smooth_points

AUTO = "auto"
#: Fewer points than this do not tell the noise from the shape of the track.
MINIMUM_NOISY_POINTS = 20


def list_tracks() -> list[str]:
    """Identifiers of the tracks delivered with CHRONO."""
    return list_bundled("tracks")


def load_track(reference: str | Path) -> Track:
    """Load a track from a bundled identifier or from a YAML or JSON file."""
    path = resolve_resource(reference, "tracks")
    data = read_config(path)
    try:
        return track_from_dict(data)
    except ConfigurationError as error:
        raise type(error)(f"{path.name} : {error}") from error


def track_from_dict(data: Mapping[str, Any]) -> Track:
    """Build a track from a mapping that holds either ``segments`` or ``points``."""
    check_keys(
        data,
        "circuit",
        required=("id", "name"),
        optional=(
            "description",
            "start_line_m",
            "width_m",
            "width_left_m",
            "width_right_m",
            "segments",
            "points",
            "points_noise_m",
            *LABELS,
        ),
    )
    version = str(data.get("format_version", TRACK_FORMAT_VERSION))
    if version.split(".")[0] != TRACK_FORMAT_VERSION.split(".")[0]:
        raise ConfigurationError(f"format_version : version de circuit inconnue : {version}")
    if ("segments" in data) == ("points" in data):
        raise ConfigurationError("circuit : « segments » ou « points » attendu, un seul des deux")
    if "points_noise_m" in data and "points" not in data:
        raise ConfigurationError("points_noise_m : réservé aux circuits définis par « points »")
    centerline = (
        _centerline_from_segments(data["segments"])
        if "segments" in data
        else _centerline_from_points(data["points"], data.get("points_noise_m", 0.0))
    )
    return Track(
        id=data["id"],
        name=data["name"],
        centerline=centerline,
        description=data.get("description", ""),
        start_line_m=data.get("start_line_m", 0.0),
        width_m=data.get("width_m"),
        width_left_m=_width(data.get("width_left_m"), "width_left_m"),
        width_right_m=_width(data.get("width_right_m"), "width_right_m"),
        source=dict(data),
        sectors_m=_sectors(data.get("sectors_m")),
        corners=_corners(data.get("corners")),
    )


def _sectors(value: Any) -> tuple[float, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list | tuple) or not value:
        raise ConfigurationError("sectors_m : liste non vide de positions attendue")
    return tuple(value)


def _corners(value: Any) -> tuple[CornerMark, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list | tuple) or not value:
        raise ConfigurationError("corners : liste non vide attendue")
    names = {field.name for field in dataclasses.fields(CornerMark)}
    marks = []
    for index, item in enumerate(value):
        where = f"corners[{index}]"
        mapping = as_mapping(item, where)
        check_keys(mapping, where, required=names - {"name"}, optional=("name",))
        values: dict[str, Any] = {"name": f"Virage {mapping['id']}"} | dict(mapping)
        marks.append(CornerMark(**values))
    return tuple(marks)


def _width(value: Any, name: str) -> Any:
    """Turn a list of pairs into tuples; the track checks the values."""
    if not isinstance(value, list | tuple):
        return value
    if any(not isinstance(pair, list | tuple) or len(pair) != 2 for pair in value):
        raise ConfigurationError(f"{name} : nombre ou liste de couples [position, largeur] attendu")
    return tuple(tuple(pair) for pair in value)


def _centerline_from_points(points: object, noise: Any) -> Centerline:
    """Interpolate the points, or smooth them first if they are declared noisy."""
    if not isinstance(points, list):
        raise ConfigurationError("points : liste de couples [x, y] attendue")
    for index, point in enumerate(points):
        if not isinstance(point, list | tuple) or len(point) != 2:
            raise ConfigurationError(f"points[{index}] : couple [x, y] attendu")
        for value in point:
            check_number(f"points[{index}]", value)
    values = check_points(np.array(points, dtype=np.float64))
    if noise != AUTO:
        check_number("points_noise_m", noise, ge=0, le=5)
    if noise == 0:
        return SplineCenterline(values)
    if len(values) < MINIMUM_NOISY_POINTS:
        raise ConfigurationError(
            f"points_noise_m : au moins {MINIMUM_NOISY_POINTS} points sont nécessaires au lissage"
        )
    return SplineCenterline(smooth_points(values, None if noise == AUTO else noise))


def _centerline_from_segments(segments: object) -> Centerline:
    """Expand the segments into pieces and compute the straights whose length is ``auto``."""
    if not isinstance(segments, list) or not segments:
        raise ConfigurationError("segments : liste non vide attendue")
    pieces: list[CurvaturePiece | None] = []
    for index, segment in enumerate(segments):
        where = f"segments[{index}]"
        mapping = as_mapping(segment, where)
        kind = mapping.get("type")
        if kind == "straight":
            check_keys(mapping, where, required=("type", "length_m"))
            if mapping["length_m"] == AUTO:
                pieces.append(None)
            else:
                check_number(f"{where}.length_m", mapping["length_m"], gt=0)
                pieces.append(CurvaturePiece(float(mapping["length_m"]), 0.0, 0.0))
        elif kind == "corner":
            pieces.extend(_corner_pieces(mapping, where))
        else:
            raise ConfigurationError(f"{where}.type : « straight » ou « corner » attendu")
    return SegmentCenterline(_close_loop(pieces))


def _corner_pieces(segment: Mapping[str, Any], where: str) -> list[CurvaturePiece]:
    """Arc of ``radius_m`` with an optional clothoid of ``transition_m`` at each end.

    ``angle_deg`` is the total change of direction, clothoids included; positive turns left.
    """
    check_keys(
        segment, where, required=("type", "radius_m", "angle_deg"), optional=("transition_m",)
    )
    radius, angle = segment["radius_m"], segment["angle_deg"]
    transition = segment.get("transition_m", 0.0)
    check_number(f"{where}.radius_m", radius, gt=0)
    check_number(f"{where}.angle_deg", angle, ge=-360, le=360)
    check_number(f"{where}.transition_m", transition, ge=0)
    # Each clothoid turns by half of what an arc of the same length would.
    arc = radius * abs(math.radians(angle)) - transition
    if arc <= 0:
        raise TrackGeometryError(
            f"{where} : virage trop court pour ses transitions (arc restant : {arc:.2f} m)"
        )
    curvature = math.copysign(1.0 / radius, angle)
    pieces = [CurvaturePiece(arc, curvature, curvature)]
    if transition > 0:
        entry = CurvaturePiece(float(transition), 0.0, curvature)
        pieces = [entry, *pieces, CurvaturePiece(float(transition), curvature, 0.0)]
    return pieces


def _close_loop(pieces: list[CurvaturePiece | None]) -> list[CurvaturePiece]:
    """Give the two ``auto`` straights the lengths that close the loop.

    The directions are known beforehand, so the end point is linear in both lengths.
    """
    unknown = [index for index, piece in enumerate(pieces) if piece is None]
    known = [piece for piece in pieces if piece is not None]
    if not unknown:
        return known
    if len(unknown) != 2:
        raise TrackGeometryError("segments : zéro ou exactement deux longueurs « auto » attendues")

    x = y = heading = 0.0
    directions = []
    for piece in pieces:
        if piece is None:
            directions.append((math.cos(heading), math.sin(heading)))
            continue
        dx, dy = integrate_direction(
            np.array([heading]),
            np.array([piece.start_curvature]),
            np.array([piece.curvature_rate]),
            np.array([piece.length_m]),
        )
        x, y, heading = x + float(dx[0]), y + float(dy[0]), heading + piece.turning
    matrix = np.array(directions).T
    if abs(np.linalg.det(matrix)) < 1e-6:
        raise TrackGeometryError("segments : les deux lignes droites « auto » sont parallèles")
    lengths = np.linalg.solve(matrix, [-x, -y])
    if lengths.min() <= 0:
        raise TrackGeometryError(
            "segments : fermeture impossible, longueurs « auto » obtenues : "
            f"{lengths[0]:.1f} m et {lengths[1]:.1f} m"
        )
    solved = iter(CurvaturePiece(float(length), 0.0, 0.0) for length in lengths)
    return [next(solved) if piece is None else piece for piece in pieces]
