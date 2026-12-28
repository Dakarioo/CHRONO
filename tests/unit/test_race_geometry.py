"""Space taken by the cars, lines of a race, and search for contacts.

The property tests draw many cases from fixed seeds: a failure can always be reproduced.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from chrono import load_track
from chrono.core.errors import ConfigurationError
from chrono.racing.footprint import Boxes, first_contact, separation
from chrono.racing.lines import CLEARANCE_M, EDGE_MARGIN_M, PathGeometry, RaceLines, blend
from chrono.racing.monitor import ContactMonitor, Pose
from chrono.tracks.geometry import FloatArray
from chrono.tracks.loader import track_from_dict

SEEDS = range(5)


def box(x: float, y: float, heading: float = 0.0, length: float = 4.6, width: float = 1.9) -> Boxes:
    values = (x, y, heading, 0.5 * length, 0.5 * width)
    return Boxes(*(np.array(value) for value in values))


def random_boxes(generator: np.random.Generator, count: int, spread_m: float) -> Boxes:
    return Boxes(
        generator.uniform(-spread_m, spread_m, count),
        generator.uniform(-spread_m, spread_m, count),
        generator.uniform(-np.pi, np.pi, count),
        generator.uniform(1.5, 2.6, count),
        generator.uniform(0.8, 1.05, count),
    )


def covered(boxes: Boxes, points: FloatArray) -> FloatArray:
    """Whether points (one row per box) are inside the rectangles."""
    dx, dy = points[..., 0] - boxes.x_m[:, None], points[..., 1] - boxes.y_m[:, None]
    cos, sin = np.cos(boxes.heading_rad)[:, None], np.sin(boxes.heading_rad)[:, None]
    along, aside = dx * cos + dy * sin, dy * cos - dx * sin
    inside = (np.abs(along) <= boxes.half_length_m[:, None]) & (
        np.abs(aside) <= boxes.half_width_m[:, None]
    )
    return np.asarray(inside)


# Rectangles ---------------------------------------------------------------------------------------


def test_the_distance_between_cars_whose_answer_is_known() -> None:
    here = box(0.0, 0.0)
    assert separation(here, box(10.0, 0.0)) == pytest.approx(10.0 - 4.6)
    assert separation(here, box(0.0, 3.0)) == pytest.approx(3.0 - 1.9)
    # Across the road: half a length and half a width.
    assert separation(here, box(5.0, 0.0, math.pi / 2)) == pytest.approx(5.0 - 2.3 - 0.95)
    # Overlap: the smallest move that parts them is sideways.
    assert separation(here, box(1.0, 1.0)) == pytest.approx(1.0 - 1.9)
    assert separation(here, here) == pytest.approx(-1.9)


@pytest.mark.parametrize("seed", SEEDS)
def test_the_separation_does_not_depend_on_the_frame_nor_on_the_order(seed: int) -> None:
    generator = np.random.default_rng(seed)
    one, two = (random_boxes(generator, 400, 6.0) for _ in range(2))
    expected = separation(one, two)
    assert separation(two, one) == pytest.approx(expected, abs=1e-12)
    angle, dx, dy = generator.uniform(-3.0, 3.0, 3)
    cos, sin = math.cos(angle), math.sin(angle)

    def moved(boxes: Boxes) -> Boxes:
        return boxes._replace(
            x_m=cos * boxes.x_m - sin * boxes.y_m + dx,
            y_m=sin * boxes.x_m + cos * boxes.y_m + dy,
            heading_rad=boxes.heading_rad + angle,
        )

    assert separation(moved(one), moved(two)) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("seed", SEEDS)
def test_the_sign_of_the_separation_tells_an_overlap(seed: int) -> None:
    """Compared with points thrown inside one of the rectangles."""
    generator = np.random.default_rng(seed)
    one, two = (random_boxes(generator, 400, 4.0) for _ in range(2))
    gap = separation(one, two)
    a, b = generator.uniform(-1.0, 1.0, (2, 400, 300))
    along, aside = a * one.half_length_m[:, None], b * one.half_width_m[:, None]
    cos, sin = np.cos(one.heading_rad)[:, None], np.sin(one.heading_rad)[:, None]
    points = np.stack(
        [
            one.x_m[:, None] + along * cos - aside * sin,
            one.y_m[:, None] + along * sin + aside * cos,
        ],
        axis=-1,
    )
    shared = covered(two, points).any(axis=1)
    assert shared.any()
    assert not shared.all()
    # A shared point proves an overlap; a deep overlap must hold at least one of the points.
    assert (gap[shared] <= 1e-9).all()
    assert shared[gap < -0.4].all()
    corners = one.corners()
    assert covered(one, corners * (1.0 - 1e-9) + 1e-9 * one.corners().mean(axis=1)[:, None]).all()


@pytest.mark.parametrize("seed", SEEDS)
def test_a_contact_between_two_steps_is_found(seed: int) -> None:
    """The answer of the formula against the same motion cut in 2,000 instants."""
    generator = np.random.default_rng(100 + seed)
    count = 200
    one, two = (random_boxes(generator, count, 6.0) for _ in range(2))
    moves = generator.uniform(-9.0, 9.0, (4, count))
    after_one = one._replace(x_m=one.x_m + moves[0], y_m=one.y_m + moves[1])
    after_two = two._replace(x_m=two.x_m + moves[2], y_m=two.y_m + moves[3])
    found = first_contact(one, after_one, two, after_two)
    shares = np.linspace(0.0, 1.0, 2001)[:, None]

    def along(boxes: Boxes, dx: FloatArray, dy: FloatArray) -> Boxes:
        heading = np.broadcast_to(boxes.heading_rad, (len(shares), count))
        x, y = boxes.x_m + shares * dx, boxes.y_m + shares * dy
        return boxes._replace(x_m=x, y_m=y, heading_rad=heading)

    gaps = separation(along(one, *moves[:2]), along(two, *moves[2:]))
    touching = gaps < 0.0
    seen = touching.any(axis=0)
    assert seen.any()
    assert not seen.all()
    # A graze shorter than an instant may be missed by the instants, never by the formula.
    assert not np.isnan(found[seen]).any()
    first = shares[touching.argmax(axis=0), 0]
    assert found[seen] == pytest.approx(first[seen], abs=1.0 / 2000 + 1e-9)
    assert np.isnan(found[~seen & (gaps.min(axis=0) > 0.02)]).all()


def test_two_cars_that_cross_within_a_step_do_not_go_unnoticed() -> None:
    left, right = box(-20.0, 0.0), box(20.0, 0.0)
    assert separation(left, right) > 0.0
    assert first_contact(left, right, right, left) == pytest.approx((40.0 - 4.6) / 80.0)
    # Without any motion: always, or never.
    assert first_contact(left, left, left, left) == 0.0
    assert np.isnan(first_contact(left, left, right, right))


# Lines --------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def geometry() -> PathGeometry:
    return PathGeometry(load_track("technical"), 1.0)


def test_the_place_of_a_point_follows_the_track(geometry: PathGeometry) -> None:
    mesh = geometry.mesh
    x, y, heading = geometry.place(mesh.distance_m, np.zeros(geometry.count))
    assert x == pytest.approx(mesh.x_m, abs=1e-6)
    assert y == pytest.approx(mesh.y_m, abs=1e-6)
    # Any lap gives the same place, and the offset is to the left.
    far = geometry.place(mesh.distance_m[:50] - 3 * geometry.length_m, np.full(50, 2.0))
    near = geometry.place(mesh.distance_m[:50], np.full(50, 2.0))
    assert far[0] == pytest.approx(near[0], abs=1e-6)
    left = (near[0] - x[:50]) * -np.sin(heading[:50]) + (near[1] - y[:50]) * np.cos(heading[:50])
    assert left == pytest.approx(np.full(50, 2.0), abs=1e-6)


@pytest.mark.parametrize("seed", SEEDS)
def test_a_change_of_line_never_jumps(geometry: PathGeometry, seed: int) -> None:
    generator = np.random.default_rng(seed)
    source, target = (geometry.parallel(value) for value in generator.uniform(-3.0, 3.0, 2))
    length = float(generator.uniform(30.0, 150.0))
    start = int(generator.integers(0, geometry.count - 200))
    along = np.arange(-10.0, length + 10.0, 0.01)
    nodes = np.full(len(along), start)
    part = [type(s)(*(values[nodes] for values in s)) for s in (source, target)]
    way = blend(part[0], part[1], along, length)
    before, after = along <= 0.0, along >= length
    assert way.offset_m[before] == pytest.approx(part[0].offset_m[before], abs=1e-12)
    assert way.offset_m[after] == pytest.approx(part[1].offset_m[after], abs=1e-12)
    gap = abs(float(target.offset_m[0] - source.offset_m[0]))
    # Largest slope and bend of the blend: 1.875 and 5.774 for a unit change.
    assert np.abs(np.diff(way.offset_m)).max() <= 0.01 * 1.876 * gap / length
    assert np.abs(way.slope).max() <= 1.876 * gap / length
    assert np.abs(way.bend).max() <= 5.78 * gap / length**2
    # The derivatives are those of the offset.
    assert np.gradient(way.offset_m, 0.01)[2:-2] == pytest.approx(way.slope[2:-2], abs=1e-4)
    assert np.gradient(way.slope, 0.01)[2:-2] == pytest.approx(way.bend[2:-2], abs=1e-4)


def test_the_side_lines_leave_room_for_two_cars_and_stay_on_the_track() -> None:
    for name in ("technical", "fast", "oval"):
        track = load_track(name)
        lines = RaceLines(PathGeometry(track, 1.0), 1.95)
        for sign in (-1, 1):
            rank = lines.side[sign]
            assert rank is not None
            offset = lines.offsets_m[rank]
            assert sign * offset >= 1.95 + CLEARANCE_M
            assert lines.bounds_m[0] <= offset <= lines.bounds_m[1]
        left, right = track.widths(np.linspace(0.0, track.length_m, 999, endpoint=False))
        assert lines.bounds_m[1] + 0.5 * 1.95 + EDGE_MARGIN_M <= left.min() + 1e-9
        assert -lines.bounds_m[0] + 0.5 * 1.95 + EDGE_MARGIN_M <= right.min() + 1e-9


def test_a_track_too_narrow_has_no_side_line(geometry: PathGeometry) -> None:
    # On 10 m, a car of 4 m leaves less than 4.3 m on each side of the axis.
    lines = RaceLines(geometry, 4.0)
    assert lines.side == {-1: None, 1: None}
    assert lines.offsets_m == [0.0]
    assert lines.at(1.5) == 1
    assert lines.at(1.505) == 1


def test_a_track_without_width_cannot_host_a_race() -> None:
    source = {
        "id": "ring",
        "name": "Anneau",
        "segments": [
            {"type": "corner", "radius_m": 80.0, "angle_deg": 180.0},
            {"type": "straight", "length_m": 200.0},
            {"type": "corner", "radius_m": 80.0, "angle_deg": 180.0},
            {"type": "straight", "length_m": 200.0},
        ],
    }
    with pytest.raises(ConfigurationError, match="largeur"):
        RaceLines(PathGeometry(track_from_dict(source), 1.0), 1.9)


# Search for contacts ------------------------------------------------------------------------------


def watch(geometry: PathGeometry, poses: list[dict[int, Pose]]) -> ContactMonitor:
    count = 1 + max(k for row in poses for k in row)
    monitor = ContactMonitor(geometry, np.full(count, 2.3), np.full(count, 0.95), 0.01)
    for row in poses:
        monitor.record(row)
    monitor.finish()
    return monitor


def test_the_monitor_reports_a_contact_with_its_place_and_its_depth(geometry: PathGeometry) -> None:
    # The second car catches the first one at 10 m/s more, then stays 1 m inside it.
    places = [min(100.0 + 0.1 * k, 116.4) for k in range(700)]
    poses = [{0: (120.0, 0.0, 0.0), 1: (place, 0.0, 0.0)} for place in places]
    (contact,) = watch(geometry, poses).contacts
    assert contact.cars == (0, 1)
    assert contact.started_s == pytest.approx((120.0 - 4.6 - 100.0) / 10.0, abs=0.011)
    assert contact.ended_s == pytest.approx(6.99, abs=0.011)
    assert contact.place_m == pytest.approx(120.0)
    assert contact.depth_m == pytest.approx(1.0, abs=0.01)
    assert contact.to_dict(["a", "b"])["cars"] == ["a", "b"]


def test_the_monitor_sees_every_pair_across_the_line_and_over_the_laps(
    geometry: PathGeometry,
) -> None:
    length = geometry.length_m
    # Three cars at the same place, on different laps and on both sides of the line.
    poses = [{0: (length + 1.0, 0.0, 0.0), 1: (3 * length - 1.0, 0.0, 0.0), 2: (0.0, 0.5, 0.0)}] * 3
    found = {contact.cars for contact in watch(geometry, poses).contacts}
    assert found == {(0, 1), (0, 2), (1, 2)}


def test_the_monitor_keeps_the_smallest_distance_and_forgets_the_absent(
    geometry: PathGeometry,
) -> None:
    # 600 steps: more than one block of the monitor. The other car leaves before the end.
    poses = [{0: (50.0, 0.0, 0.0), 1: (50.0, 6.0 - 0.01 * k, 0.0)} for k in range(300)]
    poses += [{0: (50.0, 0.0, 0.0)} for _ in range(300)]
    monitor = watch(geometry, poses)
    assert not monitor.contacts
    assert monitor.closest is not None
    distance, time, cars = monitor.closest
    assert (cars, time) == ((0, 1), pytest.approx(2.99))
    assert distance == pytest.approx(6.0 - 2.99 - 1.9, abs=0.01)
    assert watch(geometry, [{0: (0.0, 0.0, 0.0)}] * 3).closest is None
