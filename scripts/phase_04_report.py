"""Readable tables of the phase 04, from the files of ``reports/benchmarks/phase_04``.

They come from ``benchmark_phase_04.py`` and ``race_effects_study.py``.

Usage: ``uv run python scripts/phase_04_report.py``
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from statistics import mean, median

FOLDER = Path("reports/benchmarks/phase_04")
Rows = list[dict[str, str]]
STATUS = {"finished": "terminé", "not_classified": "non classé", "retired": "abandon"}
TRACKS = {"technical": "technique", "fast": "rapide", "oval": "ovale"}


def read(name: str) -> Rows:
    with (FOLDER / f"{name}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def number(value: float | str, digits: int = 1, *, sign: bool = False) -> str:
    text = f"{float(value):{'+' if sign else ''},.{digits}f}"
    return text.replace(",", " ").replace(".", ",").replace("-", "−")


def table(header: Sequence[str], rows: Iterable[Sequence[object]], text: int = 1) -> str:
    """Markdown table. The ``text`` first columns are aligned on the left."""
    marks = ["---" if k < text else "---:" for k in range(len(header))]
    lines = [header, marks, *rows]
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines)


def groups(rows: Rows, *names: str) -> dict[tuple[str, ...], Rows]:
    result: dict[tuple[str, ...], Rows] = defaultdict(list)
    for row in rows:
        result[tuple(row[name] for name in names)].append(row)
    return result


def total(rows: Rows, name: str) -> int:
    return sum(int(row[name]) for row in rows)


def durations() -> str:
    rows = [
        [
            f"{row['cars']} × {row['laps']}",
            TRACKS[row["track"]],
            number(row["preparation_s"]),
            number(row["race_s"]),
            f"{number(row['race_min_s'])} à {number(row['race_max_s'])}",
            number(row["simulated_s"], 0),
            number(row["times_real_time"], 0),
            number(row["race_per_car_s"], 2),
            number(row["microseconds_per_car_and_step"], 0),
        ]
        for row in read("benchmark_cars")
    ]
    header = ["Voitures × tours", "Circuit", "Préparation (s)", "Course (s)", "Étendue (s)"]
    header += ["Temps simulé (s)", "Fois le temps réel", "Par voiture (s)"]
    return table([*header, "Par voiture et par pas (µs)"], rows, text=2)


def parts() -> str:
    by_part = groups(read("benchmark_parts"), "part")
    counts = list(dict.fromkeys(row["cars"] for rows in by_part.values() for row in rows))
    ordered = sorted(by_part.items(), key=lambda item: -float(item[1][-1]["share"]))
    lines = []
    for (part,), rows in ordered:
        shares = {row["cars"]: row for row in rows}
        cells = [number(100 * float(shares[n]["share"])) if n in shares else "0,0" for n in counts]
        last = shares[counts[-1]]
        lines.append([part, *cells, number(last["microseconds_per_car_and_step"], 1)])
    header = ["Part du calcul (%)", *(f"{n} voitures" for n in counts)]
    return table([*header, f"µs par voiture et par pas, {counts[-1]} voitures"], lines)


def memory() -> str:
    lines = []
    for (cars, laps), rows in groups(read("benchmark_memory"), "cars", "laps").items():
        without, with_all = rows
        lines.append(
            [
                f"{cars} × {laps}",
                number(without["libraries_mb"], 0),
                number(without["race_mb"], 0),
                number(without["race_and_export_mb"], 0),
                number(with_all["race_mb"], 0),
            ]
        )
    header = ["Voitures × tours", "Avant la course (Mo)", "Course (Mo)", "Avec l'export (Mo)"]
    return table([*header, "Course, télémétrie complète (Mo)"], lines)


def files() -> str:
    lines = [
        [
            f"`{row['positions']}`",
            number(row["positions_mb"]),
            number(row["other_files_mb"]),
            number(row["export_s"], 2),
            number(row["reading_s"], 2) if row["reading_s"] else "",
        ]
        for row in read("benchmark_files")
    ]
    header = ["Format", "Positions (Mo)", "Autres fichiers (Mo)", "Export (s)", "Relecture (s)"]
    return table(header, lines)


def dispersion() -> str:
    lines = []
    for (driver,), rows in groups(read("race_dispersion"), "driver").items():
        spread = [float(row["spread_percent"]) for row in rows]
        lines.append(
            [
                f"`{driver}`",
                number(mean(spread), 2),
                f"{number(min(spread), 2)} à {number(max(spread), 2)}",
                number(mean(float(row["lag_1_correlation"]) for row in rows), 2),
                number(mean(float(row["slower_than_engine_percent"]) for row in rows), 1),
                f"{total(rows, 'laps') - total(rows, 'valid_laps')} / {total(rows, 'laps')}",
            ]
        )
    header = ["Pilote", "Écart type (% du tour)", "Étendue, 9 cas", "Corrélation entre deux tours"]
    return table([*header, "Plus lent que le moteur (%)", "Tours non valides"], lines)


def intervals() -> str:
    found = groups(read("race_intervals"), "laps")
    lines = []
    for (laps,), rows in found.items():
        cells = []
        for keep in (
            lambda row: row["block"] == "1",
            lambda row: row["block"] == "2",
            lambda row: row["default"] == "True",
        ):
            shares = [100 * float(row["coverage"]) for row in rows if keep(row)]
            cells.append(f"{number(min(shares), 0)} à {number(max(shares), 0)}")
        lines.append([laps, *cells])
    return table(["Tours", "Sans groupes", "Groupes de deux", "Groupes par défaut"], lines)


def wake() -> tuple[str, str]:
    rows = read("race_wake")
    usual = [row for row in rows if not row["changes"]]
    first = []
    for (case,), found in groups(usual, "case").items():
        known = {row["vehicle"]: row for row in found}
        car = known["touring_race"]
        first.append(
            [
                case,
                number(100 * (1 - float(car["drag_share"])), 1),
                *(number(car[f"speed_{place}_kmh_gain"], 1, sign=True) for place in (600, 1200)),
                *(
                    number(known[name]["speed_2500_kmh_gain"], 1, sign=True)
                    for name in ("club_sport", "touring_race", "prototype")
                ),
                number(car["time_2500_gain_s"], 2, sign=True),
            ]
        )
    header = ["Place derrière la voiture", "Traînée retirée (%)", "`touring_race`, 600 m"]
    header += ["1 200 m", "`club_sport`, 2 500 m", "`touring_race`, 2 500 m"]
    header += ["`prototype`, 2 500 m", "Temps gagné, `touring_race` (s)"]
    second = []
    for (changes,), pair in groups([row for row in rows if row["changes"]], "changes").items():
        alone, behind = sorted(pair, key=lambda row: -float(row["drag_share"]))
        del changes
        second.append(
            [
                alone["case"].removesuffix(", seule"),
                number(alone["speed_2500_kmh"], 1),
                number(behind["speed_2500_kmh"], 1),
                number(behind["speed_2500_kmh_gain"], 1, sign=True),
                number(behind["time_2500_gain_s"], 2, sign=True),
            ]
        )
    names = ["`touring_race` modifiée", "Seule (km/h)", "À 5 m (km/h)", "Gain (km/h)"]
    return table(header, first), table([*names, "Temps gagné sur 2 500 m (s)"], second)


def _settings(rows: Rows, label: str) -> list[object]:
    return [
        label,
        total(rows, "success"),
        total(rows, "abandoned"),
        total(rows, "cancelled"),
        total(rows, "unfinished"),
        total(rows, "contacts"),
        number(min(float(row["closest_m"]) for row in rows), 2),
        total(rows, "safety_braking"),
        number(median(float(row["winner_s"]) for row in rows), 1),
        number(mean(float(row["moved_places"]) for row in rows), 1),
    ]


_COUNTS = [
    "Réussies",
    "Abandonnées",
    "Annulées",
    "Interrompues",
    "Contacts",
    "Plus proche (m)",
    "Freinages de sécurité",
    "Vainqueur, médiane (s)",
    "Places échangées par course",
]


def slipstream() -> str:
    lines = [
        _settings(rows, f"{number(100 * float(share), 0)} % sur {float(length):.0f} m")
        for (share, length), rows in groups(
            read("race_slipstream"), "reduction", "length_m"
        ).items()
    ]
    return table(["Traînée retirée au plus", *_COUNTS], lines)


def steps() -> str:
    lines = []
    for (period, dt), rows in groups(
        read("race_steps"), "decision_period_s", "time_step_s"
    ).items():
        label = f"{number(period, 2)} s, pas de {number(dt, 3)} s"
        lines.append(
            [*_settings(rows, label), number(sum(float(row["compute_s"]) for row in rows), 0)]
        )
    return table(["Décisions", *_COUNTS, "Calcul cumulé (s)"], lines)


def races() -> str:
    lines = []
    for row in read("race_races"):
        lines.append(
            [
                TRACKS[row["track"]],
                row["seed"],
                row["columns"],
                row["contacts"],
                number(row["closest_m"], 2),
                row["success"],
                row["braking"],
                int(row["attempts"]) - int(row["success"]),
                row["lapping_attempts"],
                row["safety_braking"],
                row["off_track"],
                row["retired"],
                row["classified"],
            ]
        )
    header = ["Circuit", "Graine", "Colonnes", "Contacts", "Plus proche (m)", "Réussites"]
    header += ["Attaques au freinage", "Échecs", "Sur des attardés", "Freinages de sécurité"]
    return table([*header, "Sorties de piste", "Abandons", "Classées"], lines)


def full() -> str:
    lines = []
    for row in read("race_full"):
        total_time = float(row["total_time_s"]) if row["total_time_s"] else None
        if total_time is None:
            gap = ""
        elif row["position"] == "1":
            gap = f"{int(total_time // 60)} min {number(total_time % 60, 3)} s"
        elif row["gap_s"]:
            gap = f"+{number(row['gap_s'], 3)} s"
        else:
            gap = f"+{row['laps_down']} tour" + ("s" if int(row["laps_down"]) > 1 else "")
        lines.append(
            [
                row["position"] or "",
                row["number"],
                f"`{row['driver']}`",
                f"`{row['vehicle']}`",
                row["grid"],
                row["laps"],
                gap,
                number(row["best_lap_s"], 3),
                row["overtakes"],
                row["lapped_cars_passed"],
                STATUS[row["status"]],
            ]
        )
    header = ["Pos.", "N°", "Pilote", "Véhicule", "Départ", "Tours", "Temps ou écart"]
    return table(
        [*header, "Meilleur tour (s)", "Dépassements", "Attardés doublés", "Statut"], lines
    )


def main() -> None:
    machine = json.loads((FOLDER / "environment.json").read_text(encoding="utf-8"))
    straight, changed = wake()
    text = f"""# Résultats de la phase 04

