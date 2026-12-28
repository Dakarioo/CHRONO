# Modèle physique et méthode numérique

Toutes les grandeurs sont en unités SI. Une courbure positive tourne à gauche. Deux versions du modèle
coexistent.

| Version | Véhicule | Choisie quand |
| --- | --- | --- |
| **2.0.0** | Deux essieux, transfert de charge, adhérence sensible à la charge | Le fichier du véhicule a une section `chassis` |
| **1.0.0** | Un point, adhérence constante | Pas de section `chassis`, ou `--physics 1.0.0` |

Un ancien fichier de véhicule garde donc ses résultats. Chaque export indique la version réellement
utilisée, qui entre aussi dans `simulation_id`. Les véhicules fournis utilisent la version 2.0.0.

Ce document décrit la voiture et le profil de vitesse. Les lignes, les réglages et les pilotes sont
décrits dans [TRAJECTORIES.md](TRAJECTORIES.md) et [DRIVERS.md](DRIVERS.md).

## Représentation du véhicule

Le véhicule suit exactement la ligne demandée, sur un sol plat. Le modèle est dit quasi statique : à chaque position, les forces sont en équilibre avec l'accélération, sans régime
transitoire.

| Symbole | Paramètre |
| --- | --- |
| `m`, `g`, `ρ` | masse, pesanteur (9,80665 m/s²), masse volumique de l'air (1,225 kg/m³) |
| `S`, `Cx`, `Cz` | surface frontale, coefficients de traînée et d'appui |
| `μy`, `μx` | adhérence latérale de référence, adhérence longitudinale (`μy` × rapport) |
| `Cr`, `η` | résistance au roulement, rendement de transmission |
| `f` | part de la charge verticale portée par les roues motrices (modèle 1.0) |
| `L`, `h` | empattement, hauteur du centre de gravité |
| `φ`, `φa` | part avant du poids, part avant de l'appui |
| `δ`, `β` | part avant de la force motrice, part avant du freinage |
| `k`, `N_ref` | sensibilité à la charge, charge de référence d'une roue |
| `κ` | courbure de la ligne |

## Forces communes aux deux modèles

Avec `u = v²` :

```text
Charge verticale      N(u) = m g + ½ ρ S Cz u
Traînée               D(u) = ½ ρ S Cx u
Roulement             R(u) = Cr N(u)
Demande latérale      Fy   = m u κ
```

**Ellipse d'adhérence (modèle 1.0).** La force longitudinale encore disponible en virage est

```text
Fx,max(u, κ) = μx N √(1 − (m u |κ| / (μy N))²)
```

**Force motrice.** La courbe de puissance est linéaire entre ses points. Dans chaque rapport, le régime
est proportionnel à la vitesse. La puissance à la roue est donc linéaire par morceaux en `v`, et son
maximum sur les rapports aussi : le moteur calcule cette enveloppe exactement, sans table. Les
changements de rapport sont instantanés. Sous le régime minimal en première, l'embrayage patine et la
force est constante.

**Limites d'accélération (modèle 1.0).**

```text
a_max(u, κ) = [min(P(v) / v, f Fx,max) − D − R] / m
d_max(u, κ) = [min(F_freins, Fx,max) + D + R] / m
```

**Vitesse de passage (modèle 1.0).** `m u |κ| ≤ μy N(u)` donne

```text
u ≤ μy m g / (m |κ| − μy ½ ρ S Cz)
```

Si le dénominateur est négatif ou nul, l'appui croît plus vite que la demande et l'adhérence ne limite
plus la vitesse. Ce cas couvre aussi les lignes droites, sans division par zéro. La vitesse de pointe
borne alors le profil.

## Modèle 2.0 : deux essieux

### Transfert de charge

Une accélération `a` déplace de la charge vers l'arrière, un freinage vers l'avant :

```text
N_avant   = φ m g + φa ½ρSCz u − m a h / L
N_arrière = (1−φ) m g + (1−φa) ½ρSCz u + m a h / L
```

La somme vaut toujours `m g + ½ρSCz u` : le transfert déplace la charge sans en créer. `φa` inclut le
moment de la traînée. Un essieu dont la charge deviendrait négative n'a plus d'adhérence : la voiture ne
peut pas dépasser l'accélération qui le soulève.

### Sensibilité à la charge

L'adhérence d'un pneu baisse quand sa charge augmente. Pour un essieu, donc deux roues :

```text
μ(N) = μy (N / 2 N_ref)^(−k)          capacité latérale  C(N) = μ(N) N
```

- `k = 0` redonne une adhérence constante. Les véhicules fournis ont `k` entre 0,10 et 0,12.
- `μ` reste positive et `C` croît toujours avec la charge, car `k ≤ 0,5`.
- Sous le quart de la charge de référence, `μ` garde sa valeur à ce seuil. Aucune donnée ne justifierait
  une extrapolation, et la loi donnerait une adhérence infinie à charge nulle.

