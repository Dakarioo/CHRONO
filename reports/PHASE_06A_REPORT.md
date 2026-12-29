# Rapport de la phase 06A : CHRONO / Identity Lab

29 décembre 2026. CHRONO 0.6.0, exports de course 1.1.0, paquets de relecture 1.1.0. Modèles inchangés : physique 2.0.0,
pilote 1.2.0, course 1.0.0.

## 1. Résumé exécutif

Deux défauts du moteur sont corrigés, et un laboratoire permet de comparer quatre identités visuelles sur une même course,
calculée par CHRONO.

- **Laboratoire en service.** Quatre directions, trois écrans chacune : douze compositions animées, sur la même course et la
  même horloge. Adresse : <https://dakarioo.github.io/CHRONO/identity-lab.html>.
- **Mêmes données partout.** Un test compare aux fichiers du moteur ce qu'affiche chaque direction. Un autre retrouve les
  voitures dans les pixels des quatre cartes.
- **Moteur.** Numéro de virage et tours de retard corrigés. Les voitures roulent exactement comme avant : mêmes positions,
  mêmes temps, mêmes empreintes.
- **CHRONO Replay garde son apparence.** Il gagne un lien, et 1,3 ko de code compressé.
- **Aucune direction n'est choisie.** Aucune personne extérieure n'a encore donné son avis : le protocole est prêt, les
  essais restent à faire.

**Verdict : VALIDÉ** (§ 30).

### Lancer le laboratoire

```bash
cd replay
npm install
npm run dev        # puis ouvrir http://localhost:5173/identity-lab.html
```

Mode d'emploi, principes et protocole : [IDENTITY_LAB.md](../docs/IDENTITY_LAB.md).

## 2. Audit initial

Fait avant toute modification, sur `20bfa4e` : dépôt propre, `main` égal à `origin/main`. Suite Python réussie, 116 tests du
lecteur réussis, types et règles sans erreur.

| Constat | Conséquence |
| --- | --- |
| Les deux défauts de la phase 05 ont chacun un test qui échoue, comme prévu | Le test devient la preuve de la correction |
| Les corriger change le sens de deux champs exportés | Nouvelle version des formats, lecture des anciens conservée |
| L'horloge, les données et la position des voitures ne dépendent pas de l'apparence | Le laboratoire les reprend sans les copier |
| Une identité dans la page du lecteur risquerait de le modifier | Page séparée, `identity-lab.html` |

## 3. Corrections du moteur

| Défaut | Cause | Correction |
| --- | --- | --- |
| `corner` d'une tentative ne correspondait pas à la carte | Le moteur comptait les zones de freinage. Sur `fast`, un virage se prend à fond et décalait les suivants | Le numéro vient du tracé. L'ancien rang reste, sous le nom `braking_zone` |
| Une voiture arrivée avec un tour de moins était à « 0 tour » | Un retard en mètres divisé par la longueur du tour : 1 987,5 m pour un tour de 1 987,9 m | Une voiture arrivée ou arrêtée compte ses tours terminés, comme dans le résultat final |

Les deux tests qui échouaient passent, sur tous les circuits fournis pour le premier. Comparaison des trois courses
exportées, avant et après : positions, classement final, événements et tours identiques. Seuls changent les champs visés,
soit 9 tentatives sur 153 qui reçoivent `braking_zone` et 215 valeurs de `laps_down` dans la course complète.

Aucune loi physique, aucun coefficient d'aspiration, aucune règle de dépassement n'a été touché.

## 4. Versions et compatibilité

| Format | Avant | Après |
| --- | --- | --- |
| Export d'une course | 1.0.0 | 1.1.0 |
| Paquet de relecture | 1.0.0 | 1.1.0 |
| Export à plusieurs voitures | 1.1.0 | 1.2.0 |
| CHRONO | 0.5.0 | 0.6.0 |

- Les anciens exports et paquets se lisent toujours. Une petite course écrite par la version 0.5.0 est gardée dans les tests.
- Une valeur ancienne garde son ancien sens : le lecteur ne présente pas une zone de freinage comme un virage.
- Le lecteur de la phase 05, repris tel quel, lit les nouveaux paquets.
- Schémas, documentation et deux démonstrations refaits. Chaque valeur a été comparée aux nouvelles sorties du moteur.

## 5. Architecture Identity Lab

