# Rapport de la phase 02 : trajectoires, réglages et pilotes virtuels

28 décembre 2026. CHRONO 0.2.0, modèle physique 2.0.0, modèle de pilote 1.0.0.

## 1. Résumé exécutif

La phase 02 ajoute au moteur un modèle à deux essieux, des trajectoires dans la largeur de la piste, une
recherche de trajectoires et de réglages, et des pilotes virtuels imparfaits.

- **Physique.** Le modèle 2.0 allonge les tours de 0,35 à 4,75 %. L'effet est le plus fort pour le
  prototype, dont l'appui était surestimé.
- **Trajectoires.** La ligne de temps minimal gagne 6,1 à 9,6 % sur l'axe, avec le même gain sur un maillage
  plus fin. Ce sont des minima locaux, et ce gain dépend d'une hypothèse de régularité de la ligne (§ 9).
- **Réglages.** 0,14 à 1,00 s de gain. L'appui finit en limite de plage dans 17 recherches sur 18.
- **Pilotes.** Le pilote parfait retrouve le temps du moteur à 0,010 s près. Les trois autres sont plus
  lents de 0,5 à 5,1 %, avec une dispersion de 0,08 à 0,46 s. Une même graine redonne les mêmes tours.
- **Tests.** 883 tests passent, avec 97 % de couverture.

**Aucun résultat n'a été comparé à des mesures réelles.** Une source publique compatible a été trouvée,
mais ses fichiers n'ont pas pu être téléchargés (§ 19).

## 2. Audit initial

État vérifié avant toute modification, sur le commit `d6c9940` : dépôt propre, 378 tests réussis, 97 % de
couverture, Ruff et mypy sans erreur, neuf contrôles exacts sur neuf, CI verte.

Trois limites de la phase 01 auraient faussé une optimisation. Elles ont été traitées en premier : adhérence
indépendante de la charge, absence de transfert de charge, courbure trop sensible au bruit des points.

## 3. Architecture finale

Trois paquets s'ajoutent à ceux de la phase 01.

| Paquet | Contenu |
| --- | --- |
| `trajectories` | Ligne décalée de l'axe, géométrie, contrôles, lecture et écriture |
| `optimization` | Courbure minimale, temps minimal, réglages |
| `drivers` | Pilote, plan, conduite dans le temps, sessions |

Une trajectoire remplace un circuit dans toutes les fonctions. Le solveur est commun aux deux modèles
physiques. Aucune dépendance d'exécution n'a été ajoutée. Détails : [ARCHITECTURE.md](../docs/ARCHITECTURE.md).

## 4. Améliorations physiques

- Deux essieux, avec une ellipse d'adhérence chacun ; l'essieu le plus chargé limite la voiture.
- Transfert de charge longitudinal et adhérence décroissante avec la charge.
- Répartition du freinage et type de transmission (propulsion, traction, intégrale).
- Lissage des circuits définis par des points bruités.

Le modèle 1.0 reste disponible (`--physics 1.0.0`, ou un véhicule sans section `chassis`) et redonne les
temps de la phase 01. Neutraliser les deux effets redonne exactement le modèle 1.0.

| Temps (s) sur l'axe | Club Sport 1.0 → 2.0 | Touring Race 1.0 → 2.0 | Prototype 1.0 → 2.0 |
| --- | ---: | ---: | ---: |
| `oval` | 42,747 → 43,084 | 32,818 → 33,486 | 26,152 → 27,395 |
| `technical` | 78,496 → 78,767 | 62,413 → 62,698 | 55,771 → 56,438 |
| `fast` | 106,598 → 107,335 | 80,386 → 81,747 | 64,098 → 66,434 |

L'appui rapporte moins qu'avant : 10 % d'appui en plus font gagner 1,14 s au prototype sur `fast`, contre 1,29 s
avec le modèle 1.0, et 0,59 s contre 0,77 s sur `oval`. Son accélération latérale maximale passe de 42,6 à
38,1 m/s². À l'inverse, l'accélération maximale augmente ou reste égale, grâce au transfert de charge : 9,4 m/s²
contre 8,3 pour le prototype sur `fast`.

