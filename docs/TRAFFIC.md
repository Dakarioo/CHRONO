# Trafic

Comment une voiture en suit une autre, comment elles restent séparées, et comment le vérifier.

## Boucle en trois phases

```text
à chaque pas de 0,01 s :
    1. observer : l'état de toutes les voitures est lu avant que la première ne bouge
    2. décider  : chaque pilote choisit à partir de cette seule observation
                  (lignes et tentatives toutes les 0,1 s, accélération à chaque pas)
    3. avancer  : chaque voiture bouge, puis le classement et les événements sont mis à jour
```

L'ordre des voitures dans la boucle ne joue aucun rôle. Les demandes qui ne peuvent pas aller ensemble sont départagées
par l'ordre de la course : la voiture de devant passe d'abord. Les voitures sont rangées par numéro, et non par ordre
d'inscription. Une course inscrite dans un autre ordre donne donc le même résultat, bit pour bit.

Aucun générateur aléatoire commun n'existe. Tout ce qui est tiré au sort l'est par voiture, avec une graine qui
dépend de celle de la course et du numéro.

## Suivre une voiture

Le pilote cherche à se trouver, à chaque instant, là où la voiture de devant était `h` secondes plus tôt, une longueur
de voiture et un petit écart derrière. `h` (`following_time_s`) et l'écart (`minimum_gap_m`) appartiennent au pilote.

```text
limite = a + 2 (v + p(e) − u) + p′(e) (v_visée − u)
```

`u` est sa vitesse, `v` et `a` celles de la voiture de devant, `e` la distance qui reste jusqu'à la place visée et
`p(e)` une vitesse d'approche qui permet de freiner sans brutalité. Deux lectures de `v` et de `a` existent : au même
**instant** passé, ou au même **endroit**. La moins contraignante compte. Un pilote éloigné freine ainsi là où l'autre a
freiné, et non en même temps que lui.

Le pilote n'utilise que ce qu'il a eu le temps de voir : `h` est toujours au moins égal à son temps de réaction.

Une seconde limite lui garde une issue. Il suppose que la voiture de devant freine aussi fort que possible, et qu'il
répond avec 95 % de ses freins après sa réaction. La distance qui resterait peut diminuer, mais jamais plus vite qu'en
proportion d'elle-même. Le freinage est donc doux quand la voiture lente est encore loin, et maximal seulement si rien
d'autre ne suffit.

Cette limite s'ajoute à celles du pilote et de la voiture. Elle ne fournit jamais une accélération que les pneus ou le
moteur ne permettent pas.

## Freinage de sécurité

Quand même un freinage maximal n'éviterait plus la voiture de devant, le pilote freine à fond et un événement `safety`
est enregistré, avec l'écart entre les pare-chocs. Ces cas doivent rester rares : leur nombre figure dans chaque
résultat.

## Côte à côte

Deux voitures ne roulent côte à côte que sur deux lignes assez éloignées : leurs demi-largeurs plus 0,3 m. Un pilote dont
la voisine n'est pas sur l'axe laisse sa ligne personnelle, irrégulière, pour l'axe exact. Il vise alors 2 % d'adhérence
en moins et ne commet pas d'erreur : c'est une hypothèse, pas une mesure.

Un changement de ligne suit un polynôme de degré 5. Position, direction et courbure sont continues, et la courbure
ajoutée compte dans l'adhérence disponible. La voiture ne saute jamais d'une ligne à l'autre.

## Détection des chevauchements

Un contrôleur séparé regarde les voitures à **chaque pas**. Il ne prend aucune décision et ne corrige rien.

- Chaque voiture est un rectangle orienté selon son déplacement, dérive comprise.
- Deux rectangles sont séparés si une droite passe entre eux : quatre directions suffisent (théorème de l'axe
  séparateur).
- Entre deux pas, le mouvement relatif est balayé. Deux voitures qui se croiseraient pendant un pas seraient vues.

Un contact est un **défaut de la simulation**. Il est écrit dans `contacts`, dans le journal et dans les statistiques,
avec sa durée et sa profondeur. Aucune voiture n'est retirée ni déplacée pour le cacher. Il n'y a ni choc ni dégât.

## Mesures

| Courses | Contacts | Plus petite distance | Freinages de sécurité |
| --- | ---: | ---: | ---: |
| 18 courses de 20 voitures, 10 tours, trois circuits | 0 | 0,40 m | 6 |
| 63 courses de 8 voitures, 4 tours : décisions de 0,01 à 0,5 s, pas de 0,005 à 0,02 s | 0 | 0,53 m | 0 |
| 54 courses de 8 voitures, 4 tours : aspiration de 0 à 45 %, de 30 à 100 m | 0 | 0,53 m | 0 |
| `full_race`, 20 voitures, 10 tours | 0 | 0,35 m | 0 |

Neuf courses aux réglages par défaut figurent dans les deux lignes du milieu : cela fait 127 courses différentes. La plus
petite distance sépare deux rectangles, le plus souvent côte à côte. Les 18 longues courses partent de la voiture
la plus lente à la plus rapide, l'ordre le plus difficile. Détail :
[RESULTS.md](../reports/benchmarks/phase_04/RESULTS.md#recherche-de-contacts).

## Limites

- L'absence de contact est **constatée** sur ces courses. Elle n'est pas démontrée pour tous les réglages possibles.
- Une voiture qui a glissé hors de sa ligne n'est pas évitée latéralement : les autres freinent derrière elle.
- Une voiture qui abandonne disparaît aussitôt. Elle ne gêne personne, et il n'y a pas de drapeau.
- Les pilotes connaissent exactement la position et la vitesse des autres. Seul le retard de réaction limite ce qu'ils
  savent.
- Une voiture qui finit quitte la piste sur la ligne.

## Vérifications

`tests/unit/test_traffic.py` essaie la loi de suivi sur des centaines de situations tirées au hasard : file de
voitures identiques, meneur qui freine à fond, approche rapide, départ. `tests/unit/test_race_geometry.py` compare la
géométrie des contacts à un échantillonnage direct des rectangles. `tests/integration/test_race.py` contrôle des courses
entières avec plusieurs pas de temps, l'indépendance vis-à-vis de l'ordre, et qu'un pilote rendu aveugle provoque bien un
contact signalé.
