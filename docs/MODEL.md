# Modèle physique et méthode numérique

Version du modèle : **1.0.0**. Toutes les grandeurs sont en unités SI. Une courbure positive tourne à
gauche.

## Représentation du véhicule

Le véhicule est un point matériel qui suit exactement l'axe de la piste, sur un sol plat. Ce modèle est
dit quasi statique : à chaque position, les forces sont en équilibre avec l'accélération, sans régime
transitoire.

| Symbole | Paramètre |
| --- | --- |
| `m`, `g`, `ρ` | masse, pesanteur (9,80665 m/s²), masse volumique de l'air (1,225 kg/m³) |
| `S`, `Cx`, `Cz` | surface frontale, coefficients de traînée et d'appui |
| `μy`, `μx` | adhérence latérale de référence, adhérence longitudinale (`μy` × rapport) |
| `Cr`, `η` | résistance au roulement, rendement de transmission |
| `f` | part de la charge verticale portée par les roues motrices |
| `κ` | courbure de la trajectoire |

## Forces

Avec `u = v²` :

```text
Charge verticale      N(u) = m g + ½ ρ S Cz u
Traînée               D(u) = ½ ρ S Cx u
Roulement             R(u) = Cr N(u)
Demande latérale      Fy   = m u κ
```

**Ellipse d'adhérence.** La force longitudinale encore disponible en virage est

```text
Fx,max(u, κ) = μx N √(1 − (m u |κ| / (μy N))²)
```

**Force motrice.** La courbe de puissance est linéaire entre ses points. Dans chaque rapport, le régime
est proportionnel à la vitesse. La puissance à la roue est donc linéaire par morceaux en `v`, et son
maximum sur les rapports aussi : le moteur calcule cette enveloppe exactement, sans table. Les
changements de rapport sont instantanés. Sous le régime minimal en première, l'embrayage patine et la
force est constante.

**Limites d'accélération.**

```text
a_max(u, κ) = [min(P(v) / v, f Fx,max) − D − R] / m
d_max(u, κ) = [min(F_freins, Fx,max) + D + R] / m
```

**Vitesse de passage.** `m u |κ| ≤ μy N(u)` donne

```text
u ≤ μy m g / (m |κ| − μy ½ ρ S Cz)
```

Si le dénominateur est négatif ou nul, l'appui croît plus vite que la demande et l'adhérence ne limite
plus la vitesse. Ce cas couvre aussi les lignes droites, sans division par zéro. La vitesse de pointe
borne alors le profil.

## Profil de vitesse

Le tour est découpé en segments de longueur `h`. L'accélération est constante sur chacun, d'où
`a = (u₁ − u₀) / 2h` exactement. On cherche la plus grande suite `u` telle que :

```text
u[i] ≤ limite latérale et vitesse de pointe             à chaque nœud
(u[i+1] − u[i]) / 2h ≤ a_max(u[i+1], κ̄[i])              à chaque segment
(u[i] − u[i+1]) / 2h ≤ d_max(u[i], κ̄[i])                à chaque segment
```

où `κ̄` est la courbure moyenne du segment. Un passage avant applique la deuxième condition, un passage
arrière la troisième.

### Pourquoi un schéma implicite

La vitesse utilisée dans la limite est celle que le passage est en train de calculer. Près de la limite
latérale, la racine de l'ellipse a une pente infinie. Un schéma explicite y dépasse la solution et un
schéma centré y oscille. Le schéma implicite est stable et monotone : augmenter la vitesse à un nœud ne
réduit jamais la vitesse permise au suivant. Le problème discret possède alors une plus grande solution
unique. Un test vérifie qu'aucun nœud ne peut aller plus vite sans violer une contrainte.

Chaque pas demande de résoudre une équation scalaire. La fonction est croissante si
`2 h (μx ½ρSCz + ½ρSCx + Cr ½ρSCz) / m < 1`, ce que le moteur contrôle avant de calculer. La
résolution encadre la solution et renvoie toujours la borne admissible, même au saut de force d'un
changement de rapport.

### Pourquoi la courbure moyenne

La première version prenait la courbure au même nœud que la vitesse. À l'entrée d'un virage serré, elle
y est la plus faible du segment : le freinage était surestimé, et le temps au tour trop court de 0,4 %
avec `h = 1 m`. La relecture temporelle a révélé ce défaut. Prendre la courbure la plus forte garantit
l'ellipse à chaque nœud mais allonge le tour de 0,5 %. La courbure moyenne ramène l'erreur sous 0,1 %.

### Fermeture du tour

Un tour lancé impose la même vitesse au départ et à l'arrivée. Les passages partent du nœud le plus lent
et tournent sur le circuit jusqu'à ce que `v²` varie de moins de 10⁻⁹ m²/s² au raccord. Dès le deuxième
tour, un nœud inchangé arrête le calcul, car la suite était déjà cohérente avec lui. Le nombre de tours
est limité ; au-delà, une `ConvergenceError` donne l'écart restant. Le résultat ne dépend pas du nœud de
départ, ce qu'un test vérifie.

Le profil final est ensuite contrôlé, segment par segment. Un dépassement de plus de 10⁻⁶ m/s² est une
erreur, jamais un simple avertissement.

## Du profil au temps

Le moteur intègre en espace, puis reconstruit le temps : `Δt = 2h / (v₀ + v₁)`, exact pour une
accélération constante. Les limites physiques dépendent de la position, l'espace est donc la variable
naturelle et le maillage tombe toujours aux mêmes endroits.

### Relecture temporelle

`replay_lap` (option `--replay`) refait le tour autrement : pas de temps fixe de 2 ms, circuit
échantillonné plus finement, et une voiture qui vise la vitesse de référence en restant dans ses limites
physiques du moment. L'écart entre les deux temps est publié.

Ce contrôle dit si une voiture **peut suivre** le profil. Il ne dit pas si le profil est le plus rapide :
un profil trop prudent se suit très bien. L'étude de convergence complète donc ce contrôle.

## Hypothèses et conséquences

| Hypothèse | Conséquence probable |
| --- | --- |
| Adhérence indépendante de la charge | Avantage de l'appui et de la masse **surestimé**, surtout pour le prototype |
| Pas de transfert de charge, `f` constant | Motricité approximative ; pas de blocage d'un essieu au freinage |
| Changements de rapport instantanés | Accélérations légèrement optimistes |
| Inertie des roues et du moteur négligée | Accélérations optimistes sur les premiers rapports |
| Trajectoire sur l'axe de la piste | Temps pessimistes : un pilote élargit ses virages |
| Pilote parfait, sans temps de réaction | Temps optimistes |
| Coefficients aérodynamiques constants | Pas d'effet de l'assiette ni de la hauteur de caisse |
| Piste plate, sans dévers, pneus à l'équilibre | Non applicable tel quel à un circuit vallonné |

Ces effets ne se compensent pas de façon connue. **Aucune comparaison avec des mesures réelles n'a été
faite** : les temps servent à comparer des configurations entre elles, pas à prédire un chrono.
