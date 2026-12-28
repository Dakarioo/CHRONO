"""Analytic engine behind the report: load, check, measure, diagnose, rank, conclude, propose.

No language model: each sentence is a template filled with measures. When the laps do not allow a
conclusion, the report says so instead of giving one.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from chrono.analysis.counterfactual import CounterfactualAnalysis, CounterfactualEffect
from chrono.analysis.session import (
    SessionAnalysis,
    SessionData,
    SessionGap,
    analyze_session,
    compare_sessions,
    session_data,
)
from chrono.analysis.statistics import CONFIDENCE, Interval
from chrono.core.errors import ConfigurationError
from chrono.diagnostics.diagnose import METHOD, Diagnosis, diagnose_session
from chrono.diagnostics.findings import Evidence, Finding, Irregularity, Pattern, Reliability
from chrono.diagnostics.rules import INFLUENCED, FindingKind
from chrono.diagnostics.thresholds import DiagnosticThresholds
from chrono.diagnostics.wording import number
from chrono.drivers.session import SessionResult
from chrono.engineer.report import (
    Book,
    Certainty,
    Conclusion,
    EngineerReport,
    Measure,
    Section,
    Statement,
    Verdict,
)

AnySession = SessionData | SessionResult | str | Path
MOST_SECTORS = 3
MOST_CORNERS = 3
MOST_LOSSES = 5
MOST_EXPERIMENTS = 5
_TITLES = (
    ("session", "Résumé de session"),
    ("performance", "Performances générales"),
    ("drivers", "Écarts entre pilotes"),
    ("sectors", "Secteurs importants"),
    ("corners", "Virages problématiques"),
    ("losses", "Principales pertes"),
    ("causes", "Causes détectées"),
    ("uncertain", "Causes incertaines"),
    ("recommendations", "Recommandations"),
    ("experiments", "Expériences à réaliser"),
)


@dataclass(eq=False)
class _Session:
    """Everything known of one session while the report is written."""

    label: str
    data: SessionData
    analysis: SessionAnalysis
    diagnosis: Diagnosis | None
    #: Why there is no diagnosis.
    refusal: str
    counterfactual: CounterfactualAnalysis | None
    setup: tuple[Finding, ...]
    #: Short identifiers of the diagnostics, by their own identifier.
    refs: dict[str, str] = field(default_factory=dict)

    @property
    def run(self) -> str | None:
        return self.data.context.run_id

    @property
    def verdict(self) -> Verdict:
        if self.diagnosis is None or not self.diagnosis.laps:
            return Verdict.INSUFFICIENT
        items: tuple[Finding | Pattern, ...] = (
            *self.diagnosis.findings,
            *self.diagnosis.patterns,
        )
        if any(item.reliability is Reliability.REPEATED for item in items):
            return Verdict.PROBLEMS
        enough = len(self.diagnosis.laps) >= self.diagnosis.thresholds.minimum_laps
        return Verdict.NO_PROBLEM if enough and not items else Verdict.INSUFFICIENT


def engineer_report(
    sessions: AnySession | Sequence[AnySession],
    *,
    reference: str = "engine",
    diagnoses: Sequence[Diagnosis] = (),
    counterfactuals: Sequence[CounterfactualAnalysis] = (),
    setup: Sequence[Finding] = (),
    thresholds: DiagnosticThresholds | None = None,
    level: float = CONFIDENCE,
) -> EngineerReport:
    """Write the report of one session, or of several drivers on the same track.

    ``diagnoses``, ``counterfactuals`` and the ``setup`` findings are matched with the sessions by
    their identifier. Missing diagnoses are computed against ``reference`` (``"engine"``,
    ``"best"`` or ``"median"``), the other two are optional.
    """
    several: list[AnySession] = (
        [sessions]
        if isinstance(sessions, SessionData | SessionResult | str | Path)
        else list(sessions)
    )
    if not several:
        raise ConfigurationError("rapport d'ingénieur : au moins une session est nécessaire")
    thresholds = thresholds or DiagnosticThresholds()
    book, warnings = Book(), []
    everyone: list[_Session] = []
    for item in several:
        data = session_data(item)
        run = data.context.run_id
        used = reference
        if reference == "engine" and data.engine is None:
            used = "best"
            warnings.append(
                f"{data.label} : tour du moteur absent de l'export, meilleur tour pris en référence"
            )
        counterfactual = next((c for c in counterfactuals if c.session_id == run), None)
        diagnosis, refusal = next((d for d in diagnoses if d.context.run_id == run), None), ""
        if diagnosis is None:
            try:
                diagnosis = diagnose_session(
                    data, used, thresholds=thresholds, counterfactual=counterfactual, level=level
                )
            except ConfigurationError as error:
                refusal = str(error)
        analysis = analyze_session(data, used, level=level)
        entry = _Session(
            label=data.label,
            data=data,
            analysis=analysis,
            diagnosis=diagnosis,
            refusal=refusal,
            counterfactual=counterfactual,
            setup=tuple(f for f in setup if f.run_id == run),
        )
        everyone.append(entry)
    for entry, label in zip(everyone, _labels(everyone), strict=True):
        entry.label = label
        _register(book, entry)
        analysis, diagnosis, counterfactual = entry.analysis, entry.diagnosis, entry.counterfactual
        texts = (*analysis.warnings, *(diagnosis.notes if diagnosis else ()))
        texts += diagnosis.warnings if diagnosis else ()
        texts += counterfactual.warnings if counterfactual else ()
        warnings += [f"{entry.label} : {text}" for text in texts]

    gaps = _gaps(everyone, warnings, level)
    conclusions = tuple(_conclusion(book, entry) for entry in everyone)
    content = {
        "session": [_summary(book, entry) for entry in everyone],
        "performance": [s for entry in everyone for s in _performance(book, entry)],
        "drivers": _drivers(book, everyone, gaps),
        "sectors": [s for entry in everyone for s in _sectors(book, entry)],
        "corners": [s for entry in everyone for s in _corners(book, entry)],
        "losses": [s for entry in everyone for s in _losses(book, entry)],
        "causes": [s for entry in everyone for s in _causes(book, entry)],
        "uncertain": [s for entry in everyone for s in _uncertain(book, entry)],
        "recommendations": [s for entry in everyone for s in _recommendations(book, entry)],
        "experiments": [s for entry in everyone for s in _experiments(book, entry)],
    }
    return EngineerReport(
        sessions=tuple(
            {"label": entry.label}
            | entry.data.context.identity()
            | {"seed": entry.data.seed, "driver_parameters": entry.data.driver}
            for entry in everyone
        ),
        conclusions=conclusions,
        sections=tuple(Section(name, title, tuple(content[name])) for name, title in _TITLES),
        measures=tuple(book.measures),
        sources=tuple(book.sources),
        parameters={
            "confidence": level,
            "reference": reference,
            "thresholds": thresholds.to_dict(),
            "diagnostics": METHOD,
            "counterfactual": [c.session_id for c in counterfactuals],
        },
        warnings=tuple(dict.fromkeys(warnings)),
    )


def format_time(seconds: float) -> str:
    """Lap time in minutes, seconds and thousandths, in French notation."""
    thousandths = round(seconds * 1000.0)
    minutes, rest = divmod(thousandths, 60_000)
    text = f"{rest // 1000:02d},{rest % 1000:03d}"
    return f"{minutes} min {text} s" if minutes else f"{text} s"


def _labels(everyone: Sequence[_Session]) -> list[str]:
    """Shortest names that tell the sessions apart: driver, then car, then a number."""
    full = [entry.data.label for entry in everyone]
    names = [str(entry.data.driver.get("name", entry.data.label)) for entry in everyone]
    if len(everyone) > 1 and len(set(names)) == len(names):
        return names
    return [
        label if full.count(label) == 1 else f"{label} ({full[: index + 1].count(label)})"
        for index, label in enumerate(full)
    ]


def _places(names: Sequence[str], count: int) -> str:
    """Names of several corners, without repeating what they have in common."""
    if len(names) == count > 1:
        return "tous les virages"
    if len(names) == 1:
        return names[0]
    first = "Virage "
    if all(name.startswith(first) for name in names):
        names = [name[len(first) :] for name in names]
        return f"virages {', '.join(names[:-1])} et {names[-1]}"
    return f"{', '.join(names[:-1])} et {names[-1]}"


def _register(book: Book, entry: _Session) -> None:
    """Give a short identifier to every diagnostic of the session."""
    diagnosis = entry.diagnosis
    if diagnosis:
        label = diagnosis.reference
        for finding in diagnosis.findings:
            entry.refs[finding.id] = book.source("finding", "D", entry.run, label, finding)
        for pattern in diagnosis.patterns:
            entry.refs[pattern.id] = book.source("pattern", "P", entry.run, label, pattern)
        for item in diagnosis.irregularities:
            entry.refs[item.id] = book.source("irregularity", "I", entry.run, label, item)
    for finding in entry.setup:
        entry.refs[finding.id] = book.source("setup", "D", entry.run, finding.reference, finding)
    if entry.counterfactual:
        for effect in entry.counterfactual.ranked():
            name = f"{entry.data.context.driver_id}/without/{effect.dimension}"
            content = dataclasses.asdict(effect) | {"id": name, "significant": effect.significant}
            entry.refs[name] = book.source(
                "counterfactual", "C", entry.run, "les mêmes tours sans cette imperfection", content
            )


# Measures -------------------------------------------------------------------------------------


def _mean_with_interval(
    book: Book,
    entry: _Session,
    label: str,
    value: float,
    interval: Interval | None,
    source: str,
    lap_time: bool = False,
) -> tuple[Measure, str, dict[str, Any]]:
    """A mean, the text of its interval, and the measures that this text needs."""

    def register(name: str, value: float, source: str) -> Measure:
        text = format_time(value) if lap_time else None
        return book.measure(name, value, "s", source, entry.run, text)

    mean = register(label, value, source)
    if interval is None:
        return mean, "", {}
    low = register(f"{label}, borne basse", interval.low, f"{source}_interval.low")
    high = register(f"{label}, borne haute", interval.high, f"{source}_interval.high")
    level = book.measure(
        "niveau des intervalles",
        interval.level,
        "%",
        "parameters.confidence",
        None,
        f"{100.0 * interval.level:g} %",
    )
    return (
        mean,
        " (intervalle de confiance à {level} : {low} à {high})",
        {"level": level, "low": low, "high": high},
    )


def _count(book: Book, entry: _Session, label: str, value: int, source: str) -> Measure:
    return book.measure(label, value, "", source, entry.run, str(value))


def _summary(book: Book, entry: _Session) -> Statement:
    data, analysis = entry.data, entry.analysis
    laps = _count(book, entry, "tours effectués", len(data.laps), "analysis.laps")
    valid = _count(book, entry, "tours valides", len(data.valid_laps), "analysis.valid_laps")
    best = analysis.best_lap
    where = f"circuit « {data.context.track_id} »"
    if best is None or best.lap_time_s is None:
        return book.say(
            "{who}, {where} : tours effectués {laps}, tours valides {valid}. "
            "Aucun temps ne compte.",
            Certainty.MISSING,
            who=entry.label,
            where=where,
            laps=laps,
            valid=valid,
        )
    return book.say(
        "{who}, {where} : tours effectués {laps}, tours valides {valid}. Meilleur tour en {time}, "
        "au tour n° {number}.",
        who=entry.label,
        where=where,
        laps=laps,
        valid=valid,
        time=book.measure(
            "meilleur tour",
            best.lap_time_s,
            "s",
            "analysis.lap_times.minimum",
            entry.run,
            format_time(best.lap_time_s),
        ),
        number=_count(book, entry, "numéro du meilleur tour", best.number, "analysis.best_lap"),
    )


def _performance(book: Book, entry: _Session) -> list[Statement]:
    analysis, who = entry.analysis, entry.label
    times = analysis.lap_times
    result = []
    if times is None:
        return [
            book.say(
                "{who} : aucun tour valide, aucune performance à décrire.",
                Certainty.MISSING,
                who=who,
            )
        ]
    mean, interval, bounds = _mean_with_interval(
        book,
        entry,
        "temps au tour moyen",
        times.mean,
        times.mean_interval,
        "analysis.lap_times.mean",
        lap_time=True,
    )
    engine = book.measure(
        "écart moyen au moteur",
        times.mean - entry.data.engine_lap_time_s,
        "s",
        "analysis.lap_times.mean - analysis.engine_lap_time_s",
        entry.run,
    )
    few = times.mean_interval is None
    result.append(
        book.say(
            "{who} : tour moyen en {mean}"
            + interval
            + ", à {engine} du tour idéal du moteur."
            + (" Trop peu de tours pour un intervalle de confiance." if few else ""),
            Certainty.UNCERTAIN if few else Certainty.ESTABLISHED,
            who=who,
            mean=mean,
            engine=engine,
            **bounds,
        )
    )
    if times.std is not None and analysis.variation is not None:
        result.append(
            book.say(
                "{who} : régularité, écart type de {std} d'un tour à l'autre, soit {share} du "
                "temps au tour.",
                who=who,
                std=book.measure(
                    "écart type des tours", times.std, "s", "analysis.lap_times.std", entry.run
                ),
                share=book.measure(
                    "coefficient de variation",
                    analysis.variation,
                    "%",
                    "analysis.coefficient_of_variation",
                    entry.run,
                    f"{100.0 * analysis.variation:.2f} %".replace(".", ","),
                ),
            )
        )
    best = analysis.theoretical_best
    if best is not None and best.gain_s > 1e-9:
        result.append(
            book.say(
                "{who} : somme des meilleurs secteurs {time}, soit {gain} de moins que le meilleur "
                "tour. Aucun tour ne l'a atteinte, et rien ne garantit que ces secteurs soient "
                "compatibles.",
                Certainty.UNCERTAIN,
                who=who,
                time=book.measure(
                    "somme des meilleurs secteurs",
                    best.time_s,
                    "s",
                    "analysis.theoretical_best.time_s",
                    entry.run,
                    format_time(best.time_s),
                ),
                gain=book.measure(
                    "écart au meilleur tour",
                    best.gain_s,
                    "s",
                    "analysis.theoretical_best.gain_s",
                    entry.run,
                ),
            )
        )
    if analysis.invalid_rate > 0.0:
        bounds_ = analysis.invalid_rate_interval
        result.append(
            book.say(
                "{who} : {rate} des tours ne comptent pas (intervalle de {low} à {high}).",
                who=who,
                rate=book.measure(
                    "part des tours non valides",
                    analysis.invalid_rate,
                    "%",
                    "analysis.invalid_rate",
                    entry.run,
                ),
                low=book.measure(
                    "part des tours non valides, borne basse",
                    bounds_.low,
                    "%",
                    "analysis.invalid_rate_interval.low",
                    entry.run,
                ),
                high=book.measure(
                    "part des tours non valides, borne haute",
                    bounds_.high,
                    "%",
                    "analysis.invalid_rate_interval.high",
                    entry.run,
                ),
            )
        )
    return result


# Drivers --------------------------------------------------------------------------------------


def _gaps(
    everyone: Sequence[_Session], warnings: list[str], level: float
) -> list[tuple[_Session, _Session, SessionGap | str]]:
    """Every session compared with the fastest on average, or the reason why it cannot be."""
    timed = [entry for entry in everyone if entry.analysis.lap_times is not None]
    if len(timed) < 2:
        return []
    fastest = min(timed, key=lambda entry: float(entry.data.lap_times_s.mean()))
    result: list[tuple[_Session, _Session, SessionGap | str]] = []
    for entry in timed:
        if entry is fastest:
            continue
        try:
            gap = compare_sessions(fastest.data, entry.data, level=level)
            warnings += [f"{entry.label} face à {fastest.label} : {text}" for text in gap.warnings]
            result.append((fastest, entry, gap))
        except ConfigurationError as error:
            result.append((fastest, entry, str(error)))
    return result


def _drivers(
    book: Book,
    everyone: Sequence[_Session],
    gaps: Sequence[tuple[_Session, _Session, SessionGap | str]],
) -> list[Statement]:
    if len(everyone) < 2:
        return [
            book.say("Une seule session : aucun écart entre pilotes à mesurer.", Certainty.MISSING)
        ]
    if not gaps:
        return [
            book.say(
                "Moins de deux sessions avec un tour valide : aucun écart entre pilotes à mesurer.",
                Certainty.MISSING,
            )
        ]
    result = []
    for fastest, entry, gap in gaps:
        if isinstance(gap, str):
            result.append(
                book.say(
                    "{who} face à {other} : comparaison refusée, données incompatibles ({why}).",
                    Certainty.MISSING,
                    who=entry.label,
                    other=fastest.label,
                    why=gap,
                )
            )
            continue
        source = f"sessions[{fastest.run}].gap"
        total, interval, bounds = _mean_with_interval(
            book,
            entry,
            f"écart moyen à {fastest.label}",
            gap.total.gap_s,
            gap.total.interval,
            f"{source}.total",
        )
        worst = max(gap.sectors, key=lambda part: part.gap_s, default=None)
        more: dict[str, Any] = {}
        text = "{who} : {total} de plus par tour que {other}" + interval + "."
        if not gap.total.reliable:
            text += " L'écart peut venir du hasard."
        elif worst is not None and worst.gap_s > 0.0:
            text += " Le secteur {sector} en porte la plus grande part ({part})."
            more = {
                "sector": worst.name,
                "part": book.measure(
                    f"écart moyen à {fastest.label} dans {worst.name}",
                    worst.gap_s,
                    "s",
                    f"{source}.{worst.name}",
                    entry.run,
                ),
            }
        certain = Certainty.ESTABLISHED if gap.total.reliable else Certainty.UNCERTAIN
        result.append(
            book.say(
                text, certain, who=entry.label, other=fastest.label, total=total, **bounds, **more
            )
        )
    return result


# Places ---------------------------------------------------------------------------------------


def _sectors(book: Book, entry: _Session) -> list[Statement]:
    """Sectors where the driver is the furthest from the reference."""
    parts = [
        (part, part.mean_gap_s)
        for part in entry.analysis.sector_statistics
        if part.mean_gap_s is not None
    ]
    if not parts:
        return [
            book.say(
                "{who} : aucun temps de secteur à comparer.", Certainty.MISSING, who=entry.label
            )
        ]
    total = math.fsum(gap for _, gap in parts)
    thresholds = entry.diagnosis.thresholds if entry.diagnosis else DiagnosticThresholds()
    threshold = thresholds.time_loss_s
    result = []
    for part, gap in sorted(parts, key=lambda item: -item[1])[:MOST_SECTORS]:
        if gap < threshold:
            break
        interval = part.times.mean_interval
        sure = interval is not None and part.reference_s is not None
        sure = sure and interval.low > part.reference_s  # type: ignore[union-attr, operator]
        source = f"analysis.sectors.{part.name}"
        result.append(
            book.say(
                "{who}, secteur {name} : {gap} de plus que la référence en moyenne, soit {share} "
                "de l'écart total."
                + (
                    "" if sure else " Trop peu de tours, ou trop variables, pour exclure le hasard."
                ),
                Certainty.ESTABLISHED if sure else Certainty.UNCERTAIN,
                who=entry.label,
                name=part.name,
                gap=book.measure(
                    f"écart moyen dans {part.name}", gap, "s", f"{source}.mean_gap_s", entry.run
                ),
                share=book.measure(
                    f"part de l'écart dans {part.name}",
                    gap / total,
                    "%",
                    f"{source}.mean_gap_s / total",
                    entry.run,
                    f"{100.0 * gap / total:.0f} %",
                ),
            )
        )
    return result or [
        book.say(
            "{who} : aucun secteur n'est plus lent que la référence de {limit} ou plus.",
            who=entry.label,
            limit=book.measure(
                "seuil de perte de temps", threshold, "s", "parameters.thresholds.time_loss_s"
            ),
        )
    ]


def _no_diagnosis(book: Book, entry: _Session) -> list[Statement]:
    return [
        book.say(
            "{who} : aucun diagnostic possible ({why}).",
            Certainty.MISSING,
            who=entry.label,
            why=entry.refusal or "aucun tour valide avec télémétrie",
        )
    ]


def _corners(book: Book, entry: _Session) -> list[Statement]:
    """Corners where the reported problems cost the most, all kinds together."""
    diagnosis = entry.diagnosis
    if diagnosis is None or not diagnosis.laps:
        return _no_diagnosis(book, entry)
    corners: dict[int, list[Finding]] = {}
    for finding in diagnosis.findings:
        if finding.corner is not None:
            corners.setdefault(finding.corner, []).append(finding)
    ranked = sorted(corners.items(), key=lambda item: -sum(f.loss_per_lap_s for f in item[1]))
    result = []
    for corner, findings in ranked[:MOST_CORNERS]:
        sure = any(finding.reliability is Reliability.REPEATED for finding in findings)
        result.append(
            book.say(
                "{who}, {name} : {loss} perdus par tour en moyenne ({what}).",
                Certainty.ESTABLISHED if sure else Certainty.UNCERTAIN,
                about=[entry.refs[finding.id] for finding in findings],
                who=entry.label,
                name=findings[0].corner_name,
                loss=book.measure(
                    f"perte moyenne au {findings[0].corner_name}",
                    math.fsum(finding.loss_per_lap_s for finding in findings),
                    "s",
                    f"diagnosis.findings[corner={corner}].loss_per_lap_s",
                    entry.run,
                ),
                what=", ".join(finding.title.lower() for finding in findings),
            )
        )
    return result or [
        book.say("{who} : aucun virage ne dépasse les seuils de détection.", who=entry.label)
    ]


# Losses and causes ----------------------------------------------------------------------------


def _problems(diagnosis: Diagnosis) -> list[Pattern | Finding]:
    """Patterns, then the findings that belong to none, the most expensive first."""
    grouped = {pattern.kind for pattern in diagnosis.patterns}
    alone = [finding for finding in diagnosis.findings if finding.kind not in grouped]
    return sorted((*diagnosis.patterns, *alone), key=lambda item: -item.loss_per_lap_s)


def _describe(book: Book, entry: _Session, item: Pattern | Finding) -> dict[str, Any]:
    """Name, place and cost of a problem."""
    layout = entry.data.layout
    if isinstance(item, Pattern):
        names = [layout.corners[c - 1].name if layout else f"virage {c}" for c in item.corners]
        where = _places(names, len(layout.corners) if layout else 0)
    else:
        where = item.corner_name
    return {
        "who": entry.label,
        "what": item.title.lower(),
        "where": where,
        "loss": book.measure(
            f"perte moyenne : {item.title.lower()} ({where})",
            item.loss_per_lap_s,
            "s",
            f"diagnosis[{item.id}].loss_per_lap_s",
            entry.run,
        ),
    }


def _refs(entry: _Session, item: Pattern | Finding) -> list[str]:
    more = [entry.refs[name] for name in item.findings] if isinstance(item, Pattern) else []
    return [entry.refs[item.id], *more]


def _losses(book: Book, entry: _Session) -> list[Statement]:
    diagnosis = entry.diagnosis
    if diagnosis is None or not diagnosis.laps:
        return _no_diagnosis(book, entry)
    who, run = entry.label, entry.run
    result = [
        book.say(
            "{who} : {gap} perdus par tour en moyenne face à la référence, dont {reported} "
            "rattachés à un problème, {occasional} à des problèmes trop rares ou trop faibles, et "
            "{unexplained} sans explication.",
            who=who,
            gap=book.measure(
                "écart moyen à la référence", diagnosis.gap_s, "s", "diagnosis.gap_s", run
            ),
            reported=book.measure(
                "part rattachée à un problème",
                diagnosis.reported_s,
                "s",
                "diagnosis.reported_s",
                run,
            ),
            occasional=book.measure(
                "part de problèmes occasionnels",
                diagnosis.occasional_s,
                "s",
                "diagnosis.occasional_s",
                run,
            ),
            unexplained=book.measure(
                "part inexpliquée", diagnosis.unexplained_s, "s", "diagnosis.unexplained_s", run
            ),
        )
    ]
    for item in _problems(diagnosis)[:MOST_LOSSES]:
        sure = item.reliability is Reliability.REPEATED
        result.append(
            book.say(
                "{who} : {what}, {loss} par tour ({where}).",
                Certainty.ESTABLISHED if sure else Certainty.UNCERTAIN,
                about=_refs(entry, item),
                **_describe(book, entry, item),
            )
        )
    return result


def _proof(entry: _Session, item: Pattern | Finding) -> tuple[bool, str]:
    """Whether the cause of a problem is established, and why."""
    if item.kind is FindingKind.NEARBY_CAR:
        return False, "une autre voiture était proche : son effet ne se sépare pas du pilotage"
    if item.kind in INFLUENCED.values():
        # Seen by the race itself: even once, chance has nothing to do with it.
        return True, "relevé par la simulation de la course : ce n'est pas une erreur de pilotage"
    if item.reliability is not Reliability.REPEATED:
        return False, "trop peu de tours, ou perte trop variable, pour exclure le hasard"
    known = entry.diagnosis.findings if entry.diagnosis else ()
    findings = [f for f in known if f.id in item.findings] if isinstance(item, Pattern) else [item]
    confirmed = dict.fromkeys(
        f"« {f.confirmation.name} »"
        for f in findings
        if f.confirmation is not None and f.confirmation.confirmed
    )
    if confirmed:
        return True, (
            f"confirmé par simulation : sans l'imperfection {' ou '.join(confirmed)}, les mêmes "
            "tours sont plus rapides ici"
        )
    if findings and all(f.evidence is Evidence.DIRECT for f in findings):
        return True, "preuve directe : la perte est l'écart de vitesse mesuré sur place"
    if any(f.confirmation is not None for f in findings):
        return False, "cause plausible, mais non confirmée par les simulations contrefactuelles"
    return False, "écart et perte au même endroit : cause plausible, non prouvée"


def _causes(book: Book, entry: _Session) -> list[Statement]:
    diagnosis = entry.diagnosis
    if diagnosis is None or not diagnosis.laps:
        return _no_diagnosis(book, entry)
    result = []
    for item in _problems(diagnosis):
        proved, why = _proof(entry, item)
        if proved:
            result.append(
                book.say(
                    "{who} : {what} ({where}), {loss} par tour. {why}.",
                    about=_refs(entry, item),
                    why=why[:1].upper() + why[1:],
                    **_describe(book, entry, item),
                )
            )
    result += _effects(book, entry)
    if not result and entry.verdict is Verdict.NO_PROBLEM:
        return [book.say("{who} : aucune perte répétée à expliquer.", who=entry.label)]
    return result or [
        book.say(
            "{who} : aucune cause établie par les mesures.", Certainty.MISSING, who=entry.label
        )
    ]


def _effects(book: Book, entry: _Session) -> list[Statement]:
    """Imperfections whose removal changes the times of the same laps beyond doubt."""
    result: list[Statement] = []
    for effect in entry.counterfactual.ranked() if entry.counterfactual else ():
        if not effect.significant or effect.gain is None:
            continue
        gain, interval, bounds = _mean_with_interval(
            book,
            entry,
            f"temps gagné sans l'imperfection : {effect.name}",
            effect.gain.mean,
            effect.gain.mean_interval,
            f"counterfactual.effects[{effect.dimension}].gain.mean",
        )
        text = "{who} : temps gagné par tour sans l'imperfection « {name} » : {gain}" + interval
        text += "." if effect.gain.mean > 0.0 else ". Un gain négatif est une perte."
        result.append(
            book.say(
                text,
                about=[_effect_ref(entry, effect)],
                who=entry.label,
                name=effect.name,
                gain=gain,
                **bounds,
            )
        )
    return result


def _effect_ref(entry: _Session, effect: CounterfactualEffect) -> str:
    return entry.refs[f"{entry.data.context.driver_id}/without/{effect.dimension}"]


def _doubtful_effects(book: Book, entry: _Session) -> list[Statement]:
    """The other imperfections, in one sentence."""
    known = entry.counterfactual.ranked() if entry.counterfactual else ()
    effects = [item for item in known if not item.significant and item.gain is not None]
    if not effects:
        return []
    values: dict[str, Any] = {}
    parts = []
    for index, effect in enumerate(effects):
        key = "abcdefghij"[index]
        values[key] = effect.name
        values[f"gain_{key}"] = book.measure(
            f"temps gagné sans l'imperfection : {effect.name}",
            effect.gain.mean if effect.gain else 0.0,
            "s",
            f"counterfactual.effects[{effect.dimension}].gain.mean",
            entry.run,
        )
        parts.append(f"{{{key}}} ({{gain_{key}}})")
    return [
        book.say(
            "{who} : effet non distinct du hasard, ou mesuré sur trop peu de tours valides, pour "
            "ces imperfections : " + ", ".join(parts) + ".",
            Certainty.UNCERTAIN,
            about=[_effect_ref(entry, effect) for effect in effects],
            who=entry.label,
            **values,
        )
    ]


def _uncertain(book: Book, entry: _Session) -> list[Statement]:
    diagnosis = entry.diagnosis
    if diagnosis is None or not diagnosis.laps:
        return _no_diagnosis(book, entry)
    result = []
    for item in _problems(diagnosis):
        proved, why = _proof(entry, item)
        if not proved:
            result.append(
                book.say(
                    "{who} : {what} ({where}), {loss} par tour. {why}.",
                    Certainty.UNCERTAIN,
                    about=_refs(entry, item),
                    why=why[:1].upper() + why[1:],
                    **_describe(book, entry, item),
                )
            )
    for irregular in diagnosis.irregularities:
        result.append(_irregular(book, entry, irregular))
    result += _doubtful_effects(book, entry)
    residual = entry.counterfactual.residual_s if entry.counterfactual else None
    if residual is not None and abs(residual) >= diagnosis.thresholds.time_loss_s:
        result.append(
            book.say(
                "{who} : les effets des imperfections ne s'additionnent pas. Il reste {residual} "
                "par tour qu'aucune ne porte seule.",
                Certainty.UNCERTAIN,
                who=entry.label,
                residual=book.measure(
                    "résidu des effets contrefactuels",
                    residual,
                    "s",
                    "counterfactual.residual_s",
                    entry.run,
                ),
            )
        )
    if abs(diagnosis.unexplained_s) >= diagnosis.thresholds.time_loss_s:
        result.append(
            book.say(
                "{who} : {unexplained} par tour qu'aucune règle n'explique."
                + (
                    " Négatif : du temps est gagné ailleurs." if diagnosis.unexplained_s < 0 else ""
                ),
                Certainty.UNCERTAIN,
                who=entry.label,
                unexplained=book.measure(
                    "part inexpliquée",
                    diagnosis.unexplained_s,
                    "s",
                    "diagnosis.unexplained_s",
                    entry.run,
                ),
            )
        )
    return result or [book.say("{who} : aucune.", who=entry.label)]


def _irregular(book: Book, entry: _Session, item: Irregularity) -> Statement:
    values: dict[str, Any] = {
        "who": entry.label,
        "what": item.title.lower(),
        "spread": book.measure(
            f"écart type dans un même virage : {item.name}",
            item.spread,
            item.unit,
            f"diagnosis[{item.id}].spread",
            entry.run,
            number(item.spread, item.unit).replace("%", "points"),
        ),
    }
    text = "{who} : {what}, écart type de {spread} dans un même virage. "
    text += (
        "Son coût n'est pas mesurable par la télémétrie seule."
        if item.confirmation is None
        else "Son effet est donné par les simulations contrefactuelles."
    )
    return book.say(text, Certainty.UNCERTAIN, about=[entry.refs[item.id]], **values)


# What to do -----------------------------------------------------------------------------------


def _recommendations(book: Book, entry: _Session) -> list[Statement]:
    """What to work on, in order. Nothing here promises a gain."""
    diagnosis = entry.diagnosis
    result = []
    if entry.verdict is Verdict.INSUFFICIENT:
        result.append(
            book.say(
                "{who} : enregistrer d'abord au moins {laps} tours valides avec leur télémétrie. "
                "Aucune consigne de pilotage ne se justifie avant.",
                Certainty.MISSING,
                who=entry.label,
                laps=_needed(book, entry),
            )
        )
    kept = [
        item
        for item in (_problems(diagnosis) if diagnosis else ())
        if item.reliability is Reliability.REPEATED
        and (not isinstance(item, Finding) or item.correctable)
        and any(
            finding.correctable
            for finding in (diagnosis.findings if diagnosis else ())
            if finding.id == item.id or (isinstance(item, Pattern) and finding.id in item.findings)
        )
    ]
    for rank, item in enumerate(kept):
        proved, _ = _proof(entry, item)
        first = "travailler d'abord" if rank == 0 else "puis"
        result.append(
            book.say(
                "{who} : {first} ce point : {what} ({where}), {loss} par tour en jeu au plus."
                + ("" if proved else " Vérifier la cause avant de changer le pilotage."),
                Certainty.HYPOTHESIS,
                about=_refs(entry, item),
                first=first,
                **_describe(book, entry, item),
            )
        )
    for finding in entry.setup:
        variable = finding.observations[0].label
        result.append(
            book.say(
                "{who} : essayer un autre réglage, {what}. Le moteur gagne {loss} par tour, pour "
                "un pilote parfait.",
                Certainty.HYPOTHESIS,
                about=[entry.refs[finding.id]],
                who=entry.label,
                what=variable,
                loss=book.measure(
                    f"gain calculé : {variable}",
                    finding.loss_s,
                    "s",
                    f"setup[{finding.id}].loss_s",
                    entry.run,
                ),
            )
        )
    return result or [_nothing(book, entry, "aucune recommandation")]


def _nothing(book: Book, entry: _Session, what: str) -> Statement:
    return book.say(
        "{who} : {what}, aucun problème n'est justifié par les mesures.",
        Certainty.ESTABLISHED if entry.verdict is Verdict.NO_PROBLEM else Certainty.MISSING,
        who=entry.label,
        what=what,
    )


def _experiments(book: Book, entry: _Session) -> list[Statement]:
    """One trial for each kind of problem, where it costs the most."""
    diagnosis = entry.diagnosis
    findings = [
        finding
        for finding in (*(diagnosis.findings if diagnosis else ()), *entry.setup)
        if finding.reliability in (Reliability.REPEATED, Reliability.COMPUTED)
    ]
    first: dict[str, Finding] = {}
    for finding in findings:
        first.setdefault(finding.id if finding.corner is None else finding.kind.value, finding)
    result = []
    for finding in list(first.values())[:MOST_EXPERIMENTS]:
        trial = finding.experiment
        if trial is None:
            continue
        values: dict[str, Any] = {"who": entry.label, "name": finding.corner_name}
        text = "{who}, {name} : {text}" if finding.corner_name else "{who} : {text}"
        values["text"] = trial.text
        start = book.measure(
            f"début de la zone, {finding.id}",
            trial.start_m,
            "m",
            f"diagnosis[{finding.id}].experiment.start_m",
            entry.run,
        )
        end = book.measure(
            f"fin de la zone, {finding.id}",
            trial.end_m,
            "m",
            f"diagnosis[{finding.id}].experiment.end_m",
            entry.run,
        )
        text += " Mesurer : {what}, de {start} à {end}."
        values |= {"what": trial.measure, "start": start, "end": end}
        if trial.laps_needed is not None:
            text += " Prévoir {laps} tours valides par série pour distinguer l'effet du hasard."
            values["laps"] = _count(
                book,
                entry,
                f"tours par série, {finding.id}",
                trial.laps_needed,
                f"diagnosis[{finding.id}].experiment.laps_needed",
            )
        result.append(
            book.say(text, Certainty.HYPOTHESIS, about=[entry.refs[finding.id]], **values)
        )
    return result or [_nothing(book, entry, "aucune expérience")]


def _conclusion(book: Book, entry: _Session) -> Conclusion:
    diagnosis, verdict = entry.diagnosis, entry.verdict
    about: list[str] = []
    values: dict[str, Any] = {}
    certainty = Certainty.MISSING
    if diagnosis is None or not diagnosis.laps:
        text = "Cause : {why}."
        values["why"] = entry.refusal or "aucun tour valide avec télémétrie"
    elif verdict is Verdict.PROBLEMS:
        main = next(p for p in _problems(diagnosis) if p.reliability is Reliability.REPEATED)
        text = "Le plus coûteux : {what}, {loss} par tour ({where})."
        values, about = _describe(book, entry, main), _refs(entry, main)
        certainty = Certainty.ESTABLISHED
    elif verdict is Verdict.NO_PROBLEM:
        text = "Écart moyen à la référence de {gap}, sans problème localisé au-dessus des seuils."
        values["gap"] = book.measure(
            "écart moyen à la référence", diagnosis.gap_s, "s", "diagnosis.gap_s", entry.run
        )
        certainty = Certainty.ESTABLISHED
    elif diagnosis.findings or diagnosis.patterns:
        text = "Des pertes apparaissent, mais les tours ne permettent pas d'exclure le hasard."
        about = [entry.refs[item.id] for item in diagnosis.findings]
    else:
        text = "Tours analysés : {laps}, au moins {needed} nécessaires pour conclure."
        values["laps"] = _count(
            book, entry, "tours analysés", len(diagnosis.laps), "diagnosis.laps"
        )
        values["needed"] = _needed(book, entry)
    return Conclusion(entry.run, entry.label, verdict, book.say(text, certainty, about, **values))


def _needed(book: Book, entry: _Session) -> Measure:
    thresholds = entry.diagnosis.thresholds if entry.diagnosis else DiagnosticThresholds()
    return _count(
        book,
        entry,
        "tours nécessaires à un diagnostic",
        thresholds.minimum_laps,
        "parameters.thresholds.minimum_laps",
    )
