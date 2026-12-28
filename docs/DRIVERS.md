# Pilotes virtuels

Un pilote virtuel conduit la voiture sur une ligne donnée. Son temps au tour est le résultat d'une
conduite simulée dans le temps. **Aucun paramètre n'est un temps, ni un coefficient appliqué à un temps.**

Les pilotes fournis sont fictifs. Leurs valeurs ont été choisies pour créer des contrastes, sans calage
sur des pilotes réels.

## Paramètres

| Champ | Unité | Domaine | Rôle |
| --- | --- | --- | --- |
| `id`, `name`, `description` | | | Identification |
| `grip_usage` | 1 | 0,5 à 1 | Part de l'adhérence que le pilote vise en moyenne |
| `grip_variation` | 1 | 0 à 0,1 | Régularité : écart type de cette part d'un virage à l'autre |
| `braking_precision_s` | s | 0 à 0,5 | Écart type du point de freinage. À 50 m/s, 0,04 s font 2 m |
| `braking_bias_s` | s | −0,5 à 0,5 | Décalage moyen du point de freinage. Négatif : le pilote freine trop tôt |
| `reaction_time_s` | s | 0 à 0,5 | Retard avant de corriger un écart ou une glissade |
| `command_time_s` | s | 0 à 1 | Progressivité : durée pour passer de zéro au plus fort freinage |
| `lateral_precision_m` | m | 0 à 1 | Écart type de la distance à la ligne voulue |
| `mistake_probability` | 1 | 0 à 1 | Probabilité d'une faute à chaque freinage |
| `mistake_delay_s` | s | 0 à 1 | Retard moyen du freinage lors d'une faute |
| `pace_variation` | 1 | 0 à 0,1 | Dérive lente : écart type de la part d'adhérence d'un tour à l'autre |
| `pace_memory` | 1 | 0 à 0,99 | Mémoire de cette dérive. 0 : chaque tour est nouveau |
| `race` | | | [Conduite en course](#conduite-en-course) |
| `seed` | | entier ≥ 0 | Graine par défaut |

Seuls `id` et `name` sont obligatoires : les autres valeurs par défaut décrivent un pilote parfait. Une
probabilité de faute sans retard associé est refusée, car elle n'aurait aucun effet.

Les précisions de freinage sont des durées et non des distances. Une même erreur de 5 m n'a pas le même
sens à 100 km/h qu'à 300 km/h, alors qu'une erreur de rythme garde le sien.

## Profils fournis

| | `reference` | `cautious` | `attacker` | `erratic` |
| --- | ---: | ---: | ---: | ---: |
| Nom | Métronome | Granit | Éclair | Mistral |
| Adhérence visée | 100 % | 92 % | 98,5 % | 95,5 % |
| Variation | 0 | 0,8 % | 1 % | 2,5 % |
| Point de freinage (s) | 0 | 0,035 | 0,03 | 0,05 |
| Réaction (s) | 0 | 0,25 | 0,18 | 0,25 |
| Commandes (s) | 0 | 0,35 | 0,15 | 0,25 |
| Précision latérale (m) | 0 | 0,12 | 0,18 | 0,30 |
| Fautes par freinage | 0 | 0,2 % | 1,5 % | 3 % |
| Retard d'une faute (s) | 0 | 0,08 | 0,12 | 0,15 |

Le classement entre eux n'est pas imposé. Il dépend de la voiture, du circuit et des tirages.

### Pilotes de course

| | `racer_steady` | `racer_bold` | `racer_patient` | `racer_rookie` |
| --- | ---: | ---: | ---: | ---: |
| Nom | Quartz | Silex | Basalte | Argile |
| Adhérence visée | 95,5 % | 97 % | 94 % | 93 % |
| Variation dans un tour | 0,8 % | 1,2 % | 0,8 % | 2 % |
| Dérive d'un tour à l'autre | 1,5 % | 2,2 % | 1,8 % | 3 % |
| Mémoire de la dérive | 0,8 | 0,6 | 0,85 | 0,6 |
| Point de freinage (s) | 0,03 | 0,035 | 0,035 | 0,05 |
| Réaction (s) | 0,20 | 0,18 | 0,24 | 0,26 |
| Fautes par freinage | 0,4 % | 1,2 % | 0,3 % | 2 % |
| Temps de suivi (s) | 0,50 | 0,35 | 0,75 | 0,65 |
| Écart minimal (m) | 1,5 | 1,2 | 2,5 | 2,0 |
| Avance exigée pour attaquer (m) | 1,5 | −1,0 | 4,0 | 2,0 |
| Réaction au signal (s) | 0,22 ± 0,02 | 0,20 ± 0,03 | 0,26 ± 0,02 | 0,32 ± 0,06 |

## Dérive du rythme

Un vrai pilote n'a pas la même forme à chaque tour. Une dérive lente s'ajoute à la part d'adhérence visée :

```text
x₁ = e₁        xₙ₊₁ = ρ xₙ + √(1 − ρ²) eₙ₊₁        |x| ≤ 2,5
```

`ρ` est `pace_memory`, `e` une normale centrée réduite. L'écart type de `x` reste 1 quelle que soit la mémoire : la dérive
ne s'accumule pas. Elle vaut `xₙ` sur la ligne au départ du tour `n` et passe en ligne droite à `xₙ₊₁` : elle ne saute pas
non plus. Aucun temps au tour n'est modifié directement.

Les quatre pilotes historiques n'ont pas de dérive et gardent leurs tours bit pour bit.

60 tours par cas, trois voitures et trois circuits, sans trafic :

| Pilote | Écart type des tours | Étendue, 9 cas | Corrélation entre deux tours | Plus lent que le moteur |
| --- | ---: | ---: | ---: | ---: |
| `racer_steady` | 0,65 % | 0,49 à 0,98 % | 0,86 | 1,9 % |
| `racer_bold` | 0,66 % | 0,45 à 1,10 % | 0,70 | 1,4 % |
| `racer_patient` | 0,86 % | 0,64 à 1,24 % | 0,90 | 2,5 % |
| `racer_rookie` | 1,14 % | 0,81 à 1,73 % | 0,70 | 3,1 % |

Les deux pilotes réels étudiés en phase 03 sont entre 0,70 et 1,15 %. C'est un ordre de grandeur, pas une cible : aucun
paramètre n'a été calé dessus, et deux pilotes sur un seul circuit ne disent rien des autres.

## Conduite en course

La section `race` d'un pilote n'est lue que par les [courses](RACING.md). Un pilote qui ne la donne pas a les valeurs par
défaut.

| Champ | Unité | Défaut | Rôle |
| --- | --- | ---: | --- |
| `following_time_s` | s | 0,5 | Temps gardé derrière une voiture |
| `minimum_gap_m` | m | 1,5 | Écart gardé même à l'arrêt |
| `overtaking_lead_m` | m | 1 | Avance qu'il veut prévoir avant d'[attaquer](OVERTAKING.md). Négative : il tente sa chance |
| `start_reaction_s` | s | 0,25 | [Réaction](GRID.md#réaction) moyenne au signal |
| `start_variation_s` | s | 0,04 | Son écart type |

## Fonctionnement

**1. Le plan.** Le solveur du moteur calcule le profil de vitesse d'une voiture qui n'aurait que
l'adhérence à laquelle le pilote croit. Pour chaque virage, le pilote tire une adhérence, un décalage du
freinage et une éventuelle faute. Il peut croire à plus d'adhérence qu'il n'y en a, jusqu'à 110 %.
Freiner tard oblige à freiner plus fort pour atteindre la même vitesse à la corde. Des commandes
progressives obligent à freiner plus tôt.

**2. La conduite.** À chaque pas de 0,01 s, le pilote suit son plan et corrige l'écart qu'il a vu un temps
de réaction plus tôt. La force demandée varie à une vitesse limitée.

**3. La voiture.** Elle fait ce que ses vraies limites permettent. Si la vitesse est trop élevée, les
pneus ne fournissent pas la force latérale nécessaire et la voiture s'écarte :

```text
ṡ = v cos ψ / (1 − κ w)        ẇ = v sin ψ        ψ̇ = a_lat / v − κ ṡ
```

`w` est la distance à la ligne voulue et `ψ` l'écart de direction. Quand le pilote remarque la glissade,
il garde 90 % de la force latérale et freine avec le reste, jusqu'à pouvoir revenir sur sa ligne. Le
temps perdu vient de la vitesse perdue et du chemin allongé.

## Contrôles

- Le pilote parfait retrouve le temps du moteur **par le même mécanisme**. La tolérance des tests est de
  0,05 % ; l'écart mesuré sur les neuf combinaisons, sur l'axe puis sur la ligne optimisée, est d'au plus
  0,010 s, soit 0,02 %. Il diminue avec le pas de temps.
- Un pilote qui vise 90 % d'adhérence sans aucune autre imperfection obtient le temps d'une voiture dont
  les pneus ont 10 % d'adhérence en moins.
- L'utilisation de l'adhérence reste sous 1 à chaque instant, même pendant une faute.
- La distance tracée par les coordonnées correspond à l'intégrale de la vitesse.

## Reproductibilité

Le tour `n` utilise son propre générateur, construit avec `SeedSequence([graine, n])`. Il ne dépend ni des
autres tours, ni du nombre de tours, ni du générateur global de NumPy. Les dix premiers tours d'une
session de cent sont ceux d'une session de dix. Deux pilotes avec la même graine rencontrent les mêmes
tirages, chacun mis à l'échelle de ses paramètres.

Avec les mêmes versions de CHRONO, de NumPy et de Python sur la même machine, les résultats sont
identiques. D'une machine à l'autre, les derniers chiffres peuvent changer. Une glissade se joue parfois
à un seuil : une petite différence peut alors grandir dans le reste du tour.

`restore_session` rejoue une session exportée et refuse le résultat si son identifiant est différent.

## Sessions

```python
from chrono import load_driver, load_track, load_vehicle, simulate_session

session = simulate_session(
    load_vehicle("prototype"), load_track("technical"), load_driver("attacker"), laps=50, seed=42
)
print(session.best_lap, session.mean_lap_time_s)
session.export("outputs/session_attacker")
```

```bash
chrono session prototype technical attacker --laps 50 --seed 42 -o outputs/session_attacker
```

Les tours sont des tours lancés, indépendants sauf pour la dérive du rythme. Pour des tours enchaînés, ou plusieurs voitures, voir
[MULTICAR_ARCHITECTURE.md](MULTICAR_ARCHITECTURE.md). Le pilote prend la piste au dernier virage avant la ligne :
sa vitesse au départ du chronomètre résulte donc de sa conduite. Un tour est **valide** s'il est terminé
et si le centre de la voiture n'a jamais dépassé un bord. Un tour est **abandonné** au-delà de 15 m
d'écart, car une position relative à la ligne n'y aurait plus de sens. Les fichiers produits sont décrits
dans [TELEMETRY.md](TELEMETRY.md#une-session).

## Limites

- Pas d'usure, de carburant, de météo, de fatigue ni d'apprentissage : sans dérive, les tours d'une session ont tous la
  même loi.
- Pas de dynamique de lacet : ni tête-à-queue, ni blocage de roue, ni frottement supplémentaire d'un pneu
  qui glisse. Une faute coûte sans doute moins cher que dans la réalité.
- L'adhérence hors piste est celle de la piste. Le temps d'un tour non valide n'a pas de portée.
- Le pilote suit une ligne fixée d'avance. Il ne la modifie pas après une erreur.
- **Les pilotes historiques sont trop réguliers.** Face à deux pilotes réels, leurs temps et leurs points de freinage
  sont près de quatre fois moins dispersés : voir [VALIDATION.md](VALIDATION.md#régularité-des-pilotes).
- La dérive des pilotes de course est une hypothèse sur la forme de cette irrégularité, pas une loi mesurée.
- Aucun défaut des pilotes fournis n'a été calé sur un pilote réel.
