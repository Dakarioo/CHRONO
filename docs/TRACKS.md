# Circuits

Un circuit est une boucle fermée, en mètres, dans un repère local. Sans trajectoire, le véhicule en suit
l'axe.

| Champ | Obligatoire | Rôle |
| --- | --- | --- |
| `id`, `name` | oui | Identifiant et nom |
| `segments` **ou** `points` | oui | Géométrie, un seul des deux |
| `description` | non | Affichage |
| `start_line_m` | non | Position de la ligne de départ le long de l'axe |
| `width_m` | non | Largeur totale, partagée également de chaque côté de l'axe |
| `width_left_m`, `width_right_m` | non | Distance de l'axe à chaque bord, à la place de `width_m` |
| `points_noise_m` | non | Écart type du bruit des `points`, ou `auto` |

La largeur est nécessaire pour chercher une trajectoire ou détecter une sortie de piste. Elle ne change pas
un tour simulé sur l'axe. `width_left_m` et `width_right_m` vont ensemble. Chacune est un nombre, ou une
liste `[[position, largeur], ...]` interpolée linéairement le long du circuit.

## Format `segments`

```yaml
segments:
  - {type: straight, length_m: auto}
  - {type: corner, radius_m: 32.0, angle_deg: 90.0, transition_m: 14.0}
```

- `angle_deg` est le changement total de direction. Positif, il tourne à gauche. La somme des angles doit
  valoir ±360°.
- `transition_m` ajoute de chaque côté de l'arc une clothoïde, dont la courbure varie linéairement. Sans
  elle, la courbure saute d'un coup. Le calcul reste valable mais un avertissement le signale.
- Deux lignes droites non parallèles peuvent valoir `auto` : le moteur calcule les seules longueurs qui
  ferment la boucle. Sans `auto`, l'écart de fermeture doit être inférieur à 1 mm.

La courbure est exacte par construction. **C'est le format conseillé.**

## Format `points`

```yaml
points:
  - [0.0, 0.0]
  - [25.0, 1.5]
```

Une spline cubique périodique passe par tous les points. Elle a été choisie parce que sa courbure est
continue et qu'aucun réglage n'est nécessaire. Son paramètre est ensuite converti en distance réelle.
La boucle se ferme seule : ne pas répéter le premier point.

### Points mesurés

La courbure vient des dérivées secondes, qui amplifient le bruit des points. Un relevé de position doit donc
être lissé. `points_noise_m` donne l'écart type de l'erreur sur chaque coordonnée :

```yaml
points_noise_m: 0.05
points: [...]            # 20 points au moins
```

Le moteur calcule alors une spline quintique périodique qui pénalise les variations de la courbure. La
force du lissage minimise l'erreur estimée sur les vrais points, sans réglage manuel. Avec `auto`, le bruit
est estimé à partir des points, ce qui est moins précis. Sans ce champ, la spline passe par tous les
points, comme auparavant.

Écart du temps au tour avec le circuit exact, sur `fast` avec un point tous les 15 m. Médiane de dix
tirages, dont les graines n'ont pas servi à la mise au point :

| Bruit | Méthode | `club_sport` | `touring_race` | `prototype` |
| ---: | --- | ---: | ---: | ---: |
| 0 cm | interpolation | +0,13 % | +0,13 % | +0,26 % |
| 2 cm | interpolation | +1,39 % | +1,40 % | +2,26 % |
| 2 cm | **lissage** | +0,02 % | +0,06 % | +0,42 % |
| 5 cm | interpolation | +4,69 % | +5,12 % | +5,58 % |
| 5 cm | **lissage** | +0,01 % | +0,05 % | **+0,58 %** |
| 5 cm | lissage `auto` | +0,30 % | +0,25 % | +0,79 % |

L'objectif de moins de 0,3 % avec 5 cm de bruit est atteint pour deux voitures sur trois, **pas pour le
prototype**. Sa forte adhérence à haute vitesse le rend sensible au moindre défaut de courbure, et un point
tous les 15 m décrit mal les entrées de virage : même sans bruit, il lui reste 0,26 % d'écart. Deux autres
méthodes ont été essayées, avec le même résultat pour cette voiture. Pour refaire la mesure :
`uv run python scripts/point_noise_study.py`.

## Contrôles

Sont refusés : une boucle ouverte, deux points distants de moins de 5 cm, un rayon inférieur à 3 m
(probable point anguleux), un virage plus court que ses transitions, une valeur non finie.

## Circuits fournis

Tous sont fictifs et définis par `segments`.

| | `oval` | `technical` | `fast` |
| --- | ---: | ---: | ---: |
| Longueur (m) | 1671,2 | 1987,9 | 4822,6 |
| Virages | 2 | 9 | 8 |
| Rayon minimal (m) | 110 | 17 | 90 |
| Largeur (m) | 14 | 10 | 12 |
| Usage | Validation : longueur connue exactement | Virages serrés, une épingle | Longues lignes droites, courbes rapides |

![Géométrie des circuits](../reports/figures/tracks.png)
