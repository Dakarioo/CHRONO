"""Sectors and corners of the tracks, and the exact times that they give."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pytest

from chrono import (
    LapResult,
    list_tracks,
    load_driver,
    load_track,
    load_vehicle,
    simulate_lap,
    simulate_session,
)
from chrono.core.errors import ConfigurationError
from chrono.telemetry import lap_trace
from chrono.telemetry.trace import build_trace
from chrono.tracks import (
    CornerDetection,
    Track,
    TrackLayout,
    detect_corners,
    track_from_dict,
    track_layout,
)

CORNERS = {"oval": 2, "technical": 9, "fast": 8}
CIRCLE = [[100.0 * math.cos(a), 100.0 * math.sin(a)] for a in 2 * math.pi * np.arange(40) / 40]


def stadium(**values: Any) -> Track:
    """Two straights of 300 m and two half turns of 60 m of radius."""
    data: dict[str, Any] = {
        "id": "stadium",
        "name": "Stade",
        "segments": [
            {"type": "straight", "length_m": 300.0},
            {"type": "corner", "radius_m": 60.0, "angle_deg": 180.0},
            {"type": "straight", "length_m": 300.0},
            {"type": "corner", "radius_m": 60.0, "angle_deg": 180.0},
        ],
    }
    return track_from_dict(data | values)


def corner_mark(**values: Any) -> dict[str, Any]:
    return {"id": "a", "start_m": 280.0, "apex_m": 390.0, "end_m": 500.0} | values


def expected_corners(track: Track) -> list[tuple[float, float, str]]:
    """Ends of the corners in the definition of a track, counted from the start line.

    The curvature grows in proportion to the distance in a transition: it reaches the one of a
    radius of 1000 m after a known share of it.
    """
    assert track.source is not None
    segments = track.source["segments"]
    sizes = []
    for segment in segments:
        if segment["type"] == "straight":
            sizes.append(segment["length_m"])
        else:
            transition = segment.get("transition_m", 0.0)
            # Two transitions turn as much as one arc of their length.
            arc = segment["radius_m"] * math.radians(abs(segment["angle_deg"])) - transition
            sizes.append(arc + 2.0 * transition)
    unknown = [i for i, size in enumerate(sizes) if size == "auto"]
    if unknown:
        # The first straight ends where the mesh begins to turn, the other closes the loop.
        mesh = track.mesh(0.25)
        line = np.mod(mesh.distance_m + track.start_line_m, track.length_m)
        order = np.argsort(line)
        turning = np.flatnonzero(np.abs(mesh.curvature_1pm[order]) > 1e-9)
        first, other = unknown
        assert first == 0
        sizes[first] = float(line[order][turning[0]])
        sizes[other] = track.length_m - sum(size for size in sizes if size != "auto")
    position, found = 0.0, []
    for segment, size in zip(segments, sizes, strict=True):
        if segment["type"] == "corner":
            direction = "left" if segment["angle_deg"] > 0 else "right"
            start = (position - track.start_line_m) % track.length_m
            margin = segment.get("transition_m", 0.0) * segment["radius_m"] / 1000.0
            found.append((start + margin, (start + size - margin) % track.length_m, direction))
        position += size
    return sorted(found)


class TestDetection:
    @pytest.mark.parametrize("name", list_tracks())
    def test_the_corners_of_the_definition_are_found(self, name: str) -> None:
        track = load_track(name)
        corners = detect_corners(track)
        expected = expected_corners(track)
        assert len(corners) == len(expected) == CORNERS[name]
        for corner, (start, end, direction) in zip(corners, expected, strict=True):
            assert corner.direction == direction
            assert corner.start_m == pytest.approx(start, abs=1.0)
            assert corner.end_m == pytest.approx(end, abs=1.0)
            assert corner.apex_m == pytest.approx((start + end) / 2, abs=1.5)

    def test_radius_and_angle(self) -> None:
        radii = [corner.radius_m for corner in detect_corners(load_track("technical"))]
        assert radii == pytest.approx([32, 28, 17, 18, 20, 38, 30, 26, 30], rel=0.01)
        angles = [corner.angle_deg for corner in detect_corners(load_track("technical"))]
        assert angles == pytest.approx([90, 60, 150, 90, 90, 70, 50, 70, 90], abs=0.5)

    @pytest.mark.parametrize("start", [0.0, 300.0, 400.0, 480.0, 700.0, 976.0])
    def test_the_start_line_does_not_change_the_corners(self, start: float) -> None:
        """At 400 m and 976 m, the line is inside a corner."""
        corners = detect_corners(stadium(start_line_m=start))
        assert [corner.angle_deg for corner in corners] == pytest.approx([180, 180], abs=1.0)
        length = stadium().length_m
        starts = sorted((corner.start_m + start) % length for corner in corners)
        assert starts == pytest.approx([300.0, 600.0 + 60 * math.pi], abs=1.0)

    def test_a_corner_through_the_start_line_has_two_intervals(self) -> None:
        layout = track_layout(stadium(start_line_m=400.0))
        (crossing,) = [c for c in layout.corners if c.start_m > c.end_m]
        zone = next(z for z in layout.zones() if z.kind == "corner" and z.corner == crossing.number)
        assert zone.intervals == ((crossing.start_m, layout.length_m), (0.0, crossing.end_m))
        for position in (layout.length_m - 1.0, 0.0, 1.0):
            assert layout.corner_at(position) == crossing
        assert layout.corner_at(crossing.end_m + 1.0) is None
        assert layout.nearest_corner(crossing.end_m + 1.0) == crossing

    def test_a_circle_is_one_corner(self) -> None:
        circle = track_from_dict({"id": "circle", "name": "Cercle", "points": CIRCLE})
        (corner,) = detect_corners(circle)
        assert corner.length_m == circle.length_m
        assert corner.angle_deg == pytest.approx(360)
        assert len(track_layout(circle).zones()) == 1

    def test_a_kink_is_not_a_corner(self) -> None:
        quarter = {"type": "corner", "radius_m": 60.0, "angle_deg": 90.0}
        track = stadium(
            segments=[
                {"type": "straight", "length_m": "auto"},
                quarter,
                {"type": "straight", "length_m": "auto"},
                quarter,
                {"type": "straight", "length_m": 100.0},
                {"type": "corner", "radius_m": 100.0, "angle_deg": 6.0},
                {"type": "straight", "length_m": 100.0},
                {"type": "corner", "radius_m": 100.0, "angle_deg": -6.0},
                {"type": "straight", "length_m": 100.0},
                quarter,
                {"type": "straight", "length_m": 200.0},
                quarter,
            ]
        )
        assert len(detect_corners(track)) == 4
        assert len(detect_corners(track, CornerDetection(minimum_angle_deg=4.0))) == 6

    def test_two_bends_of_one_direction(self) -> None:
        """A short straight between two arcs belongs to one corner, a longer one separates two."""

        def corners(gap: float) -> int:
            half = {"type": "corner", "radius_m": 60.0, "angle_deg": 90.0}
            track = stadium(
                segments=[
                    {"type": "straight", "length_m": 300.0},
                    half,
                    {"type": "straight", "length_m": gap},
                    half,
                    {"type": "straight", "length_m": 300.0},
                    half,
                    {"type": "straight", "length_m": gap},
                    half,
                ]
            )
            return len(detect_corners(track))

        assert corners(5.0) == 2
        assert corners(60.0) == 4

    @pytest.mark.parametrize("name", list_tracks())
    def test_measurement_noise_does_not_change_the_number_of_corners(self, name: str) -> None:
        mesh = load_track(name).mesh(10.0)
        rng = np.random.default_rng(5)
        points = np.column_stack([mesh.x_m, mesh.y_m]) + rng.normal(0, 0.05, (len(mesh.x_m), 2))
        noisy = track_from_dict(
            {"id": "noisy", "name": "Bruité", "points": points.tolist(), "points_noise_m": 0.05}
        )
        assert len(detect_corners(noisy)) == CORNERS[name]

    @pytest.mark.parametrize(
        "values",
        [{"window_m": 0}, {"split_ratio": 1.0}, {"merge_gap_m": -1}, {"minimum_angle_deg": 0}],
    )
    def test_invalid_criteria(self, values: dict[str, float]) -> None:
        with pytest.raises(ConfigurationError):
            CornerDetection(**values)


class TestDescription:
    def test_a_track_without_description_has_three_equal_sectors(self) -> None:
        layout = track_layout(stadium())
        assert (layout.sectors_origin, layout.corners_origin) == ("equal", "detected")
        assert layout.sector_ends_m == pytest.approx([layout.length_m * i / 3 for i in (1, 2, 3)])
        assert len(track_layout(stadium(), sectors=7).sectors) == 7

    def test_a_described_track(self) -> None:
        marks = [corner_mark(name="Nord"), corner_mark(id="b", start_m=780, apex_m=880, end_m=970)]
        layout = track_layout(stadium(sectors_m=[200, 600], corners=marks))
        assert layout.sector_ends_m == (200, 600, layout.length_m)
        assert (layout.sectors_origin, layout.corners_origin) == ("track", "track")
        first, second = layout.corners
        assert (first.name, first.start_m, first.apex_m, first.end_m) == ("Nord", 280, 390, 500)
        assert second.name == "Virage b"
        assert first.direction == "left"
        assert first.radius_m == pytest.approx(60, rel=0.01)
        assert [zone.name for zone in layout.zones()] == ["T1", "T1-T2", "T2", "T2-T1"]
        assert layout.sector_at(200.0).number == 2
        assert layout.sector_at(layout.length_m).number == 1

    def test_linked_corners_leave_no_straight(self) -> None:
        marks = [corner_mark(end_m=780), corner_mark(id="b", start_m=780, apex_m=880, end_m=970)]
        names = [zone.name for zone in track_layout(stadium(corners=marks)).zones()]
        assert names == ["T1", "T2", "T2-T1"]

    def test_plain_values_and_back(self) -> None:
        for name in list_tracks():
            layout = track_layout(load_track(name))
            assert TrackLayout.from_dict(layout.to_dict()) == layout

    @pytest.mark.parametrize(
        ("values", "message"),
        [
            ({"sectors_m": []}, "liste non vide"),
            ({"sectors_m": 300}, "liste non vide"),
            ({"sectors_m": [300, 300]}, "dupliquée"),
            ({"sectors_m": [600, 300]}, "croissantes"),
            ({"sectors_m": [0, 300]}, "sectors_m"),
            ({"sectors_m": [300, 5000]}, "sectors_m"),
            ({"sectors_m": [300, "ici"]}, "sectors_m"),
            ({"sectors_m": [300, float("nan")]}, "sectors_m"),
            ({"corners": []}, "liste non vide"),
            ({"corners": [{"id": "a"}]}, "corners"),
            ({"corners": [corner_mark(rayon=3)]}, "rayon"),
            ({"corners": [corner_mark(end_m=390)]}, "dans cet ordre"),
            ({"corners": [corner_mark(apex_m=600)]}, "dans cet ordre"),
            ({"corners": [corner_mark(end_m=-3)]}, "end_m"),
            ({"corners": [corner_mark(), corner_mark()]}, "dupliqué"),
            ({"corners": [corner_mark(), corner_mark(id="b", start_m=450)]}, "dans cet ordre"),
            (
                {
                    "corners": [
                        corner_mark(),
                        corner_mark(id="b", start_m=450, apex_m=600, end_m=700),
                    ]
                },
                "chevauchent",
            ),
            ({"format_version": "2.0.0"}, "version de circuit inconnue"),
        ],
    )
    def test_invalid_descriptions(self, values: dict[str, Any], message: str) -> None:
        with pytest.raises(ConfigurationError, match=message):
            stadium(**values)

    def test_a_description_changes_neither_the_lap_nor_its_identifier(self) -> None:
        car = load_vehicle("club_sport")
        marks = [corner_mark()]
        plain = simulate_lap(car, stadium())
        described = simulate_lap(
            car, stadium(sectors_m=[200, 600], corners=marks, format_version="1.1.0")
        )
        assert described.lap_time_s == plain.lap_time_s
        assert described.simulation_id == plain.simulation_id


class TestExactTimes:
    def test_constant_acceleration_between_two_samples(self) -> None:
        """From rest at 2 m/s²: the position x is reached after √x seconds."""
        time = np.array([0.0, 3.0, 5.0, 10.0])
        trace = build_trace(
            "essai", {"time_s": time, "track_distance_m": time**2, "speed_mps": 2.0 * time}
        )
        position = np.linspace(0.0, 100.0, 301)
        assert trace.time_at(position) == pytest.approx(np.sqrt(position), abs=1e-12)
        assert trace.speed_at(position) == pytest.approx(2.0 * np.sqrt(position), abs=1e-12)

    @pytest.mark.parametrize("name", list_tracks())
    @pytest.mark.parametrize("vehicle", ["club_sport", "prototype"])
    def test_sectors_and_zones_add_up_to_the_lap(
        self, bundled_lap: Callable[..., LapResult], vehicle: str, name: str
    ) -> None:
        lap = bundled_lap(vehicle, name)
        trace = lap_trace(lap)
        layout = lap.layout
        assert layout is not None
        for count in (None, 1, 2, 7, 50):
            sectors = track_layout(load_track(name), count).sectors
            total = sum(trace.duration(((s.start_m, s.end_m),)) for s in sectors)
            assert total == pytest.approx(lap.lap_time_s, abs=1e-9)
        total = sum(trace.duration(zone.intervals) for zone in layout.zones())
        assert total == pytest.approx(lap.lap_time_s, abs=1e-9)
        # Corners alone are not the lap.
        corners = [zone for zone in layout.zones() if zone.kind == "corner"]
        assert sum(trace.duration(zone.intervals) for zone in corners) < 0.8 * lap.lap_time_s

    def test_a_boundary_between_two_samples_does_not_depend_on_the_mesh(
        self, bundled_lap: Callable[..., LapResult]
    ) -> None:
        lap = bundled_lap("touring_race", "technical")
        trace = lap_trace(lap)
        coarse = dataclasses.replace(
            trace,
            position_m=trace.position_m[[0, *range(1, len(trace.position_m) - 1, 2), -1]],
            time_s=trace.time_s[[0, *range(1, len(trace.time_s) - 1, 2), -1]],
            speed_mps=trace.speed_mps[[0, *range(1, len(trace.speed_mps) - 1, 2), -1]],
            lateral_offset_m=None,
            channels={},
        )
        positions = np.array([809.3, 1345.7])
        assert coarse.time_at(positions) == pytest.approx(trace.time_at(positions), abs=5e-4)

    @pytest.mark.parametrize("name", list_tracks())
    def test_driven_laps(self, name: str) -> None:
        session = simulate_session(
            load_vehicle("touring_race"), load_track(name), load_driver("attacker"), 2, seed=1
        )
        assert session.layout is not None
        assert len(session.sector_ends_m) == 3
        for lap in session.laps:
            assert lap.lap_time_s is not None
            assert sum(lap.sector_times_s) == pytest.approx(lap.lap_time_s, abs=1e-9)
            assert sum(lap.zone_times_s) == pytest.approx(lap.lap_time_s, abs=1e-9)
            # The timing lines of the loop agree with the telemetry of the lap.
            trace = session.trace(lap.number)
            durations = [trace.duration(zone.intervals) for zone in session.layout.zones()]
            assert durations == pytest.approx(lap.zone_times_s, abs=2e-3)

    def test_an_empty_or_unordered_position_is_not_a_lap(self) -> None:
        data = {
            "time_s": np.array([0.0, 1.0]),
            "track_distance_m": np.array([0.0, 0.0]),
            "speed_mps": np.array([1.0, 1.0]),
        }
        with pytest.raises(ConfigurationError, match="tour complet"):
            build_trace("vide", data)
