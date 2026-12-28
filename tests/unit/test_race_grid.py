"""Starting grid and reactions to the signal."""

from __future__ import annotations

import dataclasses
from itertools import combinations, pairwise

import numpy as np
import pytest

from chrono import RaceSimulation, load_driver, load_track, load_vehicle
from chrono.core.errors import ConfigurationError
from chrono.racing import GridSettings, RaceSettings
from chrono.racing.footprint import Boxes, separation
from chrono.racing.grid import MINIMUM_CLEARANCE_M, GridSlot, build_grid
from chrono.racing.lines import PathGeometry
from chrono.racing.start import SHORTEST_REACTION_S, reaction_time
from chrono.vehicles import Body

TRACKS = ("technical", "fast", "oval")
CARS = [load_vehicle(name).body for name in ("touring_race", "prototype", "club_sport")]
BODIES = [body for body in CARS if body is not None]


@pytest.fixture(scope="module")
def geometries() -> dict[str, PathGeometry]:
    return {name: PathGeometry(load_track(name), 1.0) for name in TRACKS}


def smallest_gap(slots: tuple[GridSlot, ...], bodies: list[Body]) -> float:
    boxes = [
        Boxes(
            np.array(slot.x_m),
            np.array(slot.y_m),
            np.array(slot.heading_rad),
            np.array(0.5 * body.length_m),
            np.array(0.5 * body.width_m),
        )
        for slot, body in zip(slots, bodies, strict=True)
    ]
    return min(float(separation(a, b)) for a, b in combinations(boxes, 2))


