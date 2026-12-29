# Préparation de la phase 06B : appliquer l'identité choisie

**Rien de ce document n'est implémenté.** La phase 06B commence quand une direction est choisie, et ce choix n'est pas fait.

| Pour | Lire |
| --- | --- |
| Voir et comparer les quatre directions | [Identity Lab](https://dakarioo.github.io/CHRONO/identity-lab.html), [IDENTITY_LAB.md](../docs/IDENTITY_LAB.md) |
| Savoir quel fichier devient quoi | [IDENTITY_MIGRATION.md](../docs/IDENTITY_MIGRATION.md) |
| Savoir ce qui a été vérifié | [PHASE_06A_REPORT.md](PHASE_06A_REPORT.md) |

## Ordre des travaux

| Étape | Résultat | Terminée quand |
| ---: | --- | --- |
| 0 | Petites corrections du lecteur actuel | Les grilles de l'accueil et des résultats ont plusieurs colonnes |
| 1 | Une direction choisie | Le choix et ses raisons sont écrits |
| 2 | Jetons consolidés | Le lecteur entier lit les jetons, sans changer d'aspect |
| 3 | Composants migrés, un par un | Toutes les fonctions du lecteur sont cochées |
| 4 | Mouvement | Rien ne bouge en dehors de la course si le système le demande |
| 5 | Vitesse, accessibilité, essais | Les seuils ci-dessous sont tenus |
| 6 | Version publique | Site, images et textes à jour |

Chaque étape se termine sur un site qui fonctionne et qu'on peut publier. À l'étape 2, l'aspect provisoire passe d'abord par
les jetons : si quelque chose casse, on sait que ce n'est pas le nouveau dessin.

## 0. Corriger d'abord

Dans `replay/src/app/styles.css`, trois lignes contiennent `auto-fitAll` au lieu de `auto-fit`. Trois grilles restent donc sur
une colonne depuis la phase 05. Le défaut a été vu en phase 06A et laissé en place, car le lecteur ne devait pas changer.

## 1. Choisir une direction

1. Ouvrir le laboratoire vingt minutes, sur les écrans où CHRONO sera vraiment montré.
2. Écrire en une phrase à quoi le site doit servir : outil d'analyse, vitrine, objet à publier. Les notes par critère
   n'ont de sens qu'avec cette phrase.
3. Faire passer [l'essai](../docs/IDENTITY_LAB.md#essai-avec-trois-à-cinq-personnes) à trois à cinq personnes. C'est la
   seule preuve qui manque.
4. Garder une direction. Noter ce qu'on lui reproche : ce sera le début du travail.

**Emprunter à une autre direction** est possible pour une figure (la règle de temps, la piste dépliée), avec les jetons de la
direction choisie. Ne pas mélanger deux palettes, deux polices ou deux mouvements : on perdrait ce qui a été comparé.

**Aucune ne convient ?** C'est une réponse valable. Dire ce qui manque, puis refaire une direction dans le laboratoire : la
course, l'horloge et les tests servent encore.

## 2. Consolider les jetons

- Déplacer la direction choisie dans `src/identity/`, avec ses jetons, ses signes et son peintre.
- Remplacer les dix variables de `styles.css` et les couleurs écrites dans quatre fichiers
  ([correspondance](../docs/IDENTITY_MIGRATION.md#couleurs-et-styles)).
- Ajouter les trois jetons qui manquent : voiture comparée, bande des états, voiture hors course.
- Étendre au lecteur les tests de jetons du laboratoire : aucune couleur hors des jetons, contraste de 4,5 pour les textes et
  de 3 pour les signes.

## 3. Migrer les composants

Un composant par commit, du plus partagé au plus particulier :

1. boutons, listes, onglets, barre de temps ;
2. carte, avec zoom, déplacement et calques ;
3. classement ;
4. panneau de la voiture et courbes ;
5. dépassements et journal ;
6. résultats ;
7. accueil, ouverture d'une course, erreurs.

L'accueil et les erreurs viennent en dernier mais demandent le plus d'invention : le laboratoire n'en propose aucun modèle.

**Conserver les fonctions.** La [liste des douze fonctions](../docs/IDENTITY_MIGRATION.md#fonctions-que-le-laboratoire-na-pas)
absentes du laboratoire sert de liste à cocher. Une fonction jugée inutile se retire par une décision écrite, pas par oubli.

## 4. Adapter les animations

- N'utiliser que les trois jetons de mouvement.
- Animer un changement d'état ou d'écran, jamais une position, un chrono ou l'arrivée d'une valeur.
- Vérifier chaque animation à 8× : un état qui change dix fois par seconde ne doit pas clignoter. Pas plus de trois éclairs
  par seconde.
- Garder la règle `prefers-reduced-motion` et son test.

## 5. Vérifier

### Seuils de performance

Mesurer avant et après, seul sur la machine, avec `npm run benchmark`.

| Mesure, 20 voitures | Aujourd'hui | Seuil proposé |
| --- | ---: | ---: |
| Lecture à 1× | 60 images/s | 60 |
| Lecture à 1×, processeur ralenti 4 fois | 60 images/s | 55 au moins |
| Lecture à 8×, processeur ralenti 4 fois | 42 images/s | 40 au moins |
| Ouverture, du clic à la première image | 115 ms | 150 ms au plus |
| Code compressé | 127 ko | 150 ko au plus |
| Polices | 0 | 100 ko au plus |

### Non-régression

- Tests de fidélité, de lecture et de mouvement : **inchangés**. S'il faut les modifier, la migration est allée trop loin.
- Tests des composants : ils cherchent des rôles et des textes, donc ils doivent survivre à la nouvelle mise en page.
- Parcours dans les trois navigateurs, anciens paquets 1.0 compris.
- Rien de coupé ni de caché au départ, après cinq et dix minutes et aux arrivées, de 360 à 1 920 pixels de large. Les défauts
  trouvés en phase 06A se cachaient dans ces instants-là, pas dans les captures.
- Contraste mesuré à plusieurs instants, états rares compris.

### Ce qu'aucun outil ne remplace

- Un essai avec un lecteur d'écran.
- Un essai sur un vrai téléphone, au doigt.
- Safari sur un Mac ou un iPhone.
- Les trois à cinq personnes, sur le lecteur migré cette fois.

## 6. Préparer la version publique

- Favicon, image de partage et titre dans la nouvelle identité.
- Captures de `README.md` et `docs/REPLAY.md` refaites.
- Mention « Course simulée » et résumé des limites visibles dès l'accueil.
- Notice de licence de la police choisie.
- Sort du laboratoire décidé : gardé comme trace, ou retiré.
- Numéro de version, puis publication par le workflow existant.
- Lien depuis le portfolio Pliodo : à décider à ce moment-là, dans son propre dépôt.

## Hors de la phase 06B

Défense, pneus, carburant, arrêts, autres circuits : voir
[PHASE_06_RECOMMENDATIONS.md](PHASE_06_RECOMMENDATIONS.md). Ne pas les mélanger à la migration : ils changent les données que
les tests utilisent pour la vérifier.

## Risques

| Risque | Parade |
| --- | --- |
| Perdre une fonction en route | Liste à cocher, un composant par commit |
| Une composition faite pour trois écrans tient mal avec tous les panneaux | Commencer par la carte et le classement ensemble, à 1 280 pixels |
| L'identité prend le pas sur les données | Tâche E de l'essai : la personne sait-elle que la course est simulée ? |
| Choisir sur une belle image fixe | Regarder la direction en mouvement, au départ et après dix minutes |
