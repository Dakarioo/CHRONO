# Dépassements

Un dépassement n'est **jamais tiré au sort**, et son succès n'est jamais décidé d'avance. Le pilote prévoit, se décale,
et la course continue avec les mêmes équations. La position change si sa voiture se retrouve réellement devant.

## Lignes

Toutes les voitures mesurent leur distance le long de l'axe du circuit. Une course connaît quatre sortes de lignes :

| Ligne | Usage |
| --- | --- |
| Ligne du pilote | L'axe, avec ses écarts personnels. Personne à côté |
| Axe exact | Quand une autre voiture est décalée à moins de 100 m |
| Une ligne parallèle de chaque côté | Dépasser une voiture restée sur l'axe |
| Colonnes de la grille | Départ |

Les lignes de côté laissent 0,8 m entre deux voitures si la piste le permet, 0,3 m au moins, et 0,25 m jusqu'au bord. Une
piste trop étroite n'a pas de ligne de côté, donc pas de dépassement.

## Étapes

1. **Opportunité.** Le pilote est retenu, ou plus rapide que la voiture qu'il suit. Le prochain freinage est assez loin.
2. **Prévision.** Il simule les deux voitures jusqu'à la corde du prochain virage, la sienne à l'intérieur. Il compare
   l'avance prévue à ce qu'il exige (`overtaking_lead_m`). Un pilote prudent demande plusieurs mètres. Un pilote offensif
   accepte d'être encore légèrement derrière.
3. **Demande.** La ligne doit être libre pour toutes les voitures alentour. Deux voitures ne visent jamais la même
   cible en même temps.
4. **Décalage.** La voiture rejoint sa ligne en 2,2 s environ, entre 30 et 150 m.
5. **Attaque.** Chacun conduit jusqu'aux limites de sa voiture sur sa propre ligne, dont la longueur et la courbure
   diffèrent.
6. **Issue.** Elle vient des positions, voir ci-dessous.
7. **Retour.** Il revient sur l'axe quand l'écart avec les autres le permet. La voiture juste derrière le laisse entrer.

Une attaque est `straight` si l'avance est prévue avant le freinage, `braking` si elle se fait au freinage. Elle a
toujours lieu à l'intérieur du virage suivant.

## Issues

| Issue | Raison | Sens |
| --- | --- | --- |
| `success` | `clear_ahead` | La voiture entière est devant, marge comprise |
| `abandoned` | `still_behind` | Toujours derrière à la sortie du virage |
| | `not_clear` | À hauteur, mais pas dégagée au virage suivant |
| | `losing_ground` | Plus lente que la voiture attaquée |
| | `too_long` | Plus de 30 s |
| `cancelled` | `no_room` | Une troisième voiture ferme la ligne |
| `unfinished` | `target_left` | La voiture attaquée a fini ou abandonné |
| | `race_over` | L'attaquant a fini ou abandonné |

Après un échec, le pilote se replace derrière la voiture attaquée. S'il est déjà nettement devant, il garde sa place.

## Ce qui est enregistré

Chaque tentative figure dans `attempts` de `race_result.json` : identifiant, les deux voitures, début, fin, lieux,
vitesses au début et à la fin, écart initial, avance prévue, côté, virage, issue et raison. Elle donne deux événements,
`overtake_attempt` puis `overtake` ou `overtake_failed`.

Une **position** ne change qu'une fois la voiture entière devant l'autre. Chaque événement `position_change` porte sa
cause :

| Cause | Sens |
| --- | --- |
| `overtake` | Tentative sur cette voiture, avec son identifiant |
| `same_attempt` | Seconde voiture passée pendant la même tentative |
| `start` | Départ, avant que les deux voitures soient revenues sur l'axe |
| `error` | L'autre voiture est sortie de sa ligne |
| `return` | L'une des deux attendait à côté de l'axe pour se rabattre |
| `retirement` | Abandon |
| `other` | Aucune des causes connues |

Une voiture qui dépasse un attardé ne gagne aucune place : la tentative porte `lapping: true`.

## Limites

- **Pas de défense.** La voiture attaquée garde sa ligne et son rythme. Doubler est donc plus facile qu'en réalité.
- Pas de tentative à l'extérieur, de feinte ni de croisement en sortie.
- La course se court autour de l'axe du circuit, pas sur une trajectoire optimisée.
- Deux voitures identiques se dépassent très rarement : l'écart entre deux pilotes proches est trop faible pour gagner
  une longueur avant un virage. Rien n'est ajouté pour rendre la course plus animée.
- La prévision ignore l'aspiration et la troisième voiture.
- Les abandons sont rares : 12 tentatives sur 3 383 dans
  [18 longues courses](../reports/benchmarks/phase_04/RESULTS.md#recherche-de-contacts), contre 2 805 réussites, 522 annulations et 44 interruptions. La
  voiture attaquée ne réagit pas, donc la prévision est presque toujours juste. Un tel taux de réussite n'est pas réaliste.
- Pas de drapeau bleu. Un attardé ne s'écarte pas.
- Une manœuvre annoncée est visible aussitôt par tous.

## Vérifications

`tests/integration/test_race.py` : une voiture plus rapide passe et ne gagne sa place qu'après ; des voitures identiques
ne se dépassent pas ; aucune tentative sur une piste trop étroite ; un pilote exigeant attend plus longtemps ; deux
tentatives sur la même voiture ne se recouvrent jamais ; chaque succès est retrouvé dans les positions enregistrées ; un
pilote à la prévision faussée, toujours sûr de lui, attaque et échoue ; le nom du circuit ne change rien.
