# Résultats générés

Fichier produit par `scripts/build_report_assets.py`. Ne pas le modifier à la main.

CHRONO 0.1.0, modèle physique 1.0.0, Python 3.12.16, Windows AMD64.

Les temps sont ceux de véhicules fictifs dans un modèle simplifié, sans validation sur des mesures réelles.

## Temps au tour

| Circuit | Véhicule | Temps | Moyenne (km/h) | Max. (km/h) | Min. (km/h) | Écart de la relecture (s) | Calcul (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rapide | Club Sport | 1:46.598 | 162.9 | 209.5 | 109.7 | +0.0002 | 0.127 |
| Rapide | Touring Race | 1:20.386 | 216.0 | 277.2 | 138.0 | +0.0001 | 0.141 |
| Rapide | Prototype | 1:04.098 | 270.9 | 322.5 | 168.1 | +0.0001 | 0.131 |
| Ovale | Club Sport | 0:42.747 | 140.7 | 181.7 | 121.3 | +0.0001 | 0.043 |
| Ovale | Touring Race | 0:32.818 | 183.3 | 242.3 | 155.5 | +0.0000 | 0.041 |
| Ovale | Prototype | 0:26.152 | 230.0 | 290.6 | 199.3 | +0.0001 | 0.057 |
| Technique | Club Sport | 1:18.496 | 91.2 | 169.5 | 47.6 | -0.0008 | 0.061 |
| Technique | Touring Race | 1:02.413 | 114.7 | 226.8 | 56.2 | -0.0058 | 0.053 |
| Technique | Prototype | 0:55.771 | 128.3 | 270.4 | 60.0 | -0.0195 | 0.055 |

## Convergence du maillage

Écart relatif du temps au tour avec un maillage de 0.125 m, selon le pas.

| Circuit | Véhicule | 4 m | 2 m | 1 m | 0.5 m | 0.25 m |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Rapide | Club Sport | +0.0163 % | +0.0166 % | +0.0099 % | +0.0044 % | +0.0016 % |
| Rapide | Touring Race | +0.0119 % | +0.0146 % | +0.0092 % | +0.0042 % | +0.0016 % |
| Rapide | Prototype | -0.0144 % | +0.0043 % | +0.0042 % | +0.0022 % | +0.0010 % |
| Ovale | Club Sport | +0.0147 % | +0.0147 % | +0.0101 % | +0.0046 % | +0.0016 % |
| Ovale | Touring Race | +0.0043 % | +0.0098 % | +0.0071 % | +0.0037 % | +0.0014 % |
| Ovale | Prototype | -0.0133 % | +0.0000 % | +0.0027 % | +0.0018 % | +0.0009 % |
| Technique | Club Sport | +0.0929 % | +0.1372 % | +0.0725 % | +0.0328 % | +0.0104 % |
| Technique | Touring Race | +0.0379 % | +0.1000 % | +0.0499 % | +0.0257 % | +0.0092 % |
| Technique | Prototype | -0.1849 % | +0.0039 % | +0.0056 % | +0.0079 % | +0.0029 % |

## Comparaison aux solutions exactes (pas de 0,5 m)

| Contrôle | Grandeur | Attendu | Calculé | Écart relatif | Tolérance |
| --- | --- | ---: | ---: | ---: | ---: |
| Cercle, adhérence seule | vitesse (m/s) | 24.256937 | 24.256937 | 8.0e-15 | 1e-09 |
| Cercle avec appui aérodynamique | vitesse (m/s) | 32.663537 | 32.663537 | 1.2e-14 | 1e-09 |
| Cercle, équilibre avec les résistances | vitesse (m/s) | 32.606902 | 32.606902 | 9.3e-15 | 1e-06 |
| Départ arrêté à adhérence constante | durée sur 40 m (s) | 3.209387 | 3.209387 | 2.0e-13 | 1e-09 |
| Accélération à puissance constante | vitesse après 500 m (m/s) | 83.155175 | 83.149660 | 6.6e-05 | 2e-04 |
| Vitesse de pointe | vitesse (m/s) | 82.727712 | 82.727712 | 5.6e-16 | 1e-09 |
| Freinage avec traînée et appui | distance jusqu'à 20 m/s (m) | 100.106420 | 100.000000 | 1.1e-03 | 2e-03 |
| Longueur de l'ovale (polygone des nœuds) | longueur (m) | 1671.150384 | 1671.149812 | 3.4e-07 | 1e-05 |
| Spline sur 60 points d'un cercle | courbure la plus éloignée (1/m) | 0.010000 | 0.010009 | 9.2e-04 | 2e-03 |
