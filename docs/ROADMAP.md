# Feuille de route

## Fait

| Sujet | Phase |
| --- | --- |
| Moteur de tour, circuits, véhicules, télémétrie, validation numérique | 01 |
| Lissage des circuits définis par des points bruités | 02 |
| Sensibilité à la charge et transfert de charge longitudinal | 02 |
| Trajectoires dans la largeur de la piste, recherche de réglages | 02 |
| Pilotes virtuels, sessions, comparaison de deux tours | 02 |
| Secteurs et virages, comparaison de plusieurs tours, statistiques des sessions | 03 |
| Diagnostics, simulations contrefactuelles, rapport d'ingénieur | 03 |
| Première comparaison à une télémétrie réelle : 1 critère sur 6 respecté | 03 |
| Plusieurs voitures sur une horloge commune, sans interaction | 03 |
| Dérive lente du rythme des pilotes, quatre pilotes de course | 04 |
| Grille, départ arrêté, trafic, détection des contacts | 04 |
| Aspiration (expérimentale), dépassements par l'intérieur | 04 |
| Classement, arrivée, abandons, journal d'événements, relecture d'une course | 04 |
| Effet du trafic dans les diagnostics | 04 |
| Paquets de relecture, comparés à la course valeur par valeur | 05 |
| CHRONO Replay : circuit, voitures, classement, télémétrie, événements, dépassements, résultats | 05 |
| Exports : numéro du virage d'une tentative, tours de retard à l'arrivée | 06A |
| Identity Lab : quatre directions visuelles comparées sur la même course, aucune choisie | 06A |

## À venir

Rien de ce qui suit n'est implémenté. Prochaine étape : choisir une direction, puis l'appliquer, voir
[PHASE_06B_PREPARATION.md](../reports/PHASE_06B_PREPARATION.md). Le détail des autres pistes est dans
[PHASE_06_RECOMMENDATIONS.md](../reports/PHASE_06_RECOMMENDATIONS.md).

| Sujet | Intérêt |
| --- | --- |
| Identité visuelle du lecteur, à partir d'une des [quatre directions](IDENTITY_LAB.md) | Apparence actuelle provisoire |
| Usure des pneus, carburant, arrêts, stratégie | Des courses qui évoluent |
| Défense, dépassement par l'extérieur, perte d'appui derrière une voiture | Interactions plus fidèles |
| Course sur une trajectoire optimisée | Les courses suivent l'axe du circuit |
| Calage de l'aspiration et du trafic sur des mesures | Coefficients choisis à la main |
| Relief et dévers | Hypothèse réfutée par la [comparaison aux mesures](VALIDATION.md#où-sont-les-écarts) |
| Inertie en lacet et vitesse de braquage | Donner une limite physique à la finesse des lignes |
| Transfert de charge latéral | Équilibre de la voiture en virage |
| Inertie en rotation et durée des changements de rapport | Accélérations réalistes |
| Vue 3D | Phases ultérieures, à partir des mêmes paquets |
