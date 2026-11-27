#!/bin/bash
# Install a built Atlas boot screen and rebuild the initramfs. Run as root:
#
#   sudo plymouth/install.sh OUTDIR
#
# Undo with `omarchy plymouth reset`, which puts the stock Omarchy theme back.

set -euo pipefail

src=${1:?usage: install.sh OUTDIR}
dest=/usr/share/plymouth/themes/atlas

(( EUID == 0 )) || { echo "install.sh: run as root" >&2; exit 1; }
[[ -f $src/atlas.plymouth && -f $src/atlas.script && -f $src/background.png ]] ||
  { echo "install.sh: $src is not a built theme (run build.sh first)" >&2; exit 1; }

rm -rf "$dest"
install -d -o 0 -g 0 -m 0755 "$dest"
install -o 0 -g 0 -m 0644 "$src"/* "$dest/"

plymouth-set-default-theme atlas

# Plymouth draws a HiDPI panel at scale 2 and upscales every image, which blurs
# the line art. At scale 1 the images land pixel for pixel.
conf=/etc/plymouth/plymouthd.conf
if grep -q '^DeviceScale=' "$conf"; then
  sed -i 's/^DeviceScale=.*/DeviceScale=1/' "$conf"
else
  sed -i '/^\[Daemon\]/a DeviceScale=1' "$conf"
fi

if command -v limine-mkinitcpio >/dev/null; then
  limine-mkinitcpio
else
  mkinitcpio -P
fi
