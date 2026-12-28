# Secteurs, virages et comparaison de tours

Où le temps est-il gagné ou perdu dans un tour ? Ce document décrit le découpage du circuit, les mesures
faites dans chaque virage et la comparaison de plusieurs tours.

## Position commune

Toutes les positions sont des mètres **le long de l'axe du circuit, depuis la ligne de départ**. C'est la
colonne `track_distance_m` des exports. Deux lignes différentes n'ont pas la même longueur : comparer deux
tours à la même distance parcourue comparerait deux endroits différents. La même position le long de l'axe
désigne toujours le même endroit.

Le tour est périodique. Un virage, une ligne droite ou un freinage peut franchir la ligne de départ : sa fin
est alors plus petite que son début.

## Décrire un circuit

Trois champs facultatifs complètent un fichier de circuit (format 1.1.0) :

```yaml
format_version: 1.1.0
sectors_m: [640.0, 1000.0]
corners:
  - {id: epingle, name: Épingle du lac, start_m: 373.0, apex_m: 453.0, end_m: 533.0}
  - {id: bosquet, name: Le Bosquet, start_m: 835.0, end_m: 923.0}
```

| Champ | Rôle |
| --- | --- |
| `sectors_m` | Frontières entre secteurs, hors ligne de départ. `n` frontières font `n + 1` secteurs |
| `corners` | Virages : `id`, `name`, début, fin et point de corde. La corde peut être omise |

Sans `sectors_m`, le circuit est coupé en trois parts égales. Sans `corners`, les virages sont détectés. Une
description ne change ni le tour calculé ni l'identifiant d'une simulation. L'exemple complet est
[named_corners.yaml](../examples/tracks/named_corners.yaml).

Sont refusés : une frontière hors du tour, dupliquée ou dans le désordre, deux virages qui se chevauchent,
une corde hors de son virage, un identifiant en double.

## Détecter les virages

La détection n'utilise que la géométrie. Elle ne dépend d'aucune voiture : une courbe prise à fond reste un
virage.

1. La courbure est moyennée sur 8 m, ce qui masque le bruit des points mesurés.
2. Chaque portion de signe constant, dont le rayon est inférieur à 1 000 m, est une courbe.
3. Deux courbes de même sens séparées de moins de 15 m sont réunies.
4. Une courbe dont la courbure retombe à moins de la moitié du plus faible de deux pics est séparée en deux.
5. Un changement de direction inférieur à 10° n'est pas un virage.

La **corde** est le point où la moitié du changement de direction est faite. La **zone de corde** va du tiers
aux deux tiers de ce changement. Ces critères sont les champs de `CornerDetection`.

```bash
chrono sectors examples/tracks/named_corners.yaml
chrono corners technical
chrono corners technical --json
```

```python
from chrono import detect_corners, load_track, track_layout

track = load_track("technical")
layout = track_layout(track)  # secteurs et virages
layout = track_layout(track, sectors=5)
corners = detect_corners(track)  # sans tenir compte du fichier
```

Les virages et les lignes droites forment des **zones** qui couvrent le tour exactement une fois. `T3` est le
troisième virage, `T3-T4` la ligne droite qui le suit.

## Mesurer un virage

`corner_metrics` donne pour chaque virage d'un tour :

| Mesure | Définition |
| --- | --- |
| Freinage | Première et dernière position où l'effort dépasse 10 % du plus fort freinage du tour, durée, vitesses |
| Vitesse d'entrée, de sortie | Au début et à la fin du virage |
| Vitesse minimale | Entre le début du freinage et la fin du virage, avec sa position |
| Point de réaccélération | Dernière position où la vitesse dépasse la vitesse minimale de moins de 1 m/s |
| Vitesse de pointe | La plus haute avant le freinage suivant |
| Position à la corde | Distance à l'axe, positive à gauche |
| Adhérence, courbure suivie | Moyennes dans le temps sur la zone de corde |
| Part limitée par le moteur, par les pneus | Pendant la réaccélération |

Deux freinages séparés de moins de 0,2 s n'en font qu'un. Une baisse de vitesse inférieure à 2 m/s n'est pas
un freinage. Un freinage appartient au premier virage dont la zone de corde est encore devant.

