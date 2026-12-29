# Classement, arrivée et événements

## Pendant la course

La position sur le tour ne suffit pas : une voiture attardée peut rouler devant le meneur. L'ordre suit trois règles.

1. **Tours terminés.** Plus de tours, meilleure position.
2. **Distance.** À nombre de tours égal, une voiture prend la place d'une autre quand elle est *entièrement* devant. Côte
   à côte, l'ordre ne change pas.
3. **Ligne d'arrivée.** Deux voitures qui la franchissent pendant le même pas sont départagées par leur instant exact,
   interpolé dans le pas. Des instants égaux gardent l'ordre précédent.

À chaque passage sur la ligne, l'ordre est comparé aux tours terminés. Une contradiction arrête la simulation : ce serait
un défaut, pas un résultat.

### Écarts

Les écarts en temps sont lus **au même endroit**, sur des lignes de chronométrage tous les 50 m. L'écart entre deux
voitures est celui de leurs passages sur la dernière ligne franchie par celle de derrière.

| Champ de l'historique | Sens |
| --- | --- |
| `gap_leader_s`, `gap_ahead_s`, `gap_behind_s` | Écarts en secondes au meneur, à la voiture précédente et à la suivante |
| `laps_down` | Tours de retard sur le meneur |
| `behind_leader_m` | Retard en mètres, tours compris |
| `progress_m` | Distance depuis la ligne, négative sur la grille |

L'historique est enregistré toutes les secondes (`history_s`).

**Précaution de lecture.** L'écart au leader d'une voiture date de son passage sur sa dernière ligne de chronométrage.
Deux voitures côte à côte n'ont pas forcément franchi la même : leurs écarts peuvent donc différer de quelques dixièmes
de l'ordre du classement.

**Tours de retard.** Ils se comptent de deux façons :

- **en course**, le nombre de tours entiers entre la voiture et le meneur, à la distance. Une voiture juste derrière n'a
  donc pas un tour de retard au moment où le meneur passe la ligne ;
- **arrivée ou arrêtée**, la différence des tours terminés, comme dans le classement final. Le dernier relevé et le
  résultat donnent toujours la même valeur.

Dans les exports au format 1.0.0, la première règle servait partout : une voiture arrivée avec un tour de moins pouvait
y avoir 0 tour de retard.

## Arrivée

Règle par défaut, générique :

- la course se termine quand le meneur a parcouru tous ses tours ;
- les autres s'arrêtent à leur prochain passage sur la ligne, avec leurs tours (`flag_for_all: true`) ;
- une voiture est classée si elle a parcouru au moins 90 % des tours du vainqueur (`classified_share: 0.9`), même si elle
  a abandonné ensuite.

Avec `flag_for_all: false`, chacun termine tous ses tours. Ces règles sont des réglages (`settings.rules`). Elles
n'imitent aucun championnat.

| Statut | Sens | Position |
| --- | --- | --- |
| `finished` | À l'arrivée avec assez de tours | oui |
| `classified` | Abandon après assez de tours | oui |
| `not_classified` | À l'arrivée sans assez de tours | non |
| `retired` | Abandon avant | non |
| `not_started` | Inscrite, pas partie | non |

L'ordre final compte les tours, puis le temps. Les abandons suivent, par distance parcourue. Le temps total part du
signal.

`classification.csv` donne : position, voiture, numéro, pilote, véhicule, place de départ, statut, tours, temps total,
écart au vainqueur, tours de retard, meilleur tour et son numéro, dépassements réussis, attardés doublés, tentatives.

## Événements

`race_events.json` les donne dans l'ordre du temps. Aucun n'est ajouté après coup : chacun est écrit quand la
simulation vient de faire ce qu'il décrit.

| Type | Quand | Données |
| --- | --- | --- |
| `grid` | Avant le signal | Emplacements |
| `start` | Signal | Nombre de tours |
| `start_reaction` | Premier mouvement d'une voiture | |
| `overtake_attempt` | Décision | Tentative, côté, virage, écarts, avance prévue |
| `overtake`, `overtake_failed` | Issue | Tentative, issue, raison |
| `position_change` | Place gagnée | Cause, nouvelle position |
| `line_crossing` | Tour terminé | Tours, temps au tour |
| `best_lap` | Meilleur tour de la course jusque-là | Temps |
| `safety` | Freinage d'urgence | Écart |
| `contact` | Chevauchement | Durée, profondeur |
| `off_track` | Le centre de la voiture sort de la piste | |
| `retirement` | Abandon | `scenario` ou `lost_control` |
| `finish` | Arrivée d'une voiture | Tours, temps |
| `race_end` | Dernière voiture arrêtée | |

Chaque événement porte un identifiant, l'instant, le tour, la position provisoire, le lieu et les voitures concernées.
Format complet : [race_events.schema.json](schemas/race_events.schema.json).

## Vérifications

Le scénario `full_race` **rejoue le journal** depuis la grille : les changements de position doivent redonner l'ordre
final, et les passages sur la ligne les tours de chacun. `tests/unit/test_classification.py` essaie l'ordre et les
écarts sur des courses tirées au hasard, des voitures attardées, des passages simultanés et des abandons.