```text
données, horloge, positions du lecteur   (inchangées)
   -> facts.ts   ce qui s'affiche, une fois pour les quatre directions
   -> kit/       carte, commandes et courbes sans apparence
   -> wall/  timing/  plate/  poster/   jetons, signes, dessin de la carte, trois écrans
   -> Lab.tsx    barre de choix, comparaison, adresse
```

Le lecteur n'importe rien du laboratoire. Une direction reçoit des positions déjà calculées : elle choisit des traits et des
couleurs, elle ne peut pas déplacer une voiture. Environ 12 000 lignes avec les styles, aucune bibliothèque de plus.

![Les douze compositions](figures/phase_06a/compositions.png)

## 6. Direction Mur des stands

Un poste de travail d'ingénieur. Cases fixes séparées par un trait, fond presque noir, la couleur réservée aux états. Seule
direction à montrer en permanence l'état des vingt voitures et les places gagnées. Une case qui change s'allume comme un
voyant.

**Force** : la plus rapide à lire quand on la connaît. **Risque** : la moins surprenante, et dense pour un visiteur.

## 7. Direction Chronométrie

Le temps comme matière. Un chrono de 208 px, une règle de 40 secondes qui défile, vingt écarts dessinés à l'échelle, un
seul rouge pour l'instant présent.

**Force** : rejoint le nom du projet, et le moment d'un dépassement se voit d'un coup d'œil. **Risque** : petite carte, et
un classement coupé sur un petit portable.

## 8. Direction Planche technique

Une planche de publication. Circuit coté, rayons, notes renvoyées par une lettre à un point de la piste, cartouche avec
l'empreinte de la course.

**Force** : la plus grande carte, aucun numéro sur la piste. **Risque** : traits fins perdus en miniature, et une précision
apparente supérieure à celle du moteur.

## 9. Direction Affiche de Grand Prix

Une affiche qui bouge. Quatre aplats, une seule pente, des numéros géants, une police dont la largeur varie. Les tableaux
restent calmes.

**Force** : la plus reconnaissable. **Risque** : elle peut faire oublier que la course est simulée, et fatiguer à l'usage.

