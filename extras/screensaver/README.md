# Tokyo Screensaver (Tokyo JDM Theme — 4K Pixel Art)

Écran de veille pixel art HD (Néon × City Pop) pour Omarchy et Hyprland : autoroute surélevée de Tokyo (Wangan), 7 voitures JDM iconiques (GT-R R34, RX-7 FD, Supra MK4, GT-R R35, Honda NSX, Porsche 964 RWB, AE86 Trueno), Shinkansen, Mont Fuji, Tokyo Tower, château d’Osaka, torii, konbini, stand ramen et pluie nocturne très fine avec reflets mouillés.

- **Rendu 4K pixel-perfect** : toile de `640×360` pixels d’art à mise à l’échelle entière exacte (`×6` en 4K `3840×2160`, `×4` en `2560×1440`, `×3` en `1920×1080`), filtrage *nearest-neighbour* pur.
- **Ambiance calme et cinématique** : transition douce en continu entre `sunset → dusk → midnight → deep`, sans aucun bruit visuel ni effet de destruction parasite.
- **Synchro multi-écrans** : un seul monde continu synchronisé par horloge entre tous les moniteurs.

## Prévisualiser / exporter en 4K sans installer

Dépendances : Python 3, NumPy, Pillow et PySide6 (avec QtOpenGL).

```sh
# Exporter un rendu 4K (3840x2160) en PNG
/usr/bin/python3 tokto_scene.py --4k --scene midnight --t 18.5 --out preview_4k.png

# Planche des 7 voitures JDM
/usr/bin/python3 tokto_scene.py --sprites --out cars.png

# Prévisualisation fenêtrée temps réel
/usr/bin/python3 tokto_saver.py --window --scene midnight
```

Scènes disponibles : `sunset`, `dusk`, `midnight`, `deep` (ou cycle continu par défaut sans `--scene`).

## Intégration Omarchy

Sur Omarchy, vérifie que `python-numpy`, `python-pillow`, `pyside6`, `jq` et `socat` sont installés. Lance `bash install.sh` depuis ce dossier (sans `sudo`). Le script copie uniquement les sources et lanceurs nécessaires et sauvegarde les fichiers qu’il remplace (`.bak.*`). Il ajoute le lanceur au profil Bash de connexion sans changer le délai de veille.

L’économiseur personnalisé se lance seulement quand Tokyo JDM Theme est sélectionné (`tokyo-jdm`, `omarchy-tokyo-jdm-theme`, ou les anciens noms `tokto-jdm`, `tokto-jdm-style-theme`, `omarchy-tokto-jdm-theme`). Le délai reste celui d’Omarchy ; le verrouillage et l’écran de connexion restent distincts.

Commandes utiles :
- `tokto-screensaver test` : lance l’écran de veille plein écran (même depuis un autre thème, sauf si désactivé)
- `tokto-screensaver preview [scene]` : ouvre une fenêtre de prévisualisation
- `tokto-screensaver off` / `tokto-screensaver on` : désactive ou réactive l’animation sous Tokyo JDM

L’ancien dépôt `Gijuxx9x/tokyo-screensaver` (archivé) est fusionné ici avec son historique. Les chemins et commandes `tokto-*` restent pour la compatibilité. Aucun cache ni sauvegarde du PC n’est inclus.
