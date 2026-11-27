# Liquid glass : section [polkit] d'omarchy-shell plus translucide, pour tous les thèmes.
# Omarchy la rend à chaque changement de thème et remplace la section générée.
# Copiée du template d'Omarchy (default/themed/shell.toml.tpl) ; supprimez ce fichier pour revenir au réglage d'origine.
# Polkit authentication prompt (sudo/password dialogs). scrim is the
# darkening layer behind the card; background is the card itself.
# text-error tints the lock icon, password text, and placeholder when
# authentication fails. border-alpha applies to both border and
# border-error (the two states are mutually exclusive in time).
background       = "{{ background }}"
background-alpha = 0.65
text             = "{{ foreground }}"
text-error       = "{{ red }}"
border           = "hyprland.active-border"
border-error     = "{{ red }}"
border-alpha     = 1.0
scrim            = "{{ background }}"
scrim-alpha      = 0.3
# accent is the lock-icon glyph color + text-selection tint.
accent           = "{{ accent }}"
