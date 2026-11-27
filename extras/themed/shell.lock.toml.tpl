# Liquid glass : section [lock] d'omarchy-shell plus translucide, pour tous les thèmes.
# Omarchy la rend à chaque changement de thème et remplace la section générée.
# Copiée du template d'Omarchy (default/themed/shell.toml.tpl) ; supprimez ce fichier pour revenir au réglage d'origine.
# Lock screen password input. background/background-alpha control the
# centered input field card; border/border-active/border-error cycle
# through idle, typing/authenticating, and wrong-password states.
# border-alpha applies to all three border states (they are mutually
# exclusive in time).
background       = "{{ background }}"
background-alpha = 0.45
text             = "{{ foreground }}"
placeholder      = "{{ mix foreground background 34% }}"
text-error       = "{{ red }}"
border           = "hyprland.active-border"
border-active    = "hyprland.active-border"
border-error     = "{{ red }}"
border-alpha     = 0.7
# selection is the text-selection tint inside the input field.
selection        = "{{ accent }}"
selection-alpha  = 0.45
