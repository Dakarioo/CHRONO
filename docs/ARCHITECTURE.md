# Architecture

## Modules

| Module | Responsabilité |
| --- | --- |
| `chrono.core` | Exceptions, contrôles de valeurs, lecture stricte du YAML et du JSON |
| `chrono.vehicles` | Paramètres d'un véhicule et leur validation, sans aucun calcul physique |
| `chrono.tracks` | Géométrie continue d'un circuit, puis échantillonnage régulier |
| `chrono.physics` | Environnement, chaîne de traction, forces et limites d'accélération |
| `chrono.simulation` | Profil de vitesse, tour complet, relecture temporelle indépendante |
| `chrono.telemetry` | Canaux, résultat structuré, export CSV et JSON |
| `chrono.validation` | Solutions exactes, benchmark, convergence, figures statiques |
| `chrono.cli` | Ligne de commande : lit les options, appelle le moteur, affiche |

Les fichiers des véhicules et circuits fournis sont dans `chrono/configs/`. Ils se trouvent dans le
paquet, et non à la racine du dépôt, pour rester disponibles après une installation par `pip`.

## Parcours d'une simulation

1. `load_vehicle` et `load_track` lisent, valident et construisent des objets immuables.
2. `Track.mesh` échantillonne la courbure à pas constant.
3. `VehicleDynamics` rassemble les coefficients d'un véhicule dans un environnement.
4. `solve_closed_profile` calcule la vitesse à chaque nœud, puis vérifie chaque contrainte.
5. `simulate_lap` en déduit le temps, les forces et la télémétrie dans un `LapResult`.
6. `LapResult.export` écrit les fichiers.

## Choix de conception

**Une seule écriture de chaque formule.** Les forces sont des fonctions scalaires dans
`physics/dynamics.py`. Le solveur traite les nœuds un par un, un cas où les nombres Python simples sont
bien plus rapides que des tableaux. La télémétrie appelle les mêmes fonctions.

**Variable `u = v²`.** L'équation du mouvement et les forces aérodynamiques sont linéaires en `u`. Les
fonctions physiques prennent donc `u` en entrée ; l'API publique et les exports n'exposent que des
vitesses.

**Validation sans dépendance supplémentaire.** Les classes de paramètres contrôlent leurs valeurs.
Une clé inconnue, absente ou dupliquée est une erreur : une faute de frappe ne peut pas être ignorée.

**Pas de pandas.** L'export CSV tient en quelques lignes et `telemetry["speed_mps"]` donne un tableau
NumPy. Les fichiers se lisent directement avec pandas ou Polars.

**Dépendances.** NumPy, SciPy (spline périodique, recherche de racine) et PyYAML. Matplotlib est
facultatif, dans l'extra `plots`.

## API publique

`chrono` exporte `load_vehicle`, `load_track`, `list_vehicles`, `list_tracks`, `simulate_lap`,
`replay_lap`, `Vehicle`, `Track`, `Environment`, `SimulationSettings`, `LapResult` et `ChronoError`. Le
reste peut changer sans préavis avant la version 1.0.

## Erreurs

Toutes dérivent de `ChronoError`.

| Exception | Cause | Code de sortie |
| --- | --- | ---: |
| `ConfigurationError` | Valeur, clé ou réglage invalide | 2 |
| `ResourceNotFoundError` | Véhicule ou circuit introuvable | 2 |
| `TrackGeometryError` | Circuit ouvert, point anguleux, segment nul | 2 |
| `SolverError` | Problème physiquement impossible | 3 |
| `ConvergenceError` | Itérations non convergées ou contrainte non respectée | 3 |
| `ExportError` | Écriture impossible | 3 |

## Versions

`chrono/_version.py` porte trois numéros : le paquet, le modèle physique et le format des exports.
`PHYSICS_MODEL_VERSION` change dès que les mêmes entrées peuvent donner un autre résultat. Un test de
non-régression sur neuf tours de référence signale tout changement involontaire.
