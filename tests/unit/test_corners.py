"""Measures taken in the corners, on laps whose speed is known everywhere."""

from __future__ import annotations

import dataclasses
import itertools
import math
from collections.abc import Callable

import numpy as np
import pytest

from chrono import LapResult, SessionResult, load_track
from chrono.analysis import CornerCriteria, corner_metrics, decompose, phase_partition
from chrono.core.errors import ConfigurationError
from chrono.telemetry import lap_trace
from chrono.telemetry.trace import LapTrace
from chrono.tracks import TrackLayout, track_from_dict, track_layout

STRAIGHT, RADIUS = 600.0, 60.0
FAST, SLOW, BRAKING, ACCELERATION = 60.0, 20.0, 10.0, 5.0


def stadium() -> TrackLayout:
    straight = {"type": "straight", "length_m": STRAIGHT}
    corner = {"type": "corner", "radius_m": RADIUS, "angle_deg": 180.0}
    data = {"id": "stadium", "name": "Stade", "segments": [straight, corner, straight, corner]}
    layout = track_layout(track_from_dict(data))
    assert len(layout.corners) == 2
    return layout


def lap(layout: TrackLayout, early_m: float = 0.0, slow: float = SLOW) -> LapTrace:
    """Constant speeds in the straights and corners, constant braking and acceleration.

    Speed squared is linear with the distance, as the traces assume, hence exact times.
    """
    half = 0.5 * layout.length_m
    arc = half - STRAIGHT
    down = (FAST**2 - slow**2) / (2 * BRAKING)
    up = (FAST**2 - slow**2) / (2 * ACCELERATION)
    knots = [
        (0.0, slow),
        (up, FAST),
        (STRAIGHT - down - early_m, FAST),
        (STRAIGHT - early_m, slow),
        (STRAIGHT + arc, slow),
    ]
    position = np.array([x + k * half for k in (0, 1) for x, _ in knots[:-1]] + [2 * half])
    speed = np.array([v for _ in (0, 1) for _, v in knots[:-1]] + [slow])
    # Fine sampling, with a node at each change.
    x = np.unique(np.concatenate([position, np.linspace(0.0, 2 * half, 4001)]))
    v = np.sqrt(np.interp(x, position, speed**2))
    time = np.concatenate([[0.0], np.cumsum(2 * np.diff(x) / (v[1:] + v[:-1]))])
    force = np.interp(x, 0.5 * (x[1:] + x[:-1]), np.diff(v**2) / (2 * np.diff(x)))
    return LapTrace("tour", x, time, v, np.zeros_like(x), {"effort": force / BRAKING})


def test_a_known_braking() -> None:
    layout = stadium()
    first = corner_metrics(lap(layout), layout)[0]
    down = (FAST**2 - SLOW**2) / (2 * BRAKING)
    assert first.braking is not None
    assert first.braking.start_m == pytest.approx(STRAIGHT - down, abs=1.0)
    assert first.braking.end_m == pytest.approx(STRAIGHT, abs=1.0)
    assert first.braking.duration_s == pytest.approx((FAST - SLOW) / BRAKING, abs=0.05)
    assert first.braking.start_speed_mps == pytest.approx(FAST, abs=0.2)
    assert first.entry_speed_mps == pytest.approx(SLOW, abs=0.1)
    assert first.minimum_speed_mps == pytest.approx(SLOW, abs=1e-6)
    # The car speeds up again at the end of the corner.
    arc = math.pi * RADIUS
    recovered = ((SLOW + CornerCriteria().recovery_mps) ** 2 - SLOW**2) / (2 * ACCELERATION)
    assert first.acceleration_m == pytest.approx(STRAIGHT + arc + recovered, abs=1.0)
    assert first.top_speed_mps == pytest.approx(FAST, abs=1e-6)
    assert first.apex_offset_m == 0.0
    assert (first.grip_usage, first.path_curvature_1pm, first.power_limited) == (None, None, None)


