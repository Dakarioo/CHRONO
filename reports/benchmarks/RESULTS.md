# Résultats générés

Fichier produit par `scripts/build_report_assets.py`. Ne pas le modifier à la main.

CHRONO 0.2.0, modèle physique 2.0.0, Python 3.12.16, Windows AMD64.

Les temps sont ceux de véhicules fictifs dans un modèle simplifié, sans validation sur des mesures réelles.

## Temps au tour

| Circuit | Véhicule | Temps | Moyenne (km/h) | Max. (km/h) | Min. (km/h) | Écart de la relecture (s) | Calcul (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rapide | Club Sport | 1:47.335 | 161.8 | 208.9 | 108.7 | +0.0008 | 0.508 |
| Rapide | Touring Race | 1:21.747 | 212.4 | 276.7 | 134.9 | -0.0001 | 0.523 |
| Rapide | Prototype | 1:06.434 | 261.3 | 319.3 | 160.2 | -0.0003 | 0.567 |
| Ovale | Club Sport | 0:43.083 | 139.6 | 181.2 | 120.1 | +0.0001 | 0.159 |
| Ovale | Touring Race | 0:33.486 | 179.7 | 240.8 | 151.5 | -0.0001 | 0.158 |
| Ovale | Prototype | 0:27.395 | 219.6 | 287.4 | 186.5 | -0.0004 | 0.183 |
| Technique | Club Sport | 1:18.767 | 90.9 | 169.3 | 47.4 | -0.0004 | 0.234 |
| Technique | Touring Race | 1:02.698 | 114.1 | 226.4 | 55.7 | -0.0057 | 0.233 |
| Technique | Prototype | 0:56.438 | 126.8 | 269.3 | 59.4 | -0.0179 | 0.260 |

## Convergence du maillage

Écart relatif du temps au tour avec un maillage de 0.125 m, selon le pas.

| Circuit | Véhicule | 4 m | 2 m | 1 m | 0.5 m | 0.25 m |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Rapide | Club Sport | -0.0071 % | +0.0066 % | +0.0054 % | +0.0015 % | +0.0006 % |
| Rapide | Touring Race | +0.0169 % | +0.0177 % | +0.0083 % | +0.0035 % | +0.0009 % |
| Rapide | Prototype | +0.0061 % | +0.0110 % | +0.0069 % | +0.0031 % | +0.0011 % |
| Ovale | Club Sport | -0.0019 % | +0.0141 % | +0.0024 % | +0.0027 % | +0.0010 % |
| Ovale | Touring Race | +0.0075 % | +0.0123 % | +0.0028 % | +0.0025 % | +0.0010 % |
| Ovale | Prototype | -0.0041 % | +0.0087 % | +0.0044 % | +0.0025 % | +0.0010 % |
| Technique | Club Sport | +0.1776 % | +0.1728 % | +0.0827 % | +0.0375 % | +0.0133 % |
| Technique | Touring Race | +0.1378 % | +0.1422 % | +0.0728 % | +0.0320 % | +0.0116 % |
| Technique | Prototype | -0.1308 % | +0.0313 % | +0.0166 % | +0.0097 % | +0.0036 % |

## Comparaison aux solutions exactes (pas de 0,5 m)

| Contrôle | Grandeur | Attendu | Calculé | Écart relatif | Tolérance |
| --- | --- | ---: | ---: | ---: | ---: |
| Cercle, adhérence seule | vitesse (m/s) | 24.256937 | 24.256937 | 8.0e-15 | 1e-09 |
| Cercle avec appui aérodynamique | vitesse (m/s) | 32.663537 | 32.663537 | 1.2e-14 | 1e-09 |
| Cercle, équilibre avec les résistances | vitesse (m/s) | 32.606902 | 32.606902 | 2.8e-14 | 1e-06 |
| Départ arrêté à adhérence constante | durée sur 40 m (s) | 3.209387 | 3.209387 | 2.0e-12 | 1e-09 |
| Accélération à puissance constante | vitesse après 500 m (m/s) | 83.155175 | 83.149660 | 6.6e-05 | 2e-04 |
| Vitesse de pointe | vitesse (m/s) | 82.727712 | 82.727712 | 5.6e-16 | 1e-09 |
| Freinage avec traînée et appui | distance jusqu'à 20 m/s (m) | 100.106420 | 100.000000 | 1.1e-03 | 2e-03 |
| Départ arrêté avec transfert de charge | durée sur 40 m (s) | 2.895546 | 2.895546 | 1.1e-14 | 1e-09 |
| Freinage avec transfert de charge | vitesse d'entrée sur 60 m (m/s) | 38.921151 | 38.921151 | 3.2e-12 | 1e-09 |
| Cercle avec sensibilité à la charge | vitesse (m/s) | 23.719155 | 23.719155 | 1.2e-15 | 1e-09 |
| Longueur de l'ovale (polygone des nœuds) | longueur (m) | 1671.150384 | 1671.149812 | 3.4e-07 | 1e-05 |
| Spline sur 60 points d'un cercle | courbure la plus éloignée (1/m) | 0.010000 | 0.010009 | 9.2e-04 | 2e-03 |
