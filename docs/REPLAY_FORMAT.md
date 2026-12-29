# Format des paquets de relecture

Version 1.1.0. `chrono replay prepare` lit une [course exportée](RACING.md#exports) et écrit un **paquet** : un dossier,
ou la même chose dans une archive `.zip`. Le lecteur ne connaît que ce format.

Rien n'y est calculé sur la course. Les seules valeurs nouvelles sont les coordonnées du circuit, données par les
fonctions que le moteur utilise lui-même.

## Pourquoi un second format

Les exports du moteur servent à l'analyse : un gros tableau CSV, et un circuit décrit par ses segments. Pour les
afficher, une page devrait refaire la géométrie du circuit et charger 14,8 Mo avant la première image.

| | Export du moteur (CSV) | Paquet |
| --- | ---: | ---: |
| Course courte | 2,9 Mo | 0,42 Mo |
| Course complète | 14,8 Mo | 1,63 Mo |
| Lu avant la première image, course complète | tout | 0,6 Mo |

## Contenu

| Fichier | Contenu | Schéma |
| --- | --- | --- |
| `manifest.json` | Versions, course, voitures, colonnes, taille et SHA-256 de chaque autre fichier | [replay_manifest](schemas/replay_manifest.schema.json) |
| `track.json` | Axe et bords tous les mètres environ, ligne, secteurs, virages, grille | [replay_track](schemas/replay_track.schema.json) |
| `laps.json` | Tours de chaque voiture, secteurs, erreurs, effet du trafic | [replay_laps](schemas/replay_laps.schema.json) |
| `events.json` | `events`, `attempts` et `contacts`, copiés de l'export | [race_events](schemas/race_events.schema.json) |
| `result.json` | `classification`, `statistics` et `race_time_s`, copiés de l'export | [race_result](schemas/race_result.schema.json) |
| `race.json` | Fichier de course complet : il suffit pour la refaire | |
| `history.bin` | Classement provisoire, toutes les secondes | table |
| `positions/0000.bin`, `0001.bin`… | Positions, par tranches de 30 s | table |

Repère : X vers la droite, Y vers le haut, en mètres. Les distances partent de la ligne et suivent l'axe.

## Tables

Une table contient les colonnes que le manifeste décrit (`name`, `unit`, `scale`), dans cet ordre. Les lignes sont
groupées par voiture, dans l'ordre des voitures du manifeste, sans les non-partantes.

Chaque valeur est un **nombre entier** : la valeur multipliée par `scale`, arrondie. L'échelle est au moins aussi fine que
l'arrondi des exports, donc rien n'est perdu.

| Colonne | Unité du paquet | Colonne | Unité du paquet |
| --- | --- | --- | --- |
| `time_s`, écarts | 0,1 ms | `speed_mps` | 1 mm/s |
| `x_m`, `y_m`, `progress_m` | 1 mm | `acceleration_mps2` | 1 mm/s² |
| `lateral_offset_m` | 0,1 mm | `heading_rad` | 0,01 mrad |

`state` et `status` sont des rangs dans les listes `states` et `statuses` du manifeste. `-2147483648` veut dire
« absent ».

Pour lire une table :

1. Décompresser le fichier (gzip). Taille attendue : 4 × lignes × colonnes octets.
2. Chaque colonne occupe `4 × n` octets : tous les octets de poids faible, puis les suivants, jusqu'aux octets de poids
   fort. Les réunir en entiers de 32 bits.
3. Ce sont des différences. Dans chaque groupe, faire la somme depuis le début, modulo 2³². Le premier nombre d'un groupe
   est la valeur elle-même.
4. Diviser par `scale`.

En Python, `chrono.replay.read_replay` le fait. [codec.py](../chrono/replay/codec.py) et
[codec.ts](../replay/src/data/codec.ts) tiennent chacun en moins de cent lignes.

Ce codage a été choisi après mesure, sur les positions de la course complète :

| Codage | Taille |
| --- | ---: |
| Entiers, gzip | 2,63 Mo |
| Différences, gzip | 1,64 Mo |
| **Différences, octets séparés, gzip** | **1,21 Mo** |
| Différences secondes, octets séparés, gzip | 1,11 Mo |

La dernière ligne gagne 8 % mais complique la lecture : elle n'a pas été retenue.

### Tranches

`positions.chunks[k]` couvre l'intervalle de `k × chunk_s` à `(k + 1) × chunk_s`. `rows` donne le nombre de lignes de
chaque voiture. Une tranche va du dernier relevé avant son début au premier après sa fin : on peut donc interpoler à
n'importe quel instant avec une seule tranche. Deux tranches voisines partagent un ou deux relevés.

## Identité et contrôle

- `race.race_id` identifie la course demandée, `race.digest` le résultat obtenu. Deux paquets de même empreinte montrent la
  même course.
- `source` liste les fichiers d'origine avec leur SHA-256.
- La même course donne le même paquet, octet pour octet, archive comprise.
- `chrono replay check PAQUET` contrôle les fichiers. Avec `--race DOSSIER`, il compare **chaque valeur** à l'export
  d'origine : 28 contrôles. L'écart toléré est une demi-unité du paquet.

## Versions

`REPLAY_FORMAT_VERSION` suit la règle des autres formats. Le premier nombre change quand un lecteur existant ne peut plus
lire les paquets ; le lecteur refuse alors le fichier avec un message. Un champ ajouté change le second nombre, et un
lecteur plus ancien l'ignore. Un type d'événement inconnu est affiché avec son nom, jamais caché.

**Version 1.1.0.** Elle suit les [exports de course 1.1.0](RACING.md#version-110-du-format) : `braking_zone` dans les
tentatives, `track_corner` dans les erreurs. Le codage des tables ne change pas. Le lecteur lit les paquets 1.0.0, et
celui de CHRONO 0.5 lit les paquets 1.1.0. Une course exportée en 1.0.0 peut encore être préparée : ses valeurs sont
copiées telles quelles, et `race.format_version` garde sa version d'origine.