Une mesure que la télémétrie ne permet pas de calculer vaut `None`. Elle n'est jamais remplacée par une
estimation.

## Comparer des tours

L'écart cumulé entre un tour et la référence, à la position `s` :

```text
Δ(s) = t_autre(s) − t_référence(s)
```

Entre deux points de mesure `a` et `b`, l'accélération est supposée constante, comme dans le moteur. Le temps à
une position quelconque en découle, avec `x = (s − sₐ) / (s_b − sₐ)` :

```text
v(s)² = vₐ² + x (v_b² − vₐ²)        t(s) = tₐ + (t_b − tₐ) · x (vₐ + v_b) / (vₐ + v(s))
```

Le temps d'un secteur ne dépend donc pas du maillage. Les temps des secteurs, comme ceux des zones, font
exactement le temps au tour.

```bash
chrono compare best tour_1 tour_2 tour_3 --corners -o outputs/comparison
chrono compare median tour_1 tour_2 tour_3
```

```python
from chrono import compare_many

result = compare_many(["tour_1", "tour_2", "tour_3"], reference="median")
result.gaps_s  # écart de chaque tour à l'arrivée
result.delta_s  # un tour par ligne, une position par colonne
result.spread((0.05, 0.95))  # dispersion de l'écart le long du tour
```

La référence est un tour donné, `best` ou `median`. Le tour médian est un **tour réel**, celui dont le temps
est le plus proche de la médiane, et non une moyenne de plusieurs tours qu'aucune voiture n'a fait.

Deux circuits différents sont refusés. Deux modèles physiques ou deux environnements donnent un avertissement :
l'écart ne vient alors pas seulement de la conduite.

![Vitesse et écart cumulé](../reports/figures/phase_03/gap_and_speed.png)

## Répartir l'écart par phase

`decompose` coupe le tour en phases dont les frontières sont **communes aux tours comparés**.

| Phase | De | À |
| --- | --- | --- |
| `approach` | Premier point de freinage de tous les tours comparés | Début du virage |
| `entry` | Début du virage | Premier tiers du changement de direction |
| `apex` | Premier tiers | Deuxième tiers, élargi si besoin pour contenir la corde |
| `exit` | Deuxième tiers | Fin du virage |
| `straight` | Fin du virage | Approche du virage suivant |

Une frontière commune est nécessaire. Si chaque tour avait ses propres phases, un freinage plus tardif
raccourcirait l'approche et donnerait un gain qui n'existe pas.

Les phases couvrent le tour une seule fois, donc leurs écarts s'additionnent. L'erreur d'arrondi mesurée est de
l'ordre de 10⁻¹⁵ s. Cette répartition dit **où** le temps est perdu. Elle ne dit pas **pourquoi** : voir
[DIAGNOSTICS.md](DIAGNOSTICS.md).

![Écart par secteur](../reports/figures/phase_03/sector_losses.png)

## Précision des mesures

Le pilote parfait et le moteur font le même tour par deux calculs différents. Leurs écarts sont donc le bruit
des mesures. Sur les neuf combinaisons fournies, ils valent au plus :

| Mesure | Écart maximal |
| --- | ---: |
| Point de freinage | 0,5 m |
| Durée de freinage | 0,012 s |
| Vitesses | 0,05 m/s |
| Point de réaccélération | 1 m |
| Temps d'une phase | 1,6 ms |

Une session exportée est échantillonnée toutes les 0,05 s. Relue depuis ses fichiers, elle donne des points de
freinage déplacés de 0,93 m au plus. Un écart très proche d'un seuil peut alors changer de diagnostic.

## Limites

- Un enchaînement très lié peut être vu comme un virage ou deux selon le critère. Décrire les virages dans le
  fichier du circuit lève l'ambiguïté.
- La corde du circuit n'est pas celle de la ligne suivie.
- Le point de freinage d'un export dépend de son échantillonnage.

## Vérifications

`tests/unit/test_layout.py` et `tests/unit/test_corners.py` : virages retrouvés sur des circuits dont la
définition est connue, avec ou sans bruit, quelle que soit la ligne de départ ; virage à cheval sur la ligne ;
cercle ; freinage de forme connue ; somme des secteurs, des zones et des phases ; descriptions refusées.
