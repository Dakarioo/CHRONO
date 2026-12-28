# Rapport de la phase 04 : moteur de compétition

29 décembre 2026. CHRONO 0.4.0, modèle physique 2.0.0, modèle de pilote 1.2.0, modèle de course 1.0.0.

## 1. Résumé exécutif

CHRONO sait maintenant courir : grille, départ arrêté, trafic, aspiration, dépassements, classement, journal et exports.
**L'objectif est atteint : 20 voitures, 10 tours, aucun contact, le même résultat à chaque calcul.**

- **Aucun chevauchement** sur 127 courses différentes, dont 19 de 20 voitures sur 10 tours. Un contrôleur sans pouvoir sur
  les voitures les surveille à chaque pas de 0,01 s.
- **Dépassements simulés.** Aucun tirage au sort. Un pilote à la prévision volontairement fausse attaque, et échoue.
- **Aspiration dans l'équation du mouvement.** 0,008 % d'écart au plus avec la solution exacte.
- **Vitesse.** 77 s de calcul pour 690 s de course à 20 voitures, sur un seul cœur.
- **Phase 03 conservée.** 36 sessions rejouées, identiques bit pour bit. Un défaut des tours enchaînés est corrigé.
- **Réalisme non validé.** Le moteur reste **6,90 % trop rapide** sur la seule voiture réelle comparée. Aucune course
  réelle n'a servi de comparaison, et doubler est trop facile.
- **Tests.** 1 447 tests passent, avec 97,42 % de couverture.

**Verdict : VALIDÉ AVEC RÉSERVES** (§ 29).

## 2. Audit initial

Fait avant toute modification, sur le commit `e8ef350` : dépôt propre et synchronisé avec `origin/main`, 1 147 tests
réussis en 111 s, Ruff et mypy sans erreur. Ces chiffres sont ceux du rapport de phase 03.

Des traces de la version 0.3.0 ont été enregistrées depuis une copie propre : 36 sessions et trois simulations à plusieurs
voitures. Un export écrit par cette version est entré dans les tests de compatibilité.

L'audit a trouvé un défaut de la phase 03 : à partir du troisième tour enchaîné, la ligne d'un pilote sautait jusqu'à 0,8 m
d'un pas à l'autre. Invisible pour une voiture seule, ce saut aurait pu mettre deux voitures en contact.

## 3. Architecture finale

`chrono.racing` ajoute 21 modules au-dessus de `chrono.multicar`. Le solveur et la physique ne sont pas dupliqués.

| Étape demandée | Module |
| --- | --- |
| État de chaque voiture, observation | `observation.py`, lue une fois par instant |
| Décision | `tactics.py`, avec les lois de `traffic.py` et `overtaking.py` |
| Commandes et dynamique | `car.py` : `RacingCar` hérite de `DrivenCar` |
| Contraintes | `traffic.py` limite l'accélération, `monitor.py` contrôle |
| Classement et journal | `classification.py`, `events.py` |
| Enregistrement | `control.py`, `results.py`, `export.py` |

