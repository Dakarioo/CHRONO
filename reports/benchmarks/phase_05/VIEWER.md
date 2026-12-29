# Mesures du lecteur

Fichier écrit par `replay/tests/benchmark.mjs`. Ne pas le modifier à la main.

Chromium 161.0.8219.4, sans fenêtre, 1440 × 900. Intel(R) Core(TM) Ultra 9 185H. Le navigateur n'a pas de
fenêtre : le processeur dessine, sans carte graphique. Les fichiers viennent de cet ordinateur :
les durées de chargement ne comptent pas le réseau. Autres programmes : 19 % du processeur.

| Mesure | Course courte, 8 voitures | Course complète, 20 voitures |
| --- | ---: | ---: |
| Ouverture, du clic à la première image (ms) | 83 (maximum 88,9) | 114,6 (maximum 117,6) |
| dont lecture et contrôle des JSON (ms) | 6,3 (maximum 7,5) | 14,6 (maximum 22,3) |
| Dessin d'une image (ms) | 0,1 (95 % sous 0,3) | 0,3 (95 % sous 0,4) |
| Lecture 1×, part du fil principal | 60 images/s, 0 en retard, 14,7 % | 60 images/s, 0 en retard, 17,4 % |
| Lecture 8× | 60 images/s, 0 en retard, 23,2 % | 60 images/s, 0 en retard, 38,9 % |
| Lecture 8×, processeur ralenti 4 fois | 37,6 images/s, 84 en retard, 99,1 % | 42,3 images/s, 65 en retard, 98,9 % |
| Déplacement, positions en mémoire (ms) | 1,4 (95 % sous 2, maximum 2,8) | 1,1 (95 % sous 1,8, maximum 2) |
| Déplacement, positions jamais lues (ms) | 1,5 (maximum 12,5) | 1,4 (maximum 18,6) |
| Balayage rapide, durée d'une image (ms) | 16,7 (95 % sous 16,7, maximum 16,8) | 16,7 (95 % sous 16,8, maximum 33,4) |
| Retours de 5 s à chaque image (ms) | 16,7 (95 % sous 16,7, maximum 16,8) | 16,7 (95 % sous 16,8, maximum 16,8) |
| Sélections successives (ms) | 16,7 (95 % sous 16,8, maximum 16,8) | 16,7 (95 % sous 16,8, maximum 33,4) |
| Mémoire à l'ouverture (Mo) | 4,4 | 6 |
| Mémoire, course entière lue (Mo) | 9,1 | 15,5 |
| Taille du paquet (Mo) | 0,42 | 1,62 |

« En retard » : images affichées plus de 25 ms après la précédente.

- Changement de course (ms) : 39,7 (maximum 72,6).
- Mémoire après 2, 4, 6 et 8 changements (Mo) : 7,4, 8,1, 9,2, 8,2.
- Code du site : 378 ko, 127 ko compressés.
