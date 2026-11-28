#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

if ! /usr/bin/python3 -c 'import numpy, PIL, PySide6.QtOpenGL' >/dev/null 2>&1; then
  echo 'Dépendances manquantes : python-numpy, python-pillow ou pyside6.' >&2
  exit 1
fi

dest="$HOME/.local/share/tokto-screensaver"
suffix=".bak.$(date +%s%N)"
copy() {
  local mode=$1 src=$2 dst=$3
  if [[ ! -L $dst && -f $dst ]] && [[ $(stat -c %a -- "$dst") == "$mode" ]] && cmp -s -- "$src" "$dst"; then
    return
  fi
  install -D -b -S "$suffix" -m "$mode" -- "$src" "$dst"
}

for file in tokto_art.py tokto_fxsheet.py tokto_saver.py tokto_scene.py; do
  copy 644 "$file" "$dest/$file"
done
copy 755 bin/tokto-screensaver "$HOME/.local/bin/tokto-screensaver"
copy 755 bin/omarchy-launch-screensaver "$dest/bin/omarchy-launch-screensaver"
copy 755 bin/tokyo-screensaver-recover "$HOME/.config/omarchy/hooks/post-boot.d/tokyo-screensaver-recover"

# Bash reads only the first existing login profile. Do not shadow it with a new file.
profile="$HOME/.bash_profile"
for candidate in "$HOME/.bash_profile" "$HOME/.bash_login" "$HOME/.profile"; do
  if [[ -f $candidate ]]; then profile=$candidate; break; fi
done
entry='export PATH="$HOME/.local/share/tokto-screensaver/bin:$HOME/.local/bin:$PATH"'
if ! grep -Fxq -- "$entry" "$profile" 2>/dev/null; then
  [[ ! -e $profile ]] || cp -p -- "$profile" "$profile$suffix"
  printf '\n# Tokyo Screensaver (Omarchy launches it via bash -lc)\n%s\n' "$entry" >> "$profile"
fi
printf '%s\n' 'Tokyo Screensaver installé pour Tokyo JDM Theme. Aucun thème ni délai modifié.'
