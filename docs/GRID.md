# Grille et départ arrêté

La grille place les voitures derrière la ligne, à l'arrêt. Au signal, chaque pilote réagit puis accélère avec les
limites de sa voiture. Aucun règlement sportif réel n'est reproduit.

```bash
chrono race grid full_race          # tableau des emplacements
chrono race grid full_race --json   # avec les coordonnées
```

## Géométrie

| Réglage (`settings.grid`) | Défaut | Rôle |
| --- | ---: | --- |
| `columns` | 2 | Une file ou deux colonnes décalées |
| `spacing_m` | 8 m | Distance le long de l'axe entre deux positions successives |
| `first_slot_m` | 1 m | Distance entre la ligne et l'avant de la première voiture |
| `lateral_m` | automatique | Distance des colonnes à l'axe |
| `pole_side` | `left` | Côté de la première position |

Une voiture est un rectangle : sa longueur et sa largeur viennent de la section `body` de son fichier
([VEHICLES.md](VEHICLES.md#dimensions)). Sans cette section, elle ne peut pas courir.

Par défaut, les colonnes sont les lignes de dépassement de la course ([OVERTAKING.md](OVERTAKING.md#lignes)). Une
voiture quitte donc la grille sans changer de ligne.

L'ordre est celui des inscriptions, ou celui du champ `grid` de chaque voiture. Une voiture non partante
(`starts: false`) laisse sa place à la suivante.

## Grilles refusées

Une grille impossible est une erreur, jamais une grille corrigée en silence :

- la piste est trop étroite pour deux colonnes ;
- une voiture dépasserait du bord ;
- deux voitures seraient à moins de 0,5 m l'une de l'autre ;
- la grille couvre plus de la moitié du circuit ;
- deux voitures demandent la même position.

Les distances sont calculées entre les vrais rectangles, orientés selon la piste. Une grille dans un virage est
donc contrôlée elle aussi.

## Réaction

Le temps de réaction est tiré une fois par voiture :

```text
réaction = max(0,1 s ; start_reaction_s + start_variation_s × z)        z normale, bornée à ± 2,5
```

`start_reaction_s` et `start_variation_s` appartiennent au pilote ([DRIVERS.md](DRIVERS.md#conduite-en-course)). Le
tirage ne dépend que de la graine de la course et du numéro de la voiture. Changer l'ordre des inscriptions ou
ajouter une voiture ne le change pas. Il n'y a pas de faux départ : personne ne bouge avant le signal.

## Accélération

La voiture part de zéro. Elle ne suit pas le profil de vitesse d'un tour lancé, qui suppose une ligne franchie à
pleine vitesse. Elle accélère à la limite de la motricité, puis du moteur, avec les équations de tout le reste de
la course. L'embrayage et le patinage n'existent pas : à très basse vitesse, la force est celle du premier rapport,
limitée par l'adhérence.

Chacun garde sa colonne sur 60 % de la distance jusqu'à son premier freinage (`hold_share`). Il revient ensuite sur
l'axe quand il a la place, comme après un dépassement. Un premier virage se passe donc en file, ce qui étire le
peloton : c'est une simplification, voir les [limites](RACING.md#limites).

Le premier tour est chronométré depuis le signal, ligne franchie ou non. Il compte la réaction, le départ et la
distance entre l'emplacement et la ligne.

## Vérifications

- Le temps pour atteindre la fin d'une ligne droite est comparé à la solution exacte d'un départ arrêté, celle de
  `chrono validate` : l'écart vient du temps de réponse des pédales et reste sous 2 %
  (scénario `standing_start`).
- L'accélération ne dépasse jamais les limites de la voiture, contrôlées à chaque instant enregistré.
- Grilles de 2, 4, 10 et 20 voitures, sur chaque circuit fourni et sur des circuits tirés au hasard :
  `tests/unit/test_race_grid.py` et `tests/physics/test_race_physics.py`.