Les compromis de chacune sont détaillés dans [IDENTITY_LAB.md](../docs/IDENTITY_LAB.md#les-quatre-directions).

## 10. Trois écrans par direction

| Écran | Contenu commun aux quatre |
| --- | --- |
| A. Course complète | Circuit, vingt voitures, classement et écarts, temps, tour, voiture choisie, événements, lecture |
| B. Dépassement | Les deux voitures, trajectoires, écart, vitesses, étapes, résultat, relecture |
| C. Résultats | Classement final, temps, tours, meilleur tour, faits de la course, empreinte |

L'issue d'une tentative n'est annoncée qu'au moment où le moteur l'a enregistrée. « Course simulée » figure sur les douze
compositions.

## 11. Système de comparaison

- Boutons, touches 1 à 4 pour la direction et A, B, C pour l'écran.
- **Changer de direction garde tout** : instant, vitesse, lecture en cours, voiture, tentative, événement.
- Deux directions côte à côte sur une seule horloge, plein écran, largeurs portable, tablette et téléphone.
- L'adresse garde les choix : une vue s'envoie par un lien.
- « CHRONO Replay » ouvre le lecteur au même instant.

![Planche technique et affiche, au même instant](figures/phase_06a/side_by_side.png)

## 12. Gestion des données

La course `full_race` est lue une fois, puis partagée. Le laboratoire s'ouvre à 1:41,2, instant fixé par une règle écrite
avant de regarder les images : la première tentative réussie, pour une place, après un tour complet.

Une valeur absente s'affiche comme absente. Régime, rapport et freins ne sont pas dans les exports : aucune direction ne les
montre. Entre deux relevés, la position est interpolée par la fonction du lecteur, à 1,1 cm près au plus.

## 13. Typographies

| Direction | Police | Poids |
| --- | --- | ---: |
| Mur des stands | B612 | 33,8 ko |
| Chronométrie | Hanken Grotesk | 35,8 ko |
| Planche technique | STIX Two Text, Sometype Mono | 82,9 ko |
| Affiche de Grand Prix | Anybody | 95,7 ko |

Toutes sont sous licence SIL Open Font License 1.1, notices [fournies](../replay/public/identity-lab-fonts.txt), et servies par le
site. Une police ne se charge qu'à l'ouverture de sa direction. Un test vérifie que les chiffres ont tous la même largeur.

## 14. Design tokens

Les mêmes 53 variables dans chaque direction : couleurs, états, modèles de voitures, polices, tailles, espacements,
bordures, rayons, ombres, courbes, signes et mouvements. Leur nom dit leur rôle, pas leur valeur. Les cartes et les courbes
les lisent aussi.

Des tests refusent un nom manquant, une couleur écrite ailleurs, un texte sous 4,5 : 1 ou un signe sous 3 : 1.

## 15. Animations

| Direction | Mouvement | Durée |
| --- | --- | ---: |
| Mur des stands | Un voyant qui s'allume en deux temps | 160 ms |
| Chronométrie | Un index qui glisse à vitesse constante | 400 ms |
| Planche technique | Un trait qui se trace | 520 ms |
| Affiche de Grand Prix | Un aplat ou un mot qui se met en place | 320 ms |

Aucune ne déplace une voiture, ne fait défiler un chrono ou ne retarde une valeur. Avec `prefers-reduced-motion`, seule la
course bouge encore.

## 16. Responsive

Trois mises en page par direction : large à partir de 1 240 px, tablette, puis téléphone sous 680 px. Fenêtres vérifiées :
1920 × 1080, 1440 × 900, 1366 × 657, 1280 × 800, 1280 × 720, 1080 × 810, 820 × 1180 et 390 × 844. La lecture reste toujours à
portée, et la page ne déborde jamais en largeur.

![Course et dépassement sur téléphone](figures/phase_06a/telephone.png)

## 17. Accessibilité

- **Aucun défaut trouvé par axe** (WCAG 2.2 A et AA) sur les douze compositions, en grand et sur téléphone.
- Contraste mesuré aussi à dix instants de la course, états rares compris. Le plus faible est de 5,8 : 1.
- Tout s'utilise au clavier, avec un focus visible. Les raccourcis à une lettre peuvent être désactivés.
- Aucune information portée par la couleur seule : numéro, forme, mot ou signe l'accompagnent.

Un outil automatique ne voit qu'une partie des défauts. **Aucun lecteur d'écran n'a été essayé.**

## 18. Tests automatisés

| Contrôle | Résultat |
| --- | --- |
| Python (pytest) | 1 509 réussis, plus aucun échec attendu |
| Ruff, format, mypy | Sans erreur |
| Lecteur et laboratoire (Vitest) | 215 réussis, 231 avec les courses comparées en entier |
| Parcours (Playwright) | 72 réussis : 68 sous Chromium, 2 sous Firefox, 2 sous WebKit |
| Biome, TypeScript, construction | Sans erreur |
| Couverture du lecteur et du laboratoire | 92,8 % des instructions, 83,7 % des branches |

Les tests du laboratoire vérifient notamment : mêmes valeurs dans les quatre directions et dans les fichiers du moteur,
horloge et choix gardés au changement, issue d'une tentative donnée à la fin seulement, aucun texte coupé ni recouvert à
plusieurs moments de la course, aucun numéro hors de la carte, carte immobile pendant que le journal s'allonge.

Huit erreurs ont été introduites exprès dans le code, une à la fois. Les huit ont été détectées.

## 19. Tests visuels

Les douze compositions ont été regardées dans sept tailles de fenêtre, à trois moments de la course, et cinq vues dans Firefox
et WebKit. Les images ne sont pas comparées automatiquement au pixel près : elles changeront encore.

Une première série de captures, toutes à 1:41,2, était satisfaisante et cachait pourtant des défauts visibles seulement au
départ ou après dix minutes (§ 23). Les tests regardent maintenant plusieurs moments.

## 20. Performances

Core Ultra 9 185H, Chromium sans carte graphique, 1440 × 900, 20 voitures. Tableau complet :
[LAB.md](benchmarks/phase_06a/LAB.md).

| Mesure | Replay | Mur | Chronométrie | Planche | Affiche |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lecture à 1×, images par seconde | 60 | 60 | 60 | 60 | 60 |
| Part du fil principal | 15,2 % | 14,1 % | 17,4 % | 14,4 % | 14,7 % |
| Processeur ralenti 4 fois, images par seconde | 60 | 57 | 56,5 | 59 | 57,5 |
| Passage à cette direction, médiane | – | 45 ms | 41 ms | 37 ms | 40 ms |

- Changement d'écran : 36 ms en médiane, 50 ms au plus.
- Deux directions côte à côte : 60 images par seconde.
- Mémoire : 12 Mo après 46 changements. Elle ne s'accumule pas.

**Conditions.** Cette série a été faite au calme : 7 % du processeur pris par d'autres programmes. Elle précède
`541b4a1` et `af52a48`, qui ne changent ni l'horloge ni le dessin des cartes. Deux séries faites après la première,
avec 18 et 19 % du processeur pris ailleurs, donnent toujours 60 images par seconde à 1×. Processeur ralenti, elles
descendent à 38-57 images par seconde, et CHRONO Replay, inchangé, baisse aussi dans la seconde, à 55,5.
**Ces écarts viennent de la machine : ils ne permettent pas de classer les directions.**

**Effet sur le lecteur public**, ancien et nouveau site ouverts neuf fois chacun : 126,1 puis 127,4 ko de code compressé, 177
puis 176 ms pour ouvrir la course complète en médiane. Aucun ralentissement mesurable.

## 21. Comparaison objective

Trois sortes de preuves sont séparées dans [IDENTITY_LAB.md](../docs/IDENTITY_LAB.md#comparer) : ce qui est mesuré, l'avis du
concepteur, les retours de personnes. La grille note les douze critères de 1 à 5, avec la raison et la nature de l'appui.

| Direction | Ses meilleures notes | Ses plus faibles |
| --- | --- | --- |
| Mur des stands | Classement, télémétrie, performance, évolution | Originalité |
| Chronométrie | Chronos, performance, cohérence | Lisibilité à 20 voitures |
| Planche technique | Lisibilité à 20 voitures, dépassements, cohérence | Chronos, téléphone, miniature, accessibilité |
| Affiche de Grand Prix | Miniature | Télémétrie |

Chaque direction a au moins un point fort que les autres n'ont pas. **Il n'y a ni total ni recommandation** : le poids des
critères dépend de l'usage voulu, donc du projet. Ces notes viennent de l'auteur des compositions, ce qui limite leur valeur.

**Retours humains recueillis : aucun.** Un [protocole](../docs/IDENTITY_LAB.md#essai-avec-trois-à-cinq-personnes) pour trois à
cinq personnes est prêt, avec tâches, réponses attendues et ordre de passage.

## 22. Limites

- Ni lecteur d'écran, ni vrai téléphone, ni Safari sur un Mac, ni personne extérieure.
- Une seule course et un seul circuit. Une autre grille ou un tracé très allongé changerait les compositions.
- Sous 760 à 930 px de haut, selon la direction, l'écran « course » demande de faire défiler la page.
- Les plus petits textes font 11 px dans trois directions.
- Au départ, vingt voitures tiennent en 160 m : leurs numéros s'écartent beaucoup de la piste.
- À 360 px de large, la carte du dépassement en Chronométrie descend une fois de 21 px, après dix minutes de course.
- Le laboratoire ne remplace pas le lecteur : ni ouverture d'une course, ni comparaison de deux voitures, ni zoom libre.
- Les limites du [moteur](../docs/RACING.md#limites) restent entières. Une belle image ne rend pas une course plus vraie.

## 23. Problèmes rencontrés

| Problème | Vu par |
| --- | --- |
| Au départ, jusqu'à un numéro de voiture sur quatre hors de la carte, sur téléphone | Parcours de toute la course |
| La carte changeait de hauteur quand le journal s'allongeait | Mesure à plusieurs instants |
| Mise en page large cassée entre 1 080 et 1 239 px | Captures à d'autres largeurs |
| Voyant choisi illisible sur le mur : jaune sur jaune | Relecture des captures ; axe ne le signale pas comme une erreur |
| Colonnes trop étroites après dix minutes, quand les écarts s'allongent | Captures à 10:40 |
| Boucle de redimensionnement dans WebKit | Dernier passage complet dans trois navigateurs |
| Début de la courbe de vitesse caché par ses graduations, sur le mur | Relecture d'une capture |
| Issue d'une tentative écrite avant sa fin, dans les quatre directions | Essai des liens du protocole |
| Graduation écrite « -0 » | Même essai |
| Listes blanches sur texte blanc dans WebKit | Captures WebKit |
| Chiffres du grand chrono de largeurs différentes sous Linux | GitHub, premier push |
| Un test comparait l'empreinte exacte d'une course refaite, qui change d'une machine à l'autre | GitHub, deuxième push |

**Défaut trouvé dans CHRONO Replay, non corrigé.** Trois lignes de `replay/src/app/styles.css` (312, 941 et 957) contiennent
`auto-fitAll`, une valeur qui n'existe pas. Les courses de l'accueil, les chiffres et les colonnes des résultats restent sur
une seule colonne depuis la phase 05. Rien n'est illisible. La phase demandait de ne pas toucher au lecteur : la correction,
trois mots, est la première étape de la phase 06B.

## 24. Corrections

| Problème | Correction | Test qui le garde |
| --- | --- | --- |
| Numéros hors de la carte | Le placement reste dans le dessin et évite boutons et légendes | Toute la course, trois tailles, quatre directions |
| Carte qui bouge | Place réservée pour le journal | Hauteur mesurée à huit instants |
| Largeurs intermédiaires | Mise en page large à partir de 1 240 px | Fenêtres de 1 080 et 1 280 px |
| Voyant illisible | Couleurs revues, contraste calculé pour chaque état | Dix instants de la course |
| Colonnes trop étroites | Largeurs calculées sur la plus longue valeur | Textes coupés cherchés à trois instants |
| Boucle de redimensionnement | La courbe remplit une boîte de taille fixée | Parcours WebKit |
| Courbe cachée | Elle commence après ses graduations | Aucun : vérifié à l'œil |
| Chiffres inégaux sous Linux | Largeur exacte demandée au navigateur | Largeur des dix chiffres, sous Linux |
| Empreinte exacte dans un test | Comparaison des temps, au millionième de seconde | Le test lui-même, sur quatre systèmes de GitHub |
| Issue annoncée trop tôt | « Connue à la fin », puis l'issue et sa raison | Une tentative réussie et une annulée, une seconde avant et après leur fin |

## 25. Dette technique

- Trois valeurs `auto-fitAll` dans le lecteur (§ 23).
- Quatre fichiers du lecteur contiennent encore des couleurs écrites en dur, et l'attaque n'a pas la même couleur sur la carte
  et dans la bande des états.
- Les styles des quatre directions font 82 ko avant compression. Trois disparaîtront après le choix.
- Le classement du laboratoire ne liste pas les non-partants pendant la course. La course utilisée n'en a pas.
- Les noms français des états sont écrits dans le lecteur : un nouveau code du moteur s'afficherait tel quel.

## 26. Travaux recommandés

1. Utiliser le laboratoire, puis faire l'essai avec trois à cinq personnes.
2. Choisir une direction.
3. Suivre [PHASE_06B_PREPARATION.md](PHASE_06B_PREPARATION.md), avec
   [IDENTITY_MIGRATION.md](../docs/IDENTITY_MIGRATION.md) pour le code.
4. Reprendre ensuite le moteur, dans l'ordre de [PHASE_06_RECOMMENDATIONS.md](PHASE_06_RECOMMENDATIONS.md).

## 27. Historique Git

Branche `main`, sans attribution à un assistant.

| Commit | Objet |
| --- | --- |
| `fc98cf5` | fix(racing): number the corners of the attempts like the map |
| `0830212` | fix(racing): count the laps down of a stopped car by its completed laps |
| `161d4fb` | feat(export): version 1.1 of the races and of the packages, 1.2 of the several cars |
| `13d9e9e` | chore(viewer): build the demonstrations again with the corrected engine |
| `0128391` | test(viewer): refuse a later version whatever the current one |
| `634bc7e` | chore(lab): add the free typefaces of the four directions |
| `1f8a253` | feat(lab): share the race, the clock and the facts between directions |
| `a83537f` | feat(lab): draw the direction of the pit wall |
| `394afd8` | feat(lab): draw the direction of the chronometry |
| `4681f12` | feat(lab): draw the direction of the technical plate |
| `7125fc8` | feat(lab): draw the direction of the Grand Prix poster |
| `a955c69` | feat(lab): compare the four directions on one race and one clock |
| `c743e34` | test(lab): compare every direction with the engine and with the others |
| `1b7fdaf` | test(lab): measure the directions beside the viewer |
| `7648c93` | fix(lab): keep every value clear of the others in every window |
| `73ac095` | test(lab): count sizes, places and contrasts of the twelve compositions |
| `e962a30` | docs(lab): record the measures and the pictures of the twelve compositions |
| `d259736` | fix(lab): keep the map still, and every number and word in sight through the race |
| `845a455` | docs(lab): record the measures and the pictures of the final compositions |
| `541b4a1` | fix(lab): let no canvas change its own place, nor the marks hide the curve |
| `af52a48` | fix(lab): keep the outcome of an attempt for its end |
| `c38780a` | docs(lab): record the sizes and the pictures after the last corrections |
| `22b712b` | docs: present the four directions and how one becomes the identity of the viewer |
| `5c0e4ee` | docs: prepare the phase that will apply the chosen identity |
| `60c7545` | fix(lab): keep the digits of the great clock equal on Linux |
| `0c55e15` | test: compare the race run again with its times, not with its digest |

S'y ajoutent ceux de ce rapport. L'identité est celle qui était configurée dans le dépôt,
`Antonin Cavory-Dupuis`.

## 28. État de la CI

Tout est réussi : « CI » sur `60d5ebf`, « Replay » sur `60c7545`, dernier commit qui touche au site.

| Workflow | Tâche | Durée |
| --- | --- | ---: |
| CI | Ruff et mypy | 0 min 18 s |
| CI | Tests, Linux, Python 3.11 | 8 min 23 s |
| CI | Tests, Linux, Python 3.13 | 7 min 05 s |
| CI | Tests et couverture, Linux, Python 3.14 | 5 min 15 s |
| CI | Tests, Windows, Python 3.12 | 5 min 43 s |
| CI | Scénarios de course | 2 min 36 s |
| Replay | Biome, types, tests unitaires, Node 22 | 0 min 23 s |
| Replay | 72 parcours dans trois navigateurs, Node 24 | 3 min 23 s |
| Replay | Publication | 0 min 11 s |

Les 1 509 tests Python passent sur chaque système. Couverture Python : **97,48 %**. Seuil : 90 %.

Deux passages avaient échoué avant, tous deux utilement :

- « Replay » sur `5c0e4ee` : chiffres inégaux sous Linux. La publication a été bloquée, le site public n'a pas bougé.
- « CI » sur `60c7545` : une empreinte exacte dans un nouveau test, et un lien vers ce rapport, pas encore poussé.

## 29. Résultat du push

Poussé sur `origin/main`, sans forçage : `20bfa4e` → `5c0e4ee` → `60c7545` → `60d5ebf`, puis cette mise à jour du rapport.
`origin/main` n'avait reçu aucun autre commit : ni conflit, ni fusion.

**GitHub Pages est à jour**, publié le 29 décembre 2026 à 18 h 47 depuis `60c7545`. Vérifications faites sur l'adresse
publique, sous Chromium, Firefox et WebKit :

| Contrôle | Résultat |
| --- | --- |
| [CHRONO Replay](https://dakarioo.github.io/CHRONO/) | Ouvre et lit les deux courses, montre les résultats, même apparence |
| Démonstrations | 48 fichiers identiques à ceux du dépôt, par SHA-256 |
| [Identity Lab](https://dakarioo.github.io/CHRONO/identity-lab.html) | Douze compositions au même instant, course lue une seule fois |
| Retour au lecteur | Ouvert à l'instant où le laboratoire s'était arrêté |
| Erreurs dans la console, requêtes vers un autre site | Aucune |

## 30. Verdict final

**VALIDÉ**

| Critère | Constat |
| --- | --- |
| Deux défauts corrigés, tests de reproduction réussis | § 3 |
| Exports versionnés, démonstrations refaites, anciens fichiers lus | § 4 |
| Lecteur toujours en service | Ses parcours passent dans trois navigateurs ; site public vérifié (§ 29) |
| Quatre directions vraiment différentes | Chaque vignette ressemble d'abord aux autres écrans de sa direction |
| Trois écrans chacune, sur les mêmes données | Comparés aux fichiers du moteur |
| Comparaison qui garde l'état de lecture | Tests de composants et parcours |
| Navigation et interactions | Souris et clavier |
| Tests Python et frontend | Réussis ici et sur GitHub |
| Accessibilité, responsive, performances | Contrôlés et mesurés (§ 16, 17 et 20) |
| Documentation et rapports | Faits |
| Aucune identité choisie | Ni total, ni recommandation |

Ce verdict a trois bornes :

1. **Il porte sur le laboratoire**, pas sur le réalisme du moteur, toujours 6,9 % trop rapide face à la seule voiture réelle
   comparée.
2. **Personne d'extérieur n'a utilisé ces écrans.** Les notes sont celles de leur auteur.
3. **Une direction du laboratoire n'est pas encore une identité finie** : l'accueil, les erreurs et plusieurs panneaux du
   lecteur n'y sont pas dessinés.

## Reproduire

```bash
uv sync --all-extras
uv run pytest -n auto --dist loadgroup
uv run ruff check . && uv run ruff format --check . && uv run mypy

cd replay
npm ci
npx playwright install chromium firefox webkit
npm run lint && npm run typecheck && npm test
npm run test:e2e
npm run build && npm run measure:lab
npm run benchmark:lab                                   # seul sur la machine
```
