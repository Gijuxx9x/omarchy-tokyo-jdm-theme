#!/usr/bin/env bash
set -euo pipefail
src=$(realpath "$1")
HOME=$(mktemp -d)
export HOME
trap 'rm -r -- "$HOME"' EXIT
printf 'export PROFILE_PRESERVED=yes\n' > "$HOME/.profile"
[[ -f "$src/install.sh" ]] || { echo 'FAIL: no bundled installer'; exit 1; }
bash "$src/install.sh"
[[ ! -e "$HOME/.bash_profile" ]]
launcher="$HOME/.local/share/tokto-screensaver/bin/omarchy-launch-screensaver"
cli="$HOME/.local/bin/tokto-screensaver"
[[ -x $launcher && -x $cli ]]
[[ $(bash --login -c 'printf "%s:%s" "$PROFILE_PRESERVED" "$(command -v omarchy-launch-screensaver)"') == "yes:$launcher" ]]
[[ $(bash --login -c 'command -v tokto-screensaver') == "$cli" ]]
bash "$src/install.sh"
[[ $(grep -Fc 'export PATH="$HOME/.local/share/tokto-screensaver/bin:$HOME/.local/bin:$PATH"' "$HOME/.profile") == 1 ]]
[[ -x "$HOME/.config/omarchy/hooks/post-boot.d/tokyo-screensaver-recover" ]]
shopt -s nullglob
backups=("$launcher".bak.*)
[[ ${#backups[@]} == 0 ]]
for name in tokto_art.py tokto_fxsheet.py tokto_saver.py tokto_scene.py; do
  cmp "$src/$name" "$HOME/.local/share/tokto-screensaver/$name"
done
for forbidden in '*__pycache__*' '*atlas-*.npy*' '*.bak.*'; do
  [[ -z $(find "$HOME/.local/share/tokto-screensaver" -name "$forbidden" -print -quit) ]]
done
# Prevent the real stock/Hyprland processes from opening on the user's desktop.
printf 'exec() { printf "stock:%%s:%%s\\n" "$1" "${2-}"; exit; }; pgrep() { echo tokyo >&3; exit; }\n' > "$HOME/probe"
theme="$HOME/.local/state/omarchy/current/theme.name"
mkdir -p "$(dirname "$theme")"
stock=stock:/usr/share/omarchy/bin/omarchy-launch-screensaver
[[ $(BASH_ENV="$HOME/probe" bash "$launcher") == "$stock:" ]]
for slug in tokyo-jdm omarchy-tokyo-jdm-theme tokto-jdm tokto-jdm-style-theme omarchy-tokto-jdm-theme; do
  printf '%s\n' "$slug" > "$theme"
  [[ $(BASH_ENV="$HOME/probe" bash "$launcher" 3>&1) == tokyo ]]
done
printf '%s\n' catppuccin > "$theme"
[[ $(BASH_ENV="$HOME/probe" bash "$launcher" force) == "$stock:force" ]]
[[ $(BASH_ENV="$HOME/probe" TOKTO_SCREENSAVER_TEST=1 bash "$launcher" force 3>&1) == tokyo ]]
"$cli" off
[[ $(BASH_ENV="$HOME/probe" TOKTO_SCREENSAVER_TEST=1 bash "$launcher" force) == "$stock:force" ]]
"$cli" on
printf '# existing local customization\n' >> "$launcher"
bash "$src/install.sh"
backups=("$launcher".bak.*)
[[ ${#backups[@]} == 1 ]]
grep -Fq '# existing local customization' "${backups[0]}"
cmp "$src/bin/omarchy-launch-screensaver" "$launcher"
echo 'PASS: installation, repeat, profiles, backups, active theme, stock fallback and toggles'
