# Recommandations pour la phase 03 : télémétrie comparative et diagnostic

Rien de ce document n'est implémenté. L'ordre suit les dépendances : chaque étape se vérifie seule.

## Point de départ

La phase 02 sait dire **combien** de temps sépare deux tours, et à quel endroit. Elle ne dit pas
**pourquoi**. Trois propriétés déjà en place rendent ce diagnostic possible :

- `compare_laps` aligne deux tours sur la même position du circuit, mètre par mètre ;
- le tour `n` d'un pilote utilise toujours les mêmes tirages, donc une seule cause peut changer à la fois ;
- `events.csv` date et situe chaque freinage tardif, glissade et sortie.

## Étape 1. Secteurs et virages

Les secteurs actuels ont tous la même longueur, faute de mieux. Les virages sont trouvés par une fonction
privée du module des pilotes, à partir des minima de vitesse : une courbe prise à fond n'y apparaît pas.

| Travail | Critère de réussite |
| --- | --- |
| Ajouter `sectors_m` et `corners` (nom, début, corde, fin) au format des circuits, en option | Un ancien fichier donne les mêmes résultats |
| Détecter les virages par la courbure, dans une fonction publique | Retrouve les 2, 9 et 8 virages des circuits fournis |
| Temps par secteur et par virage dans les exports | Leur somme vaut le temps au tour à 10⁻⁹ s près |

## Étape 2. Comparer plus de deux tours

- Accepter une liste de tours avec une référence commune : moteur, meilleur tour ou médiane.
- Calculer un meilleur tour théorique, somme des meilleurs secteurs. Le présenter comme une borne : deux
  secteurs rapides ne s'enchaînent pas toujours.
- Accompagner chaque moyenne de son nombre de tours et d'un intervalle de confiance. Les sessions
  comptent entre 50 et 100 tours valides, et les distributions ne sont pas symétriques.

Critère : comparer un tour à lui-même donne zéro partout ; échanger deux tours change seulement le signe.

## Étape 3. Expliquer l'écart entre deux pilotes

**Par phase.** Découper chaque virage en freinage, entrée, corde et sortie, puis y répartir l'écart. La
somme des parts doit redonner l'écart total.

**Par cause.** Refaire la session en neutralisant une imperfection à la fois (adhérence visée,
régularité, point de freinage, réaction, commandes, précision latérale, fautes), avec les mêmes tirages.
La différence mesure sa contribution. Les effets se combinent : publier aussi le reste non expliqué, sans
le répartir.

Critère : avec un pilote créé pour n'avoir qu'un seul défaut, l'outil désigne ce défaut et lui attribue
tout l'écart.

## Étape 4. Outils de diagnostic

| Constat | Donnée disponible |
| --- | --- |
| Freinage trop tôt ou trop tard | Positions de freinage comparées à celles du moteur |
| Adhérence inutilisée en virage | `grip_usage` dans les zones de vitesse limite |
| Accélération limitée par la puissance ou par la motricité | `state`, `gear` |
| Essieu qui limite la voiture | `front_axle_usage`, `rear_axle_usage` |
| Réglage inadapté à une ligne | Sensibilités de `chrono setup` |

Chaque constat doit citer le lieu, le temps perdu et la donnée qui le justifie. Sous un seuil de temps
fixé d'avance, ne rien dire vaut mieux qu'une fausse explication.

## Étape 5. Préparer plusieurs voitures

`drive_lap` simule une voiture sur un tour complet. Plusieurs voitures demandent d'avancer toutes
ensemble, sans changer la physique :

1. extraire l'état d'une voiture et une fonction `step(dt)` de la boucle actuelle ;
2. enchaîner les tours, qui sont aujourd'hui indépendants ;
3. exprimer la position latérale par rapport à l'axe du circuit, et non à la ligne de chacun ;
4. partager une horloge et calculer les écarts sur la ligne.

Critère : sans interaction, deux voitures ensemble donnent exactement les temps de deux simulations
séparées.

**Coût estimé.** Un tour supplémentaire de `fast` prend environ 0,08 s (10 tours en 2,2 s, 50 en 5,2 s).
Vingt voitures pendant 50 tours demanderaient donc 75 à 100 s sur un cœur, avant toute interaction.
Aspiration, dépassements et contacts viendraient dans une phase suivante.

## À traiter en parallèle

**Comparaison à des mesures réelles.** C'est la limite principale du projet. La base de Stanford a la bonne
licence et les bonnes grandeurs ; le protocole est écrit dans
[VALIDATION.md](../docs/VALIDATION.md#comparaison-à-des-mesures-réelles). Il reste à obtenir les fichiers,
puis à lire leur documentation avant tout calage. Un diagnostic fondé sur un modèle non validé explique le
modèle, pas la réalité.

**Lacet et braquage.** Le gain d'une trajectoire dépend de l'espacement choisi entre ses paramètres. La
vitesse de braquage mesurée reste proche de celle de l'axe sur `technical`, mais double pour le prototype
sur `oval`, et sur `fast` avec 900 évaluations. Une limite en lacet remplacerait cette hypothèse par une grandeur physique.

**Plages de réglage.** L'appui retenu est en butée dans 17 recherches sur 18. Sa polaire et sa plage sont des
hypothèses : les affiner avant d'interpréter un réglage optimal.

## À ne pas faire

- Ajouter des canaux qui ne répondent à aucune question. La télémétrie en compte déjà 25 par tour.
- Régler les pilotes pour obtenir un classement ou des écarts attendus.
- Commencer l'interface : les exports CSV et JSON versionnés suffisent pour la préparer plus tard.