Fichier produit par `scripts/phase_04_report.py` à partir des tableaux de ce dossier. Ne pas le
modifier à la main. Sources : `benchmark_phase_04.py` pour les durées, `race_effects_study.py` pour
le reste.

**Aucune course réelle n'a été comparée.** Ces tableaux décrivent le modèle, pas la réalité.

## Configuration

{chr(10).join(f"- {name} : {value}" for name, value in machine.items())}

## Durées

Médiane de trois courses, une seule tâche sur la machine. Un seul cœur est utilisé. La dernière
ligne est la course fournie `full_race`.

{durations()}

## Où passe le temps

Course de 3 tours sur le circuit technique. Les chronomètres ralentissent le calcul : seules les
parts comptent.

{parts()}

## Mémoire

Plus grande mémoire du processus, bibliothèques comprises. Une course par processus.

{memory()}

## Fichiers

Course `full_race`, positions de 20 voitures toutes les 0,1 s.

{files()}

## Course de vingt voitures

Classement de `full_race`, circuit technique, 10 tours.

{full()}

## Recherche de contacts

20 voitures, 10 tours, départ de la plus lente à la plus rapide : l'ordre le plus difficile.

{races()}

## Dispersion des pilotes seuls

60 tours par cas, trois voitures et trois circuits, sans aucun trafic.

{dispersion()}

Leurs tours se ressemblent de l'un à l'autre. Un intervalle de confiance à 95 % de la moyenne la
contient donc moins souvent qu'annoncé (%, du pilote le moins bien couvert au mieux couvert) :

{intervals()}

## Aspiration en ligne droite

Départ arrêté sur une ligne droite de 3 000 m. La traînée est réduite pendant toute la ligne droite,
comme si la place derrière l'autre voiture ne changeait pas : c'est l'effet le plus grand possible,
pas celui d'une course. Vitesses en km/h.

{straight}

{changed}

## Aspiration en course

8 voitures, 4 tours, trois circuits et trois graines : 9 courses par ligne. Les places échangées
sont comptées face à la première ligne, le réglage par défaut.

{slipstream()}

## Fréquence des décisions et pas de temps

Mêmes 9 courses. La première ligne est le réglage par défaut.

{steps()}
"""
    (FOLDER / "RESULTS.md").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
