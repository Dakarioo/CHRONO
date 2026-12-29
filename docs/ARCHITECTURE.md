# Architecture

## Modules

| Module | Responsabilité |
| --- | --- |
| `chrono.core` | Exceptions, contrôles de valeurs, lecture stricte du YAML et du JSON |
| `chrono.vehicles` | Paramètres d'un véhicule et leur validation, sans aucun calcul physique |
| `chrono.tracks` | Géométrie continue d'un circuit, échantillonnage régulier, secteurs et virages |
| `chrono.physics` | Environnement, chaîne de traction, forces et limites d'accélération |
| `chrono.simulation` | Profil de vitesse, tour complet, dérivées du temps au tour, relecture indépendante |
| `chrono.telemetry` | Canaux, résultat structuré, export CSV et JSON, trace d'un tour, comparaison de deux tours |
| `chrono.trajectories` | Lignes décalées de l'axe, contrôles géométriques, fichiers |
| `chrono.optimization` | Recherche d'une ligne ou d'un réglage |
| `chrono.drivers` | Pilotes virtuels, voiture conduite pas à pas, sessions |
| `chrono.analysis` | Statistiques, mesures par virage, comparaison de plusieurs tours, simulations contrefactuelles |
| `chrono.diagnostics` | Règles, seuils et diagnostics |
| `chrono.engineer` | Rapport dont chaque phrase cite ses mesures |
| `chrono.multicar` | Plusieurs voitures sur une horloge commune |
| `chrono.racing` | Courses : grille, trafic, aspiration, dépassements, classement, événements, exports |
| `chrono.replay` | Paquets de relecture : préparation, lecture, comparaison avec la course |
| `chrono.validation` | Solutions exactes, benchmark, convergence, figures statiques |
| `chrono.cli`, `chrono.commands`, `chrono.race_commands`, `chrono.replay_commands`, `chrono.console` | Ligne de commande : lit les options, appelle le moteur, affiche |