Avec `k = 0,12`, doubler la charge d'un pneu réduit son coefficient de 8 %.

### Limites par essieu

Chaque essieu porte sa part statique de la force latérale, comme l'impose l'équilibre en lacet dans un
virage établi. Il doit rester dans sa propre ellipse, avec `r = μx / μy` :

```text
hypot(Fx_i / r, Fy_i) ≤ C(N_i)
Fx_avant = δ Fx en accélération, β Fx au freinage
```

L'essieu le plus chargé en demande limite toute la voiture. La répartition motrice permet de décrire une
propulsion (`δ = 0`), une traction (`δ = 1`) ou une intégrale. Un mauvais équilibre de freinage sature un
essieu avant l'autre, sans simuler le blocage des roues.

### Résolution

L'accélération dépend des charges, qui dépendent de l'accélération. Le moteur ne fait pas d'itérations
imbriquées. `C` est concave et les charges sont affines en `(u, a)` : la fonction
`hypot(...) − C(N)` est donc convexe. Le long d'un pas implicite, qui est une droite dans ce plan, les
états permis forment un seul intervalle. Une unique recherche de racine donne sa borne, avec une
tolérance de 10⁻¹⁰ m/s². Elle renvoie toujours le côté admissible.

La vitesse limite en virage est la racine d'une fonction convexe de `u`, atteinte par la méthode de
Newton depuis le haut. L'arrêt se fait quand `u` varie de moins de 10⁻¹⁴ en relatif, en 100 itérations au
plus ; au-delà, une erreur est levée.

Cette limite est évaluée **sans accélérer ni freiner**. Un léger freinage charge l'avant et peut relever
un peu la limite réelle. La vitesse de passage est donc sous-estimée, de 1,5 % au plus sur les rayons de
17 à 300 m étudiés. Ce choix évite que la limite dépende de l'accélération que l'on cherche.

### Lien avec le modèle 1.0

Avec `k = 0`, `h = 0`, `φa = φ = β` et un essieu moteur qui porte la part `f`, les équations deviennent
exactement celles du modèle 1.0. Un test vérifie cette égalité sur des tours complets.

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

Le même solveur sert aux deux modèles : il ne connaît que deux fonctions, le dépassement de la limite
motrice et celui de la limite de freinage. Les longueurs `h` peuvent varier d'un segment à l'autre, ce
que la recherche de trajectoires utilise.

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

## En course

Une [course](RACING.md) garde les mêmes équations. Le modèle reste en version 2.0.0. Trois entrées changent :

- **La traînée** d'une voiture dans un sillage est multipliée par une part comprise entre 0,7 et 1 avec les réglages par
  défaut, dans toutes les limites d'accélération et de freinage. Rien d'autre ne change : ni l'appui, ni la vitesse
  directement. Voir [SLIPSTREAM.md](SLIPSTREAM.md).
- **La courbure** est celle de la ligne occupée, changement de ligne compris. Elle consomme de l'adhérence.
- **Le départ** se fait à l'arrêt, sans le raccord d'un tour lancé. Voir [GRID.md](GRID.md#accélération).

Le trafic n'ajoute aucune force : il ne fait que baisser l'accélération que le pilote demande.

## Hypothèses et conséquences

| Hypothèse | Conséquence probable |
| --- | --- |
| Pas de transfert latéral entre les roues d'un essieu | Avec la sensibilité à la charge, adhérence en virage légèrement **surestimée** |
| Loi de sensibilité et valeur de `k` non mesurées | Le sens de l'effet est sûr, pas son ampleur |
| Vitesse de passage calculée sans freiner | Vitesse en virage sous-estimée de 1,5 % au plus |
| Équilibre en lacet permanent, pas d'angle de dérive | Ni sous-virage ni survirage ; changements d'appui instantanés |
| Changements de rapport instantanés | Accélérations légèrement optimistes |
| Inertie des roues et du moteur négligée | Accélérations optimistes sur les premiers rapports |
| Un tour simulé sans pilote virtuel est conduit sans erreur | Temps optimistes |
| Un tour simulé sur l'axe de la piste | Temps pessimistes de 6 à 10 % face aux lignes optimisées |
| Coefficients aérodynamiques constants | Pas d'effet de l'assiette ni de la hauteur de caisse |
| En course, traînée réduite derrière une voiture mais appui intact | Suivre de près en virage est trop facile |
| Piste plate, sans dévers, pneus à l'équilibre | Non applicable tel quel à un circuit vallonné : à Laguna Seca, vitesse sous-estimée de 1 à 4 m/s dans les virages relevés |

Ces effets ne se compensent pas de façon connue. Sur la seule voiture réelle comparée, le moteur est **6,9 % trop
rapide**, et l'hypothèse d'une piste plate est réfutée dans trois virages relevés ou en creux : voir
[VALIDATION.md](VALIDATION.md#comparaison-à-des-mesures-réelles). Les temps servent à comparer des configurations
entre elles, pas à prédire un chrono.
