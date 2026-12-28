"""French sentences. They only put the measures of a finding into words: no number is made up."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from chrono.diagnostics.findings import Evidence, Observation, Reliability
from chrono.diagnostics.rules import FindingKind

EVIDENCE = {
    Evidence.DIRECT: "preuve directe",
    Evidence.ASSOCIATION: "association",
    Evidence.HYPOTHESIS: "hypothèse à tester",
}
RELIABILITY = {
    Reliability.REPEATED: "répété, intervalle au-dessus de zéro",
    Reliability.SINGLE_LAP: "observé sur un seul tour",
    Reliability.INSUFFICIENT: "preuves insuffisantes",
    Reliability.COMPUTED: "calculé par le moteur",
}


class Wording(NamedTuple):
    """Everything that depends on the kind of a finding."""

    title: str
    evidence: Evidence
    #: Names of the observations that support it, the most telling first.
    observations: tuple[str, ...]
    #: What to change, the observation that gives the size of the change, and its unit.
    variable: str
    size: str
    #: Text of the experiment, empty if there is none. ``{size}`` is the size of the change.
    experiment: str
    hypothesis: str
    correctable: bool = True


WORDINGS: Mapping[FindingKind, Wording] = {
    FindingKind.EARLY_BRAKING: Wording(
        "Freinage trop précoce",
        Evidence.DIRECT,
        ("braking_point", "braking_duration", "entry_speed", "minimum_speed"),
        "point de freinage",
        "braking_point",
        "Retarder le freinage par paliers, sans dépasser {size}, et comparer le temps de la zone.",
        "la vitesse à la corde est celle de la référence : seul le point de freinage diffère",
    ),
    FindingKind.LATE_BRAKING: Wording(
        "Freinage trop tardif",
        Evidence.ASSOCIATION,
        ("braking_point", "entry_speed", "minimum_speed", "exit_speed", "braking_duration"),
        "point de freinage",
        "entry_speed",
        "Avancer le freinage par paliers jusqu'à retrouver la vitesse d'entrée de la référence "
        "({size} de moins), et comparer le temps du virage et de la ligne droite qui suit.",
        "la vitesse d'entrée trop élevée oblige à prolonger le freinage dans le virage et élargit "
        "la trajectoire",
    ),
    FindingKind.LONG_BRAKING: Wording(
        "Freinage trop prolongé",
        Evidence.ASSOCIATION,
        ("braking_duration", "braking_point", "minimum_speed", "entry_speed"),
        "durée du freinage",
        "braking_duration",
        "Freiner plus fort et relâcher plus tôt, avec un freinage plus court de {size} au plus, et "
        "comparer la vitesse minimale et le temps du virage.",
        "la mise en pression et le relâchement des freins occupent le début du virage",
    ),
    FindingKind.SLOW_ENTRY: Wording(
        "Vitesse d'entrée insuffisante",
        Evidence.DIRECT,
        ("entry_speed", "minimum_speed", "braking_point"),
        "vitesse d'entrée",
        "entry_speed",
        "Relâcher les freins plus tôt pour entrer plus vite, sans dépasser {size}, et comparer le "
        "temps de l'approche et de l'entrée.",
        "la vitesse à la corde est celle de la référence : l'entrée peut être plus rapide",
    ),
    FindingKind.CARRIED_SPEED: Wording(
        "Retard de vitesse hérité du virage précédent",
        Evidence.DIRECT,
        ("entry_speed", "minimum_speed", "exit_speed"),
        "sortie du virage précédent",
        "entry_speed",
        "Traiter d'abord la sortie du virage précédent, où manquent déjà {size}, puis vérifier que "
        "cette perte disparaît.",
        "le virage se prend sans freiner : la vitesse y est celle de la ligne droite",
        False,
    ),
    FindingKind.UNUSED_GRIP: Wording(
        "Adhérence disponible non exploitée",
        Evidence.ASSOCIATION,
        ("grip_usage", "minimum_speed", "entry_speed", "exit_speed", "braking_point"),
        "vitesse de passage",
        "minimum_speed",
        "Augmenter la vitesse à la corde par paliers, sans dépasser {size}, en surveillant l'écart "
        "à la trajectoire, et comparer le temps du virage.",
        "les pneus peuvent fournir la même adhérence que dans le tour de référence",
    ),
    FindingKind.LOW_MINIMUM_SPEED: Wording(
        "Vitesse minimale trop faible",
        Evidence.DIRECT,
        ("minimum_speed", "entry_speed", "exit_speed", "grip_usage", "path_curvature"),
        "vitesse de passage",
        "minimum_speed",
        "Chercher la cause : refaire le virage à vitesse d'entrée constante en visant {size} de "
        "plus à la corde, et comparer le temps du virage.",
        "ni le freinage, ni l'adhérence, ni la trajectoire n'expliquent l'écart à eux seuls",
    ),
    FindingKind.UNFAVOURABLE_LINE: Wording(
        "Trajectoire défavorable",
        Evidence.ASSOCIATION,
        ("path_curvature", "apex_offset", "minimum_speed", "exit_speed"),
        "trajectoire",
        "path_curvature",
        "Ouvrir la trajectoire vers celle de la référence (courbure plus faible de {size}), à "
        "point de freinage constant, et comparer le temps du virage.",
        "à adhérence égale, une courbure plus forte impose une vitesse plus basse",
    ),
    FindingKind.MISSED_APEX: Wording(
        "Écart au point de corde",
        Evidence.ASSOCIATION,
        ("apex_offset", "minimum_speed", "path_curvature", "exit_speed"),
        "position à la corde",
        "apex_offset",
        "Se rapprocher du point de corde de la référence ({size} d'écart), à vitesse d'entrée "
        "constante, et comparer le temps du virage.",
        "la position à la corde change la courbure et la longueur parcourue",
    ),
    FindingKind.POOR_EXIT: Wording(
        "Mauvaise sortie de virage",
        Evidence.ASSOCIATION,
        ("exit_speed", "acceleration_point", "minimum_speed", "traction_limited"),
        "vitesse de sortie",
        "exit_speed",
        "Privilégier la sortie : ouvrir la trajectoire après la corde pour retrouver {size}, et "
        "comparer le temps jusqu'au freinage suivant.",
        "l'écart de vitesse en sortie se conserve en partie dans la ligne droite",
    ),
    FindingKind.LATE_ACCELERATION: Wording(
        "Accélération retardée",
        Evidence.ASSOCIATION,
        ("acceleration_point", "exit_speed", "minimum_speed", "traction_limited"),
        "point de réaccélération",
        "acceleration_point",
        "Réaccélérer plus tôt, par paliers et sans dépasser {size}, et comparer le temps jusqu'au "
        "freinage suivant.",
        "l'adhérence longitudinale disponible permet de réaccélérer au même endroit que la "
        "référence",
    ),
    FindingKind.SLOW_ACCELERATION: Wording(
        "Temps perdu à la réaccélération",
        Evidence.DIRECT,
        ("top_speed", "exit_speed", "acceleration_point", "power_limited", "traction_limited"),
        "mise des gaz",
        "top_speed",
        "Ouvrir les gaz plus franchement après la corde et comparer le temps jusqu'au freinage "
        "suivant.",
        "ni le moteur ni les pneus ne limitent la plus grande partie de l'accélération",
    ),
    FindingKind.TRACTION_LIMITED: Wording(
        "Accélération limitée par la motricité",
        Evidence.HYPOTHESIS,
        ("top_speed", "traction_limited", "exit_speed", "power_limited"),
        "motricité",
        "traction_limited",
        "Comparer deux réglages d'appui sur le temps de sortie et de ligne droite : la conduite ne "
        "peut pas dépasser l'adhérence des pneus.",
        "la référence dispose d'une motricité ou d'une charge différente",
        False,
    ),
    FindingKind.POWER_LIMITED: Wording(
        "Accélération limitée par la puissance",
        Evidence.HYPOTHESIS,
        ("top_speed", "power_limited", "exit_speed", "traction_limited"),
        "puissance, traînée ou masse",
        "power_limited",
        "Comparer deux rapports de pont ou deux niveaux d'appui sur le temps de la ligne droite : "
        "la conduite n'y change rien.",
        "la voiture de référence est plus puissante, plus légère ou traîne moins",
        False,
    ),
    FindingKind.TRAFFIC: Wording(
        "Vitesse réduite derrière une autre voiture",
        Evidence.DIRECT,
        ("minimum_speed", "entry_speed", "exit_speed", "braking_point", "top_speed"),
        "trafic",
        "minimum_speed",
        "",
        "relevé par la simulation de la course : le pilote ralentit exprès, sans erreur",
        False,
    ),
    FindingKind.MANOEUVRE: Wording(
        "Ligne changée pour une manœuvre",
        Evidence.DIRECT,
        ("apex_offset", "minimum_speed", "entry_speed", "exit_speed", "braking_point"),
        "manœuvre",
        "apex_offset",
        "",
        "relevé par la simulation de la course : la voiture quitte sa ligne pour en passer une "
        "autre ou se rabattre",
        False,
    ),
    FindingKind.NEARBY_CAR: Wording(
        "Cause incertaine, une autre voiture est proche",
        Evidence.HYPOTHESIS,
        ("minimum_speed", "entry_speed", "exit_speed", "braking_point", "top_speed"),
        "proximité",
        "minimum_speed",
        "",
        "l'aspiration ou la proximité d'une voiture change ce virage : rien ne permet de dire ce "
        "qui revient au pilote",
        False,
    ),
}


def number(value: float, unit: str) -> str:
    """A value with its unit and a sensible number of digits, in French notation."""
    scale, shown, digits = {
        "m/s": (3.6, "km/h", 1),
        "%": (100.0, "%", 1),
        "s": (1.0, "s", 3),
        "m": (1.0, "m", 1),
        "1/m": (1.0, "1/m", 4),
    }.get(unit, (1.0, unit, 2))
    # Adding zero turns a rounded "-0.0" into "0.0".
    return f"{round(value * scale, digits) + 0.0:.{digits}f} {shown}".replace(".", ",").rstrip()


def difference(item: Observation) -> str:
    """What an observation says of the lap, compared with the reference."""
    value = item.difference
    if value is None:
        return f"{item.label} : {number(item.observed, item.unit)}"
    size = number(abs(value), item.unit)
    words = {
        "braking_point": (f"freinage {size} plus tôt", f"freinage {size} plus tard"),
        "braking_duration": (
            f"freinage plus court de {size}",
            f"freinage plus long de {size}",
        ),
        "acceleration_point": (
            f"réaccélération {size} plus tôt",
            f"réaccélération {size} plus tard",
        ),
        "apex_offset": (f"passage {size} plus à droite", f"passage {size} plus à gauche"),
    }.get(item.name)
    if item.name in ("power_limited", "traction_limited"):
        return f"{item.label} : {number(item.observed, item.unit)}"
    if words is None:
        if item.unit == "%":  # The difference between two shares is in points.
            size = size.replace("%", "points")
        words = (f"{item.label} plus faible de {size}", f"{item.label} plus élevée de {size}")
    return words[0] if value < 0 else words[1]


def statement(where: str, title: str, seen: Sequence[Observation], loss: float, count: str) -> str:
    """One sentence for what is seen, one for what it costs."""
    details = " ; ".join(difference(item) for item in seen)
    details = details[:1].upper() + details[1:]
    return (
        f"{where} : {title[:1].lower()}{title[1:]}. {details}. Perte moyenne de "
        f"{number(loss, 's')} par tour face à la référence, relevée sur {count}."
    )
