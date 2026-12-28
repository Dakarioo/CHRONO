# Simulation à plusieurs voitures

Plusieurs voitures roulent sur le même circuit avec une horloge commune. **Elles ne se voient pas** : ni
contact, ni aspiration, ni dépassement, ni classement de course. Cette étape prépare la phase 04 et vérifie que
rouler ensemble ne change rien à chaque voiture prise seule.

```bash
chrono multicar technical --car touring_race:cautious:42 --car prototype:attacker:7:5 -n 2 -o outputs/multicar
```

`VÉHICULE:PILOTE[:GRAINE[:DÉPART]]` décrit une voiture. Ici, le prototype part cinq secondes après.

```python
from chrono import CarEntry, MultiCarSimulation, load_driver, load_track, load_vehicle

track = load_track("technical")
entries = [
    CarEntry(load_vehicle("touring_race"), track, load_driver("cautious"), seed=42),
    CarEntry(load_vehicle("prototype"), track, load_driver("attacker"), seed=7, start_delay_s=5.0),
]
simulation = MultiCarSimulation(entries, laps=2)
simulation.run(until_s=60.0)  # arrêt à 60 s
for state in simulation.states():
    print(state.car, state.lap, state.progress_m, state.speed_mps)
result = simulation.run()  # reprise jusqu'à la fin
result.gap_s("attacker", "cautious", 1000.0)  # écart en secondes au même endroit
```

## Du tour complet au pas de temps

Dans la phase 02, une fonction calculait un tour entier. Elle ne permettait pas de connaître l'état de deux
voitures au même instant. La conduite est maintenant découpée en quatre objets.

| Objet | Rôle | Durée de vie |
| --- | --- | --- |
| `Vehicle`, `Track`, `Driver` | Description immuable | Toute la simulation |
| `DrivingPlan` | Ligne, limites de la voiture, vitesses visées | Partagé par les voitures identiques |
| `LapIntention` | Décisions tirées au sort pour un tour | Un tour |
| `DrivenCar` | État mutable : position, vitesse, dérive, mémoire du pilote | Une voiture |

`DrivenCar.step()` avance une voiture d'un pas de 0,01 s. Une session à une voiture appelle la même fonction :
il n'y a pas deux moteurs. Les mêmes tours que la version 0.2.0 sont obtenus **bit pour bit** sur 38 sessions et
950 tours.

## Horloge

```text
tant qu'une voiture roule :
    pour chaque voiture, dans l'ordre des inscriptions :
        si son départ est passé : enregistrer sa position si nécessaire, puis avancer d'un pas
    horloge = horloge + un pas
```

- Le temps est compté en nombre entier de pas. Aucune erreur d'arrondi ne s'accumule, et tous les états d'un
  même pas sont pris au même instant.
- Un retard au départ est un multiple du pas de temps.
- Une voiture qui abandonne ou qui finit n'arrête pas les autres.
- Une simulation arrêtée tôt peut reprendre. Le résultat est celui d'une simulation sans arrêt.

Chaque voiture part au dernier virage avant la ligne, à la vitesse de son pilote, puis enchaîne ses tours. Ce
n'est pas un départ de course : il n'y a pas de grille.

