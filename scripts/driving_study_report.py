"""Turn the tables of ``driving_study.py`` into ``reports/benchmarks/phase_02/RESULTS.md``.

Every number of the document is read from the CSV files.

Usage: ``uv run python scripts/driving_study_report.py``
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Sequence
from pathlib import Path

FOLDER = Path(__file__).parents[1] / "reports" / "benchmarks" / "phase_02"
LINES = {
    "centerline": "axe",
    "minimum_curvature": "courbure minimale",
    "minimum_time": "temps minimal",
}
Row = dict[str, str]


def read(name: str) -> list[Row]:
    with (FOLDER / f"{name}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def table(header: str, rows: Iterable[Sequence[str]], text_columns: int) -> list[str]:
    """Markdown table whose first ``text_columns`` columns are aligned to the left."""
    names = header.split(" | ")
    align = ["---"] * text_columns + ["---:"] * (len(names) - text_columns)
    return ["", *("| " + " | ".join(row) + " |" for row in (names, align, *rows)), ""]


def number(value: str, digits: int, sign: bool = False) -> str:
    if value == "":
        return ""
    rounded = round(float(value), digits) + 0.0  # Without the sign of a negative zero.
    text = f"{rounded:+.{digits}f}" if sign else f"{rounded:.{digits}f}"
    return text.replace(".", ",")


def kmh(value: str) -> str:
    return number(str(3.6 * float(value)), 0)


def main() -> None:
    environment = json.loads((FOLDER / "environment.json").read_text(encoding="utf-8"))
    out = [
        "# Résultats de la phase 02",
        "",
        "Fichier produit par `scripts/driving_study_report.py` à partir des tableaux CSV de ce "
        "dossier, eux-mêmes produits par `scripts/driving_study.py`. Ne pas le modifier à la main.",
        "",
        "**Tous ces temps sont simulés**, avec des véhicules, des circuits et des pilotes fictifs. "
        "Aucun n'a été comparé à une mesure réelle.",
        "",
        "## Configuration",
        "",
        *(f"- {key} : {value}" for key, value in environment.items()),
        "",
        "## Modèle physique 1.0 et 2.0",
        "",
        "Même voiture, axe du circuit, pas de 0,5 m. Les deux dernières colonnes retirent un seul "
        "des deux nouveaux effets du modèle 2.0.",
    ]
    out += table(
        "Circuit | Véhicule | 1.0 (s) | 2.0 (s) | Écart | V max 1.0 | V max 2.0 | "
        "Sans sensibilité (s) | Sans transfert (s)",
        [
            [
                r["track"],
                r["vehicle"],
                number(r["model_1_lap_time_s"], 3),
                number(r["model_2_lap_time_s"], 3),
                number(r["difference_percent"], 2, True) + " %",
                kmh(r["model_1_max_speed_mps"]),
                kmh(r["model_2_max_speed_mps"]),
                number(r["no_load_sensitivity_s"], 3),
                number(r["no_load_transfer_s"], 3),
            ]
            for r in read("physics")
        ],
        2,
    )

    out += [
        "Accélérations maximales (m/s²), 1.0 puis 2.0. « Ellipse » est l'utilisation la plus forte "
        "de l'adhérence à un nœud avec le modèle 2.0, au pas de 0,5 m puis de 0,125 m : l'excès "
        "vient du maillage et disparaît avec lui. « Appui » est l'effet de 10 % d'appui en plus, "
        "sans traînée supplémentaire.",
    ]
    out += table(
        "Circuit | Véhicule | Accélération | Freinage | Latérale | Ellipse | Appui 1.0 (s) | "
        "Appui 2.0 (s)",
        [
            [
                r["track"],
                r["vehicle"],
                *(
                    f"{number(r[f'model_1_max_{key}_mps2'], 1)} → "
                    f"{number(r[f'model_2_max_{key}_mps2'], 1)}"
                    for key in ("acceleration", "deceleration", "lateral_acceleration")
                ),
                f"{number(r['model_2_max_nodal_grip_usage'], 3)} → "
                f"{number(r['model_2_max_nodal_grip_usage_fine'], 3)}",
                number(r["model_1_effect_of_10_percent_downforce_s"], 3, True),
                number(r["model_2_effect_of_10_percent_downforce_s"], 3, True),
            ]
            for r in read("physics")
        ],
        2,
    )

    lines = read("trajectories")
    out += [
        "## Trajectoires",
        "",
        "Marge de 1,2 m, un paramètre tous les 20 m, budget de 300 évaluations du temps au tour, "
        "graine 0. Le gain se compare à l'axe. Le nombre d'évaluations inclut les itérations de "
        "courbure minimale, qui ne calculent aucun temps. Quinze recherches tournaient en "
        "parallèle : seules, elles sont plus rapides.",
        "",
        "« Braquage » est la vitesse de rotation la plus élevée des roues avant sur 0,1 s, sans "
        "dérive des pneus. Le modèle ne la limite pas.",
    ]
    out += table(
        "Circuit | Véhicule | Ligne | Temps (s) | Gain (s) | Gain | Longueur (m) | "
        "Courbure max. (1/m) | Braquage (°/s) | Évaluations | Recherche (s) | Convergée",
        [
            [
                r["track"],
                r["vehicle"],
                LINES[r["line"]],
                number(r["lap_time_s"], 3),
                number(r["gain_s"], 3),
                number(r["gain_percent"], 2) + " %",
                number(r["length_m"], 1),
                number(r["max_curvature_1pm"], 4),
                number(r["steering_rate_degps"], 0),
                r["evaluations"],
                number(r["search_time_s"], 0),
                {"True": "oui", "False": "non", "": ""}[r["converged"]],
            ]
            for r in lines
        ],
        3,
    )
    steps = [key for key in lines[0] if key.startswith("gain_at_")]
    names = [key.removeprefix("gain_at_").removesuffix("_m_s").replace(".", ",") for key in steps]
    out += [
        "### Le gain ne vient pas du maillage",
        "",
        "Gain (s) de la ligne de temps minimal selon le pas du calcul, puis écart entre le profil "
        "et une relecture indépendante dans le temps.",
    ]
    out += table(
        f"Circuit | Véhicule | {' m | '.join(names)} m | Relecture (s)",
        [
            [
                r["track"],
                r["vehicle"],
                *(number(r[key], 3) for key in steps),
                number(r["replay_difference_s"], 4, True),
            ]
            for r in lines
            if r["line"] == "minimum_time"
        ],
        2,
    )

    settings = read("search_settings")
    out += [
        "### Réglages de la recherche",
        "",
        "Un seul réglage change par rapport à ceux du tableau précédent. `L-BFGS-B` est la méthode "
        "générale de SciPy, avec le même gradient, le départ de courbure minimale et 300 "
        "évaluations.",
    ]
    out += table(
        "Circuit | Véhicule | Réglage | Valeur | Paramètres | Temps (s) | Gain (s) | "
        "Braquage (°/s) | Évaluations | Convergée",
        [
            [
                r["track"],
                r["vehicle"],
                f"`{r['setting']}`",
                r["value"].replace(".", ","),
                r["unknowns"],
                number(r["lap_time_s"], 3),
                number(r["gain_s"], 3),
                number(r["steering_rate_degps"], 0),
                r["evaluations"],
                {"True": "oui", "False": "non"}[r["converged"]],
            ]
            for r in sorted(settings, key=lambda r: (r["track"], r["vehicle"], r["setting"]))
        ],
        4,
    )

    out += [
        "## Réglages de la voiture",
        "",
        "Valeurs initiales et retenues de l'appui, du rapport final et de la part avant du "
        "freinage. Une valeur marquée * est en limite de plage : le gain dépend de cette plage.",
    ]
    out += table(
        "Circuit | Véhicule | Ligne | Cz | Rapport final | Freinage avant | Initial (s) | "
        "Retenu (s) | Gain (s) | V max (km/h) | Essais",
        [
            [
                r["track"],
                r["vehicle"],
                LINES[r["line"]],
                *(
                    f"{number(r['initial_' + key], digits)} → {number(r['best_' + key], digits)}"
                    + ("*" if f"{key} en limite" in r["warnings"] else "")
                    for key, digits in (
                        ("downforce_coefficient", 2),
                        ("final_drive_ratio", 2),
                        ("front_brake_fraction", 2),
                    )
                ),
                number(r["initial_lap_time_s"], 3),
                number(r["best_lap_time_s"], 3),
                number(r["gain_s"], 3),
                f"{kmh(r['initial_max_speed_mps'])} → {kmh(r['best_max_speed_mps'])}",
                r["evaluations"],
            ]
            for r in read("setups")
        ],
        3,
    )

    drives = read("final_drive")
    laps = {(r["track"], r["vehicle"], r["final_drive_ratio"]): r["lap_time_s"] for r in drives}
    tracks = list(dict.fromkeys(r["track"] for r in drives))
    out += [
        "### Rapport final",
        "",
        "Effet du seul rapport final, les autres réglages restant ceux d'origine. L'accélération "
        "se mesure en ligne droite, de 100 à 160 km/h. La vitesse de pointe est celle que la "
        "voiture atteindrait sur une ligne droite infinie.",
    ]
    out += table(
        "Véhicule | Rapport | 100 à 160 km/h (s) | V de pointe (km/h) | "
        + " | ".join(f"Tour {track} (s)" for track in tracks),
        [
            [
                r["vehicle"],
                number(r["final_drive_ratio"], 2),
                number(r["time_100_to_160_kmh_s"], 2),
                kmh(r["vehicle_top_speed_mps"]),
                *(number(laps[t, r["vehicle"], r["final_drive_ratio"]], 3) for t in tracks),
            ]
            for r in drives
            if r["track"] == tracks[0]
        ],
        1,
    )

    out += [
        "## Pilotes virtuels",
        "",
        "Sessions de 100 tours avec la graine de chaque pilote. Les statistiques portent sur les "
        "tours valides. « Écart » est l'écart moyen au temps du moteur sur la même ligne.",
    ]
    drivers = read("drivers")
    out += table(
        "Circuit | Véhicule | Ligne | Pilote | Moteur (s) | Meilleur (s) | Moyenne (s) | "
        "Médiane (s) | Écart type (s) | Écart (s) | Valides | Glissades | Sorties | Abandons",
        [
            [
                r["track"],
                r["vehicle"],
                LINES[r["line"]],
                r["driver"],
                *(
                    number(r[key], 3)
                    for key in ("engine_s", "best_s", "mean_s", "median_s", "std_s", "mean_gap_s")
                ),
                r["valid_laps"],
                r["slide"],
                r["off_track"],
                r["retired"],
            ]
            for r in drivers
        ],
        4,
    )
    same = sum(r["first_10_laps_identical"] == "True" for r in drivers)
    out += [
        f"Reproductibilité : les dix premiers tours, refaits dans une session de dix, sont "
        f"identiques au bit près dans {same} sessions sur {len(drivers)}.",
        "",
        "### Pas de temps de la conduite",
        "",
        "Écart du pilote parfait au moteur, puis moyenne et écart type de 20 tours du pilote "
        "prudent avec les mêmes tirages.",
    ]
    out += table(
        "Circuit | Pas (s) | Pilote parfait (s) | Moyenne (s) | Écart type (s)",
        [
            [
                r["track"],
                number(r["time_step_s"], 3),
                number(r["reference_gap_s"], 4, True),
                number(r["cautious_mean_s"], 3),
                number(r["cautious_std_s"], 3),
            ]
            for r in read("driver_time_step")
        ],
        1,
    )

    out += [
        "## Durées de calcul",
        "",
        "Médiane, sans autre calcul en parallèle. La mémoire est le maximum alloué par Python et "
        "NumPy pendant l'opération.",
    ]
    out += table(
        "Opération | Cas | Durée (s) | Mémoire (Mo)",
        [
            [
                r["operation"],
                r["case"],
                number(r["median_s"], 3),
                number(r["peak_memory_mb"], 1),
            ]
            for r in read("performance")
        ],
        2,
    )
    text = "\n".join(out).replace("\n\n\n", "\n\n")
    (FOLDER / "RESULTS.md").write_text(text.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    print(FOLDER / "RESULTS.md")


if __name__ == "__main__":
    main()
