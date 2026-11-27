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

-- Marges réduites : 3 entre fenêtres, 6 autour, 2 sous la barre (au lieu de 5 / 10).
hl.config({ general = { gaps_in = 3, gaps_out = { top = 2, right = 6, bottom = 6, left = 6 } } })
