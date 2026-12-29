# Exports et télémétrie

Chaque résultat a une méthode `export("dossier")`, appelée par l'option `--output` des commandes. Un
export précédent dans le même dossier est remplacé.

| Commande | Fichiers | Format et version |
| --- | --- | --- |
| `simulate` | `telemetry.csv`, `summary.json` | `schema_version` 1.2.0 |
| `optimize` | les précédents, `trajectory.json`, `trajectory.csv`, `optimization.json`, `convergence.csv` | `chrono-trajectory` 1.0.0, `chrono-optimization` 1.1.0 |
| `setup` | ceux de `simulate`, `setup.json`, `sensitivity.csv`, `vehicle.json` | `chrono-setup` 1.0.0 |
| `drive`, `session` | `session.json`, `laps.csv`, `zones.csv`, `events.csv`, `lap_NNN.csv`, dossier `engine` | `chrono-session` 1.1.0 |
| `compare` | `comparisons.json`, `deltas.csv`, et un sous-dossier par tour avec `comparison.json`, `comparison.csv` | `chrono-comparisons` 1.0.0, `chrono-comparison` 1.1.0 |
| `analyze` | `analysis.json`, `parts.csv` | `chrono-analysis` 1.0.0 |
| `diagnose` | `diagnosis.json`, `findings.csv` ; avec `--causes`, `counterfactual.json` et `counterfactual_zones.csv` ; avec `--setup`, `setup_findings.json` | `chrono-diagnosis`, `chrono-counterfactual` 1.0.0 |
| `engineer` | `report.json`, `report.md` | `chrono-report` 1.0.0 |
| `multicar` | `multicar.json`, `positions.csv`, `laps.csv`, `events.csv` | `chrono-multicar` 1.2.0 |

Chaque fichier JSON porte aussi la version de CHRONO et celle du modèle physique utilisé. Le fichier
`vehicle.json` d'un réglage et le fichier `trajectory.json` d'une ligne servent d'entrée aux autres
commandes.

**Anciens exports.** Les fichiers des versions 0.1.0 et 0.2.0 restent lisibles. Ce qu'ils ne contiennent pas est
signalé, jamais inventé : sans le dossier `engine`, un diagnostic utilise le meilleur tour comme référence. Un
numéro de version majeur inconnu est refusé.

## Un tour du moteur

`chrono simulate` écrit deux fichiers.

| Fichier | Contenu |
| --- | --- |
| `telemetry.csv` | Série complète du tour, une ligne par nœud du maillage |
| `summary.json` | Paramètres, résultats, diagnostics, avertissements et métadonnées |

La version du format est `schema_version` dans `summary.json`, actuellement **1.2.0**. Elle change dès
qu'une colonne ou un champ est ajouté, ou change de nom, d'unité ou de sens. La version 1.1.0 ajoute six
colonnes à la fin du fichier : les 19 colonnes de la version 1.0.0 gardent leur nom, leur ordre et leur
sens. La version 1.2.0 ajoute à `summary.json` la section `layout`, qui décrit les secteurs et les virages. Les
colonnes ne changent pas. Une grandeur que le modèle physique ne calcule pas reste vide.

## `telemetry.csv`

UTF-8, séparateur virgule, point décimal, dix chiffres significatifs. La dernière ligne répète l'état du
départ à la distance d'un tour complet : son temps est le temps au tour.

