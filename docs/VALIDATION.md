# Validation

Plusieurs questions distinctes, avec des réponses de force inégale.

| Question | Moyen | État |
| --- | --- | --- |
| Le moteur résout-il bien ses équations ? | Solutions exactes, contraintes recalculées, convergence, relecture | Vérifié |
| Le modèle réagit-il dans le bon sens ? | Variation d'un paramètre à la fois | Vérifié |
| Les gains annoncés sont-ils réels dans le modèle ? | Maillage plus fin, relecture, autres départs | Vérifié |
| Les virages, les écarts et les diagnostics sont-ils bien mesurés ? | Cas construits dont la réponse est connue | Vérifié |
| Une course respecte-t-elle ses propres règles ? | Scénarios, contrôleur séparé, journal rejoué | Vérifié |
| Une course ressemble-t-elle à une vraie ? | Aucune mesure utilisée | **Non vérifié** |
| Les temps correspondent-ils à la réalité ? | Comparaison à des mesures | **Fait une fois : 1 critère sur 6 respecté** |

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

**Même conduite qu'avant la phase 03.** Le moteur des pilotes a été réécrit pour avancer pas à pas. Les 38
sessions de contrôle, soit 950 tours, sont identiques bit pour bit à celles de la version 0.2.0.

**Analyses.** Les sommes par secteur, par virage et par phase redonnent l'écart total. Le pilote parfait ne
reçoit aucun diagnostic. Un pilote avec un seul défaut reçoit le bon, sauf deux cas décrits dans
[DIAGNOSTICS.md](DIAGNOSTICS.md#essais-sur-des-pilotes-à-une-seule-imperfection). Les intervalles à 95 %
contiennent la vraie moyenne 94 à 96 fois sur 100 : voir [STATISTICS.md](STATISTICS.md#intervalle-de-la-moyenne).

**Plusieurs voitures.** Rouler ensemble ou séparément donne les mêmes tours, bit pour bit.

**Courses** (`chrono race validate`). Sept scénarios, de 1 à 20 voitures : départ, file, dépassement, course courte,
course complète, aspiration, et anciennes simulations inchangées. Le départ et l'aspiration sont comparés à des solutions
exactes. Un contrôleur indépendant des décisions cherche les contacts à chaque pas : aucun sur les 127 courses de
l'[étude](../reports/benchmarks/phase_04/RESULTS.md). Les changements de place du journal, rejoués depuis la grille,
redonnent le classement.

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
- L'aspiration, les distances de suivi et les décisions des pilotes en course sont des hypothèses choisies à la main.
- Les circuits définis par des points bruités donnent des résultats dégradés : voir
  [TRACKS.md](TRACKS.md#format-points).

## Comparaison à des mesures réelles

**Le modèle n'est pas validé physiquement.** Il a été comparé une fois à une voiture réelle. Il respecte un des
six critères fixés d'avance. Ce résultat est donné tel quel : aucun paramètre n'a été retouché ensuite.

![Vitesse mesurée et vitesse calculée](../reports/figures/phase_03/external_validation.png)

### Données

[2013 Monterey Motorsports Reunion](https://purl.stanford.edu/tt103jr6546), de J. Kegelman et J. C. Gerdes
(Revs Vehicle Dynamics Database, université Stanford), licence ODC-By 1.0. Une Corvette Grand Sport de 1963
roule à Laguna Seca, en huit séances et avec deux pilotes. Les fichiers contiennent la vitesse, les accélérations,
les commandes, le régime et la position par satellite à 1 000 Hz.

Contrôles faits avant toute utilisation : fichiers complets, pas de temps régulier de 0,01 s après réduction,
précision de position de 1 à 3 cm en médiane, aucun saut, et 0,1 % d'écart entre l'intégrale de la vitesse et la
distance des positions. Les accélérations mesurées contiennent la gravité, visible dans les pentes : le calage en
tient compte.

Les fichiers ne sont pas dans le dépôt (6,1 Go, environ 300 Mo une fois réduits à 100 Hz). `scripts/fetch_revs.py` les
télécharge et les vérifie. Ils ne doivent pas servir à identifier des personnes : les pilotes sont appelés 1 et 2.

### Protocole

1. **Calage sur le pilote 1 seulement** : quatre séances, 21 tours. Puissance à la roue, traînée, adhérence et
   freins sont estimés. Masse, empattement et rapports viennent de la documentation de la base. Le reste est supposé.
2. **Critères et paramètres figés**, et enregistrés par un commit avant l'étape suivante.
3. **Prédiction du pilote 2** : quatre séances, 25 tours. Le moteur conduit sur la ligne que ce pilote a vraiment
   suivie.

La méthode de calage a d'abord été essayée sur des tours calculés d'une voiture connue. Elle retrouve la puissance
à 0,5 % près, la traînée à 1 %, l'adhérence latérale à 0,5 %, l'adhérence longitudinale à 3 % et les freins à 0,2 %.

| Paramètre estimé | Valeur | Remarque |
| --- | ---: | --- |
| Puissance à la roue | 200 à 251 kW, de 4 000 à 7 000 tr/min | |
| Traînée `Cx·S` | 0,675 m² | 0,58 à 0,71 selon la séance |
| Adhérence latérale | 1,27 | 1,23 à 1,28 selon la séance |
| Adhérence longitudinale | 1,36 | Peu sûre : 310 échantillons seulement |
| Freins | 9 136 N | |

### Résultats

| Critère fixé d'avance | Limite | Pilote 2 | |
| --- | ---: | ---: | --- |
| Tours où le moteur n'est pas plus lent que le pilote | ≥ 95 % | 100 % | **respecté** |
| Écart moyen du temps au tour | ≤ 5 % | −6,90 % | non respecté |
| Écart quadratique de la vitesse le long du tour, médiane | ≤ 3 m/s | 4,47 m/s | non respecté |
| Biais des vitesses minimales en virage | ≤ 1 m/s | +1,13 m/s | non respecté |
| Écart quadratique de ces vitesses | ≤ 2 m/s | 3,34 m/s | non respecté |
| Erreur médiane des points de freinage | ≤ 15 m | 15,1 m | non respecté |

Temps moyen mesuré : 103,10 s. Temps calculé : 95,96 s. Corrélation des vitesses le long du tour : 0,965. Le pire tour
a 9,4 % d'écart.

**Le calage n'est pas en cause.** Sur les tours du pilote 1 qui ont servi à caler, les écarts sont les mêmes :
−6,75 % et 4,47 m/s. L'écart vient du modèle et de l'hypothèse d'un pilote parfait.

**Point de comparaison.** La vitesse moyenne du pilote 1 prédit celle du pilote 2 avec 1,76 m/s d'écart. Pour
décrire ce pilote, un tour réel vaut donc 2,5 fois mieux que le moteur.

### Où sont les écarts

| Partie du tour | Temps perdu par le pilote 2 face au moteur |
| --- | ---: |
| Entrée des virages | 3,07 s |
| Sortie | 1,74 s |
| Approche | 1,10 s |
| Lignes droites | 0,87 s |
| Corde | 0,36 s |

- **Relief.** Dans trois virages relevés ou en creux, le pilote réel est **plus rapide** que la voiture idéale du
  moteur : 30,0 contre 26,4 m/s, 29,8 contre 27,8 et 27,7 contre 26,4. Une voiture parfaite ne peut pas être plus
  lente. L'hypothèse d'une piste plate est donc **réfutée** dans ces virages. Un calcul séparé, qui ajoute pentes,
  bosses et dévers sans toucher au moteur, y donne 28,8, 29,6 et 28,1 m/s. Sur le tour entier, il ne réduit
  l'écart que de 6,90 à 6,58 %.
- **Vitesse de pointe.** 61,5 m/s calculés contre 54,7 mesurés. Les pilotes lèvent le pied au passage d'une bosse.
- **Freiner ou accélérer en virage.** L'essentiel du reste est à l'entrée et à la sortie des virages. Le moteur y
  utilise toute l'ellipse d'adhérence. La part du pilote et celle du modèle de pneu n'ont pas été séparées.

**Sensibilité.** Chacun des paramètres supposés change le temps de 0,41 % au plus. Il faudrait retirer environ
15 % d'adhérence pour effacer l'écart. Un mauvais choix de ces paramètres ne l'explique donc pas.

### Régularité des pilotes

| Écart type d'un tour à l'autre | Pilotes réels | Pilotes virtuels |
| --- | ---: | ---: |
| Temps au tour | 0,70 à 1,15 % | 0,13 à 0,48 % |
| Point de freinage | 5,3 à 12,2 m | 1,0 à 4,0 m |
| Vitesse minimale | 0,73 à 1,07 m/s | 0,09 à 0,84 m/s |

Les pilotes virtuels sont **trop réguliers** : près de quatre fois moins dispersés pour les temps et les points de
freinage. Seuls les tours à moins de 3 % du meilleur ont été gardés pour les pilotes réels. Leur dispersion comprend
le trafic, que les pilotes virtuels n'ont pas.

**Depuis la phase 04**, quatre pilotes de course ont une dérive lente du rythme. Seuls, sans trafic, leurs temps varient de
0,65 à 1,14 % en moyenne ([DRIVERS.md](DRIVERS.md#dérive-du-rythme)). C'est du même ordre que ces deux pilotes réels. Ce
n'est pas une validation : la forme de la dérive n'a été comparée à rien, et les quatre pilotes historiques n'ont pas
changé.

### Ce que cette comparaison permet de dire

- Le moteur donne une borne : aucun des 46 tours réels n'est plus rapide que lui.
- La forme du profil de vitesse est bonne, son niveau est trop élevé de 3,2 m/s en moyenne.
- Il ne prédit pas un chrono à mieux que 7 % environ, pour cette voiture et ce circuit.
- Une seule voiture, ancienne et sans appui, sur un seul circuit : rien ne permet d'étendre ces chiffres aux
  véhicules fournis avec CHRONO.

Les tableaux complets sont dans [reports/benchmarks/phase_03](../reports/benchmarks/phase_03/RESULTS.md).

### Autres sources examinées

| Source | Contenu | Conclusion |
| --- | --- | --- |
| [2014 Targa Sixty-Six](https://purl.stanford.edu/hd122pw0365), même base | Ferrari 250 LM de 1965, six séances à Palm Beach | **Seconde voiture exploitable.** Licence ODC-By 1.0. Repérée en phase 04, pas encore étudiée |
| [2013 Targa Sixty-Six](https://purl.stanford.edu/yf219gg2055), même base | La même Corvette, trois séances à Palm Beach | Même voiture sur un autre circuit. Pas encore étudiée |
| [RACECAR](https://github.com/linklab-uva/RACECAR_DATA) | Monoplaces autonomes | Licence CC BY-NC 4.0, usage non commercial |
| [racetrack-database](https://github.com/TUMFTM/racetrack-database), TUM | Tracés et largeurs de circuits réels | Pas de télémétrie |
| Chronométrage de la Formule 1 | Vitesse, commandes | Droits réservés par l'organisateur |
| ACGym | Tours d'Assetto Corsa | Données d'un simulateur, pas de mesures |

## Refaire les vérifications

```bash
uv sync --all-extras
uv run pytest -n auto --dist loadgroup --cov
uv run chrono validate
uv run chrono race validate
uv run python scripts/build_report_assets.py
uv run python scripts/driving_study.py && uv run python scripts/driving_study_report.py
uv run python scripts/race_study.py data && uv run python scripts/race_study.py figures
uv run python scripts/reserves_study.py noise     # puis search, gradient
uv run python scripts/race_effects_study.py races # puis full, steps, slipstream, wake, dispersion, intervals
uv run python scripts/benchmark_phase_04.py cars  # puis parts, memory, files, environment
uv run python scripts/phase_04_report.py
```

Comparaison aux mesures, après un téléchargement de 6,1 Go :

```bash
uv run python scripts/fetch_revs.py DOSSIER
uv run python scripts/external_validation.py calibrate DOSSIER
uv run python scripts/external_validation.py evaluate DOSSIER
uv run python scripts/external_validation.py explain DOSSIER
```
