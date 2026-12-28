# Résultats de la phase 04

Fichier produit par `scripts/phase_04_report.py` à partir des tableaux de ce dossier. Ne pas le
modifier à la main. Sources : `benchmark_phase_04.py` pour les durées, `race_effects_study.py` pour
le reste.

**Aucune course réelle n'a été comparée.** Ces tableaux décrivent le modèle, pas la réalité.

## Configuration

- chrono : 0.4.0
- physics_model : 2.0.0
- driver_model : 1.2.0
- race_model : 1.0.0
- python : 3.12.16
- numpy : 2.5.5
- scipy : 1.18.1
- blas : scipy-openblas 0.3.34.237.2
- system : Windows 11 AMD64
- processor : Intel64 Family 6 Model 170 Stepping 4, GenuineIntel
- logical_cores : 22

## Durées

Médiane de trois courses, une seule tâche sur la machine. Un seul cœur est utilisé. La dernière
ligne est la course fournie `full_race`.

| Voitures × tours | Circuit | Préparation (s) | Course (s) | Étendue (s) | Temps simulé (s) | Fois le temps réel | Par voiture (s) | Par voiture et par pas (µs) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 × 3 | technique | 2,0 | 1,5 | 1,5 à 1,6 | 194 | 132 | 0,74 | 39 |
| 4 × 3 | technique | 3,6 | 2,7 | 2,5 à 2,9 | 247 | 92 | 0,67 | 33 |
| 8 × 3 | technique | 6,5 | 6,6 | 6,5 à 7,9 | 248 | 38 | 0,82 | 40 |
| 12 × 3 | technique | 9,4 | 10,6 | 10,5 à 10,7 | 254 | 24 | 0,89 | 41 |
| 20 × 3 | technique | 10,5 | 23,8 | 23,2 à 26,8 | 259 | 11 | 1,19 | 55 |
| 20 × 10 | technique | 3,6 | 76,9 | 73,2 à 81,4 | 690 | 9 | 3,85 | 59 |

## Où passe le temps

Course de 3 tours sur le circuit technique. Les chronomètres ralentissent le calcul : seules les
parts comptent.

| Part du calcul (%) | 2 voitures | 4 voitures | 8 voitures | 12 voitures | 20 voitures | µs par voiture et par pas, 20 voitures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| physique et pilotage | 55,8 | 56,0 | 48,7 | 45,0 | 39,7 | 23,6 |
| distances de suivi | 5,0 | 7,6 | 17,1 | 18,9 | 21,7 | 12,9 |
| décisions tactiques | 3,3 | 4,0 | 6,6 | 9,3 | 12,5 | 7,4 |
| suivi : états, limites, relevés | 12,9 | 12,5 | 10,7 | 10,4 | 9,7 | 5,8 |
| chronométrage, classement, événements | 17,9 | 13,4 | 9,2 | 7,9 | 6,4 | 3,8 |
| détection des voisins | 1,2 | 1,8 | 2,4 | 3,1 | 4,0 | 2,4 |
| aspiration | 1,4 | 2,0 | 3,0 | 3,4 | 3,7 | 2,2 |
| surveillance des chevauchements | 2,5 | 2,7 | 2,3 | 1,9 | 2,0 | 1,2 |
| prévision des dépassements | 0,0 | 0,1 | 0,1 | 0,1 | 0,2 | 0,1 |

## Mémoire

Plus grande mémoire du processus, bibliothèques comprises. Une course par processus.

| Voitures × tours | Avant la course (Mo) | Course (Mo) | Avec l'export (Mo) | Course, télémétrie complète (Mo) |
| --- | ---: | ---: | ---: | ---: |
| 2 × 3 | 104 | 121 | 124 | 127 |
| 4 × 3 | 103 | 137 | 144 | 151 |
| 8 × 3 | 103 | 166 | 180 | 197 |
| 12 × 3 | 103 | 196 | 212 | 242 |
| 20 × 3 | 103 | 241 | 268 | 315 |
| 20 × 10 | 103 | 291 | 335 | 414 |

## Fichiers

Course `full_race`, positions de 20 voitures toutes les 0,1 s.

