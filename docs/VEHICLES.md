# Véhicules

Un véhicule est un fichier YAML ou JSON. Tous les champs sont obligatoires, sauf `description` et
`reserved`. Un champ inconnu est refusé.

## Paramètres utilisés par le modèle 1.x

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

`driven_load_fraction` est une moyenne en accélération. Elle inclut donc une part de transfert de charge,
que le modèle ne calcule pas.

## Paramètres réservés

La section `reserved` accepte `wheelbase_m`, `center_of_gravity_height_m`, `front_weight_fraction`,
`front_downforce_fraction`, `front_brake_fraction`, `tire_load_sensitivity`, `rotating_mass_factor` et
`gear_shift_time_s`. Ces valeurs sont vérifiées, conservées et exportées, mais **n'ont aucun effet** sur
le modèle 1.x.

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
