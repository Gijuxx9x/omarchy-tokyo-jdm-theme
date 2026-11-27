# Tokyo Screensaver

Écran de veille pixel art pour Omarchy / Hyprland : ville nocturne, voitures JDM et animations de construction et de désassemblage en blocs. Les scènes se synchronisent entre les écrans.

## Prévisualiser sans installer

Dépendances : Python 3, NumPy, Pillow et PySide6 (dont QtOpenGL pour l’animation).

```sh
/usr/bin/python3 tokto_scene.py --scene midnight --t 3.5 --out preview.png
/usr/bin/python3 tokto_saver.py --window --scene midnight
```

Scènes : `sunset`, `dusk`, `midnight`, `deep`.

## Intégration Omarchy

Le lanceur fourni utilise les commandes d’Omarchy, `hyprctl`, `jq` et `socat`. Les chemins et commandes historiques `tokto-*` sont conservés pour la compatibilité avec l’installation existante.

Pour reproduire cette installation depuis la racine du dépôt, **sur une machine où l’écran de veille n’est pas déjà installé** :

```sh
install -Dm644 -t "$HOME/.local/share/tokto-screensaver" tokto_*.py
install -Dm755 bin/omarchy-launch-screensaver "$HOME/.local/share/tokto-screensaver/bin/omarchy-launch-screensaver"
install -Dm755 bin/tokto-screensaver "$HOME/.local/bin/tokto-screensaver"
```

Pour que le lanceur automatique soit trouvé avant le lanceur d’origine, ajouter à la fin de `~/.bash_profile` :

```sh
export PATH="$HOME/.local/share/tokto-screensaver/bin:$PATH"
```

`tokto-screensaver test` lance l’écran de veille ; `tokto-screensaver off` revient au lanceur d’origine et `tokto-screensaver on` réactive Tokyo Screensaver. Ne pas importer de cache d’atlas d’une autre machine : le programme génère son cache local au besoin.
