# Exports et télémétrie

`result.export("dossier")` ou `chrono simulate ... --output dossier` écrivent deux fichiers. Un export
précédent dans le même dossier est remplacé.

| Fichier | Contenu |
| --- | --- |
| `telemetry.csv` | Série complète du tour, une ligne par nœud du maillage |
| `summary.json` | Paramètres, résultats, diagnostics, avertissements et métadonnées |

La version du format est `schema_version` dans `summary.json`, actuellement **1.1.0**. Elle change dès
qu'une colonne ou un champ est ajouté, ou change de nom, d'unité ou de sens. La version 1.1.0 ajoute six
colonnes à la fin du fichier : les 19 colonnes de la version 1.0.0 gardent leur nom, leur ordre et leur
sens. Une grandeur que le modèle physique ne calcule pas reste vide.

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
