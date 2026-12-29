# Faire d'une direction l'identité de CHRONO Replay

Guide technique pour la personne qui appliquera la direction choisie dans [Identity Lab](IDENTITY_LAB.md). **Rien de ce
document n'est fait** : CHRONO Replay garde son apparence provisoire. Le déroulement du travail est dans
[PHASE_06B_PREPARATION.md](../reports/PHASE_06B_PREPARATION.md).

## Principe

Le lecteur et le laboratoire utilisent déjà les mêmes couches basses. La migration ne touche qu'au dessin.

| Couche | Fichiers de `replay/src/` | Migration |
| --- | --- | --- |
| Données | `data/` | Ne pas toucher |
| Horloge, raccourcis | `playback/` | Ne pas toucher |
| Position des voitures, caméra | `rendering/pose.ts`, `rendering/frame.ts`, `rendering/camera.ts` | Ne pas toucher |
| Dessin de la carte | `rendering/renderer.ts`, `rendering/theme.ts` | Remplacer le dessin, garder les commandes |
| Panneaux | `components/`, `events/`, `telemetry/` | Garder le comportement, refaire la mise en page |
| Styles | `app/styles.css` | Remplacer |

Ne pas faire l'inverse, c'est-à-dire agrandir le laboratoire jusqu'à en faire le lecteur : il ne sait ni ouvrir une course,
ni expliquer une erreur, ni comparer deux voitures.

## Où prendre les éléments

Un dossier par direction dans `replay/src/identity-lab/` : `wall`, `timing`, `plate`, `poster`.

| Fichier | Contenu | Réutilisable tel quel |
| --- | --- | --- |
| `tokens.css` | Les 53 variables et les polices | Oui |
| `icons.ts` | Les 19 signes | Oui |
| `painter.ts` | Le dessin de la carte | Oui, avec `kit/plotter.ts`, `kit/shapes.ts` et `kit/CircuitMap.tsx` |
| `<direction>.css` | Mise en page et composants | En partie : elle suppose les trois écrans du laboratoire |
| `Stage.tsx` | Les trois écrans | Comme modèle |
| `Duel`, `Scales`, `Figures`, `Plots` | Figures propres à la direction | Oui |

De `kit/`, garder aussi `Tags`, qui place les numéros sans les cacher, `Scroller` et `Trace`.

## Couleurs et styles

### Variables du lecteur

| `app/styles.css` | Jeton |
| --- | --- |
| `--plane` | `--surface` |
| `--surface`, `--raised` | `--surface-raised`, `--surface-sunken` |
| `--line` | `--line` |
| `--text`, `--muted` | `--text`, `--text-muted` |
| `--accent` | `--accent` ; `--select` pour ce qui est choisi |
| `--up`, `--down` | `--success`, `--failure` |
| `--danger` | `--error` |

### Couleurs écrites dans le code

Quatre fichiers ne lisent aucune variable. Les faire passer par `readTokens`, comme les cartes du laboratoire :

| Fichier | Aujourd'hui | Jetons |
| --- | --- | --- |
| `rendering/theme.ts` | 11 couleurs de carte, 3 modèles | `--road`, `--road-edge`, `--select`, `--attack`, `--model-1` à `--model-3`, `--on-model` |
| `telemetry/Chart.tsx` | Axes, grille | `--text-muted`, `--chart-grid`, `--chart-line`, `--chart-second`, `--chart-width` |
| `telemetry/EventStrip.tsx` | 5 types d'événements | `--success`, `--failure`, `--attack`, `--error`, `--text` |
| `telemetry/StateStrip.tsx` | 5 états | Voir ci-dessous |

Deux défauts de l'apparence actuelle à corriger au passage :

- L'attaque est ambre sur la carte et rose dans la bande des états. `--attack` doit servir aux deux.
- Les lignes 312, 941 et 957 de `app/styles.css` contiennent `auto-fitAll`, une valeur qui n'existe pas. Le navigateur
  l'ignore, et trois grilles restent sur une seule colonne : les courses de l'accueil, les chiffres et les colonnes des
  résultats. Il faut `auto-fit`.

### Jetons à ajouter

Le laboratoire n'a pas eu besoin de ces trois informations. Les définir avant de commencer les panneaux :

1. **Voiture comparée** : une seconde couleur de sélection, distincte de la première sans la teinte seule.
2. **Bande des états** : libre, derrière une voiture, retenue, attaque, départ ou retour. Quatre directions sur quatre ont
   déjà une forme ou un mot par état ; une bande continue demande des valeurs de gris ou des motifs.
3. **Voiture hors course**, sur la carte et dans le classement.

## Fonctions que le laboratoire n'a pas

Chacune doit exister après la migration. C'est la liste à cocher.

