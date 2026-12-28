"""From laps to findings.

Each lap is compared with the reference corner by corner, and the rules of
:mod:`~chrono.diagnostics.rules` are applied to each lap separately: a mistake made once in five
laps is not hidden by an average. The findings of the same kind in the same corner are then grouped,
and their loss is averaged over all the laps, with a confidence interval.

What is reported, what happens too rarely, and what no rule explains add up to the mean gap. The
last part is given as it is.
"""

from __future__ import annotations

import csv
import dataclasses
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from chrono._version import ANALYSIS_FORMAT_VERSION, __version__
from chrono.analysis.corners import (
    CornerCriteria,
    CornerMetrics,
    Phase,
    PhaseName,
    corner_metrics,
    phase_partition,
)
from chrono.analysis.counterfactual import CounterfactualAnalysis
from chrono.analysis.influence import Influences
from chrono.analysis.laps import AnyLap, rank_of
from chrono.analysis.session import REFERENCES, SessionData, session_data
from chrono.analysis.statistics import CONFIDENCE, Interval, mean_interval
from chrono.core.errors import ConfigurationError, ExportError
from chrono.diagnostics.findings import (
    Confirmation,
    Evidence,
    Experiment,
    Finding,
    Irregularity,
    Observation,
    Pattern,
    Reliability,
)
from chrono.diagnostics.rules import (
    CornerGap,
    FindingKind,
    LapFinding,
    attribute,
    classify,
    corner_gap,
)
from chrono.diagnostics.thresholds import DiagnosticThresholds
from chrono.diagnostics.wording import WORDINGS, number, statement
from chrono.drivers.session import SessionResult
from chrono.telemetry.comparison import check_comparable
from chrono.telemetry.trace import LapContext, LapTrace, lap_trace
from chrono.tracks.layout import TrackCorner, TrackLayout

METHOD = (
    "écarts mesurés virage par virage entre chaque tour et la référence, à la même position le "
    "long de l'axe, puis règles à seuils (docs/DIAGNOSTICS.md)"
)
#: Imperfections whose removal can confirm a finding.
CAUSES: Mapping[FindingKind, tuple[str, ...]] = {
    FindingKind.EARLY_BRAKING: ("braking_point",),
    FindingKind.LATE_BRAKING: ("braking_point", "mistakes", "variability"),
    FindingKind.LONG_BRAKING: ("commands", "braking_point"),
    FindingKind.SLOW_ENTRY: ("aimed_grip", "braking_point"),
    FindingKind.UNUSED_GRIP: ("aimed_grip", "variability"),
    FindingKind.LOW_MINIMUM_SPEED: ("aimed_grip", "variability", "commands"),
    FindingKind.UNFAVOURABLE_LINE: ("lateral", "variability", "commands"),
    FindingKind.MISSED_APEX: ("lateral", "variability", "commands"),
    FindingKind.POOR_EXIT: ("aimed_grip", "commands"),
    FindingKind.LATE_ACCELERATION: ("commands", "reaction"),
    FindingKind.SLOW_ACCELERATION: ("commands", "aimed_grip"),
}
#: Name of each observation: label, unit, field of the metrics.
_OBSERVED: Mapping[str, tuple[str, str]] = {
    "braking_point": ("point de freinage", "m"),
    "braking_duration": ("durée du freinage", "s"),
    "entry_speed": ("vitesse d'entrée", "m/s"),
    "minimum_speed": ("vitesse minimale", "m/s"),
    "exit_speed": ("vitesse de sortie", "m/s"),
    "top_speed": ("vitesse en bout de ligne droite", "m/s"),
    "acceleration_point": ("point de réaccélération", "m"),
    "apex_offset": ("position à la corde", "m"),
    "grip_usage": ("adhérence utilisée à la corde", "%"),
    "path_curvature": ("courbure suivie à la corde", "1/m"),
    "power_limited": ("part de l'accélération limitée par le moteur", "%"),
    "traction_limited": ("part de l'accélération limitée par les pneus", "%"),
}
_COLUMNS = (
    "id",
    "kind",
    "corner",
    "sector",
    "start_m",
    "end_m",
    "loss_per_lap_s",
    "low_s",
    "high_s",
    "loss_s",
    "laps",
    "laps_analysed",
    "evidence",
    "reliability",
    "confirmed",
)
#: Smallest difference worth a mention, by field of the thresholds.
_WORTH: Mapping[str, str] = {
    "braking_point": "braking_shift_m",
    "braking_duration": "braking_duration_s",
    "acceleration_point": "acceleration_shift_m",
    "apex_offset": "apex_offset_m",
    "grip_usage": "grip_usage",
    "entry_speed": "speed_mps",
    "minimum_speed": "speed_mps",
    "exit_speed": "speed_mps",
    "top_speed": "speed_mps",
}
#: Dispersions looked at: imperfection behind them, title, unit, threshold.
_IRREGULAR: Mapping[str, tuple[str, str, str, str]] = {
    "braking_point": (
        "braking_point",
        "Point de freinage irrégulier",
        "m",
        "braking_spread_m",
    ),
    "grip_usage": ("variability", "Adhérence utilisée irrégulière", "%", "grip_spread"),
    "apex_offset": ("lateral", "Trajectoire irrégulière", "m", "apex_spread_m"),
}
#: Two-sided risk of 5 % and power of 80 %.
_DETECTION = 1.96 + 0.8416
_MOST_LAPS = 500