**Tours enchaînés.** La vitesse, la position et la mémoire du pilote sont conservées d'un tour à l'autre. Seules
ses décisions sont renouvelées, dans la ligne droite avant le premier freinage. Ces tours ne sont donc plus
indépendants : les [statistiques](STATISTICS.md#dépendance-entre-les-tours) en tiennent compte.

## Repère commun

Deux voitures côte à côte ont parcouru des distances différentes si leurs lignes diffèrent. Chaque position est
donc projetée sur **l'axe du circuit**, par la méthode de Newton :

```text
f(s) = (p − c(s)) · T(s) = 0        n = (p − c(s)) · N(s)
```

`c(s)` est l'axe, `T` et `N` sa tangente et sa normale, `p` la voiture.

| Grandeur | Sens |
| --- | --- |
| `track_distance_m` | Position dans le tour, de 0 à la longueur du circuit |
| `progress_m` | La même, cumulée sur tous les tours. Négative avant la première ligne |
| `lateral_offset_m` | Distance à l'axe, positive à gauche |
| `driven_m` | Distance réellement parcourue |

La projection reste dans le bon tour, sans saut sur la ligne de départ.

## Deux ordres à ne pas confondre

- `progress_order()` classe les voitures par progression : qui a fait le plus de chemin.
- `spatial_order()` les donne dans l'ordre où on les rencontre le long du circuit. La première peut avoir un
  tour de retard.

Aucun n'est un classement de course : les départs différés, les pénalités et les règles n'existent pas.
`gap_s` donne l'écart en secondes entre deux voitures **au même endroit**, ce qu'une distance ne dit pas.

## Tirages indépendants

Chaque voiture a sa graine, et le tour `n` son propre générateur `SeedSequence([graine, n])`. Ajouter, retirer ou
réordonner des voitures ne change aucun tirage. Deux voitures identiques avec le même pilote et la même graine
font exactement les mêmes tours : leur donner deux graines différentes.

## Analyser une voiture

`result.session("cautious")` donne les tours d'une voiture sous la forme attendue par les
[statistiques](STATISTICS.md), les [diagnostics](DIAGNOSTICS.md) et l'[ingénieur](ENGINEER.md). La télémétrie
n'est gardée que si la simulation est créée avec `telemetry=True`.

## Exports

| Fichier | Contenu |
| --- | --- |
| `multicar.json` | Circuit, voitures, pilotes, graines, états, ordre de progression ([schéma](schemas/multicar.schema.json)) |
| `positions.csv` | Une ligne par voiture et par instant, toutes les 0,1 s, dans l'ordre du temps |
| `laps.csv` | Un tour par ligne, avec son début sur l'horloge commune |
| `events.csv` | Erreurs, avec la voiture et le tour |

`multicar.json` contient `"interactions": false`. `positions.csv` suffit à une animation : l'horloge, la position
et le cap déduit de deux points y sont.

## Coût

| Voitures | Préparation | 2 tours, 137 à 170 s simulées | Mémoire |
| ---: | ---: | ---: | ---: |
| 1 | 0,8 s | 0,1 s | 3 Mo |
| 5 | 2,0 s | 0,8 s | 11 Mo |
| 10 | 1,7 s | 1,4 s | 20 Mo |
| 20 | 2,0 s | 2,9 s | 37 Mo |

Le coût est proportionnel au nombre de voitures : 10 à 15 µs par voiture et par pas. La préparation dépend du
nombre de couples voiture et pilote **distincts**, car les voitures identiques partagent leur plan. Mesures :
[benchmark_cars.csv](../reports/benchmarks/phase_03/benchmark_cars.csv).

## Préparer les interactions

L'option `interactions=True` existe et **refuse** de fonctionner, plutôt que d'être ignorée. Les points d'entrée
prévus pour la phase 04 :

| Besoin | Point d'entrée |
| --- | --- |
| Savoir qui est autour | Entre deux pas, où tous les états sont connus au même instant |
| Modifier une force, par exemple la traînée | Limites données par `DrivingPlan` à `DrivenCar.step` |
| Changer de ligne ou de vitesse visée | `LapIntention`, aujourd'hui tirée une fois par tour |
| Grille et drapeaux | Départ de `DrivenCar` et arrêt de la simulation |

Avec des interactions, l'ordre des voitures dans la boucle ne devra pas avantager la première : il faudra lire
tous les états, décider, puis avancer toutes les voitures. La séparation entre états et avance le permet, mais ce
n'est ni écrit ni essayé.

## Limites

- Deux voitures peuvent occuper la même place. C'est voulu, et sans portée physique.
- Une voiture est un point, sans largeur ni longueur.
- La ligne et le plan de vitesse sont fixés d'avance.
- Pas de carburant, d'usure ni de météo : les tours se ressemblent plus que dans une vraie course.

## Vérifications

`tests/integration/test_multicar.py` : voitures seules ou ensemble, identiques bit pour bit ; ordre et retards
sans effet ; premier tour égal à celui d'une session ; continuité entre les tours ; horodatage commun ; arrêt et
reprise ; tour non valide ; abandon ; projection retrouvée partout ; lignes parallèles ; export conforme.
`tests/unit/test_car.py` : avance pas à pas ou en une fois, continuité du temps et de la vitesse.
