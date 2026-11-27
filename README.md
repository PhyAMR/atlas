# Atlas

The generator behind the **Atlas** themes for [Omarchy](https://omarchy.org)
([Atlas Solitude](https://github.com/PhyAMR/omarchy-atlas-solitude), dark, and
[Atlas Ink](https://github.com/PhyAMR/omarchy-atlas-ink), light e-ink), plus the
birds screensaver.

- **Wallpapers:** eleven procedural "plates" of the world (engine, fern,
  nautilus, dragonfly, turbofan, flower, fish, earth, tree, beetle,
  radiolarian) on a drafting sheet, rendered in both palettes at 2880×1800.
  Each subject is a point cloud in the style of the creatures animated on
  [plugins.omarchy.org](https://plugins.omarchy.org): thousands of faint square
  dots along strands over folded 3D surfaces, held still. The original line
  drawings are still available (`STYLE=line`). Rendering is deterministic: the
  same code gives byte-identical PNGs.
- **Screensaver:** a murmuration of starlings in thin braille strokes (boids),
  coloured by the current Omarchy theme. It opens the same window class as
  Omarchy's screensaver, so the idle service's dismiss/lock logic keeps working.

You don't need this repo to *use* the themes: they ship their rendered
wallpapers. You need it to change the plates or to get the screensaver.

## Requirements

`python3` (standard library only), `rsvg-convert` (librsvg), ImageMagick
(`magick`), and the Iosevka Nerd Font for the labels (falls back to any
monospace font).

## Screensaver

```bash
make install          # links ~/.local/bin/atlas-screensaver
atlas-screensaver force
```

To use it as the idle screensaver, set it in `~/.config/omarchy/shell.json`
with [Idle Plus](https://github.com/PhyAMR/omarchy-idle):

```json
"idle": { "screensaverCommand": "$HOME/.local/bin/atlas-screensaver" }
```

`ATLAS_SCREENSAVER_FONT_SIZE` (default 9) sets the terminal font size; smaller
is finer.

## Wallpapers

```bash
make wallpapers                                  # into the installed themes
make wallpapers STYLE=line                       # the original line drawings
make wallpapers SOLITUDE=~/code/omarchy-atlas-solitude INK=~/code/omarchy-atlas-ink
python3 render.py /tmp/out fern tree             # just some plates, both palettes
python3 render.py --style line /tmp/out fern
```

`make wallpapers` replaces each theme's `backgrounds/*.png` and `preview.png`;
commit them in the theme repos. Palettes are in `atlas.py` (`PALETTES`), the
point-cloud subjects in `cloud_plates.py` (drawn and rasterised by `cloud.py`,
dot opacity per palette in its `STYLE`), the line plates in `plate_*.py`, and
their order in `plates.py`.

## Lock screen

`lock.py` draws *Arbor mentis*, a tree whose crown is a brain, its leaves taking
flight as birds. It uses the plate palettes but no drafting frame, and leaves the
left third empty for the clock and password line. `make wallpapers` also writes
it to each theme as `lock.png`; `make lock` renders only that.

Omarchy's own lock screen shows the blurred wallpaper and ignores `lock.png`.
Using the image needs a clone of the lock plugin (`omarchy plugin clone
omarchy.lock`) whose `LockView.qml` loads
`~/.local/state/omarchy/current/theme/lock.png`, and falls back to the
wallpaper for themes without one.

## Boot screen

The lock screen only runs once you are logged in. With disk encryption and
autologin, the first thing a reboot shows is the disk password prompt, which is
Plymouth's. `plymouth/` is a Plymouth theme in the lock screen's style: the
current theme's `lock.png` with the password hairline where the lock puts it,
which fills as a progress bar once the password is in. It has no clock, since
Plymouth has none.

```bash
make plymouth                  # build from the current theme, install, rebuild the initramfs
```

The theme is a snapshot: after switching between Atlas themes, or re-rendering
`lock.png`, run it again. `install.sh` also sets `DeviceScale=1` in
`/etc/plymouth/plymouthd.conf` so the image is drawn pixel for pixel on a HiDPI
panel. `omarchy plymouth reset` (or any `omarchy plymouth set`) brings back the
stock theme; remove the `DeviceScale` line too if you do.

## License

MIT, see [LICENSE](LICENSE).
