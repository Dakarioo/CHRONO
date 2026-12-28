# Diagnostics

Un diagnostic relie un écart de temps à ce que la voiture a fait : où, combien, sur combien de tours, et avec
quelle certitude. Tout vient de mesures et de règles à seuils. Aucun modèle de langage n'intervient.

```bash
chrono diagnose outputs/session                      # face au tour du moteur
chrono diagnose outputs/session --reference best     # face au meilleur tour du pilote
chrono diagnose outputs/lap_a --against outputs/lap_b
chrono diagnose outputs/session --causes --setup -o outputs/diagnosis
```

```python
from chrono import diagnose_performance, diagnose_session, explain_session

diagnosis = diagnose_session(session, reference="engine", counterfactual=explain_session(session))
for finding in diagnosis.findings:
    print(finding.statement, finding.loss_per_lap_s, finding.interval, finding.confirmation)
```

## Deux questions, deux méthodes

| Question | Méthode | Propriété |
| --- | --- | --- |
| Où le temps est-il perdu ? | Écart par [phase](SECTORS.md#répartir-lécart-par-phase) | Les parts s'additionnent toujours |
| Que coûte chaque imperfection du pilote ? | Mêmes tours rejoués sans elle | Les effets **ne s'additionnent pas** |

Les deux réponses ne se comparent pas terme à terme. Un freinage trop tardif se paie surtout à la sortie du
virage : la première méthode le verra dans la phase `exit`, la seconde dans l'effet « point de freinage ».

## Règles

Chaque tour est comparé à la référence virage par virage, puis les règles sont appliquées **à chaque tour
séparément**. Une erreur faite un tour sur cinq n'est donc pas cachée par une moyenne.

Une seule cause marque souvent tout un virage : une voiture qui entre trop vite s'écarte, passe plus lentement à
la corde et réaccélère plus tard. Les règles suivent cette chaîne et donnent **un seul** diagnostic, le premier
maillon visible. Les autres écarts l'accompagnent comme observations.

**Vitesse minimale plus faible que la référence.** Le premier cas vérifié l'emporte et prend tout le virage :

| Diagnostic | Signe |
| --- | --- |
| `carried_speed` | Virage pris sans freiner, et 70 % du déficit déjà présent à l'entrée |
| `late_braking` | Freinage plus tardif, ou entrée plus rapide |
| `unused_grip` | Moins d'adhérence utilisée dans la zone de corde |
| `long_braking` | Freinage plus long |
| `unfavourable_line` | Ligne suivie plus serrée |
| `missed_apex` | Position différente à la corde |
| `low_minimum_speed` | Aucun des signes précédents |

**Vitesse minimale comparable.** Chaque partie du virage est examinée à part :

| Partie | Diagnostics possibles |
| --- | --- |
| Avant la corde | `early_braking`, `long_braking`, `slow_entry` |
| À la corde | `unfavourable_line`, `missed_apex` |
| Après la corde | `power_limited`, `late_acceleration`, `poor_exit`, `traction_limited`, `slow_acceleration` |

`power_limited` n'est jamais proposé quand les deux tours viennent de la même voiture : sa puissance ne peut pas
les séparer. Deux diagnostics d'un même virage ne partagent aucune phase, leurs pertes ne sont donc jamais
comptées deux fois.

### Seuils

| Seuil | Défaut | Bruit de la mesure |
| --- | ---: | ---: |
| `time_loss_s` | 0,02 s par virage | 0,002 s |
| `braking_shift_m` | 3 m | 0,5 m |
| `braking_duration_s` | 0,2 s | 0,012 s |
| `speed_mps` | 0,5 m/s | 0,05 m/s |
| `grip_usage` | 0,01 | < 0,001 |
| `curvature` | 3 % | < 0,1 % |
| `apex_offset_m` | 0,3 m | < 0,001 m |
| `acceleration_shift_m` | 5 m | 1 m |
| `limited_share` | 50 % de la réaccélération | |
| `frequency` | 20 % des tours | |
| `minimum_laps` | 5 tours | |

Le bruit est l'écart maximal entre le pilote parfait et le moteur, qui font le même tour
([mesure](SECTORS.md#précision-des-mesures)). Les seuils sont 5 à 20 fois plus grands. Trois autres seuils
concernent la dispersion : 1,5 m pour le point de freinage, 0,01 pour l'adhérence, 0,15 m pour la position à la
corde. Tous se changent avec un fichier YAML et l'option `--thresholds`. Les seuils utilisés sont dans l'export.

## Contenu d'un diagnostic

| Champ | Sens |
| --- | --- |
| `loss_s` | Perte moyenne dans les tours où il apparaît |
| `loss_per_lap_s`, `interval` | Perte moyenne sur **tous** les tours, avec son [intervalle](STATISTICS.md#intervalle-de-la-moyenne) |
| `laps`, `frequency` | Tours concernés et leur part |
| `observations` | Mesures qui l'appuient : référence, valeur observée, écart, dispersion |
| `evidence` | Lien entre l'écart et la perte |
| `reliability` | Ce que le nombre de tours permet d'affirmer |
| `confirmation` | Résultat de la simulation sans l'imperfection correspondante |
| `experiment` | Ce qu'il faut essayer et mesurer, jamais un gain promis |
| `method`, `hypotheses`, `limits` | Conditions de validité |

**Nature de la preuve.** `direct` : la perte est l'écart de vitesse mesuré sur place. `association` : l'écart et
la perte sont au même endroit, l'un est une cause plausible de l'autre. `hypothesis` : piste à essayer.

**Fiabilité.** `repeated` : l'intervalle de la perte moyenne exclut zéro. `single_lap` : vrai pour ce tour,
inconnu pour les autres. `insufficient` : trop peu de tours, ou perte peut-être due au hasard. `computed` :
calculé sans tirage aléatoire.

Le nombre de tours conseillé pour vérifier une correction vient d'un calcul de puissance : il permet de voir un
effet égal à la perte 8 fois sur 10, avec un risque de 5 % d'en voir un qui n'existe pas.

**Priorité.** Les diagnostics fiables d'abord, puis ceux sur lesquels le pilote peut agir, puis la borne basse
de la perte. Les diagnostics de même nature dans plusieurs virages sont regroupés en une habitude (`patterns`).
L'irrégularité du pilote est signalée à part (`irregularities`) : elle est mesurée, mais la télémétrie seule ne
dit pas ce qu'elle coûte.

### Bilan

```text
écart moyen = pertes rattachées + pertes occasionnelles + reste inexpliqué
```

Le reste inexpliqué est affiché tel quel. Les virages où le pilote est plus rapide que la référence sont donnés
aussi. Exemple réel, `touring_race` sur `technical` avec le pilote `cautious`, 12 tours et graine 42 : écart de
2,073 s, dont 2,043 s rattachés, 0,026 s occasionnels et 0,004 s inexpliqués. Pour `attacker`, 0,158 s sur
0,556 s restent inexpliqués, soit 28 % : des pertes sous les seuils ou sans signe net.

## Tours de course

Derrière une voiture lente, un pilote ralentit exprès. La télémétrie seule montre une vitesse trop faible, et les règles
y verraient une adhérence mal exploitée. La simulation de la course, elle, sait pourquoi. Dans chaque virage où une autre
voiture a joué un rôle, **toute la perte** est retirée au pilote :

| Diagnostic | Ce que la course a relevé | Preuve |
| --- | --- | --- |
| `traffic` | Accélération limitée par la voiture de devant, ou freinage de sécurité | `direct` |
| `manoeuvre` | Voiture hors de sa ligne pour dépasser ou se rabattre | `direct` |
| `nearby_car` | Voiture proche ou aspiration, sans gêne relevée : cause incertaine | `hypothesis` |

Le total des pertes ne change pas, seule leur cause change. Une vraie erreur de freinage dans un virage libre reste une
erreur. Ces virages ne comptent pas non plus dans l'irrégularité du pilote.

Exemple : un prototype bloqué un tour entier derrière une voiture plus lente. Sans ce qu'en dit la course, sept virages
ou plus de ce tour sont diagnostiqués `unused_grip`. Avec, ils sont tous `traffic`.

Le premier tour, lancé depuis la grille, n'est pas diagnostiqué.

## Analyse contrefactuelle

`explain_session` rejoue la session en neutralisant une imperfection. La voiture, la ligne, les conditions et
**les tirages aléatoires** sont les mêmes : chaque tour est comparé à lui-même.

| Imperfection | Paramètres du pilote neutralisés |
| --- | --- |
| `aimed_grip` | `grip_usage` = 1 |
| `variability` | `grip_variation` = 0 |
| `braking_point` | `braking_bias_s` = 0, `braking_precision_s` = 0 |
| `reaction` | `reaction_time_s` = 0 |
| `commands` | `command_time_s` = 0 |
| `lateral` | `lateral_precision_m` = 0 |
| `mistakes` | `mistake_probability` = 0 |

| Résultat | Définition |
| --- | --- |
| `gain` | Temps récupéré en neutralisant cette imperfection, les autres étant gardées |
| `alone` | Temps perdu par un pilote qui n'aurait que cette imperfection |
| `total` | Temps récupéré en les neutralisant toutes |
| `residual_s` | `total` moins la somme des `gain` |

**Le résidu n'est attribué à personne.** Les imperfections interagissent. Exemple de `cautious`, `touring_race` sur
`technical`, 12 tours :

| Imperfection | `gain` : il ne l'a plus | `alone` : il n'a qu'elle |
| --- | ---: | ---: |
| Adhérence visée | 1,522 s | 2,108 s |
| Point de freinage | −0,002 s | 0,442 s |
| Progressivité des commandes | −0,061 s | 0,319 s |
| Toutes | 2,070 s | |

Ce pilote vise 92 % de l'adhérence. Cette marge absorbe ses autres défauts : les corriger seuls ne lui rapporte rien.
S'il attaquait davantage, ils se mettraient à coûter. Le résidu, 0,654 s, mesure cette dépendance. Avec
`interactions=True`, l'effet de chaque paire est calculé aussi, au prix de 21 sessions de plus au maximum.

![Effet de chaque imperfection](../reports/figures/phase_03/causes.png)

Un gain peut être **négatif** : retirer une imperfection fait alors perdre un peu de temps, comme ici pour les
commandes. Ce résultat est donné tel quel.

Précautions de lecture :

- Un tour ne compte que s'il est valide avec et sans l'imperfection. Un tour sauvé d'une sortie de piste est
  compté à part, sans lui inventer de temps.
- Neutraliser une imperfection peut changer le nombre de freinages, donc le sens des tirages suivants. Un
  avertissement le signale : l'effet mesuré comprend alors celui du hasard.
- L'effet porte sur ce pilote virtuel. Rien ne le garantit pour une personne réelle.

Un diagnostic est **confirmé** quand le temps récupéré autour de son virage est positif, avec un intervalle qui
exclut zéro. Une session exportée est d'abord rejouée avec `restore_session`, qui vérifie par l'identifiant que
toutes les entrées sont les mêmes, et refuse sinon.

## Réglages

`diagnose_setup` déplace chaque réglage d'un dixième de sa plage et recalcule le tour du moteur. Un réglage n'est
signalé que si le gain dépasse le seuil, avec le maillage normal puis avec un maillage deux fois plus fin. Si une
session est donnée, son pilote essaie le nouveau réglage sur les mêmes tirages. La trajectoire ne change pas :
la meilleure ligne d'un autre réglage peut être différente. Aucun gain n'est donné sans avoir été calculé.

## Essais sur des pilotes à une seule imperfection

Chaque pilote part du pilote parfait et ne reçoit qu'un défaut (10 tours, trois combinaisons).

| Défaut introduit | Diagnostic principal | Lecture |
| --- | --- | --- |
| Aucun | Aucun diagnostic | Pas de faux positif |
| Freinage avancé | `early_braking`, 0,633 s des 0,636 s perdues sur `technical` | Correct |
| Freinage retardé | `late_braking` | Correct |
| Adhérence visée à 94 % | `unused_grip`, 1,131 s sur 1,522 s | Correct, le reste sous d'autres noms |
| Commandes lentes | `long_braking` | Correct |
| Imprécision latérale | Trajectoire irrégulière, perte non localisée | **Partiel** : le défaut est vu, son coût non |
| Temps de réaction | Rien | **Non détecté** : l'écart est de 0,017 s au plus, sous les seuils |
| Moteur moins puissant | `power_limited` | Correct, et non imputé au pilote |

## Exports

`diagnosis.json` suit [diagnosis.schema.json](schemas/diagnosis.schema.json), `findings.csv` donne une ligne par
diagnostic. Avec `--causes`, `counterfactual.json` suit
[counterfactual.schema.json](schemas/counterfactual.schema.json) et `counterfactual_zones.csv` donne le gain par
zone. Avec `--setup`, les réglages sont dans `setup_findings.json`.

## Limites

- Les seuils sont des choix. Un écart juste au-dessus ou juste au-dessous change le diagnostic.
- `association` n'est pas une preuve de causalité. Seule la simulation contrefactuelle l'approche, et
  seulement dans le modèle.
- Les règles ont été écrites et essayées avec des pilotes virtuels. **Elles n'ont pas été validées sur un pilote
  réel dont on connaîtrait les défauts.**
- Les enchaînements serrés partagent mal les pertes entre un virage et le suivant.
- Dans un virage influencé par une autre voiture, une erreur du pilote peut être cachée par le trafic.
- Le temps d'un pilote réel dépend de choses absentes du modèle : relief, pneus. Voir
  [VALIDATION.md](VALIDATION.md#comparaison-à-des-mesures-réelles).

## Vérifications

`tests/unit/test_rules.py` : signature de chaque diagnostic, phases sans recouvrement, mesures absentes.
`tests/integration/test_diagnostics.py` : pilote parfait, défaut unique retrouvé, trop peu de tours, seuils,
télémétrie incomplète, autre voiture, export. `tests/integration/test_analysis.py` : défaut unique qui explique
tout l'écart, effets non additifs, session rejouée à l'identique. `tests/integration/test_race_engineer.py` : pilote
gêné, pilote libre, cause incertaine.
