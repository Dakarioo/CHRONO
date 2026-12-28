# Recommandations pour la phase 04 : vers un premier prototype de course

Rien de ce document n'est implémenté. L'ordre suit les dépendances : chaque étape se vérifie seule.

## Point de départ

La phase 03 fournit une horloge commune, un état par voiture à chaque pas, une position commune le long de l'axe et
des tours enchaînés. Vingt voitures sur deux tours demandent environ 3 s de calcul pour 170 s simulées. Une course de
50 tours de `technical` demanderait donc de l'ordre d'une minute, avant toute interaction.

Quatre propriétés manquent encore :

- les voitures se traversent : elles n'ont ni longueur ni largeur ;
- chaque pilote suit une ligne et un plan fixés d'avance ;
- il n'y a ni départ, ni arrivée, ni classement de course ;
- le modèle n'est pas validé : il est 6,9 % trop rapide sur la seule voiture réelle comparée, et ses pilotes sont
  près de quatre fois trop réguliers ([VALIDATION.md](../docs/VALIDATION.md#comparaison-à-des-mesures-réelles)).

## Indispensable ou plus tard

| Fonction | Premier prototype | Plus tard |
| --- | --- | --- |
| Grille de départ | Positions, départ arrêté | Procédure complète, tour de formation, faux départs |
| Plusieurs pilotes | Oui, dans la même boucle | Équipes, consignes |
| Classement | Tours, puis position, puis arrivée | Pénalités, points, retardataires classés |
| Encombrement des voitures | Oui : ne pas se traverser | Contacts avec leurs effets sur la conduite |
| Suivre une voiture | Oui : lever le pied derrière | Anticiper sur plusieurs virages |
| Dépassement | Ligne droite et freinage, une ligne de côté | Extérieur, manœuvres croisées, feintes |
| Aspiration | Traînée réduite derrière une voiture | Perte d'appui en virage, sillage latéral |
| Défense | Non | Un changement de ligne, selon le règlement |
| Pneumatiques | Non | Usure, puis température |
| Carburant | Non | Masse qui diminue |
| Arrêts au stand | Non | Voie des stands, durée variable |
| Stratégie | Non | Après l'usure et les arrêts |
| Événements | Abandon, déjà présent | Drapeaux, voiture de sécurité, météo |
| Données pour l'animation | Oui : `positions.csv` et événements de course | Transmission en continu |

## Étape 1. Rendre la dispersion plausible

Une course entre pilotes trop réguliers se fige dans l'ordre de départ, ou exagère l'effet du premier dépassement.

- Ajouter une variation lente du rythme d'un tour à l'autre, en plus des tirages par virage.
- Garder les valeurs actuelles par défaut, et créer des profils séparés.

Critère : écart type des tours entre 0,7 et 1,2 %, l'intervalle mesuré sur deux pilotes réels. Ces valeurs
comprennent le trafic : ce sont des ordres de grandeur, pas une cible exacte.

## Étape 2. Grille et départ

| Travail | Critère de réussite |
| --- | --- |
| Emplacements décalés des deux côtés de l'axe, avant la ligne | Aucun recouvrement entre deux voitures |
| Départ arrêté : première phase limitée par la motricité | Retrouve la solution exacte de départ arrêté de `chrono validate` |
| Temps de réaction au départ, tiré par la graine | Même graine, même départ |

Aujourd'hui, une voiture part lancée, au dernier virage. Le départ arrêté demande un profil de vitesse non
périodique pour le premier tour : c'est le principal travail de cette étape.

## Étape 3. Boucle avec interactions

La boucle actuelle avance les voitures l'une après l'autre. Avec des interactions, il faut trois temps séparés :

1. lire l'état de toutes les voitures ;
2. décider, pour chacune, à partir de ces états figés ;
3. avancer toutes les voitures.

Critères :

- sans voisin à moins de 100 m, une voiture fait **bit pour bit** le tour qu'elle ferait seule ;
- changer l'ordre des inscriptions ne change pas la course ;
- même graine, même course.

**Coût.** Chercher les voisins de 20 voitures reste négligeable après un tri par position. Le coût viendra des
décisions : les prendre toutes les 0,1 s plutôt qu'à chaque pas de 0,01 s.

## Étape 4. Occuper de la place et suivre

- Donner une longueur et une largeur aux voitures. Deux rectangles ne se recouvrent jamais.
- Derrière une voiture plus lente, réduire la vitesse visée pour garder un écart en temps, propre au pilote.

Critère : 20 voitures sans dépassement roulent 10 tours sans aucun recouvrement, et l'écart au leader d'une file est
stable.

## Étape 5. Aspiration

Réduction de la traînée selon la distance et le décalage latéral avec la voiture de devant, réglable et nulle au-delà
d'une distance donnée. Aucune valeur n'est mesurée dans le projet : la documenter comme une hypothèse, et publier la
sensibilité du gain en vitesse de pointe.

Critère : comparaison à une solution exacte de vitesse de pointe avec traînée réduite.

## Étape 6. Dépassement

1. Une deuxième ligne, décalée vers l'intérieur, calculée avec les outils de `chrono.trajectories`.
2. Une règle simple : tenter si l'écart de vitesse prévu au freinage suffit pour arriver à hauteur.
3. Un résultat **simulé**, jamais tiré au sort : les deux voitures roulent sur leur ligne, et la place revient à celle
   qui atteint la corde la première.

Critères : une voiture nettement plus rapide passe ; deux voitures identiques ne se dépassent pas sans erreur ; le
nombre de dépassements dépend du circuit sans réglage propre à chacun.

## Étape 7. Classement et fin de course

- Ordre par progression, puis par passage de la ligne à l'arrivée. `progress_order` en donne la base.
- Écarts en secondes au même endroit, avec `gap_s`.
- Fin de course quand le premier a fini : les autres terminent leur tour.

Critère : à chaque passage de la ligne, l'ordre par progression et l'ordre par temps sont identiques.

## Ce qui vient après le prototype

**Pneumatiques.** Commencer par une adhérence qui baisse avec la distance ou l'énergie dissipée, facile à vérifier.
La température demande des paramètres que le projet n'a pas.

**Carburant, arrêts, stratégie.** Dans cet ordre. Une stratégie n'a de sens que si l'usure et le temps d'un arrêt ont
un effet simulé. La comparer d'abord à une solution calculée à la main : un seul arrêt, usure linéaire.

**Défense.** Un seul changement de ligne, après que le dépassement fonctionne. Ses règles varient selon les
championnats : en faire des paramètres.

**Événements.** Drapeaux, voiture de sécurité, pluie. Chacun change l'adhérence ou la vitesse visée de toutes les
voitures : l'horloge commune le permet déjà.

**Ingénieur virtuel en course.** Il compare aujourd'hui des tours libres. Un tour passé derrière une voiture n'est pas
une erreur du pilote : il faudra marquer les tours gênés avant tout diagnostic.

## Préparer la visualisation animée

L'export suffit déjà à une animation : horloge, position, vitesse et tour de chaque voiture, toutes les 0,1 s. Il
manque le cap, les événements de course et le classement au cours du temps. Les ajouter au format `chrono-multicar`,
avec une nouvelle version mineure. L'affichage reste dans un autre projet ou une phase suivante : le moteur ne doit
pas en dépendre.

Vingt voitures pendant 50 tours font environ 650 000 lignes à 10 Hz. Prévoir un format binaire facultatif, ou un
fichier par voiture, avant de publier de longues courses.

## À traiter en parallèle

| Sujet | Raison |
| --- | --- |
| Pentes, bosses et dévers | L'hypothèse de piste plate est réfutée par les mesures dans trois virages |
| Freinage et accélération en virage | Deux tiers du temps perdu par le pilote réel y sont. Séparer la part du pilote de celle du pneu |
| Une deuxième voiture réelle | Une seule comparaison ne dit rien d'une voiture moderne avec appui |
| Prototype sur circuit bruité | 0,58 % d'écart, objectif de 0,3 % non atteint |

## À ne pas faire

- Tirer au sort le résultat d'un dépassement.
- Régler l'aspiration ou les pilotes pour obtenir un nombre de dépassements attendu.
- Ajouter l'usure, le carburant et les arrêts avant que 20 voitures roulent ensemble sans se traverser.
- Présenter une course simulée comme une prévision.