| Colonne | Unité | Description |
| --- | --- | --- |
| `time_s` | s | Temps écoulé depuis la ligne de départ |
| `distance_m` | m | Distance parcourue depuis la ligne de départ |
| `x_m` | m | Position X dans le repère local du circuit |
| `y_m` | m | Position Y dans le repère local du circuit |
| `heading_rad` | rad | Direction de la trajectoire, continue sur le tour |
| `curvature_1pm` | 1/m | Courbure de la trajectoire, positive à gauche |
| `speed_mps` | m/s | Vitesse |
| `speed_cap_mps` | m/s | Vitesse permise par l'adhérence latérale et la vitesse de pointe |
| `longitudinal_acceleration_mps2` | m/s² | Accélération longitudinale, constante jusqu'au nœud suivant |
| `lateral_acceleration_mps2` | m/s² | Accélération latérale, positive à gauche |
| `longitudinal_force_n` | N | Force longitudinale des pneus, négative au freinage |
| `lateral_force_n` | N | Force latérale des pneus, positive à gauche |
| `drag_force_n` | N | Traînée aérodynamique |
| `rolling_resistance_n` | N | Résistance au roulement |
| `downforce_n` | N | Appui aérodynamique |
| `grip_usage` | 1 | Utilisation de l'ellipse d'adhérence sur le segment suivant, à sa vitesse la plus élevée et à sa courbure moyenne (1 = limite) |
| `gear` | 1 | Rapport qui donne la plus grande force à cette vitesse |
| `engine_speed_rpm` | tr/min | Régime moteur sur ce rapport |
| `state` | texte | Facteur limitant sur le segment suivant (voir DrivingState) |
| `front_axle_load_n` | N | Charge verticale de l'essieu avant (modèle 2.x) |
| `rear_axle_load_n` | N | Charge verticale de l'essieu arrière (modèle 2.x) |
| `front_axle_usage` | 1 | Utilisation de l'ellipse de l'essieu avant, dans l'état de grip_usage (modèle 2.x) |
| `rear_axle_usage` | 1 | Utilisation de l'ellipse de l'essieu arrière, dans l'état de grip_usage (modèle 2.x) |
| `track_distance_m` | m | Abscisse le long de l'axe du circuit depuis le départ |
| `lateral_offset_m` | m | Écart à l'axe du circuit, positif à gauche |

L'accélération longitudinale est constante entre deux nœuds. Les colonnes de temps, de vitesse et de
distance se déduisent donc exactement l'une de l'autre.

### Valeurs de `state`

| Valeur | Sens |
| --- | --- |
| `cornering_limited` | L'adhérence latérale est utilisée à 99 % ou plus |
| `braking` | Les pneus transmettent une force de freinage |
| `traction_limited` | Pleine accélération, limitée par l'adhérence des roues motrices |
| `power_limited` | Pleine accélération, limitée par le moteur |
| `rev_limited` | Rupteur atteint sur le dernier rapport |
| `partial_throttle` | Force motrice intermédiaire, par exemple entre une accélération et un freinage |

L'ordre de ce tableau est l'ordre de priorité.

### Utilisation de l'adhérence

`grip_usage` est évalué comme dans le solveur : sur le segment, à sa vitesse la plus élevée et à sa
courbure moyenne. Il peut dépasser 1 de quelques dix-millièmes. En recalculant l'ellipse à un nœud, avec
la courbure locale, on trouve jusqu'à 1,02 au pas par défaut : c'est l'erreur de discrétisation, publiée
dans `diagnostics.max_nodal_grip_usage`.

## `summary.json`

Le schéma JSON complet est [schemas/summary.schema.json](schemas/summary.schema.json). Les tests
vérifient que chaque export le respecte.

- `simulation_id` est une empreinte des entrées et de la version du modèle. Deux simulations identiques
  portent le même identifiant.
- `runtime` regroupe la date, la durée de calcul et les versions. C'est la seule section qui varie entre
  deux exécutions identiques. `telemetry.csv` est identique à l'octet près sur une même machine.
- `trajectory` n'existe que si la voiture suit une trajectoire. La section donne sa méthode, sa marge et
  son origine.

## Une trajectoire

`trajectory.json` suffit à reconstruire la ligne : il contient la définition du circuit et les paramètres
du décalage latéral. `load_trajectory` le relit et refait tous les contrôles géométriques.
`trajectory.csv` en donne une version échantillonnée tous les mètres, bords compris, pour un affichage en
2D ou en 3D.

| Colonne | Unité | Description |
| --- | --- | --- |
| `distance_m` | m | Distance le long de la trajectoire depuis la ligne de départ |
| `track_distance_m` | m | Abscisse le long de l'axe du circuit |
| `lateral_offset_m` | m | Écart à l'axe, positif à gauche |
| `x_m` | m | Position X de la trajectoire |
| `y_m` | m | Position Y de la trajectoire |
| `heading_rad` | rad | Direction de la trajectoire |
| `curvature_1pm` | 1/m | Courbure de la trajectoire, positive à gauche |
| `center_x_m` | m | Position X de l'axe à la même abscisse |
| `center_y_m` | m | Position Y de l'axe à la même abscisse |
| `left_x_m` | m | Position X du bord gauche |
| `left_y_m` | m | Position Y du bord gauche |
| `right_x_m` | m | Position X du bord droit |
| `right_y_m` | m | Position Y du bord droit |

