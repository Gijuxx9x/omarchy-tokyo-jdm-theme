# Tokyo JDM Theme — Néon × City Pop (Omarchy 4.5)

Thème **Omarchy 4.5** calé sur une ambiance **Tokyo Midnight × City Pop 80s**, en *liquid glass* :
Porsche 964 Osaka Midnight · Supra A80 Osaka Memories · Silvia S13 Tokyo Reflections.

![Aperçu Bureau](preview.png)

## Écran de démarrage / verrouillage / extinction (Aventador SVJ)

![Aperçu Plymouth & SDDM](preview-unlock.png)

## Palette & style

- **Surfaces** : fond violet nuit `#120a24`, surfaces sombres `#0d071b` / `#080412`, cartes surélevées `#24163f`, sélection `#3a2466`
- **Texte** : crème `#fff1e6`, clair `#f3e6ff`, secondaire lavande `#b79cff`, discret `#6a5a92`
- **Accents Néon × City Pop** : cyan néon `#00f0ff`, violet `#8a5cff`, rose SVJ `#ff3e8a`, pêche `#ffa36c`, corail `#ff5e5b`, menthe `#7ee0a5`
- **Bordures Hyprland** : dégradé 3 couleurs net (`#8a5cff` → `#00f0ff` → `#ff3e8a` à `45deg`)
- **Omarchy Shell (`shell.toml`)** : surfaces *liquid glass* intégrées (barre, launcher, menus, notifications, popups, polkit, lock)
- **Intros fluides** : vidéos d'intro (`backgrounds/intros/*.mp4`) assorties aux 3 fonds d'écran

## Installation

```bash
omarchy theme install https://github.com/Gijuxx9x/omarchy-tokyo-jdm-theme
```

Sur Omarchy 4.5, cette commande installe et sélectionne `tokyo-jdm`. Une copie locale existante peut garder son ancien nom (`tokto-jdm-style-theme`).

### Écran de veille animé Tokyo Screensaver

Depuis la racine de ta copie du thème :

```bash
bash extras/screensaver/install.sh
```

L’installation est séparée de l’application du thème : elle ne change ni le délai d’inactivité, ni les fonds d’écran, ni l’écran de verrouillage. Tokyo Screensaver se lance avec **Tokyo JDM** ; les autres thèmes gardent l’économiseur Omarchy. `tokto-screensaver off` rétablit celui d’Omarchy même sous Tokyo JDM. [Dépendances et aperçu](extras/screensaver/README.md).

Pour appliquer également l'écran de démarrage / connexion / extinction (**Plymouth & SDDM**) :

```bash
omarchy plymouth set-by-theme tokyo-jdm
```

## `extras/` : ce qui vit hors du dossier du thème

Écran de verrouillage NeonGlass (`lock-designs/`, `lock-explorer.json`), templates du shell, du skin Hermes et de Chrome (`themed/`), animations et espaces Hyprland (`hypr/`), curseur Tokto-Neon (`icons/`).

- Avant un commit : `extras/sync.sh` (recopie les fichiers en place vers `extras/`)
- Sur une nouvelle install : `extras/sync.sh restore`

### Commandes des fenêtres

Après `extras/sync.sh restore`, recharge Hyprland avec `hyprctl reload`. Tokyo JDM masque la barre de titre ajoutée par Omarchy. Le mode `restore` règle aussi les boutons natifs de la session sur **Réduire** et **Fermer** pour les applications qui prennent en charge ce réglage (vérifié sur Helium). Pour une application sans boutons natifs, utilise **Super+M** et **Super+W**.

Édité avec Theme Studio (`theme-studio`, projet `~/Projects/Tokto JDM Style Theme`).
Le dock est dans son propre dépôt : `Gijuxx9x/omarchy-dock`.
