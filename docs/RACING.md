# Courses

Une course réunit une grille, un départ arrêté, du trafic, une aspiration, des dépassements, un classement et un journal.
Tout vient d'une simulation pas à pas : aucun résultat n'est tiré au sort ni ajusté pour être spectaculaire.

> CHRONO reste un moteur expérimental. Les voitures et les pilotes sont fictifs, et le moteur est
> [6,9 % trop rapide](VALIDATION.md#comparaison-à-des-mesures-réelles) face à une vraie voiture. **Une course simulée ne
> prédit aucune course réelle.**

## Lancer une course

```bash
chrono race list
chrono race grid sprint
chrono race run sprint --events -o outputs/sprint
chrono race show outputs/sprint
chrono race replay outputs/sprint
chrono race engineer outputs/sprint 4 --alone
chrono race validate overtake slipstream
```

| Commande | Rôle |
| --- | --- |
| `race list` | Courses fournies |
| `race grid COURSE [--json]` | Grille de départ |
| `race run COURSE [-n TOURS] [--seed N] [-o DOSSIER] [--positions FORMAT] [--events]` | Simuler, afficher le classement, exporter |
| `race show DOSSIER [--events]` | Relire une course exportée |
| `race replay DOSSIER` | Refaire la course avec les mêmes paramètres et comparer. Code de sortie 1 si elle diffère |
| `race engineer COURSE NUMÉRO [--alone]` | Effet du trafic et rapport d'ingénieur d'une voiture |
| `race validate [SCÉNARIO...]` | Scénarios de validation. Code de sortie 1 en cas d'échec |

`COURSE` est une course fournie, un fichier ou le dossier d'une course exportée.

En Python :

```python
from chrono import RaceSimulation

race = RaceSimulation(track="technical", laps=3, seed=42)
race.add_entry(car="club_sport", driver="racer_steady", number=7)
race.add_entry(car="touring_race", driver="racer_bold", number=12)
result = race.run()

for line in result.classification:
    print(line.position, line.car, line.status, line.total_time_s, line.overtakes)
for event in result.events:
    print(event.time_s, event.type, event.cars, event.data)
result.export("outputs/race", positions="npz")
```

| Résultat | Contenu |
| --- | --- |
| `result.classification`, `result.events`, `result.attempts`, `result.contacts` | Classement final, journal, tentatives, chevauchements |
| `result.history` | Classement provisoire toutes les secondes |
| `result.positions("car07")` | Trajectoire d'une voiture, position et situation |
| `result.traffic("car07")` | Effet des autres voitures sur chaque tour |
| `result.alone("car07")` | La même course sans les autres, pour mesurer le coût du trafic |
| `result.session("car07")` | Tours lancés, pour les diagnostics (`telemetry=True`) |
| `result.digest` | Empreinte : deux courses qui la partagent sont identiques bit pour bit |

## Fichier de course

YAML ou JSON. Un champ inconnu est refusé.

```yaml
name: Duel au lac
track: ../tracks/named_corners.yaml   # identifiant, fichier ou définition complète
laps: 2
seed: 8
settings:
  grid: {columns: 2, spacing_m: 9.0, pole_side: right}
  rules: {classified_share: 0.5}
entries:
  - {number: 7, car: club_sport, driver: racer_patient}
  - {number: 12, car: touring_race, driver: racer_steady}
```

Les chemins partent du dossier du fichier. Exemple complet :
[lake_duel.yaml](../examples/races/lake_duel.yaml).

| Champ | Rôle |
| --- | --- |
| `track`, `laps`, `entries` | Obligatoires |
| `name`, `description`, `seed` | Facultatifs. Graine 0 par défaut |
| `environment`, `simulation` | Densité de l'air, adhérence, pas du maillage |
| `entries[].number`, `car`, `driver` | Obligatoires. Un numéro est unique |
| `entries[].grid` | Position de départ, pour toutes les voitures ou aucune |
| `entries[].starts` | `false` : non-partant |
| `entries[].retires_after` | Abandon prévu, en tours. Un scénario écrit, jamais un tirage |

| Réglage (`settings`) | Défaut | Document |
| --- | --- | --- |
| `grid` | 2 colonnes, 8 m | [GRID.md](GRID.md) |
| `rules` | 90 % des tours, drapeau pour tous | [CLASSIFICATION.md](CLASSIFICATION.md) |
| `slipstream` | −30 % de traînée au plus | [SLIPSTREAM.md](SLIPSTREAM.md) |
| `overtaking` | `true` | [OVERTAKING.md](OVERTAKING.md) |
| `hold_share` | 0,6 | [GRID.md](GRID.md#accélération) |
| `time_step_s` | 0,01 s | Pas de la physique |
| `decision_period_s` | 0,1 s | Entre deux décisions tactiques |
| `sampling_s`, `history_s` | 0,1 s et 1 s | Positions et classements enregistrés |

Le [trafic](TRAFFIC.md) n'a pas de réglage de course : les distances appartiennent aux pilotes.

## Architecture

`chrono.racing` ajoute ce qui relie les voitures. Le solveur, les pilotes et l'horloge commune viennent des autres
modules et ne savent rien de la course.

| Fichier | Rôle |
| --- | --- |
| `race.py`, `settings.py`, `config.py` | Inscriptions, réglages, fichiers |
| `grid.py`, `start.py`, `lines.py` | Emplacements, réactions, lignes et changements de ligne |
| `car.py` | Voiture de course : `DrivenCar`, plus départ, lignes, limite et sillage |
| `observation.py` | Ce que chacun voit, figé pour tout un instant |
| `traffic.py`, `slipstream.py`, `overtaking.py` | Lois : suivi, traînée, prévision d'un dépassement |
| `tactics.py` | Décisions et arbitrage |
| `footprint.py`, `monitor.py` | Géométrie des voitures, recherche des contacts |
| `classification.py`, `events.py` | Règles, ordre, écarts, journal |
| `control.py` | Enchaîne les trois phases, enregistre |
| `results.py`, `context.py`, `export.py` | Résultat, effet du trafic, fichiers |
| `scenarios.py` | Validation |

`MultiCarSimulation(..., interactions=...)` est le seul point de contact avec l'horloge commune. Sans lui, la simulation
de la phase 03 est inchangée, bit pour bit.

## Exports

| Fichier | Contenu |
| --- | --- |
| `race_result.json` | Classement, tentatives, contacts, trafic par tour, configuration complète ([schéma](schemas/race_result.schema.json)) |
| `race_events.json` | Journal ([schéma](schemas/race_events.schema.json)) |
| `classification.csv` | Classement final |
| `classification_history.csv` | Classement provisoire, toutes les secondes |
| `positions.csv`, `.csv.gz` ou `.npz` | Toutes les voitures, dix fois par seconde |
| `multicar.json`, `laps.csv`, `events.csv` | Fichiers de toute [simulation à plusieurs voitures](MULTICAR_ARCHITECTURE.md#exports) |

`positions` a les colonnes d'une simulation à plusieurs voitures ([TELEMETRY.md](TELEMETRY.md#positionscsv)), plus
`position` et `state`. `state` vaut `grid`, `launch`, `return`, `attack`, `free`, `behind`, `held`, `finished` ou
`retired`.

Taille pour 20 voitures et 10 tours, soit 131 074 lignes de positions :

| `--positions` | Taille | Écriture | Relecture |
| --- | ---: | ---: | ---: |
| `csv` | 12,7 Mo | 0,61 s | 0,72 s |
| `csv.gz` | 4,5 Mo | 2,19 s | 0,78 s |
| `npz` | 8,4 Mo | 0,64 s | 0,11 s |
| `none` | 0 | | |

Les autres fichiers pèsent 2,1 Mo. `sampling_s` règle la fréquence des positions.

`race_result.json` contient le circuit, les voitures et les pilotes en entier. Il suffit donc pour refaire la course,
même si les fichiers d'origine ont changé. `read_race` relit un dossier et refuse une version majeure inconnue.

Pour voir la course, `chrono replay prepare` transforme ce dossier en [paquet](REPLAY_FORMAT.md) pour
[CHRONO Replay](REPLAY.md). Il faut les positions, dans n'importe lequel des trois formats.

### Numéro d'un virage et zone de freinage

Un virage pris à fond a un numéro sur la carte, mais aucune zone de freinage. Sur le circuit `fast`, la deuxième zone de
freinage est ainsi le virage 3. Les exports donnent les deux :

| Où | Numéro de la carte (`chrono corners`) | Rang de la zone de freinage |
| --- | --- | --- |
| Tentatives et leurs événements | `corner` | `braking_zone` |
| `events.csv`, erreurs des pilotes | `track_corner`, vide en ligne droite | `corner` |

`events.csv` garde les noms des [sessions](TELEMETRY.md), où `corner` était déjà le rang.

### Version 1.1.0 du format

- **`corner` d'une tentative** : en 1.0.0, c'était le rang de la zone de freinage. Ce rang s'appelle maintenant
  `braking_zone`.
- **`laps_down` de l'historique** : une voiture arrivée ou arrêtée compte ses tours terminés, comme dans le classement
  final. En 1.0.0, il pouvait manquer un tour.
- **Le reste ne change pas** : mêmes positions, mêmes temps, même empreinte. L'empreinte compte toujours un virage par
  sa zone de freinage, donc une course 1.0.0 refaite avec `chrono race replay` sur la même machine
  redonne la sienne.

`read_race` lit les deux versions sans rien convertir. Une valeur d'un ancien export garde son ancien sens : regarder
`version`, ou la présence de `braking_zone`.

## Effet du trafic sur un tour

| Champ | Sens |
| --- | --- |
| `kind` | `free` : personne ; `influenced` : une voiture proche ou son sillage ; `hindered` : le pilote a ralenti ou quitté sa ligne |
| `behind_s` | Temps à moins de 1,5 s d'une voiture |
| `held_s` | Temps où le trafic limite l'accélération |
| `slipstream_s` | Temps avec au moins 1 % de traînée en moins |
| `aside_s` | Temps hors de l'axe |
| `beside_s` | Temps sur l'axe exact à cause d'une voiture décalée |
| `danger_s` | Temps en freinage d'urgence |

L'[ingénieur virtuel](ENGINEER.md#tours-de-course) s'en sert pour ne pas prendre un pilote bloqué pour un pilote lent.

## Coût

Mesuré sur un seul cœur d'un Intel Core Ultra 9 185H, médiane de trois courses :

| Voitures × tours | Calcul | Temps simulé | Par voiture et par pas |
| --- | ---: | ---: | ---: |
| 2 × 3 | 1,5 s | 194 s | 39 µs |
| 8 × 3 | 6,6 s | 248 s | 40 µs |
| 20 × 3 | 23,8 s | 259 s | 55 µs |
| 20 × 10 | 76,9 s | 690 s | 59 µs |

S'ajoute la préparation des couples voiture et pilote : 0,9 s par couple différent. Une course de 20 voitures sur 10 tours
demande 291 Mo de mémoire, 414 Mo avec la télémétrie complète. Où passe le temps :
[RESULTS.md](../reports/benchmarks/phase_04/RESULTS.md#où-passe-le-temps).

## Reproductibilité

La même course donne les mêmes bits sur la même machine et avec les mêmes versions. D'un système à l'autre, les derniers
chiffres d'une racine ou d'un sinus peuvent changer. Une course amplifie alors cette différence, comme une vraie : un
autre dépassement, un autre ordre. `race replay` le dit au lieu de le cacher.

`race_id` identifie les entrées : circuit, voitures, pilotes, réglages, graine, versions des modèles. `digest` identifie le
résultat.

## Limites

- Course sur l'**axe du circuit**. Une trajectoire optimisée n'est pas acceptée.
- Ni contact, ni dégât, ni débris. Un chevauchement est un défaut signalé.
- Ni pneus, ni carburant, ni arrêt, ni météo, ni voiture de sécurité, ni drapeau.
- Pas de défense, pas de dépassement par l'extérieur : voir [OVERTAKING.md](OVERTAKING.md#limites).
- Pas de perte d'appui derrière une voiture : voir [SLIPSTREAM.md](SLIPSTREAM.md#limites).
- Le peloton s'étire dans les premiers virages, passés en file.
- Une voiture qui finit ou abandonne disparaît aussitôt.
- Aucune course réelle n'a servi de comparaison. Le comportement est vérifié, il n'est pas validé.
