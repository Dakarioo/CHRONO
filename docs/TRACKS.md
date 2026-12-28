# Circuits

Un circuit est une boucle fermée, en mètres, dans un repère local. Le véhicule en suit l'axe.

| Champ | Obligatoire | Rôle |
| --- | --- | --- |
| `id`, `name` | oui | Identifiant et nom |
| `segments` **ou** `points` | oui | Géométrie, un seul des deux |
| `description` | non | Affichage |
| `start_line_m` | non | Position de la ligne de départ le long de l'axe |
| `width_m` | non | Largeur, conservée pour le calcul futur des trajectoires, sans effet |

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

**Limite importante.** La courbure vient des dérivées secondes, qui amplifient le bruit des points. Voici
l'effet mesuré sur le circuit rapide, avec un point tous les 15 m et la médiane de cinq tirages :

| Bruit sur les points | Écart du temps au tour | Zones de freinage (5 ou 6 en réalité) |
| ---: | ---: | ---: |
| 0 cm | +0,07 à +0,23 % | 8 à 10 |
| 0,5 cm | +0,15 à +0,32 % | 13 à 17 |
| 2 cm | +1,2 à +1,6 % | 13 à 19 |
| 5 cm | +4,2 à +5,0 % | 14 à 20 |

Des relevés GPS bruts ne sont donc **pas utilisables directement**. Une reconstruction régularisée de la
courbure est proposée pour la phase 02. Pour refaire la mesure :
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
| Usage | Validation : longueur connue exactement | Virages serrés, une épingle | Longues lignes droites, courbes rapides |

![Géométrie des circuits](../reports/figures/tracks.png)