Le lecteur de courses, dans `replay/`, est une page Web séparée du paquet Python : voir
[Lecteur de courses](#lecteur-de-courses).

Les fichiers des véhicules, circuits, pilotes et courses fournis sont dans `chrono/configs/`. Ils se trouvent dans le
paquet, et non à la racine du dépôt, pour rester disponibles après une installation par `pip`.

## Parcours d'une simulation

1. `load_vehicle` et `load_track` lisent, valident et construisent des objets immuables.
2. `Track.mesh` échantillonne la courbure à pas constant.
3. `create_dynamics` choisit le modèle physique et rassemble les coefficients du véhicule.
4. `solve_closed_profile` calcule la vitesse à chaque nœud, puis vérifie chaque contrainte.
5. `simulate_lap` en déduit le temps, les forces et la télémétrie dans un `LapResult`.
6. `LapResult.export` écrit les fichiers.

## Dépendances entre modules

```text
core  <  vehicles, tracks  <  physics  <  simulation, telemetry  <  trajectories
      <  optimization, drivers  <  analysis  <  diagnostics  <  engineer
      <  multicar  <  racing  <  replay, validation  <  cli
```

Un module n'importe que ceux qui le précèdent. Le solveur ne sait donc rien des trajectoires ni des
pilotes. `LapPath` est le contrat qui les relie : tout objet qui donne une longueur, un maillage et une
description peut être simulé. Un circuit et une trajectoire le respectent tous les deux.

## Modules de recherche

`chrono.optimization` sépare cinq rôles.

| Fichier | Rôle |
| --- | --- |
| `problem.py` | Inconnues, bornes, géométrie et ses dérivées |
| `objectives.py` | Fonctions à minimiser, avec leur gradient |
| `methods.py` | Méthodes de minimisation, sans connaissance de la voiture |
| `trajectory.py` | Départs, budget, contrôles, comparaison, export |
| `setup.py` | Recherche d'un réglage |

`chrono.drivers` sépare le pilote (`model.py`), ses intentions pour un tour (`plan.py`), la voiture conduite pas à pas
(`car.py`), un tour entier (`driving.py`), les sessions (`session.py`) et les canaux (`telemetry.py`). Le plan utilise
le solveur du moteur avec l'adhérence à laquelle le pilote croit ; la conduite utilise la vraie.

## Modules d'analyse

| Étape | Fonction | Ce qu'elle garantit |
| --- | --- | --- |
| Tour commun | `lap_trace` | Tour calculé, piloté ou relu d'un fichier : même objet, même axe |
| Mesure | `corner_metrics`, `decompose` | Les phases couvrent le tour une fois |
| Statistiques | `analyze_session`, `compare_sessions` | Tours valides seulement, intervalles calibrés |
| Simulation | `explain_session` | Mêmes tirages avec et sans l'imperfection |
| Diagnostic | `diagnose_session` | Règles par tour, bilan qui s'additionne |
| Rapport | `engineer_report` | Aucun nombre sans mesure enregistrée |

Les analyses ne lisent que des `LapTrace` et des `SessionData`. Elles ne savent pas si les tours viennent d'un
calcul, d'un export ou d'une simulation à plusieurs voitures.

## Modules de course

`chrono.racing` ne contient ni physique, ni pilote, ni horloge : il relie ceux qui existent. Ses fichiers et ses trois
phases sont décrits dans [RACING.md](RACING.md#architecture) et [TRAFFIC.md](TRAFFIC.md#boucle-en-trois-phases).

Les diagnostics ne connaissent pas la course non plus. `chrono.analysis.influence` définit la seule question qu'ils
posent : « une autre voiture a-t-elle changé ce virage ? ». La course y répond ; une session sans course n'a rien à
fournir.

## Lecteur de courses

```text
chrono.racing -> export d'une course -> chrono.replay -> paquet -> replay/ (React, TypeScript)
```

`chrono.replay` lit une course par la fonction publique `read_race`, et le circuit par `chrono.tracks`. Il ne change ni la
course ni ses fichiers. Le moteur ne le connaît pas.

`replay/` ne lit que des [paquets](REPLAY_FORMAT.md). Aucune formule du moteur n'y est réécrite : la géométrie du circuit
arrive en coordonnées, et chaque nombre affiché est une valeur enregistrée. La seule opération propre au lecteur est
l'[interpolation](REPLAY_DEVELOPMENT.md#interpolation) d'une voiture entre deux relevés. Son organisation est décrite
dans [REPLAY_DEVELOPMENT.md](REPLAY_DEVELOPMENT.md#organisation).

### Laboratoire d'identités

`replay/src/identity-lab/` est une seconde page du même site. Elle reprend du lecteur la lecture des paquets, l'horloge, la
position des voitures et la caméra. Le lecteur n'importe rien d'elle : on peut la retirer sans le modifier, à un lien près.

```text
données, horloge, positions du lecteur
   -> facts.ts  : ce qui s'affiche, une seule fois pour les quatre directions
   -> kit/      : carte, commandes et courbes sans apparence
   -> wall/ timing/ plate/ poster/ : jetons, signes, peintre de la carte et trois écrans chacun
```

Un peintre reçoit les positions déjà calculées. Il choisit des traits et des couleurs, et ne peut pas déplacer une voiture.
Les directions sont décrites dans [IDENTITY_LAB.md](IDENTITY_LAB.md).

## Choix de conception

**Une seule écriture de chaque formule.** Les forces sont des fonctions scalaires dans
`physics/dynamics.py`. Le solveur traite les nœuds un par un, un cas où les nombres Python simples sont
bien plus rapides que des tableaux. La télémétrie appelle les mêmes fonctions.

**Variable `u = v²`.** L'équation du mouvement et les forces aérodynamiques sont linéaires en `u`. Les
fonctions physiques prennent donc `u` en entrée ; l'API publique et les exports n'exposent que des
vitesses.

**Un modèle physique est une classe.** `VehicleDynamics` (1.0) et `AxleDynamics` (2.0) offrent les mêmes
fonctions. Le solveur, la télémétrie, l'optimiseur et les pilotes ne savent pas lequel est utilisé.

**Méthode d'optimisation propre.** À budget égal, la méthode générale L-BFGS-B de SciPy trouve le même
temps sur le circuit technique, mais une ligne plus lente de 0,49 s sur le rapide et de 0,76 s sur
l'ovale : voir les [mesures](../reports/benchmarks/phase_02/RESULTS.md). La méthode retenue tient en
200 lignes, sans dépendance supplémentaire.

**Pas de compilation à la volée.** Sur le circuit le plus long, un tour prend environ 0,4 s et une évaluation de
trajectoire 0,1 s. Une recherche complète dure environ 15 s sur le circuit technique et 30 s sur le rapide. Numba ou
JAX n'ont pas été ajoutés : le gain ne justifie pas encore une dépendance de plus.

**Une seule conduite.** Une session et une simulation à plusieurs voitures appellent la même fonction
`DrivenCar.step`. Il n'y a pas deux moteurs à garder d'accord. La voiture de course hérite de `DrivenCar` : elle change
sa table de vitesses, sa limite d'accélération et sa traînée, pas ses équations.

**Règles séparées de la physique.** Le classement ne reçoit que des distances, des tours et des instants. Il peut changer
sans toucher à une force, et l'inverse.

**Contrôleur sans pouvoir.** La recherche des contacts lit les positions et ne corrige rien. Un défaut du trafic ne peut
donc pas être masqué par ce qui le mesure.

**Phrases sans chiffre.** Le rapport refuse un modèle de phrase qui contient un chiffre. Une valeur ne peut donc
pas être écrite sans la mesure dont elle vient.

**Résultats transmissibles.** Tous les résultats se sérialisent avec `pickle` : une étude peut répartir ses
calculs entre plusieurs processus. Fixer alors `OPENBLAS_NUM_THREADS=1`, sinon les processus se gênent.

**Un paquet, pas un serveur.** Le lecteur aurait pu interroger un programme Python. Des fichiers prêts à lire le rendent
utilisable sans Python, publiable tel quel, et comparable à l'export valeur par valeur.

**Validation sans dépendance supplémentaire.** Les classes de paramètres contrôlent leurs valeurs.
Une clé inconnue, absente ou dupliquée est une erreur : une faute de frappe ne peut pas être ignorée.

**Pas de pandas.** L'export CSV tient en quelques lignes et `telemetry["speed_mps"]` donne un tableau
NumPy. Les fichiers se lisent directement avec pandas ou Polars.

**Dépendances.** NumPy, SciPy (splines, moindres carrés bornés, Nelder-Mead) et PyYAML. Matplotlib est
facultatif, dans l'extra `plots`.

## API publique

| Usage | Fonctions | Résultat |
| --- | --- | --- |
| Charger | `load_vehicle`, `load_track`, `load_driver`, `load_trajectory`, `list_vehicles`, `list_tracks`, `list_drivers` | `Vehicle`, `Track`, `Driver`, `Trajectory` |
| Simuler | `simulate_lap`, `simulate_session`, `replay_lap` | `LapResult`, `SessionResult` |
| Chercher | `optimize_trajectory`, `optimize_setup` | `OptimizationResult`, `SetupResult` |
| Décrire un circuit | `track_layout`, `detect_corners` | `TrackLayout` |
| Comparer | `compare_laps`, `compare_many`, `compare_sessions` | `LapComparison`, et résultats des modules d'analyse |
| Analyser | `analyze_session`, `explain_session`, `restore_session` | `SessionAnalysis`, `CounterfactualAnalysis`, `SessionResult` |
| Diagnostiquer | `diagnose_performance`, `diagnose_session`, `diagnose_setup`, `engineer_report` | `Diagnosis`, `Finding`, `EngineerReport` |
| Plusieurs voitures | `simulate_together`, `MultiCarSimulation`, `CarEntry`, `read_multicar` | `MultiCarResult`, `MultiCarExport` |
| Courir | `RaceSimulation`, `load_race`, `list_races`, `read_race` | `RaceResult`, `RaceExport` |
| Revoir, dans `chrono.replay` | `prepare_replay`, `read_replay`, `check_replay` | Manifeste, `ReplayPackage`, liste de `ReplayCheck` |

S'y ajoutent `Environment`, `SimulationSettings`, `RaceSettings`, `GridSettings`, `RaceRules`, `Slipstream`, `DiagnosticThresholds` et `ChronoError`. Le reste peut changer sans
préavis avant la version 1.0.

## Erreurs

Toutes dérivent de `ChronoError`.

| Exception | Cause | Code de sortie |
| --- | --- | ---: |
| `ConfigurationError` | Valeur, clé ou réglage invalide | 2 |
| `ResourceNotFoundError` | Véhicule, circuit ou pilote introuvable | 2 |
| `TrackGeometryError` | Circuit ouvert, point anguleux, piste trop étroite, ligne hors limites | 2 |
| `SolverError` | Problème physiquement impossible | 3 |
| `ConvergenceError` | Itérations non convergées ou contrainte non respectée | 3 |
| `ExportError` | Écriture impossible | 3 |

## Versions

`chrono/_version.py` porte les numéros du paquet, du modèle physique, du comportement des pilotes, du modèle de course et
des formats d'export. Chaque fichier JSON contient ceux dont il dépend.

`PHYSICS_MODEL_VERSION` change dès que les mêmes entrées peuvent donner un autre résultat. Neuf tours de
référence par version du modèle signalent tout changement involontaire. Le modèle 1.0.0 reproduit les
siens à moins de 10⁻⁹ s près. Des sessions de la version 0.2.0 jouent le même rôle pour les pilotes, et des fichiers
exportés par les versions 0.2.0 et 0.3.0 sont relus par les tests.
