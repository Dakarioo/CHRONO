# Trajectoires et réglages

## Décrire une ligne

Une trajectoire est un décalage latéral `n(s)` par rapport à l'axe du circuit, positif à gauche :

```text
p(s) = c(s) + n(s) N(s)
```

`n(s)` est une spline cubique périodique à nœuds réguliers. Le tour se ferme donc toujours, avec une
courbure continue. Il y a un paramètre tous les 20 m environ, soit 84 à 242 selon le circuit. Entre deux
nœuds, la spline reste comprise entre les plus petits et les plus grands des coefficients voisins : borner
les paramètres suffit à rester entre les bords partout, et pas seulement aux nœuds.

Avec `α = 1 − n κ`, les formules de Frenet donnent la géométrie sans dériver de coordonnées :

```text
longueur parcourue par mètre d'axe   σ = √(α² + n'²)
courbure de la ligne                 [α (α κ + n'') + n' (2 n' κ + n κ')] / σ³
```

**Axe lissé.** Cette formule contient la pente `κ'` de la courbure de l'axe, qui saute au début d'une
clothoïde. Une ligne décalée recevait donc de petits sauts de courbure, et son temps dépendait du
maillage (0,18 %). Le décalage est mesuré depuis une spline quintique qui suit l'axe à moins de 5 mm. La
dépendance au maillage tombe à 0,01 %. Les lignes parallèles et la ligne centrale gardent l'axe exact.

### Contrôles

Chaque ligne est vérifiée tous les 0,25 m : distance aux bords, rayon supérieur à 3 m, absence de point
anguleux, fermeture à moins de 1 mm, pas de croisement supplémentaire. `load_trajectory` refait ces
contrôles à la lecture d'un fichier.

La marge par défaut est de **1,2 m entre le centre de la voiture et le bord** : la moitié d'une largeur
courante (0,95 m) et 0,25 m de sécurité. Le circuit doit définir `width_m`, ou `width_left_m` et
`width_right_m` : voir [TRACKS.md](TRACKS.md).

## Chercher une ligne plus rapide

```python
from chrono import load_track, load_vehicle, optimize_trajectory, simulate_lap

car, track = load_vehicle("prototype"), load_track("technical")
result = optimize_trajectory(car, track, objective="lap_time")
print(result.gain_s, result.warnings)
result.export("outputs/line")
simulate_lap(car, result.trajectory)  # une trajectoire remplace un circuit partout
```

```bash
chrono optimize prototype technical -o outputs/line
chrono simulate prototype outputs/line
```

| Option | Défaut | Rôle |
| --- | ---: | --- |
| `objective` | `lap_time` | `lap_time` ou `curvature` |
| `margin_m` | 1,2 m | Distance minimale au bord |
| `spacing_m` | 20 m | Distance entre deux paramètres |
| `max_evaluations` | 300 | Nombre d'évaluations du temps au tour |
| `search_step_m` | 2 m | Maillage pendant la recherche |
| `seed` | 0 | Graine du départ perturbé |

**Le résultat est un minimum local, jamais un optimum global.** Le moteur ne prétend pas le contraire :
`global_optimum` vaut toujours `false` dans les exports.

### Courbure minimale

L'objectif est `∫ κ² ds`. Il ne dépend que du circuit. À chaque itération, la courbure est linéarisée
autour de la ligne courante. Il reste un problème de moindres carrés borné, convexe, résolu exactement. Le
pas est réduit jusqu'à ce que l'objectif réel baisse. La recherche s'arrête quand aucun paramètre ne bouge
de plus de 1 mm.

### Temps minimal

L'objectif est le temps donné par le solveur du moteur. Son **gradient est exact** : il est calculé par
la méthode adjointe, en remontant les passages du solveur. Un gradient coûte environ un quart d'un tour,
quel que soit le nombre de paramètres. Des différences finies en coûteraient un tour par paramètre.

Chaque pas minimise un modèle quadratique dans les limites de la piste. La métrique de ce modèle est celle
de la courbure : déplacer un seul paramètre plie la ligne et coûte cher, un décalage doux coûte peu. Les
pas précédents l'affinent (BFGS). Un pas qui échoue est refusé et le rayon de confiance diminue. La dérivée
du temps au tour a des sauts, donc une recherche peut caler avant un minimum : elle est relancée depuis le
meilleur point, jusqu'à gagner moins de 1 ms.