| Format | Positions (Mo) | Autres fichiers (Mo) | Export (s) | Relecture (s) |
| --- | ---: | ---: | ---: | ---: |
| `csv` | 12,7 | 2,1 | 0,61 | 0,72 |
| `csv.gz` | 4,5 | 2,1 | 2,19 | 0,78 |
| `npz` | 8,4 | 2,1 | 0,64 | 0,11 |
| `none` | 0,0 | 2,1 | 0,17 |  |

## Course de vingt voitures

Classement de `full_race`, circuit technique, 10 tours.

| Pos. | N° | Pilote | Véhicule | Départ | Tours | Temps ou écart | Meilleur tour (s) | Dépassements | Attardés doublés | Statut |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | `racer_steady` | `prototype` | 1 | 10 | 10 min 26,048 s | 57,058 | 0 | 10 | terminé |
| 2 | 9 | `racer_steady` | `prototype` | 9 | 10 | +2,294 s | 57,645 | 2 | 10 | terminé |
| 3 | 5 | `racer_steady` | `prototype` | 5 | 10 | +7,851 s | 57,566 | 2 | 10 | terminé |
| 4 | 13 | `racer_steady` | `prototype` | 13 | 10 | +16,651 s | 58,220 | 7 | 10 | terminé |
| 5 | 2 | `racer_bold` | `touring_race` | 2 | 10 | +21,029 s | 63,040 | 0 | 10 | terminé |
| 6 | 3 | `racer_patient` | `touring_race` | 3 | 10 | +35,900 s | 63,753 | 0 | 8 | terminé |
| 7 | 17 | `racer_steady` | `prototype` | 17 | 10 | +38,296 s | 57,789 | 8 | 6 | terminé |
| 8 | 7 | `racer_patient` | `touring_race` | 7 | 10 | +42,255 s | 63,898 | 0 | 6 | terminé |
| 9 | 10 | `racer_bold` | `touring_race` | 10 | 10 | +44,158 s | 63,511 | 2 | 6 | terminé |
| 10 | 6 | `racer_bold` | `touring_race` | 6 | 10 | +45,022 s | 63,869 | 1 | 5 | terminé |
| 11 | 14 | `racer_bold` | `touring_race` | 14 | 10 | +56,331 s | 63,682 | 3 | 5 | terminé |
| 12 | 11 | `racer_patient` | `touring_race` | 11 | 10 | +64,318 s | 64,270 | 1 | 5 | terminé |
| 13 | 18 | `racer_bold` | `touring_race` | 18 | 9 | +1 tour | 63,230 | 4 | 5 | terminé |
| 14 | 15 | `racer_patient` | `touring_race` | 15 | 9 | +1 tour | 63,871 | 2 | 5 | terminé |
| 15 | 19 | `racer_patient` | `touring_race` | 19 | 9 | +1 tour | 64,121 | 3 | 5 | terminé |
|  | 4 | `racer_rookie` | `club_sport` | 4 | 8 | +2 tours | 80,348 | 0 | 0 | non classé |
|  | 8 | `racer_rookie` | `club_sport` | 8 | 8 | +2 tours | 79,974 | 0 | 0 | non classé |
|  | 12 | `racer_rookie` | `club_sport` | 12 | 8 | +2 tours | 81,149 | 0 | 0 | non classé |
|  | 16 | `racer_rookie` | `club_sport` | 16 | 8 | +2 tours | 80,159 | 0 | 0 | non classé |
|  | 20 | `racer_rookie` | `club_sport` | 20 | 8 | +2 tours | 79,743 | 0 | 0 | non classé |

## Recherche de contacts

20 voitures, 10 tours, départ de la plus lente à la plus rapide : l'ordre le plus difficile.

