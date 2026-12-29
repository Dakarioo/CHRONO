# Rapport de la phase 05 : CHRONO Replay

29 décembre 2026. CHRONO 0.5.0, format de paquet 1.0.0. Modèles inchangés : physique 2.0.0, pilote 1.2.0, course 1.0.0.

## 1. Résumé exécutif

CHRONO Replay montre dans un navigateur les courses calculées par le moteur : circuit, voitures, classement, télémétrie,
événements, dépassements, résultat. Il ne simule rien.

- **Données exactes.** Les deux démonstrations ont été comparées en entier aux exports bruts du moteur : chaque position,
  classement, événement et tour. Aucun écart au-delà de l'arrondi du format.
- **Interpolation mesurée.** Entre deux relevés, l'erreur ne dépasse pas 1,1 cm.
- **Léger.** La course complète, 20 voitures sur 10 tours, passe de 14,8 Mo à 1,62 Mo.
- **Fluide.** 60 images par seconde à 1× comme à 8× avec 20 voitures. Sur un processeur ralenti quatre fois, la lecture à
  8× descend à environ 40 images par seconde.
- **Moteur intact.** Aucun fichier de simulation n'a changé. Les 1 447 tests de la phase 04 passent toujours.
- **Deux défauts du moteur trouvés** en regardant les courses. Ils sont documentés et reproduits par des tests, pas
  corrigés (§ 26).

**Verdict : VALIDÉ** (§ 32). Il porte sur le lecteur, pas sur le réalisme du moteur.

## 2. Audit initial

Fait avant toute modification, sur le commit `3a8d6bf` : dépôt propre, synchronisé avec `origin/main`, 1 447 tests réussis
en 182 s, Ruff et mypy sans erreur.

Les exports suffisaient, avec trois manques pour un navigateur :

| Constat | Conséquence |
| --- | --- |
| Le circuit est décrit par des segments, pas par des coordonnées | Les coordonnées sont écrites une fois, en Python |
| Les positions pèsent 12,7 Mo en CSV | Format compact, par tranches |
| `race_result.json` ne dit pas quels fichiers l'accompagnent | Manifeste avec tailles et SHA-256 |

## 3. Architecture frontend

React 19, TypeScript 7, Vite 8. uPlot trace les courbes, fflate lit les archives. Aucune autre bibliothèque dans la page.

- **Une seule horloge**, hors de React. Carte, classement et courbes la lisent : ils ne peuvent pas se décaler.
- **Carte sur deux canevas.** Le circuit n'est redessiné que si la vue change, les voitures à chaque image.
- **Aucun calcul scientifique en TypeScript.** La seule opération sur les positions est l'interpolation (§ 10).

## 4. Organisation du projet

```text
chrono/replay/          préparer, lire et contrôler un paquet
replay/src/data         lecture et validation
replay/src/playback     horloge et clavier
replay/src/rendering    repère, position à un instant, caméra, dessin
replay/src/components, events, telemetry, app
replay/public/demos     deux courses
replay/tests            parcours, course de test, mesures
```

Le moteur ne connaît pas `chrono.replay`, et le paquet Python ne connaît pas `replay/`.

## 5. Adaptateur de données

`chrono replay prepare COURSE -o PAQUET` écrit un dossier ou une archive. `chrono replay check PAQUET --race COURSE` compare
chaque valeur à la course : 28 contrôles, réussis sur les sept courses préparées.

L'adaptateur refuse un export dont une position s'écarte de plus d'un centimètre du circuit, une version inconnue, une
colonne absente ou des temps qui reculent. Il n'écrase jamais un dossier qui contient autre chose qu'un paquet.

## 6. Formats utilisés

