# Validation

Trois questions distinctes, avec des réponses de force inégale.

| Question | Moyen | État |
| --- | --- | --- |
| Le moteur résout-il bien ses équations ? | Solutions exactes, contraintes recalculées, convergence, relecture | Vérifié |
| Le modèle réagit-il dans le bon sens ? | Variation d'un paramètre à la fois | Vérifié |
| Les gains annoncés sont-ils réels dans le modèle ? | Maillage plus fin, relecture, autres départs | Vérifié |
| Les temps correspondent-ils à la réalité ? | Comparaison à des mesures | **Non fait** |

## Ce qui est vérifié

**Solutions exactes** (`chrono validate`). Douze problèmes dont la solution se démontre à la main : cercle
avec adhérence seule, avec appui, avec traînée et ellipse combinées, puis avec sensibilité à la charge ;
départ arrêté et freinage, avec et sans transfert de charge ; accélération à puissance constante ; vitesse
de pointe ; longueur de l'ovale ; spline sur un cercle. Les valeurs attendues n'appellent pas le moteur.

**Modèle 1.0 conservé.** Sans la section `chassis`, ou avec `--physics 1.0.0`, le moteur redonne les temps
de la phase 01. Le modèle 2.0 redonne ceux du modèle 1.0 quand ses deux effets sont neutralisés.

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

**Trajectoires.** Le gradient exact est comparé à des différences finies. Chaque ligne est contrôlée tous
les 0,25 m : bords, rayon, fermeture, croisements. Le gain est recalculé sur un maillage plus fin, et le
tour relu dans le temps par un calcul indépendant du profil de vitesse.

**Pilotes.** Le pilote parfait retrouve le temps du moteur à 0,010 s près, par le même mécanisme que les
autres. Sur 5 400 tours des trois pilotes imparfaits, aucun tour valide ne bat le moteur sur la même ligne.
L'adhérence n'est jamais dépassée, même pendant une faute.

## Précision numérique

Au pas par défaut de 0,5 m, l'écart avec un maillage de 0,125 m est d'au plus 0,038 % sur les neuf
combinaisons. Au même pas, l'ellipse d'adhérence est dépassée d'au plus 2,3 % à certains nœuds des
virages les plus serrés. Cet excès diminue avec le pas. Les tableaux complets sont dans
[reports/benchmarks/RESULTS.md](../reports/benchmarks/RESULTS.md).

![Convergence](../reports/figures/convergence.png)

Les résultats de l'étude des trajectoires, des réglages et des pilotes sont dans
[phase_02/RESULTS.md](../reports/benchmarks/phase_02/RESULTS.md).

## Ce qui reste approximatif

- Les paramètres des véhicules sont plausibles, pas mesurés.
- Les hypothèses du modèle ont des effets connus en signe mais pas en grandeur : voir
  [MODEL.md](MODEL.md#hypothèses-et-conséquences).
- La relecture partage le modèle de forces du moteur. Elle contrôle le calcul, pas la physique.
- La vitesse limite en virage est calculée à l'équilibre, en roue libre. Elle est prudente d'au plus 1,5 %.
- Une trajectoire est un minimum local. Son temps dépend aussi de l'espacement des paramètres.
- Les valeurs des pilotes créent des contrastes. Elles ne décrivent personne.
- Les circuits définis par des points bruités donnent des résultats dégradés : voir
  [TRACKS.md](TRACKS.md#format-points).

## Comparaison à des mesures réelles

**Aucune comparaison n'a été faite.** Les sources publiques examinées en décembre 2026 :

| Source | Contenu | Conclusion |
| --- | --- | --- |
| [Revs Vehicle Dynamics Database](https://purl.stanford.edu/tt103jr6546), Stanford | Corvette Grand Sport 1963 à Laguna Seca, deux pilotes, huit séances : vitesse, accélérations, commandes, régime, position | Utilisable : licence ODC-By 1.0. Téléchargement non abouti |
| [RACECAR](https://github.com/linklab-uva/RACECAR_DATA) | Monoplaces autonomes | Licence CC BY-NC 4.0, usage non commercial |
| [racetrack-database](https://github.com/TUMFTM/racetrack-database), TUM | Tracés et largeurs de circuits réels | Pas de télémétrie |
| Chronométrage de la Formule 1 | Vitesse, commandes | Droits réservés par l'organisateur |
| ACGym | Tours d'Assetto Corsa | Données d'un simulateur, pas de mesures |

La base de Stanford fournit la masse, l'empattement, la répartition, les rapports et les rayons de roue. Il
y manque la puissance, l'adhérence et l'aérodynamique, à estimer à partir des mesures. Un accord obtenu
sur les données qui ont servi à l'estimation ne prouve rien. Le protocole prévu les sépare :

1. **Contrôle des données.** Fréquence d'échantillonnage, unités, cohérence entre la vitesse et la position.
2. **Tracé.** Ligne de chaque tour depuis le GPS, avec le lissage de [TRACKS.md](TRACKS.md#format-points).
3. **Calage** sur les séances d'un seul pilote : traînée et roulement sur les phases sans accélérateur,
   puissance sur les lignes droites, adhérence sur le nuage des accélérations.
4. **Paramètres figés**, puis prédiction des séances de l'autre pilote, sur sa propre ligne.
5. **Mesures** : temps au tour, écart quadratique de la vitesse le long du tour, vitesse minimale de chaque
   virage, points de freinage.
6. **Lecture.** Le moteur décrit un pilote parfait : il doit être un peu plus rapide que les tours réels.
   Un tour réel plus rapide que le moteur réfute le modèle ou son calage.

## Refaire les vérifications

```bash
uv sync --all-extras
uv run pytest -n auto --cov
uv run chrono validate
uv run python scripts/build_report_assets.py
uv run python scripts/driving_study.py && uv run python scripts/driving_study_report.py
```