@dataclass(frozen=True, eq=False)
class Diagnosis:
    """Problems found in one or several laps of a driver, the first to treat first."""

    context: LapContext
    #: What the laps are compared with.
    reference: str
    reference_s: float
    laps: tuple[int, ...]
    findings: tuple[Finding, ...]
    patterns: tuple[Pattern, ...]
    #: What the driver does not repeat from lap to lap. Its cost is not part of the sums below.
    irregularities: tuple[Irregularity, ...]
    #: Mean gap to the reference per lap, and its parts. They add up.
    gap_s: float
    reported_s: float
    #: Problems too rare, or too small on average, to be reported.
    occasional_s: float
    #: What no rule explains: small losses, gains, and corners without any clear sign.
    unexplained_s: float
    #: Corners where the laps are faster than the reference on average, with the time gained.
    gains: tuple[tuple[int, float], ...]
    thresholds: DiagnosticThresholds
    #: What the telemetry does not allow to check.
    notes: tuple[str, ...]
    warnings: tuple[str, ...] = field(default=())

    @property
    def reliable(self) -> tuple[Finding, ...]:
        """Findings that the number of laps supports."""
        kept = (Reliability.REPEATED, Reliability.COMPUTED)
        return tuple(item for item in self.findings if item.reliability in kept)

    def summary(self) -> dict[str, Any]:
        """Content of ``diagnosis.json``."""
        return {
            "format": "chrono-diagnosis",
            "version": ANALYSIS_FORMAT_VERSION,
            "chrono_version": __version__,
            "session": self.context.identity(),
            "reference": {"label": self.reference, "lap_time_s": self.reference_s},
            "laps": list(self.laps),
            "method": METHOD,
            "thresholds": self.thresholds.to_dict(),
            "gap_s": self.gap_s,
            "reported_s": self.reported_s,
            "occasional_s": self.occasional_s,
            "unexplained_s": self.unexplained_s,
            "gains": [{"corner": corner, "gain_s": gain} for corner, gain in self.gains],
            "patterns": [item.to_dict() for item in self.patterns],
            "irregularities": [item.to_dict() for item in self.irregularities],
            "findings": [item.to_dict() for item in self.findings],
            "notes": list(self.notes),
            "warnings": list(self.warnings),
        }

    def export(self, directory: str | Path) -> Path:
        """Write ``diagnosis.json`` and ``findings.csv``."""
        directory = Path(directory)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            (directory / "diagnosis.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            with (directory / "findings.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(_COLUMNS)
                for item in self.findings:
                    low, high = (
                        (f"{item.interval.low:.6f}", f"{item.interval.high:.6f}")
                        if item.interval
                        else ("", "")
                    )
                    writer.writerow(
                        [
                            item.id,
                            item.kind.value,
                            item.corner or "",
                            item.sector or "",
                            f"{item.start_m:.2f}",
                            f"{item.end_m:.2f}",
                            f"{item.loss_per_lap_s:.6f}",
                            low,
                            high,
                            f"{item.loss_s:.6f}",
                            len(item.laps),
                            item.laps_analysed,
                            item.evidence.value,
                            item.reliability.value,
                            "" if item.confirmation is None else int(item.confirmation.confirmed),
                        ]
                    )
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def diagnose_performance(
    reference: AnyLap,
    target: AnyLap,
    *,
    layout: TrackLayout | None = None,
    thresholds: DiagnosticThresholds | None = None,
    criteria: CornerCriteria | None = None,
) -> Diagnosis:
    """Explain the gap of one lap to another. True of these two laps only."""
    first, second = (
        lap if isinstance(lap, LapTrace) else lap_trace(lap) for lap in (reference, target)
    )
    return _diagnose(
        first,
        [second],
        first.label,
        second.context,
        layout or second.context.layout or first.context.layout,
        thresholds or DiagnosticThresholds(),
        criteria or CornerCriteria(),
        None,
        CONFIDENCE,
    )


def diagnose_session(
    session: SessionData | SessionResult | str | Path,
    reference: str | int | LapTrace = "engine",
    *,
    thresholds: DiagnosticThresholds | None = None,
    criteria: CornerCriteria | None = None,
    counterfactual: CounterfactualAnalysis | None = None,
    level: float = CONFIDENCE,
) -> Diagnosis:
    """Find the problems of a driver over the valid laps of a session.

    ``reference`` is ``"engine"``, ``"best"``, ``"median"``, the number of a lap of the session, or
    a lap of someone else. ``counterfactual`` tells whether removing an imperfection really
    recovers the time lost.
    """
    data = session_data(session)
    chosen, label, own = _reference_trace(data, reference)
    if counterfactual is not None and counterfactual.session_id != data.context.run_id:
        raise ConfigurationError("l'analyse contrefactuelle porte sur une autre session")
    valid = [lap.number for lap in data.valid_laps if lap.number != own]
    known = [number for number in valid if data.has_trace(number)]
    diagnosis = _diagnose(
        chosen,
        [data.trace(number) for number in known],
        label,
        data.context,
        data.layout,
        thresholds or DiagnosticThresholds(),
        criteria or CornerCriteria(),
        counterfactual,
        level,
        data.influences,
    )
    if len(known) < len(valid):
        note = f"télémétrie disponible pour {len(known)} tours valides sur {len(valid)}"
        diagnosis = dataclasses.replace(diagnosis, notes=(note, *diagnosis.notes))
    return diagnosis


def _reference_trace(
    data: SessionData, reference: str | int | LapTrace
) -> tuple[LapTrace, str, int | None]:
    """Reference lap, its name, and its number if it belongs to the session."""
    if isinstance(reference, LapTrace):
        return reference, reference.label, None
    if reference == "engine":
        if data.engine is None:
            raise ConfigurationError(
                f"{data.label} : le tour du moteur n'est pas dans l'export, choisir « best »"
            )
        return data.engine, "le moteur (tour idéal)", None
    if isinstance(reference, str):
        if reference not in REFERENCES:
            raise ConfigurationError(f"référence « {reference} » inconnue")
        if not data.valid_laps:
            raise ConfigurationError(f"{data.label} : aucun tour valide")
        number = data.valid_laps[rank_of(data.lap_times_s.tolist(), reference)].number
        name = {"best": "le meilleur tour", "median": "le tour médian"}[reference]
        return data.trace(number), f"{name} (n° {number})", number
    return data.trace(reference), f"le tour n° {reference}", reference


@dataclass(frozen=True, slots=True)
class _Lap:
    """One lap seen by the rules."""

    number: int
    gap_s: float
    gaps: dict[int, CornerGap]
    metrics: tuple[CornerMetrics, ...]
    found: tuple[LapFinding, ...]
    #: Corners where another car played a part.
    influenced: frozenset[int] = frozenset()


def _diagnose(
    reference: LapTrace,
    traces: Sequence[LapTrace],
    label: str,
    context: LapContext,
    layout: TrackLayout | None,
    thresholds: DiagnosticThresholds,
    criteria: CornerCriteria,
    counterfactual: CounterfactualAnalysis | None,
    level: float,
    influences: Influences | None = None,
) -> Diagnosis:
    if layout is None:
        raise ConfigurationError(
            "virages inconnus : la télémétrie ne dit pas sur quel circuit elle a été enregistrée"
        )
    warnings = dict.fromkeys(
        text for trace in traces for text in check_comparable(reference, trace)
    )
    laps, phases, known = _measure(reference, traces, layout, thresholds, criteria, influences)
    groups: dict[tuple[int, FindingKind], list[tuple[_Lap, LapFinding]]] = {}
    for lap in laps:
        for item in lap.found:
            groups.setdefault((item.corner, item.kind), []).append((lap, item))

    findings = []
    for (corner, kind), items in groups.items():
        losses = _by_lap(laps, items)
        if not _matters(losses, len(items), thresholds):
            continue
        findings.append(
            _finding(
                layout.corners[corner - 1],
                kind,
                items,
                laps,
                losses,
                known[corner - 1],
                phases,
                layout,
                label,
                context,
                thresholds,
                counterfactual,
                level,
            )
        )
    findings.sort(key=lambda item: item.priority)
    patterns = _patterns(findings, groups, laps, context, thresholds, level)
    grouped = {item.kind for item in patterns}
    gap = float(np.mean([lap.gap_s for lap in laps])) if laps else 0.0
    # A finding that belongs to a pattern is already counted in it.
    reported = math.fsum(item.loss_per_lap_s for item in patterns) + math.fsum(
        item.loss_per_lap_s for item in findings if item.kind not in grouped
    )
    everything = math.fsum(float(_by_lap(laps, items).mean()) for items in groups.values())
    occasional = everything - reported
    gains = []
    for place in layout.corners if laps else ():
        mean = float(np.mean([lap.gaps[place.number].total_s for lap in laps]))
        if mean <= -thresholds.time_loss_s:
            gains.append((place.number, -mean))
    return Diagnosis(
        context=context,
        reference=label,
        reference_s=reference.lap_time_s,
        laps=tuple(lap.number for lap in laps),
        findings=tuple(findings),
        patterns=patterns,
        irregularities=_irregularities(laps, context, layout, thresholds, counterfactual),
        gap_s=gap,
        reported_s=reported,
        occasional_s=occasional,
        unexplained_s=gap - reported - occasional,
        gains=tuple(gains),
        thresholds=thresholds,
        notes=_notes(reference, traces, thresholds)
        + (influences.notes([lap.number for lap in laps]) if influences else ()),
        warnings=tuple(warnings),
    )


def _measure(
    reference: LapTrace,
    traces: Sequence[LapTrace],
    layout: TrackLayout,
    thresholds: DiagnosticThresholds,
    criteria: CornerCriteria,
    influences: Influences | None,
) -> tuple[list[_Lap], tuple[Phase, ...], tuple[CornerMetrics, ...]]:
    """Compare every lap with the reference, on phases common to all of them."""
    known = corner_metrics(reference, layout, criteria)
    measured = [corner_metrics(trace, layout, criteria) for trace in traces]
    phases = phase_partition(layout, [known, *measured])
    length = layout.length_m
    reference = reference.scaled(length)
    expected = [reference.duration(phase.intervals) for phase in phases]
    places: dict[int, list[tuple[float, float]]] = {c.number: [] for c in layout.corners}
    for phase in phases:
        if phase.corner:
            places[phase.corner].extend(phase.intervals)
    laps = []
    for index, (trace, metrics) in enumerate(zip(traces, measured, strict=True), start=1):
        trace = trace.scaled(length)
        key = trace.context.vehicle_key
        same_car = key is not None and key == reference.context.vehicle_key
        losses: dict[int, dict[PhaseName, float]] = {c.number: {} for c in layout.corners}
        for phase, time in zip(phases, expected, strict=True):
            if phase.corner:
                losses[phase.corner][phase.name] = trace.duration(phase.intervals) - time
        gaps = {
            a.corner: corner_gap(a, b, losses[a.corner], length, same_car)
            for a, b in zip(known, metrics, strict=True)
        }
        number = trace.context.lap or index
        causes = {
            corner: influences.cause(number, places[corner]) if influences else None
            for corner in gaps
        }
        found = tuple(
            item
            for corner, gap in gaps.items()
            for item in attribute(classify(gap, thresholds), causes[corner])
        )
        influenced = frozenset(corner for corner, cause in causes.items() if cause is not None)
        gap_s = trace.lap_time_s - reference.lap_time_s
        laps.append(_Lap(number, gap_s, gaps, metrics, found, influenced))
    return laps, phases, known


def _matters(losses: np.ndarray, count: int, thresholds: DiagnosticThresholds) -> bool:
    """Whether a problem costs enough on average and comes back often enough."""
    often = count >= thresholds.frequency * len(losses)
    return often and float(losses.mean()) >= thresholds.time_loss_s


def _by_lap(laps: Sequence[_Lap], items: Sequence[tuple[_Lap, LapFinding]]) -> np.ndarray:
    """Loss in each lap, zero where the problem does not appear."""
    losses = {id(lap): 0.0 for lap in laps}
    for lap, item in items:
        losses[id(lap)] += item.loss_s
    return np.array(list(losses.values()))


def _reliability(
    losses: np.ndarray, interval: Interval | None, thresholds: DiagnosticThresholds
) -> Reliability:
    if len(losses) == 1:
        return Reliability.SINGLE_LAP
    if len(losses) < thresholds.minimum_laps or interval is None or interval.low <= 0.0:
        return Reliability.INSUFFICIENT
    return Reliability.REPEATED


def _finding(
    corner: TrackCorner,
    kind: FindingKind,
    items: Sequence[tuple[_Lap, LapFinding]],
    laps: Sequence[_Lap],
    losses: np.ndarray,
    known: CornerMetrics,
    phases: Sequence[Phase],
    layout: TrackLayout,
    label: str,
    context: LapContext,
    thresholds: DiagnosticThresholds,
    counterfactual: CounterfactualAnalysis | None,
    level: float,
) -> Finding:
    wording = WORDINGS[kind]
    interval = mean_interval(losses, level=level)
    covered = items[0][1].phases
    window = [phase for phase in phases if phase.corner == corner.number and phase.name in covered]
    start, end = window[0].start_m, window[-1].end_m
    observations = _observations(wording.observations, items, known, corner)
    size = next((item for item in observations if item.name == wording.size), None)
    change = None if size is None or size.difference is None else abs(size.difference)
    loss = float(losses.mean())
    where = f"{corner.name} ({number(start, 'm')} à {number(end, 'm')})"
    count = f"{len(items)} tours sur {len(laps)}" if len(laps) > 1 else "ce tour"
    reliability = _reliability(losses, interval, thresholds)
    return Finding(
        id="/".join(filter(None, (context.driver_id, f"T{corner.number}", kind.value))),
        kind=kind,
        title=wording.title,
        statement=statement(where, wording.title, _telling(observations, thresholds), loss, count),
        evidence=wording.evidence,
        reliability=reliability,
        confirmation=_confirmation(kind, corner, counterfactual, layout),
        track_id=context.track_id,
        vehicle_id=context.vehicle_id,
        driver_id=context.driver_id,
        run_id=context.run_id,
        laps=tuple(lap.number for lap, _ in items),
        laps_analysed=len(laps),
        sector=layout.sector_at(corner.apex_m).number,
        corner=corner.number,
        corner_name=corner.name,
        start_m=start,
        end_m=end,
        phases=covered,
        loss_s=float(np.mean([item.loss_s for _, item in items])),
        loss_per_lap_s=loss,
        interval=interval,
        observations=observations,
        reference=label,
        method=METHOD,
        hypotheses=(wording.hypothesis,),
        limits=_limits(wording.evidence, reliability),
        correctable=wording.correctable,
        experiment=None
        if not wording.experiment
        else Experiment(
            text=wording.experiment.format(
                size=number(change, size.unit) if size is not None and change is not None else ""
            ),
            variable=wording.variable,
            change=change,
            unit=size.unit if size else "",
            measure="temps de la zone, tours valides seulement",
            start_m=start,
            end_m=end,
            laps_needed=_laps_needed(laps, covered, corner.number, loss),
        ),
    )


def _telling(
    observations: Sequence[Observation], thresholds: DiagnosticThresholds
) -> tuple[Observation, ...]:
    """The three first observations that differ visibly from the reference, one at least."""

    def visible(item: Observation) -> bool:
        if item.name in ("power_limited", "traction_limited"):
            return item.observed >= 0.2
        if item.name == "path_curvature" and item.reference and item.difference is not None:
            return abs(item.difference) >= 0.3 * thresholds.curvature * item.reference
        if item.name not in _WORTH or item.difference is None:
            return True
        return abs(item.difference) >= 0.3 * float(getattr(thresholds, _WORTH[item.name]))

    return tuple(item for item in observations if visible(item))[:3] or tuple(observations[:1])


def _limits(evidence: Evidence, reliability: Reliability) -> tuple[str, ...]:
    limits = ["valable pour cette voiture, ce circuit et cette référence"]
    if evidence is Evidence.ASSOCIATION:
        limits.append(
            "l'écart observé et la perte sont au même endroit : la cause n'est pas prouvée"
        )
    if evidence is Evidence.HYPOTHESIS:
        limits.append("aucune mesure de ces tours ne montre que l'essai proposé ferait gagner")
    if reliability is Reliability.SINGLE_LAP:
        limits.append("un seul tour : rien ne dit que le problème se répète")
    if reliability is Reliability.INSUFFICIENT:
        limits.append("trop peu de tours, ou perte trop variable, pour exclure le hasard")
    return tuple(limits)


def _laps_needed(
    laps: Sequence[_Lap], phases: tuple[PhaseName, ...], corner: int, loss: float
) -> int | None:
    if len(laps) < 3 or loss <= 0.0:
        return None
    spread = float(np.std([lap.gaps[corner].loss(phases) for lap in laps], ddof=1))
    count = math.ceil(2.0 * (_DETECTION * spread / loss) ** 2)
    return max(5, count) if count <= _MOST_LAPS else None


def _value(name: str, metrics: CornerMetrics) -> float | None:
    if name.startswith("braking"):
        if metrics.braking is None:
            return None
        return metrics.braking.start_m if name == "braking_point" else metrics.braking.duration_s
    if name == "acceleration_point":
        return metrics.acceleration_m
    field_name = {
        "entry_speed": "entry_speed_mps",
        "minimum_speed": "minimum_speed_mps",
        "exit_speed": "exit_speed_mps",
        "top_speed": "top_speed_mps",
        "apex_offset": "apex_offset_m",
        "path_curvature": "path_curvature_1pm",
    }.get(name, name)
    value = getattr(metrics, field_name)
    return None if value is None else float(value)


def _observations(
    names: Sequence[str],
    items: Sequence[tuple[_Lap, LapFinding]],
    known: CornerMetrics,
    corner: TrackCorner,
) -> tuple[Observation, ...]:
    """Average of each measure over the laps where the problem appears."""
    result = []
    for name in names:
        reference = _value(name, known)
        values = [
            value
            for lap, _ in items
            if (value := _value(name, lap.metrics[corner.number - 1])) is not None
        ]
        if not values:
            continue
        gaps = [lap.gaps[corner.number] for lap, _ in items]
        differences: list[float | None]
        if name == "braking_point":
            differences = [gap.braking_shift_m for gap in gaps]
        elif name == "acceleration_point":
            differences = [gap.acceleration_shift_m for gap in gaps]
        else:
            differences = [None if reference is None else value - reference for value in values]
        kept = [value for value in differences if value is not None]
        shift = float(np.mean(kept)) if kept else None
        # Positions are periodic: their average follows from the one of the shifts.
        periodic = name in ("braking_point", "acceleration_point")
        observed = (
            reference + shift
            if periodic and reference is not None and shift is not None
            else float(np.mean(values))
        )
        label, unit = _OBSERVED[name]
        result.append(
            Observation(
                name=name,
                label=label,
                unit=unit,
                reference=reference,
                observed=observed,
                difference=shift,
                spread=float(np.std(kept, ddof=1)) if len(kept) > 1 else None,
            )
        )
    return tuple(result)


def _confirmation(
    kind: FindingKind,
    corner: TrackCorner,
    counterfactual: CounterfactualAnalysis | None,
    layout: TrackLayout,
) -> Confirmation | None:
    """The imperfection whose removal recovers the most time around the corner."""
    if counterfactual is None or kind not in CAUSES:
        return None
    best = None
    for effect in counterfactual.effects:
        if effect.dimension not in CAUSES[kind] or not effect.present:
            continue
        gain = effect.corner_gains[layout.corners.index(corner)]
        if gain is not None and (best is None or gain.mean > best[1].mean):
            best = (effect, gain)
    if best is None:
        return None
    effect, gain = best
    interval = gain.mean_interval
    return Confirmation(
        dimension=effect.dimension,
        name=effect.name,
        gain_s=gain.mean,
        interval=interval,
        confirmed=interval is not None and interval.low > 1e-9,
    )


def _patterns(
    findings: Sequence[Finding],
    groups: Mapping[tuple[int, FindingKind], Sequence[tuple[_Lap, LapFinding]]],
    laps: Sequence[_Lap],
    context: LapContext,
    thresholds: DiagnosticThresholds,
    level: float,
) -> tuple[Pattern, ...]:
    """Problems found in at least two corners, even if none of them costs enough alone."""
    result = []
    for kind in dict.fromkeys(kind for _, kind in groups):
        items = [item for (_, other), found in groups.items() if other == kind for item in found]
        corners = sorted({item.corner for _, item in items})
        numbers = sorted({lap.number for lap, _ in items})
        losses = _by_lap(laps, items)
        if len(corners) < 2 or not _matters(losses, len(numbers), thresholds):
            continue
        interval = mean_interval(losses, level=level)
        result.append(
            Pattern(
                id="/".join(filter(None, (context.driver_id, kind.value))),
                kind=kind,
                title=WORDINGS[kind].title,
                corners=tuple(corners),
                findings=tuple(item.id for item in findings if item.kind == kind),
                laps=tuple(numbers),
                laps_analysed=len(laps),
                loss_per_lap_s=float(losses.mean()),
                interval=interval,
                reliability=_reliability(losses, interval, thresholds),
            )
        )
    return tuple(sorted(result, key=lambda item: -item.loss_per_lap_s))


def _irregularities(
    laps: Sequence[_Lap],
    context: LapContext,
    layout: TrackLayout,
    thresholds: DiagnosticThresholds,
    counterfactual: CounterfactualAnalysis | None,
) -> tuple[Irregularity, ...]:
    """What changes from lap to lap in the same corner more than its threshold."""
    if len(laps) < thresholds.minimum_laps:
        return ()
    result = []
    for name, (dimension, title, unit, limit) in _IRREGULAR.items():
        variances = []
        for corner in layout.corners:
            # What another car imposes says nothing about the regularity of the driver.
            gaps = [lap.gaps[corner.number] for lap in laps if corner.number not in lap.influenced]
            values = [
                {
                    "braking_point": gap.braking_shift_m,
                    "grip_usage": gap.grip_usage,
                    "apex_offset": gap.apex_offset_m,
                }[name]
                for gap in gaps
            ]
            kept = [value for value in values if value is not None]
            if len(kept) >= thresholds.minimum_laps:
                variances.append(float(np.var(kept, ddof=1)))
        spread = math.sqrt(float(np.mean(variances))) if variances else 0.0
        threshold = float(getattr(thresholds, limit))
        if spread < threshold:
            continue
        confirmation = _overall(counterfactual, dimension)
        size = number(spread, unit).replace("%", "points")
        cost = (
            "Son coût ne peut pas être tiré de la télémétrie seule."
            if confirmation is None
            else f"Sans cette irrégularité, les mêmes tours changent de "
            f"{number(-confirmation.gain_s, 's')} en moyenne."
        )
        result.append(
            Irregularity(
                id="/".join(filter(None, (context.driver_id, f"irregular_{name}"))),
                name=name,
                title=title,
                unit=unit,
                spread=spread,
                threshold=threshold,
                laps_analysed=len(laps),
                confirmation=confirmation,
                statement=(
                    f"{title} : écart type de {size} d'un tour à l'autre dans un même virage, sur "
                    f"{len(laps)} tours. {cost}"
                ),
            )
        )
    return tuple(result)


def _overall(counterfactual: CounterfactualAnalysis | None, dimension: str) -> Confirmation | None:
    """Effect over the whole lap of removing one imperfection."""
    if counterfactual is None:
        return None
    effect = counterfactual.effect(dimension)
    if not effect.present or effect.gain is None:
        return None
    interval = effect.gain.mean_interval
    return Confirmation(
        dimension=dimension,
        name=effect.name,
        gain_s=effect.gain.mean,
        interval=interval,
        confirmed=interval is not None and interval.low > 1e-9,
    )


def _notes(
    reference: LapTrace, traces: Sequence[LapTrace], thresholds: DiagnosticThresholds
) -> tuple[str, ...]:
    """Say what cannot be checked rather than keep silent about it."""
    if not traces:
        return ("aucun tour valide avec télémétrie : preuves insuffisantes",)
    notes = []
    everyone = (reference, *traces)
    for name, text in (
        ("effort", "forces absentes : freinages non analysés"),
        ("grip_usage", "utilisation de l'adhérence absente : marge des pneus non analysée"),
        ("path_curvature_1pm", "accélération latérale absente : trajectoire non analysée"),
        ("power_limited", "facteur limitant absent : motricité et puissance non analysées"),
    ):
        if any(name not in trace.channels for trace in everyone):
            notes.append(text)
    if any(trace.lateral_offset_m is None for trace in everyone):
        notes.append("position latérale absente : passages à la corde non analysés")
    if 1 < len(traces) < thresholds.minimum_laps:
        notes.append(f"{len(traces)} tours : trop peu pour juger de la répétition des problèmes")
    return tuple(notes)