Entrée : les fichiers de [course](../docs/RACING.md#exports), avec les positions en `csv`, `csv.gz` ou `npz`. Sortie : le
format décrit dans [REPLAY_FORMAT.md](../docs/REPLAY_FORMAT.md), avec trois schémas JSON.

Les positions sont des entiers, codés par différences, octets séparés, puis compressés. Ce choix vient d'une mesure sur
quatre codages : 1,21 Mo contre 2,63 Mo pour la version la plus simple.

## 7. Chargement des courses

Trois entrées : démonstration, archive `.zip`, dossier. Tous les fichiers sont lus et contrôlés avant l'affichage du résumé,
puis l'utilisateur charge la course.

Messages essayés : export non préparé, fichier manquant, fichier modifié, archive illisible, plusieurs paquets, version
inconnue, champ absent ou de mauvais type. Une tranche absente pendant la lecture arrête l'horloge et l'affiche ; la lecture
reprend quand la tranche revient.

## 8. Visualisation du circuit

Axe et bords tous les mètres, donnés par les fonctions du moteur. Ligne, secteurs, virages numérotés, grille et échelle.
Zoom, déplacement, vue générale. Les coordonnées du paquet redonnent les positions exportées à 1,2 mm près. La
transformation vers les pixels est décrite dans [REPLAY_DEVELOPMENT.md](../docs/REPLAY_DEVELOPMENT.md#du-circuit-à-lécran).

## 9. Animation des voitures

Chaque voiture est dessinée à sa taille et avec son cap dès que l'échelle le permet, par une pastille numérotée et orientée
sinon. À un relevé, sa place est la valeur enregistrée. Un test retrouve les voitures **dans les pixels** de la carte, à
l'endroit donné par `positions.csv.gz`.

Une voiture n'est pas dessinée avant son premier relevé, ni après le dernier. Un abandon laisse une croix à sa dernière
place connue.

## 10. Interpolation

Entre deux relevés, la voiture avance le long de l'axe avec les deux vitesses enregistrées. Comparaison à quatre courses
enregistrées dix fois plus finement :

| Méthode | Erreur maximale | |
| --- | ---: | --- |
| Avec les vitesses enregistrées | 1,1 cm | retenue |
| Vitesse constante le long de l'axe | 4,3 cm | |

Erreur de cap : 0,31° au plus. La page écrit « Entre deux relevés : positions interpolées ». Vitesse, situation et écarts ne
sont jamais interpolés.

## 11. Contrôles de lecture

Lecture, pause, 0,25× à 8×, relevé par relevé, ±5 s, début, fin, barre de temps. Raccourcis clavier, inactifs dans les
champs. Un test compare l'horloge de la course à celle du navigateur. La course attend quand l'onglet est caché.

## 12. Classement

C'est `classification_history.csv`, à la dernière seconde enregistrée. La page affiche l'heure du relevé. Le dernier
changement de place est donné avec sa cause. Aucun rang n'est recalculé, même quand une valeur surprend (§ 26).

## 13. Sélection et suivi

Sélection depuis le classement, la carte ou une liste. Suivi avec zoom, comparaison avec une seconde voiture, vue générale.

## 14. Télémétrie

Vitesse, accélération, situation, événements importants, position et écart au leader, sur la course, le tour ou 30 s. Deux
voitures peuvent être superposées. Les courbes passent par les valeurs enregistrées, sans lissage. Un clic déplace la lecture.

Régime, rapport, accélérateur et freins ne sont pas dans les exports d'une course : ils ne sont pas affichés.

## 15. Événements

Tout le journal, 617 événements pour la course complète, avec filtres par voiture et par type et une frise. Un type inconnu
est affiché, jamais caché. Sorties de piste et tentatives manquées ont la même place que les réussites.

## 16. Relecture des dépassements

Les 153 tentatives de la course complète sont listées, dont les 12 sans succès, avec leur raison. La relecture va de 4 s avant
à 3 s après, avec suivi des deux voitures, ralenti et boucle. L'issue n'est annoncée qu'au moment où le moteur l'a
enregistrée.

## 17. Résultats

Classement officiel, chiffres de la course, événements principaux. La page sépare quatre choses : simulation, résultat
calculé, hypothèse physique, validation expérimentale. Elle rappelle que le moteur est 6,9 % trop rapide sur la seule
voiture réelle comparée, et que cette course ne prédit aucune course réelle.

## 18. Démonstrations

| | Course courte | Course complète |
| --- | --- | --- |
| Voitures, tours | 8, 5 | 20, 10 |
| Durée | 333,72 s | 690,37 s |
| Tentatives réussies | 9 sur 9, dont 6 sur des attardés | 141 sur 153, dont 106 sur des attardés |
| Sorties de piste | 0 | 4 |
| Taille | 0,42 Mo | 1,62 Mo |
| Empreinte | `65d0247b77c95685` | `3df3bf0a403bd7f3` |

Ce sont les courses `sprint` et `full_race` du moteur, sans aucune retouche. L'empreinte de la seconde est celle du rapport
de phase 04. Elles ne contiennent ni abandon, ni contact : une troisième course, réservée aux tests, couvre l'abandon et le
non-partant. Son abandon est écrit par son scénario.

Les quatre autres courses fournies ont aussi été ouvertes dans le lecteur : leur classement a été comparé à l'export à
25 instants, sans écart.

## 19. Préparation GitHub Pages

Site statique, chemins relatifs, ou `/CHRONO/` avec `CHRONO_BASE`. Les parcours dans les navigateurs s'exécutent sur le site
construit pour `/CHRONO/`. Aucun secret, aucun appel extérieur : un test échoue si la page contacte un autre site.

[replay.yml](../.github/workflows/replay.yml) contrôle puis publie ce même site. Le workflow du moteur, `ci.yml`, n'a pas
changé.

**Le site est public et vérifié : <https://dakarioo.github.io/CHRONO/>.** GitHub Pages n'était pas activé sur le dépôt ; il
l'a été pendant cette phase, avec la source *GitHub Actions*. Vérifications faites sur l'adresse publique, le 29 décembre
2026 :

- les 48 fichiers des deux paquets ont le SHA-256 du dépôt ;
- la course complète s'ouvre et se lit sous Chromium, Firefox et WebKit, sans erreur dans la console ;
- la page ne contacte que `dakarioo.github.io`.

## 20. Tests frontend

| Niveau | Résultat |
| --- | --- |
| Unités et composants (Vitest) | 116 réussis |
| Avec les deux démonstrations comparées en entier | 132 réussis |
| Parcours (Playwright) | 25 réussis : 23 sous Chromium, le parcours complet sous Firefox et WebKit |
| Couverture | 89,8 % des instructions, 91,1 % des lignes, 79,9 % des branches |
| Biome, TypeScript, construction | Sans erreur |

Neuf défauts introduits volontairement dans le code, un à la fois : les neuf ont été détectés. Exemples : voitures du
mauvais côté de l'axe, vitesse de lecture ignorée, écart à la voiture précédente affiché à la place de l'écart au leader.

## 21. Tests Python

**1 485 tests réussis et 2 échecs attendus**, en 140 s. Les échecs attendus sont les deux défauts du moteur (§ 26) : ils
préviendront quand le moteur sera corrigé. 38 tests réussis s'ajoutent aux 1 447 de la phase 04. Ruff et mypy sans erreur.

## 22. Benchmarks

`npm run benchmark` mesure le site construit dans Chromium, sans carte graphique, sur un Core Ultra 9 185H. Tableau
complet : [VIEWER.md](benchmarks/phase_05/VIEWER.md). Les fichiers sont lus sur le disque : le réseau n'est pas compté.

La machine servait aussi à d'autres travaux, et le script inscrit la charge qu'il trouve en démarrant. La série publiée a
été faite avec 13 à 19 % du processeur pris par d'autres programmes. Deux séries sur une machine plus chargée ont été
écartées. À pleine charge, tout était environ deux fois plus lent : 15 images par seconde au lieu de 42 à 8× sur processeur
ralenti.

## 23. Performances

| Mesure (médiane) | 8 voitures | 20 voitures |
| --- | ---: | ---: |
| Ouverture, du clic à la première image | 83 ms | 115 ms |
| dont lecture et contrôle des JSON | 6 ms | 15 ms |
| Dessin d'une image | 0,1 ms | 0,3 ms |
| Lecture à 1× : images par seconde, fil principal | 60, 15 % | 60, 17 % |
| Lecture à 8× | 60, 23 % | 60, 39 % |
| Lecture à 8×, processeur ralenti 4 fois | 38, saturé | 42, saturé |
| Déplacement dans la course, au plus | 12,5 ms | 18,6 ms |
| Mémoire, à l'ouverture puis course entière lue | 4,4 puis 9,1 Mo | 6,0 puis 15,5 Mo |

- **Usages essayés** : balayage de la barre, retours répétés de 5 s, sélections successives. Une image toutes les 16,7 ms en
  médiane, 33 ms au pire.
- **Changement de course** : 40 ms. Après 2, 4, 6 et 8 changements, la mémoire vaut 7,4, 8,1, 9,2 et 8,2 Mo : elle ne
  s'accumule pas.
- **Poids** : 378 ko de code, 127 ko compressés.
- **En ligne**, un seul essai par navigateur : course complète ouverte en 0,5 à 2 s.

Une optimisation a suivi les premières mesures : les libellés des courbes et de la barre de temps ne sont réécrits que si leur
texte change, ce qui a fait passer le fil principal d'environ 26 % à 15 % à 1×.

## 24. Accessibilité

Aucun défaut relevé par axe (WCAG 2.2 A et AA) sur sept écrans. Trois ont été trouvés et corrigés : un contraste
insuffisant, des boutons trop petits et un tableau hors de portée du clavier. Clavier complet, focus visible, réduction des
animations respectée, cinq tailles de fenêtre sans débordement, de 390 à 1 920 pixels de large.

Un outil automatique ne voit qu'une partie des défauts. **Aucun lecteur d'écran n'a été essayé, ni aucune personne
extérieure.** La carte elle-même n'est pas lisible autrement que par les yeux : classement et journal donnent la même
information en texte.

## 25. Limites

- Toutes celles du [moteur](../docs/RACING.md#limites). Rien ici ne valide son réalisme.
- Vue de dessus, apparence provisoire.
- Une voiture arrivée disparaît de la carte, comme dans le moteur.
- Pas de détail entre deux relevés : une oscillation de moins de 0,1 s est invisible.
- Les 10 à 20 premières secondes d'une grille serrée se lisent mal en vue générale : il faut zoomer ou suivre une voiture.
- Safari n'a pas été essayé sur un Mac, seulement son moteur, WebKit.

## 26. Problèmes rencontrés

### Défauts du moteur, non corrigés

**Numéro de virage.** Dans les tentatives et dans `events.csv`, `corner` est le rang du virage parmi ceux où le pilote freine.
Sur `fast`, un virage passe à fond : les numéros suivants sont décalés par rapport à la carte.

- Test : `test_the_engine_numbers_the_corners_like_the_map`.
- Dans le lecteur : le virage est retrouvé par la distance, pas par ce numéro.
- Correction proposée : dans `chrono/racing/tactics.py`, prendre le numéro de `track_layout` au lieu du compteur. Le
  mouvement des voitures ne change pas ; les exports, si.

**Tours de retard à l'arrivée.** Le classement provisoire divise un retard en mètres par la longueur du tour. Une voiture
arrivée avec un tour de moins est à 1 987,5 m du leader sur un tour de 1 987,9 m : elle est à 0 tour au lieu de 1. Deux
voitures concernées dans la course courte, cinq dans la course complète.

- Test : `test_the_last_provisional_classification_agrees_with_the_result`.
- Le classement final est juste. Le lecteur affiche la valeur enregistrée et renvoie aux résultats.
- Correction proposée : dans `RaceControl.standings`, compter les tours terminés dès que la voiture est arrivée.

Ces corrections changeraient des exports existants. Elles demandent un commit et un numéro de version à part.

### Particularité, sans être un défaut

Les écarts provisoires sont pris à la dernière ligne de chronométrage de chaque voiture. Ils peuvent donc contredire l'ordre
de quelques dixièmes : à 5 min 00 s, le 8ᵉ est à 28,390 s et le 9ᵉ à 28,210 s. C'est expliqué dans
[CLASSIFICATION.md](../docs/CLASSIFICATION.md#écarts).

### Outils

- Sous Windows, Vitest ne trouve aucun test si le dossier courant commence par `c:` en minuscule. `npm test` contourne ce
  défaut.
- Vite refuse un second serveur du même projet : fermer `npm run preview` avant les parcours.

## 27. Corrections

Défauts du lecteur, trouvés par l'usage, la relecture ou les tests, puis corrigés :

| Défaut | Correction |
| --- | --- |
| Carte arrêtée sur la grille quand la course s'ouvre à un autre instant | Dessin au bon instant dès l'ouverture |
| Carte vide pendant une image au retour des résultats | Dessin dans le même appel que le redimensionnement |
| Course qui avance de toute la durée passée dans un autre onglet | L'horloge apprend l'heure avant de repartir |
| Bandeau de relecture par-dessus la piste | Bandeau au-dessus de la carte |
| « Lecture arrêtée » encore affiché après la reprise | Message retiré à la première tranche lue |
| Espace sans effet après un clic sur un onglet | La touche revient à la lecture |
| Contraste et taille de deux éléments | Couleur et taille revues |
| Fin d'un tableau trop large hors de portée du clavier, vu seulement sous Linux | Le tableau prend le focus et les flèches |

## 28. Dette technique

- Un très long export serait lu en entier avant le résumé. Au-delà de 500 Mo, une archive est refusée.
- Les noms français des états et des causes sont écrits dans le lecteur : un nouveau code du moteur s'affichera tel quel.
- Les captures d'écran ne sont pas comparées automatiquement : l'apparence est provisoire.
- Les démonstrations sont dans le dépôt, 2 Mo. Les refaire après chaque changement du moteur alourdira l'historique.

## 29. Historique Git

Branche `main`, sans attribution à un assistant.

| Commit | Objet |
| --- | --- |
| `6d7f74e` | feat(replay): pack an exported race for a viewer |
| `36e55ae` | test(replay): compare the packages with their races, value by value |
| `6a39dfb` | feat(viewer): read and validate the packages in the browser |
| `0e5105a` | feat(viewer): draw the track and the cars, and play the race |
| `9833ed7` | feat(viewer): show the classification, the cars, the events and the results |
| `04b4015` | feat(viewer): provide the short race and the full race |
| `fe25c32` | test(viewer): check the display against the files of the engine |
| `86331b8` | fix(viewer): draw the map at once when its size changes |
| `34aae01` | fix(viewer): wait while the page is hidden |
| `683cf93` | chore: release 0.5.0 |
| `805983f` | ci: check the viewer, then publish it on GitHub Pages |
| `3f14e55` | feat(viewer): show the main events of a car under its charts |
| `6e1e5ca` | fix(viewer): let the keyboard reach the end of a table wider than its place |
| `fac4b48` | docs: explain CHRONO Replay, the format of its packages and its development |
| `17ef590` | test(viewer): measure the viewer in a real browser |
| `a987550` | docs: give the public address of the viewer, and how the track becomes pixels |

S'y ajoute le commit de ce rapport. L'identité est celle qui était configurée dans le dépôt, `Antonin Cavory-Dupuis`.

## 30. État de la CI

État après le push de `6e1e5ca`, tout est réussi :

| Workflow | Tâche | Durée |
| --- | --- | ---: |
| CI | Ruff et mypy | 0 min 18 s |
| CI | Tests, Linux, Python 3.11 | 7 min 51 s |
| CI | Tests, Linux, Python 3.13 | 3 min 31 s |
| CI | Tests et couverture, Linux, Python 3.14 | 6 min 01 s |
| CI | Tests, Windows, Python 3.12 | 8 min 35 s |
| CI | Scénarios de course | 2 min 36 s |
| Replay | Biome, types, tests unitaires, Node 22 | 0 min 14 s |
| Replay | Parcours dans trois navigateurs, Node 24 | 1 min 29 s |
| Replay | Publication | 0 min 10 s |

Couverture Python : **97,48 %**. Seuil : 90 %.

Le premier passage du workflow « Replay », sur `805983f`, avait échoué, et rien n'avait été publié. Deux causes : un tableau
hors de portée du clavier avec les polices de Linux, un vrai défaut ; et un test qui regardait la carte avant la fin de la
lecture. Les deux sont corrigés, et le test a été rejoué avec des fichiers volontairement lents.

## 31. Résultat du push

Poussé sur `origin/main`, sans forçage : `3a8d6bf` → `805983f` → `6e1e5ca`, puis les documents et ce rapport. `origin/main`
n'avait reçu aucun autre commit : ni conflit, ni fusion.

Une copie neuve du dépôt s'installe avec `npm ci` en 9 s, sans vulnérabilité connue. Ses tests et ses parcours passent, et
les commandes du mode d'emploi ont été suivies une à une, jusqu'à l'ouverture d'une nouvelle course.

## 32. Verdict final

**VALIDÉ**

| Critère | Constat |
| --- | --- |
| Démarre localement, sans Python | Copie neuve, `npm ci` puis `npm run dev` |
| Courses existantes chargeables | Sept courses préparées et contrôlées, ouvertes dans le lecteur |
| Circuit et positions fidèles | Chaque relevé des deux démonstrations comparé à l'export |
| Commandes, classement, sélection, télémétrie, événements | Tests de composants et parcours |
| Dépassements rejouables, résultats affichés | Tests de composants et parcours |
| Erreurs gérées | Fichiers absents, abîmés, contradictoires ou d'une autre version essayés |
| Tests frontend et Python, construction | Réussis ici et sur GitHub |
| GitHub Pages | Site public vérifié |
| Documentation, rapports, publication | Faits |

Ce verdict a trois bornes :

1. **Il ne dit rien du réalisme.** Montrer une course avec exactitude ne la rend pas plus vraie. Les réserves de la phase 04
   restent entières.
2. **Le moteur a deux défauts connus**, dans ses exports et non dans le mouvement des voitures (§ 26).
3. **L'accessibilité et l'ergonomie n'ont été jugées que par des outils et par leur auteur** (§ 24).

## Reproduire

```bash
uv sync --all-extras
uv run pytest -n auto --dist loadgroup
uv run python scripts/build_demos.py                    # les deux démonstrations, comparées à leur course
uv run python scripts/replay_interpolation_study.py
uv run chrono replay check replay/public/demos/sprint

cd replay
npm ci
npx playwright install chromium firefox webkit
npm run lint && npm run typecheck && npm test
npm run test:e2e
npm run build && npm run benchmark                      # seul sur la machine
npm run dev                                             # http://localhost:5173/
```

Comparaison complète avec les exports bruts : voir [REPLAY_DEVELOPMENT.md](../docs/REPLAY_DEVELOPMENT.md#tests).
