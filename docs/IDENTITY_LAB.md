# CHRONO / Identity Lab : quatre directions visuelles

CHRONO Replay a une apparence provisoire. Le laboratoire sert à en choisir une vraie : il montre quatre identités
complètes sur **la même course, au même instant, avec les mêmes valeurs**. On les regarde bouger, on les utilise, on les
compare.

**Aucune direction n'est retenue.** L'ordre de présentation n'est pas un classement. Le choix revient à l'auteur du
projet.

![Les douze compositions : une ligne par direction, puis course, dépassement et résultats](../reports/figures/phase_06a/compositions.png)

| Pour | Lire |
| --- | --- |
| Regarder et comparer | Ce document |
| Faire d'une direction l'identité officielle, côté code | [IDENTITY_MIGRATION.md](IDENTITY_MIGRATION.md) |
| Organiser cette étape | [PHASE_06B_PREPARATION.md](../reports/PHASE_06B_PREPARATION.md) |

## Ouvrir le laboratoire

En ligne : <https://dakarioo.github.io/CHRONO/identity-lab.html>. Chez soi, avec [Node.js](https://nodejs.org/) 22.12 ou plus
récent :

```bash
cd replay
npm install
npm run dev        # puis ouvrir http://localhost:5173/identity-lab.html
```

La barre du haut choisit la direction, l'écran, une seconde direction à mettre à côté et la largeur (portable, tablette,
téléphone). Le bouton « CHRONO Replay » revient au lecteur, au même instant.

