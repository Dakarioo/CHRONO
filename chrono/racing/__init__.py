"""Races: grid, standing start, traffic, wakes, overtaking, classification and events.

>>> from chrono import RaceSimulation
>>> race = RaceSimulation(track="technical", laps=2, seed=42)
>>> entry = race.add_entry(car="touring_race", driver="racer_steady", number=7)
>>> entry = race.add_entry(car="prototype", driver="racer_bold", number=12)
>>> result = race.run()  # doctest: +SKIP
>>> result.classification, result.events  # doctest: +SKIP

This layer uses the engine, the drivers and the common clock of the other packages. It adds what
links the cars, and nothing of it comes back into them.
"""

from chrono.racing.classification import Classified, RaceRules, RaceStatus, Standing
from chrono.racing.config import list_races, load_race, race_from_dict
from chrono.racing.context import LapKind, LapTraffic
from chrono.racing.control import Span, SpanKind
from chrono.racing.events import EventType, RaceEvent
from chrono.racing.export import RACE_CHANNELS, RaceExport, read_race
from chrono.racing.grid import GridSettings, GridSlot
from chrono.racing.monitor import Contact
from chrono.racing.overtaking import Attempt, Outcome
from chrono.racing.race import RaceEntry, RaceSimulation
from chrono.racing.results import RaceResult
from chrono.racing.settings import RaceSettings
from chrono.racing.slipstream import Slipstream

__all__ = [
    "RACE_CHANNELS",
    "Attempt",
    "Classified",
    "Contact",
    "EventType",
    "GridSettings",
    "GridSlot",
    "LapKind",
    "LapTraffic",
    "Outcome",
    "RaceEntry",
    "RaceEvent",
    "RaceExport",
    "RaceResult",
    "RaceRules",
    "RaceSettings",
    "RaceSimulation",
    "RaceStatus",
    "Slipstream",
    "Span",
    "SpanKind",
    "Standing",
    "list_races",
    "load_race",
    "race_from_dict",
    "read_race",
]
