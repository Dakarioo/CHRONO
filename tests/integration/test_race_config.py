"""Race files, in YAML or JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from chrono import RaceResult, RaceSimulation, list_races, load_race
from chrono.core.errors import ConfigurationError
from chrono.racing import race_from_dict

EXAMPLE = Path(__file__).parents[2] / "examples" / "races" / "lake_duel.yaml"
ENTRY = {"number": 1, "car": "club_sport", "driver": "racer_steady"}


def test_the_races_of_chrono() -> None:
    names = list_races()
    assert names == ["full_race", "overtake", "queue", "sprint", "standing_start"]
    sizes = {name: (len(load_race(name).entries), load_race(name).laps) for name in names}
    assert sizes["full_race"] == (20, 10)
    assert sizes["sprint"] == (8, 5)
    for name in names:
        race = load_race(name)
        assert len(race.grid()) == len(race.entries)
        assert race.name


def test_the_example() -> None:
    race = load_race(EXAMPLE)
    assert race.track.id == "named_corners"
    assert [entry.vehicle.id for entry in race.entries][2] == "hill_climb"
    assert race.entries[2].driver.name == "Invité"
    assert race.settings.grid.pole_side == "right"
    assert race.settings.sampling_s == 0.2
    assert [entry.number for entry in race.starters()] == [7, 12, 31]
    # What the result keeps does not need the files any more.
    assert race_from_dict(json.loads(json.dumps(race.to_dict()))).race_id == race.race_id


def test_yaml_or_json(tmp_path: Path) -> None:
    data = {"track": "oval", "laps": 1, "entries": [ENTRY, ENTRY | {"number": 2}]}
    (tmp_path / "a.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "a.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    one, two = load_race(tmp_path / "a.json"), load_race(tmp_path / "a.yaml")
    assert one.race_id == two.race_id
    direct = RaceSimulation("oval", 1)
    direct.add_entry("club_sport", "racer_steady", 1)
    direct.add_entry("club_sport", "racer_steady", 2)
    assert direct.race_id == one.race_id


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"laps": 0}, "laps"),
        ({"laps": "3"}, "laps"),
        ({"seed": -1}, "seed"),
        ({"weather": "rain"}, "weather"),
        ({"entries": []}, "liste non vide"),
        ({"entries": {}}, "liste non vide"),
        ({"entries": [ENTRY, ENTRY]}, "numéro"),
        ({"entries": [{"number": 1, "car": "club_sport"}]}, "driver"),
        ({"entries": [ENTRY | {"car": "spaceship"}]}, "spaceship"),
        ({"entries": [ENTRY | {"car": 3}]}, "identifiant, fichier ou définition"),
        ({"entries": [ENTRY | {"starts": "no"}]}, "vrai ou faux"),
        ({"entries": [ENTRY | {"retires_after": -1.0}]}, "retires_after"),
        ({"entries": [ENTRY | {"grid": 0}]}, "grid"),
        ({"settings": {"grid": {"columns": 5}}}, "columns"),
        ({"settings": {"slipstream": {"reduction": 1.5}}}, "reduction"),
        ({"settings": {"slipstream": {"wings": 2}}}, "wings"),
        ({"settings": {"collisions": True}}, "collisions"),
        ({"settings": []}, "settings"),
        ({"environment": {"temperature_c": 20}}, "temperature_c"),
        ({"simulation": {"step_m": -1}}, "step_m"),
    ],
)
def test_mistakes_are_explained(changes: dict[str, Any], message: str, tmp_path: Path) -> None:
    data = {"track": "oval", "laps": 1, "entries": [ENTRY]} | changes
    path = tmp_path / "race.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigurationError, match=message) as caught:
        load_race(path)
    assert "race.json" in str(caught.value)


def test_a_race_that_does_not_exist() -> None:
    with pytest.raises(ConfigurationError, match="grand_prix"):
        load_race("grand_prix")


@pytest.mark.xdist_group("race")
def test_the_configuration_kept_with_the_result(race: RaceResult) -> None:
    kept = race.config
    assert kept["entries"][5]["retires_after"] == 1.6
    assert kept["entries"][6]["starts"] is False
    assert kept["track"]["segments"]
    assert kept["name"] == "Course de test"
