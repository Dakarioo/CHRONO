# CHRONO

[![CI](https://github.com/Dakarioo/CHRONO/actions/workflows/ci.yml/badge.svg)](https://github.com/Dakarioo/CHRONO/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)

CHRONO est un moteur Python de simulation de tours de circuit. À partir d'un véhicule et d'un tracé, il
calcule le profil de vitesse le plus rapide permis par les limites physiques du modèle, le temps au tour
et une télémétrie complète. Il cherche aussi des trajectoires et des réglages plus rapides, fait rouler des pilotes
virtuels imparfaits, et explique où et pourquoi ils perdent du temps. Il simule enfin des courses de vingt voitures :
départ arrêté, trafic, aspiration, dépassements et classement. Une page Web, [CHRONO Replay](https://dakarioo.github.io/CHRONO/),
permet de les revoir.

**CHRONO est un moteur expérimental.** Ce n'est pas un simulateur professionnel certifié. Les véhicules, les
circuits et les pilotes fournis sont fictifs. Face aux mesures d'une vraie voiture, le moteur est
[6,9 % trop rapide](docs/VALIDATION.md#comparaison-à-des-mesures-réelles) et ne respecte qu'un critère sur six. Les
temps servent à comparer des configurations entre elles.

![Vitesse et accélération des trois véhicules sur le circuit technique](reports/figures/profile_technical.png)

## Installation

Avec [uv](https://docs.astral.sh/uv/), qui reproduit l'environnement exact du dépôt :

```bash
git clone https://github.com/Dakarioo/CHRONO.git
cd CHRONO
uv sync --all-extras
```

Avec pip et Python 3.11 ou plus récent : `python -m pip install -e ".[plots]"`. Les commandes ci-dessous
s'écrivent alors sans `uv run`.

## Première simulation

```bash
uv run chrono vehicles
uv run chrono tracks
uv run chrono simulate prototype technical --replay --output outputs/session_001
```

```text
Véhicule                 Prototype (prototype)
Circuit                  Technique (technical), 1987.9 m
Modèle physique          2.0.0
Temps au tour            0:56.438 (56.438 s)
Vitesse moyenne          126.8 km/h
Vitesse min. / max.      59.4 / 269.3 km/h
Accélération / freinage  12.11 / 39.65 m/s²
```

En Python :

```python
from chrono import load_track, load_vehicle, simulate_lap

result = simulate_lap(load_vehicle("prototype"), load_track("technical"))
print(result.lap_time_s)
print(result.telemetry["speed_mps"].max())
result.export("outputs/session_001")
```

Le dossier contient `telemetry.csv` (25 colonnes, un point tous les 0,5 m) et `summary.json`.

## Trajectoire, réglage et pilotes

```bash
uv run chrono optimize prototype technical -o outputs/line                # environ 15 s
uv run chrono setup prototype outputs/line -o outputs/setup
uv run chrono session prototype technical attacker --laps 50 --seed 42 -o outputs/session
uv run chrono compare outputs/session_001 outputs/line
```

![Axe et trajectoire de temps minimal sur le circuit technique](reports/figures/line_technical.png)

Une trajectoire trouvée est un **minimum local**, vérifié sur un maillage plus fin, sans garantie d'optimum
global. Le temps d'un pilote résulte de sa conduite simulée, jamais d'un coefficient sur le temps du moteur.
Une même graine redonne les mêmes tours.

## Analyser et diagnostiquer

```bash
uv run chrono session touring_race technical cautious --laps 12 --seed 42 -o outputs/cautious
uv run chrono session touring_race technical attacker --laps 12 --seed 42 -o outputs/attacker
uv run chrono analyze outputs/cautious --reference engine --corners
uv run chrono diagnose outputs/cautious --causes
uv run chrono engineer outputs/cautious outputs/attacker --causes -o outputs/report
uv run chrono multicar technical --car touring_race:cautious:42 --car prototype:attacker:7:5 -n 2
```

```text
Référence : le moteur (tour idéal), 1:02.698
Écart moyen : +2.073 s sur 12 tours, dont 2.043 s rattachés à un problème, 0.026 s occasionnels, +0.004 s inexpliqués

- Virage 3 (602,4 m à 852,8 m) : adhérence disponible non exploitée. Adhérence utilisée à la corde plus faible de
  7,6 points ; vitesse minimale plus faible de 2,3 km/h ; vitesse d'entrée plus faible de 2,3 km/h. Perte moyenne
  de 0,289 s par tour face à la référence, relevée sur 12 tours sur 12.
```

![Vitesse et écart cumulé de trois pilotes](reports/figures/phase_03/gap_and_speed.png)

Les diagnostics et le rapport viennent de mesures et de règles, sans modèle de langage. Chaque nombre du rapport
renvoie à sa source. Avec trop peu de tours, la réponse est « preuves insuffisantes ».

## Simuler une course

```bash
uv run chrono race run sprint --events -o outputs/sprint   # 8 voitures, 5 tours
uv run chrono race run full_race -o outputs/race           # 20 voitures, 10 tours, 77 s de calcul
uv run chrono race replay outputs/race                     # refait la course, compare bit pour bit
```

Extrait du classement de `full_race` : 153 tentatives de dépassement, dont 141 réussies, et aucun contact.

| Pos. | Départ | Pilote | Véhicule | Tours | Temps ou écart | Meilleur tour |
| ---: | ---: | --- | --- | ---: | ---: | ---: |
| 1 | 1 | `racer_steady` | `prototype` | 10 | 10 min 26,048 s | 57,058 s |
| 2 | 9 | `racer_steady` | `prototype` | 10 | +2,294 s | 57,645 s |
| 5 | 2 | `racer_bold` | `touring_race` | 10 | +21,029 s | 63,040 s |
| 7 | 17 | `racer_steady` | `prototype` | 10 | +38,296 s | 57,789 s |
| 15 | 19 | `racer_patient` | `touring_race` | 9 | +1 tour | 64,121 s |

Les dépassements sont simulés, jamais tirés au sort. Chaque voiture est un rectangle, et un contrôleur séparé cherche les
chevauchements à chaque pas : un contact serait signalé, jamais caché. L'aspiration est expérimentale. **Une course
simulée ne prédit aucune course réelle.** Détail, format et limites : [docs/RACING.md](docs/RACING.md).

## Revoir une course

Le lecteur montre une course déjà calculée : voitures sur le circuit, classement, télémétrie, événements et dépassements.
Deux courses sont fournies. **[Ouvrir le lecteur en ligne](https://dakarioo.github.io/CHRONO/)**, ou le lancer chez soi avec
[Node.js](https://nodejs.org/) 22.12 ou plus récent, sans Python :

```bash
cd replay
npm install
npm run dev        # puis ouvrir http://localhost:5173/
```

![Course complète dans CHRONO Replay](reports/figures/phase_05/replay.png)

Pour ouvrir sa propre course, préparer son paquet, puis le choisir sur la page d'accueil :

```bash
uv run chrono replay prepare outputs/race -o outputs/race.zip
```

Le lecteur ne simule rien : positions, classement et événements sont ceux du moteur. Entre deux relevés, toutes les
0,1 s, la position est interpolée et la page l'indique. Mode d'emploi : [docs/REPLAY.md](docs/REPLAY.md).

L'apparence du lecteur est provisoire. Quatre identités possibles se comparent, sur la même course et au même instant, dans
**[CHRONO / Identity Lab](https://dakarioo.github.io/CHRONO/identity-lab.html)**. Aucune n'est encore choisie :
[présentation et méthode](docs/IDENTITY_LAB.md).

## Commandes

| Commande | Rôle |
| --- | --- |
| `chrono vehicles`, `chrono tracks`, `chrono drivers` | Lister ce qui est fourni |
| `chrono simulate VÉHICULE CIRCUIT` | Simuler un tour lancé, à partir d'identifiants ou de fichiers |
| `chrono optimize VÉHICULE CIRCUIT` | Chercher une trajectoire plus rapide que l'axe |
| `chrono setup VÉHICULE CIRCUIT` | Chercher l'appui, le rapport final et la répartition de freinage |
| `chrono drive VÉHICULE CIRCUIT PILOTE` | Faire rouler un pilote sur un tour |
| `chrono session VÉHICULE CIRCUIT PILOTE` | Faire rouler un pilote sur plusieurs tours |
| `chrono compare TOUR TOUR...` | Comparer des tours exportés au premier, au meilleur ou au tour médian |
| `chrono sectors CIRCUIT`, `chrono corners CIRCUIT` | Décrire les secteurs et les virages |
| `chrono analyze SESSION` | Statistiques d'une session, par secteur et par virage |
| `chrono diagnose SESSION` | Expliquer les pertes de temps |
| `chrono engineer SESSION...` | Produire le rapport d'ingénieur d'un ou plusieurs pilotes |
| `chrono multicar CIRCUIT --car VÉHICULE:PILOTE` | Faire rouler plusieurs voitures ensemble, sans interaction |
| `chrono race list`, `grid`, `run`, `show`, `replay` | Préparer, simuler, relire et refaire une course |
| `chrono race engineer COURSE NUMÉRO` | Analyser une voiture d'une course, trafic compris |
| `chrono race validate` | Exécuter les scénarios de validation des courses |
| `chrono replay prepare COURSE -o PAQUET` | Préparer une course exportée pour CHRONO Replay |
| `chrono replay check PAQUET --race COURSE` | Comparer un paquet à sa course, valeur par valeur |
| `chrono validate` | Comparer le moteur à douze solutions exactes |
| `chrono benchmark --convergence` | Comparer les véhicules et étudier le maillage |

Un dossier d'export de `optimize` remplace un circuit dans les autres commandes. Les simulations acceptent
`--set mass_kg=900` pour modifier un paramètre, `--grip`, `--air-density`, `--step` et `--physics 1.0.0`
pour revenir au modèle précédent. `chrono COMMANDE --help` donne le détail.

## Ce que le modèle prend en compte

- Puissance selon le régime, rapports de boîte, rendement, limite de motricité.
- Traînée, appui aérodynamique, résistance au roulement.
- Freinage limité par le système, sa répartition ou l'adhérence.
- Transfert de charge entre les essieux et adhérence qui baisse quand la charge augmente.
- Ellipse d'adhérence : freiner ou accélérer en virage réduit l'adhérence latérale disponible.
- Tour lancé : la vitesse à l'arrivée est celle du départ.

## Ce qu'il ignore

La voiture a deux essieux mais ni roues gauche et droite, ni suspension, ni inertie en lacet. La piste est
plate. Il n'y a ni température ou usure des pneus, ni carburant consommé, ni météo. En course, il n'y a ni défense, ni
perte d'appui derrière une voiture, ni arrêt au stand.
[Hypothèses et conséquences](docs/MODEL.md#hypothèses-et-conséquences).

## Documentation

- [Modèle physique et méthode numérique](docs/MODEL.md)
- [Validation : ce qui est vérifié et ce qui ne l'est pas](docs/VALIDATION.md)
- [Véhicules](docs/VEHICLES.md) et [circuits](docs/TRACKS.md) : formats et paramètres
- [Trajectoires et réglages](docs/TRAJECTORIES.md) : méthodes de recherche et contrôles
- [Pilotes virtuels](docs/DRIVERS.md) : paramètres, fonctionnement, reproductibilité
- [Secteurs, virages et comparaison de tours](docs/SECTORS.md)
- [Statistiques des sessions](docs/STATISTICS.md), [diagnostics](docs/DIAGNOSTICS.md) et
  [ingénieur virtuel](docs/ENGINEER.md)
- [Courses](docs/RACING.md) : [grille et départ](docs/GRID.md), [trafic](docs/TRAFFIC.md),
  [aspiration](docs/SLIPSTREAM.md), [dépassements](docs/OVERTAKING.md),
  [classement et événements](docs/CLASSIFICATION.md)
- [Simulation à plusieurs voitures](docs/MULTICAR_ARCHITECTURE.md)
- CHRONO Replay : [mode d'emploi](docs/REPLAY.md), [format des paquets](docs/REPLAY_FORMAT.md),
  [développement et publication](docs/REPLAY_DEVELOPMENT.md)
- Identité visuelle : [les quatre directions](docs/IDENTITY_LAB.md) et
  [appliquer la direction choisie](docs/IDENTITY_MIGRATION.md)
- [Exports et télémétrie](docs/TELEMETRY.md)
- [Architecture](docs/ARCHITECTURE.md)
- Résultats : [moteur](reports/benchmarks/RESULTS.md),
  [trajectoires, réglages, pilotes](reports/benchmarks/phase_02/RESULTS.md),
  [validation externe, performances](reports/benchmarks/phase_03/RESULTS.md),
  [courses](reports/benchmarks/phase_04/RESULTS.md), [lecteur](reports/benchmarks/phase_05/VIEWER.md) et
  [laboratoire d'identités](reports/benchmarks/phase_06a/LAB.md)
- Rapports : [phase 01](reports/PHASE_01_REPORT.md), [phase 02](reports/PHASE_02_REPORT.md),
  [phase 03](reports/PHASE_03_REPORT.md), [phase 04](reports/PHASE_04_REPORT.md),
  [phase 05](reports/PHASE_05_REPORT.md), [phase 06A](reports/PHASE_06A_REPORT.md) et
  [feuille de route](docs/ROADMAP.md)

## Développement

```bash
uv run pytest -n auto --dist loadgroup --cov
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_report_assets.py   # tableaux et figures du moteur
uv run python scripts/driving_study.py         # trajectoires, réglages et pilotes
uv run python scripts/driving_study_report.py  # tableaux lisibles de cette étude
uv run python scripts/race_study.py data       # données de la phase 03, puis « figures »
uv run python scripts/race_effects_study.py races   # courses de la phase 04, voir l'en-tête du script
uv run python scripts/benchmark_phase_04.py cars    # durées des courses, à lancer seul
uv run python scripts/phase_04_report.py            # tableaux lisibles de la phase 04
uv run python scripts/build_demos.py                # courses fournies avec le lecteur
```

Lecteur, dans `replay/` : `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` et `npm run test:e2e`.
