# Ingénieur virtuel

L'ingénieur virtuel transforme les analyses en un rapport lisible. C'est un moteur de règles et de phrases
types : **aucun modèle de langage**. Les mêmes sessions donnent toujours le même rapport.

```bash
chrono session touring_race technical cautious --laps 12 --seed 42 -o outputs/cautious
chrono session touring_race technical attacker --laps 12 --seed 42 -o outputs/attacker
chrono engineer outputs/cautious outputs/attacker --causes --setup -o outputs/report
```

```python
from chrono import engineer_report

report = engineer_report(["outputs/cautious", "outputs/attacker"])
print(report.markdown())
report.export("outputs/report")  # report.json et report.md
```

## Étapes

1. **Charger** les sessions, en mémoire ou depuis leurs exports, y compris ceux de la version 0.2.0.
2. **Contrôler** : même circuit, télémétrie présente, nombre de tours valides.
3. **Mesurer** : [statistiques](STATISTICS.md), secteurs, écarts entre pilotes.
4. **Diagnostiquer** : [règles et seuils](DIAGNOSTICS.md), face au moteur, au meilleur tour ou au tour médian.
5. **Classer** : pertes fiables d'abord, puis par borne basse de la perte.
6. **Conclure**, ou dire pourquoi c'est impossible.
7. **Proposer** des essais, avec ce qu'il faut mesurer et combien de tours.

`--causes` ajoute les simulations contrefactuelles, `--setup` les réglages calculés par le moteur. Sans eux, les
causes restent présentées comme plausibles.

## Dix sections

Résumé de session, performances générales, écarts entre pilotes, secteurs importants, virages problématiques,
principales pertes, causes détectées, causes incertaines, recommandations, expériences à réaliser. Elles sont
toujours toutes présentes : une section sans contenu dit pourquoi.

## Une phrase, des preuves

Un nombre ne peut pas entrer directement dans une phrase. Chaque phrase est un modèle **sans aucun chiffre** ;
les valeurs viennent de mesures enregistrées, avec leur origine. Un modèle qui contient un chiffre est refusé à
l'exécution. Chaque phrase porte donc ses références :

> Granit : tour moyen en 1 min 04,771 s (intervalle de confiance à 95 % : 1 min 04,689 s à 1 min 04,833 s), à
> 2,073 s du tour idéal du moteur. [M011, M015, M014, M012, M013]

| Référence | Ce qu'elle désigne |
| --- | --- |
| `M…` | Mesure : valeur, unité et champ de l'export d'où elle vient |
| `D…` | [Diagnostic](DIAGNOSTICS.md#contenu-dun-diagnostic) dans un virage, ou réglage |
| `P…` | Même diagnostic dans plusieurs virages |
| `I…` | Irrégularité |
| `C…` | Simulation contrefactuelle |

Chaque phrase a aussi un degré de certitude.

| `certainty` | Affichage | Sens |
| --- | --- | --- |
| `established` | (rien) | Mesuré ou calculé, et répété s'il s'agit d'une habitude |
| `uncertain` | *incertain* | Mesuré, mais la cause ou la répétition n'est pas prouvée |
| `hypothesis` | *à tester* | Piste d'essai |
| `missing` | *données insuffisantes* | Données absentes, incompatibles ou trop peu nombreuses |

## Conclusion par session

| Verdict | Condition |
| --- | --- |
| `problems` | Au moins une perte répétée, dont l'intervalle exclut zéro |
| `no_problem` | Assez de tours, et aucun écart au-dessus des seuils |
| `insufficient_evidence` | Trop peu de tours, aucun tour valide, télémétrie absente, ou pertes peut-être dues au hasard |

Le troisième verdict est un résultat normal. Avec trois tours, l'ingénieur répond qu'il en faut au moins cinq.

## Tours de course

`chrono race engineer COURSE NUMÉRO` analyse les tours lancés d'une voiture. La course sait quand une autre voiture a
joué un rôle : les diagnostics la consultent avant de juger le pilote
([DIAGNOSTICS.md](DIAGNOSTICS.md#tours-de-course)).

- Une perte due au trafic ou à une manœuvre est une cause établie, même vue une seule fois. Elle n'entraîne ni conseil
  ni expérience.
- Une perte près d'une autre voiture, sans gêne relevée, reste une cause incertaine.
- Les avertissements donnent les tours gênés et ceux qui avaient une voiture proche.

L'option `--alone` refait la course sans les autres voitures, avec les mêmes tirages. L'écart entre les deux temps mesure
ce que le trafic a coûté ou rapporté à chaque tour.

## Exemple

Extraits du rapport produit par les commandes ci-dessus :

> - Granit : 2,073 s perdus par tour en moyenne face à la référence, dont 2,043 s rattachés à un problème,
>   0,026 s à des problèmes trop rares ou trop faibles, et 0,004 s sans explication.
> - Granit : adhérence disponible non exploitée (tous les virages), 2,043 s par tour. Confirmé par simulation :
>   sans l'imperfection « adhérence visée », les mêmes tours sont plus rapides ici.
> - Éclair : mauvaise sortie de virage (virages 1, 4, 5, 6, 8 et 9), 0,046 s par tour. Cause plausible, mais non
>   confirmée par les simulations contrefactuelles. *(incertain)*
> - Éclair, Virage 1 : Retarder le freinage par paliers, sans dépasser 4,7 m, et comparer le temps de la zone.
>   Prévoir 60 tours valides par série pour distinguer l'effet du hasard. *(à tester)*

La perte n'est jamais présentée comme un gain promis : le rapport écrit « en jeu au plus ».

## Exports

`report.json` suit [report.schema.json](schemas/report.schema.json). Il contient les conclusions, les sections,
toutes les mesures, tous les diagnostics cités et les seuils utilisés. `report.md` est le même rapport, avec les
deux tables en annexe.

## Limites

- Le rapport ne vaut que ce que valent les diagnostics, avec les [mêmes limites](DIAGNOSTICS.md#limites).
- Il compare des pilotes sur un même circuit. Des sessions sur des circuits différents ne sont pas comparées
  entre elles, et le rapport dit pourquoi.
- Il est en français seulement.
- Il décrit des pilotes virtuels. Il n'a pas été essayé avec un pilote réel qui aurait pu juger ses conseils.

## Vérifications

`tests/integration/test_engineer.py` : aucun problème, un seul, plusieurs, plusieurs pilotes, sessions
incompatibles, trop peu de tours, aucun tour valide, ancien export, télémétrie incomplète, phrase contenant un
chiffre sans mesure. `tests/integration/test_race_engineer.py` : tours de course.
