"""Turn the tables of the phase 03 into ``reports/benchmarks/phase_03/RESULTS.md``.

Every number of the document is read from the CSV and JSON files of the same folder.

Usage: ``uv run python scripts/phase_03_report.py``
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import driving_study_report as phase_02
from driving_study_report import Row, number, table

FOLDER = Path(__file__).parents[1] / "reports" / "benchmarks" / "phase_03"
CRITERIA = {
    "share_of_laps_not_slower_than_measured": ("Tours où le moteur n'est pas plus lent", "%", "≥"),
    "mean_lap_time_error_percent": ("Écart moyen du temps au tour", "%", "≤"),
    "median_speed_rms_mps": ("Écart quadratique de la vitesse, médiane", "m/s", "≤"),
    "corner_minimum_speed_bias_mps": ("Biais des vitesses minimales", "m/s", "≤"),
    "corner_minimum_speed_rms_mps": ("Écart quadratique des vitesses minimales", "m/s", "≤"),
    "median_braking_point_error_m": ("Erreur médiane du point de freinage", "m", "≤"),
}
SERIES = {"calibration": "pilote 1", "evaluation": "pilote 2", "virtual": "virtuel"}
PHASES = {
    "approach": "approche",
    "entry": "entrée",
    "apex": "corde",
    "exit": "sortie",
    "straight": "ligne droite",
}
METHODS = {
    "three_short_starts": "trois départs qui se partagent le budget (0.2.0)",
    "starts_in_turn": "départs successifs (0.3.0)",
    "from_curvature": "depuis la courbure minimale, 600 évaluations",
    "from_centerline": "depuis l'axe, 600 évaluations",
    "from_disturbed": "depuis une ligne perturbée, 600 évaluations",
    "coarse_then_fine": "peu de paramètres, puis tous",
}


def read(name: str) -> list[Row]:
    phase_02.FOLDER = FOLDER
    return phase_02.read(name)


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))
    return data


def mean(rows: list[Row], name: str) -> float:
    return statistics.mean(float(row[name]) for row in rows if row[name])


def external() -> list[str]:
    summary, calibration = load("external_summary"), load("external_calibration")
    laps, corners = read("external_laps"), read("external_corners")
    out = [
        "## Comparaison à une voiture réelle",
        "",
        f"Source : {calibration['source']}, licence {calibration['license']}. Méthode et lecture : "
        "[VALIDATION.md](../../../docs/VALIDATION.md#comparaison-à-des-mesures-réelles). Les "
        "critères et les paramètres ont été figés avant la prédiction du pilote 2.",
    ]
    rows = []
    for name, (label, unit, sign) in CRITERIA.items():
        item = summary["verdict"][name]
        factor = 100.0 if name.startswith("share") else 1.0
        known = factor * float(summary["calibration"][name])
        rows.append(
            [
                label,
                f"{sign} {number(str(factor * item['limit']), 0)} {unit}",
                f"{number(str(known), 2)} {unit}",
                f"{number(str(factor * item['value']), 2)} {unit}",
                "respecté" if item["passed"] else "non respecté",
            ]
        )
    out += table("Critère | Limite | Pilote 1 (calage) | Pilote 2 (prédiction) | Verdict", rows, 1)
    passed = sum(item["passed"] for item in summary["verdict"].values())
    out += [
        f"**{passed} critère sur {len(rows)} respecté.** La vitesse moyenne du pilote 1 prédit "
        f"celle du pilote 2 avec {number(str(summary['other_driver_speed_rms_mps']), 2)} m/s "
        "d'écart quadratique.",
        "",
        "Temps perdu par tour face au moteur, moyenne des tours :",
    ]
    second = [row for row in laps if row["role"] == "evaluation"]
    first = [row for row in laps if row["role"] == "calibration"]
    # The engine minus the driver: negative where the driver is slower.
    out += table(
        "Phase | Pilote 1 (s) | Pilote 2 (s)",
        [
            [name, *(number(str(-mean(g, f"{key}_delta_s")), 2) for g in (first, second))]
            for key, name in PHASES.items()
        ],
        1,
    )
    out.append("Vitesses minimales du pilote 2 par virage détecté (m/s), et erreur de freinage :")
    places: dict[int, list[Row]] = defaultdict(list)
    for row in corners:
        if row["role"] == "evaluation":
            places[int(row["corner"])].append(row)
    rows = []
    for corner, group in sorted(places.items()):
        errors = [float(row["braking_error_m"]) for row in group if row["braking_error_m"]]
        rows.append(
            [
                str(corner),
                *(
                    number(str(mean(group, f"{name}_min_mps")), 1)
                    for name in ("measured", "engine", "relief")
                ),
                number(str(statistics.median(errors)), 1, sign=True) if len(errors) > 4 else "",
            ]
        )
    out += table(
        "Virage | Mesurée | Moteur | Moteur et relief (diagnostic) | Freinage, médiane (m)",
        rows,
        1,
    )
    out.append("Effet des paramètres sur quatre tours de calage :")
    out += table(
        "Paramètre | Modification | Effet sur le temps",
        [
            [
                f"`{row['parameter']}`",
                row["change"].replace(".", ","),
                f"{number(row['effect_percent'], 2, sign=True)} %",
            ]
            for row in read("external_sensitivity")
        ],
        2,
    )
    out.append("Régularité, écarts types d'un tour à l'autre :")
    out += table(
        "Session | Tours | Temps au tour | Vitesse minimale (m/s) | Point de freinage (m)",
        [
            [
                f"{SERIES[row['session'].split()[0]]}, {' '.join(row['session'].split()[1:])}",
                row["laps"],
                f"{number(row['lap_time_std_percent'], 2)} %",
                number(row["minimum_speed_std_mps"], 2),
                number(row["braking_point_std_m"], 1),
            ]
            for row in read("external_regularity")
        ],
        1,
    )
    return out


def reserves() -> list[str]:
    out = [
        "## Réserves de la phase 02",
        "",
        "### Points mesurés",
        "",
        "Écart du temps au tour avec le circuit exact, sur `fast`, avec 5 cm de bruit. Médiane de "
        "dix tirages. « Correction » soustrait le biais estimé en simulant le bruit. Sans relevé "
        "bruité (0), l'écart ne vient que de l'espacement et du lissage.",
    ]
    groups: dict[tuple[str, str, str], dict[str, Row]] = defaultdict(dict)
    for row in read("reserve_noise"):
        key = (row["spacing_m"], row["surveys"], row["bias_correction_copies"])
        groups[key][row["vehicle"]] = row
    cars = ("club_sport", "touring_race", "prototype")
    out += table(
        "Un point tous les | Relevés | Correction | " + " | ".join(f"`{car}`" for car in cars),
        [
            [
                f"{key[0]} m",
                key[1],
                "non" if key[2] == "0" else "oui",
                *(f"{number(found[car]['median_gap_percent'], 2, sign=True)} %" for car in cars),
            ]
            for key, found in groups.items()
        ],
        3,
    )
    out.append("Effet d'une erreur de 1 % sur la courbure :")
    out += table(
        "Véhicule | Temps au tour",
        [
            [f"`{row['vehicle']}`", f"{number(row['lap_time_change_percent'], 2, sign=True)} %"]
            for row in read("reserve_curvature")
            if row["curvature_change_percent"] == "1"
        ],
        1,
    )
    out += [
        "### Recherche de trajectoire",
        "",
        "Temps sur le maillage de recherche (2 m). Budget de 300 évaluations sauf mention.",
    ]
    out += table(
        "Circuit | Véhicule | Méthode | Évaluations | Convergée | Temps (s)",
        [
            [
                row["track"],
                row["vehicle"],
                METHODS[row["method"]],
                row["evaluations"],
                "oui" if row["converged"] == "True" else "non",
                number(row["final_s"], 3),
            ]
            for row in read("reserve_search")
        ],
        3,
    )
    out.append(
        "Gradient du temps au tour, comparé à des différences finies, et son changement quand la "
        "ligne bouge de 1 cm :"
    )
    out += table(
        "Circuit | Véhicule | Point | Erreur relative médiane | Changement médian après 1 cm",
        [
            [
                row["track"],
                row["vehicle"],
                "départ" if row["place"] == "start" else "après 60 évaluations",
                f"{float(row['median_relative_error']):.0e}",
                f"{number(str(100 * float(row['median_change_after_1_cm'])), 0)} %",
            ]
            for row in read("reserve_gradient")
        ],
        3,
    )
    return out


def benchmarks() -> list[str]:
    out = [
        "## Performances",
        "",
        "Un seul processus sauf mention. Les deux versions ont été mesurées en alternance, trois "
        "fois chacune : médiane des trois médianes, et meilleur temps. D'autres programmes ont "
        "perturbé la première passe : le meilleur temps y est le moins sensible.",
    ]
    history: dict[tuple[str, str], dict[str, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for row in read("benchmark_history"):
        history[(row["operation"], row["case"])][row["chrono"]].append(row)
    versions = ("0.2.0", "0.3.0")
    out += table(
        "Opération | Cas | 0.2.0, médiane (s) | 0.3.0, médiane (s) | 0.2.0, meilleur (s) | "
        "0.3.0, meilleur (s)",
        [
            [
                operation,
                case.replace(" 0,5", " 0,5"),
                *(
                    number(str(statistics.median(float(r["median_s"]) for r in runs[v])), 3)
                    for v in versions
                ),
                *(number(str(min(float(r["minimum_s"]) for r in runs[v])), 3) for v in versions),
            ]
            for (operation, case), runs in history.items()
        ],
        2,
    )
    out += table(
        "Analyse | Cas | Médiane (s) | Mémoire (Mo)",
        [
            [
                row["operation"],
                row["case"],
                number(row["median_s"], 4 if float(row["median_s"]) < 0.01 else 3),
                number(row["peak_memory_mb"], 1),
            ]
            for row in read("benchmark_analysis")
        ],
        2,
    )
    cars: dict[str, dict[str, Row]] = defaultdict(dict)
    for row in read("benchmark_cars"):
        cars[row["case"]][row["operation"]] = row
    out.append("Deux tours de `technical` :")
    rows = []
    for case, found in cars.items():
        ready, run = found["préparation des voitures"], found["simulation de 2 tours"]
        rows.append(
            [
                case,
                number(ready["median_s"], 2),
                number(run["median_s"], 2),
                number(run["simulated_s"], 0),
                number(run["microseconds_per_car_and_step"], 1),
                number(run["peak_memory_mb"], 1),
            ]
        )
    out += table(
        "Voitures | Préparation (s) | Simulation (s) | Durée simulée (s) | µs par voiture et pas "
        "| Mémoire (Mo)",
        rows,
        1,
    )
    return out


def main() -> None:
    out = [
        "# Résultats de la phase 03",
        "",
        "Fichier produit par `scripts/phase_03_report.py` à partir des tableaux de ce dossier. Ne "
        "pas le modifier à la main. Sources : `external_validation.py`, `reserves_study.py` et "
        "`benchmark_phase_03.py`.",
        "",
        "## Configuration",
        "",
        *(f"- {key} : {value}" for key, value in load("environment").items()),
        "",
        *external(),
        *reserves(),
        *benchmarks(),
    ]
    text = "\n".join(out).replace("\n\n\n", "\n\n").rstrip("\n")
    (FOLDER / "RESULTS.md").write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
