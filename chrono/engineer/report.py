"""Structure of an engineer report, and its JSON and Markdown forms.

A sentence never holds a number of its own: :class:`Book` writes it from a template without any
digit, and the numbers come from registered measures. Each sentence therefore knows its measures and
the diagnostics that it speaks of, and the report can be checked line by line.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from chrono._version import ANALYSIS_FORMAT_VERSION, __version__
from chrono.core.errors import ExportError
from chrono.diagnostics.findings import Finding, Irregularity, Pattern
from chrono.diagnostics.wording import EVIDENCE, RELIABILITY, number

#: What a statement can rely on besides the measures.
Item = Finding | Pattern | Irregularity | dict[str, Any]


class Certainty(StrEnum):
    """What a sentence is worth."""

    #: Measured or computed, and repeated if it speaks of a habit.
    ESTABLISHED = "established"
    #: Measured, but the cause or the repetition is not proved.
    UNCERTAIN = "uncertain"
    #: Something to try.
    HYPOTHESIS = "hypothesis"
    #: Data missing, incompatible, or too few.
    MISSING = "missing"


CERTAINTY = {
    Certainty.ESTABLISHED: "établi",
    Certainty.UNCERTAIN: "incertain",
    Certainty.HYPOTHESIS: "à tester",
    Certainty.MISSING: "données insuffisantes",
}


class Verdict(StrEnum):
    """What the report can say of a session."""

    PROBLEMS = "problems"
    NO_PROBLEM = "no_problem"
    INSUFFICIENT = "insufficient_evidence"


VERDICT = {
    Verdict.PROBLEMS: "pertes localisées et répétées",
    Verdict.NO_PROBLEM: "aucun problème justifié par les mesures",
    Verdict.INSUFFICIENT: "preuves insuffisantes",
}


@dataclass(frozen=True, slots=True)
class Measure:
    """One value of the report, where it comes from, and how it is written."""

    id: str
    label: str
    value: float
    unit: str
    text: str
    #: Identifier of the session, and place of the value in the exported results.
    session: str | None
    source: str


@dataclass(frozen=True, slots=True)
class Source:
    """A diagnostic quoted by the report under a short identifier."""

    ref: str
    kind: str
    session: str | None
    #: What the laps were compared with.
    reference: str
    item: Item

    def to_dict(self) -> dict[str, Any]:
        item = self.item if isinstance(self.item, dict) else self.item.to_dict()
        return {
            "ref": self.ref,
            "type": self.kind,
            "session": self.session,
            "reference": self.reference,
            "content": item,
        }


@dataclass(frozen=True, slots=True)
class Statement:
    """One sentence, with everything that it relies on."""

    text: str
    certainty: Certainty
    measures: tuple[str, ...]
    sources: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Section:
    id: str
    title: str
    statements: tuple[Statement, ...]


@dataclass(frozen=True, slots=True)
class Conclusion:
    """Verdict on one session, and why."""

    session: str | None
    label: str
    verdict: Verdict
    reason: Statement


class Book:
    """Registers the measures and the diagnostics, and writes the sentences that use them."""

    def __init__(self) -> None:
        self.measures: list[Measure] = []
        self.sources: list[Source] = []
        self._known: dict[tuple[str | None, str], Measure] = {}

    def measure(
        self,
        label: str,
        value: float,
        unit: str,
        source: str,
        session: str | None = None,
        text: str | None = None,
    ) -> Measure:
        """Register a value once: the same source of the same session gives the same measure."""
        key = (session, source)
        if key not in self._known:
            self._known[key] = Measure(
                id=f"M{len(self.measures) + 1:03d}",
                label=label,
                value=value,
                unit=unit,
                text=number(value, unit) if text is None else text,
                session=session,
                source=source,
            )
            self.measures.append(self._known[key])
        return self._known[key]

    def source(
        self, kind: str, letter: str, session: str | None, reference: str, item: Item
    ) -> str:
        """Register a diagnostic and return its short identifier."""
        rank = sum(other.ref.startswith(letter) for other in self.sources) + 1
        self.sources.append(Source(f"{letter}{rank:03d}", kind, session, reference, item))
        return self.sources[-1].ref

    @staticmethod
    def say(
        template: str,
        certainty: Certainty = Certainty.ESTABLISHED,
        about: Iterable[str] = (),
        **values: Any,
    ) -> Statement:
        """Write one sentence. ``values`` are measures, or names such as the one of a corner."""
        if any(character.isdigit() for character in template):
            raise ValueError(f"nombre sans mesure dans la phrase : {template}")
        used = [value.id for value in values.values() if isinstance(value, Measure)]
        shown = {
            name: value.text if isinstance(value, Measure) else value
            for name, value in values.items()
        }
        return Statement(
            text=template.format(**shown),
            certainty=certainty,
            measures=tuple(dict.fromkeys(used)),
            sources=tuple(dict.fromkeys(about)),
        )


@dataclass(frozen=True, eq=False)
class EngineerReport:
    """Report on one or several sessions."""

    sessions: tuple[dict[str, Any], ...]
    conclusions: tuple[Conclusion, ...]
    sections: tuple[Section, ...]
    measures: tuple[Measure, ...]
    sources: tuple[Source, ...]
    #: Confidence, thresholds and methods used.
    parameters: dict[str, Any]
    warnings: tuple[str, ...]

    def section(self, name: str) -> Section:
        return next(section for section in self.sections if section.id == name)

    def measure(self, name: str) -> Measure:
        return next(measure for measure in self.measures if measure.id == name)

    def source(self, ref: str) -> Source:
        return next(source for source in self.sources if source.ref == ref)

    def summary(self) -> dict[str, Any]:
        """Content of ``report.json``."""
        return {
            "format": "chrono-engineer-report",
            "version": ANALYSIS_FORMAT_VERSION,
            "chrono_version": __version__,
            "language": "fr",
            "sessions": list(self.sessions),
            "conclusions": [dataclasses.asdict(item) for item in self.conclusions],
            "sections": [dataclasses.asdict(item) for item in self.sections],
            "measures": [dataclasses.asdict(item) for item in self.measures],
            "diagnostics": [item.to_dict() for item in self.sources],
            "parameters": self.parameters,
            "warnings": list(self.warnings),
        }

    def markdown(self) -> str:
        """Readable report. The numbers between brackets lead to the tables at the end."""
        lines = ["# Rapport d'ingénieur", ""]
        for item in self.conclusions:
            verdict = f"**{item.label}** : {VERDICT[item.verdict]}."
            lines.append(f"- {verdict} {_line(item.reason)}")
        for section in self.sections:
            lines += ["", f"## {section.title}", ""]
            lines += [f"- {_line(statement)}" for statement in section.statements]
        if self.warnings:
            lines += ["", "## Avertissements", ""]
            lines += [f"- {text[:1].upper()}{text[1:]}." for text in self.warnings]
        lines += [
            "",
            "## Mesures citées",
            "",
            "| Id | Mesure | Valeur | Source |",
            "|---|---|---|---|",
        ]
        lines += [f"| {m.id} | {m.label} | {m.text} | `{m.source}` |" for m in self.measures]
        if self.sources:
            lines += ["", "## Diagnostics cités", ""]
            lines += ["| Id | Identifiant | Référence | Nature de la preuve | Fiabilité |"]
            lines += ["|---|---|---|---|---|"]
            lines += [_row(source) for source in self.sources]
        lines += ["", f"Produit par CHRONO {__version__}, sans modèle de langage.", ""]
        return "\n".join(lines)

    def export(self, directory: str | Path) -> Path:
        """Write ``report.json`` and ``report.md``."""
        directory = Path(directory)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.summary(), ensure_ascii=False, indent=2, allow_nan=False)
            (directory / "report.json").write_text(text + "\n", encoding="utf-8", newline="\n")
            (directory / "report.md").write_text(self.markdown(), encoding="utf-8", newline="\n")
        except OSError as error:
            raise ExportError(f"export impossible dans {directory} : {error}") from error
        return directory


def _line(statement: Statement) -> str:
    mark = (
        ""
        if statement.certainty is Certainty.ESTABLISHED
        else f" *({CERTAINTY[statement.certainty]})*"
    )
    refs = ", ".join((*statement.measures, *statement.sources))
    return f"{statement.text}{mark}" + (f" [{refs}]" if refs else "")


def _row(source: Source) -> str:
    item = source.item
    if isinstance(item, Finding):
        cells = (item.id, source.reference, EVIDENCE[item.evidence], RELIABILITY[item.reliability])
    elif isinstance(item, Pattern):
        cells = (item.id, source.reference, "regroupement", RELIABILITY[item.reliability])
    elif isinstance(item, Irregularity):
        cells = (item.id, "aucune", "dispersion mesurée", "écart type au-dessus du seuil")
    else:
        proved = "intervalle hors de zéro" if item["significant"] else "preuves insuffisantes"
        cells = (item["id"], source.reference, "simulation contrefactuelle", proved)
    return f"| {source.ref} | " + " | ".join(cells) + " |"
