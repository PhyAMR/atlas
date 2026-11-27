"""Atlas clouds: the plates' subjects drawn as parametric point clouds.

The style of the creatures on plugins.omarchy.org: thousands of tiny square
dots, mostly faint, laid along strands that sweep over folded 3D surfaces, so
the brightness gathers where surfaces turn edge-on. Every 13th dot is denser,
every 19th takes the accent colour and every 29th is larger, counted across the
whole subject. The dots are composited over the drafting sheet of the plate.

A subject is built in its own 3D units, projected through a View, then
rasterised with a box filter into an optical-depth buffer, so overlapping dots
accumulate exactly as repeated source-over draws would.
"""

import math
import os
import subprocess
import tempfile
from array import array

from atlas import PALETTES, Plate, W, H

TAU = math.pi * 2

# Opacity of one dot per palette; dense dots count 1.75 dots.
STYLE = {
    "dark": {"ink": "body", "alpha": 0.34},
    "light": {"ink": "body", "alpha": 0.40},
}


class View:
    """Rotate (yaw about Y, pitch about X, roll about Z), scale, light perspective."""

    def __init__(self, cx, cy, scale, yaw=0.0, pitch=0.0, roll=0.0, persp=0.0):
        self.cx, self.cy, self.scale, self.persp = cx, cy, scale, persp
        cyw, syw = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        cr, sr = math.cos(roll), math.sin(roll)
        self.m = (cyw, syw, cp, sp, cr, sr)

    def __call__(self, p):
        x, y, z = p
        cyw, syw, cp, sp, cr, sr = self.m
        x, z = x * cyw + z * syw, -x * syw + z * cyw
        y, z = y * cp - z * sp, y * sp + z * cp
        x, y = x * cr - y * sr, x * sr + y * cr
        k = 1.0 / (1.0 + self.persp * z) if self.persp else 1.0
        return self.cx + x * self.scale * k, self.cy + y * self.scale * k, z


class Cloud:
    def __init__(self, view, spacing=6.5, depth_fade=0.0):
        self.view = view
        self.spacing = spacing          # target dot spacing along a strand, screen px
        self.depth_fade = depth_fade    # dim far dots: alpha *= 1 - depth_fade * (z - zmin) / span
        self.pts = []                   # (sx, sy, z, alpha, accent)

    def at(self, p):
        """Screen position of a 3D point, for callouts."""
        x, y, _ = self.view(p)
        return x, y

    def strand(self, poly, alpha=1.0, fade=None, accent=False, spacing=None):
        """Dots along a 3D polyline, evenly spaced by 3D arc length.

        Spacing is set in screen px at the view's scale, so foreshortened runs
        come out denser, as on the website. fade(t) scales alpha along t in 0..1.
        """
        if len(poly) < 2:
            return
        step = (spacing or self.spacing) / self.view.scale
        seg = [math.dist(poly[i], poly[i + 1]) for i in range(len(poly) - 1)]
        total = sum(seg)
        if total <= 0:
            return
        n = max(1, int(total / step))
        i, acc = 0, 0.0
        for k in range(n + 1):
            s = k * total / n
            while i < len(seg) - 1 and acc + seg[i] < s:
                acc += seg[i]
                i += 1
            t = (s - acc) / seg[i] if seg[i] else 0.0
            a, b = poly[i], poly[i + 1]
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
            x, y, z = self.view(p)
            al = alpha * (fade(k / n) if fade else 1.0)
            if al > 0:
                self.pts.append((x, y, z, al, accent))

    def curve(self, fn, n=200, t0=0.0, t1=1.0, **kw):
        """Strand along fn(t) -> (x, y, z) for t in t0..t1."""
        self.strand([fn(t0 + (t1 - t0) * i / n) for i in range(n + 1)], **kw)

    def surface(self, fn, rows, n=160, along="u", u=(0.0, 1.0), v=(0.0, 1.0), **kw):
        """Strands over fn(u, v): `rows` strands of constant v (along u) or constant u."""
        for r in range(rows):
            w = r / (rows - 1) if rows > 1 else 0.5
            if along == "u":
                vv = v[0] + (v[1] - v[0]) * w
                self.curve(lambda t: fn(t, vv), n, u[0], u[1], **kw)
            else:
                uu = u[0] + (u[1] - u[0]) * w
                self.curve(lambda t: fn(uu, t), n, v[0], v[1], **kw)

    def sphere_spiral(self, c, r, turns=40, n=4000, phase=0.0, sign=1, squash=(1, 1, 1), **kw):
        """A loxodrome-like spiral from pole to pole: one strand covering a sphere."""
        def f(t):
            ph = math.acos(1 - 2 * t)
            th = sign * TAU * turns * t + phase
            return (c[0] + r * squash[0] * math.sin(ph) * math.cos(th),
                    c[1] - r * squash[1] * math.cos(ph),
                    c[2] + r * squash[2] * math.sin(ph) * math.sin(th))
        self.curve(f, n, **kw)

    def tube(self, spine, radius, turns=30, n=2000, phase=0.0, twist=1, rings=0, ring_alpha=0.9, **kw):
        """A helix wound around spine(t) with radius(t): a hollow tube of strands.

        rings > 0 adds that many cross-section rings (segment boundaries).
        """
        frames = _frames(spine, 240)

        def at(t, ang):
            p, nrm, bin_ = _frame_at(frames, t)
            r = radius(t)
            ca, sa = math.cos(ang), math.sin(ang)
            return (p[0] + r * (nrm[0] * ca + bin_[0] * sa),
                    p[1] + r * (nrm[1] * ca + bin_[1] * sa),
                    p[2] + r * (nrm[2] * ca + bin_[2] * sa))

        self.curve(lambda t: at(t, twist * TAU * turns * t + phase), n, **kw)
        for k in range(rings):
            t = (k + 0.5) / rings
            self.curve(lambda a: at(t, a), 90, 0, TAU, alpha=ring_alpha * kw.get("alpha", 1.0))

    # -- output -----------------------------------------------------------
    def render(self, plate, out_png, palette):
        """Composite the cloud over the plate's sheet (plate.svg) into out_png."""
        ink, acc = self.raster()
        st = STYLE[palette]
        pal = PALETTES[palette]
        with tempfile.TemporaryDirectory() as tmp:
            svg = os.path.join(tmp, "sheet.svg")
            base = os.path.join(tmp, "sheet.png")
            with open(svg, "w") as fh:
                fh.write(plate.svg(palette))
            subprocess.run(["rsvg-convert", "-o", base, svg], check=True)
            masks = []
            for name, buf, k in (("ink", ink, 1.0), ("acc", acc, 1.15)):
                path = os.path.join(tmp, name + ".gray")
                with open(path, "wb") as fh:
                    fh.write(_mask(buf, st, k))
                masks.append(path)
            subprocess.run(["magick", base,
                            "(", "-size", f"{W}x{H}", f"xc:{pal[st['ink']]}",
                            "(", "-size", f"{W}x{H}", "-depth", "8", f"gray:{masks[0]}", ")",
                            "-alpha", "off", "-compose", "CopyOpacity", "-composite", ")",
                            "-compose", "Over", "-composite",
                            "(", "-size", f"{W}x{H}", f"xc:{pal['accent']}",
                            "(", "-size", f"{W}x{H}", "-depth", "8", f"gray:{masks[1]}", ")",
                            "-alpha", "off", "-compose", "CopyOpacity", "-composite", ")",
                            "-compose", "Over", "-composite",
                            "-alpha", "off", "-strip", "-define", "png:exclude-chunks=date,time",
                            out_png], check=True)

    def raster(self):
        """Per-pixel dot weights (ink, accent), computed once and shared by both palettes."""
        if not hasattr(self, "_raster"):
            ink = array("f", bytes(4 * W * H))
            acc = array("f", bytes(4 * W * H))
            zs = [p[2] for p in self.pts]
            zmin, zmax = (min(zs), max(zs)) if zs else (0, 1)
            span = (zmax - zmin) or 1.0
            for idx, (x, y, z, al, accent) in enumerate(self.pts):
                buf = acc if (accent or idx % 19 == 0) else ink
                df = 1.0 - self.depth_fade * (z - zmin) / span
                _splat(x, y, idx % 29 == 0, idx % 13 == 0, al * df, buf)
            self._raster = (ink, acc)
        return self._raster


