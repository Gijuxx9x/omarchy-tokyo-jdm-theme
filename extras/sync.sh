#!/usr/bin/env bash
# Parts of the theme that live outside the theme folder.
#   ./sync.sh          copy the live files into extras/ (run before a commit)
#   ./sync.sh restore  put extras/ back in place on a fresh install
set -euo pipefail
cd "$(dirname "$0")"
MAP=(
  "lock-designs:$HOME/.config/omarchy/lock-designs"
  "lock-explorer.json:$HOME/.config/omarchy/lock-explorer.json"
  "themed:$HOME/.config/omarchy/themed"
  "hypr/neon-citypop.lua:$HOME/.config/hypr/neon-citypop.lua"
  "hypr/looknfeel.lua:$HOME/.config/hypr/looknfeel.lua"
  "hypr/liquid-glass.lua:$HOME/.config/hypr/liquid-glass.lua"
  "icons/Tokto-Neon:$HOME/.local/share/icons/Tokto-Neon"
  "vesktop/quickCss.css:$HOME/.var/app/dev.vencord.Vesktop/config/vesktop/settings/quickCss.css"
)
for m in "${MAP[@]}"; do
  rel=${m%%:*} live=${m#*:}
  if [ "${1:-sync}" = restore ]; then src=$rel dst=$live del=; else src=$live dst=$rel del=--delete; fi
  mkdir -p "$(dirname "$dst")"
  if [ -d "$src" ]; then rsync -a $del --exclude='*.bak*' "$src/" "$dst/"; else cp -a "$src" "$dst"; fi
done
if [ "${1:-sync}" = restore ]; then
  gsettings set org.gnome.desktop.wm.preferences button-layout ':minimize,close'
fi
echo "ok (${1:-sync})"