| Circuit | Graine | Colonnes | Contacts | Plus proche (m) | Réussites | Attaques au freinage | Échecs | Sur des attardés | Freinages de sécurité | Sorties de piste | Abandons | Classées |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| technique | 1 | 1 | 0 | 0,40 | 187 | 44 | 7 | 93 | 1 | 4 | 0 | 20 |
| technique | 1 | 2 | 0 | 0,53 | 172 | 40 | 14 | 92 | 0 | 3 | 0 | 18 |
| technique | 2 | 1 | 0 | 0,51 | 173 | 40 | 15 | 84 | 1 | 2 | 0 | 18 |
| technique | 2 | 2 | 0 | 0,61 | 172 | 45 | 14 | 76 | 0 | 2 | 1 | 14 |
| technique | 3 | 1 | 0 | 0,53 | 176 | 40 | 11 | 86 | 0 | 4 | 0 | 20 |
| technique | 3 | 2 | 0 | 0,60 | 170 | 34 | 10 | 81 | 0 | 4 | 0 | 19 |
| rapide | 1 | 1 | 0 | 0,77 | 208 | 21 | 34 | 128 | 0 | 0 | 0 | 13 |
| rapide | 1 | 2 | 0 | 0,57 | 201 | 19 | 52 | 126 | 0 | 0 | 0 | 13 |
| rapide | 2 | 1 | 0 | 0,77 | 216 | 21 | 46 | 125 | 0 | 2 | 0 | 13 |
| rapide | 2 | 2 | 0 | 0,46 | 193 | 15 | 60 | 119 | 1 | 3 | 0 | 13 |
| rapide | 3 | 1 | 0 | 0,77 | 201 | 19 | 51 | 138 | 1 | 0 | 0 | 13 |
| rapide | 3 | 2 | 0 | 0,50 | 206 | 22 | 55 | 129 | 0 | 1 | 0 | 13 |
| ovale | 1 | 1 | 0 | 0,70 | 91 | 10 | 31 | 28 | 0 | 0 | 0 | 20 |
| ovale | 1 | 2 | 0 | 0,77 | 89 | 8 | 28 | 26 | 0 | 0 | 0 | 20 |
| ovale | 2 | 1 | 0 | 0,77 | 84 | 13 | 37 | 21 | 1 | 0 | 0 | 20 |
| ovale | 2 | 2 | 0 | 0,77 | 86 | 10 | 38 | 26 | 0 | 0 | 0 | 20 |
| ovale | 3 | 1 | 0 | 0,76 | 95 | 18 | 39 | 36 | 0 | 0 | 0 | 20 |
| ovale | 3 | 2 | 0 | 0,77 | 85 | 12 | 36 | 17 | 1 | 0 | 0 | 20 |

## Dispersion des pilotes seuls

60 tours par cas, trois voitures et trois circuits, sans aucun trafic.

| Pilote | Écart type (% du tour) | Étendue, 9 cas | Corrélation entre deux tours | Plus lent que le moteur (%) | Tours non valides |
| --- | ---: | ---: | ---: | ---: | ---: |
| `racer_steady` | 0,65 | 0,49 à 0,98 | 0,86 | 1,9 | 2 / 540 |
| `racer_bold` | 0,66 | 0,45 à 1,10 | 0,70 | 1,4 | 23 / 540 |
| `racer_patient` | 0,86 | 0,64 à 1,24 | 0,90 | 2,5 | 3 / 540 |
| `racer_rookie` | 1,14 | 0,81 à 1,73 | 0,70 | 3,1 | 47 / 540 |

Leurs tours se ressemblent de l'un à l'autre. Un intervalle de confiance à 95 % de la moyenne la
contient donc moins souvent qu'annoncé (%, du pilote le moins bien couvert au mieux couvert) :

| Tours | Sans groupes | Groupes de deux | Groupes par défaut |
| --- | ---: | ---: | ---: |
| 12 | 41 à 69 | 62 à 83 | 62 à 83 |
| 20 | 41 à 71 | 56 à 82 | 79 à 90 |
| 50 | 38 à 67 | 52 à 79 | 88 à 94 |

## Aspiration en ligne droite

Départ arrêté sur une ligne droite de 3 000 m. La traînée est réduite pendant toute la ligne droite,
comme si la place derrière l'autre voiture ne changeait pas : c'est l'effet le plus grand possible,
pas celui d'une course. Vitesses en km/h.

