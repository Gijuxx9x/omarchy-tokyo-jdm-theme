# Skin Hermes "omarchy" - variante Neon x City Pop du modele Omarchy (default/themed/hermes.yaml.tpl).
# ASCII uniquement : Omarchy refuse le skin s'il contient un accent.
# Libelles en magenta du theme (lavande), alertes et nombres en orange (peche city pop),
# texte secondaire eclairci (lisible a travers le verre), invite dans l'accent.
# Supprimez ce fichier pour revenir au skin d'origine.
name: omarchy
description: Omarchy system theme
colors:
  background: "{{ background }}"
  ui_text: "{{ foreground }}"
  ui_primary: "{{ accent }}"
  ui_accent: "{{ accent }}"
  ui_border: "{{ muted }}"
  ui_label: "{{ magenta }}"
  ui_ok: "{{ green }}"
  ui_warn: "{{ orange }}"
  ui_error: "{{ red }}"
  ui_tool: "{{ cyan }}"
  ui_thinking: "{{ mix muted foreground 35% }}"
  banner_border: "{{ magenta }}"
  banner_title: "{{ accent }}"
  banner_accent: "{{ accent }}"
  banner_dim: "{{ mix muted foreground 35% }}"
  banner_text: "{{ foreground }}"
  prompt: "{{ accent }}"
  input_rule: "{{ muted }}"
  response_border: "{{ mix magenta background 30% }}"
  shell_dollar: "{{ orange }}"
  selection_bg: "{{ selection }}"
  session_label: "{{ magenta }}"
  session_border: "{{ muted }}"
  status_bar_bg: "{{ dark_background }}"
  status_bar_text: "{{ foreground }}"
  status_bar_strong: "{{ accent }}"
  status_bar_dim: "{{ mix muted foreground 35% }}"
  status_bar_good: "{{ green }}"
  status_bar_warn: "{{ orange }}"
  status_bar_bad: "{{ red }}"
  status_bar_critical: "{{ bright_red }}"
  voice_status_bg: "{{ dark_background }}"
  completion_menu_bg: "{{ mix background magenta 8% }}"
  completion_menu_current_bg: "{{ selection }}"
  completion_menu_meta_bg: "{{ mix background magenta 8% }}"
  completion_menu_meta_current_bg: "{{ selection }}"
  diff_added: "{{ mix background green 15% }}"
  diff_removed: "{{ mix background red 15% }}"
  diff_added_word: "{{ green }}"
  diff_removed_word: "{{ red }}"
  syntax_string: "{{ green }}"
  syntax_number: "{{ orange }}"
  syntax_keyword: "{{ magenta }}"
  syntax_comment: "{{ mix muted foreground 35% }}"
# Volet de gauche et onglets : texte presque blanc au lieu du gris (demande Gijux99, 2026-11-30).
customCSS: |
  [data-slot="sidebar"], [role="tablist"] {
    --ui-text-secondary: color-mix(in srgb, var(--ui-base) 96%, transparent);
    --ui-text-tertiary: color-mix(in srgb, var(--ui-base) 92%, transparent);
    --ui-text-quaternary: color-mix(in srgb, var(--ui-base) 78%, transparent);
    --color-muted-foreground: color-mix(in srgb, var(--ui-base) 92%, transparent);
  }
