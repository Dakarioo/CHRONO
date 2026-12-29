# Recommandations pour la phase 06

Rien de ce document n'est implémenté.

## Point de départ

CHRONO Replay montre les courses telles que le moteur les a calculées. Le regarder a confirmé trois faits :

- **Doubler est trop facile.** 141 tentatives sur 153 réussissent. À l'écran, la voiture attaquée ne réagit pas.
- **La moitié du spectacle vient des attardés.** 106 de ces 141 dépassements concernent des voitures qui ont un tour de
  retard ou plus, car les trois modèles ont des rythmes très différents.
- **L'apparence est provisoire**, mais les écrans, eux, sont éprouvés. Une identité peut maintenant partir de vrais
  contenus.

## Ordre conseillé

| Ordre | Travail | Pourquoi |
| ---: | --- | --- |
| 1 | Corriger les deux défauts trouvés en phase 05 | Petit, isolé, déjà couvert par deux tests |
| 2 | Choisir une direction visuelle, puis l'appliquer | Ne dépend pas du moteur |
| 3 | Version publique pour le portfolio Pliodo | À partir de cette identité |
| 4 | Défense et perte d'appui dans le trafic | Corrige la limite la plus visible |
| 5 | Pneus, carburant, arrêts, puis stratégie | Chaque étape dépend de la précédente |

Séparer les travaux visuels (2 et 3) des travaux du moteur (1, 4 et 5) : ils ne se vérifient pas de la même façon.

---

## A. Identité visuelle

Quatre directions, à départager sur maquettes. Chacune doit être essayée sur les **trois mêmes écrans** : course à 20
voitures, relecture d'un dépassement, résultats.

| Direction | Idée | Forces | Risques |
| --- | --- | --- | --- |
| **Mur des stands** | Un poste de travail d'ingénieur : dense, sombre, chiffres au premier plan | Proche de l'écran actuel, montre la rigueur | Déjà vu, intimidant pour un visiteur |
| **Chronométrie** | Le temps comme matière : cadrans, graduations, chiffres mécaniques, beaucoup de vide | Rejoint le nom du projet, mémorable | Moins de place pour les données |
| **Planche technique** | Le circuit comme un plan imprimé : fond clair, traits fins, cotes, légendes | Originale, lisible, belle en capture et à l'impression | Contraste à surveiller avec 20 voitures |
| **Affiche de Grand Prix** | Grands aplats, formes simples, couleurs franches, typographie forte | Très reconnaissable en portfolio | Peut faire oublier que la course est simulée |

Comment choisir :

1. Une maquette fixe par direction et par écran, avec les vraies données d'une même course.
2. Une grille notée : lisibilité à 20 voitures, lecture sans couleur, contraste AA, reconnaissance en miniature.
3. Un essai avec trois à cinq personnes, dont une qui ne connaît pas la course automobile.

À garder dans tous les cas : le numéro identifie la voiture, la couleur ne donne que son modèle, l'avertissement « course
simulée » reste visible. Aucune livrée, aucun nom et aucun logo d'une vraie équipe.

## B. Expérience interactive

| Piste | Détail | Critère |
| --- | --- | --- |
| **Moments forts** | Une liste courte et ordonnée : dépassements pour une place, sorties de piste, arrivées serrées | Règle écrite, à partir du journal seul |
| **Lecture d'une bataille** | Écart entre deux voitures au fil des tours, avec les tentatives placées dessus | Mêmes valeurs que l'historique |
| **Loupe** | Petite carte agrandie autour de la voiture suivie, la vue générale restant affichée | 60 images par seconde à 20 voitures |
| **Peloton** | Alternative à la carte au départ, où les voitures se recouvrent : écarts sur une ligne droite | Distances du moteur |
| **Graphique des positions** | Une ligne par voiture, tour par tour, cliquable | Classement enregistré |
| **Première visite** | Trois indications, une seule fois, faciles à passer | Essai avec des visiteurs |
| **Téléphone** | Carte et classement seuls, détails dans un volet | Utilisable d'une main |

À vérifier en priorité, car la phase 05 ne l'a pas fait : un essai avec un lecteur d'écran, et un essai avec des personnes
extérieures au projet.