@pytest.mark.parametrize("name", TRACKS)
@pytest.mark.parametrize("count", [2, 4, 10, 20])
def test_a_grid(geometries: dict[str, PathGeometry], name: str, count: int) -> None:
    geometry, track = geometries[name], load_track(name)
    bodies = [BODIES[k % len(BODIES)] for k in range(count)]
    slots = build_grid(geometry, bodies)
    assert [slot.position for slot in slots] == list(range(1, count + 1))
    assert [slot.row for slot in slots] == [k // 2 + 1 for k in range(count)]
    assert [slot.side for slot in slots] == [("left", "right")[k % 2] for k in range(count)]
    assert smallest_gap(slots, bodies) >= MINIMUM_CLEARANCE_M
    # The whole of every car is behind the start line, and on the track.
    assert slots[0].distance_m + 0.5 * bodies[0].length_m == pytest.approx(-1.0)
    assert all(b.distance_m < a.distance_m for a, b in pairwise(slots))
    left, right = track.widths(np.array([slot.distance_m % track.length_m for slot in slots]))
    for slot, body, a, b in zip(slots, bodies, left, right, strict=True):
        half = 0.5 * body.width_m
        assert -b <= slot.lateral_m - half <= slot.lateral_m + half <= a
        # Along the track: the direction of the car is the one of the axis at its place.
        x, y, heading = geometry.place(np.array([slot.distance_m]), np.array([slot.lateral_m]))
        assert (slot.x_m, slot.y_m, slot.heading_rad) == (x[0], y[0], heading[0])


@pytest.mark.parametrize("seed", range(8))
def test_a_grid_that_is_accepted_is_always_safe(
    geometries: dict[str, PathGeometry], seed: int
) -> None:
    """Whatever the settings, the cars do not overlap: otherwise the grid is refused."""
    generator = np.random.default_rng(seed)
    accepted = 0
    for _ in range(40):
        bodies = [
            Body(float(length), float(width))
            for length, width in zip(
                generator.uniform(3.0, 5.5, 12), generator.uniform(1.5, 2.1, 12), strict=True
            )
        ]
        settings = GridSettings(
            spacing_m=float(generator.uniform(2.0, 12.0)),
            first_slot_m=float(generator.uniform(0.0, 5.0)),
            columns=int(generator.integers(1, 3)),
            lateral_m=float(generator.uniform(0.5, 4.5)) if generator.random() < 0.5 else None,
            pole_side="left" if generator.random() < 0.5 else "right",
        )
        try:
            slots = build_grid(geometries["technical"], bodies, settings)
        except ConfigurationError as error:
            assert "grille impossible" in str(error)
            continue
        accepted += 1
        assert smallest_gap(slots, bodies) >= MINIMUM_CLEARANCE_M
    assert 0 < accepted < 40


def test_the_settings_of_the_grid(geometries: dict[str, PathGeometry]) -> None:
    geometry = geometries["technical"]
    one = build_grid(geometry, BODIES, GridSettings(columns=1))
    assert [(slot.row, slot.side, slot.lateral_m) for slot in one] == [
        (1, "middle", 0.0),
        (2, "middle", 0.0),
        (3, "middle", 0.0),
    ]
    other = build_grid(geometry, BODIES, GridSettings(pole_side="right", lateral_m=2.0))
    assert [slot.lateral_m for slot in other] == [-2.0, 2.0, -2.0]


@pytest.mark.parametrize(
    ("settings", "count", "message"),
    [
        (GridSettings(spacing_m=3.0, columns=1), 2, "0.5 m"),
        (GridSettings(spacing_m=1.0), 4, "entre les positions"),
        (GridSettings(lateral_m=4.5), 2, "bord de la piste"),
        (GridSettings(spacing_m=100.0), 20, "occupent"),
        (GridSettings(), 0, "au moins une voiture"),
    ],
)
def test_impossible_grids(
    geometries: dict[str, PathGeometry], settings: GridSettings, count: int, message: str
) -> None:
    with pytest.raises(ConfigurationError, match=message):
        build_grid(geometries["technical"], [BODIES[0]] * count, settings)


def test_a_grid_of_two_columns_needs_some_width(geometries: dict[str, PathGeometry]) -> None:
    with pytest.raises(ConfigurationError, match="columns: 1"):
        build_grid(geometries["technical"], [Body(4.6, 4.0)] * 2)


@pytest.mark.parametrize(
    "values",
    [
        {"spacing_m": 0.0},
        {"first_slot_m": -1.0},
        {"columns": 3},
        {"pole_side": "middle"},
        {"lateral_m": -1.0},
    ],
)
def test_wrong_settings(values: dict[str, object]) -> None:
    with pytest.raises(ConfigurationError, match=r"grid\."):
        GridSettings(**values)  # type: ignore[arg-type]


def test_the_positions_given_by_the_user() -> None:
    race = RaceSimulation("technical", 1, settings=RaceSettings(grid=GridSettings(columns=1)))
    for number, place in ((4, 3), (9, 1), (2, 2)):
        race.add_entry("touring_race", "racer_steady", number, grid=place)
    assert [entry.number for entry in race.starters()] == [9, 2, 4]
    race.add_entry("touring_race", "racer_steady", 5)
    with pytest.raises(ConfigurationError, match="toutes les voitures"):
        race.grid()
    race = RaceSimulation("technical", 1)
    for number in (1, 2):
        race.add_entry("touring_race", "racer_steady", number, grid=1)
    with pytest.raises(ConfigurationError, match="même position"):
        race.grid()


# Reactions ----------------------------------------------------------------------------------------


def test_the_reactions_are_drawn_around_the_one_of_the_driver() -> None:
    driver = load_driver("racer_steady")
    times = np.array([reaction_time(driver, seed) for seed in range(2000)])
    craft = driver.craft
    assert times.mean() == pytest.approx(craft.start_reaction_s, abs=0.1 * craft.start_variation_s)
    assert times.std() == pytest.approx(craft.start_variation_s, rel=0.1)
    # The same seed gives the same reaction, and nobody guesses the signal.
    assert reaction_time(driver, 7) == times[7]
    assert times.min() >= SHORTEST_REACTION_S
    quick = dataclasses.replace(
        driver,
        race=dataclasses.replace(craft, start_reaction_s=0.15, start_variation_s=0.2),
    )
    assert min(reaction_time(quick, seed) for seed in range(200)) == SHORTEST_REACTION_S
