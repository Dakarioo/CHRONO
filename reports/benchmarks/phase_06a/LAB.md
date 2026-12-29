# Mesures du laboratoire d'identités

Fichier écrit par `replay/tests/lab_benchmark.mjs`. Ne pas le modifier à la main.

Chromium 161.0.8219.4, sans fenêtre, 1440 × 900. Intel(R) Core(TM) Ultra 9 185H. Le navigateur n'a pas de fenêtre :
le processeur dessine, sans carte graphique. Les fichiers viennent de cet ordinateur : les durées
ne comptent pas le réseau. Autres programmes : 7 % du processeur. Course complète, 20 voitures,
à partir de 1:41,2. CHRONO Replay est mesuré dans la même série, comme référence.

| Mesure | CHRONO Replay | Mur des stands | Chronométrie | Planche technique | Affiche de Grand Prix |
| --- | ---: | ---: | ---: | ---: | ---: |
| Course, lecture 1×, part du fil principal | 60 images/s, 0 en retard sur 120, 10,9 % | 60 images/s, 0 en retard sur 120, 13,2 % | 60 images/s, 0 en retard sur 120, 12,3 % | 60 images/s, 0 en retard sur 120, 14,9 % | 60 images/s, 0 en retard sur 121, 12,8 % |
| Course, processeur ralenti 4 fois | 60 images/s, 0 en retard sur 120, 47,3 % | 59 images/s, 2 en retard sur 118, 46 % | 58,5 images/s, 3 en retard sur 117, 54,2 % | 60 images/s, 0 en retard sur 120, 48,8 % | 60 images/s, 0 en retard sur 120, 46,3 % |
| Dépassement, lecture 1× | – | 60 images/s, 0 en retard sur 120, 10,6 % | 60 images/s, 0 en retard sur 120, 8,7 % | 60 images/s, 0 en retard sur 120, 13,8 % | 60 images/s, 0 en retard sur 120, 9,4 % |
| Passage à cette direction, médiane et maximum (ms) | – | 37,3 et 46,2 | 46,6 et 50,4 | 43,6 et 48 | 39,9 et 44,1 |
| Tout premier passage (ms) | – | 47,5 | 33,4 | 58,4 | – |
| Code chargé par la page, compressé (ko) | 127,4 | 130,8 | 130,8 | 130,8 | 130,8 |
| Polices chargées (ko) | 0 | 33,8 | 35,8 | 82,9 | 95,7 |
| Mémoire à l'ouverture (Mo) | – | 10,8 | 5,2 | 10,8 | 5,1 |

Changement d'écran : 36,7 ms en médiane, 48,5 ms au plus, sur 18 changements.
Deux directions côte à côte : 60 images/s, 0 en retard sur 120, 20,9 % du fil principal.
Mémoire : 5 Mo à l'ouverture, 11,3 Mo une fois les quatre directions vues, 12 Mo après 46 changements.
