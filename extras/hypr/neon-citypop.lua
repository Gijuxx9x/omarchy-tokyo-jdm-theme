-- Néon × City Pop : mouvement « drift » + fond de secours violet nuit.
-- Chargé à la fin de hyprland.lua (après liquid-glass).
-- Nerveux mais propre : départ vif, longue glisse, aucun rebond marqué, tout reste sous 300 ms.
-- Pour revenir aux animations d'Omarchy : supprimer la ligne require("hypr.neon-citypop")
-- dans hyprland.lua, puis `hyprctl reload`.

-- Courbes : « drift » part vite et glisse longtemps ; « launch » dépasse d'un cheveu à l'arrivée.
hl.curve("drift", { type = "bezier", points = { { 0.16, 1 }, { 0.3, 1 } } })
hl.curve("launch", { type = "bezier", points = { { 0.2, 0.9 }, { 0.2, 1.03 } } })
hl.curve("brake", { type = "bezier", points = { { 0.4, 0 }, { 1, 1 } } })

-- Fenêtres : apparaissent en grossissant légèrement, se replacent en glissant.
hl.animation({ leaf = "windows", enabled = true, speed = 3.2, bezier = "drift" })
hl.animation({ leaf = "windowsIn", enabled = true, speed = 3.4, bezier = "launch", style = "popin 90%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.6, bezier = "brake", style = "popin 92%" })
hl.animation({ leaf = "windowsMove", enabled = true, speed = 3.0, bezier = "drift" })

-- Fondus courts : la sortie est plus rapide que l'entrée.
hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.9, bezier = "drift" })
hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.3, bezier = "brake" })

-- Bordure : le dégradé violet → cyan arrive vite sur la fenêtre active.
hl.animation({ leaf = "border", enabled = true, speed = 4.2, bezier = "drift" })

-- Bureaux : glissement latéral avec un léger fondu (Omarchy les change sans animation).
hl.animation({ leaf = "workspaces", enabled = true, speed = 3.0, bezier = "drift", style = "slidefade 12%" })
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 3.0, bezier = "drift", style = "slidefadevert 12%" })

-- Couleur visible quand aucun fond n'est encore chargé (démarrage, relance de Wallpaper Engine).
hl.config({ misc = { background_color = "rgb(120a24)" } })

-- Curseur « Tokto-Neon » (lavande, contour violet nuit), installé dans
-- ~/.local/share/icons/Tokto-Neon (hyprcursor + xcursor).
-- Revenir en arrière : supprimer ces 2 lignes, `hyprctl setcursor default 24`,
-- `gsettings set org.gnome.desktop.interface cursor-theme default`
-- et supprimer ~/.local/share/icons/default.
hl.env("XCURSOR_THEME", "Tokto-Neon")
hl.env("HYPRCURSOR_THEME", "Tokto-Neon")
