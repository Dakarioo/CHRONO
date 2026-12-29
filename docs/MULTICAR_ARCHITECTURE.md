# Simulation à plusieurs voitures

Plusieurs voitures roulent sur le même circuit avec une horloge commune. Dans `simulate_together` et
`chrono multicar`, **elles ne se voient pas** : ni contact, ni aspiration, ni dépassement, ni classement. Rouler
ensemble ne change rien à chaque voiture prise seule. Les [courses](RACING.md) ajoutent les interactions sur cette même
horloge.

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
950 tours. `RacingCar`, la voiture des courses, est une `DrivenCar` : seule sur la piste, elle refait les mêmes tours bit
pour bit (scénario `regression`).

## Horloge

```text
tant qu'une voiture roule :
    interactions.decide()                     # course seulement : tous les états, avant tout mouvement
    pour chaque voiture dont le départ est passé :
        enregistrer sa position si nécessaire, puis avancer d'un pas
    horloge = horloge + un pas
    interactions.settle()                     # course seulement : ordre, événements
```

- Le temps est compté en nombre entier de pas. Aucune erreur d'arrondi ne s'accumule, et tous les états d'un
  même pas sont pris au même instant.
- Un retard au départ est un multiple du pas de temps.
- Une voiture qui abandonne ou qui finit n'arrête pas les autres.
- Une simulation arrêtée tôt peut reprendre. Le résultat est celui d'une simulation sans arrêt.

Chaque voiture part au dernier virage avant la ligne, à la vitesse de son pilote, puis enchaîne ses tours. Ce
n'est pas un départ de course : la [grille](GRID.md) appartient aux courses.

**Tours enchaînés.** La vitesse, la position et la mémoire du pilote sont conservées d'un tour à l'autre. Seules
ses décisions sont renouvelées, dans la ligne droite avant le premier freinage. Ces tours ne sont donc plus
indépendants : les [statistiques](STATISTICS.md#dépendance-entre-les-tours) en tiennent compte.

**Correction de la version 0.4.0.** Jusqu'à la version 0.3.0, la ligne du pilote sautait de quelques centimètres quand
ses décisions étaient renouvelées. Elle est maintenant continue. Le premier tour est inchangé bit pour bit. Les suivants
changent de 17 ms au plus dans les cas mesurés, et `run_id` change pour toute série de deux tours enchaînés ou plus. Les
anciens exports restent lisibles.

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

Aucun n'est un classement de course : pour cela, voir [CLASSIFICATION.md](CLASSIFICATION.md).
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

`positions.csv` suffit à une animation : l'horloge, la position et le cap y sont.

**Version 1.1.0 du format.** Elle ajoute la colonne `heading_rad`, le cap de la voiture, dérive comprise.
`"interactions"` vaut `true` dans le dossier d'une course et `false` ailleurs. Rien n'est retiré : `read_multicar` relit
les exports 1.0.0, où le cap est absent, et accepte aussi les positions compressées ou binaires d'une course.

**Version 1.2.0.** Elle ajoute à `events.csv` la colonne `track_corner`, le numéro du virage sur la carte, vide en ligne
droite. `corner` reste le rang de la zone de freinage.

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

## Brancher des interactions

`MultiCarSimulation(..., interactions=objet)` accepte tout objet qui respecte le protocole `Interactions`. Les courses en
sont une implémentation, `RaceControl`.

| Méthode | Appel | Usage dans une course |
| --- | --- | --- |
| `identity()` | Une fois | Empreinte ajoutée aux identifiants |
| `enter(nom, plan, créer)` | Une fois par voiture | Fournir une `RacingCar`, placée sur la grille |
| `decide(pas)` | Avant tout mouvement | Observer, décider, limiter l'accélération, régler la traînée |
| `settle(pas)` | Après tous les mouvements | Chronométrer, classer, noter les événements |

Tous les états sont lus avant que la première voiture ne bouge. L'ordre des voitures dans la boucle n'avantage donc
personne.

## Limites

- Sans interactions, deux voitures peuvent occuper la même place. C'est voulu, et sans portée physique.
- La ligne et le plan de vitesse sont fixés d'avance.
- Pas de carburant, d'usure ni de météo : les tours se ressemblent plus que dans une vraie course.

## Vérifications

`tests/integration/test_multicar.py` : voitures seules ou ensemble, identiques bit pour bit ; ordre et retards
sans effet ; premier tour égal à celui d'une session ; continuité entre les tours ; horodatage commun ; arrêt et
reprise ; tour non valide ; abandon ; projection retrouvée partout ; lignes parallèles ; export conforme.
`tests/unit/test_car.py` : avance pas à pas ou en une fois, continuité du temps et de la vitesse.