`optimization.json` décrit la recherche : véhicule, objectif, budget, graine, candidates, temps confirmé
sur un maillage plus fin, avertissements. Le champ `global_optimum` vaut toujours `false`.
`convergence.csv` donne la meilleure valeur après chaque évaluation, pour chaque point de départ.

## Un réglage

`setup.json` contient les réglages initial et retenu, les deux temps, la vérification sur maillage fin, la
sensibilité et les avertissements, par exemple un paramètre en limite de plage. `sensitivity.csv` donne le
temps au tour quand un seul paramètre s'écarte du réglage retenu.

## Une session

Le schéma de `session.json` est [schemas/session.schema.json](schemas/session.schema.json). Les
statistiques portent sur les tours valides : terminés et sans sortie de piste. Les erreurs sont comptées
sur tous les tours.

- `laps.csv` : temps, secteurs, validité, nombre d'erreurs, vitesse maximale et écart quadratique moyen à
  la ligne, un tour par ligne. Un tour abandonné n'a pas de temps.
- `zones.csv` : temps de chaque virage et de chaque ligne droite, un tour par ligne.
- `events.csv` : une erreur par ligne, avec la zone de freinage, la distance, l'ampleur et le numéro du virage sur la
  carte (`track_corner`).
- `engine/` : export du tour du moteur sur la même ligne, référence des diagnostics.
- `lap_007.csv` : télémétrie du tour 7. Par défaut, seul le meilleur tour est écrit ;
  `--telemetry all` les écrit tous.

| `kind` | Sens | Ampleur (`value`) |
| --- | --- | --- |
| `late_braking` | Faute tirée au hasard : freinage retardé | Retard (s) |
| `slide` | Adhérence insuffisante, la voiture s'écarte de plus de 0,5 m de la ligne voulue | Écart maximal (m) |
| `off_track` | Le centre de la voiture dépasse le bord de la piste | Dépassement maximal (m) |
| `retired` | Écart de plus de 15 m : tour abandonné | Écart (m) |

### Télémétrie d'un pilote

Une ligne toutes les 0,05 s, plus une dernière sur la ligne d'arrivée.

| Colonne | Unité | Description |
| --- | --- | --- |
| `time_s` | s | Temps écoulé depuis la ligne de départ |
| `distance_m` | m | Distance le long de la trajectoire de référence |
| `track_distance_m` | m | Abscisse le long de l'axe du circuit depuis le départ |
| `x_m` | m | Position X de la voiture |
| `y_m` | m | Position Y de la voiture |
| `reference_x_m` | m | Position X de la trajectoire de référence, à la même distance |
| `reference_y_m` | m | Position Y de la trajectoire de référence, à la même distance |
| `lateral_offset_m` | m | Écart de la voiture à l'axe du circuit, positif à gauche |
| `line_deviation_m` | m | Écart de la voiture à la trajectoire de référence |
| `speed_mps` | m/s | Vitesse réalisée |
| `target_speed_mps` | m/s | Vitesse visée par le pilote |
| `longitudinal_acceleration_mps2` | m/s² | Accélération longitudinale |
| `lateral_acceleration_mps2` | m/s² | Accélération latérale des pneus |
| `throttle` | 1 | Force motrice divisée par la plus grande force du moteur |
| `brake` | 1 | Force de freinage divisée par la capacité des freins |
| `grip_usage` | 1 | Utilisation de l'ellipse d'adhérence (1 = limite) |
| `grip_margin` | 1 | Part de l'adhérence restée libre : 1 - grip_usage |
| `gear` | 1 | Rapport qui donne la plus grande force à cette vitesse |
| `engine_speed_rpm` | tr/min | Régime moteur sur ce rapport |
| `corner` | 1 | Rang de la zone de freinage en cours, compté depuis le début du tour |
| `event` | texte | slide : adhérence dépassée ; off_track : hors piste ; vide sinon |