Trois départs se suivent : la courbure minimale, puis l'axe du circuit, puis la courbure minimale perturbée de 1 m.
Le premier dispose de tout le budget et va jusqu'à sa convergence. Les suivants utilisent ce qui reste, si 50
évaluations au moins sont disponibles. Le budget porte sur les évaluations du temps au tour. Les itérations de
courbure minimale, qui n'en calculent aucun, s'ajoutent au total affiché.

### Convergence

Jusqu'à la version 0.2.0, les trois départs se partageaient le budget, et aucun n'allait au bout sur le circuit
rapide. À 300 évaluations, l'ordre actuel y gagne 0,22 à 0,43 s et ne perd rien ailleurs :

| Circuit et voiture | Partage (0.2.0) | Départs successifs | Écart |
| --- | ---: | ---: | ---: |
| `fast`, `club_sport` | 99,827 s | 99,397 s | −0,431 s |
| `fast`, `touring_race` | 75,128 s | 74,740 s | −0,388 s |
| `fast`, `prototype` | 60,046 s | 59,822 s | −0,224 s |
| `technical`, `touring_race` | 58,091 s | 58,076 s | −0,014 s |
| `technical`, `prototype` | 51,590 s | 51,591 s | +0,001 s |
| `oval`, `touring_race` | 31,424 s | 31,426 s | +0,002 s |

Ces temps viennent du maillage de recherche. Les lignes publiées dans
[phase_02/RESULTS.md](../reports/benchmarks/phase_02/RESULTS.md) datent de l'ancienne méthode.

**Il reste plusieurs minima locaux.** Avec 600 évaluations depuis l'axe, `touring_race` descend à 74,635 s et
`club_sport` à 99,261 s sur `fast` : 0,1 s de mieux que la recherche normale. Le temps annoncé peut donc encore être
amélioré d'environ 0,1 % sur ce circuit. Près d'un minimum, le gradient est exact mais change de 30 à 160 % après un
déplacement de 1 cm : le temps au tour n'y est pas une fonction lisse. Commencer avec peu de paramètres puis affiner
a été essayé, avec un résultat plus lent sur `fast`. Pour refaire ces mesures :
`uv run python scripts/reserves_study.py search`.

### Ce qui est vérifié avant de rendre un résultat

1. La géométrie de chaque candidate.
2. Son temps avec les réglages normaux (0,5 m), et non avec ceux de la recherche.
3. Le même gain, à 10 % près, sur un maillage deux fois plus fin.
4. Un temps inférieur à celui de l'axe. Sinon, l'axe est conservé et un avertissement l'explique.

Les candidates refusées, les échecs du solveur et un budget épuisé apparaissent dans les avertissements.

### Influence de l'espacement

L'espacement fixe la finesse de la ligne : c'est une **hypothèse**, pas un détail numérique. Sur le circuit
technique, le gain de `touring_race` passe de 2,98 s à 30 m d'espacement à 4,64 s à 20 m et 5,50 s à 12 m. Le modèle
ignore l'inertie en lacet et ne limite pas la vitesse de braquage. Celle-ci est donc mesurée : elle reste
proche de celle de l'axe sur ce circuit (17,6 contre 16,8 °/s à 20 m). Les autres mesures sont dans
[RESULTS.md](../reports/benchmarks/phase_02/RESULTS.md). Comparer deux lignes n'a de sens qu'au même
espacement.

## Chercher un réglage

```bash
chrono setup prototype technical -o outputs/setup
chrono setup prototype outputs/line -o outputs/setup_line
```

Trois paramètres sont ajustés dans les plages du fichier du véhicule (section `setup`, voir
[VEHICLES.md](VEHICLES.md#réglages)) : l'appui, le rapport final et la répartition de freinage. La
répartition est laissée de côté avec le modèle 1.0, qui l'ignore.

L'appui coûte de la traînée selon la polaire `Cx = Cx₀ + K (Cz² − Cz₀²)`. Sans elle, l'appui maximal
serait toujours gratuit.

La recherche parcourt une grille de 4 × 5 × 4 réglages, puis affine le meilleur avec la méthode de
Nelder-Mead, sans gradient. Le gain est ensuite recalculé avec les réglages normaux, puis sur un maillage
deux fois plus fin. Le réglage initial est conservé si rien n'est plus rapide.

Le résultat contient une étude de sensibilité, un paramètre à la fois. Un paramètre en limite de plage est
signalé : son gain dépend alors de la plage choisie, qui est une donnée du véhicule et non un résultat.

**Limites.** La ligne est fixe : la meilleure ligne d'un nouveau réglage peut être différente. La
répartition de l'appui entre les essieux ne change pas. Les conséquences sur l'usure, la stabilité ou le
confort de conduite sont ignorées.