# Dot sizes in px. Opacity is applied when the mask is written, so one raster
# serves both palettes: the buffers hold dot counts per pixel, weighted by coverage.
_SIZE = 2.1
_BIG = 3.3


def _splat(x, y, big, dense, al, buf):
    s = _BIG if big else _SIZE
    x -= s / 2
    y -= s / 2
    x0, y0 = int(math.floor(x)), int(math.floor(y))
    x1, y1 = int(math.floor(x + s)), int(math.floor(y + s))
    if x1 < 0 or y1 < 0 or x0 >= W or y0 >= H:
        return
    w = al * (1.75 if dense else 1.0)
    for py in range(max(y0, 0), min(y1, H - 1) + 1):
        cy = min(y + s, py + 1) - max(y, py)
        if cy <= 0:
            continue
        row = py * W
        for px in range(max(x0, 0), min(x1, W - 1) + 1):
            cx = min(x + s, px + 1) - max(x, px)
            if cx > 0:
                buf[row + px] += w * cx * cy


def _mask(buf, st, k):
    """Alpha mask bytes: each unit of weight is one dot of opacity st['alpha']."""
    d = -math.log(1 - st["alpha"]) * k
    exp = math.exp
    out = bytearray(len(buf))
    for i, v in enumerate(buf):
        if v:
            out[i] = int(255 * (1 - exp(-d * v)) + 0.5)
    return bytes(out)


def _frames(spine, n):
    """Sampled rotation-minimising frames along spine(t): (t, p, normal, binormal)."""
    ps = [spine(i / n) for i in range(n + 1)]
    out = []
    nrm = None
    for i, p in enumerate(ps):
        a = ps[max(i - 1, 0)]
        b = ps[min(i + 1, n)]
        tg = _unit((b[0] - a[0], b[1] - a[1], b[2] - a[2]))
        if nrm is None:
            ref = (0, 0, 1) if abs(tg[2]) < 0.9 else (1, 0, 0)
            nrm = _unit(_cross(_cross(tg, ref), tg))
        else:
            d = sum(nrm[j] * tg[j] for j in range(3))
            nrm = _unit((nrm[0] - d * tg[0], nrm[1] - d * tg[1], nrm[2] - d * tg[2]))
        out.append((p, nrm, _cross(tg, nrm)))
    return out


def _frame_at(frames, t):
    n = len(frames) - 1
    f = min(max(t, 0.0), 1.0) * n
    i = min(int(f), n - 1)
    u = f - i
    (p0, n0, b0), (p1, n1, b1) = frames[i], frames[i + 1]
    lerp = lambda a, b: tuple(a[j] + (b[j] - a[j]) * u for j in range(3))
    return lerp(p0, p1), lerp(n0, n1), lerp(b0, b1)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / L, v[1] / L, v[2] / L)


def sheet(no, title, latin, view, scale, notes=(), seed=1):
    """The drafting sheet a cloud is drawn on: grid, border, title block, notes."""
    p = Plate(seed)
    p.frame(no, title, latin, view, scale, notes)
    return p
