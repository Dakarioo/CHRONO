# Aspiration

Derrière une autre voiture, l'air oppose moins de résistance. CHRONO réduit la traînée de la voiture qui suit
**dans l'équation du mouvement**. Il n'y a aucun bonus de vitesse : le gain est une conséquence, qui grandit avec la
vitesse et avec le temps passé derrière.

> **Modèle expérimental, non calé.** Les coefficients sont des ordres de grandeur choisis à la main. Aucune mesure
> d'aspiration réelle n'a été utilisée.

## Loi

```text
traînée = traînée seule × (1 − réduction × long(écart) × côté(décalage) × taille)
```

| Terme | Vaut 1 | Vaut 0 |
| --- | --- | --- |
| `long` | jusqu'à `core_m` entre les pare-chocs | à partir de `length_m` |
| `côté` | voitures dans le même axe | centres séparés de `width_share` largeurs de voiture |
| `taille` | voiture de devant au moins aussi grande | rapport des surfaces frontales, sinon |

Entre les deux, chaque terme suit `1 − x² (3 − 2x)`, dont la pente est nulle aux deux bouts. La traînée ne saute donc
jamais, ni quand une voiture entre dans le sillage, ni quand elle en sort pour attaquer. À hauteur de l'autre voiture,
l'effet disparaît sur un mètre.

| Réglage (`settings.slipstream`) | Défaut | Domaine |
| --- | ---: | --- |
| `enabled` | `true` | |
| `reduction` | 0,3 | 0 à 0,6 |
| `core_m` | 5 m | 0 à 100 |
| `length_m` | 60 m | jusqu'à 500 |
| `width_share` | 1 | 0 à 3 |

Seul le sillage le plus fort compte. Ceux d'une file de voitures ne s'additionnent pas.

## Effet mesuré

Départ arrêté sur une ligne droite de 3 km, traînée réduite sur toute la distance. C'est l'effet le plus grand possible :
en course, la place derrière l'autre voiture change sans cesse.

| Place derrière la voiture | Traînée retirée | `touring_race`, à 1 200 m | à 2 500 m | Temps gagné sur 2 500 m |
| --- | ---: | ---: | ---: | ---: |
| 5 m | 30,0 % | +18,6 km/h | +27,5 km/h | 1,86 s |
| 20 m | 24,5 % | +15,1 km/h | +22,0 km/h | 1,52 s |
| 30 m | 17,0 % | +10,4 km/h | +14,7 km/h | 1,05 s |
| 45 m | 5,5 % | +3,2 km/h | +4,5 km/h | 0,34 s |
| 60 m | 0 % | 0 | 0 | 0 |
| 5 m, décalage d'une demi-largeur | 15,0 % | +9,1 km/h | +12,8 km/h | 0,92 s |

| `touring_race` modifiée | Gain de vitesse à 5 m, après 2 500 m |
| --- | ---: |
| Puissance × 0,7 | +26,1 km/h |
| Puissance × 1,3 | +2,1 km/h : elle bute sur son régime maximal, à 318,6 km/h |
| Traînée × 0,7 | 0 : elle atteint ce régime sans aide |
| Traînée × 1,3 | +30,8 km/h |

**En course, l'effet se perd dans le hasard.** Neuf courses de 8 voitures donnent 125 dépassements avec le réglage par
défaut, 138 sans aspiration et 136 avec un effet de 45 %. Aucune tendance ne s'en dégage. Tableaux complets :
[RESULTS.md](../reports/benchmarks/phase_04/RESULTS.md#aspiration-en-course).

## Vérification

À puissance constante, sans adhérence ni roulement limitants, la vitesse a une solution exacte. Avec `k` la traînée
divisée par le carré de la vitesse :

```text
v³ = P/k − (P/k − v₀³) exp(−3 k (x − x₀) / m)
```

Le scénario `slipstream` lance une voiture sur 7 km de ligne droite avec 100 %, 85 % puis 70 % de sa traînée. L'écart
relatif à cette solution reste sous 0,01 %, pour des pointes de 305,7, 322,7 et 344,1 km/h. La formule attendue ne
passe pas par le code du moteur.

Les tests contrôlent aussi la continuité de la loi, son sens de variation avec l'écart et le décalage, et l'absence de
tout effet au-delà de `length_m` : `tests/physics/test_race_physics.py`.

## Limites

- La **perte d'appui** derrière une autre voiture n'est pas modélisée. Suivre de près en virage est donc plus facile
  que dans la réalité.
- Pas d'effet sur la voiture de devant, ni de vent.
- Un pilote qui suit règle son écart en temps. Une fois à sa distance, il lève le pied et l'aspiration ne lui sert
  plus qu'à dépenser moins. Elle change la vitesse quand il se rapproche ou quand il attaque.
- Un pilote ne prévoit pas l'aspiration quand il évalue un dépassement.
