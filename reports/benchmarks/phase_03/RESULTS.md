# Résultats de la phase 03

Fichier produit par `scripts/phase_03_report.py` à partir des tableaux de ce dossier. Ne pas le modifier à la main. Sources : `external_validation.py`, `reserves_study.py` et `benchmark_phase_03.py`.

## Configuration

- chrono : 0.3.0
- physics_model : 2.0.0
- driver_model : 1.1.0
- python : 3.12.16
- numpy : 2.5.5
- scipy : 1.18.1
- blas : scipy-openblas 0.3.34.237.2
- system : Windows 11 AMD64
- processor : Intel64 Family 6 Model 170 Stepping 4, GenuineIntel
- logical_cores : 22

## Comparaison à une voiture réelle

Source : https://purl.stanford.edu/tt103jr6546, licence ODC-By 1.0. Méthode et lecture : [VALIDATION.md](../../../docs/VALIDATION.md#comparaison-à-des-mesures-réelles). Les critères et les paramètres ont été figés avant la prédiction du pilote 2.

| Critère | Limite | Pilote 1 (calage) | Pilote 2 (prédiction) | Verdict |
| --- | ---: | ---: | ---: | ---: |
| Tours où le moteur n'est pas plus lent | ≥ 95 % | 100,00 % | 100,00 % | respecté |
| Écart moyen du temps au tour | ≤ 5 % | -6,75 % | -6,90 % | non respecté |
| Écart quadratique de la vitesse, médiane | ≤ 3 m/s | 4,47 m/s | 4,47 m/s | non respecté |
| Biais des vitesses minimales | ≤ 1 m/s | 1,31 m/s | 1,13 m/s | non respecté |
| Écart quadratique des vitesses minimales | ≤ 2 m/s | 3,60 m/s | 3,34 m/s | non respecté |
| Erreur médiane du point de freinage | ≤ 15 m | 11,49 m | 15,12 m | non respecté |

**1 critère sur 6 respecté.** La vitesse moyenne du pilote 1 prédit celle du pilote 2 avec 1,76 m/s d'écart quadratique.

Temps perdu par tour face au moteur, moyenne des tours :

| Phase | Pilote 1 (s) | Pilote 2 (s) |
| --- | ---: | ---: |
| approche | 0,87 | 1,10 |
| entrée | 3,02 | 3,07 |
| corde | 0,32 | 0,36 |
| sortie | 1,50 | 1,74 |
| ligne droite | 1,25 | 0,87 |

Vitesses minimales du pilote 2 par virage détecté (m/s), et erreur de freinage :

| Virage | Mesurée | Moteur | Moteur et relief (diagnostic) | Freinage, médiane (m) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 45,8 | 52,3 | 51,6 | +60,6 |
| 2 | 18,4 | 19,5 | 19,4 | +17,0 |
| 3 | 23,8 | 25,3 | 25,3 | +10,8 |
| 4 | 29,9 | 31,3 | 31,5 | +11,8 |
| 5 | 26,4 | 26,3 | 27,0 | +16,3 |
| 6 | 30,0 | 26,4 | 28,8 | +16,5 |
| 7 | 24,7 | 29,7 | 28,6 | +19,9 |
| 8 | 17,4 | 16,9 | 16,9 |  |
| 9 | 19,5 | 20,1 | 20,3 |  |
| 10 | 29,7 | 27,8 | 29,6 | +12,8 |
| 11 | 27,7 | 26,4 | 28,1 | +15,3 |
| 12 | 15,4 | 16,9 | 16,9 | +9,8 |
| 13 | 50,3 | 54,9 | 54,9 |  |

Effet des paramètres sur quatre tours de calage :

| Paramètre | Modification | Effet sur le temps |
| --- | --- | ---: |
| `chassis.center_of_gravity_height_m` | = 0,35 | -0,23 % |
| `chassis.center_of_gravity_height_m` | = 0,55 | +0,41 % |
| `chassis.front_brake_fraction` | = 0,55 | +0,35 % |
| `chassis.front_brake_fraction` | = 0,75 | -0,22 % |
| `chassis.tire_load_sensitivity` | = 0 | +0,20 % |
| `chassis.tire_load_sensitivity` | = 0,2 | -0,18 % |
| `tires.rolling_resistance_coefficient` | = 0,01 | -0,09 % |
| `tires.rolling_resistance_coefficient` | = 0,02 | +0,09 % |
| `tires.friction_coefficient` | x 0,95 | +1,86 % |
| `tires.friction_coefficient` | x 0,9 | +3,98 % |
| `tires.friction_coefficient` | x 0,85 | +6,41 % |
| `tires.longitudinal_friction_ratio` | x 0,9 | +0,72 % |
| `engine.max_power_kw` | x 0,95 | +0,37 % |
| `engine.max_power_kw` | x 1,05 | -0,33 % |
| `aerodynamics.drag_coefficient` | x 0,9 | -0,11 % |
| `aerodynamics.drag_coefficient` | x 1,1 | +0,12 % |
| `brakes.max_force_n` | x 0,8 | +0,94 % |
| `brakes.max_force_n` | x 1,2 | -0,42 % |

