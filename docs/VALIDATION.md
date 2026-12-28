# Validation

Trois questions distinctes, avec des réponses de force inégale.

| Question | Moyen | État |
| --- | --- | --- |
| Le moteur résout-il bien ses équations ? | Solutions exactes, contraintes recalculées, convergence, relecture | Vérifié |
| Le modèle réagit-il dans le bon sens ? | Variation d'un paramètre à la fois | Vérifié |
| Les temps correspondent-ils à la réalité ? | Comparaison à des mesures | **Non fait** |

## Ce qui est vérifié

**Solutions exactes** (`chrono validate`). Neuf problèmes dont la solution se démontre à la main : cercle
avec adhérence seule, avec appui, puis avec traînée et ellipse combinées ; départ arrêté à adhérence
constante ; accélération à puissance constante ; vitesse de pointe ; freinage avec traînée et appui ;
longueur de l'ovale ; spline sur un cercle. Les valeurs attendues n'appellent pas le moteur.

**Ordre de convergence.** Les erreurs d'accélération et de freinage sont divisées par deux quand le pas
l'est : le schéma est bien d'ordre 1.

**Contraintes sur les neuf tours.** Les tests recalculent les forces depuis les paramètres bruts, sans
les modules physiques, puis vérifient l'adhérence latérale, l'ellipse, la puissance, les freins, le bilan
d'énergie, la cohérence du temps et de la distance, et le raccord du tour.

**Optimalité discrète.** Aucun nœud ne peut aller plus vite sans violer une contrainte.

**Invariances.** Le temps ne change ni avec le nœud de départ du calcul, ni sur le circuit miroir.

**Sensibilité.** Plus de puissance, plus d'adhérence, moins de masse ou moins de traînée ne ralentissent
jamais une voiture, sur les neuf combinaisons.

**Freinages parasites.** Au plus une zone de freinage par virage.

## Précision numérique

Au pas par défaut de 0,5 m, l'écart avec un maillage de 0,125 m est d'au plus 0,033 % sur les neuf
combinaisons. Au même pas, l'ellipse d'adhérence est dépassée d'au plus 2,2 % à certains nœuds des
virages les plus serrés. Cet excès diminue avec le pas. Les tableaux complets sont dans
[reports/benchmarks/RESULTS.md](../reports/benchmarks/RESULTS.md).

![Convergence](../reports/figures/convergence.png)

## Ce qui reste approximatif

- Les paramètres des véhicules sont plausibles, pas mesurés.
- Les hypothèses du modèle ont des effets connus en signe mais pas en grandeur : voir
  [MODEL.md](MODEL.md#hypothèses-et-conséquences).
- La relecture partage le modèle de forces du moteur. Elle contrôle le calcul, pas la physique.
- Les circuits définis par des points bruités donnent des résultats dégradés : voir
  [TRACKS.md](TRACKS.md#format-points).

## Refaire les vérifications

```bash
uv sync --all-extras
uv run pytest -n auto --cov
uv run chrono validate
uv run python scripts/build_report_assets.py
```
