# CHRONO Replay : revoir une course

CHRONO Replay est une page Web qui montre une course déjà calculée : circuit vu de dessus, voitures, classement,
télémétrie, événements, résultat. **Elle ne simule rien.** Ce qui s'affiche vient des fichiers écrits par le moteur, et
la page l'indique quand une position est interpolée entre deux relevés.

![Course complète à 5 min 00 s, voiture 13 sélectionnée et sa télémétrie](../reports/figures/phase_05/replay.png)

| Pour | Lire |
| --- | --- |
| Utiliser le lecteur | Ce document |
| Connaître le format des paquets | [REPLAY_FORMAT.md](REPLAY_FORMAT.md) |
| Modifier, tester ou publier le lecteur | [REPLAY_DEVELOPMENT.md](REPLAY_DEVELOPMENT.md) |

## Lancer le lecteur

En ligne : <https://dakarioo.github.io/CHRONO/>. Une course ouverte depuis l'ordinateur n'y est pas envoyée.

Chez soi, il faut [Node.js](https://nodejs.org/) 22.12 ou plus récent. Python n'est pas nécessaire pour regarder une
course.

```bash
cd replay
npm install
npm run dev
```

Ouvrir ensuite l'adresse affichée, `http://localhost:5173/`. Deux courses sont fournies.

| Course | Voitures | Tours | Durée | Taille | Contenu |
| --- | ---: | ---: | ---: | ---: | --- |
| Course courte (`sprint`) | 8 | 5 | 5 min 34 s | 0,42 Mo | Départ, neuf dépassements réussis, dont six sur des attardés |
| Course complète (`full_race`) | 20 | 10 | 11 min 30 s | 1,62 Mo | 141 dépassements, dont 106 sur des attardés, 12 tentatives sans succès, 4 sorties de piste |

Aucune ne contient d'abandon ni de contact : le moteur n'en a pas produit dans ces deux courses. Pour voir des
abandons, simuler [incidents.yaml](../examples/races/incidents.yaml).

## Ouvrir une autre course

```bash
uv run chrono race run sprint --seed 7 -o outputs/ma_course
uv run chrono replay prepare outputs/ma_course -o outputs/ma_course.zip
uv run chrono replay check outputs/ma_course.zip --race outputs/ma_course   # facultatif
```

Sur la page d'accueil, choisir l'archive ou le dossier du paquet, ou le déposer dans le cadre. La page lit tous les
fichiers, contrôle leur taille, leur empreinte SHA-256 et leur contenu, puis affiche un résumé avant de charger la
course. **Les fichiers ne quittent pas l'ordinateur** : la page n'a pas de serveur.

`prepare` accepte tout dossier écrit par `chrono race run`, sauf avec `--positions none`. Il refuse un dossier dont une
position s'écarte de plus d'un centimètre du circuit.

| Message | Cause |
| --- | --- |
| « Ce dossier est un export du moteur, pas encore un paquet de relecture » | Il manque l'étape `chrono replay prepare` |
| « contenu modifié ou abîmé (SHA-256 différent) » | Un fichier a changé depuis la préparation |
| « ce fichier manque dans le paquet » | Copie incomplète |
| « Ce paquet est en version 2.0.0 » | Paquet écrit par une version plus récente de CHRONO |

## L'écran

- **Classement**, à gauche : position, places gagnées depuis la grille, numéro, pilote, véhicule, tours, écart au leader ou
  à la voiture précédente, statut. Un clic sélectionne la voiture. Le dernier changement de place est expliqué dessous.
- **Carte**, au centre : piste, ligne de départ, secteurs, virages numérotés, voitures à leur taille et avec leur cap. La
  molette ou deux doigts zooment, un glissement déplace la vue, « Suivre la voiture » la garde au centre. « Calques »
  affiche ou cache les virages, les secteurs, la grille et l'axe.
- **Voiture** : relevé de l'instant, télémétrie, événements importants, tours terminés. On peut lui comparer une seconde
  voiture. Un clic sur une courbe ou sur un événement y place la course.
- **Événements** : le journal du moteur, filtré par voiture et par type. Un clic place la course à cet instant.
- **Dépassements** : toutes les tentatives, échecs compris. Un clic revoit la manœuvre, de 4 s avant le début à 3 s après
  la fin, avec ralenti et boucle.
- **Moments** : jusqu'à quatre classements enregistrés, côte à côte.
- **Résultats** : classement officiel, événements principaux, et ce qu'il faut en penser.

Le numéro identifie la voiture. La couleur ne donne que son modèle.

![Relecture d'un dépassement : les deux voitures suivies, l'issue pas encore annoncée](../reports/figures/phase_05/overtake.png)

## Clavier

| Touche | Effet |
| --- | --- |
| Espace | Lecture ou pause |
| ← → | Reculer ou avancer de 5 s |
| Maj + ← → | Relevé précédent ou suivant (0,1 s) |
| Début, Fin | Début ou fin de la course |
| + − | Vitesse, de 0,25× à 8× |
| Échap | Désélectionner la voiture |

Une liste ou un champ de texte garde ses propres touches.

## Lien vers un instant

`?course=sprint&t=66` ouvre la course courte à 66 s. `course` accepte l'identifiant d'une course fournie. `&mesures`
ajoute la fréquence d'affichage et la durée de dessin. Exemple :
<https://dakarioo.github.io/CHRONO/?course=full_race&t=300>.

## Ce que valent les images

| Affichage | Origine |
| --- | --- |
| Voiture à un relevé (toutes les 0,1 s) | Position enregistrée, telle quelle |
| Voiture entre deux relevés | **Interpolée** le long de l'axe, avec les deux vitesses enregistrées |
| Vitesse, accélération, tour, situation | Dernier relevé, jamais interpolés |
| Position, écarts | Dernier classement enregistré (toutes les secondes) |
| Événements, tentatives, résultat | Journal et classement final du moteur |

L'interpolation a été comparée à des courses enregistrées tous les centièmes de seconde : l'erreur la plus grande est
de [1,1 cm](REPLAY_DEVELOPMENT.md#interpolation). C'est une aide visuelle, pas une simulation. Rien n'est affiché avant
le premier relevé d'une voiture ni après le dernier.

### Deux particularités du moteur

- **Une voiture arrivée disparaît.** Le moteur la retire à son dernier passage sur la ligne. Elle reste dans le
  classement.
- **Classement provisoire en fin de course.** Une voiture qui finit avec un tour de moins peut afficher un temps au lieu
  de « +1 tour » une fois arrivée : le moteur enregistre alors 0 tour de retard. Le lecteur montre la valeur enregistrée
  et renvoie aux résultats, qui sont justes. Voir
  [CLASSIFICATION.md](CLASSIFICATION.md#écarts).

## Limites

- Les limites du moteur s'appliquent toutes : voir [RACING.md](RACING.md#limites). Une course simulée ne prédit aucune
  course réelle.
- Vue de dessus seulement. Apparence provisoire, sans identité graphique.
- Pas de régime, de rapport, d'accélérateur ni de frein : l'export d'une course ne les contient pas.
- Le détail entre deux relevés est perdu. Un événement est daté au pas de calcul (0,01 s), une position à 0,1 s.
- Sur un petit écran, tout reste accessible en faisant défiler la page, mais un écran large est plus confortable.
- Ouvrir `index.html` d'un double-clic ne fonctionne pas : les navigateurs interdisent alors de lire les données. Passer
  par `npm run dev` ou `npm run preview`.
- Safari n'a été essayé qu'à travers WebKit, sous Windows.
