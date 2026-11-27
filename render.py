"""Render atlas plates: python3 render.py [--style cloud|line] OUTDIR [plate ...]

cloud (default) draws each subject as a point cloud (cloud_plates.py), line
the original technical drawings (plate_*.py). Both write the same files,
OUTDIR/{dark,light}/NN-name.png.
"""
import os
import subprocess
import sys

from plates import PLATES

args = sys.argv[1:]
style = "cloud"
if args[:1] == ["--style"]:
    style, args = args[1], args[2:]
if style not in ("cloud", "line"):
    sys.exit(f"unknown style {style!r}: use cloud or line")
out = args[0]
names = args[1:] or list(PLATES)
order = list(PLATES)
if style == "cloud":
    from cloud_plates import CLOUDS
for name in names:
    idx = order.index(name) + 1
    if style == "cloud":
        cloud, sheet = CLOUDS[name]()
    else:
        plate = PLATES[name]()
    for pal in ("dark", "light"):
        d = os.path.join(out, pal)
        os.makedirs(d, exist_ok=True)
        png = os.path.join(d, f"{idx:02d}-{name}.png")
        if style == "cloud":
            cloud.render(sheet, png, pal)
        else:
            svg = png[:-4] + ".svg"
            with open(svg, "w") as fh:
                fh.write(plate.svg(pal))
            subprocess.run(["rsvg-convert", "-o", png, svg], check=True)
            os.remove(svg)
        print(png)
