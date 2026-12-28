# Recommandations pour la phase 05 : voir les courses, puis les rendre plus riches

Rien de ce document n'est implémenté.

## Point de départ

La phase 04 fournit une course complète, calculée puis exportée : positions à 10 Hz, journal, classement à chaque
seconde, résultat. Une course de 20 voitures sur 10 tours demande environ 80 s de calcul et pèse 6,6 à 14,8 Mo selon le
format.

Trois faits doivent guider la suite :

- **Une course calculée ne se voit pas.** Les fichiers contiennent déjà tout ce qu'une animation demande.
- **Doubler est trop facile.** 83 % des tentatives réussissent, car la voiture attaquée ne se défend pas.
- **Le modèle n'est pas validé.** Il est 6,9 % trop rapide sur la seule voiture réelle comparée, et aucune course réelle
  n'a servi de comparaison.

## Ordre conseillé

| Ordre | Travail | Raison |
| ---: | --- | --- |
| 1 | Lecteur local d'une course exportée | Rend visibles les défauts du moteur, sans rien lui changer |
| 2 | Défense simple et course sur une trajectoire | Corrige les deux limites les plus visibles |
| 3 | Usure, carburant, arrêts, puis stratégie | Chaque étape dépend de la précédente |
| 4 | Identité, puis publication | À partir d'écrans qui fonctionnent |

La première étape ne dépend d'aucune autre. Elle suffit à une phase 05.

---

## Évolution du moteur

### Usure des pneus

- Adhérence qui baisse avec l'énergie dissipée dans le contact, une valeur par essieu. Le moteur calcule déjà les forces.
- Critère : avec une usure linéaire, le temps au tour suit la solution calculée à la main. Sans usure, la course de la
  phase 04 est inchangée bit pour bit.
- La température demande des paramètres que le projet n'a pas : plus tard.

### Carburant

- Masse qui diminue avec l'énergie fournie par le moteur.
- Critère : bilan de masse exact, et effet sur le tour égal à celui de deux voitures de masses différentes.
- Point d'attention : `RacingCar` prépare ses limites une fois par voiture. Une masse ou une adhérence variable oblige à
  les recalculer. Mesurer ce coût d'abord : c'est la part « physique et pilotage », 40 % du calcul à 20 voitures.

### Arrêts au stand

- Une voie des stands est une ligne de plus, avec une entrée, une sortie, une vitesse limitée et un emplacement.
- Critères : aucun contact dans la voie, temps perdu comparé à un calcul à la main, classement juste pendant l'arrêt.

### Stratégies de course

- Après l'usure et les arrêts seulement. Commencer par un arrêt et une usure linéaire, dont le meilleur tour d'arrêt se
  calcule exactement.
- Comparer des stratégies sur plusieurs graines : une seule course ne prouve rien.

### Événements

- Drapeaux jaune et bleu, voiture de sécurité, pluie. Chacun limite une vitesse ou l'adhérence de toutes les voitures.
- Une voiture qui abandonne disparaît aujourd'hui : la laisser au bord de la piste est le premier événement à écrire.
- Un abandon reste écrit par un scénario ou causé par une perte de contrôle, jamais ajouté pour animer la course.

### Défense de position

- Un seul changement de ligne, avant le freinage, à partir de la même observation figée. La règle du nombre de
  changements est un réglage.
- Critères : aucun contact sur les courses de la phase 04 refaites, plus de tentatives abandonnées, et aucun taux de
  réussite visé d'avance.
- Ajouter ensuite la tentative par l'extérieur et la perte d'appui derrière une voiture. Sans cette perte, suivre de près
  en virage est trop facile.

### Ce qui améliorerait le plus la fidélité