def test_an_earlier_braking_is_found_where_it_costs() -> None:
    layout = stadium()
    reference, early = lap(layout), lap(layout, early_m=20.0)
    result = decompose(reference, early, layout)
    # 20 m at the slow speed instead of the fast one, in each of the two corners.
    lost = 20.0 / SLOW - 20.0 / FAST
    assert result.lap_time_difference_s == pytest.approx(2 * lost, rel=1e-3)
    for corner in (1, 2):
        assert result.corner_delta_s(corner) == pytest.approx(lost, rel=1e-3)
        approach = [
            part
            for part in result.phases
            if (part.phase.corner, part.phase.name) == (corner, "approach")
        ]
        assert approach[0].delta_s == pytest.approx(lost, rel=1e-3)
    shifts = [
        b.braking.start_m - a.braking.start_m
        for a, b in zip(result.reference_metrics, result.other_metrics, strict=True)
        if a.braking and b.braking
    ]
    assert shifts == pytest.approx([-20.0, -20.0], abs=0.6)


def test_small_or_missing_brakings() -> None:
    layout = stadium()
    trace = lap(layout)
    none = corner_metrics(trace, layout, CornerCriteria(braking_drop_mps=45.0))
    assert [item.braking for item in none] == [None, None]
    without = dataclasses.replace(trace, channels={}, lateral_offset_m=None)
    metrics = corner_metrics(without, layout)
    assert [item.braking for item in metrics] == [None, None]
    assert [item.apex_offset_m for item in metrics] == [None, None]
    assert metrics[0].minimum_speed_mps == pytest.approx(SLOW)


def test_the_phases_cover_the_lap_once(bundled_lap: Callable[..., LapResult]) -> None:
    for track in ("oval", "technical", "fast"):
        trace = lap_trace(bundled_lap("touring_race", track))
        layout = track_layout(load_track(track))
        phases = phase_partition(layout, [corner_metrics(trace, layout)])
        spans = sorted(span for phase in phases for span in phase.intervals)
        assert spans[0][0] == 0.0
        assert spans[-1][1] == pytest.approx(layout.length_m)
        for before, after in itertools.pairwise(spans):
            assert before[1] == pytest.approx(after[0], abs=1e-6)


@pytest.mark.parametrize("track", ["oval", "technical", "fast"])
def test_the_parts_add_up_to_the_gap(
    driven: Callable[..., SessionResult], bundled_lap: Callable[..., LapResult], track: str
) -> None:
    session = driven("touring_race", track, "cautious", 2)
    lap_, engine = session.trace(1), lap_trace(bundled_lap("touring_race", track))
    one, two = decompose(engine, lap_), decompose(lap_, engine)
    gap = lap_.lap_time_s - engine.lap_time_s
    assert sum(part.delta_s for part in one.phases) == pytest.approx(gap, abs=1e-9)
    # The other way round, every part changes of sign.
    assert [part.phase for part in one.phases] == [part.phase for part in two.phases]
    for a, b in zip(one.phases, two.phases, strict=True):
        assert a.delta_s == pytest.approx(-b.delta_s, abs=1e-12)
    # A lap compared with itself loses nothing anywhere.
    assert all(part.delta_s == 0.0 for part in decompose(lap_, lap_).phases)


def test_another_track_is_refused(bundled_lap: Callable[..., LapResult]) -> None:
    trace = lap_trace(bundled_lap("touring_race", "oval"))
    with pytest.raises(ConfigurationError, match="circuit technical"):
        corner_metrics(trace, track_layout(load_track("technical")))
    unknown = dataclasses.replace(trace, context=type(trace.context)())
    with pytest.raises(ConfigurationError, match="virages inconnus"):
        decompose(unknown, unknown)


def test_a_circle_and_a_track_without_corners() -> None:
    angles = 2 * math.pi * np.arange(40) / 40
    points = [[100.0 * math.cos(a), 100.0 * math.sin(a)] for a in angles]
    layout = track_layout(track_from_dict({"id": "c", "name": "Cercle", "points": points}))
    x = np.linspace(0.0, layout.length_m, 50)
    trace = LapTrace("tour", x, x / 20.0, np.full(50, 20.0), None)
    gap = decompose(trace, trace, layout)
    assert sum(part.reference_s for part in gap.phases) == pytest.approx(layout.length_m / 20.0)
    empty = dataclasses.replace(layout, corners=())
    assert [phase.name for phase in phase_partition(empty, [])] == ["lap"]
    assert corner_metrics(trace, empty) == ()
