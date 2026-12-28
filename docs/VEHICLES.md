# Véhicules

Un véhicule est un fichier YAML ou JSON. Tous les champs sont obligatoires, sauf `description`,
`chassis`, `setup`, `body` et `reserved`. Un champ inconnu est refusé.

## Paramètres communs aux deux modèles

| Champ | Unité | Limites | Rôle |
| --- | --- | --- | --- |
| `id` | | `a-z 0-9 _ -` | Identifiant |
| `name`, `description` | | texte | Affichage |
| `mass_kg` | kg | > 0 | Masse en ordre de marche, pilote compris |
| `wheel_radius_m` | m | 0 à 2 | Rayon de roulement des roues motrices |
| `aerodynamics.drag_coefficient` | | 0 à 3 | Traînée, rapportée à la surface frontale |
| `aerodynamics.frontal_area_m2` | m² | 0 à 10 | Surface frontale |
| `aerodynamics.downforce_coefficient` | | 0 à 10 | Appui, positif vers le sol |
| `tires.friction_coefficient` | | 0 à 3 | Adhérence de référence, latérale |
| `tires.longitudinal_friction_ratio` | | 0 à 2 | Adhérence longitudinale / latérale |
| `tires.rolling_resistance_coefficient` | | 0 à 0,2 | Résistance au roulement |
| `engine.max_power_kw` | kW | > 0 | Puissance maximale au vilebrequin |
| `engine.power_curve` | tr/min, fraction | croissant, maximum de 1 | Courbe de pleine charge |
| `transmission.efficiency` | | 0 à 1 | Rendement jusqu'aux roues |
| `transmission.gear_ratios` | | décroissants | Rapports de boîte, un par vitesse |
| `transmission.final_drive_ratio` | | > 0 | Rapport final |
| `transmission.driven_load_fraction` | | 0 à 1 | Charge portée par les roues motrices, 1 en intégrale |
| `brakes.max_force_n` | N | > 0 | Force maximale du système de freinage |

La courbe de puissance est normalisée : `max_power_kw` reste la seule valeur à changer pour modifier la
puissance. Le couple s'en déduit, `C = P / ω`. Le premier régime est le plus bas utilisable, le dernier
est le rupteur.

`driven_load_fraction` ne sert qu'au modèle 1.0. C'est une moyenne en accélération, qui inclut donc une
part de transfert de charge que ce modèle ne calcule pas.

## Châssis (modèle 2.0)

La présence de la section `chassis` sélectionne le [modèle 2.0](MODEL.md#modèle-20--deux-essieux). Tous ses
champs sont alors obligatoires.

| Champ | Unité | Limites | Rôle |
| --- | --- | --- | --- |
| `chassis.wheelbase_m` | m | 0 à 10 | Empattement |
| `chassis.center_of_gravity_height_m` | m | 0 à la moitié de l'empattement | Hauteur du centre de gravité. 0 supprime le transfert |
| `chassis.front_weight_fraction` | | 0,05 à 0,95 | Part avant du poids à l'arrêt |
| `chassis.front_downforce_fraction` | | 0,05 à 0,95 | Part avant de l'appui, moment de la traînée inclus |
| `chassis.front_drive_fraction` | | 0 à 1 | 0 : propulsion, 1 : traction, entre les deux : intégrale |
| `chassis.front_brake_fraction` | | 0,05 à 0,95 | Part avant du freinage |
| `chassis.tire_load_sensitivity` | | 0 à 0,5 | Exposant `k`. 0 donne une adhérence constante |
| `chassis.tire_reference_load_n` | N | > 0 | Charge d'une roue pour laquelle `friction_coefficient` est donné |

## Réglages

La section `setup` donne les plages explorées par `chrono setup`. Un tour simulé ne l'utilise jamais.

| Champ | Rôle |
| --- | --- |
| `setup.downforce_coefficient` | Plage `[min, max]` du coefficient d'appui |
| `setup.induced_drag_factor` | `K` dans `Cx = Cx₀ + K (Cz² − Cz₀²)` |
| `setup.final_drive_ratio` | Plage du rapport final |
| `setup.front_brake_fraction` | Plage de la répartition de freinage |

`vehicle.with_setup(final_drive_ratio=3.8)` applique un réglage, contrôle les plages et ajuste la traînée.

## Dimensions

La section `body` donne la place prise sur la piste. Les [courses](RACING.md) l'exigent. Elle ne change aucun tour ni
aucun identifiant de simulation.

| Champ | Unité | Limites | `club_sport` | `touring_race` | `prototype` |
| --- | --- | --- | ---: | ---: | ---: |
| `body.length_m` | m | plus que l'empattement, 10 au plus | 3,90 | 4,65 | 4,80 |
| `body.width_m` | m | au plus la longueur | 1,72 | 1,95 | 1,95 |

## Paramètres réservés

La section `reserved` accepte `wheelbase_m`, `center_of_gravity_height_m`, `front_weight_fraction`,
`front_downforce_fraction`, `front_brake_fraction`, `tire_load_sensitivity`, `rotating_mass_factor` et
`gear_shift_time_s`. Ces valeurs sont vérifiées, conservées et exportées, mais **n'ont aucun effet**. Celles
que le modèle 2.0 utilise sont lues dans `chassis` seulement : un fichier écrit pour la version 1.0 garde
ainsi son sens.

## Véhicules fournis

Ils sont fictifs. Les valeurs suivent des ordres de grandeur courants par catégorie et ne reproduisent
aucun modèle réel.

| | `club_sport` | `touring_race` | `prototype` |
| --- | ---: | ---: | ---: |
| Catégorie | Petite sportive légère | Course polyvalente | Prototype à fort appui |
| Masse (kg) | 980 | 1280 | 950 |
| Puissance (kW) | 120 | 380 | 520 |
| Cx × S (m²) | 0,67 | 0,98 | 0,96 |
| Cz × S (m²) | 0,09 | 2,46 | 4,20 |
| Adhérence `μy` | 1,05 | 1,42 | 1,55 |
| Rapports | 6 | 6 | 7 |
| Vitesse de pointe calculée (km/h) | 225 | 293 | 328 |
| Empattement (m) | 2,35 | 2,65 | 3,00 |
| Hauteur du centre de gravité (m) | 0,45 | 0,42 | 0,32 |
| Poids à l'avant | 48 % | 46 % | 46 % |
| Freinage à l'avant | 67 % | 67 % | 60 % |
| Sensibilité `k` | 0,10 | 0,12 | 0,12 |

Les trois sont des propulsions. La charge de référence des pneus est la charge moyenne d'une roue à
l'arrêt. L'adhérence annoncée est donc celle du modèle 1.0 à basse vitesse, et l'appui en fait perdre une
partie.

## Faire varier un paramètre

```python
lighter = load_vehicle("prototype").with_overrides(
    {"mass_kg": 900, "tires.friction_coefficient": 1.6}
)
```

```bash
chrono simulate prototype technical --set mass_kg=900 --set tires.friction_coefficient=1.6
```

Un exemple complet au format JSON se trouve dans [examples/vehicles](../examples/vehicles/hill_climb.json).
