# Résultats de la phase 02

Fichier produit par `scripts/driving_study_report.py` à partir des tableaux CSV de ce dossier, eux-mêmes produits par `scripts/driving_study.py`. Ne pas le modifier à la main.

**Tous ces temps sont simulés**, avec des véhicules, des circuits et des pilotes fictifs. Aucun n'a été comparé à une mesure réelle.

## Configuration

- chrono : 0.2.0
- physics_model : 2.0.0
- driver_model : 1.0.0
- python : 3.12.16
- numpy : 2.5.5
- scipy : 1.18.1
- blas : scipy-openblas 0.3.34.237.2
- system : Windows 11 AMD64
- processor : Intel64 Family 6 Model 170 Stepping 4, GenuineIntel
- logical_cores : 22

## Modèle physique 1.0 et 2.0

Même voiture, axe du circuit, pas de 0,5 m. Les deux dernières colonnes retirent un seul des deux nouveaux effets du modèle 2.0.

| Circuit | Véhicule | 1.0 (s) | 2.0 (s) | Écart | V max 1.0 | V max 2.0 | Sans sensibilité (s) | Sans transfert (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| oval | club_sport | 42,747 | 43,084 | +0,79 % | 182 | 181 | 43,073 | 43,006 |
| oval | touring_race | 32,818 | 33,486 | +2,04 % | 242 | 241 | 33,101 | 33,403 |
| oval | prototype | 26,152 | 27,395 | +4,75 % | 291 | 287 | 26,370 | 27,348 |
| technical | club_sport | 78,496 | 78,767 | +0,35 % | 169 | 169 | 78,808 | 80,183 |
| technical | touring_race | 62,413 | 62,698 | +0,46 % | 227 | 226 | 62,532 | 64,802 |
| technical | prototype | 55,771 | 56,438 | +1,20 % | 270 | 269 | 55,774 | 58,140 |
| fast | club_sport | 106,598 | 107,335 | +0,69 % | 209 | 209 | 107,340 | 107,312 |
| fast | touring_race | 80,386 | 81,747 | +1,69 % | 277 | 277 | 80,976 | 81,707 |
| fast | prototype | 64,098 | 66,434 | +3,65 % | 322 | 319 | 64,423 | 66,464 |

Accélérations maximales (m/s²), 1.0 puis 2.0. « Ellipse » est l'utilisation la plus forte de l'adhérence à un nœud avec le modèle 2.0, au pas de 0,5 m puis de 0,125 m : l'excès vient du maillage et disparaît avec lui. « Appui » est l'effet de 10 % d'appui en plus, sans traînée supplémentaire.

| Circuit | Véhicule | Accélération | Freinage | Latérale | Ellipse | Appui 1.0 (s) | Appui 2.0 (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| oval | club_sport | 2,6 → 2,7 | 11,6 → 11,3 | 10,4 → 10,1 | 1,006 → 1,001 | -0,010 | -0,010 |
| oval | touring_race | 5,0 → 5,2 | 22,6 → 22,6 | 17,1 → 16,1 | 1,007 → 1,002 | -0,260 | -0,226 |
| oval | prototype | 6,9 → 7,8 | 42,3 → 42,2 | 28,2 → 24,4 | 1,009 → 1,002 | -0,772 | -0,585 |
| technical | club_sport | 5,8 → 6,2 | 11,5 → 11,2 | 10,3 → 10,2 | 1,022 → 1,006 | -0,005 | -0,004 |
| technical | touring_race | 9,1 → 9,9 | 22,4 → 22,1 | 14,9 → 14,5 | 1,023 → 1,006 | -0,133 | -0,112 |
| technical | prototype | 12,1 → 12,1 | 41,7 → 39,6 | 18,1 → 17,4 | 1,022 → 1,006 | -0,370 | -0,333 |
| fast | club_sport | 2,8 → 2,8 | 12,0 → 11,5 | 10,4 → 10,1 | 1,008 → 1,002 | -0,026 | -0,025 |
| fast | touring_race | 6,0 → 6,3 | 23,3 → 23,3 | 19,9 → 18,4 | 1,009 → 1,002 | -0,544 | -0,459 |
| fast | prototype | 8,3 → 9,4 | 43,3 → 43,2 | 42,6 → 38,1 | 1,010 → 1,002 | -1,295 | -1,143 |

## Trajectoires

Marge de 1,2 m, un paramètre tous les 20 m, budget de 300 évaluations du temps au tour, graine 0. Le gain se compare à l'axe. Le nombre d'évaluations inclut les itérations de courbure minimale, qui ne calculent aucun temps. Quinze recherches tournaient en parallèle : seules, elles sont plus rapides.

« Braquage » est la vitesse de rotation la plus élevée des roues avant sur 0,1 s, sans dérive des pneus. Le modèle ne la limite pas.

| Circuit | Véhicule | Ligne | Temps (s) | Gain (s) | Gain | Longueur (m) | Courbure max. (1/m) | Braquage (°/s) | Évaluations | Recherche (s) | Convergée |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| oval | club_sport | axe | 43,084 | 0,000 | 0,00 % | 1671,2 | 0,0091 | 1 | 0 |  |  |
| oval | club_sport | courbure minimale | 42,075 | 1,008 | 2,34 % | 1694,8 | 0,0097 | 1 | 8 |  |  |
| oval | club_sport | temps minimal | 40,468 | 2,615 | 6,07 % | 1650,1 | 0,0107 | 1 | 308 | 29 | non |
| oval | touring_race | axe | 33,486 | 0,000 | 0,00 % | 1671,2 | 0,0091 | 2 | 0 |  |  |
| oval | touring_race | courbure minimale | 32,632 | 0,855 | 2,55 % | 1694,8 | 0,0097 | 2 | 8 |  |  |
| oval | touring_race | temps minimal | 31,406 | 2,080 | 6,21 % | 1648,8 | 0,0104 | 2 | 231 | 26 | oui |
| oval | prototype | axe | 27,395 | 0,000 | 0,00 % | 1671,2 | 0,0091 | 2 | 0 |  |  |
| oval | prototype | courbure minimale | 26,744 | 0,651 | 2,38 % | 1694,8 | 0,0097 | 2 | 8 |  |  |
| oval | prototype | temps minimal | 25,684 | 1,711 | 6,25 % | 1648,1 | 0,0103 | 6 | 288 | 29 | oui |
| technical | club_sport | axe | 78,767 | 0,000 | 0,00 % | 1987,9 | 0,0588 | 13 | 0 |  |  |
| technical | club_sport | courbure minimale | 74,183 | 4,584 | 5,82 % | 1988,8 | 0,0507 | 12 | 61 |  |  |
| technical | club_sport | temps minimal | 72,585 | 6,181 | 7,85 % | 1967,9 | 0,0663 | 14 | 311 | 33 | oui |
| technical | touring_race | axe | 62,698 | 0,000 | 0,00 % | 1987,9 | 0,0588 | 17 | 0 |  |  |
| technical | touring_race | courbure minimale | 59,332 | 3,366 | 5,37 % | 1988,8 | 0,0507 | 15 | 61 |  |  |
| technical | touring_race | temps minimal | 58,062 | 4,636 | 7,39 % | 1965,7 | 0,0641 | 18 | 248 | 30 | oui |
| technical | prototype | axe | 56,438 | 0,000 | 0,00 % | 1987,9 | 0,0588 | 21 | 0 |  |  |
| technical | prototype | courbure minimale | 52,775 | 3,663 | 6,49 % | 1988,8 | 0,0507 | 19 | 61 |  |  |
| technical | prototype | temps minimal | 51,630 | 4,808 | 8,52 % | 1967,9 | 0,0653 | 22 | 286 | 32 | oui |
| fast | club_sport | axe | 107,335 | 0,000 | 0,00 % | 4822,6 | 0,0111 | 2 | 0 |  |  |
| fast | club_sport | courbure minimale | 101,727 | 5,608 | 5,22 % | 4798,7 | 0,0106 | 2 | 5 |  |  |
| fast | club_sport | temps minimal | 99,801 | 7,534 | 7,02 % | 4802,1 | 0,0100 | 2 | 305 | 63 | non |
| fast | touring_race | axe | 81,747 | 0,000 | 0,00 % | 4822,6 | 0,0111 | 2 | 0 |  |  |
| fast | touring_race | courbure minimale | 77,127 | 4,620 | 5,65 % | 4798,7 | 0,0106 | 3 | 5 |  |  |
| fast | touring_race | temps minimal | 75,110 | 6,637 | 8,12 % | 4801,5 | 0,0098 | 3 | 305 | 64 | non |
| fast | prototype | axe | 66,434 | 0,000 | 0,00 % | 4822,6 | 0,0111 | 3 | 0 |  |  |
| fast | prototype | courbure minimale | 62,593 | 3,841 | 5,78 % | 4798,7 | 0,0106 | 3 | 5 |  |  |
| fast | prototype | temps minimal | 60,041 | 6,393 | 9,62 % | 4801,6 | 0,0094 | 4 | 305 | 63 | non |

### Le gain ne vient pas du maillage

Gain (s) de la ligne de temps minimal selon le pas du calcul, puis écart entre le profil et une relecture indépendante dans le temps.

| Circuit | Véhicule | 2 m | 1 m | 0,5 m | 0,25 m | 0,125 m | Relecture (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| oval | club_sport | 2,591 | 2,606 | 2,615 | 2,620 | 2,622 | +0,0000 |
| oval | touring_race | 2,064 | 2,074 | 2,080 | 2,083 | 2,084 | +0,0000 |
| oval | prototype | 1,696 | 1,706 | 1,711 | 1,714 | 1,715 | -0,0002 |
| technical | club_sport | 6,233 | 6,193 | 6,181 | 6,179 | 6,175 | +0,0006 |
| technical | touring_race | 4,672 | 4,640 | 4,636 | 4,634 | 4,636 | -0,0007 |
| technical | prototype | 4,820 | 4,814 | 4,808 | 4,810 | 4,810 | -0,0059 |
| fast | club_sport | 7,515 | 7,528 | 7,534 | 7,538 | 7,539 | +0,0000 |
| fast | touring_race | 6,628 | 6,634 | 6,637 | 6,639 | 6,639 | +0,0000 |
| fast | prototype | 6,397 | 6,393 | 6,393 | 6,392 | 6,392 | +0,0000 |

### Réglages de la recherche

Un seul réglage change par rapport à ceux du tableau précédent. `L-BFGS-B` est la méthode générale de SciPy, avec le même gradient, le départ de courbure minimale et 300 évaluations.

| Circuit | Véhicule | Réglage | Valeur | Paramètres | Temps (s) | Gain (s) | Braquage (°/s) | Évaluations | Convergée |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fast | prototype | `max_evaluations` | 900 | 242 | 59,855 | 6,579 | 6 | 663 | oui |
| fast | prototype | `max_evaluations` | 100 | 242 | 60,061 | 6,373 | 4 | 105 | non |
| fast | touring_race | `margin_m` | 0,95 | 242 | 74,811 | 6,936 | 3 | 305 | non |
| fast | touring_race | `margin_m` | 1,5 | 242 | 75,458 | 6,290 | 3 | 305 | non |
| fast | touring_race | `margin_m` | 2 | 242 | 75,726 | 6,021 | 3 | 305 | non |
| fast | touring_race | `max_evaluations` | 900 | 242 | 74,737 | 7,010 | 3 | 573 | oui |
| fast | touring_race | `max_evaluations` | 100 | 242 | 75,281 | 6,467 | 3 | 105 | non |
| fast | touring_race | `method` | L-BFGS-B | 242 | 75,604 | 6,143 | 5 | 215 | oui |
| fast | touring_race | `seed` | 1 | 242 | 75,110 | 6,637 | 3 | 305 | non |
| fast | touring_race | `seed` | 2 | 242 | 75,110 | 6,637 | 3 | 305 | non |
| fast | touring_race | `seed` | 3 | 242 | 75,110 | 6,637 | 3 | 305 | non |
| fast | touring_race | `spacing_m` | 12 | 402 | 75,424 | 6,324 | 2 | 305 | non |
| fast | touring_race | `spacing_m` | 15 | 322 | 74,638 | 7,110 | 2 | 305 | non |
| fast | touring_race | `spacing_m` | 30 | 161 | 75,640 | 6,108 | 3 | 305 | non |
| oval | touring_race | `margin_m` | 0,95 | 84 | 31,386 | 2,100 | 3 | 245 | oui |
| oval | touring_race | `margin_m` | 1,5 | 84 | 31,483 | 2,004 | 2 | 300 | oui |
| oval | touring_race | `margin_m` | 2 | 84 | 31,541 | 1,945 | 3 | 221 | oui |
| oval | touring_race | `method` | L-BFGS-B | 84 | 32,164 | 1,323 | 2 | 301 | non |
| oval | touring_race | `seed` | 1 | 84 | 31,406 | 2,080 | 2 | 231 | oui |
| oval | touring_race | `seed` | 2 | 84 | 31,406 | 2,080 | 2 | 231 | oui |
| oval | touring_race | `seed` | 3 | 84 | 31,406 | 2,080 | 2 | 231 | oui |
| oval | touring_race | `spacing_m` | 12 | 140 | 31,459 | 2,027 | 1 | 301 | oui |
| oval | touring_race | `spacing_m` | 15 | 112 | 31,450 | 2,037 | 1 | 243 | oui |
| oval | touring_race | `spacing_m` | 30 | 56 | 31,541 | 1,945 | 2 | 201 | oui |
| technical | touring_race | `margin_m` | 0,95 | 100 | 57,876 | 4,822 | 17 | 315 | oui |
| technical | touring_race | `margin_m` | 1,5 | 100 | 58,282 | 4,417 | 17 | 266 | oui |
| technical | touring_race | `margin_m` | 2 | 100 | 58,693 | 4,005 | 17 | 194 | oui |
| technical | touring_race | `method` | L-BFGS-B | 100 | 58,058 | 4,640 | 19 | 163 | oui |
| technical | touring_race | `seed` | 1 | 100 | 58,057 | 4,641 | 18 | 279 | oui |
| technical | touring_race | `seed` | 2 | 100 | 58,053 | 4,646 | 18 | 244 | oui |
| technical | touring_race | `seed` | 3 | 100 | 58,062 | 4,636 | 18 | 311 | oui |
| technical | touring_race | `spacing_m` | 12 | 166 | 57,199 | 5,499 | 20 | 245 | oui |
| technical | touring_race | `spacing_m` | 15 | 133 | 57,485 | 5,214 | 18 | 276 | oui |
| technical | touring_race | `spacing_m` | 30 | 67 | 59,717 | 2,981 | 22 | 162 | oui |

## Réglages de la voiture

Valeurs initiales et retenues de l'appui, du rapport final et de la part avant du freinage. Une valeur marquée * est en limite de plage : le gain dépend de cette plage.

| Circuit | Véhicule | Ligne | Cz | Rapport final | Freinage avant | Initial (s) | Retenu (s) | Gain (s) | V max (km/h) | Essais |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| oval | club_sport | axe | 0,05 → 0,40* | 4,10 → 5,02 | 0,67 → 0,69 | 43,084 | 42,532 | 0,551 | 181 → 180 | 147 |
| oval | club_sport | temps minimal | 0,05 → 0,40* | 4,10 → 5,12* | 0,67 → 0,80* | 40,468 | 40,035 | 0,433 | 187 → 186 | 93 |
| oval | touring_race | axe | 1,20 → 1,60* | 3,60 → 4,50* | 0,67 → 0,70 | 33,486 | 32,899 | 0,587 | 241 → 238 | 120 |
| oval | touring_race | temps minimal | 1,20 → 1,60* | 3,60 → 4,50* | 0,67 → 0,80* | 31,406 | 30,983 | 0,423 | 248 → 245 | 93 |
| oval | prototype | axe | 2,40 → 2,80* | 3,40 → 4,25* | 0,60 → 0,63 | 27,395 | 26,566 | 0,829 | 287 → 285 | 123 |
| oval | prototype | temps minimal | 2,40 → 2,80* | 3,40 → 4,24* | 0,60 → 0,72* | 25,684 | 25,059 | 0,625 | 295 → 291 | 123 |
| technical | club_sport | axe | 0,05 → 0,40* | 4,10 → 5,12* | 0,67 → 0,67 | 78,767 | 78,230 | 0,537 | 169 → 169 | 124 |
| technical | club_sport | temps minimal | 0,05 → 0,40* | 4,10 → 5,12* | 0,67 → 0,68 | 72,585 | 72,136 | 0,449 | 171 → 170 | 122 |
| technical | touring_race | axe | 1,20 → 1,60* | 3,60 → 4,50* | 0,67 → 0,68 | 62,698 | 62,399 | 0,299 | 226 → 224 | 143 |
| technical | touring_race | temps minimal | 1,20 → 1,60* | 3,60 → 4,50* | 0,67 → 0,69 | 58,062 | 57,599 | 0,464 | 227 → 225 | 136 |
| technical | prototype | axe | 2,40 → 2,80* | 3,40 → 3,93 | 0,60 → 0,61 | 56,438 | 55,850 | 0,588 | 269 → 267 | 161 |
| technical | prototype | temps minimal | 2,40 → 2,80* | 3,40 → 4,25* | 0,60 → 0,63 | 51,630 | 50,934 | 0,696 | 271 → 268 | 129 |
| fast | club_sport | axe | 0,05 → 0,40* | 4,10 → 5,12* | 0,67 → 0,68 | 107,335 | 106,431 | 0,904 | 209 → 205 | 123 |
| fast | club_sport | temps minimal | 0,05 → 0,40* | 4,10 → 5,12* | 0,67 → 0,76 | 99,801 | 98,804 | 0,997 | 211 → 205 | 126 |
| fast | touring_race | axe | 1,20 → 1,60* | 3,60 → 4,25 | 0,67 → 0,69 | 81,747 | 81,100 | 0,647 | 277 → 267 | 168 |
| fast | touring_race | temps minimal | 1,20 → 1,60* | 3,60 → 4,04 | 0,67 → 0,76 | 75,110 | 74,255 | 0,855 | 279 → 270 | 156 |
| fast | prototype | axe | 2,40 → 2,80* | 3,40 → 3,79 | 0,60 → 0,62 | 66,434 | 65,611 | 0,824 | 319 → 311 | 153 |
| fast | prototype | temps minimal | 2,40 → 2,61 | 3,40 → 3,66 | 0,60 → 0,65 | 60,041 | 59,905 | 0,136 | 326 → 320 | 187 |

### Rapport final

Effet du seul rapport final, les autres réglages restant ceux d'origine. L'accélération se mesure en ligne droite, de 100 à 160 km/h. La vitesse de pointe est celle que la voiture atteindrait sur une ligne droite infinie.

| Véhicule | Rapport | 100 à 160 km/h (s) | V de pointe (km/h) | Tour oval (s) | Tour technical (s) | Tour fast (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| club_sport | 3,28 | 7,57 | 222 | 43,188 | 78,867 | 107,565 |
| club_sport | 3,74 | 7,57 | 226 | 43,122 | 78,806 | 107,444 |
| club_sport | 4,20 | 7,47 | 227 | 43,089 | 78,735 | 107,307 |
| club_sport | 4,66 | 7,41 | 224 | 43,102 | 78,548 | 107,305 |
| club_sport | 5,12 | 7,34 | 205 | 43,057 | 78,415 | 107,244 |
| touring_race | 2,88 | 2,57 | 292 | 33,498 | 63,294 | 81,830 |
| touring_race | 3,29 | 2,53 | 292 | 33,502 | 62,787 | 81,784 |
| touring_race | 3,69 | 2,54 | 293 | 33,481 | 62,702 | 81,739 |
| touring_race | 4,09 | 2,52 | 280 | 33,479 | 62,708 | 81,716 |
| touring_race | 4,50 | 2,51 | 255 | 33,470 | 62,677 | 82,142 |
| prototype | 2,72 | 1,48 | 329 | 27,421 | 56,479 | 66,527 |
| prototype | 3,10 | 1,49 | 329 | 27,415 | 56,436 | 66,462 |
| prototype | 3,48 | 1,48 | 328 | 27,397 | 56,425 | 66,433 |
| prototype | 3,87 | 1,47 | 319 | 27,388 | 56,388 | 66,405 |
| prototype | 4,25 | 1,47 | 290 | 27,384 | 56,391 | 67,666 |

## Pilotes virtuels

Sessions de 100 tours avec la graine de chaque pilote. Les statistiques portent sur les tours valides. « Écart » est l'écart moyen au temps du moteur sur la même ligne.

| Circuit | Véhicule | Ligne | Pilote | Moteur (s) | Meilleur (s) | Moyenne (s) | Médiane (s) | Écart type (s) | Écart (s) | Valides | Glissades | Sorties | Abandons |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| oval | club_sport | axe | reference | 43,084 | 43,085 | 43,085 | 43,085 | 0,000 | 0,001 | 100 | 0 | 0 | 0 |
| oval | club_sport | axe | cautious | 43,084 | 44,185 | 44,373 | 44,382 | 0,086 | 1,290 | 100 | 1 | 0 | 0 |
| oval | club_sport | axe | attacker | 43,084 | 43,212 | 43,365 | 43,349 | 0,103 | 0,282 | 99 | 32 | 1 | 0 |
| oval | club_sport | axe | erratic | 43,084 | 43,431 | 43,836 | 43,772 | 0,244 | 0,753 | 100 | 30 | 0 | 0 |
| oval | club_sport | temps minimal | reference | 40,468 | 40,468 | 40,468 | 40,468 | 0,000 | 0,000 | 100 | 0 | 0 | 0 |
| oval | club_sport | temps minimal | cautious | 40,468 | 41,630 | 41,835 | 41,842 | 0,092 | 1,367 | 100 | 1 | 0 | 0 |
| oval | club_sport | temps minimal | attacker | 40,468 | 40,602 | 41,056 | 41,001 | 0,341 | 0,588 | 98 | 61 | 2 | 2 |
| oval | club_sport | temps minimal | erratic | 40,468 | 40,836 | 41,373 | 41,350 | 0,284 | 0,905 | 91 | 37 | 9 | 3 |
| oval | touring_race | axe | reference | 33,486 | 33,487 | 33,487 | 33,487 | 0,000 | 0,001 | 100 | 0 | 0 | 0 |
| oval | touring_race | axe | cautious | 33,486 | 34,484 | 34,654 | 34,658 | 0,077 | 1,168 | 100 | 1 | 0 | 0 |
| oval | touring_race | axe | attacker | 33,486 | 33,569 | 33,739 | 33,729 | 0,085 | 0,252 | 98 | 40 | 2 | 1 |
| oval | touring_race | axe | erratic | 33,486 | 33,763 | 34,160 | 34,121 | 0,225 | 0,674 | 100 | 37 | 0 | 0 |
| oval | touring_race | temps minimal | reference | 31,406 | 31,406 | 31,406 | 31,406 | 0,000 | 0,000 | 100 | 0 | 0 | 0 |
| oval | touring_race | temps minimal | cautious | 31,406 | 32,381 | 32,552 | 32,551 | 0,079 | 1,145 | 100 | 1 | 0 | 0 |
| oval | touring_race | temps minimal | attacker | 31,406 | 31,523 | 31,765 | 31,722 | 0,164 | 0,358 | 98 | 60 | 2 | 2 |
| oval | touring_race | temps minimal | erratic | 31,406 | 31,684 | 32,143 | 32,148 | 0,230 | 0,737 | 94 | 45 | 6 | 2 |
| oval | prototype | axe | reference | 27,395 | 27,396 | 27,396 | 27,396 | 0,000 | 0,001 | 100 | 0 | 0 | 0 |
| oval | prototype | axe | cautious | 27,395 | 28,492 | 28,666 | 28,670 | 0,083 | 1,271 | 100 | 1 | 0 | 0 |
| oval | prototype | axe | attacker | 27,395 | 27,493 | 27,645 | 27,634 | 0,094 | 0,250 | 98 | 30 | 2 | 0 |
| oval | prototype | axe | erratic | 27,395 | 27,536 | 28,108 | 28,055 | 0,247 | 0,713 | 100 | 33 | 0 | 0 |
| oval | prototype | temps minimal | reference | 25,684 | 25,683 | 25,683 | 25,683 | 0,000 | -0,001 | 100 | 0 | 0 | 0 |
| oval | prototype | temps minimal | cautious | 25,684 | 26,795 | 26,989 | 26,991 | 0,087 | 1,306 | 100 | 0 | 0 | 0 |
| oval | prototype | temps minimal | attacker | 25,684 | 25,799 | 26,029 | 25,998 | 0,159 | 0,345 | 98 | 50 | 2 | 2 |
| oval | prototype | temps minimal | erratic | 25,684 | 25,899 | 26,478 | 26,424 | 0,255 | 0,794 | 97 | 30 | 3 | 1 |
| technical | club_sport | axe | reference | 78,767 | 78,769 | 78,769 | 78,769 | 0,000 | 0,002 | 100 | 0 | 0 | 0 |
| technical | club_sport | axe | cautious | 78,767 | 80,614 | 80,865 | 80,869 | 0,108 | 2,099 | 100 | 18 | 0 | 0 |
| technical | club_sport | axe | attacker | 78,767 | 79,065 | 79,384 | 79,358 | 0,169 | 0,617 | 97 | 145 | 3 | 1 |
| technical | club_sport | axe | erratic | 78,767 | 79,579 | 80,148 | 80,144 | 0,233 | 1,382 | 76 | 185 | 26 | 2 |
| technical | club_sport | temps minimal | reference | 72,585 | 72,585 | 72,585 | 72,585 | 0,000 | 0,000 | 100 | 0 | 0 | 0 |
| technical | club_sport | temps minimal | cautious | 72,585 | 74,398 | 74,651 | 74,651 | 0,101 | 2,066 | 99 | 8 | 1 | 0 |
| technical | club_sport | temps minimal | attacker | 72,585 | 72,634 | 73,029 | 73,024 | 0,159 | 0,444 | 92 | 105 | 8 | 2 |
| technical | club_sport | temps minimal | erratic | 72,585 | 73,342 | 73,754 | 73,710 | 0,228 | 1,169 | 66 | 155 | 42 | 7 |
| technical | touring_race | axe | reference | 62,698 | 62,701 | 62,701 | 62,701 | 0,000 | 0,003 | 100 | 0 | 0 | 0 |
| technical | touring_race | axe | cautious | 62,698 | 64,522 | 64,780 | 64,773 | 0,108 | 2,081 | 98 | 16 | 2 | 0 |
| technical | touring_race | axe | attacker | 62,698 | 62,958 | 63,248 | 63,223 | 0,145 | 0,549 | 90 | 180 | 11 | 2 |
| technical | touring_race | axe | erratic | 62,698 | 63,311 | 63,944 | 63,925 | 0,230 | 1,246 | 55 | 194 | 54 | 9 |
| technical | touring_race | temps minimal | reference | 58,062 | 58,062 | 58,062 | 58,062 | 0,000 | 0,000 | 100 | 0 | 0 | 0 |
| technical | touring_race | temps minimal | cautious | 58,062 | 59,836 | 60,034 | 60,040 | 0,098 | 1,972 | 98 | 7 | 2 | 0 |
| technical | touring_race | temps minimal | attacker | 58,062 | 58,125 | 58,447 | 58,444 | 0,102 | 0,385 | 67 | 125 | 39 | 0 |
| technical | touring_race | temps minimal | erratic | 58,062 | 58,498 | 59,081 | 59,086 | 0,258 | 1,019 | 50 | 154 | 68 | 3 |
| technical | prototype | axe | reference | 56,438 | 56,448 | 56,448 | 56,448 | 0,000 | 0,010 | 100 | 0 | 0 | 0 |
| technical | prototype | axe | cautious | 56,438 | 58,507 | 58,796 | 58,808 | 0,110 | 2,358 | 98 | 11 | 2 | 0 |
| technical | prototype | axe | attacker | 56,438 | 56,757 | 57,009 | 56,986 | 0,117 | 0,571 | 92 | 142 | 9 | 2 |
| technical | prototype | axe | erratic | 56,438 | 57,270 | 57,849 | 57,842 | 0,257 | 1,411 | 59 | 178 | 50 | 9 |
| technical | prototype | temps minimal | reference | 51,630 | 51,635 | 51,635 | 51,635 | 0,000 | 0,005 | 100 | 0 | 0 | 0 |
| technical | prototype | temps minimal | cautious | 51,630 | 53,610 | 53,866 | 53,862 | 0,102 | 2,235 | 99 | 4 | 1 | 0 |
| technical | prototype | temps minimal | attacker | 51,630 | 51,735 | 52,061 | 52,070 | 0,105 | 0,431 | 73 | 105 | 30 | 0 |
| technical | prototype | temps minimal | erratic | 51,630 | 52,179 | 52,789 | 52,777 | 0,275 | 1,159 | 59 | 122 | 55 | 3 |
| fast | club_sport | axe | reference | 107,335 | 107,337 | 107,337 | 107,337 | 0,000 | 0,002 | 100 | 0 | 0 | 0 |
| fast | club_sport | axe | cautious | 107,335 | 109,732 | 109,967 | 109,972 | 0,116 | 2,632 | 100 | 0 | 0 | 0 |
| fast | club_sport | axe | attacker | 107,335 | 107,594 | 107,911 | 107,905 | 0,138 | 0,576 | 99 | 50 | 1 | 0 |
| fast | club_sport | axe | erratic | 107,335 | 108,091 | 108,867 | 108,856 | 0,328 | 1,532 | 98 | 81 | 2 | 1 |
| fast | club_sport | temps minimal | reference | 99,801 | 99,801 | 99,801 | 99,801 | 0,000 | 0,000 | 100 | 0 | 0 | 0 |
| fast | club_sport | temps minimal | cautious | 99,801 | 102,154 | 102,384 | 102,386 | 0,113 | 2,583 | 100 | 0 | 0 | 0 |
| fast | club_sport | temps minimal | attacker | 99,801 | 100,039 | 100,729 | 100,603 | 0,455 | 0,928 | 97 | 85 | 3 | 0 |
| fast | club_sport | temps minimal | erratic | 99,801 | 100,457 | 101,459 | 101,473 | 0,365 | 1,658 | 82 | 71 | 19 | 1 |
| fast | touring_race | axe | reference | 81,747 | 81,749 | 81,749 | 81,749 | 0,000 | 0,002 | 100 | 0 | 0 | 0 |
| fast | touring_race | axe | cautious | 81,747 | 83,633 | 83,830 | 83,833 | 0,096 | 2,083 | 100 | 0 | 0 | 0 |
| fast | touring_race | axe | attacker | 81,747 | 81,903 | 82,210 | 82,219 | 0,128 | 0,462 | 98 | 69 | 2 | 0 |
| fast | touring_race | axe | erratic | 81,747 | 82,422 | 82,946 | 82,934 | 0,241 | 1,198 | 93 | 89 | 7 | 2 |
| fast | touring_race | temps minimal | reference | 75,110 | 75,111 | 75,111 | 75,111 | 0,000 | 0,001 | 100 | 0 | 0 | 0 |
| fast | touring_race | temps minimal | cautious | 75,110 | 77,008 | 77,223 | 77,223 | 0,097 | 2,114 | 100 | 0 | 0 | 0 |
| fast | touring_race | temps minimal | attacker | 75,110 | 75,268 | 75,707 | 75,643 | 0,260 | 0,597 | 84 | 74 | 17 | 0 |
| fast | touring_race | temps minimal | erratic | 75,110 | 75,713 | 76,375 | 76,418 | 0,271 | 1,265 | 74 | 78 | 28 | 1 |
| fast | prototype | axe | reference | 66,434 | 66,438 | 66,438 | 66,438 | 0,000 | 0,004 | 100 | 0 | 0 | 0 |
| fast | prototype | axe | cautious | 66,434 | 68,545 | 68,750 | 68,751 | 0,098 | 2,316 | 100 | 0 | 0 | 0 |
| fast | prototype | axe | attacker | 66,434 | 66,645 | 66,919 | 66,910 | 0,129 | 0,485 | 99 | 58 | 1 | 0 |
| fast | prototype | axe | erratic | 66,434 | 67,082 | 67,719 | 67,714 | 0,266 | 1,285 | 96 | 63 | 4 | 1 |
| fast | prototype | temps minimal | reference | 60,041 | 60,042 | 60,042 | 60,042 | 0,000 | 0,001 | 100 | 0 | 0 | 0 |
| fast | prototype | temps minimal | cautious | 60,041 | 62,191 | 62,411 | 62,410 | 0,099 | 2,370 | 100 | 0 | 0 | 0 |
| fast | prototype | temps minimal | attacker | 60,041 | 60,252 | 60,568 | 60,550 | 0,177 | 0,527 | 90 | 39 | 10 | 0 |
| fast | prototype | temps minimal | erratic | 60,041 | 60,672 | 61,400 | 61,364 | 0,318 | 1,359 | 81 | 40 | 20 | 1 |

Reproductibilité : les dix premiers tours, refaits dans une session de dix, sont identiques au bit près dans 72 sessions sur 72.

### Pas de temps de la conduite

Écart du pilote parfait au moteur, puis moyenne et écart type de 20 tours du pilote prudent avec les mêmes tirages.

| Circuit | Pas (s) | Pilote parfait (s) | Moyenne (s) | Écart type (s) |
| --- | ---: | ---: | ---: | ---: |
| fast | 0,020 | +0,0043 | 83,864 | 0,094 |
| fast | 0,010 | +0,0016 | 83,855 | 0,093 |
| fast | 0,005 | +0,0003 | 83,851 | 0,094 |
| oval | 0,020 | +0,0018 | 34,661 | 0,076 |
| oval | 0,010 | +0,0007 | 34,657 | 0,076 |
| oval | 0,005 | +0,0001 | 34,656 | 0,076 |
| technical | 0,020 | +0,0177 | 64,825 | 0,126 |
| technical | 0,010 | +0,0032 | 64,787 | 0,125 |
| technical | 0,005 | -0,0030 | 64,772 | 0,119 |

## Durées de calcul

Médiane, sans autre calcul en parallèle. La mémoire est le maximum alloué par Python et NumPy pendant l'opération.

| Opération | Cas | Durée (s) | Mémoire (Mo) |
| --- | --- | ---: | ---: |
| tour, modèle 1.0.0 | fast, pas 0,5 m | 0,295 | 8,0 |
| tour, modèle 2.0.0 | fast, pas 0,5 m | 0,459 | 8,0 |
| profil de vitesse | fast, pas 2 m | 0,066 | 0,9 |
| gradient exact | fast, pas 2 m | 0,016 | 0,9 |
| évaluation de trajectoire | fast, pas 2 m, gradient | 0,127 | 1,2 |
| courbure minimale | fast | 0,613 | 14,3 |
| optimisation, 60 évaluations | technical | 13,003 | 34,8 |
| session de 10 tours | fast | 2,207 | 11,1 |
| session de 50 tours | fast | 5,243 |  |
