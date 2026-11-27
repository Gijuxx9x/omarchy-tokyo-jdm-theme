# Liquid glass : section [popups] d'omarchy-shell plus translucide, pour tous les thèmes.
# Omarchy la rend à chaque changement de thème et remplace la section générée.
# Copiée du template d'Omarchy (default/themed/shell.toml.tpl) ; supprimez ce fichier pour revenir au réglage d'origine.
# Neon x City Pop : lisere degrade plus net (0.8).
# Shared by every bar flyout (dropdowns, OSD, popup cards).
# Border accepts either a solid color or a Hyprland-style gradient. Border
# widths accept one CSS-style scalar/list: N, "Y X", "T X B", or "T R B L";
# individual border-width-top/right/bottom/left keys override the list.
background       = "{{ background }}"
background-alpha = 0.55
text             = "{{ foreground }}"
border           = "hyprland.active-border"
border-alpha     = 0.8
# border-width     = 2
