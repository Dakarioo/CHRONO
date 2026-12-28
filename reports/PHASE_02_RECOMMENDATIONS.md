# Recommandations pour la phase 02 : trajectoires, optimisation, pilotes virtuels

Rien de ce document n'est implémenté. L'ordre proposé suit les dépendances : chaque étape s'appuie sur la
précédente et se vérifie seule.

## Point de départ

Le moteur sait répondre à une question : « pour cette ligne et cette voiture, quel est le tour le plus
rapide ? ». La phase 02 doit faire varier la ligne, puis la façon de la suivre. Trois limites de la
phase 01 la concernent directement :

1. la voiture suit l'axe de la piste ;
2. la courbure d'un circuit défini par points est trop sensible au bruit ;
3. l'adhérence ne dépend pas de la charge, ce qui fausserait l'arbitrage entre appui et traînée.

## Étape 1. Corriger ce qui fausserait l'optimisation

Un optimiseur exploite les défauts d'un modèle. Ces corrections passent donc en premier.

| Travail | Critère de réussite |
| --- | --- |
| Adhérence décroissante avec la charge (`tire_load_sensitivity`, déjà réservé) | Une sensibilité nulle redonne exactement le modèle 1.0 |
| Transfert de charge longitudinal, limites par essieu | Solution exacte d'un freinage et d'une accélération avec transfert |
| Reconstruction régularisée de la courbure à partir de points | Moins de 0,3 % d'écart sur `fast` avec 5 cm de bruit, contre 4 à 5 % aujourd'hui |

Prévoir la version 2.0.0 du modèle physique et de nouveaux tours de référence.

## Étape 2. Représenter une trajectoire

- Décrire la piste par son axe et deux largeurs, à gauche et à droite. `width_m` existe déjà.
- Décrire une trajectoire par son décalage latéral `n(s)`, avec une spline périodique de 50 à 200
  paramètres. La fermeture du tour devient automatique.
- Rendre à `simulate_lap` un objet conforme à `Centerline` : le solveur n'a pas à changer.

Critère : un décalage constant sur l'ovale donne une longueur et un rayon connus exactement.

## Étape 3. Optimiser la trajectoire

Procéder par difficulté croissante, chaque méthode servant de référence à la suivante.

1. **Courbure minimale.** Problème quadratique, rapide et sans minimum local. Donne une bonne ligne
   initiale.
2. **Temps minimal, avec le solveur actuel dans la boucle.** Partir de la solution précédente et utiliser
   un pas de 2 m.
3. **Contrôle optimal direct**, seulement si la deuxième méthode montre ses limites. Cela ajouterait une
   dépendance lourde.

Critères : sur un virage isolé à 90°, retrouver la trajectoire extérieur, corde, extérieur, dont le rayon
maximal se calcule à la main ; ne jamais être plus lent que l'axe ; obtenir le même temps depuis
plusieurs points de départ.

**Performance.** Avec 100 paramètres et des différences finies, une itération demande une centaine de
tours, soit environ 6 s pour `fast` au pas de 2 m (0,056 s par tour, mesuré). C'est viable pour commencer. Mesurer avant
d'introduire Numba ou une différentiation automatique.

## Étape 4. Optimiser les réglages

Optimiser d'abord peu de paramètres : appui et traînée liés par une polaire, rapport final, répartition
de freinage. `with_overrides` fournit déjà l'interface. Sans la polaire, l'optimiseur choisirait toujours
l'appui maximal sans en payer la traînée.

## Étape 5. Pilotes virtuels

Un pilote ne doit pas être un simple coefficient sur le temps. Il suit une trajectoire avec ses limites,
et le temps en découle. Partir de `replay_lap`, qui est déjà une conduite pas à pas.

| Paramètre du pilote | Effet |
| --- | --- |
| Marge d'adhérence utilisée | Régularité contre vitesse |
| Point de freinage et sa dispersion | Erreurs, tours irréguliers |
| Temps de réaction et progressivité | Transitions entre freinage et accélération |
| Précision latérale | Écart à la trajectoire visée |

Exigences : une graine aléatoire explicite dans les paramètres, donc des tours reproductibles ; un pilote
parfait qui retrouve le temps du moteur ; des distributions de temps publiées, pas seulement une moyenne.

Commencer par des règles explicites et lisibles. L'apprentissage par renforcement n'apporterait rien avant
que cette base serve de référence.

## Étape 6. Première validation externe

Chercher une télémétrie publique dont la licence autorise l'usage, avec une voiture aux caractéristiques
connues. Calibrer sur une partie des tours, évaluer sur les autres, et publier l'erreur même si elle est
mauvaise. C'est ce qui permettra de parler de réalisme.

## À éviter en phase 02

- Ajouter une interface avant que les formats de trajectoire soient stables.
- Ajouter température et usure des pneus avant la sensibilité à la charge.
- Faire courir plusieurs voitures avant d'avoir un pilote crédible.