Le classement ne reçoit que des distances, des tours et des instants. `MultiCarSimulation(..., interactions=...)` est le seul
point de contact. Sans lui, seule la correction du § 2 change la simulation de la phase 03. Aucune dépendance n'a été ajoutée. Détails :
[RACING.md](../docs/RACING.md#architecture).

## 4. Modèle de dispersion

Un processus autorégressif borné déplace lentement l'adhérence visée par le pilote. Il est continu, ne s'accumule pas et vaut
zéro pour les quatre pilotes historiques. Quatre profils de course s'ajoutent. Mesure sur 60 tours, trois voitures et trois
circuits, sans trafic :

| Pilote | Écart type des tours | Étendue | Corrélation entre deux tours |
| --- | ---: | ---: | ---: |
| `racer_steady` | 0,65 % | 0,49 à 0,98 % | 0,86 |
| `racer_bold` | 0,66 % | 0,45 à 1,10 % | 0,70 |
| `racer_patient` | 0,86 % | 0,64 à 1,24 % | 0,90 |
| `racer_rookie` | 1,14 % | 0,81 à 1,73 % | 0,70 |

Les deux pilotes réels de la phase 03 sont entre 0,70 et 1,15 %. C'est le même ordre de grandeur, pas un calage.

**Conséquence sur les statistiques.** Ces tours se ressemblent. Un intervalle de confiance à 95 % ne contenait la vraie
moyenne que 38 à 71 fois sur 100 si on les traite comme indépendants. En groupant les tours, il atteint 88 à 94 fois à 50 tours, mais seulement 62 à 83 fois à
12 tours. Chaque analyse concernée porte un avertissement ([STATISTICS.md](../docs/STATISTICS.md#dépendance-entre-les-tours)).

## 5. Grille de départ

Une ou deux colonnes, 8 m entre deux positions, ordre choisi ou celui des inscriptions, non-partants possibles. Les distances
sont calculées entre les vrais rectangles. Une grille impossible est refusée, jamais corrigée : piste trop étroite, bord
dépassé, voitures à moins de 0,5 m. Grilles de 2 à 20 voitures essayées sur les trois circuits et sur des circuits tirés au
hasard. Voir [GRID.md](../docs/GRID.md).

## 6. Départ arrêté

| Contrôle | Résultat |
| --- | --- |
| Pilote parfait face à la solution exacte | +0,21 % sur le temps de la première ligne droite |
| Réactions de 20 pilotes | 0,16 à 0,36 s, aucune anticipation |
| Vitesse sur la grille | 0 |
| Dépassement des limites d'accélération | 0 m/s² |
| Contact au départ | Aucun, 0,67 m au plus près |

La réaction ne dépend que de la graine et du numéro de la voiture. L'embrayage et le patinage n'existent pas.

## 7. Boucle d'interactions

À chaque pas : lire toutes les voitures, décider à partir de cette seule lecture, puis avancer. Les décisions tactiques sont
prises toutes les 0,1 s, l'accélération à chaque pas.

| Contrôle | Résultat |
| --- | --- |
| Même course, deux calculs | Identique bit pour bit |
| Autre ordre d'inscription | Identique bit pour bit |
| Voiture sans voisin, ou sans interactions | Le tour qu'elle ferait seule, bit pour bit |
| Circuit renommé | Même course |

**La fréquence des décisions change la course.** Neuf courses refaites avec des décisions toutes les 0,01 à 0,5 s : aucun
contact, mais 3 à 8 places échangées par course. Ce sont d'autres courses, aussi valables, pas une erreur qui diminue avec
le pas.

## 8. Géométrie des véhicules

Chaque voiture est un rectangle de 3,90 à 4,80 m de long, orienté selon son déplacement. Deux rectangles sont comparés par
le théorème de l'axe séparateur, et le mouvement entre deux pas est balayé. Le calcul est vérifié contre un échantillonnage
direct des rectangles, sur des cas tirés au hasard. Les dimensions ne changent ni un tour, ni un identifiant.

## 9. Gestion du trafic

Le pilote vise la place que la voiture de devant occupait `h` secondes plus tôt. Une seconde limite lui garde toujours la
distance d'un freinage. Aucune des deux ne donne une accélération que la voiture n'a pas.

| Courses | Contacts | Plus petite distance | Freinages de sécurité |
| --- | ---: | ---: | ---: |
| 18 courses, 20 voitures, 10 tours, ordre de départ le plus difficile | 0 | 0,40 m | 6 |
| 63 courses, 8 voitures, 4 tours, sept réglages de pas et de décision | 0 | 0,53 m | 0 |
| 54 courses, 8 voitures, 4 tours, six réglages d'aspiration | 0 | 0,53 m | 0 |
| `full_race` | 0 | 0,35 m | 0 |

Neuf courses figurent dans deux lignes. Un pilote rendu aveugle provoque bien un contact, et ce contact est signalé : le
contrôleur ne masque rien. L'absence de contact est **constatée**, elle n'est pas démontrée. Voir
[TRAFFIC.md](../docs/TRAFFIC.md).

## 10. Modèle d'aspiration

La traînée est réduite de 30 % au plus jusqu'à 5 m, et de rien au-delà de 60 m, sans saut. **Ces valeurs sont des hypothèses
non calées.**

| | `touring_race`, après 2 500 m de ligne droite |
| --- | ---: |
| À 5 m | +27,5 km/h, 1,86 s gagnées |
| À 30 m | +14,7 km/h |
| À 60 m | 0 |
| À 5 m, décalée d'une demi-largeur | +12,8 km/h |
| À 5 m, puissance × 0,7 ou × 1,3 | +26,1 ou +2,1 km/h |
| À 5 m, traînée × 0,7 ou × 1,3 | 0 ou +30,8 km/h |

C'est l'effet le plus grand possible, pour une voiture qui garderait cette place sur toute la ligne droite. Les gains presque
nuls viennent du régime maximal, atteint sans aide.

**En course, l'effet se perd dans le hasard** : 125 dépassements avec le réglage par défaut, 138 sans aspiration, 136 avec un
effet de 45 %, sur neuf courses à chaque fois. Rien n'a été ajusté. Voir [SLIPSTREAM.md](../docs/SLIPSTREAM.md).

## 11. Algorithmes de dépassement

Le pilote repère une occasion, simule les deux voitures jusqu'au prochain virage, demande une ligne à l'intérieur, se décale
en 2,2 s environ, puis conduit. La place change quand sa voiture entière est devant.

| Issue, 18 courses de 20 voitures | Tentatives | Part |
| --- | ---: | ---: |
| Réussie | 2 805 | 83 % |
| Annulée : une troisième voiture occupe la ligne | 522 | 15 % |
| Interrompue : une des deux a fini ou abandonné | 44 | 1 % |
| Abandonnée | 12 | 0,4 % |

2 952 attaques ont lieu en ligne droite et 431 au freinage. 1 431 visent un attardé.

- Deux voitures identiques ne se dépassent pas.
- Sur la même piste ramenée à 6 m de large, aucune tentative.
- Deux demandes incompatibles : la voiture de devant dans la course passe d'abord.
- **Le taux de réussite n'est pas réaliste.** La voiture attaquée ne se défend pas, donc la prévision est presque toujours
  juste.

Voir [OVERTAKING.md](../docs/OVERTAKING.md).

## 12. Classement et arrivée

L'ordre compte les tours, puis la distance, puis l'instant exact du passage sur la ligne. Une voiture ne prend une place
qu'une fois entièrement devant. Les écarts en temps sont lus au même endroit, tous les 50 m. L'ordre est contrôlé à chaque
passage : une contradiction arrête la simulation.

La course se termine avec le meneur, puis les autres s'arrêtent à leur passage suivant. Est classée une voiture qui a couvert
90 % des tours. Ces règles sont des réglages et n'imitent aucun championnat. Statuts : terminé, classé, non classé, abandon,
non-partant. Voir [CLASSIFICATION.md](../docs/CLASSIFICATION.md).

## 13. Événements

Quinze types, chacun écrit quand la simulation vient de faire ce qu'il décrit. Chaque changement de place porte sa cause.
**Le journal suffit à refaire le résultat** : rejoués depuis la grille, les 617 événements de `full_race` redonnent le
classement et les tours de chacun.

## 14. Télémétrie et exports

| Fichier | Contenu |
| --- | --- |
| `race_result.json` | Classement, tentatives, contacts, trafic par tour, configuration complète |
| `race_events.json` | Journal |
| `classification.csv`, `classification_history.csv` | Classement final, et à chaque seconde |
| `positions.csv`, `.csv.gz` ou `.npz` | 20 voitures à 10 Hz, avec cap, rang et état |

Le format `chrono-multicar` passe en 1.1.0 : une colonne ajoutée, le cap. Les exports des versions 0.2.0 et 0.3.0 restent
lisibles, une version majeure inconnue est refusée. Deux schémas JSON sont nouveaux. `race replay` refait une course à partir
de son seul dossier et compare. L'export de 20 voitures et 10 tours demande 44 Mo de mémoire de plus que la course.

## 15. Compatibilité avec l'ingénieur virtuel

Chaque tour est `free`, `influenced` ou `hindered`, avec le temps passé derrière une voiture, retenu, dans un sillage ou hors de
la ligne. Trois causes s'ajoutent aux diagnostics : trafic, manœuvre, voiture proche.

Exemple, une voiture coincée un tour entier derrière une plus lente, 2,697 s perdues :

| | Diagnostic |
| --- | --- |
| Sans connaître la course | « Adhérence non exploitée » dans tous les virages : faux |
| Avec la course | « Trafic » dans tous les virages, sans conseil au pilote |

`race engineer --alone` refait la course sans les autres, avec les mêmes tirages : l'écart est le coût mesuré du trafic. Une
vraie erreur commise dans le trafic peut rester cachée. Voir [ENGINEER.md](../docs/ENGINEER.md#tours-de-course).

## 16. Résultats des scénarios

`chrono race validate` : 47 contrôles réussis sur 47, en 3 min 11 s.

| Scénario | Voitures | Résultat |
| --- | ---: | --- |
| A. Départ (`standing_start`) | 20 | 0 contact, réactions reproductibles, départ à 0,21 % de la solution exacte |
| B. File (`queue`) | 20 | 0 contact, 0,62 m au plus près, ordre constant sur 291 relevés |
| C. Dépassement (`overtake`) | 2 | Une tentative, réussie, place gagnée après |
| D. Course courte (`sprint`) | 8 | 0 contact, 83 événements rejoués, même empreinte dans un autre ordre |
| E. Course complète (`full_race`) | 20 | 0 contact, 617 événements rejoués, 4 sorties de piste, toutes signalées |
| F. Régression (`regression`) | 1 | Trois couples voiture et pilote identiques à la phase 03, bit pour bit |
| Aspiration (`slipstream`) | 1 | 305,7, 322,7 et 344,1 km/h, à 0,008 % au plus de la solution exacte |

**Course complète**, circuit technique, graine de la course fournie :

| Pos. | Départ | Pilote | Véhicule | Tours | Temps ou écart |
| ---: | ---: | --- | --- | ---: | ---: |
| 1 | 1 | `racer_steady` | `prototype` | 10 | 10 min 26,048 s |
| 2 | 9 | `racer_steady` | `prototype` | 10 | +2,294 s |
| 3 | 5 | `racer_steady` | `prototype` | 10 | +7,851 s |
| 5 | 2 | `racer_bold` | `touring_race` | 10 | +21,029 s |
| 7 | 17 | `racer_steady` | `prototype` | 10 | +38,296 s |
| 15 | 19 | `racer_patient` | `touring_race` | 9 | +1 tour |

153 tentatives, dont 117 sur des attardés, et 141 réussies. Quinze voitures sont classées. Les cinq `club_sport` s'arrêtent à
8 tours, sous les 90 % exigés : elles sont à l'arrivée, mais non classées. Tableau complet :
[RESULTS.md](benchmarks/phase_04/RESULTS.md#course-de-vingt-voitures).

## 17. Benchmarks

Windows 11, Intel Core Ultra 9 185H, 22 cœurs logiques, Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, un seul cœur utilisé, rien
d'autre sur la machine. Médiane de trois courses.

| Voitures × tours | Préparation | Course | Temps simulé | Fois le temps réel | Par voiture et par pas |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 × 3 | 2,0 s | 1,5 s | 194 s | 132 | 39 µs |
| 4 × 3 | 3,6 s | 2,7 s | 247 s | 92 | 33 µs |
| 8 × 3 | 6,5 s | 6,6 s | 248 s | 38 | 40 µs |
| 12 × 3 | 9,4 s | 10,6 s | 254 s | 24 | 41 µs |
| 20 × 3 | 10,5 s | 23,8 s | 259 s | 11 | 55 µs |
| **20 × 10**, `full_race` | 3,6 s | **76,9 s** | 690 s | 9 | 59 µs |

| Où passe le temps, 20 voitures | Part |
| --- | ---: |
| Physique et pilotage | 39,7 % |
| Distances de suivi, donc prévention des chevauchements | 21,7 % |
| Décisions tactiques | 12,5 % |
| États, limites, relevés | 9,7 % |
| Chronométrage, classement, événements | 6,4 % |
| Détection des voisins | 4,0 % |
| Aspiration | 3,7 % |
| Surveillance des chevauchements | 2,0 % |
| Prévision des dépassements | 0,2 % |

| Mesure, 20 voitures et 10 tours | Valeur |
| --- | ---: |
| Mémoire du processus | 291 Mo, 335 Mo avec l'export, 414 Mo avec la télémétrie complète |
| Positions, 131 074 lignes | 12,7 Mo en CSV, 4,5 Mo compressé, 8,4 Mo en binaire |
| Écriture, relecture | 0,6 s et 0,7 s en CSV ; 0,6 s et 0,1 s en binaire |

**Fréquence des décisions**, neuf courses de 8 voitures : 405 s de calcul à 0,01 s, 179 s à 0,1 s (défaut), 137 s à 0,5 s. À
0,5 s, 14 tentatives sont abandonnées contre aucune par défaut : le pilote réagit trop tard.

**Phase 03.** Le calcul d'un tour prend toujours 0,30 s, avec l'une ou l'autre version, mesurées en alternance.

Tableaux complets : [RESULTS.md](benchmarks/phase_04/RESULTS.md).

## 18. Tests automatisés

1 447 tests réussis, contre 1 147 en fin de phase 03. Aucun ancien test n'est supprimé. Deux valeurs
attendues ont changé : la version du format `chrono-multicar` et la liste des pilotes fournis.

| Domaine | Ce qui est vérifié |
| --- | --- |
| Géométrie | Contacts comparés à un échantillonnage direct, mouvement balayé, symétries, cas tirés au hasard |
| Grille, départ | 2 à 20 voitures, circuits au hasard, grilles refusées, solution exacte |
| Trafic | File, freinage à fond du meneur, approche rapide : des centaines de situations au hasard |
| Course | Déterminisme, ordre d'inscription, pas de temps, piste étroite, voitures identiques, prévision fausse, chaque motif d'abandon |
| Classement | Ordres au hasard, attardés, passages simultanés, abandons, non-partants |
| Exports | Schémas JSON, trois formats, fichiers abîmés, anciennes versions, course refaite |
| Ingénieur | Trafic, manœuvre, voiture proche, coût mesuré en roulant seul |

Aucun test ne dépend de la vitesse de la machine.

## 19. Couverture

97,42 % des lignes et des branches, contre 97,23 % en phase 03. Le périmètre est inchangé : tout le paquet `chrono`.

**Durée analysée, puis réduite.** Mesurer la couverture multipliait le temps des tests par quatre. Depuis Python 3.14,
l'interpréteur signale lui-même les branches : le surcoût tombe à 3 % sur un échantillon de 76 tests. Les deux méthodes ont
été comparées sur cet échantillon : mêmes lignes et mêmes branches, sans une différence. Aucun contrôle n'a donc été coupé
ni séparé.

## 20. Résultats CI

La CI passe sur le commit `2f21b40`
([exécution 52405314289](https://github.com/Dakarioo/CHRONO/actions/runs/52405314289)).

| Tâche | Résultat | Durée |
| --- | --- | ---: |
| Ruff et mypy | Réussi | 18 s |
| Tests, Linux, Python 3.11 | 1 445 réussis | 3 min 47 s |
| Tests, Linux, Python 3.13 | 1 445 réussis | 5 min 23 s |
| Tests, Linux, Python 3.14, avec couverture | 1 445 réussis, 97,42 % | **3 min 34 s** |
| Tests, Windows, Python 3.12 | 1 445 réussis | 8 min 27 s |
| Scénarios de course, Linux | 47 contrôles sur 47 | 2 min 24 s |

La tâche de couverture durait 14 min 07 s en phase 03, avec 300 tests de moins. Deux tâches sont nouvelles : Python 3.14 et
les scénarios. Les deux tests de liens propres aux rapports portent le total local à 1 447. La CI du commit qui contient ce
rapport se lit sur [GitHub](https://github.com/Dakarioo/CHRONO/actions).

**D'un système à l'autre.** Sous Linux, l'empreinte de `sprint` diffère de celle de Windows : les derniers chiffres changent.
Les relevés affichés par les scénarios sont pourtant les mêmes : 617 événements, 0,35 m au plus près et 15 voitures classées
pour `full_race`.

## 21. Validation scientifique

**Rien, dans cette phase, ne valide la physique.** L'écart de **−6,90 %** mesuré en phase 03 face à une Corvette de 1963
reste entier, et cinq critères sur six ne sont toujours pas respectés
([VALIDATION.md](../docs/VALIDATION.md#comparaison-à-des-mesures-réelles)).

| Question | Réponse |
| --- | --- |
| La course respecte-t-elle ses équations et ses règles ? | Oui, vérifié |
| Les lois d'aspiration et de départ sont-elles bien calculées ? | Oui, comparées à des solutions exactes |
| Leurs coefficients sont-ils justes ? | Inconnu, choisis à la main |
| Le nombre de dépassements est-il réaliste ? | Non pour le taux de réussite, inconnu pour le reste |
| La dispersion des pilotes est-elle juste ? | Même ordre que deux pilotes réels, forme non comparée |
| Une course simulée prédit-elle une vraie course ? | **Non** |

Travaux complémentaires demandés :

- **Seconde voiture réelle : trouvée, pas étudiée.** Ferrari 250 LM de 1965, six séances à Palm Beach, même base de Stanford,
  licence ODC-By 1.0 ([page des données](https://purl.stanford.edu/hd122pw0365)).
- Dévers, pentes et freinage en virage : pas étudiés dans cette phase.
- Dynamique de lacet : absente. Conséquence en course : un changement de ligne n'est limité que par sa courbure.
- Bruit des circuits pour le prototype : inchangé, 0,58 % pour un objectif de 0,3 %.

## 22. Problèmes rencontrés

1. La ligne d'un pilote sautait entre deux tours enchaînés, défaut de la phase 03.
2. Première loi de suivi : chaque freinage s'amplifiait le long d'une file.
3. Un contact dans une course mixte de 10 tours, avec une version intermédiaire.
4. Blocage : deux voitures à l'arrêt s'attendaient l'une l'autre après une tentative abandonnée trop tard.
5. Des changements de place sans cause identifiée.
6. Une voiture seule qui se rabattait était notée comme gênée.
7. Un schéma d'export oublié faisait échouer 19 tests, vu avant tout push.
8. L'identifiant d'une course dépendait du nom de son circuit.
9. La lecture d'un fichier binaire abîmé laissait ce fichier ouvert.
10. Intervalles de confiance trop étroits pour les pilotes dont le rythme dérive.
11. Une session relue depuis ses fichiers perdait l'information que ses tours sont dépendants.
12. La tâche de couverture de la CI approchait sa limite.

## 23. Corrections

1. Ligne continue. Premier tour inchangé bit pour bit, suivants modifiés de 17 ms au plus.
2. Le pilote anticipe le temps de réponse de ses pédales : la file amortit les freinages.
3. Limite de sécurité réécrite comme une distance qui ne peut diminuer qu'en proportion d'elle-même. Aucun contact
   dans les courses refaites ensuite.
4. Un pilote déjà nettement devant n'attend plus la voiture qu'il attaquait.
5. Six causes précises. La septième, `other`, n'apparaît plus dans les courses contrôlées.
6. L'attente à côté de la piste ne compte que si une autre voiture la provoque.
7. Schéma complété.
8. Nom et description du circuit retirés de l'identifiant.
9. Fichier ouvert et fermé explicitement.
10. Groupes de tours plus longs, et un avertissement.
11. Dépendance déduite du pilote, qui figure dans tous les exports.
12. Python 3.14 pour cette tâche.

## 24. Limites

- **Course sur l'axe du circuit**, 6 à 10 % plus lent qu'une trajectoire optimisée.
- **Pas de défense**, pas d'attaque par l'extérieur.
- **Pas de perte d'appui** derrière une voiture : la suivre de près en virage est trop facile.
- Ni choc ni dégât. Ni pneus, ni carburant, ni arrêt, ni météo, ni drapeau.
- Une voiture qui finit ou abandonne disparaît aussitôt.
- Le peloton passe les premiers virages en file et s'étire.
- À côté d'une autre voiture, un pilote ne commet pas d'erreur.
- Une course est reproductible sur une même machine. Sur un autre système, un dernier chiffre différent peut donner une autre
  course.
- L'absence de contact vaut pour les réglages essayés.

## 25. Dette technique

- `control.py` (641 lignes) et `tactics.py` (539 lignes) sont longs. Les découper avant d'ajouter la défense.
- Le coût par voiture monte de 40 à 59 µs entre 8 et 20 voitures : le suivi regarde plus de voisins.
- `RacingCar` calcule ses limites une fois. Une masse ou une adhérence variable demandera de les recalculer.
- Les diagnostics et les comparaisons entre sessions ne groupent pas encore les tours dépendants.
- Les études de `scripts/` ne tournent pas dans la CI.

## 26. Travaux recommandés

[PHASE_05_RECOMMENDATIONS.md](PHASE_05_RECOMMENDATIONS.md). En premier, un lecteur local des courses exportées : il ne demande
aucun changement du moteur. Ensuite la défense et la course sur une trajectoire, puis les pneus. En parallèle, la seconde
voiture réelle.

## 27. Historique Git

16 commits sur `main`, avec l'identité Git déjà configurée et sans ligne d'attribution, plus celui qui ajoute les deux
rapports. Chaque commit s'importe seul.

| Commit | Message |
| --- | --- |
| `fd3174a` | feat(vehicles): add the size of the cars |
| `527e4ce` | feat(drivers): add a slow drift of the pace and four racing drivers |
| `ba07de1` | refactor: share the curvature of shifted lines and the braking profile |
| `d8f37a8` | fix(drivers): keep the line continuous between laps driven in a row |
| `0ff9875` | feat(multicar): plug interactions into the common clock and read the exports back |
| `d7f0837` | feat(diagnostics): tell the time lost in the traffic from the mistakes of the driver |
| `8b1c701` | fix(analysis): group the laps of the drivers whose pace drifts |
| `d2a7a53` | feat(racing): add the grid, the standing start, the wakes and the rules |
| `295c153` | feat(racing): follow the cars ahead, pass them, and look for contacts |
| `ff2c82b` | feat(racing): run whole races, keep their journal and export them |
| `bee27e4` | feat(cli): add the race commands |
| `0934caa` | test(racing): check the races from the geometry of the cars to the exports |
| `8f2c57f` | chore: release 0.4.0 with its benchmarks and studies |
| `34991a6` | docs: describe the races, their models and their limits |
| `2f21b40` | ci: measure the coverage with Python 3.14 and run the race scenarios |
| `c2f624a` | fix(scripts): round the best laps of the results page only once |

## 28. État du push

Poussé sur `origin/main`, sans forçage : `e8ef350` → `2f21b40`, puis `c2f624a` et le commit de ce rapport. `origin/main`
n'avait reçu aucun commit entre-temps : ni conflit, ni fusion.

Une copie neuve téléchargée depuis GitHub, installée avec `uv sync --all-extras` sous Python 3.14, passe les douze contrôles de
`chrono validate`. Elle refait `full_race` avec la même empreinte que Python 3.12, `3df3bf0a403bd7f3`, en 77 s.

## 29. Verdict final

**VALIDÉ AVEC RÉSERVES**

Les critères d'acceptation sont remplis : phase 03 conservée, grille et départs vérifiés, voitures dimensionnées qui ne se
traversent pas, mises à jour déterministes, aspiration dans la physique, dépassements issus du mouvement, classements
cohérents, journal rejouable, exports lisibles, 20 voitures sur 10 tours, benchmarks exécutés, documentation à jour.

Quatre réserves empêchent une validation complète :

1. **Réalisme.** Le moteur est 6,90 % trop rapide sur la seule voiture réelle comparée. Aucune course réelle n'a été comparée.
2. **Dépassements.** 83 % de réussite, faute de défense et de perte d'appui. Ce taux ne décrit pas une vraie course.
3. **Coefficients.** Aspiration, distances de suivi et prudence des pilotes sont choisis à la main.
4. **Statistiques.** Pour un pilote dont le rythme dérive, les intervalles d'une session courte restent trop étroits.

## Reproduire

```bash
uv sync --all-extras
uv run pytest -n auto --dist loadgroup
uv run chrono race validate
uv run chrono race run full_race -o outputs/race && uv run chrono race replay outputs/race
uv run python scripts/benchmark_phase_04.py cars        # seul sur la machine ; puis parts, memory, files
uv run python scripts/race_effects_study.py races       # puis full, steps, slipstream, wake, dispersion, intervals
uv run python scripts/phase_04_report.py
```
