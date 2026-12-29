# Développer CHRONO Replay

Le lecteur est dans [replay/](../replay). Il est **indépendant du paquet Python** : il ne lit que des
[paquets de relecture](REPLAY_FORMAT.md), et `chrono` n'importe rien de lui. Aucun calcul scientifique n'est refait en
TypeScript.

```text
moteur (chrono.racing) -> export d'une course -> chrono.replay -> paquet -> replay/ (navigateur)
```

## Commandes

À lancer dans `replay/`. Node.js 22.12 suffit pour lancer et construire le lecteur. Les tests demandent une version récente
de la branche 22, 24 ou 26 (22.22, 24.15 ou 26.0 au moins).

| Commande | Effet |
| --- | --- |
| `npm install` | Installer. `npm ci` reprend exactement les versions du dépôt |
| `npm run dev` | Page locale, rechargée à chaque modification |
| `npm run build` | Contrôle des types, puis site complet dans `replay/dist/` |
| `npm run preview` | Servir ce site construit |
| `npm run lint`, `npm run format` | Contrôler, corriger la mise en forme (Biome) |
| `npm run typecheck` | Contrôler les types |
| `npm test`, `npm run test:coverage` | Tests unitaires et de composants |
| `npm run test:e2e` | Parcours dans de vrais navigateurs |
| `npm run benchmark` | Mesures de vitesse et de mémoire, sur le site construit |
| `npm run benchmark:lab`, `npm run measure:lab` | Vitesse, puis tailles et contrastes d'[Identity Lab](IDENTITY_LAB.md) |

Avant le premier `test:e2e` ou `benchmark` : `npx playwright install chromium firefox webkit`.

## Organisation

| Dossier de `replay/src/` | Rôle |
| --- | --- |
| `data/` | Lire un paquet, le valider, donner accès aux tables. Ne connaît pas React |
| `playback/` | L'horloge, unique, et les raccourcis clavier |
| `rendering/` | Repère du circuit, position à un instant, caméra, dessin sur deux canevas |
| `components/`, `events/`, `telemetry/` | Panneaux |
| `app/` | Écrans, état de l'interface, styles |
| `identity-lab/` | Seconde page, `identity-lab.html` : quatre directions visuelles. Le lecteur n'en importe rien |
| `tests/` | Tests unitaires et de composants. Les parcours sont dans `replay/tests/e2e/` |

**Une seule horloge.** `Clock` vit hors de React. La carte, le classement et la télémétrie la lisent : ils ne peuvent pas
se décaler. Elle attend quand une tranche de positions n'est pas encore lue.

**Deux canevas.** Le circuit n'est redessiné que si la vue change. Les voitures le sont à chaque image, sans passer par
React. Les panneaux ne se mettent à jour que lorsqu'une valeur affichée change.

**Bibliothèques.** React, uPlot (courbes) et fflate (archives et gzip). La page du lecteur fait 378 ko, 127 ko compressés.

**Zones sensibles.** `data/codec.ts` et `rendering/pose.ts` : une erreur y déplace des voitures sans rien casser de
visible. Les tests de fidélité les protègent.

## Du circuit à l'écran

Repère du moteur : X vers la droite, Y **vers le haut**, en mètres. Celui de l'écran : Y vers le bas, en pixels. La caméra
(`rendering/camera.ts`) est un point `(cx, cy)` du circuit et une échelle `s` en pixels par mètre, la même sur les deux axes :

```text
px = largeur / 2 + (x - cx) × s
py = hauteur / 2 - (y - cy) × s
```

Une voiture de cap θ est tournée de -θ à l'écran. Rien d'autre n'est appliqué : ni déformation, ni décalage pour écarter
des voitures qui se recouvrent.

**Tolérance.** À un relevé, la position dessinée est celle du moteur à 0,5 mm près, l'arrondi du paquet. Un test compare
toutes les positions, un autre cherche les voitures dans les pixels de l'image.

## Interpolation

Entre deux relevés, une voiture avance le long de l'axe. Sa vitesse passe régulièrement d'une valeur enregistrée à la
suivante, son écart à l'axe aussi. `scripts/replay_interpolation_study.py` compare ce calcul à des courses enregistrées
tous les centièmes de seconde :

| Méthode | Erreur maximale |
| --- | ---: |
| Avec les vitesses enregistrées (retenue) | 1,1 cm |
| À vitesse constante le long de l'axe | 4,3 cm |

Erreur de cap : 0,31° au plus. La carte affiche « positions interpolées » entre deux relevés, et rien n'est jamais
extrapolé.

## Tests

