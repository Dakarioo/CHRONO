"""What other cars may have done to a lap, as the analyses need to know it.

A driver who slows down behind another car does not make a mistake. The analyses compare laps and
cannot tell the difference: the simulation of the race, which knows, says so through this interface.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from typing import Protocol


class Influence(StrEnum):
    """Why a part of a lap does not tell what the driver does alone."""

    #: He went slower on purpose, because of a car ahead.
    TRAFFIC = "traffic"
    #: He left his line, to pass another car or to come back.
    MANOEUVRE = "manoeuvre"
    #: Another car was close, or its wake helped him: the cause cannot be told.
    UNCERTAIN = "uncertain"


class Influences(Protocol):
    """Influence of the others over a session."""

    def cause(self, lap: int, intervals: Sequence[tuple[float, float]]) -> Influence | None:
        """Main influence over parts of a lap, given by distances in metres. ``None`` if free."""

    def notes(self, laps: Sequence[int]) -> tuple[str, ...]:
        """What the reader of the analyses must know about these laps."""
