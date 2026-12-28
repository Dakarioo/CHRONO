# Rapport de la phase 01 : moteur scientifique

28 décembre 2026. CHRONO 0.1.0, modèle physique 1.0.0.

## 1. Résumé exécutif

Le moteur calcule un tour lancé pour un véhicule seul sur un circuit fermé, sans interface. Il donne un
profil de vitesse admissible, le temps au tour et une télémétrie exportable en CSV et JSON. Trois
véhicules et trois circuits fictifs sont fournis.

- Neuf problèmes à solution exacte sont retrouvés dans les tolérances annoncées.
- Au pas par défaut, l'erreur de maillage sur le temps au tour est d'au plus 0,033 %.
- Un tour se calcule en 0,04 à 0,14 s.
- 378 tests passent, en local et dans la CI sous Linux et Windows.

**Le calcul est vérifié, le réalisme ne l'est pas** : aucun résultat n'a été comparé à des mesures
réelles.

## 2. Objectifs initiaux

| Objectif | État |
| --- | --- |
| Charger un véhicule et un circuit | Fait |
| Calculer distances et courbures | Fait |
| Estimer les vitesses admissibles, puis un profil respectant les limites | Fait |
| Déterminer le temps au tour et simuler l'évolution du véhicule | Fait |
| Produire et exporter une télémétrie | Fait, CSV et JSON |
| Résultats déterministes | Fait, `telemetry.csv` identique à l'octet près |

## 3. Architecture implémentée