Régularité, écarts types d'un tour à l'autre :

| Session | Tours | Temps au tour | Vitesse minimale (m/s) | Point de freinage (m) |
| --- | ---: | ---: | ---: | ---: |
| pilote 1, 20130810_01_01_01 | 5 | 1,15 % | 0,84 | 12,2 |
| pilote 1, 20130810_02_01_01 | 6 | 0,80 % | 0,94 | 5,4 |
| pilote 1, 20130811_02_01_01 | 8 | 0,75 % | 0,88 | 5,3 |
| pilote 2, 20130816_01_01_02 | 5 | 0,80 % | 0,73 | 10,5 |
| pilote 2, 20130817_01_01_02 | 8 | 1,00 % | 1,07 | 6,2 |
| pilote 2, 20130817_02_01_02 | 9 | 0,70 % | 0,91 | 6,9 |
| virtuel, technical cautious | 20 | 0,22 % | 0,09 | 1,0 |
| virtuel, technical attacker | 18 | 0,26 % | 0,51 | 1,0 |
| virtuel, technical erratic | 12 | 0,48 % | 0,48 | 1,5 |
| virtuel, fast cautious | 20 | 0,13 % | 0,21 | 2,7 |
| virtuel, fast attacker | 19 | 0,13 % | 0,68 | 2,2 |
| virtuel, fast erratic | 19 | 0,24 % | 0,84 | 4,0 |

## Réserves de la phase 02

### Points mesurés

Écart du temps au tour avec le circuit exact, sur `fast`, avec 5 cm de bruit. Médiane de dix tirages. « Correction » soustrait le biais estimé en simulant le bruit. Sans relevé bruité (0), l'écart ne vient que de l'espacement et du lissage.

| Un point tous les | Relevés | Correction | `club_sport` | `touring_race` | `prototype` |
| --- | --- | --- | ---: | ---: | ---: |
| 15 m | 1 | non | +0,01 % | +0,05 % | +0,58 % |
| 15 m | 1 | oui | +0,11 % | +0,13 % | +0,52 % |
| 15 m | 2 | non | +0,00 % | +0,03 % | +0,48 % |
| 15 m | 4 | non | -0,03 % | +0,05 % | +0,47 % |
| 10 m | 1 | non | +0,08 % | +0,15 % | +0,66 % |
| 5 m | 1 | non | +0,03 % | +0,02 % | +0,45 % |
| 15 m | 0 | non | -0,17 % | -0,09 % | +0,33 % |
| 5 m | 0 | non | -0,12 % | -0,04 % | +0,32 % |

Effet d'une erreur de 1 % sur la courbure :

| Véhicule | Temps au tour |
| --- | ---: |
| `club_sport` | +0,28 % |
| `touring_race` | +0,29 % |
| `prototype` | +0,40 % |

### Recherche de trajectoire

Temps sur le maillage de recherche (2 m). Budget de 300 évaluations sauf mention.

| Circuit | Véhicule | Méthode | Évaluations | Convergée | Temps (s) |
| --- | --- | --- | ---: | ---: | ---: |
| fast | touring_race | peu de paramètres, puis tous | 300 | non | 75,742 |
| fast | touring_race | depuis l'axe, 600 évaluations | 600 | non | 74,635 |
| fast | touring_race | depuis la courbure minimale, 600 évaluations | 262 | oui | 74,740 |
| fast | touring_race | depuis une ligne perturbée, 600 évaluations | 472 | oui | 74,917 |
| fast | touring_race | départs successifs (0.3.0) | 262 | oui | 74,740 |
| fast | touring_race | trois départs qui se partagent le budget (0.2.0) | 300 | non | 75,128 |
| fast | prototype | peu de paramètres, puis tous | 300 | non | 60,940 |
| fast | prototype | depuis l'axe, 600 évaluations | 435 | oui | 59,913 |
| fast | prototype | depuis la courbure minimale, 600 évaluations | 302 | oui | 59,822 |
| fast | prototype | depuis une ligne perturbée, 600 évaluations | 413 | oui | 60,082 |
| fast | prototype | départs successifs (0.3.0) | 300 | non | 59,822 |
| fast | prototype | trois départs qui se partagent le budget (0.2.0) | 300 | non | 60,046 |
| fast | club_sport | peu de paramètres, puis tous | 300 | non | 100,240 |
| fast | club_sport | depuis l'axe, 600 évaluations | 600 | non | 99,261 |
| fast | club_sport | depuis la courbure minimale, 600 évaluations | 352 | oui | 99,388 |
| fast | club_sport | depuis une ligne perturbée, 600 évaluations | 600 | non | 99,416 |
| fast | club_sport | départs successifs (0.3.0) | 300 | non | 99,397 |
| fast | club_sport | trois départs qui se partagent le budget (0.2.0) | 300 | non | 99,827 |
| technical | touring_race | peu de paramètres, puis tous | 150 | oui | 58,088 |
| technical | touring_race | depuis l'axe, 600 évaluations | 95 | oui | 58,090 |
| technical | touring_race | depuis la courbure minimale, 600 évaluations | 102 | oui | 58,076 |
| technical | touring_race | depuis une ligne perturbée, 600 évaluations | 94 | oui | 58,089 |
| technical | touring_race | départs successifs (0.3.0) | 291 | oui | 58,076 |
| technical | touring_race | trois départs qui se partagent le budget (0.2.0) | 187 | oui | 58,090 |
| technical | prototype | peu de paramètres, puis tous | 195 | oui | 51,607 |
| technical | prototype | depuis l'axe, 600 évaluations | 168 | oui | 51,591 |
| technical | prototype | depuis la courbure minimale, 600 évaluations | 112 | oui | 51,610 |
| technical | prototype | depuis une ligne perturbée, 600 évaluations | 173 | oui | 51,609 |
| technical | prototype | départs successifs (0.3.0) | 280 | oui | 51,591 |
| technical | prototype | trois départs qui se partagent le budget (0.2.0) | 225 | oui | 51,590 |
| oval | touring_race | peu de paramètres, puis tous | 208 | oui | 31,464 |
| oval | touring_race | depuis l'axe, 600 évaluations | 93 | oui | 31,426 |
| oval | touring_race | depuis la courbure minimale, 600 évaluations | 83 | oui | 31,468 |
| oval | touring_race | depuis une ligne perturbée, 600 évaluations | 197 | oui | 31,435 |
| oval | touring_race | départs successifs (0.3.0) | 300 | oui | 31,426 |
| oval | touring_race | trois départs qui se partagent le budget (0.2.0) | 223 | oui | 31,424 |