**Grandeurs absentes.** L'angle du volant, les angles de dérive, la pression des freins, la position des
pédales, les températures et l'usure n'existent pas dans le modèle. Elles ne sont donc pas exportées.
`throttle` et `brake` sont des forces rapportées à leur maximum, pas des positions de pédale.

## Une comparaison

`compare_laps` et `chrono compare` comparent deux tours du même circuit à la même abscisse le long de
l'axe, même si leurs lignes n'ont pas la même longueur. Les écarts valent toujours « autre moins
référence ». Les fichiers `telemetry.csv` de la version 1.0.0 restent lisibles : ils ne contiennent pas
l'abscisse, mais leurs tours suivaient l'axe.

`chrono compare` accepte plusieurs tours après la référence. Il affiche alors un tableau des écarts, et
l'option `--output` crée un sous-dossier par tour comparé : `01_nom`, `02_nom`, etc. `deltas.csv` réunit les écarts
de tous les tours : pour chaque position, `delta_N_s` est l'écart cumulé et `speed_difference_N_mps` l'écart de
vitesse du tour `N`. La référence peut être `best` ou `median`.

## Analyses, diagnostics et rapports

| Fichier | Contenu | Schéma | Document |
| --- | --- | --- | --- |
| `analysis.json` | Statistiques d'une session, par secteur et par zone | [analysis](schemas/analysis.schema.json) | [STATISTICS.md](STATISTICS.md) |
| `comparisons.json` | Plusieurs tours face à une référence | [comparisons](schemas/comparisons.schema.json) | [SECTORS.md](SECTORS.md) |
| `diagnosis.json` | Diagnostics, preuves, bilan des pertes | [diagnosis](schemas/diagnosis.schema.json) | [DIAGNOSTICS.md](DIAGNOSTICS.md) |
| `counterfactual.json` | Effet de chaque imperfection | [counterfactual](schemas/counterfactual.schema.json) | [DIAGNOSTICS.md](DIAGNOSTICS.md#analyse-contrefactuelle) |
| `report.json` | Rapport de l'ingénieur, mesures et sources | [report](schemas/report.schema.json) | [ENGINEER.md](ENGINEER.md) |
| `multicar.json` | Voitures, états, ordre de progression | [multicar](schemas/multicar.schema.json) | [MULTICAR_ARCHITECTURE.md](MULTICAR_ARCHITECTURE.md) |
| `race_result.json` | Résultat d'une course et sa configuration | [race_result](schemas/race_result.schema.json) | [RACING.md](RACING.md#exports) |
| `race_events.json` | Journal d'une course | [race_events](schemas/race_events.schema.json) | [CLASSIFICATION.md](CLASSIFICATION.md#événements) |

`parts.csv`, `findings.csv` et `zones.csv` donnent les mêmes résultats en tableaux. Les positions sont des mètres le
long de l'axe depuis la ligne de départ. Pour une zone qui franchit la ligne, `end_m` est plus petit que `start_m`.

### `positions.csv`

| Colonne | Unité | Description |
| --- | --- | --- |
| `time_s` | s | Horloge commune à toutes les voitures |
| `car` | texte | Nom de la voiture |
| `lap` | 1 | Tour en cours, à partir de 1 |
| `x_m`, `y_m` | m | Position dans le repère local du circuit |
| `track_distance_m` | m | Position dans le tour, le long de l'axe |
| `lateral_offset_m` | m | Écart à l'axe, positif à gauche |
| `progress_m` | m | Position le long de l'axe cumulée sur tous les tours |
| `driven_m` | m | Distance réellement parcourue |
| `speed_mps` | m/s | Vitesse |
| `acceleration_mps2` | m/s² | Accélération longitudinale |
| `heading_rad` | rad | Cap de la voiture dans le repère du circuit, dérive comprise. Depuis la version 1.1.0 |
| `position` | 1 | Courses seulement : position provisoire |
| `state` | texte | Courses seulement : situation de la voiture |

Une [course](RACING.md#exports) ajoute `race_result.json`, `race_events.json`, `classification.csv` et
`classification_history.csv`. Ses positions peuvent être compressées (`positions.csv.gz`) ou binaires
(`positions.npz`, à lire avec NumPy) : le contenu est le même.
