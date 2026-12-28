"""Structure of a finding: what was seen, how sure it is, and what to try."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from chrono.analysis.statistics import Interval
from chrono.diagnostics.rules import FindingKind


class Evidence(StrEnum):
    """Link between what is seen and the time lost."""

    #: The loss is the speed deficit itself, measured where it happens.
    DIRECT = "direct"
    #: The difference and the loss are in the same place; one is a plausible cause of the other.
    ASSOCIATION = "association"
    #: Something to try. Nothing in the laps shows that it would work.
    HYPOTHESIS = "hypothesis"


class Reliability(StrEnum):
    """What the number of laps allows to say."""

    #: The interval of the mean loss leaves out zero.
    REPEATED = "repeated"
    #: One lap only: true of this lap, unknown for the others.
    SINGLE_LAP = "single_lap"
    #: Too few laps, or a loss that may be due to chance.
    INSUFFICIENT = "insufficient"
    #: Computed without any random draw.
    COMPUTED = "computed"


@dataclass(frozen=True, slots=True)
class Observation:
    """One measure that supports a finding: averages over the laps concerned."""

    name: str
    label: str
    unit: str
    reference: float | None
    observed: float
    difference: float | None
    #: Standard deviation over the laps, ``None`` for a single one.
    spread: float | None = None


@dataclass(frozen=True, slots=True)
class Confirmation:
    """Result of driving the same laps without one imperfection."""

    dimension: str
    name: str
    #: Time recovered per lap around the corner.
    gain_s: float
    interval: Interval | None
    #: Whether the time recovered there is positive beyond doubt.
    confirmed: bool


@dataclass(frozen=True, slots=True)
class Experiment:
    """Something to try, and how to know whether it worked. Never a promised gain."""

    text: str
    #: What to change, by how much, from the measures of the finding.
    variable: str
    change: float | None
    unit: str
    #: What to measure, and between which positions.
    measure: str
    start_m: float
    end_m: float
    #: Laps needed in each of the two series to see an effect as large as the loss, 8 times out of
    #: 10, with a risk of 5 % of seeing one that does not exist. ``None`` if it cannot be computed.
    laps_needed: int | None


@dataclass(frozen=True, slots=True)
class Finding:
    """One problem, in one place, for one driver and one car."""

    id: str
    kind: FindingKind
    title: str
    statement: str
    evidence: Evidence
    reliability: Reliability
    #: ``None`` if no counterfactual was computed, or if none corresponds to this problem.
    confirmation: Confirmation | None
    track_id: str | None
    vehicle_id: str | None
    driver_id: str | None
    run_id: str | None
    #: Laps in which it appears, and number of laps examined.
    laps: tuple[int, ...]
    laps_analysed: int
    sector: int | None
    corner: int | None
    corner_name: str
    start_m: float
    end_m: float
    phases: tuple[str, ...]
    #: Mean loss in the laps where it appears.
    loss_s: float
    #: Mean loss over all the laps examined, with its interval.
    loss_per_lap_s: float
    interval: Interval | None
    observations: tuple[Observation, ...]
    reference: str
    method: str
    hypotheses: tuple[str, ...]
    limits: tuple[str, ...]
    #: Whether the driver, or the setup, can act on it.
    correctable: bool
    experiment: Experiment | None

    @property
    def frequency(self) -> float:
        return len(self.laps) / self.laps_analysed

    @property
    def cautious_loss_s(self) -> float:
        """Loss per lap that can be counted on: the lower end of the interval if there is one."""
        return self.loss_per_lap_s if self.interval is None else max(0.0, self.interval.low)

    @property
    def priority(self) -> tuple[int, int, float]:
        """Sorting key: reliable first, then correctable, then the most expensive."""
        order = (Reliability.REPEATED, Reliability.COMPUTED, Reliability.SINGLE_LAP)
        rank = order.index(self.reliability) if self.reliability in order else len(order)
        return rank, 0 if self.correctable else 1, -self.cautious_loss_s

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self) | {
            "frequency": self.frequency,
            "cautious_loss_s": self.cautious_loss_s,
        }


@dataclass(frozen=True, slots=True)
class Pattern:
    """The same problem in several corners: one habit rather than several accidents."""

    id: str
    kind: FindingKind
    title: str
    #: Corners where it appears at least once.
    corners: tuple[int, ...]
    #: Findings of the corners where it costs enough to be reported alone. They are part of it.
    findings: tuple[str, ...]
    laps: tuple[int, ...]
    laps_analysed: int
    #: Mean loss over all the laps examined, all these corners together.
    loss_per_lap_s: float
    interval: Interval | None
    reliability: Reliability

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass(frozen=True, slots=True)
class Irregularity:
    """Something that the driver does not repeat from one lap to the next.

    The dispersion is measured. Its cost is not: the telemetry cannot tell it from the one of the
    other defects, so it is only given by the counterfactual analysis.
    """

    id: str
    name: str
    title: str
    unit: str
    #: Typical standard deviation from lap to lap in one corner: root mean square over the corners.
    spread: float
    threshold: float
    laps_analysed: int
    #: Cost per lap measured by driving the same laps without it, if it was computed.
    confirmation: Confirmation | None
    statement: str

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)