## C. Moteur de course

### Corrections préalables

- `corner` : numéro du virage sur le tracé, au lieu du rang parmi les freinages.
- `laps_down` : tours terminés, dès que la voiture est arrivée.

Les deux changent les exports, pas le mouvement. Prévoir un numéro de version, puis refaire les démonstrations.

### Défense

- Un seul changement de ligne avant le freinage, décidé sur la même observation que les autres voitures.
- Critères : aucun contact sur toutes les courses de la phase 04 refaites, et aucun taux de réussite visé d'avance.
- Le lecteur devra montrer la défense : prévoir un état de plus dans `states`.

### Course sur une trajectoire optimisée

- Les courses suivent l'axe du circuit : 6 à 10 % plus lent qu'une ligne optimisée.
- Il faut des lignes de côté autour d'une ligne quelconque, et une distance de sécurité mesurée entre lignes différentes.
- Le lecteur est prêt en partie : il interpole le long de l'axe. L'étude de l'interpolation serait à refaire, l'erreur
  dépendant des écarts à l'axe.

### Aérodynamique dans le trafic

- L'aspiration existe, la perte d'appui derrière une voiture non : suivre de près en virage est trop facile.
- Coefficients à choisir dans la littérature, avec leur source, avant de regarder leur effet sur les courses.
- Critère : une voiture seule est inchangée, bit pour bit.

## D. Simulation avancée

| Étape | Contenu | Critère de vérification |
| ---: | --- | --- |
| 1 | **Carburant** : masse qui diminue avec l'énergie fournie | Bilan de masse exact ; tour égal à celui d'une voiture de cette masse |
| 2 | **Pneus** : adhérence qui baisse avec l'énergie dissipée, par essieu | Usure linéaire comparée à un calcul à la main ; sans usure, courses de la phase 04 inchangées |
| 3 | **Arrêts** : voie des stands, entrée, sortie, vitesse limitée | Aucun contact ; temps perdu comparé à un calcul à la main ; classement juste pendant l'arrêt |
| 4 | **Stratégie** : un arrêt, puis plusieurs | Meilleur tour d'arrêt connu exactement avec une usure linéaire ; plusieurs graines |

Mesurer d'abord le coût du calcul : une masse ou une adhérence variable oblige à refaire les limites de la voiture pendant
la course. La température des pneus demande des paramètres que le projet n'a pas : plus tard.

Côté lecteur, une usure et une masse sont deux colonnes de plus. Le format les accepte sans changer de version majeure.

## E. Publication pour le portfolio Pliodo

Le lecteur est déjà en ligne, avec son apparence provisoire : <https://dakarioo.github.io/CHRONO/>. Il reste à en faire une
page que l'on comprend sans connaître le projet.

| Travail | Détail |
| --- | --- |
| Page d'entrée | Ce qu'est CHRONO en deux phrases, une course qui démarre en un clic, les réserves scientifiques |
| Image de partage | Titre, description et image pour les réseaux, à partir d'une vraie course |
| Page « méthode » | Ce que le moteur calcule, ce qui est vérifié, l'écart de 6,9 % avec la voiture réelle |
| Lien vers un moment | Existe déjà (`?course=…&t=…`) : ajouter un bouton pour le copier |
| Mesure sur le site | Temps de chargement réel sur téléphone et en 4G, pas seulement en local |
| Intégration | Lien depuis Pliodo plutôt qu'une page incluse : plein écran, clavier et adresse restent utilisables |
| Conformité | Pas de traceur, donc pas de bandeau. Mentions légales à prévoir si le portfolio en demande |

Une course plus parlante aiderait : même modèle de voiture pour tous, moins d'attardés. Elle doit rester une vraie sortie du
moteur, choisie avant de la regarder, et décrite comme telle.

## À ne pas faire

- Régler la défense, l'usure ou l'aspiration pour rendre une course plus animée.
- Embellir une course : ni bruit, ni secousse, ni dépassement ajoutés à l'affichage.
- Recalculer dans le navigateur ce que le moteur sait déjà.
- Commencer la 3D avant d'avoir choisi une identité.
- Ajouter la stratégie avant l'usure et les arrêts.
