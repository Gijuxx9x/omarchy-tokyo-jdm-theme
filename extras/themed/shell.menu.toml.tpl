# Liquid glass : section [menu] d'omarchy-shell plus translucide, pour tous les thèmes.
# Omarchy la rend à chaque changement de thème et remplace la section générée.
# Copiée du template d'Omarchy (default/themed/shell.toml.tpl) ; supprimez ce fichier pour revenir au réglage d'origine.
# Neon x City Pop : lisere degrade complet, ligne choisie = voile lavande ({{ magenta }}) + texte accent.
# Cards, rows, and selected-row treatment. Alpha companions (where present)
# go from 0 (invisible) to 1 (opaque). scrim is the full-screen dim layer
# behind the card. Clipboard and emojis inherit these tokens.
background                = "{{ background }}"
background-alpha          = 0.52
text                      = "{{ foreground }}"
border                    = "hyprland.active-border"
border-alpha              = 0.8
scrim                     = "{{ background }}"
scrim-alpha               = 0.22
selected-background       = "{{ magenta }}"
selected-background-alpha = 0.22
selected-text             = "{{ accent }}"
selected-border           = "hyprland.active-border"
selected-border-alpha     = 0.6
