# Mesures du laboratoire d'identités

Fichier écrit par `replay/tests/lab_benchmark.mjs`. Ne pas le modifier à la main.

Chromium 161.0.8219.4, sans fenêtre, 1440 × 900. Intel(R) Core(TM) Ultra 9 185H. Le navigateur n'a pas de fenêtre :
le processeur dessine, sans carte graphique. Les fichiers viennent de cet ordinateur : les durées
ne comptent pas le réseau. Autres programmes : 7 % du processeur. Course complète, 20 voitures,
à partir de 1:41,2. CHRONO Replay est mesuré dans la même série, comme référence.

| Mesure | CHRONO Replay | Mur des stands | Chronométrie | Planche technique | Affiche de Grand Prix |
| --- | ---: | ---: | ---: | ---: | ---: |
| Course, lecture 1×, part du fil principal | 60 images/s, 0 en retard sur 120, 15,2 % | 60 images/s, 0 en retard sur 120, 14,1 % | 60 images/s, 0 en retard sur 120, 17,4 % | 60 images/s, 0 en retard sur 120, 14,4 % | 60 images/s, 0 en retard sur 120, 14,7 % |
| Course, processeur ralenti 4 fois | 60 images/s, 0 en retard sur 120, 59,7 % | 57 images/s, 6 en retard sur 115, 63,2 % | 56,5 images/s, 7 en retard sur 113, 67,4 % | 59 images/s, 2 en retard sur 118, 59,9 % | 57,5 images/s, 5 en retard sur 115, 54,4 % |
| Dépassement, lecture 1× | – | 60 images/s, 0 en retard sur 121, 14,6 % | 60 images/s, 0 en retard sur 120, 8,8 % | 60 images/s, 0 en retard sur 120, 15,3 % | 60 images/s, 0 en retard sur 120, 12,4 % |
| Passage à cette direction, médiane et maximum (ms) | – | 44,7 et 46,8 | 41,4 et 43,3 | 37,1 et 46,3 | 39,8 et 48,3 |
| Tout premier passage (ms) | – | 62,4 | 35 | 66 | – |
| Code chargé par la page, compressé (ko) | 127,4 | 131,5 | 131,5 | 131,5 | 131,5 |
| Polices chargées (ko) | 0 | 33,8 | 35,8 | 82,9 | 95,7 |
| Mémoire à l'ouverture (Mo) | – | 10,8 | 5,2 | 10,8 | 5,1 |

Changement d'écran : 36,1 ms en médiane, 50 ms au plus, sur 18 changements.
Deux directions côte à côte : 60 images/s, 0 en retard sur 120, 23,8 % du fil principal.
Mémoire : 5,1 Mo à l'ouverture, 11,4 Mo une fois les quatre directions vues, 12 Mo après 46 changements.