| Fonction du lecteur | Fichier | Point d'attention |
| --- | --- | --- |
| Accueil, courses fournies, ouverture d'un paquet ou d'un dossier | `app/Home.tsx` | À composer : aucun modèle dans le laboratoire |
| Messages d'erreur, contrôles du paquet | `app/App.tsx`, `app/Summary.tsx` | Jeton `--error`, jamais la couleur seule |
| Zoom, déplacement et suivi sur la carte | `components/MapView.tsx`, `rendering/renderer.ts` | `Plotter` ne sait que montrer tout le circuit ou suivre des voitures |
| Calques : axe, secteurs, virages, grille | `rendering/renderer.ts` | À ajouter à `Painter` |
| Comparaison de deux voitures | `components/CarPanel.tsx`, `telemetry/` | Jeton à ajouter |
| Accélération, écart, situation au fil du temps | `telemetry/TelemetryPanel.tsx` | uPlot, à colorer avec les jetons |
| Journal filtré par voiture et par type | `events/EventLog.tsx` | Les compositions n'ont qu'un journal court |
| Liste de toutes les tentatives | `events/Overtakes.tsx` | Le laboratoire a une liste à choix |
| Moments comparés | `components/Moments.tsx` | Quatre tableaux côte à côte |
| Tours terminés | `components/CarPanel.tsx` | Tableau long |
| Non-partants dans le classement de l'instant | `components/Leaderboard.tsx` | Le laboratoire ne les liste que dans les résultats |
| `&mesures` | `components/Performance.tsx` | Les mesures de vitesse en dépendent |

## Ce que chaque direction laisse à résoudre

| Direction | À résoudre avant de l'étendre |
| --- | --- |
| Mur des stands | L'accueil et les résultats : un visiteur doit entrer sans connaître l'outil |
| Chronométrie | Une courbe de vitesse dans son langage ; une carte plus grande quand on zoome ; un classement entier sur un petit portable |
| Planche technique | Les cotes et les lettres pendant un zoom ou un déplacement ; un signe simple pour la vignette et le favicon |
| Affiche de Grand Prix | Des courbes à deux voitures, des tableaux longs sans aplats, une mention « Course simulée » plus visible |

## Mouvement, polices, page

- **Mouvement.** Utiliser `--motion-fast`, `--motion-enter` et `--motion-ease`. Reprendre la règle
  `prefers-reduced-motion` de `lab.css`. Ne jamais animer une position, un chrono ou l'arrivée d'une valeur.
- **Polices.** Ne livrer que celles de la direction choisie. Garder leur notice de licence dans `public/`. Dans les `@font-face`,
  garder les polices de repli, et redessiner les canevas quand les polices sont prêtes, comme `CircuitMap`.
- **Page.** Mettre à jour `color-scheme` dans `index.html` : trois directions sur quatre sont claires. Refaire `favicon.svg`
  et les images de `docs/REPLAY.md`.
- **Textes.** Retirer « apparence provisoire » de `docs/REPLAY.md`, `README.md` et du premier commentaire des styles.

## Le laboratoire après le choix

Le garder en ligne pendant la migration, comme référence. Ensuite, deux possibilités :

- **Le garder** comme trace de la démarche, avec la date et le choix écrits dans son aide. Il coûte 1,3 ko au lecteur et environ
  210 ko de polices, chargées seulement par ceux qui l'ouvrent.
- **Le retirer** : supprimer `identity-lab.html`, `src/identity-lab/`, son entrée dans `vite.config.ts`, ses tests, ses deux scripts
  et ses liens. Déplacer d'abord la direction choisie dans `src/identity/`.

Dans les deux cas, le lecteur ne doit rien importer de `src/identity-lab/`.

## Ce qui protège la migration

| Test | Ce qu'il garantit | À adapter |
| --- | --- | --- |
| `src/tests/fidelity.test.ts`, `data.test.ts`, `motion.test.ts`, `clock.test.ts` | Valeurs et positions du moteur | Non. S'ils échouent, la migration a touché aux données |
| `src/tests/app.test.tsx` | Panneaux, par rôles et textes | Un peu, si un libellé change |
| `tests/e2e/viewer.spec.ts`, `journey.spec.ts` | Parcours, clavier, tailles d'écran, axe, voitures cherchées dans les pixels | Les couleurs cherchées dans l'image |
| `src/tests/lab.test.ts` | Jetons complets, contrastes, aucune couleur hors des jetons, numéros dans la carte | À faire porter aussi sur les fichiers du lecteur |
| `tests/e2e/lab.spec.ts` | Rien de coupé, rien de caché, à plusieurs instants et largeurs | À faire porter aussi sur le lecteur |

Le dernier point compte : dans le laboratoire, une capture à un seul instant cachait des défauts qui n'apparaissent qu'au
départ, après dix minutes ou aux arrivées.