| Place derrière la voiture | Traînée retirée (%) | `touring_race`, 600 m | 1 200 m | `club_sport`, 2 500 m | `touring_race`, 2 500 m | `prototype`, 2 500 m | Temps gagné, `touring_race` (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| écart 0 m | 30,0 | +9,2 | +18,6 | +23,7 | +27,5 | +34,5 | +1,86 |
| écart 5 m | 30,0 | +9,2 | +18,6 | +23,7 | +27,5 | +34,5 | +1,86 |
| écart 10 m | 29,3 | +9,0 | +18,2 | +23,2 | +27,0 | +33,6 | +1,82 |
| écart 20 m | 24,5 | +7,5 | +15,1 | +19,4 | +22,0 | +27,5 | +1,52 |
| écart 30 m | 17,0 | +5,2 | +10,4 | +13,2 | +14,7 | +18,7 | +1,05 |
| écart 45 m | 5,5 | +1,7 | +3,2 | +4,0 | +4,5 | +6,3 | +0,34 |
| écart 60 m | 0,0 | +0,0 | +0,0 | +0,0 | +0,0 | +0,0 | +0,00 |
| 5 m, décalage 0,25 largeur | 25,3 | +7,8 | +15,6 | +20,0 | +22,8 | +28,5 | +1,57 |
| 5 m, décalage 0,50 largeur | 15,0 | +4,6 | +9,1 | +11,5 | +12,8 | +16,4 | +0,92 |
| 5 m, décalage 0,75 largeur | 4,7 | +1,4 | +2,7 | +3,4 | +3,8 | +5,5 | +0,29 |
| 5 m, décalage 1,00 largeur | 0,0 | +0,0 | +0,0 | +0,0 | +0,0 | +0,0 | +0,00 |

| `touring_race` modifiée | Seule (km/h) | À 5 m (km/h) | Gain (km/h) | Temps gagné sur 2 500 m (s) |
| --- | ---: | ---: | ---: | ---: |
| puissance × 0,7 | 257,2 | 283,3 | +26,1 | +2,12 |
| traînée × 0,7 | 318,6 | 318,6 | +0,0 | +0,82 |
| puissance × 1,3 | 316,5 | 318,6 | +2,1 | +0,89 |
| traînée × 1,3 | 267,8 | 298,6 | +30,8 | +2,38 |

## Aspiration en course

8 voitures, 4 tours, trois circuits et trois graines : 9 courses par ligne. Les places échangées
sont comptées face à la première ligne, le réglage par défaut.

| Traînée retirée au plus | Réussies | Abandonnées | Annulées | Interrompues | Contacts | Plus proche (m) | Freinages de sécurité | Vainqueur, médiane (s) | Places échangées par course |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 % sur 60 m | 125 | 0 | 52 | 2 | 0 | 0,53 | 0 | 266,7 | 0,0 |
| 0 % sur 60 m | 138 | 0 | 43 | 4 | 0 | 0,65 | 0 | 270,6 | 8,0 |
| 15 % sur 60 m | 131 | 0 | 44 | 1 | 0 | 0,61 | 0 | 266,7 | 5,1 |
| 45 % sur 60 m | 136 | 0 | 43 | 1 | 0 | 0,61 | 0 | 266,7 | 6,7 |
| 30 % sur 30 m | 138 | 0 | 46 | 3 | 0 | 0,61 | 0 | 266,7 | 4,9 |
| 30 % sur 100 m | 132 | 0 | 42 | 3 | 0 | 0,53 | 0 | 266,7 | 6,2 |

## Fréquence des décisions et pas de temps

Mêmes 9 courses. La première ligne est le réglage par défaut.

| Décisions | Réussies | Abandonnées | Annulées | Interrompues | Contacts | Plus proche (m) | Freinages de sécurité | Vainqueur, médiane (s) | Places échangées par course | Calcul cumulé (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0,10 s, pas de 0,010 s | 125 | 0 | 52 | 2 | 0 | 0,53 | 0 | 266,7 | 0,0 | 179 |
| 0,01 s, pas de 0,010 s | 130 | 0 | 57 | 3 | 0 | 0,61 | 0 | 275,5 | 7,8 | 405 |
| 0,05 s, pas de 0,010 s | 132 | 0 | 46 | 5 | 0 | 0,66 | 0 | 274,1 | 6,9 | 192 |
| 0,20 s, pas de 0,010 s | 141 | 0 | 36 | 3 | 0 | 0,61 | 0 | 264,8 | 2,9 | 148 |
| 0,50 s, pas de 0,010 s | 129 | 14 | 32 | 2 | 0 | 0,70 | 0 | 267,7 | 5,1 | 137 |
| 0,10 s, pas de 0,005 s | 133 | 1 | 44 | 6 | 0 | 0,65 | 0 | 270,5 | 5,6 | 294 |
| 0,10 s, pas de 0,020 s | 131 | 0 | 41 | 3 | 0 | 0,61 | 0 | 268,3 | 8,0 | 93 |