L'ellipse est respectée sur chaque segment. À certains nœuds, elle est dépassée de 2,3 % au plus au pas de
0,5 m, et de 0,6 % au pas de 0,125 m : l'excès vient du maillage.

Équations : [MODEL.md](../docs/MODEL.md#modèle-20--deux-essieux).

## 5. Résultats de la sensibilité à la charge

L'effet est la différence entre le modèle 2.0 et le même modèle avec une adhérence constante.

| Effet (s) | Club Sport | Touring Race | Prototype |
| --- | ---: | ---: | ---: |
| `oval` | +0,01 | +0,39 | +1,03 |
| `technical` | -0,04 | +0,17 | +0,66 |
| `fast` | -0,01 | +0,77 | +2,01 |

L'ordre est celui de l'appui. Le prototype perd l'avantage que la phase 01 lui prêtait à tort. Pour Club
Sport, l'effet est presque nul : à l'arrêt, ses pneus portent 2 307 N à l'avant et 2 499 N à l'arrière, pour une
charge de référence de 2 400 N, et son appui est presque nul.

Les exposants (0,10 à 0,12) sont plausibles, pas mesurés. Le sens de l'effet est sûr, pas son ampleur.

## 6. Résultats du transfert de charge

| Effet (s) | Club Sport | Touring Race | Prototype |
| --- | ---: | ---: | ---: |
| `oval` | +0,08 | +0,08 | +0,05 |
| `technical` | -1,42 | -2,10 | -1,70 |
| `fast` | +0,02 | +0,04 | -0,03 |

Le transfert **fait gagner** du temps sur le circuit technique : les trois voitures sont des propulsions, et
une accélération charge leurs roues motrices. Sur les circuits rapides, la puissance limite davantage que
la motricité et l'effet disparaît. Deux nouvelles solutions exactes contrôlent un départ arrêté et un freinage.

## 7. Géométrie des trajectoires

Une ligne est un décalage `n(s)` par rapport à l'axe, décrit par une spline cubique périodique : le tour se
ferme par construction. Borner les paramètres suffit à rester entre les bords, même entre deux nœuds.

Chaque ligne est ensuite contrôlée tous les 0,25 m : bords, rayon, points anguleux, fermeture, croisements.
Les 18 lignes de l'étude restent à au moins 1,200 m des bords pour une marge demandée de 1,2 m.

Un défaut a été corrigé : décaler l'axe exact créait de petits sauts de courbure à l'entrée des virages, et le
temps dépendait du maillage à 0,18 %. Un axe lissé, à moins de 5 mm de l'original, ramène cet effet à 0,01 %.

![Trajectoires sur le circuit technique](figures/line_technical.png)

## 8. Méthodes d'optimisation

| | Courbure minimale | Temps minimal |
| --- | --- | --- |
| Objectif | `∫ κ² ds`, indépendant de la voiture | Temps au tour du solveur |
| Méthode | Moindres carrés bornés successifs | Quasi-Newton borné, métrique de courbure |
| Gradient | Exact | Exact, méthode adjointe |
| Budget | 60 itérations au plus | 300 évaluations, trois départs |
| Durée | 0,6 s sur `fast` | 20 à 75 s |

Le gradient exact coûte environ un quart d'un calcul de profil, quel que soit le nombre de paramètres
(84 à 242). Avec des différences finies, il coûterait autant de calculs que de paramètres.

La courbure minimale atteint son plafond de 60 itérations sur `technical`. En ajouter 12 la fait converger et
ne change l'objectif que de 0,009 % : la ligne sert surtout de départ à la recherche suivante.

À budget égal, L-BFGS-B de SciPy fait jeu égal sur `technical` (4 ms d'écart), mais finit 0,49 s plus lent
sur `fast` et 0,76 s sur `oval`. C'est la raison d'une méthode propre au projet.

![Convergence des recherches](figures/search.png)

## 9. Comparaison entre l'axe et les trajectoires optimisées

Gain sur l'axe, avec 300 évaluations et un paramètre tous les 20 m :

| Circuit | Véhicule | Axe (s) | Courbure minimale | Temps minimal | Gain |
| --- | --- | ---: | ---: | ---: | ---: |
| `oval` | Club Sport | 43,084 | 42,075 | 40,468 | 6,07 % |
| `oval` | Touring Race | 33,486 | 32,632 | 31,406 | 6,21 % |
| `oval` | Prototype | 27,395 | 26,744 | 25,684 | 6,25 % |
| `technical` | Club Sport | 78,767 | 74,183 | 72,585 | 7,85 % |
| `technical` | Touring Race | 62,698 | 59,332 | 58,062 | 7,39 % |
| `technical` | Prototype | 56,438 | 52,775 | 51,630 | 8,52 % |
| `fast` | Club Sport | 107,335 | 101,727 | 99,801 | 7,02 % |
| `fast` | Touring Race | 81,747 | 77,127 | 75,110 | 8,12 % |
| `fast` | Prototype | 66,434 | 62,593 | 60,041 | 9,62 % |

**Ce gain n'est pas une constante du circuit.** Pour Touring Race sur `technical`, il vaut 2,98 s avec un
paramètre tous les 30 m, 4,64 s à 20 m et 5,50 s à 12 m. Un espacement court décrit mieux les virages serrés
de ce circuit. L'effet est faible sur `oval` : 1,95 à 2,08 s. La marge au bord compte moins : 4,82 s à 0,95 m,
4,00 s à 2 m.

**Ces lignes restent plausibles au volant.** L'étude mesure la vitesse de braquage la plus élevée des roues avant,
que le modèle ne limite pas. Sur `technical`, elle passe de 16,8 °/s sur l'axe à 17,6 °/s sur la ligne
optimisée, et à 19,6 °/s avec un espacement de 12 m. L'écart est plus net pour Prototype sur `oval`
(5,6 contre 2,5 °/s), à un niveau qui reste faible. Rien ne montre donc que les gains obtenus avec un
espacement court soient artificiels ; rien ne le prouve non plus, faute d'un modèle de lacet.

Sur `fast`, 300 évaluations ne suffisent pas à converger. Avec un budget de 900, la recherche s'arrête
d'elle-même et gagne encore 0,37 s (Touring Race) et 0,19 s (Prototype).

![Effet de la ligne sur le circuit technique](figures/line_effect_technical.png)

## 10. Optimisation des réglages

Trois réglages : appui, rapport final, répartition de freinage. L'appui coûte de la traînée selon une polaire.

| Gain (s) sur l'axe / sur la ligne optimisée | Club Sport | Touring Race | Prototype |
| --- | ---: | ---: | ---: |
| `oval` | 0,55 / 0,43 | 0,59 / 0,42 | 0,83 / 0,62 |
| `technical` | 0,54 / 0,45 | 0,30 / 0,46 | 0,59 / 0,70 |
| `fast` | 0,90 / 1,00 | 0,65 / 0,85 | 0,82 / 0,14 |

Les gains sont confirmés à 2 ms près sur un maillage deux fois plus fin, avec 93 à 187 essais. **L'appui
atteint la limite haute de sa plage dans 17 cas sur 18** : le gain dépend alors de cette plage, qui est une
donnée du véhicule fictif. Le seul optimum intérieur est celui du prototype sur la ligne rapide de `fast`.

**Compromis du rapport final.** Un rapport court améliore l'accélération mais abaisse la vitesse de pointe. Du
plus long au plus court, Touring Race passe de 2,57 à 2,51 s de 100 à 160 km/h et sa pointe de 292 à 255 km/h.
Il gagne 0,62 s sur `technical`, mais perd 0,31 s sur `fast`, où il atteint sa vitesse limite.

![Réglages](figures/setups.png)

## 11. Modèle de pilotes

Un pilote conduit la voiture dans le temps, par pas de 0,01 s. Il choisit une vitesse selon l'adhérence à
laquelle il croit, puis corrige ses écarts avec un temps de réaction et des commandes progressives. Ses
erreurs portent sur le point de freinage, l'adhérence estimée et la ligne. S'il arrive trop vite, la
voiture s'écarte et le temps perdu résulte de ce mouvement. **Aucun coefficient ne s'applique à un temps.**

Quatre profils : `reference` (parfait), `cautious`, `attacker`, `erratic`. Leurs valeurs sont inventées pour
créer des contrastes. Détails : [DRIVERS.md](../docs/DRIVERS.md).

## 12. Statistiques des sessions

72 sessions de 100 tours : 3 circuits, 3 voitures, 2 lignes, 4 pilotes. Étendues sur les neuf combinaisons
de voiture et de circuit :

| Pilote | Ligne | Écart moyen au moteur | Écart type (s) | Tours valides sur 100 |
| --- | --- | ---: | ---: | ---: |
| `cautious` | axe | 2,5 à 4,6 % | 0,08 à 0,12 | 98 à 100 |
| `cautious` | temps minimal | 2,6 à 5,1 % | 0,08 à 0,11 | 98 à 100 |
| `attacker` | axe | 0,5 à 1,0 % | 0,09 à 0,17 | 90 à 99 |
| `attacker` | temps minimal | 0,6 à 1,5 % | 0,10 à 0,46 | 67 à 98 |
| `erratic` | axe | 1,4 à 2,6 % | 0,23 à 0,33 | 55 à 100 |
| `erratic` | temps minimal | 1,6 à 3,1 % | 0,23 à 0,37 | 50 à 97 |

- Aucun des 5 400 tours des pilotes imparfaits, s'il est valide, ne bat le moteur sur la même ligne.
- La ligne optimisée frôle les bords : `attacker` y sort 113 fois contre 32 sur l'axe, `erratic` 250 fois
  contre 143. Elle reste nettement plus rapide.
- Les dix premiers tours, refaits dans une session de dix, sont identiques au bit près dans les 72 cas.

![Temps au tour des pilotes](figures/drivers.png)

## 13. Benchmarks

Windows 11, Intel Core Ultra 9 185H, 22 cœurs logiques. Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, un seul fil de calcul par processus. Médianes, sans autre calcul de l'étude en parallèle.

| Opération | Durée | Mémoire |
| --- | ---: | ---: |
| Tour sur `fast`, modèle 1.0, pas de 0,5 m | 0,29 s | 8 Mo |
| Tour sur `fast`, modèle 2.0, pas de 0,5 m | 0,46 s | 8 Mo |
| Profil de vitesse seul, pas de 2 m | 0,066 s | 0,9 Mo |
| Gradient exact du temps au tour | 0,016 s | 0,9 Mo |
| Évaluation d'une trajectoire, gradient compris | 0,13 s | 1,2 Mo |
| Courbure minimale sur `fast` | 0,61 s | 14 Mo |
| Recherche de 60 évaluations sur `technical` | 13,0 s | 35 Mo |
| Session de 10 tours, puis de 50 tours sur `fast` | 2,2 s, puis 5,2 s | 11 Mo |

Ces mesures varient d'une exécution à l'autre : 0,20 à 0,29 s pour le modèle 1.0 et 0,37 à 0,46 s pour le
modèle 2.0. Celui-ci est donc 1,5 à 2 fois plus long, car chaque limite se calcule pour deux essieux. Les durées restent compatibles avec une recherche complète en moins de 80 s, donc ni
Numba ni JAX n'ont été ajoutés. L'étude entière, sur 15 processus, dure 7 à 8 minutes. Tous les tableaux :
[RESULTS.md](benchmarks/phase_02/RESULTS.md).

## 14. Contrôles de convergence

| Contrôle | Résultat |
| --- | --- |
| Temps au tour, pas de 0,5 m contre 0,125 m | 0,038 % d'écart au plus |
| Gain des trajectoires, pas de 2 m à 0,125 m | 0,06 s d'écart au plus, sur des gains de 1,7 à 7,5 s |
| Relecture temporelle des lignes optimisées | 0,006 s d'écart au plus |
| Trois départs, Prototype sur `technical` | 51,630 à 51,641 s après 50 évaluations chacun |
| Autres graines de départ | Même temps sur `oval` et `fast`, 9 ms d'écart sur `technical` |
| Pas de temps des pilotes, 0,02 à 0,005 s | Pilote parfait à moins de 0,018 s, puis 0,003 s |
| Étude refaite entièrement | Mêmes valeurs dans tous les tableaux, hors durées et mémoire |

Sur `oval` et `fast`, changer la graine ne change rien parce que le départ perturbé n'est pas le meilleur des
trois. Cela montre la reproductibilité, pas l'unicité du minimum.

## 15. Résultats des tests

883 tests réussis en 3 min 30 s avec mesure de la couverture, contre 378 en fin de phase 01. Ceux de la phase 01 sont conservés. Deux séries de
tours de référence coexistent : celle du modèle 1.0, inchangée, et celle du modèle 2.0. Les nouveaux tests
couvrent la physique des essieux, la géométrie, le gradient, les recherches, la reproductibilité des
pilotes, les statistiques, les exports et la lecture des anciens formats. `chrono validate` passe douze
contrôles exacts sur douze.

La suite passe aussi avec les versions minimales annoncées : Python 3.11, NumPy 1.26.0 et SciPy 1.11.1, depuis
la roue installée dans un environnement neuf (876 tests, sans ceux des figures).

## 16. Couverture

97,35 % des lignes et des branches (3 906 instructions), contre 97 % en phase 01. Le périmètre est inchangé :
tout le paquet `chrono`. Les lignes non couvertes sont surtout des chemins d'erreur, dont ceux de la recherche
de trajectoires (89 %).

## 17. Problèmes rencontrés

1. Temps des trajectoires dépendant du maillage (0,18 %).
2. Recherches bloquées loin d'un minimum par les sauts de la dérivée du temps au tour.
3. Premières versions du pilote sortant de la piste de 67 à 150 m après une faute.
4. Erreurs de freinage en mètres : sans effet à haute vitesse, énormes à basse vitesse.
5. Résultats impossibles à transmettre entre processus.
6. Lissage des points : objectif de 0,3 % non atteint pour le prototype (0,58 % avec 5 cm de bruit).
7. Téléchargement de la base de Stanford : connexion établie, aucun fichier reçu après plusieurs minutes.

## 18. Corrections

1. Axe lissé par une spline quintique ; test de convergence ajouté.
2. Relance depuis le meilleur point avec une métrique neuve, et trois départs différents.
3. Équations de Frenet exactes, freinage pendant le retour sur la ligne, tour abandonné au-delà de 15 m.
4. Erreurs de freinage exprimées en secondes.
5. Fonctions locales remplacées par des méthodes ; test de sérialisation ajouté.
6. Non corrigé. Trois méthodes essayées donnent le même résultat ; la limite est documentée.
7. Non corrigé. La validation externe est décrite, pas faite.

## 19. Limites scientifiques

- **Pas de validation externe.** Les sources examinées et le protocole prévu sont dans
  [VALIDATION.md](../docs/VALIDATION.md#comparaison-à-des-mesures-réelles). La base de Stanford convient :
  licence ouverte, deux pilotes, huit séances. Il y manque la puissance et l'adhérence, à estimer sur une
  partie des données et à vérifier sur l'autre.
- Le gain des trajectoires dépend de l'espacement des paramètres. Le modèle ignore l'inertie en lacet.
- Pas de transfert de charge latéral, de dévers, ni de température des pneus.
- Une faute de pilote coûte sans doute trop peu : ni tête-à-queue, ni blocage de roue.
- Véhicules, plages de réglage, polaires et pilotes sont fictifs.

## 20. Dette technique

- `drivers/driving.py` contient une longue boucle en Python pur. La découper sera nécessaire pour plusieurs
  voitures.
- La limite en virage est calculée en roue libre : elle est prudente d'au plus 1,5 % en vitesse.
- Les secteurs ont tous la même longueur.
- La recherche de réglages garde la ligne fixe ; les deux ne sont pas optimisés ensemble.
- L'étude complète ne tourne pas dans la CI.

## 21. Évolutions proposées

[PHASE_03_RECOMMENDATIONS.md](PHASE_03_RECOMMENDATIONS.md) : secteurs et virages, comparaison de plusieurs
tours, explication des écarts par phase et par cause, outils de diagnostic, préparation de plusieurs
voitures. La comparaison à des mesures réelles reste la priorité scientifique.

## 22. État de la CI

La CI passe sur le commit `2f1fed4`, comme sur `4e7457e` avant lui
([exécution 52318985620](https://github.com/Dakarioo/CHRONO/actions/runs/52318985620)).

| Tâche | Résultat | Durée |
| --- | --- | ---: |
| Ruff et mypy | Réussi | 12 s |
| Tests, Linux, Python 3.11 | 867 réussis | 1 min 11 s |
| Tests, Linux, Python 3.13, avec couverture | 867 réussis, 97,36 % | 4 min 15 s |
| Tests, Windows, Python 3.12 | 867 réussis | 1 min 49 s |

Les systèmes et les versions de Python sont ceux de la phase 01. Les tests tournent maintenant en parallèle et la
couverture n'est mesurée qu'une fois. Les 16 tests de liens entre documents ont été ajoutés ensuite : ils
portent le total à 883, vérifié en local. La CI du commit qui contient ce rapport se lit sur
[GitHub](https://github.com/Dakarioo/CHRONO/actions).

## 23. Commits Git

21 commits sur `main`, avec l'identité Git déjà configurée et sans ligne d'attribution, plus celui qui ajoute les
deux rapports.

| Commit | Message |
| --- | --- |
| `5ae63fd` | build: run the tests on several processes |
| `799feca` | feat(physics): add the two-axle model 2.0 |
| `0014adb` | feat(tracks): smooth noisy reference points |
| `5316958` | feat(trajectories): follow a line shifted from the centerline |
| `632d442` | feat(optimization): search faster trajectories |
| `9433538` | feat(optimization): search the setup of a car |
| `1f31b83` | feat(telemetry): compare two laps position by position |
| `213e1c2` | feat(drivers): simulate virtual drivers and sessions |
| `03a8031` | feat(cli): optimize lines and setups, run drivers, compare laps |
| `c775957` | feat(validation): add the figures and the study of the phase 02 |
| `47f8419` | ci: run the tests in parallel and measure the coverage once |
| `4edda36` | fix(tracks): make every result picklable |
| `c5da3b7` | feat(validation): write the tables of the phase 02 study as a document |
| `4ac5361` | docs(reports): regenerate the engine benchmark with the model 2.0 |
| `c8dd8cb` | docs(reports): add the results of the phase 02 study |
| `8081d27` | docs: describe the two-axle model, the chassis and the smoothing |
| `4e7457e` | docs: describe the trajectories, the setups and the virtual drivers |
| `17115b1` | feat(cli): compare several laps with the same reference |
| `2f1fed4` | feat(validation): measure accelerations, downforce and final drive in the study |
| `c70d0bb` | docs: update the overview, the validation and the roadmap |
| `0ab4c67` | test: check the links between the documents |

## 24. Résultat du push

Poussé sur `origin/main`, sans forçage. `origin/main` n'avait reçu aucun commit entre-temps : il n'y a eu ni
conflit ni fusion. Les envois ont suivi l'ordre `d6c9940` → `4e7457e` → `2f1fed4`, puis le commit de ce rapport.

## 25. Verdict final

**VALIDÉ AVEC RÉSERVES**

Les 17 critères de validation sont remplis : moteur de la phase 01 conservé, géométrie contrôlée, budgets bornés,
gains recalculés sur un maillage plus fin, sessions reproductibles, tests et CI réussis, mesures réellement
exécutées, modifications publiées. Trois réserves empêchent une validation complète :

1. **Bruit des circuits.** L'objectif de moins de 0,3 % d'écart avec 5 cm de bruit est atteint pour deux
   voitures sur trois. Le prototype reste à 0,58 %.
2. **Convergence des recherches.** Le budget par défaut ne suffit pas pour les trois voitures sur `fast`, ni pour
   Club Sport sur `oval`. Les gains annoncés sont réels, mais 0,2 à 0,4 s restaient à trouver sur `fast` pour les
   deux voitures vérifiées avec un budget de 900.
3. **Réalisme.** Rien n'a été comparé à des mesures réelles. Les temps, les gains et les écarts entre pilotes
   décrivent le modèle, pas une voiture.