| Niveau | Ce qu'il vérifie |
| --- | --- |
| `tests/unit/test_replay_codec.py`, `tests/integration/test_replay.py` | Le paquet redonne chaque valeur de l'export ; paquets abîmés refusés |
| `replay/src/tests/fidelity.test.ts` | Ce que le lecteur calcule et affiche, contre les **fichiers bruts du moteur** |
| `replay/src/tests/lab*.ts*` | Identity Lab : mêmes valeurs dans les douze compositions, jetons, contrastes, numéros sur la carte |
| Autres tests de `replay/src/tests/` | Lecture, erreurs, horloge, mouvement, événements, écrans |
| `replay/tests/e2e/` | Parcours complet, import, clavier, tailles d'écran, accessibilité (axe) |

Les parcours échouent aussi sur un message d'erreur de la console, une requête en échec ou une requête vers un autre
site.

Le dépôt contient une petite course de test (`replay/tests/fixtures/incidents`) avec un non-partant, un abandon et des
attardés. Pour comparer aussi les deux démonstrations, en entier :

```bash
uv run chrono race run sprint -o outputs/phase_06a/sprint
uv run chrono race run full_race -o outputs/phase_06a/full_race      # environ 80 s
cd replay
CHRONO_RACES=../outputs/phase_06a npm test
```

Sous PowerShell, écrire d'abord `$env:CHRONO_RACES = "../outputs/phase_06a"`.

## Refaire les données

| Données | Commande, depuis la racine |
| --- | --- |
| Démonstrations (`replay/public/demos`), environ 90 s | `uv run python scripts/build_demos.py` |
| Une seule, depuis une course déjà exportée | `uv run python scripts/build_demos.py sprint --from outputs/phase_06a` |
| Étude de l'interpolation | `uv run python scripts/replay_interpolation_study.py` |
| Mesures (`reports/benchmarks/phase_05`) | `cd replay && npm run build && npm run benchmark`, rien d'autre ne tournant |
| Mesures d'Identity Lab (`reports/benchmarks/phase_06a`) | `cd replay && npm run build && npm run benchmark:lab && npm run measure:lab`, rien d'autre ne tournant |

Course de test :

```bash
uv run chrono race run examples/races/incidents.yaml -o outputs/incidents --positions csv.gz
uv run chrono replay prepare outputs/incidents -o replay/tests/fixtures/incidents/package
# copier ensuite le contenu de outputs/incidents dans replay/tests/fixtures/incidents/race
```

Refaire une démonstration sur la même machine donne les mêmes octets, sauf le numéro de version de CHRONO. Une autre
machine peut donner une course très légèrement différente : voir [RACING.md](RACING.md#reproductibilité).

Pour ajouter une course fournie : ajouter son nom et une phrase à `RACES` dans
[build_demos.py](../scripts/build_demos.py), puis relancer le script. La page d'accueil lit `demos/index.json`.

## Publier sur GitHub Pages

Le site est un dossier de fichiers statiques. Il fonctionne sans serveur Python et dans n'importe quel sous-dossier,
car ses chemins sont relatifs. `CHRONO_BASE` fixe un chemin absolu si besoin : le workflow utilise `/CHRONO/`, l'adresse
de GitHub Pages pour ce dépôt.

[replay.yml](../.github/workflows/replay.yml) contrôle le lecteur à chaque modification de `replay/`, puis publie sur
<https://dakarioo.github.io/CHRONO/> le site qui vient d'être testé, avec Identity Lab à l'adresse `identity-lab.html`. Une
erreur de test empêche la publication.
`npm run test:e2e` essaie cette même configuration chez soi : il construit le site avec `CHRONO_BASE=/CHRONO/` et le sert
depuis `/CHRONO/`.

GitHub Pages est activé sur ce dépôt depuis le 29 décembre 2026. Sur une copie du dépôt, l'activer **une fois** :

1. Sur GitHub, ouvrir *Settings*, puis *Pages*.
2. Dans *Build and deployment*, choisir la source *GitHub Actions*.
3. Remplacer `/CHRONO/` par le nom de la copie dans `replay/playwright.config.ts`.
4. Dans l'onglet *Actions*, ouvrir « Replay » et choisir *Run workflow*.

Pour retirer le site : *Settings*, *Pages*, puis *Unpublish site*.

Le site ne contient ni secret, ni traceur, ni appel à un service extérieur.

## Si quelque chose bloque

- **`test:e2e` ne démarre pas** : fermer un `npm run preview` resté ouvert, Vite n'accepte qu'un serveur par projet.
- **Vitest annonce « failed to find the current suite » sous Windows** : le dossier courant commence par `c:` en minuscule.
  `npm test` corrige ce cas ; ne pas appeler `npx vitest` directement.
- **Les empreintes ne sont pas contrôlées** : un navigateur ne les calcule que sur `localhost` ou en HTTPS. La page
  l'indique dans le résumé et contrôle quand même les tailles.