Le paquet Python `chrono` sépare paramètres, géométrie, physique, calcul, résultats et validation. La
description complète est dans [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

Un écart avec la structure indicative : les configurations sont dans `chrono/configs/` et non à la
racine. Une installation par `pip` les contient donc, ce qui a été vérifié depuis la roue.

## 4. Modules développés

| Module | Contenu |
| --- | --- |
| `core` | Exceptions, contrôles, lecture stricte du YAML et du JSON |
| `vehicles` | Modèle de véhicule, variantes par `with_overrides` |
| `tracks` | Tracés par segments (droites, arcs, clothoïdes) ou par points (spline périodique) |
| `physics` | Environnement, enveloppe de puissance à la roue, forces, limites |
| `simulation` | Solveur périodique, tour complet, relecture temporelle |
| `telemetry` | 19 canaux, résultat structuré, exports versionnés |
| `validation` | Solutions exactes, benchmark, convergence, figures |
| `cli` | `vehicles`, `tracks`, `simulate`, `validate`, `benchmark` |

## 5. Fonctionnalités opérationnelles

Simulation par l'API Python ou la ligne de commande, fichiers personnels de véhicules et de circuits,
modification d'un paramètre avec `--set`, conditions ambiantes, exports, relecture de contrôle,
avertissements, benchmark et étude de convergence.

## 6. Équations et hypothèses

Point matériel sur l'axe d'une piste plate, avec puissance par rapport, traînée, appui, résistance au
roulement, freins et ellipse d'adhérence. Le solveur travaille sur `v²` avec un passage avant et un
passage arrière implicites, répétés jusqu'à la fermeture du tour. Équations, justification du schéma et
effet attendu de chaque hypothèse : [docs/MODEL.md](../docs/MODEL.md).

## 7. Véhicules créés

| Identifiant | Rôle | Masse | Puissance | Appui Cz × S |
| --- | --- | ---: | ---: | ---: |
| `club_sport` | A, petite sportive légère | 980 kg | 120 kW | 0,09 m² |
| `touring_race` | B, voiture de course polyvalente | 1280 kg | 380 kW | 2,46 m² |
| `prototype` | C, prototype à fort appui | 950 kg | 520 kW | 4,20 m² |

Valeurs plausibles, sans modèle réel : [docs/VEHICLES.md](../docs/VEHICLES.md).

## 8. Circuits créés

| Identifiant | Longueur | Virages | Rayon minimal |
| --- | ---: | ---: | ---: |
| `oval` | 1671,2 m | 2 | 110 m |
| `technical` | 1987,9 m | 9 | 17 m |
| `fast` | 4822,6 m | 8 | 90 m |

Fermeture à mieux que 10⁻⁶ m, courbure continue, nœuds réguliers, aucun croisement : tout est testé.

![Circuits](figures/tracks.png)

## 9. Résultats des simulations

| Temps au tour | Ovale | Technique | Rapide |
| --- | ---: | ---: | ---: |
| Club Sport | 0:42.747 | 1:18.496 | 1:46.598 |
| Touring Race | 0:32.818 | 1:02.413 | 1:20.386 |
| Prototype | 0:26.152 | 0:55.771 | 1:04.098 |

Le classement est le même partout, mais l'écart varie beaucoup : la Club Sport met 1,41 fois le temps du
prototype sur le circuit technique et 1,66 fois sur le circuit rapide.

Pour comprendre cet écart, un seul paramètre du prototype a été changé à la fois :

| Modification du prototype | Ovale | Technique | Rapide |
| --- | ---: | ---: | ---: |
| Sans appui aérodynamique | +24,9 % | +8,0 % | +24,0 % |
| Masse de 1280 kg | +9,2 % | +3,4 % | +8,4 % |
| Puissance de 380 kW | +3,4 % | +2,5 % | +6,6 % |
| Adhérence de 1,42 | +5,5 % | +4,3 % | +3,4 % |
| Quatre roues motrices | −0,3 % | −2,8 % | −0,2 % |

- **L'appui domine** dès que les virages sont rapides, car il croît avec le carré de la vitesse. Sur le
  circuit technique, à 60 km/h dans l'épingle, il compte peu.
- **La motricité** n'a d'effet que sur le circuit technique, où le prototype passe 25 % du temps limité
  par ses roues motrices.
- **L'adhérence** compte moins sur le circuit rapide, où il passe 80 % du temps limité par sa puissance.

Ce résultat est à lire avec prudence. Le modèle suppose une adhérence indépendante de la charge, ce qui
avantage précisément les voitures à fort appui. Le prototype atteint 4,3 g en virage et 4,4 g au
freinage : ces valeurs sont probablement trop élevées, et son avance surestimée. Les paramètres n'ont
pas été ajustés pour corriger cette impression.

![Profils sur le circuit technique](figures/profile_technical.png)

## 10. Résultats des benchmarks

Les tableaux générés, avec vitesses et durées de calcul, sont dans
[benchmarks/RESULTS.md](benchmarks/RESULTS.md), et les données dans `benchmarks/*.csv`.

![Temps au tour](figures/lap_times.png)

## 11. Résultats des tests

| Contrôle | Résultat |
| --- | --- |
| Pytest, Python 3.12, Windows | 378 réussis, 97 % de couverture |
| Python 3.11 avec les versions minimales (NumPy 1.26.0, SciPy 1.11.1) | 226 réussis (unitaires, solutions exactes, contraintes) |
| Ruff et mypy en mode strict | Aucune erreur |
| Solutions exactes (`chrono validate`) | 9 sur 9 |
| Installation de la roue hors du dépôt | Même temps et même identifiant de simulation |
| Clone neuf en suivant le README | Conforme |

**Les tests détectent-ils des erreurs ?** Dix bugs réalistes ont été injectés dans des copies du code :
traînée doublée, ellipse ignorée au freinage, tour non refermé, courbure inversée, etc. Neuf étaient
détectés. Le dixième, une accélération latérale fausse dans l'export, ne l'était pas : un test a été
ajouté et les dix le sont désormais.

## 12. Contrôles de convergence

Écart maximal du temps au tour avec un maillage de 0,125 m, sur les neuf combinaisons :

| Pas | 4 m | 2 m | 1 m | **0,5 m** | 0,25 m |
| --- | ---: | ---: | ---: | ---: | ---: |
| Écart | 0,185 % | 0,137 % | 0,072 % | **0,033 %** | 0,010 % |

L'ordre 1 du schéma est vérifié sur deux cas exacts. La relecture temporelle suit le profil à 0,035 % au
pire (0,02 s), sur le prototype et le circuit technique.

![Convergence](figures/convergence.png)

## 13. Performances du moteur

Au pas de 0,5 m : 0,04 à 0,06 s pour l'ovale et le circuit technique, 0,13 à 0,14 s pour le circuit
rapide (9 646 segments). Un pas de 2 m, suffisant pour explorer des réglages, ramène ce dernier à environ
0,06 s.

## 14. Problèmes rencontrés et corrections

1. **Freinage surestimé en entrée de virage.** La relecture temporelle s'écartait de 0,8 % et dépassait
   l'adhérence de 16 %. La limite était évaluée à la courbure la plus faible du segment. Le solveur
   utilise maintenant la courbure moyenne. Réduire le pas aurait masqué le défaut.
2. **Freinages parasites sur le circuit rapide.** Il était d'abord défini par des points. La spline
   ondulait et créait 13 à 17 zones de freinage au lieu de 5 ou 6. Ni le lissage ni le filtrage ne
   donnaient un résultat juste. Le circuit est désormais défini par segments, et la limite du format
   « points » est mesurée et documentée.
3. **Critère d'arrêt de la résolution.** La pondération numérique modifiait le résidu testé. Corrigé
   avant les premiers résultats.
4. **État affiché en virage stabilisé.** « Limité par la motricité » était trompeur : au-delà de 99 % de
   l'adhérence latérale, l'état est maintenant « limité par le virage ».

## 15. Limites scientifiques connues

- Aucune validation sur des mesures réelles.
- Adhérence indépendante de la charge : avantage de l'appui surestimé.
- Ni transfert de charge, ni inertie en rotation, ni durée de changement de rapport.
- Trajectoire sur l'axe de la piste, sans trajectoire de course.
- Au pas par défaut, l'ellipse d'adhérence est dépassée d'au plus 2,2 % à certains nœuds.
- Circuits définis par points : un bruit de 5 cm fausse le temps de 4 à 5 %.

## 16. Dette technique

- Schéma d'ordre 1. Suffisant aujourd'hui, à revoir si l'optimisation exige des gradients précis.
- Solveur en Python pur : l'optimisation de trajectoires demandera des milliers de tours. Une compilation
  sera à étudier, mesures à l'appui.
- `validation` mélange contrôles et figures. À séparer si les analyses se multiplient.
- Pas de licence dans le dépôt : ce choix revient à l'auteur.

## 17. Évolutions recommandées

Voir [PHASE_02_RECOMMENDATIONS.md](PHASE_02_RECOMMENDATIONS.md) et la
[feuille de route](../docs/ROADMAP.md).

## 18. État Git et commits créés

Branche `main`, dépôt initialement vide. Aucune identité Git globale n'existait sur la machine : celle
des autres dépôts de l'auteur a été reprise, en configuration locale à ce dépôt.

| Commit | Message |
| --- | --- |
| `62358c4` | chore: set up the Python project and strict configuration reading |
| `f5491b0` | feat(vehicles): add the parametric vehicle model and three fictional cars |
| `e746da4` | feat(tracks): add closed centerlines from segments or points and three tracks |
| `8503984` | feat(physics): model powertrain, aerodynamics, braking and friction ellipse |
| `32e9555` | feat(simulation): solve periodic speed profiles and export lap telemetry |
| `40b547b` | feat(validation): add exact solutions, mesh study, benchmark and command line |
| `92b7974` | test: cover physics, numerics, exports and command line |
| `8ad52bf` | docs: describe the model, its limits, the formats and the usage |
| `33fa48b` | docs(reports): add generated benchmark tables and figures |
| `4969b45` | ci: check lint, types and tests on Linux and Windows |

Ce rapport est ajouté par le commit suivant.

## 19. Résultat du push GitHub

Push accepté sur `origin/main`, sans forçage. La
[première exécution de la CI](https://github.com/Dakarioo/CHRONO/actions/runs/52295022008) a réussi ses
quatre tâches : lint et types, tests sous Linux (Python 3.11 et 3.13) et sous Windows (Python 3.12).

## 20. Verdict : VALIDÉ

| Critère d'acceptation | État |
| --- | --- |
| Installation du paquet | Oui |
| Trois véhicules et trois circuits utilisables | Oui |
| Simulation complète sans interface | Oui |
| Profil fini et physiquement admissible, temps au tour obtenu | Oui |
| Télémétrie exportable | Oui |
| Tests scientifiques et logiciels | Oui |
| Résultats reproductibles | Oui |
| Limites de validité documentées | Oui |
| Benchmarks réellement exécutés | Oui |
| CI configurée et vérifications locales réussies | Oui |
| Commits propres et push confirmé | Oui |

Ce verdict porte sur le périmètre de la phase : un moteur cohérent, vérifié numériquement et documenté.
Il ne dit rien de la justesse des temps face à une voiture réelle.

### Reproduire les vérifications

```bash
git clone https://github.com/Dakarioo/CHRONO.git && cd CHRONO
uv sync --all-extras
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest --cov
uv run chrono validate
uv run chrono benchmark --convergence
uv run python scripts/build_report_assets.py
uv run python scripts/point_noise_study.py
uv run chrono simulate prototype fast --set aerodynamics.downforce_coefficient=0
```
