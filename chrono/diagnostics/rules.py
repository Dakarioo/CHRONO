"""What goes wrong in one corner of one lap, from its differences with a reference.

A single cause marks a whole corner: a car that enters too fast then turns wide, reaches a lower
speed and accelerates later. The rules follow this chain and give **one** finding for it, the first
link that the measures show, with the other differences as supporting observations. Each finding
owns a set of phases, and no phase belongs to two findings: the losses can be added up.

=======================  =========================================================================
lower speed at the apex  then, in this order: already slower at the entry of a corner taken without
                         braking (``carried_speed``), entered faster or braked later
                         (``late_braking``), used less grip (``unused_grip``), braked for longer
                         (``long_braking``), followed a tighter path (``unfavourable_line``), was
                         away from the apex of the reference (``missed_apex``), or none of them
                         (``low_minimum_speed``)
same speed at the apex   before it, ``early_braking``, ``slow_entry`` or ``long_braking``; at the
                         apex, ``unfavourable_line`` or ``missed_apex``; after it,
                         ``late_acceleration``, ``poor_exit``, or, for a car that gains less speed
                         than the reference, ``traction_limited``, ``power_limited`` or
                         ``slow_acceleration``
=======================  =========================================================================
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from chrono.analysis.corners import CornerMetrics, PhaseName
from chrono.analysis.influence import Influence
from chrono.diagnostics.thresholds import DiagnosticThresholds


class FindingKind(StrEnum):
    """Problems that the rules can recognise."""

    EARLY_BRAKING = "early_braking"
    LATE_BRAKING = "late_braking"
    LONG_BRAKING = "long_braking"
    SLOW_ENTRY = "slow_entry"
    CARRIED_SPEED = "carried_speed"
    UNUSED_GRIP = "unused_grip"
    LOW_MINIMUM_SPEED = "low_minimum_speed"
    UNFAVOURABLE_LINE = "unfavourable_line"
    MISSED_APEX = "missed_apex"
    POOR_EXIT = "poor_exit"
    LATE_ACCELERATION = "late_acceleration"
    SLOW_ACCELERATION = "slow_acceleration"
    TRACTION_LIMITED = "traction_limited"
    POWER_LIMITED = "power_limited"
    SETUP = "setup"
    #: In a race: what the other cars explain is never a mistake of the driver.
    TRAFFIC = "traffic"
    MANOEUVRE = "manoeuvre"
    NEARBY_CAR = "nearby_car"


#: Kinds of the losses that come from other cars, or may come from them.
INFLUENCED: Mapping[Influence, FindingKind] = {
    Influence.TRAFFIC: FindingKind.TRAFFIC,
    Influence.MANOEUVRE: FindingKind.MANOEUVRE,
    Influence.UNCERTAIN: FindingKind.NEARBY_CAR,
}


#: Share of the deficit at the apex already there at the entry, for a corner taken flat out.
_CARRIED_SHARE = 0.7
#: Share of the threshold on the braking point that counts as a delay when the braking is longer.
_SMALL_DELAY = 1.0 / 3.0

_WHOLE: tuple[PhaseName, ...] = ("approach", "entry", "apex", "exit", "straight")
_BEFORE: tuple[PhaseName, ...] = ("approach", "entry")
_MIDDLE: tuple[PhaseName, ...] = ("apex",)
_AFTER: tuple[PhaseName, ...] = ("exit", "straight")


@dataclass(frozen=True, slots=True)
class CornerGap:
    """Differences in one corner between one lap and the reference: lap minus reference.

    ``None`` stands for a difference that the telemetry does not allow to compute.
    """

    corner: int
    #: Time lost in each phase.
    losses_s: Mapping[PhaseName, float]
    #: Negative when the lap brakes earlier.
    braking_shift_m: float | None
    braking_duration_s: float | None
    #: The lap brakes where the reference does not.
    needless_braking: bool
    #: Both laps come from the same car with the same setup.
    same_car: bool
    #: Neither of the two laps brakes.
    flat_out: bool
    entry_speed_mps: float
    minimum_speed_mps: float
    exit_speed_mps: float
    #: At the end of the straight that follows.
    top_speed_mps: float
    acceleration_shift_m: float | None
    apex_offset_m: float | None
    grip_usage: float | None
    #: Relative difference of the mean curvature of the path in the middle of the corner.
    curvature: float | None
    #: Shares of the reacceleration of the lap limited by the engine and by the tyres.
    power_limited: float | None
    traction_limited: float | None

    @property
    def total_s(self) -> float:
        return sum(self.losses_s.values())

    def loss(self, phases: tuple[PhaseName, ...]) -> float:
        return sum(self.losses_s.get(name, 0.0) for name in phases)


@dataclass(frozen=True, slots=True)
class LapFinding:
    """One problem in one corner of one lap."""

    corner: int
    kind: FindingKind
    phases: tuple[PhaseName, ...]
    loss_s: float


def corner_gap(
    reference: CornerMetrics,
    lap: CornerMetrics,
    losses_s: Mapping[PhaseName, float],
    length_m: float,
    same_car: bool = False,
) -> CornerGap:
    """Differences between what two laps do in the same corner."""

    def shift(a: float, b: float) -> float:
        """Signed distance from a to b along the periodic lap."""
        return (b - a + 0.5 * length_m) % length_m - 0.5 * length_m

    def difference(name: str) -> float | None:
        a, b = getattr(reference, name), getattr(lap, name)
        return None if a is None or b is None else float(b - a)

    first, second = reference.braking, lap.braking
    both = first is not None and second is not None
    curvature = difference("path_curvature_1pm")
    if curvature is not None and reference.path_curvature_1pm:
        curvature /= reference.path_curvature_1pm
    return CornerGap(
        corner=reference.corner,
        losses_s=losses_s,
        braking_shift_m=shift(first.start_m, second.start_m) if first and second else None,
        braking_duration_s=second.duration_s - first.duration_s if first and second else None,
        needless_braking=first is None and second is not None,
        same_car=same_car,
        flat_out=first is None and second is None,
        entry_speed_mps=lap.entry_speed_mps - reference.entry_speed_mps,
        minimum_speed_mps=lap.minimum_speed_mps - reference.minimum_speed_mps,
        exit_speed_mps=lap.exit_speed_mps - reference.exit_speed_mps,
        top_speed_mps=lap.top_speed_mps - reference.top_speed_mps,
        # Without braking, the lowest speed of a corner taken flat out marks nothing.
        acceleration_shift_m=shift(reference.acceleration_m, lap.acceleration_m) if both else None,
        apex_offset_m=difference("apex_offset_m"),
        grip_usage=difference("grip_usage"),
        curvature=curvature,
        power_limited=lap.power_limited,
        traction_limited=lap.traction_limited,
    )


def classify(gap: CornerGap, thresholds: DiagnosticThresholds) -> tuple[LapFinding, ...]:
    """Problems of one corner. Their phases do not overlap."""
    limit = thresholds.time_loss_s

    def found(kind: FindingKind, phases: tuple[PhaseName, ...]) -> LapFinding:
        return LapFinding(gap.corner, kind, phases, gap.loss(phases))

    if gap.minimum_speed_mps <= -thresholds.speed_mps:
        if gap.total_s < limit:
            return ()
        return (found(_cause_of_low_speed(gap, thresholds), _WHOLE),)
    result = []
    if gap.loss(_BEFORE) >= limit and (kind := _before(gap, thresholds)) is not None:
        result.append(found(kind, _BEFORE))
    if gap.loss(_MIDDLE) >= limit and (kind := _line(gap, thresholds)) is not None:
        result.append(found(kind, _MIDDLE))
    if gap.loss(_AFTER) >= limit:
        result.append(found(_after(gap, thresholds), _AFTER))
    return tuple(result)


def attribute(found: tuple[LapFinding, ...], influence: Influence | None) -> tuple[LapFinding, ...]:
    """Problems of one corner once the effect of the other cars is known.

    The rules only see a difference of speed. When the simulation of the race says that another car
    was involved, the whole loss of the corner goes to it, not to the driver.
    """
    if influence is None or not found:
        return found
    phases = {name for item in found for name in item.phases}
    ordered = tuple(name for name in _WHOLE if name in phases)
    loss = sum(item.loss_s for item in found)
    return (LapFinding(found[0].corner, INFLUENCED[influence], ordered, loss),)


def _cause_of_low_speed(gap: CornerGap, thresholds: DiagnosticThresholds) -> FindingKind:
    shift, duration = gap.braking_shift_m, gap.braking_duration_s
    longer = duration is not None and duration >= thresholds.braking_duration_s
    if gap.flat_out and gap.entry_speed_mps <= _CARRIED_SHARE * gap.minimum_speed_mps:
        return FindingKind.CARRIED_SPEED
    # A small delay is enough when it makes the braking last into the corner.
    later = 0.0 if shift is None else shift / thresholds.braking_shift_m
    if later >= 1.0 or (longer and later >= _SMALL_DELAY):
        return FindingKind.LATE_BRAKING
    if gap.entry_speed_mps >= thresholds.speed_mps:
        return FindingKind.LATE_BRAKING
    if gap.grip_usage is not None and gap.grip_usage <= -thresholds.grip_usage:
        return FindingKind.UNUSED_GRIP
    if longer:
        return FindingKind.LONG_BRAKING
    return _line(gap, thresholds) or FindingKind.LOW_MINIMUM_SPEED


def _line(gap: CornerGap, thresholds: DiagnosticThresholds) -> FindingKind | None:
    if gap.curvature is not None and gap.curvature >= thresholds.curvature:
        return FindingKind.UNFAVOURABLE_LINE
    if gap.apex_offset_m is not None and abs(gap.apex_offset_m) >= thresholds.apex_offset_m:
        return FindingKind.MISSED_APEX
    return None


def _before(gap: CornerGap, thresholds: DiagnosticThresholds) -> FindingKind | None:
    shift, duration = gap.braking_shift_m, gap.braking_duration_s
    if gap.needless_braking or (shift is not None and shift <= -thresholds.braking_shift_m):
        return FindingKind.EARLY_BRAKING
    if duration is not None and duration >= thresholds.braking_duration_s:
        return FindingKind.LONG_BRAKING
    if gap.entry_speed_mps <= -thresholds.speed_mps:
        return FindingKind.SLOW_ENTRY
    return None


def _after(gap: CornerGap, thresholds: DiagnosticThresholds) -> FindingKind:
    shift = gap.acceleration_shift_m
    # With the same acceleration, a deficit of speed shrinks along the straight.
    grows = gap.top_speed_mps < gap.exit_speed_mps
    # The power cannot separate two laps of the same car.
    if grows and not gap.same_car and (gap.power_limited or 0.0) >= thresholds.limited_share:
        return FindingKind.POWER_LIMITED
    if shift is not None and shift >= thresholds.acceleration_shift_m:
        return FindingKind.LATE_ACCELERATION
    if not grows or gap.exit_speed_mps <= -thresholds.speed_mps:
        return FindingKind.POOR_EXIT
    if (gap.traction_limited or 0.0) >= thresholds.limited_share:
        return FindingKind.TRACTION_LIMITED
    return FindingKind.SLOW_ACCELERATION
