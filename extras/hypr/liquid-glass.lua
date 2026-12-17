-- Liquid glass : un verre plus clair et plus translucide que le « Glassy »
-- d'Omarchy, avec des coins arrondis continus.
-- Chargé dans hyprland.lua APRÈS les bascules d'Omarchy (default.hypr.toggles),
-- sinon le flou de « Glassy » repasserait par-dessus ces réglages.
-- Pour revenir en arrière : supprimer la ligne require("hypr.liquid-glass")
-- dans hyprland.lua, puis `omarchy hyprland window transparency transparent`.

hl.config({
  decoration = {
    -- Coins arrondis « continus » (forme squircle) plutôt qu'en quart de cercle.
    rounding = 15,
    rounding_power = 3.5,

    blur = {
      enabled = true,
      size = 8,
      passes = 3,
      new_optimizations = true,
      xray = false,
      -- Plus lumineux que le Glassy d'origine (0.75) : le verre éclaire au lieu d'assombrir.
      brightness = 0.95,
      contrast = 1.0,
      noise = 0.015,
      vibrancy = 0.4,
      vibrancy_darkness = 0.2,
      popups = true,
      special = true,
    },
  },
})

-- Le dock n'est pas dans la liste de « Glassy » : on floute aussi ce qu'il y a
-- derrière sa plaque de verre.
hl.layer_rule({
  match = { namespace = "^(omarchy-dock|omarchy-dock-apps)$" },
  blur = true,
  ignore_alpha = 0.3,
})

-- Transparence de toutes les fenêtres, comme le Glassy d'Omarchy 4.6 (0.75 sur
-- le portable), un peu plus prononcée ici. Remplace aussi la règle Hermes de
-- looknfeel.lua (chargée avant). Pour revenir en arrière : supprimer ces lignes.
o.window(".*", { opacity = "0.86 0.86" })
-- Hermes garde 0.70 : sa propre interface est déjà sombre et pleine, c'est la référence.
o.window("com\\.nousresearch\\.hermes", { opacity = "0.70 0.70" })
-- Sauf Helium (vidéos) : opaque, comme avant.
o.window("^helium$", { opacity = "1 1" })
