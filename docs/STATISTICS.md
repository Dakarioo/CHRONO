# Statistiques des sessions

Une session de dix tours ne se résume pas à son meilleur temps. Ce document décrit ce que CHRONO en tire, les
intervalles de confiance et ce qu'ils supposent.

```bash
chrono analyze outputs/session --reference engine --corners -o outputs/analysis
```

```python
from chrono import analyze_session, compare_sessions

analysis = analyze_session("outputs/session", reference="engine")
analysis.lap_times.mean, analysis.lap_times.mean_interval
compare_sessions("outputs/session_a", "outputs/session_b").total
```

`analyze_session` accepte une session en mémoire ou le dossier de son export, avec le même résultat à la
précision du fichier.

## Tours pris en compte

**Seuls les tours valides entrent dans les statistiques** : terminés et sans sortie de piste. Les autres sont
comptés à part, avec un intervalle de Wilson pour leur proportion. Un pilote qui sort souvent peut donc
afficher une belle moyenne : le rapport donne toujours les deux nombres.

La référence est le tour du moteur (`engine`), le meilleur tour (`best`, par défaut), le tour médian (`median`)
ou un numéro de tour.

## Description d'une série

Moyenne, médiane, variance et écart type sans biais, quantiles à 5, 25, 75 et 95 %, minimum, maximum, et
corrélation entre deux tours consécutifs. Le calcul est fait pour le tour, chaque secteur, chaque virage et
chaque ligne droite. Le coefficient de variation est l'écart type divisé par la moyenne.

## Intervalle de la moyenne

Les temps au tour ne suivent pas une loi normale : les erreurs les étirent vers le haut. Les sessions sont
courtes. CHRONO utilise un **bootstrap studentisé** :

1. Les `n` tours sont tirés au sort avec remise, 4 000 fois.
2. Pour chaque tirage, `t* = (moyenne* − moyenne) / erreur type*`.
3. Avec les quantiles de `t*`, l'intervalle est
   `[moyenne − q₀.₉₇₅ · erreur type ; moyenne − q₀.₀₂₅ · erreur type]`.

Cette méthode a été choisie après une mesure. Pour chaque taille, des sessions de pilotes virtuels ont été
tirées, et l'on a compté combien de fois l'intervalle à 95 % contient la vraie moyenne.

| Tours | Bootstrap par percentiles ou BCa | Bootstrap studentisé |
| ---: | ---: | ---: |
| 5 | 82 à 84 % | 94 à 95 % |
| 10 | 88 à 91 % | 94 à 95 % |
| 20 | 92 à 93 % | 94 à 96 % |
| 50 | 93 à 94 % | 94 à 96 % |

Les deux méthodes les plus courantes sont donc trop optimistes sur une session courte. L'intervalle de Student
fait aussi bien ici (94 à 96 % à 5 tours), mais il est toujours symétrique, ce que les temps ne sont pas.

Il n'y a **pas d'intervalle sous cinq tours valides**. La graine des tirages est fixe : les mêmes tours donnent
toujours le même intervalle.

### Intervalle de la médiane

Il est compris entre deux tours du classement, dont les rangs viennent de la loi binomiale. Il est exact pour
toute loi continue. Il faut au moins six tours pour un niveau de 95 %.

### Dépendance entre les tours

Le bootstrap suppose des tours indépendants. C'est vrai pour `simulate_session`, où chaque tour a son propre
tirage : la corrélation mesurée entre deux tours consécutifs va de −0,02 à −0,07. Pour des tours enchaînés, comme
ceux de la [simulation à plusieurs voitures](MULTICAR_ARCHITECTURE.md), les valeurs sont d'abord moyennées par
paires. L'option `block` fixe la taille des groupes.

## Comparer deux sessions

`compare_sessions` donne l'écart des moyennes et son intervalle, au total et par secteur, virage ou ligne droite.
Les deux sessions sont deux séries **séparées** : aucun tour de l'une n'est apparié à un tour de l'autre. Un
écart est dit fiable si son intervalle exclut zéro.

Deux sessions sur des circuits différents sont refusées.

## Meilleurs secteurs

La somme des meilleurs secteurs est donnée avec ses réserves, car elle est souvent mal lue :

- elle additionne des temps faits dans des tours différents, et **aucun tour ne l'a atteinte** ;
- deux meilleurs secteurs peuvent être incompatibles, si l'un sort à une vitesse que l'autre n'avait pas en
  entrée ;
- c'est un minimum : elle baisse quand le nombre de tours ou de secteurs augmente.

## Exports

`analysis.json` suit [analysis.schema.json](schemas/analysis.schema.json). `parts.csv` contient une ligne par
secteur, virage et ligne droite : meilleur temps et son tour, moyenne et son intervalle, médiane, écart type,
plus lent, écart moyen à la référence.

![Distribution des temps au tour](../reports/figures/phase_03/lap_times.png)

## Limites

- Un intervalle décrit le hasard des tirages, pas les erreurs du modèle.
- Sur vingt intervalles à 95 % lus ensemble, un est faux en moyenne. Aucune correction n'est appliquée : les
  diagnostics exigent donc aussi une perte minimale et une répétition.
- Les temps des pilotes virtuels sont près de quatre fois moins dispersés que ceux de deux pilotes réels
  ([VALIDATION.md](VALIDATION.md#régularité-des-pilotes)). Leurs intervalles sont donc plus étroits que ceux
  d'une vraie session.

## Vérifications

`tests/unit/test_statistics.py` : valeurs calculées à la main, couverture des intervalles de la moyenne et de la
médiane, changement d'échelle, série constante, tours dépendants, séries trop courtes ou invalides.
`tests/integration/test_analysis.py` : session et export donnent la même analyse, tours non valides, exports
endommagés ou de la version 0.2.0.