Gradient du temps au tour, comparé à des différences finies, et son changement quand la ligne bouge de 1 cm :

| Circuit | Véhicule | Point | Erreur relative médiane | Changement médian après 1 cm |
| --- | --- | --- | ---: | ---: |
| fast | touring_race | départ | 3e-06 | 2 % |
| fast | touring_race | après 60 évaluations | 1e-04 | 85 % |
| fast | prototype | départ | 1e-05 | 1 % |
| fast | prototype | après 60 évaluations | 7e-05 | 51 % |
| fast | club_sport | départ | 1e-05 | 23 % |
| fast | club_sport | après 60 évaluations | 1e-04 | 137 % |
| technical | touring_race | départ | 1e-04 | 2 % |
| technical | touring_race | après 60 évaluations | 2e-04 | 29 % |
| technical | prototype | départ | 7e-05 | 0 % |
| technical | prototype | après 60 évaluations | 5e-05 | 69 % |
| oval | touring_race | départ | 3e-05 | 32 % |
| oval | touring_race | après 60 évaluations | 1e-03 | 157 % |

## Performances

Un seul processus sauf mention. Les deux versions ont été mesurées en alternance, trois fois chacune : médiane des trois médianes, et meilleur temps. D'autres programmes ont perturbé la première passe : le meilleur temps y est le moins sensible.

| Opération | Cas | 0.2.0, médiane (s) | 0.3.0, médiane (s) | 0.2.0, meilleur (s) | 0.3.0, meilleur (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| tour, modèle 2.0 | fast, pas 0,5 m | 0,311 | 0,313 | 0,287 | 0,282 |
| évaluation avec gradient | fast, pas 2 m | 0,084 | 0,083 | 0,082 | 0,081 |
| session de 10 tours | fast | 2,375 | 2,326 | 2,043 | 2,163 |
| session de 50 tours | fast | 5,213 | 5,535 | 4,844 | 5,099 |

| Analyse | Cas | Médiane (s) | Mémoire (Mo) |
| --- | --- | ---: | ---: |
| trace d'un tour piloté | technical | 0,084 | 3,6 |
| comparaison de 2 tours | 1 contre 1 | 0,0016 | 0,3 |
| comparaison de 100 tours | 99 contre 1 | 0,168 | 11,6 |
| décomposition par phases | 1 contre 1 | 0,027 | 0,8 |
| analyse d'une session | 100 tours | 0,079 | 6,2 |
| diagnostic | 10 tours | 0,914 | 6,5 |
| rapport d'ingénieur | 1 session de 10 tours, diagnostic fourni | 0,018 | 1,0 |
| export du rapport | JSON et Markdown | 0,0027 | 0,3 |
| analyse contrefactuelle | 10 tours, 1 processus | 18,716 |  |
| analyse contrefactuelle | 10 tours, 8 processus | 5,548 |  |

Deux tours de `technical` :

| Voitures | Préparation (s) | Simulation (s) | Durée simulée (s) | µs par voiture et pas | Mémoire (Mo) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 voiture | 0,78 | 0,13 | 137 | 9,5 | 3,4 |
| 2 voitures | 2,02 | 0,39 | 137 | 15,3 | 5,3 |
| 5 voitures | 2,01 | 0,77 | 169 | 11,3 | 10,9 |
| 10 voitures | 1,67 | 1,38 | 169 | 9,8 | 19,8 |
| 20 voitures | 1,96 | 2,92 | 170 | 10,4 | 37,3 |