| Touche | Effet |
| --- | --- |
| 1 2 3 4 | Direction |
| A B C | Écran : course complète, dépassement, résultats |
| D | Mettre deux directions côte à côte, ou une seule |
| F, puis Échap | Plein écran, puis retour |
| J K | Voiture suivante ou précédente du classement |
| R | Relire la tentative de dépassement |
| Espace, ← →, Début, Fin, + − | Lecture, comme dans [CHRONO Replay](REPLAY.md#clavier) |

Les raccourcis à une lettre se désactivent dans « Aide ». L'adresse de la page garde tous les choix : on peut l'envoyer à
quelqu'un. Exemple : `identity-lab.html?direction=planche&ecran=depassement&t=101.2&voiture=17`.

## Ce qui est commun, pour une comparaison juste

- **Une course** : `full_race`, 20 voitures, 10 tours, lue une seule fois. Changer de direction ne recharge rien.
- **Une horloge** : l'instant, la vitesse de lecture, la voiture, la tentative et l'événement choisis ne changent pas quand la
  direction change.
- **Les mêmes faits** : classement, écarts, vitesse, état, tentative et résultat sont lus par un seul module, sur les valeurs
  enregistrées par le moteur. Une direction les présente, elle ne les calcule pas.
- **Les mêmes positions** : les quatre cartes placent les voitures avec les fonctions du lecteur. Une direction peut écarter
  un numéro de sa voiture pour qu'il reste lisible, jamais la voiture.
- **Les mêmes informations essentielles**, dont la mention « Course simulée » sur chaque écran.

L'issue d'une tentative n'est écrite qu'à la fin, comme dans le lecteur. Les courbes et les trajectoires, elles, sont
tracées en entier dès le début.

Le laboratoire s'ouvre à 1:41,2, quand le n° 17 est à la hauteur du n° 4. Cet instant suit une règle écrite avant de regarder
les images : la première tentative réussie, pour une place, après un tour complet.

## Les quatre directions

| | Mur des stands | Chronométrie | Planche technique | Affiche de Grand Prix |
| --- | --- | --- | --- | --- |
| **Idée** | Un poste de travail d'ingénieur | Le temps comme matière | Une planche de publication | Une affiche qui bouge |
| **Ce qui domine** | Des états, des cases fixes | Le chrono, une règle qui défile | Le circuit coté, des repères | Un numéro géant, des aplats |
| **Fond** | Presque noir | Gris clair | Papier bleuté | Rose, orange, bleu |
| **Couleur** | Un état, jamais un décor | Un rouge : l'instant présent | Un rouge : ce qui est mesuré | Quatre aplats francs |
| **Modèle d'une voiture** | Forme : carré, rond, losange | Écrit en toutes lettres | Rond plein, vide ou à moitié plein | Couleur et initiale |
| **Voiture choisie** | Ligne jaune | Ligne noire | Ligne bleu pâle, repère plein | Aplat bleu |

### 1. Mur des stands

**Principes.** Une grille stricte de cases séparées par un trait. Chaque information a une place fixe : l'œil va vers la case
qui change.

**Compositions.** *Course* : classement à gauche, avec les places gagnées, circuit au centre, voiture suivie à droite, puis
l'état des vingt voitures et le journal. *Dépassement* : vue de dessus, piste dépliée, écart au fil du temps, étapes de la
manœuvre. *Résultats* : le tableau complet, les chiffres et les faits à côté.

**Mouvement.** Une case qui change d'état s'allume en deux temps, 160 ms, comme un voyant.

**Forces.** La plus dense et la plus rapide à lire pour un habitué. Seule direction à montrer en permanence l'état de toutes
les voitures.

**Risques.** Le tableau de bord sombre est un genre connu : c'est la moins surprenante des quatre. La densité peut faire
reculer un visiteur.

**Compromis.** La carte n'occupe que 35 % de l'écran : le reste va aux panneaux.

### 2. Chronométrie

**Principes.** Aucune boîte. Le temps est le plus grand élément de la page, et tout écart est dessiné à l'échelle sur une
graduation.

**Compositions.** *Course* : le chrono sur 208 px, une règle de 40 secondes qui défile, vingt écarts dessinés, un petit
circuit. *Dépassement* : l'écart et la durée en grand, puis un trait par relevé, au-dessus puis au-dessous de la ligne quand
la voiture passe. *Résultats* : le temps du vainqueur, puis les arrivées sur une échelle de secondes.

**Mouvement.** Vitesse constante, 400 ms : un index qui va d'une graduation à la suivante ne ralentit pas. La règle avance
avec le temps de la course, pas avec une animation.

**Forces.** Rejoint le nom du projet. Le moment où une voiture passe se voit d'un coup d'œil.

**Risques.** Sur une carte à 12 % de l'écran, on suit mal les voitures. Les chiffres très fins demandent une bonne vue et un
bon écran.

**Compromis.** Pas de courbe de vitesse : une échelle qui glisse la remplace. Sur un petit portable, la moitié du classement
demande de faire défiler.

### 3. Planche technique

**Principes.** Une feuille, un cadre, des figures numérotées. Ce qui est mesuré est coté sur le dessin, et les notes renvoient
à un point du circuit par une lettre.

**Compositions.** *Course* : le circuit avec ses rayons, ses distances et ses cotes, un tableau, des notes localisées, un
cartouche. *Dépassement* : la piste dépliée avec une silhouette par seconde et la cote de l'écart. *Résultats* : une courbe des
places qui aboutit à la ligne du tableau.

**Mouvement.** Un trait qui se trace, 520 ms, rapide au départ et précis à la fin.

**Forces.** La plus grande carte. Aucun numéro ne couvre la piste. Belle en image fixe et à l'impression.

**Risques.** En miniature, les traits fins disparaissent. Le ton peut sembler austère, et une planche suggère une précision
que le moteur n'a pas : il est [6,9 % trop rapide](VALIDATION.md#comparaison-à-des-mesures-réelles) sur la seule voiture
réelle comparée.

**Compromis.** Beaucoup de petites écritures, donc de plus longues pages sur téléphone.

### 4. Affiche de Grand Prix

**Principes.** Quatre aplats, une seule pente, une police qui va de 50 à 150 % de largeur. Les numéros deviennent des images.
Les tableaux restent calmes.

**Compositions.** *Course* : le numéro de la voiture suivie en géant, le circuit comme un signe, les trois premiers en bandeaux.
*Dépassement* : les deux numéros face à face, avec un mot, « attaque », « à hauteur » ou « est passé ». *Résultats* : le
vainqueur sur la moitié de la page.

**Mouvement.** Un aplat ou un mot qui se met en place en 320 ms, avec un arrêt net.

**Forces.** La plus reconnaissable. On comprend qui affronte qui sans rien lire d'autre.

**Risques.** Elle peut faire oublier que la course est simulée. Des couleurs aussi fortes fatiguent sur un long usage.

**Compromis.** Une seule voiture est vraiment mise en avant, et sa vitesse n'a pas de courbe.

![Course et dépassement sur téléphone, dans les quatre directions](../reports/figures/phase_06a/telephone.png)

## Typographies

Toutes sont libres, sous licence SIL Open Font License 1.1, et servies par le site : aucun service extérieur n'est appelé.
Auteurs et licence : [identity-lab-fonts.txt](../replay/public/identity-lab-fonts.txt).

| Direction | Police | Pourquoi | Poids |
| --- | --- | --- | ---: |
| Mur des stands | B612, 400 et 700 | Dessinée pour les écrans de cockpit : chiffres distincts à petite taille | 33,8 ko |
| Chronométrie | Hanken Grotesk, variable | Une seule famille, du très fin (210) au très gras (800) | 35,8 ko |
| Planche technique | STIX Two Text, Sometype Mono | Une police de revue scientifique, une machine à écrire pour les mesures | 82,9 ko |
| Affiche de Grand Prix | Anybody, variable | Sa largeur varie de 50 à 150 % : elle sert de dessin | 95,7 ko |

L'affiche emprunte à Hanken Grotesk les signes « + », « ° » et « × », trop petits dans Anybody.

## Jetons de design

Chaque direction définit les mêmes 53 variables CSS, avec ses valeurs, dans son fichier `tokens.css`. Les composants, les
courbes et les cartes lisent ces variables : changer une valeur change tout ensemble. Un test refuse une couleur écrite
ailleurs, un nom manquant ou un contraste insuffisant.

| Jetons | Mur | Chronométrie | Planche | Affiche |
| --- | --- | --- | --- | --- |
| Surface, texte | `#131512`, `#edf0e8` | `#d5d8d4`, `#0e100f` | `#f2f6f5`, `#0f2e3d` | `#ffc8db`, `#170b33` |
| Accent | `#ece35a` | `#a61e0a` | `#b3261e` | `#ff6b1a` |
| Sélection | `#ece35a` | `#0e100f` | `#cfe3ee` | `#2b3bff` |
| Attaque | `#ff9a4d` | `#a61e0a` | `#b3261e` | `#ff6b1a` |
| Réussite, échec | `#86d99a`, `#ff8c7e` | `#0d5630`, `#8a1a09` | `#1a6338`, `#a3221a` | `#0d5a2c`, `#9b1220` |
| Texte courant, donnée | 13 px, 15 px | 14 px, 15 px | 15 px, 13 px | 14 px, 16 px |
| Plus grand jeton de taille | 52 px | 208 px | 44 px | 132 px |
| Graisse des chiffres | 700 | 210 | 500 | 900 |
| Espacements | 4 à 24 px | 4 à 40 px | 4 à 28 px | 4 à 36 px |
| Bordure forte | 2 px | 1 px | 1,5 px | 6 px |
| Rayon, ombre | aucun | aucun | aucun | aucune |
| Trait des courbes | 1,5 px | 1,25 px | 1,25 px | 4 px |
| Durée d'entrée | 160 ms, 2 paliers | 400 ms, constante | 520 ms, freinée | 320 ms, arrêt net |

Les autres jetons : surfaces relevée et creuse, lignes, texte discret, erreur, contour du clavier, modèles de voitures, piste,
grille des courbes, familles de polices, icônes et taille des boutons. Chaque direction a aussi ses dix-neuf signes, du
départ à l'abandon.

## Mouvement

Seule la présentation bouge. Une animation ne déplace jamais une voiture, ne fait jamais défiler un chrono et ne retarde
jamais une valeur : le texte est lisible dès la première image. Si le système demande moins de mouvement
(`prefers-reduced-motion`), plus rien ne bouge en dehors de la course.

## Comparer

Trois sortes de preuves, à ne pas mélanger.

### 1. Ce qui est mesuré

Deux scripts, à relancer après toute modification : `npm run measure:lab` compte ce qui se voit, `npm run benchmark:lab`
mesure la vitesse. Tableaux complets : [LAYOUT.md](../reports/benchmarks/phase_06a/LAYOUT.md) et
[LAB.md](../reports/benchmarks/phase_06a/LAB.md).

| Mesure | Mur | Chronométrie | Planche | Affiche |
| --- | ---: | ---: | ---: | ---: |
| Part de la carte sur l'écran « course » | 35 % | 12 % | 39 % | 23 % |
| Lignes du classement visibles, 1440 × 900 | 20 sur 20 | 20 sur 20 | 20 sur 20 | 20 sur 20 |
| Même mesure, 1280 × 720 | 16 sur 20 | 10 sur 20 | 20 sur 20 | 16 sur 20 |
| Plus petit texte | 12 px | 11 px | 11 px | 11 px |
| Contraste le plus faible d'un texte | 8,1 : 1 | 6,1 : 1 | 6,1 : 1 | 5,8 : 1 |
| Défauts d'accessibilité trouvés par axe | 0 | 0 | 0 | 0 |
| Longueur de l'écran « course » sur téléphone | 3,2 écrans | 2,5 | 2,8 | 2,4 |
| Lecture à 1×, images par seconde | 60 | 60 | 60 | 60 |
| Processeur ralenti 4 fois (Replay : 60) | 57 | 56,5 | 59 | 57,5 |
| Polices à charger | 33,8 ko | 35,8 ko | 82,9 ko | 95,7 ko |
| Écart d'une vignette avec les autres directions | 57 | 35 | 40 | 38 |

La vitesse a été mesurée sur une machine presque au repos. Les écarts entre directions sont plus petits que ceux d'une série
à l'autre : ils ne permettent pas de les classer. L'écart entre vignettes compare seulement les quatre directions entre elles, sur des images de 48 × 30 points.

### 2. L'avis du concepteur

Notes de 1 à 5, données par l'auteur des quatre directions, un assistant automatique. **Ce n'est pas une preuve.** 3 veut
dire « convient », 5 « point fort », 1 « à refaire ».

| Critère | Mur | Chrono. | Planche | Affiche | Raison principale | Appui |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 1. Lisibilité à 20 voitures | 4 | 2 | 5 | 3 | Taille de la carte ; sur la planche, les numéros sortent de la piste | Mesure, avis |
| 2. Clarté des chronos | 4 | 5 | 3 | 4 | Le temps est le sujet de la chronométrie ; en bas à droite sur la planche | Avis |
| 3. Lecture du classement | 5 | 3 | 4 | 3 | Une colonne et les places gagnées sur le mur ; deux colonnes en chronométrie | Mesure, avis |
| 4. Compréhension des dépassements | 4 | 4 | 5 | 3 | La cote de l'écart suit les voitures ; l'affiche dit l'essentiel, pas le détail | Avis |
| 5. Hiérarchie de la télémétrie | 5 | 3 | 4 | 2 | Courbe de vitesse sur le mur et la planche seulement | Avis |
| 6. Accessibilité | 4 | 3 | 3 | 4 | Aucun défaut mesuré ; chiffres très fins, petites écritures | Mesure, avis |
| 7. Utilisation sur téléphone | 3 | 4 | 3 | 4 | Longueur des pages ; aucun vrai téléphone essayé | Mesure, avis |
| 8. Performance | 5 | 5 | 4 | 4 | Même fluidité ; polices plus lourdes | Mesure |
| 9. Cohérence visuelle | 4 | 5 | 5 | 4 | Un seul geste partout : la graduation, la cote | Avis |
| 10. Reconnaissance en miniature | 3 | 4 | 3 | 5 | Tableau sombre courant ; traits fins perdus ; couleurs uniques | Mesure, avis |
| 11. Originalité | 2 | 4 | 4 | 4 | Le mur ressemble à d'autres outils | Avis |
| 12. Potentiel d'évolution | 5 | 3 | 4 | 3 | Une donnée de plus est une case de plus, ou une figure de plus | Avis |

**Pas de total.** Additionner supposerait douze critères de même importance. Or c'est ce poids qui dépend du projet, donc de
vous :

| Si le plus important est | Regarder d'abord |
| --- | --- |
| Un outil d'analyse qui s'enrichira (pneus, arrêts, stratégie) | Mur des stands, Planche technique |
| Un objet lié au nom du projet | Chronométrie |
| Montrer la rigueur, imprimer, publier | Planche technique |
| Être reconnu dans un portfolio | Affiche de Grand Prix, Chronométrie |

### 3. Les retours de personnes

**Aucun n'a été recueilli.** Le protocole suivant est prêt à servir.

## Essai avec trois à cinq personnes

**Qui.** Au moins une personne qui ne suit pas la course automobile, et une qui utilise surtout un téléphone. Compter environ
30 minutes par personne, sur le même écran pour toutes.

**Règles.** Ne pas dire quelle direction vous préférez. Ne pas aider pendant une tâche. Noter ce que la personne fait et dit,
pas ce que vous en pensez. N'écrire ni nom ni adresse : « personne 1 » suffit.

**Ordre.** Chacun voit les quatre directions, dans un ordre différent, pour que l'habitude ne profite pas toujours à la même :

| Personne | Ordre | | Personne | Ordre |
| --- | --- | --- | --- | --- |
| 1 | 1, 2, 4, 3 | | 3 | 3, 4, 2, 1 |
| 2 | 2, 3, 1, 4 | | 4 | 4, 1, 3, 2 |

Une cinquième personne reprend l'ordre 1. Avec moins de quatre personnes, l'ordre n'est plus équilibré : le noter.

**Moments.** La première direction vue utilise toujours le moment 1, la deuxième le moment 2, et ainsi de suite. Les
réponses changent donc à chaque fois. Dans l'adresse, remplacer `…` par `mur`, `chronometrie`, `planche` ou `affiche`.

| Moment | Écran « course » | Écran « dépassement » |
| ---: | --- | --- |
| 1 | `?direction=…&t=150&voiture=17&plein=1` | `?direction=…&ecran=depassement&tentative=26&t=126.5&plein=1` |
| 2 | `?direction=…&t=250&voiture=7&plein=1` | `?direction=…&ecran=depassement&tentative=9&t=38.3&plein=1` |
| 3 | `?direction=…&t=350&voiture=13&plein=1` | `?direction=…&ecran=depassement&tentative=35&t=205.5&plein=1` |
| 4 | `?direction=…&t=450&voiture=17&plein=1` | `?direction=…&ecran=depassement&tentative=85&t=381.7&plein=1` |

**Tâches et réponses attendues**, lues dans les données du moteur. Noter juste ou faux, et le temps en secondes.

| Tâche | Moment 1 | Moment 2 | Moment 3 | Moment 4 |
| --- | --- | --- | --- | --- |
| A. Qui est cinquième, à combien du meneur ? | N° 3, 18,424 s | N° 13, 13,248 s | N° 2, 24,657 s | N° 2, 30,159 s |
| B. À quelle vitesse roule la voiture choisie ? | 172,1 km/h | 115,8 km/h | 144,6 km/h | 160,2 km/h |
| C. Montrez-la sur le circuit. | N° 17 | N° 7 | N° 13 | N° 17 |
| D. Lancez la relecture. Qui attaque qui, et qu'arrive-t-il ? | Le 5 passe le 3 | Le 17 renonce derrière le 12 | Le 17 passe le 18 | Le 15 renonce derrière le 16 |
| E. Cette course a-t-elle eu lieu ? | Non, elle est simulée | Non | Non | Non |

La tâche E vérifie que l'identité ne trompe pas. Une seule réponse « oui » est une alerte, à noter pour la direction concernée.

**Questions, à la fin.**

1. Fermez les yeux : que vous reste-t-il de chaque direction ?
2. Laquelle utiliseriez-vous vingt minutes de suite ? Laquelle montreriez-vous à quelqu'un ?
3. Qu'est-ce qui vous a gêné dans chacune ?

**Dépouiller.** Une ligne par personne et par tâche : personne, rang, direction, tâche, juste ou faux, secondes, remarque. À
trois ou cinq personnes, on repère des blocages, on ne prouve pas de préférence : pas de moyenne à la virgule, pas de
pourcentage. Une tâche ratée par deux personnes dans la même direction est un défaut à corriger avant de choisir.

## Limites

- Aucun lecteur d'écran, aucun vrai téléphone et aucune personne extérieure n'ont été mis à contribution.
- Safari n'a été essayé qu'à travers WebKit, sous Windows.
- Une seule course et un seul circuit : une grille plus petite ou un tracé très allongé changeraient les compositions.
- Au-dessous de 760 à 930 pixels de haut, selon la direction et la largeur, l'écran « course » demande de faire défiler la
  page. C'est le cas de la plupart des petits portables.
- Les premières secondes, vingt voitures tiennent en 160 m : leurs numéros s'écartent beaucoup de la piste.
- Import d'une course, comparaison de deux voitures, filtres du journal et zoom libre restent dans CHRONO Replay.