| Sujet | État | Travail |
| --- | --- | --- |
| Seconde voiture réelle | Trouvée : [Ferrari 250 LM, Palm Beach](https://purl.stanford.edu/hd122pw0365), licence ODC-By 1.0 | Rejouer le protocole de la phase 03, critères inchangés |
| Course sur une trajectoire | Les courses suivent l'axe : 6 à 10 % plus lent qu'une ligne optimisée | Des lignes de côté autour d'une ligne quelconque |
| Relief et dévers | Hypothèse de piste plate réfutée à Laguna Seca | Charge verticale variable le long du tour |
| Freinage en virage | Deux tiers du temps perdu par le pilote réel s'y trouvent | Séparer la part du pilote de celle du pneu |
| Dynamique de lacet | Absente : un changement de ligne n'a de limite que sa courbure | Une inertie et une vitesse de braquage |
| Prototype sur circuit bruité | 0,58 % d'écart, objectif de 0,3 % non atteint | Aucune méthode fiable trouvée en phase 03 |

---

## Visualisation

### Première interface locale

- Un lecteur de **dossiers exportés**. Il ne simule rien et le moteur ne le connaît pas.
- Une page locale sans serveur distant suffit : piste vue de dessus, voitures, classement, barre de temps.
- Critère : à tout instant, le classement affiché est celui de `classification_history.csv`.

### Animation des courses

- Interpoler entre deux positions distantes de 0,1 s, soit 7 m à 250 km/h. Interpoler le long de la piste, pas en ligne
  droite, sinon les voitures coupent les virages.
- Dessiner chaque voiture à sa taille et avec son cap : les deux sont exportés.
- Une position interpolée peut montrer deux voitures plus proches qu'elles ne l'ont été. `contacts` fait foi.

### Visualisation du circuit

- `race_result.json` contient la définition du circuit, et `chrono.tracks.loader.track_from_dict` en redonne l'axe et les bords.
  Exporter ces coordonnées une fois évitera de refaire ce calcul dans la page. Les virages nommés sont dans
  `multicar.json`.
- Montrer aussi les emplacements de la grille, donnés par l'événement `grid`.

### Suivi d'une voiture

- Vitesse, rang, écarts et situation : `state` dit si elle attaque, suit ou est retenue.
- Le temps passé derrière une voiture ou gêné par elle est dans `race_result.json`, tour par tour.

### Classement en direct

- Une ligne par seconde et par voiture existe déjà. Afficher les tours de retard, pas un temps, au-delà d'un tour.
- Un changement de place s'explique par sa cause : la montrer distingue un dépassement d'un départ ou d'une erreur.

### Télémétrie

- `positions` donne vitesse et accélération de toutes les voitures. Le détail à chaque pas n'est gardé que sur demande, et
  coûte 120 Mo de mémoire de plus pour 20 voitures et 10 tours.
- Réutiliser les comparaisons de la phase 03 plutôt que d'en écrire d'autres.

### Relecture des événements

- Une frise des événements, et un saut à l'instant choisi. Chaque tentative a un début, une fin et une issue.
- `race replay` prouve qu'un dossier redonne la même course sur la même machine. L'afficher à côté du résultat.

**Volume.** Les positions pèsent 12,7 Mo en CSV pour 10 tours, 8,4 Mo en `npz`, soit 42 à 64 Mo pour 50 tours. Pour une
page Web, prévoir un fichier par tranche de temps.

---

## Identité du produit

À commencer quand le lecteur fonctionne, sur de vrais écrans.

### Direction artistique

- Fixer d'abord ce que le produit montre : un laboratoire, pas un jeu. Les réserves scientifiques restent visibles à côté
  des résultats.
- Voitures, pilotes et circuits sont fictifs. N'utiliser aucun nom, logo ou livrée d'une vraie équipe.

### Ergonomie

- Trois questions guident l'écran : qui est où, pourquoi cette place a changé, où cette voiture perd du temps.
- Clavier, contraste et lecture sans couleur dès la première version. Vingt voitures ne se distinguent pas par vingt
  couleurs : ajouter le numéro.

### Identité graphique

- Une palette vérifiée pour les daltoniens, une police pour les chiffres à chasse fixe, un signe simple par état.

### Animation

- Le mouvement vient des positions simulées. Une transition ne doit jamais inventer un mouvement ni un événement.
- Permettre l'arrêt et la réduction des animations.

### Préparation de GitHub Pages

- Un site statique lit des exports déjà calculés : aucun calcul en ligne n'est nécessaire.
- Publier une ou deux courses en format compact, avec leur empreinte et la version du moteur.
- Écrire sur la page que ces courses ne prédisent aucune course réelle.

---

## À ne pas faire

- Mélanger l'affichage et le moteur.
- Régler la défense, l'usure ou l'aspiration pour obtenir une course plus animée.
- Ajouter les arrêts et la stratégie avant l'usure.
- Refaire les paramètres après avoir vu la seconde voiture réelle : elle perdrait sa valeur de test.
