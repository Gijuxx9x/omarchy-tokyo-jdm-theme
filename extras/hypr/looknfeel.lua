-- Change the default Omarchy look'n'feel.

-- Opt another application in to Omarchy's standard transparency.
-- Find its class with: hyprctl clients
-- o.transparent_window("my-app")
-- o.transparent_window("my-app", "0.9 0.85") -- Custom active/inactive opacity.

-- https://wiki.hypr.land/Configuring/Basics/Variables/#general
-- hl.config({
--   general = {
--     -- No gaps between windows or borders.
--     gaps_in = 0,
--     gaps_out = 0,
--     border_size = 0,
--
--     -- Change to niri-like side-scrolling layout.
--     layout = "scrolling",
--   },
-- })

-- https://wiki.hypr.land/Configuring/Basics/Variables/#decoration
-- hl.config({
--   decoration = {
--     -- Use round window corners.
--     rounding = 8,
--
--     -- Dim unfocused windows (0.0 = no dim, 1.0 = fully dimmed).
--     dim_inactive = true,
--     dim_strength = 0.15,
--   },
-- })

-- https://wiki.hypr.land/Configuring/Basics/Variables/#animations
-- hl.config({
--   animations = {
--     -- Disable all animations.
--     enabled = false,
--   },
-- })

-- https://wiki.hypr.land/Configuring/Basics/Variables/#layout
-- hl.config({
--   layout = {
--     -- Avoid overly wide single-window layouts on wide screens.
--     single_window_aspect_ratio = { 1, 1 },
--   },
-- })

-- https://wiki.hypr.land/Configuring/Layouts/Scrolling-Layout/
-- hl.config({
--   scrolling = {
--     -- See only one column per screen instead of two.
--     column_width = 0.97,
--   },
-- })

-- Hermes Agent Desktop : même verre que les terminaux (flou liquid-glass).
-- Aligné sur foot (fond alpha 0.65 × 0.985/0.96) ; ajusté à 0.78 / 0.74 pour la lisibilité. Pour revenir en arrière : supprimer cette ligne.
o.transparent_window("com\\.nousresearch\\.hermes", "0.78 0.74")


-- Hermes Agent Desktop toujours en mosaïque : mêmes marges que les autres fenêtres.
o.window("com\\.nousresearch\\.hermes", { tile = true })

-- Marges au minimum : fenêtres collées aux bords de l écran, 2 entre elles ; les coins arrondis restent.
hl.config({ general = { gaps_in = 1, gaps_out = 0 } })

-- Use application-provided controls instead of reserving a second titlebar.
do
  local paths = require("default.hypr.paths")
  local file = io.open(paths.state_home .. "/omarchy/current/theme.name", "r")
  local theme = file and file:read("*l")
  if file then file:close() end
  if theme == "tokyo-jdm" or theme == "tokto-jdm" or theme == "tokto-jdm-style-theme"
      or theme == "omarchy-tokyo-jdm-theme" or theme == "omarchy-tokto-jdm-theme" then
    local modes = require("default.hypr.workspace-modes")
    local apply = modes.apply
    modes.apply = function()
      apply()
      if hl.get_config("plugin.hyprbars.enabled") ~= nil then
        hl.config({ plugin = { hyprbars = { enabled = false } } })
      end
    end
  end
end
