#!/bin/bash
# Render the Atlas boot screen (the disk password prompt) from an Atlas theme.
#
#   plymouth/build.sh THEME_DIR OUTDIR [IMAGE_DIR]
#
# THEME_DIR needs lock.png, colors.toml and shell.toml (its [lock] colours).
# IMAGE_DIR is where the theme will be read from at boot, which is where
# install.sh puts it.

set -euo pipefail

theme=${1:?usage: build.sh THEME_DIR OUTDIR [IMAGE_DIR]}
out=${2:?usage: build.sh THEME_DIR OUTDIR [IMAGE_DIR]}
image_dir=${3:-/usr/share/plymouth/themes/atlas}
here=$(cd "$(dirname "$0")" && pwd)
font=$(fc-match -f '%{file}' "Iosevka Nerd Font Mono:style=Regular")

for file in lock.png colors.toml shell.toml; do
  [[ -f $theme/$file ]] || { echo "build.sh: $theme has no $file" >&2; exit 1; }
done

# A key from one [section] of a TOML file (no section: top level).
toml() {
  awk -v section="$2" -v key="$3" '
    /^\[/ { current = $0; gsub(/[][[:space:]]/, "", current); next }
    current == section && $1 == key { sub(/^[^=]*=[[:space:]]*"/, ""); sub(/".*/, ""); print; exit }
  ' "$1"
}

# "#rrggbb" as Plymouth's 0..1 floats: "r, g, b".
floats() {
  local hex=${1#\#}
  awk -v r=$((16#${hex:0:2})) -v g=$((16#${hex:2:2})) -v b=$((16#${hex:4:2})) \
    'BEGIN { printf "%.3f, %.3f, %.3f", r / 255, g / 255, b / 255 }'
}

background=$(toml "$theme/colors.toml" "" background)
text=$(toml "$theme/shell.toml" lock text)
placeholder=$(toml "$theme/shell.toml" lock placeholder)
error=$(toml "$theme/shell.toml" lock text-error)
line=$(toml "$theme/shell.toml" lock border-active)

# Sizes are the lock screen's at scale 1.6 (2880x1800, 1125 logical px tall):
# caption 14 px with 4 px tracking, dots 17 px, leader 6 px.
label() {
  magick -background none -fill "$2" -font "$font" -pointsize 22.4 -kerning 6.4 \
    label:"$3" -trim +repage "$out/$1"
}

disc() {
  magick -size 80x80 xc:none -fill "$2" -draw "circle 40,40 40,1" -resize 10x10 "$out/$1"
}

mkdir -p "$out"
cp "$theme/lock.png" "$out/background.png"
label placeholder.png "$placeholder" "PASSWORD"
for n in 1 2 3 4 5 6 7 8 9; do
  label "failed-$n.png" "$error" "AUTHENTICATION FAILED · $n"
done
magick -background none -fill "$text" -font "$font" -pointsize 27.2 label:"●" -trim +repage "$out/dot.png"
magick -size 1x1 "xc:$line" "$out/rule.png"
magick -size 1x1 "xc:$error" "$out/rule-error.png"
disc leader.png "$line"
disc leader-error.png "$error"

bg=$(floats "$background")
fg=$(floats "$text")
sed -e "s/BG_R, BG_G, BG_B/$bg/" -e "s/TEXT_R, TEXT_G, TEXT_B/$fg/" "$here/atlas.script" >"$out/atlas.script"
sed -e "s|@IMAGE_DIR@|$image_dir|g" "$here/atlas.plymouth" >"$out/atlas.plymouth"
