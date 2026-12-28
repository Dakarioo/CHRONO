# CHRONO

[![CI](https://github.com/Dakarioo/CHRONO/actions/workflows/ci.yml/badge.svg)](https://github.com/Dakarioo/CHRONO/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)

CHRONO est un moteur Python de simulation de tours de circuit. À partir d'un véhicule et d'un tracé, il
calcule le profil de vitesse le plus rapide permis par les limites physiques du modèle, le temps au tour
et une télémétrie complète.

**CHRONO est un moteur expérimental.** Ce n'est pas un simulateur professionnel certifié. Les véhicules
et les circuits fournis sont fictifs, et aucun résultat n'a été comparé à des mesures réelles. Les temps
servent à comparer des configurations entre elles.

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
Temps au tour            0:55.771 (55.771 s)
Vitesse moyenne          128.3 km/h
Vitesse min. / max.      60.0 / 270.4 km/h
Accélération / freinage  12.11 / 41.73 m/s²
```

En Python :

```python
from chrono import load_track, load_vehicle, simulate_lap

result = simulate_lap(load_vehicle("prototype"), load_track("technical"))
print(result.lap_time_s)
print(result.telemetry["speed_mps"].max())
result.export("outputs/session_001")
```

Le dossier contient `telemetry.csv` (19 colonnes, un point tous les 0,5 m) et `summary.json`.

## Commandes

| Commande | Rôle |
| --- | --- |
| `chrono vehicles`, `chrono tracks` | Lister les véhicules et circuits fournis |
| `chrono simulate VÉHICULE CIRCUIT` | Simuler un tour lancé, à partir d'identifiants ou de fichiers |
| `chrono validate` | Comparer le moteur à neuf solutions exactes |
| `chrono benchmark --convergence` | Comparer les véhicules et étudier le maillage |

`simulate` accepte `--set mass_kg=900` pour modifier un paramètre, `--grip`, `--air-density`, `--step`,
`--json` et `--replay`. `chrono simulate --help` donne le détail.

## Ce que le modèle prend en compte

- Puissance selon le régime, rapports de boîte, rendement, limite de motricité.
- Traînée, appui aérodynamique, résistance au roulement.
- Freinage limité par le système ou par l'adhérence.
- Ellipse d'adhérence : freiner ou accélérer en virage réduit l'adhérence latérale disponible.
- Tour lancé : la vitesse à l'arrivée est celle du départ.

## Ce qu'il ignore

Le véhicule est un point qui suit l'axe d'une piste plate, conduit sans erreur. Il n'y a ni trajectoire
de course, ni suspension, ni transfert de charge, ni température des pneus, ni météo, ni autre voiture.
L'adhérence ne dépend pas de la charge, ce qui avantage les voitures à fort appui.
[Hypothèses et conséquences](docs/MODEL.md#hypothèses-et-conséquences).

## Documentation

- [Modèle physique et méthode numérique](docs/MODEL.md)
- [Validation : ce qui est vérifié et ce qui ne l'est pas](docs/VALIDATION.md)
- [Véhicules](docs/VEHICLES.md) et [circuits](docs/TRACKS.md) : formats et paramètres
- [Exports et télémétrie](docs/TELEMETRY.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Résultats des benchmarks](reports/benchmarks/RESULTS.md)
- [Rapport de la phase 01](reports/PHASE_01_REPORT.md) et [feuille de route](docs/ROADMAP.md)

## Développement

```bash
uv run pytest -n auto --cov
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/build_report_assets.py   # tableaux et figures de reports/
```
