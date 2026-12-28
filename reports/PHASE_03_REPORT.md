# Rapport de la phase 03 : intelligence de course, diagnostics et préparation multivoiture

28 décembre 2026. CHRONO 0.3.0, modèle physique 2.0.0, modèle de pilote 1.1.0.

## 1. Résumé exécutif

La phase 02 disait combien de temps sépare deux tours. La phase 03 dit où, avec quelle certitude, et ce que coûte
chaque défaut d'un pilote virtuel. Elle compare aussi, pour la première fois, le moteur à une voiture réelle.

- **Analyse.** Secteurs et virages, comparaison de plusieurs tours, intervalles de confiance vérifiés, écart réparti
  par phase avec une somme exacte, simulations contrefactuelles.
- **Diagnostics.** Un pilote avec un seul défaut reçoit le bon diagnostic, sauf deux cas : l'imprécision latérale est
  vue sans que son coût soit localisé, et le temps de réaction, trop peu coûteux, n'est pas détecté.
- **Ingénieur virtuel.** Un rapport sans modèle de langage, dont chaque nombre renvoie à une mesure. Il sait répondre
  « preuves insuffisantes ».
- **Plusieurs voitures.** Jusqu'à 20 voitures sur une horloge commune, sans interaction. Chacune fait bit pour bit les
  tours qu'elle ferait seule.
- **Validation externe : échec sur 5 critères sur 6.** Face à une Corvette Grand Sport de 1963, le moteur est 6,90 %
  trop rapide. Il donne la bonne forme du profil de vitesse, pas le bon niveau.
- **Tests.** 1 147 tests passent, avec 97,23 % de couverture.

**Verdict : VALIDÉ AVEC RÉSERVES** (§ 28).

## 2. État de référence de la Phase 02

Vérifié avant toute modification, sur le commit `78d3ecd` : dépôt propre, 883 tests réussis, 97 % de couverture, Ruff
et mypy sans erreur, douze contrôles exacts sur douze, CI verte.

Trois réserves étaient ouvertes : bruit des circuits pour le prototype, convergence des recherches, absence de
mesures réelles. Elles sont suivies au § 17.

Avant de toucher au moteur des pilotes, 38 sessions (950 tours) de la version 0.2.0 ont été enregistrées comme
référence. Cinq sessions de 6 tours restent dans la suite de tests, pour signaler tout changement futur. Des fichiers
exportés par cette version servent aussi aux tests de compatibilité.

## 3. Architecture implémentée

| Paquet | Contenu |
| --- | --- |
| `chrono.tracks.layout` | Secteurs et virages, décrits ou détectés |
| `chrono.analysis` | Statistiques, mesures par virage, comparaisons, contrefactuels |
| `chrono.diagnostics` | Règles, seuils, diagnostics, réglages |
| `chrono.engineer` | Rapport et ses preuves |
| `chrono.multicar` | Horloge et repère communs |
| `chrono.drivers.car` | Une voiture conduite pas à pas |

Les analyses ne lisent que deux objets, la trace d'un tour et les données d'une session. Elles ignorent si les tours
viennent d'un calcul, d'un export ou d'une simulation à plusieurs voitures. Aucune dépendance d'exécution n'a été
ajoutée. Détails : [ARCHITECTURE.md](../docs/ARCHITECTURE.md#modules-danalyse).

Six commandes s'ajoutent : `sectors`, `corners`, `analyze`, `diagnose`, `engineer` et `multicar`. `compare` accepte
aussi une référence `best` ou `median`. Six formats d'export sont nouveaux, avec un schéma JSON chacun.

## 4. Secteurs et virages

Un fichier de circuit peut nommer ses secteurs et ses virages. Sinon, les virages sont détectés par la courbure seule :
moyenne sur 8 m, seuil de 1 000 m de rayon, fusion des courbes de même sens, séparation des pics nets.

| Contrôle | Résultat |
| --- | --- |
| Virages des circuits fournis | 2, 9 et 8 retrouvés, comme dans leur définition |
| Même circuit avec 5 cm de bruit | Même nombre de virages |
| Ligne de départ déplacée | Mêmes virages |
| Somme des secteurs, somme des zones | Égales au temps au tour, à l'arrondi près |
| Description ajoutée à un circuit | Tour et identifiant inchangés |

![Secteurs et virages](figures/phase_03/sectors.png)

Méthode et critères : [SECTORS.md](../docs/SECTORS.md).

## 5. Comparaison de plusieurs tours

Les tours sont comparés à la même position le long de l'axe, avec une référence commune : un tour donné, le meilleur,
ou le tour réel le plus proche de la médiane. Comparer un tour à lui-même donne zéro partout. Échanger deux tours ne
change que le signe. Deux circuits différents sont refusés.

![Vitesse et écart cumulé](figures/phase_03/gap_and_speed.png)

## 6. Statistiques des sessions

Seuls les tours valides comptent. Les autres sont donnés à part, avec un intervalle.

Le premier choix d'intervalle, le bootstrap par percentiles, était **trop optimiste** : avec 5 tours, il contient la
vraie moyenne 82 à 84 fois sur 100 au lieu de 95. Le bootstrap studentisé retenu atteint 94 à 96 fois, de 5 à 50 tours.
Sous cinq tours valides, aucun intervalle n'est donné.

La somme des meilleurs secteurs est calculée et toujours accompagnée de ses réserves : aucun tour ne l'a atteinte, et
elle baisse quand le nombre de tours augmente. Méthodes : [STATISTICS.md](../docs/STATISTICS.md).

## 7. Méthodes de décomposition temporelle

Chaque virage est coupé en cinq phases : approche, entrée, corde, sortie, ligne droite. Les frontières sont communes aux
tours comparés, sinon un freinage plus tardif raccourcirait l'approche et créerait un gain fictif. Les parts redonnent
l'écart total à 10⁻¹⁵ s près.

Le pilote parfait et le moteur font le même tour par deux calculs. Leur écart donne le bruit des mesures : 0,5 m sur un
point de freinage, 0,05 m/s sur une vitesse, 1,6 ms sur une phase. Les seuils des diagnostics sont 5 à 20 fois au-dessus.

![Pertes par secteur](figures/phase_03/sector_losses.png)

## 8. Méthodes contrefactuelles

La session est rejouée sans une imperfection, avec les mêmes tirages. L'écart tour par tour mesure son effet pour ce
pilote. `touring_race` sur `technical`, 12 tours, graine 42 :

| Imperfection | `cautious` : gain sans elle | `cautious` : coût seule | `attacker` : gain sans elle | `attacker` : coût seule |
| --- | ---: | ---: | ---: | ---: |
| Adhérence visée | 1,522 s | 2,108 s | 0,113 s | 0,340 s |
| Point de freinage | −0,002 s | 0,442 s | 0,157 s | 0,380 s |
| Commandes | −0,061 s | 0,319 s | 0,069 s | 0,008 s |
| Variabilité | −0,011 s | 0,098 s | 0,050 s | 0,138 s |
| Réaction | −0,034 s | 0,014 s | −0,015 s | 0,010 s |
| Toutes | 2,070 s | | 0,553 s | |
| Résidu | 0,654 s | | 0,193 s | |

**Les effets ne s'additionnent pas**, et le résidu n'est attribué à aucune cause. La marge d'adhérence de `cautious`
absorbe ses autres défauts : les corriger seuls ne lui rapporte rien. Les analyses sont reproductibles, avec un ou
plusieurs processus. Une session exportée est rejouée puis comparée par son identifiant.

![Effet de chaque imperfection](figures/phase_03/causes.png)

## 9. Résultats des diagnostics

Pilotes construits avec un seul défaut, 10 tours, trois combinaisons de voiture et de circuit :

| Défaut introduit | Diagnostic | |
| --- | --- | --- |
| Aucun | Aucun | Correct |
| Freinage avancé | `early_braking`, 0,633 s des 0,636 s perdues sur `technical` | Correct |
| Freinage retardé | `late_braking` | Correct |
| Adhérence visée à 94 % | `unused_grip`, 1,131 s sur 1,522 s | Correct, reste réparti |
| Commandes lentes | `long_braking` | Correct |
| Moteur moins puissant | `power_limited`, non imputé au pilote | Correct |
| Imprécision latérale | Irrégularité vue, perte non localisée | Partiel |
| Temps de réaction | Aucun : écart de 0,017 s au plus | Non détecté |

Bilan des deux sessions du § 8 face au moteur :

| | Écart moyen | Rattaché | Occasionnel | Inexpliqué |
| --- | ---: | ---: | ---: | ---: |
| `cautious` | 2,073 s | 2,043 s | 0,026 s | 0,004 s |
| `attacker` | 0,556 s | 0,366 s | 0,032 s | 0,158 s (28 %) |

Réglages : un dixième de plage d'appui en plus fait gagner 0,377 s au prototype sur `fast` et 0,061 s à `touring_race`
sur `technical`, calculés par le moteur. Le pilote `cautious` en retrouve 0,343 s dans le premier cas.

Règles, seuils et limites : [DIAGNOSTICS.md](../docs/DIAGNOSTICS.md).

## 10. Fonctionnement de l'ingénieur virtuel

Sept étapes : charger, contrôler, mesurer, diagnostiquer, classer, conclure, proposer. Le rapport a dix sections.

**Un nombre ne peut pas être inventé.** Les phrases sont des modèles sans chiffre, et un modèle qui en contient un est
refusé à l'exécution. Les valeurs viennent de mesures enregistrées avec leur origine. Chaque phrase porte ses références
et l'un de quatre degrés : établi, incertain, à tester, données insuffisantes.

Trois conclusions sont possibles : pertes localisées et répétées, aucun problème justifié, preuves insuffisantes.
Les tests vérifient les trois. Détails : [ENGINEER.md](../docs/ENGINEER.md).

## 11. Exemples de recommandations générées

Extraits non retouchés, produits par :

```bash
uv run chrono session touring_race technical cautious --laps 12 --seed 42 -o outputs/cautious
uv run chrono session touring_race technical attacker --laps 12 --seed 42 -o outputs/attacker
uv run chrono engineer outputs/cautious outputs/attacker --causes --setup -o outputs/report
```

> - Granit : travailler d'abord ce point : adhérence disponible non exploitée (tous les virages), 2,043 s par tour en
>   jeu au plus. *(à tester)*
> - Granit, Virage 3 : Augmenter la vitesse à la corde par paliers, sans dépasser 2,3 km/h, en surveillant l'écart à la
>   trajectoire, et comparer le temps du virage. Mesurer : temps de la zone, tours valides seulement, de 602,4 m à
>   852,8 m. Prévoir 5 tours valides par série pour distinguer l'effet du hasard. *(à tester)*
> - Éclair, Virage 5 : Avancer le freinage par paliers jusqu'à retrouver la vitesse d'entrée de la référence (2,9 km/h
>   de moins), et comparer le temps du virage et de la ligne droite qui suit. Prévoir 27 tours valides par série pour
>   distinguer l'effet du hasard. *(à tester)*
> - Éclair : puis ce point : mauvaise sortie de virage (virages 1, 4, 5, 6, 8 et 9), 0,046 s par tour en jeu au plus.
>   Vérifier la cause avant de changer le pilotage. *(à tester)*

La perte est présentée comme un maximum en jeu, jamais comme un gain promis.

## 12. Refactorisation du moteur de pilotes

La boucle qui calculait un tour entier est devenue `DrivenCar.step()`, qui avance une voiture d'un pas de 0,01 s. L'état
mutable, le plan de conduite et les décisions tirées au sort sont trois objets distincts. Une voiture peut enchaîner
plusieurs tours : elle garde sa vitesse, sa position et la mémoire de son pilote.

Un paramètre a été ajouté aux pilotes, `braking_bias_s`, un décalage constant du freinage. Il vaut zéro par défaut. Les
pilotes existants gardent leur comportement et l'identifiant de leurs sessions.

**Équivalence : 38 sessions, 950 tours, aucune différence, bit pour bit.** Durée d'une session de 10 tours : 2,33 s
contre 2,38 s avant ; de 50 tours : 5,54 s contre 5,21 s, soit 6 % de plus.

## 13. Architecture multivoiture

Une horloge comptée en pas entiers avance toutes les voitures. Chacune a son état, son pilote et ses tirages. Une
position est projetée sur l'axe du circuit, seul repère commun à des lignes différentes. Deux ordres sont distingués :
la progression, et l'ordre le long du circuit.

`interactions=True` est refusé avec une erreur, et non ignoré. **Ce n'est pas une course** : ni grille, ni classement, ni
aspiration, ni contact. Points d'entrée pour la phase 04 :
[MULTICAR_ARCHITECTURE.md](../docs/MULTICAR_ARCHITECTURE.md#brancher-des-interactions).

![Voitures sur une horloge commune](figures/phase_03/cars.png)

## 14. Tests d'équivalence

| Comparaison | Résultat |
| --- | --- |
| Moteur des pilotes 0.2.0 et 0.3.0 | Identique bit pour bit, 950 tours |
| 1, 2 ou 4 voitures ensemble, ou chacune seule | Identique bit pour bit |
| Ordre des voitures, retards au départ | Sans effet sur les tours |
| Tour non valide ou abandon d'une voiture | Sans effet sur les autres |
| Simulation arrêtée puis reprise | Identique à une simulation sans arrêt |
| Premier tour d'une simulation à plusieurs voitures | Identique au premier tour d'une session |
| Contrefactuel sur 1 ou plusieurs processus | Identique |
| Session en mémoire, ou relue de ses fichiers | Mêmes diagnostics sur les cas testés ; points de freinage à 0,93 m près |

## 15. Benchmarks

Windows 11, Intel Core Ultra 9 185H, 22 cœurs logiques, Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, un fil de calcul par
processus. Les deux versions ont été mesurées en alternance, trois fois chacune.

| Opération sur `fast` | Rapport de phase 02 | 0.2.0 aujourd'hui | 0.3.0 |
| --- | ---: | ---: | ---: |
| Tour, modèle 2.0 | 0,46 s | 0,31 s | 0,31 s |
| Évaluation d'une trajectoire | 0,13 s | 0,084 s | 0,083 s |
| Session de 10 tours | 2,2 s | 2,38 s | 2,33 s |
| Session de 50 tours | 5,2 s | 5,21 s | 5,54 s |

La différence avec le rapport de phase 02 vient de la machine, pas du code : la même version 0.2.0 va plus vite
aujourd'hui.

| Nouvelle opération | Durée | Mémoire |
| --- | ---: | ---: |
| Comparer 2 tours | 1,6 ms | 0,3 Mo |
| Comparer 100 tours (99 valides) | 0,17 s | 11,6 Mo |
| Répartir un écart par phase | 27 ms | 0,8 Mo |
| Analyser une session de 100 tours | 0,08 s | 6,2 Mo |
| Diagnostiquer 10 tours | 0,91 s | 6,5 Mo |
| Écrire le rapport, diagnostic fourni | 18 ms | 1,0 Mo |
| Analyse contrefactuelle de 10 tours | 18,7 s, ou 5,5 s sur 8 processus | |
| 20 voitures, 2 tours | 2,9 s pour 170 s simulées, plus 2,0 s de préparation | 37 Mo |

**Avec 20 voitures**, la simulation reste 58 fois plus rapide que le temps réel, à 10 µs par voiture et par pas. Deux
postes deviennent coûteux :

- la préparation, environ 0,6 s par couple voiture et pilote distinct. Un défaut a été corrigé : des voitures identiques
  chargées deux fois ne partageaient pas leur plan. 20 voitures de 3 modèles passaient 11,1 s à se préparer, 1,65 s
  après correction ;
- l'analyse contrefactuelle, qui rejoue 15 sessions par pilote : environ 6 minutes pour 20 pilotes sur un processus.

Rien d'autre n'a été optimisé. Tableaux : [RESULTS.md](benchmarks/phase_03/RESULTS.md#performances).

## 16. Résultats de la validation externe

**Données.** *2013 Monterey Motorsports Reunion*, Kegelman et Gerdes, Revs Vehicle Dynamics Database, Stanford, licence
ODC-By 1.0. Corvette Grand Sport de 1963, Laguna Seca, deux pilotes, huit séances. Les fichiers ne sont pas dans le dépôt.

**Protocole.** Calage sur le pilote 1 (21 tours), critères et paramètres figés par le commit `ef35c0a`, puis prédiction du
pilote 2 (25 tours) sur la ligne qu'il a suivie. La méthode retrouve d'abord les paramètres d'une voiture connue à 3 % près
au pire.

| Critère fixé d'avance | Limite | Résultat | |
| --- | ---: | ---: | --- |
| Moteur jamais plus lent que le pilote | ≥ 95 % des tours | 100 % | respecté |
| Écart moyen du temps au tour | ≤ 5 % | −6,90 % | **non respecté** |
| Écart quadratique de la vitesse | ≤ 3 m/s | 4,47 m/s | **non respecté** |
| Biais des vitesses minimales | ≤ 1 m/s | +1,13 m/s | **non respecté** |
| Écart quadratique des vitesses minimales | ≤ 2 m/s | 3,34 m/s | **non respecté** |
| Erreur médiane du point de freinage | ≤ 15 m | 15,1 m | **non respecté** |

- Le calage n'explique pas l'écart : il est le même sur les tours qui ont servi à caler (−6,75 %).
- Un tour moyen du pilote 1 prédit le pilote 2 avec 1,76 m/s d'écart, 2,5 fois mieux que le moteur.
- 67 % du temps perdu se trouve à l'entrée et à la sortie des virages.
- Dans trois virages relevés ou en creux, le pilote réel est **plus rapide** que la voiture idéale. L'hypothèse d'une
  piste plate y est réfutée. Le relief n'explique pourtant que 0,3 point sur 6,9.
- Les pilotes virtuels sont trop réguliers : écart type des tours de 0,13 à 0,48 %, contre 0,70 à 1,15 % en réalité.

**Le modèle n'est donc pas validé physiquement.** Aucun paramètre n'a été retouché après ces résultats. Une seule voiture,
sans appui, sur un seul circuit : ces chiffres ne s'étendent pas aux véhicules fournis.

![Profil mesuré et calculé](figures/phase_03/external_validation.png)

Lecture complète : [VALIDATION.md](../docs/VALIDATION.md#comparaison-à-des-mesures-réelles).

## 17. Suivi des réserves de Phase 02

**Bruit des circuits : non résolue, cause identifiée.** L'étude refaite redonne 0,58 % pour le prototype avec 5 cm de
bruit. Une erreur de 1 % sur la courbure lui coûte 0,40 % de temps, contre 0,28 % aux autres voitures. Moyenne de quatre
relevés (0,47 %), points tous les 5 m (0,45 %) et correction du biais (0,52 %) ne suffisent pas. Même sans bruit, le
lissage laisse 0,33 %. Aucune méthode fiable n'atteint 0,3 %.

**Convergence des recherches : améliorée.** Les trois départs se partageaient le budget et aucun n'aboutissait sur `fast`.
Le premier va maintenant jusqu'à sa convergence. À budget égal, le gain est de 0,22 à 0,43 s sur `fast`, et au plus de
2 ms de perte ailleurs. Sur six recherches de contrôle, deux atteignent encore la limite, à 9 ms au plus de leur
convergence. Il reste plusieurs minima locaux : 0,1 s de mieux a été trouvé avec 600 évaluations depuis un autre départ.
Le gradient est exact, mais le temps au tour n'est pas lisse près d'un minimum.

**Réalisme : mesuré, non validé.** Voir le § 16.

## 18. Tests automatisés

1 147 tests réussis, contre 883 en fin de phase 02. Les anciens tests sont conservés. Deux ont été adaptés, et un de
leurs contrôles a changé dans chaque cas :

- la liste des sous-dossiers de `chrono compare` ignore les deux fichiers que la commande écrit en plus ;
- la figure des recherches n'attend plus l'étape `final`, qui n'existe plus.

| Domaine | Ce qui est vérifié |
| --- | --- |
| Géométrie | Virages connus retrouvés, bruit, ligne de départ, cercle, virage à cheval sur la ligne |
| Statistiques | Couverture des intervalles, valeurs calculées à la main, tours non valides, sessions vides |
| Diagnostics | Défaut unique, plusieurs défauts, aucun défaut, seuils, références de chaque nombre |
| Multivoiture | Équivalence, horloge, franchissement de la ligne, arrêt et reprise, abandon |
| Exports | Schémas JSON, fichiers de la version 0.2.0, version inconnue refusée |
| Validation externe | Paramètres d'une voiture connue retrouvés à partir de tours calculés |

`chrono validate` : douze contrôles exacts sur douze.

La suite passe aussi avec les versions minimales annoncées, Python 3.11, NumPy 1.26.0, SciPy 1.11.1 et PyYAML 6.0.1,
depuis le paquet installé dans un environnement neuf : 1 116 tests, sans ceux des figures ni des liens entre documents.

## 19. Couverture

97,23 % des lignes et des branches, contre 97,35 % en phase 02. Le périmètre est inchangé : tout le paquet `chrono`. Les
nouveaux modules sont entre 90 et 100 %, sauf `drivers/driving.py`, réduit à 14 instructions (89 %). Les scripts
d'étude ne sont pas comptés.

## 20. Résultats CI

La CI passe sur le commit `7269577`
([exécution 52359283244](https://github.com/Dakarioo/CHRONO/actions/runs/52359283244)).

| Tâche | Résultat | Durée |
| --- | --- | ---: |
| Ruff et mypy | Réussi | 16 s |
| Tests, Linux, Python 3.11 | 1 145 réussis | 3 min 43 s |
| Tests, Linux, Python 3.13, avec couverture | 1 145 réussis, 97 % | 14 min 07 s |
| Tests, Windows, Python 3.12 | 1 145 réussis | 5 min 04 s |

La tâche qui mesure la couverture prenait 5 min 38 s en fin de phase 02. Elle reste sous sa limite de 25 minutes. Les deux
tests de liens propres aux rapports portent le total local à 1 147. La CI du commit qui contient ce rapport se lit sur
[GitHub](https://github.com/Dakarioo/CHRONO/actions).

## 21. Problèmes rencontrés

1. Intervalles de confiance trop étroits sur les sessions courtes.
2. Gains fictifs quand chaque tour a ses propres phases.
3. Un seul défaut marque tout un virage : un diagnostic par signe compterait la même perte plusieurs fois.
4. Deux tours d'une même voiture pouvaient recevoir `power_limited`.
5. Des voitures identiques ne partageaient pas leur préparation.
6. Recherche de trajectoire : budget partagé entre des départs dont aucun n'aboutissait.
7. Accélérations mesurées contenant la gravité, à retirer avant d'estimer l'adhérence dans les pentes.
8. Serveur de Stanford lent, avec des coupures : téléchargement par blocs, repris après chaque échec.
9. `diagnose --causes` n'exportait pas l'analyse contrefactuelle calculée, et `--setup` écrivait un fichier du même nom
   qu'un autre format.
10. Validation externe : cinq critères sur six non respectés.
11. Bruit des circuits pour le prototype.

## 22. Corrections

1. Bootstrap studentisé, choisi après une mesure de couverture.
2. Frontières communes à tous les tours comparés.
3. Une seule cause par chaîne d'effets, et des phases sans recouvrement.
4. Règle réservée aux voitures différentes.
5. Plan partagé selon les paramètres de la voiture : 11,1 s ramenées à 1,65 s.
6. Départs successifs : 0,22 à 0,43 s gagnées sur `fast`.
7. Gravité retirée avec les angles mesurés.
8. Blocs de 8 Mo et contrôle SHA-1 du fichier complet. Le script publié a été
   vérifié sur une séance entière : SHA-1 conforme, et fichier identique à celui de l'étude. La trace de ce contrôle est
   conservée pour trois fichiers sur huit ; les huit ont la taille annoncée et un échantillonnage régulier.
9. Fichiers `counterfactual.json` et `setup_findings.json` ajoutés.
10. Non corrigé, volontairement : retoucher le modèle après l'évaluation aurait supprimé sa valeur de test.
11. Non corrigé : cinq variantes essayées, aucune suffisante.

## 23. Limites scientifiques

- **Le moteur est 6,9 % trop rapide** sur la seule voiture réelle comparée.
- Un diagnostic explique le modèle. Rien ne montre encore qu'il serait juste pour un pilote réel : aucun jeu de données
  ne dit quels défauts un pilote avait.
- Une association entre un écart et une perte n'est pas une preuve de cause. La simulation contrefactuelle l'approche,
  dans le modèle seulement.
- Les seuils sont des choix. Un écart proche d'un seuil peut changer de nom, surtout depuis un export à 0,05 s.
- L'effet d'une imperfection dépend des autres. Il ne se transpose pas d'un pilote à un autre.
- Les pilotes virtuels sont trop réguliers : les intervalles d'une vraie session seraient plus larges.
- Piste plate, pas de lacet, pas de transfert latéral, pneus sans température ni usure.

## 24. Dette technique

- `diagnose.py` et `engineer.py` sont longs. Les découper n'aiderait pas encore.
- Une session exportée garde un point toutes les 0,05 s : le point de freinage perd jusqu'à 0,93 m de précision.
- La boucle multivoiture avance les voitures l'une après l'autre. Des interactions demanderont trois temps séparés.
- Le départ se fait lancé. Un départ arrêté demande un profil non périodique.
- La tâche de CI qui mesure la couverture est passée de 6 à 14 minutes. La couper en deux avant d'ajouter la phase 04.
- Les études de `scripts/` ne tournent pas dans la CI. La validation externe demande un téléchargement de 6,1 Go.
- Le rapport d'ingénieur n'existe qu'en français.

## 25. Évolutions recommandées

[PHASE_04_RECOMMENDATIONS.md](PHASE_04_RECOMMENDATIONS.md) sépare ce qu'un premier prototype de course exige (dispersion
plausible, grille, encombrement, aspiration simple, dépassement, classement) de ce qui viendra après (pneus, arrêts,
stratégie). En parallèle : relief et dévers, freinage en virage, et une deuxième voiture réelle.

## 26. Historique Git

20 commits sur `main`, avec l'identité Git déjà configurée et sans ligne d'attribution, plus celui qui ajoute les deux
rapports.

| Commit | Message |
| --- | --- |
| `cdf119f` | feat(tracks): describe sectors and corners, and time them exactly |
| `197e95e` | refactor(drivers): drive a car step by step, over one or several laps |
| `63ab422` | feat(telemetry): export the lap of the engine and identify the car of a lap |
| `e47d63c` | feat(optimization): measure the sensitivity of the lap time to each setting |
| `73bfd18` | feat(analysis): compare laps and sessions, split the gaps and drive counterfactuals |
| `aeb23d9` | feat(diagnostics): turn the measured gaps into explained findings |
| `6c0f9dd` | feat(engineer): write a report whose numbers all come from a measure |
| `1824577` | feat(multicar): drive several cars on one clock, without interactions |
| `5152778` | feat(cli): add the sectors, corners, analyze, diagnose, engineer and multicar commands |
| `ef35c0a` | feat(validation): calibrate a measured car and freeze the external protocol |
| `f39ca33` | feat(validation): compare the engine with the laps of a driver left out of the calibration |
| `64edd2d` | test(validation): find the parameters of a known car back with the external protocol |
| `e65915c` | fix(optimization): let the best start converge before trying the others |
| `cd4c93f` | feat(validation): draw the figures of the phase 03 from the exported files |
| `533cb62` | perf(multicar): prepare identical cars once, even when they are loaded twice |
| `0a2e3e0` | feat(cli): keep the counterfactual analysis of a diagnosis |
| `cfd57eb` | chore: release 0.3.0 with its benchmarks and results page |
| `9ea73fb` | docs: describe the corners, the statistics, the diagnostics, the engineer and the shared clock |
| `023e588` | docs(optimization): describe the successive starts and what they leave to find |
| `7269577` | docs(validation): report the comparison with a measured car |

## 27. Résultat du push

Poussé sur `origin/main`, sans forçage : `78d3ecd` → `7269577`, puis le commit de ce rapport. `origin/main` n'avait
reçu aucun
commit entre-temps : ni conflit, ni fusion.

Un clone neuf, installé avec `uv sync --all-extras`, passe les douze contrôles de `chrono validate` et redonne les valeurs
du § 9 pour `cautious`, le rapport d'ingénieur et la simulation à deux voitures.

## 28. Verdict final

**VALIDÉ AVEC RÉSERVES**

Les critères d'acceptation logiciels et méthodologiques sont remplis : moteur de la phase 02 conservé à l'identique, tours
comparables, écarts reconstitués, statistiques vérifiées, analyses contrefactuelles reproductibles avec leur résidu,
diagnostics reliés à leurs mesures, voitures simultanées équivalentes aux voitures isolées, anciens formats lisibles,
benchmarks exécutés, documentation à jour.

Quatre réserves empêchent une validation complète :

1. **Réalisme.** Un critère sur six de la validation externe est respecté. Les temps et les diagnostics décrivent le
   modèle, pas une voiture réelle.
2. **Diagnostics.** Un défaut sur six n'est pas détecté, un autre ne l'est qu'en partie, et 28 % de l'écart d'un pilote
   rapide reste inexpliqué. Aucun essai sur un pilote réel aux défauts connus.
3. **Bruit des circuits.** 0,58 % d'écart pour le prototype, pour un objectif de 0,3 %.
4. **Trajectoires.** La recherche converge mieux, mais reste dans un minimum local, à environ 0,1 % du meilleur connu sur
   `fast`.

## Reproduire

```bash
uv sync --all-extras
uv run pytest -n auto --cov
uv run chrono validate
uv run python scripts/race_study.py data && uv run python scripts/race_study.py figures
uv run python scripts/reserves_study.py noise      # puis search, gradient
uv run python scripts/benchmark_phase_03.py analysis   # puis cars, history
uv run python scripts/fetch_revs.py DOSSIER        # 6,1 Go
uv run python scripts/external_validation.py calibrate DOSSIER   # puis evaluate, explain
uv run python scripts/phase_03_report.py
```
