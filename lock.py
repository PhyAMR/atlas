"""Atlas lock screen: a tree whose crown is a brain, its leaves taking flight.

Drawn with the plate primitives and palettes but without the drafting frame:
no border, title block or callouts, so the lock screen stays quiet. The left
third is kept empty for the clock and password line.

    python3 lock.py OUTDIR      # OUTDIR/dark/lock.png, OUTDIR/light/lock.png
"""

import math
import os
import random
import subprocess
import sys

from atlas import Plate, W, H, leaf_path

TAU = math.pi * 2

# Brain, lateral view facing left, in unit coords (x 0 frontal .. 1 occipital).
CEREBRUM = [
    (0.000, 0.420), (0.018, 0.290), (0.080, 0.170), (0.180, 0.075), (0.320, 0.018),
    (0.480, 0.000), (0.640, 0.025), (0.780, 0.090), (0.890, 0.190), (0.965, 0.310),
    (1.000, 0.440), (0.985, 0.530), (0.925, 0.585), (0.820, 0.600), (0.700, 0.615),
    (0.580, 0.650), (0.450, 0.665), (0.330, 0.640), (0.255, 0.585), (0.230, 0.530),
    (0.175, 0.565), (0.095, 0.560), (0.030, 0.505),
]
CEREBELLUM = (0.815, 0.650, 0.135, 0.085, -12)      # cx, cy, rx, ry, rotation deg
SYLVIAN = [(0.235, 0.540), (0.330, 0.490), (0.450, 0.445), (0.570, 0.400), (0.650, 0.350), (0.690, 0.300)]
CENTRAL = [(0.505, 0.005), (0.480, 0.110), (0.450, 0.220), (0.420, 0.320), (0.395, 0.420)]

BX, BY, BW = 1440, 250, 1060           # brain bounding box origin and width (px)
GROUND = 1500


def to_px(u, v):
    return BX + u * BW, BY + v * BW


def catmull(points, closed=True, n=24):
    out = []
    m = len(points)
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = points[(i - 1) % m] if closed or i > 0 else points[0]
        p1 = points[i]
        p2 = points[(i + 1) % m]
        p3 = points[(i + 2) % m] if closed or i + 2 < m else points[-1]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t
                                    + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not closed:
        out.append(points[-1])
    return out


def inside(poly, x, y):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def seg_info(px, py, poly):
    """Signed distance to a polyline, and how far past its ends the point lies."""
    best = (1e9, 0.0, 0.0)
    last = len(poly) - 2
    for k, ((ax, ay), (bx, by)) in enumerate(zip(poly, poly[1:])):
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1
        raw = ((px - ax) * dx + (py - ay) * dy) / L2
        t = max(0.0, min(1.0, raw))
        d = math.hypot(px - ax - t * dx, py - ay - t * dy)
        if d < best[0]:
            over = 0.0
            if k == 0 and raw < 0:
                over = -raw * math.sqrt(L2)
            elif k == last and raw > 1:
                over = (raw - 1) * math.sqrt(L2)
            side = 1 if dx * (py - ay) - dy * (px - ax) >= 0 else -1
            best = (d, side, over)
    return best


def wiggle(line, amp, period):
    """Offset a polyline sideways by a sine of its arc length: sulci meander."""
    out, s = [], 0.0
    for i, (x, y) in enumerate(line):
        if i:
            s += math.hypot(x - line[i - 1][0], y - line[i - 1][1])
        a, b = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
        L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
        nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
        w = amp * (math.sin(TAU * s / period) + 0.4 * math.sin(TAU * s / (period * 0.47) + 1))
        out.append((x + nx * w, y + ny * w))
    return out


class Folds:
    """Band-limited random waves: their zero set meanders like sulci. Near the
    two landmark sulci the field turns into parallel bands so the precentral
    and postcentral gyri and the temporal lobe read as a brain."""

    def __init__(self, rng, lam=84.0, waves=40):
        self.w = []
        for i in range(waves):
            a = math.pi / 2 + rng.gauss(0, 0.45) if i % 10 < 7 else rng.uniform(0, TAU)
            k = TAU / (lam * rng.uniform(0.88, 1.12))
            self.w.append((k * math.cos(a), k * math.sin(a), rng.uniform(0, TAU)))
        self.amp = math.sqrt(waves / 2)
        self.lam = lam
        self.landmarks = [wiggle(catmull([to_px(*p) for p in SYLVIAN], closed=False, n=30), 6, 120),
                          wiggle(catmull([to_px(*p) for p in CENTRAL], closed=False, n=30), 8, 95)]

    def __call__(self, x, y):
        # gentle domain warp keeps the folds from looking like interference
        wx = x + 14 * math.sin(y * 0.011 + 1.3)
        wy = y + 14 * math.sin(x * 0.009 + 0.4)
        v = sum(math.cos(kx * wx + ky * wy + ph) for kx, ky, ph in self.w) / self.amp
        for lm in self.landmarks:
            d, side, over = seg_info(x, y, lm)
            if d < self.lam * 1.6:
                blend = math.exp(-(d / (self.lam * 0.9)) ** 2) * math.exp(-(over / (self.lam * 0.5)) ** 2)
                band = math.sin(TAU * side * d / self.lam) * 1.4
                v = v * (1 - blend) + band * blend
        return v


def marching(field, mask, x0, y0, step, nx, ny):
    """Zero-level contour segments, chained into polylines."""
    segs = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            if not (mask[j][i] and mask[j][i + 1] and mask[j + 1][i] and mask[j + 1][i + 1]):
                continue
            a, b = field[j][i], field[j][i + 1]
            c, d = field[j + 1][i + 1], field[j + 1][i]
            x, y = x0 + i * step, y0 + j * step
            edges = []
            for (va, pa), (vb, pb) in (((a, (x, y)), (b, (x + step, y))),
                                       ((b, (x + step, y)), (c, (x + step, y + step))),
                                       ((c, (x + step, y + step)), (d, (x, y + step))),
                                       ((d, (x, y + step)), (a, (x, y)))):
                if (va > 0) != (vb > 0):
                    t = va / (va - vb)
                    edges.append((round(pa[0] + (pb[0] - pa[0]) * t, 2), round(pa[1] + (pb[1] - pa[1]) * t, 2)))
            if len(edges) == 2:
                segs.append(tuple(edges))
            elif len(edges) == 4:
                segs.append((edges[0], edges[1]))
                segs.append((edges[2], edges[3]))
    # chain
    ends = {}
    for k, (p, q) in enumerate(segs):
        ends.setdefault(p, []).append(k)
        ends.setdefault(q, []).append(k)
    used = [False] * len(segs)
    lines = []
    for k in range(len(segs)):
        if used[k]:
            continue
        used[k] = True
        line = list(segs[k])
        for forward in (True, False):
            while True:
                tip = line[-1] if forward else line[0]
                nxt = next((m for m in ends.get(tip, ()) if not used[m]), None)
                if nxt is None:
                    break
                used[nxt] = True
                p, q = segs[nxt]
                o = q if p == tip else p
                if forward:
                    line.append(o)
                else:
                    line.insert(0, o)
        lines.append(line)
    return lines


def bird(p, x, y, s, heading, flap, cls):
    """Gull silhouette: two arched wings meeting at the body."""
    ch, sh = math.cos(heading), math.sin(heading)
    rot = lambda u, v: (x + u * ch - v * sh, y + u * sh + v * ch)
    lift = 0.30 + 0.30 * flap          # elbow height
    drop = 0.22 - 0.38 * flap          # wingtip below (+) or above (-) the body
    lt, le, b, re, rt = (rot(-s, drop * s), rot(-0.5 * s, -lift * s - 0.12 * s), rot(0, 0),
                         rot(0.5 * s, -lift * s - 0.12 * s), rot(s, drop * s))
    p.path(f"M{lt[0]:.1f},{lt[1]:.1f} Q{le[0]:.1f},{le[1]:.1f} {b[0]:.1f},{b[1]:.1f} "
           f"Q{re[0]:.1f},{re[1]:.1f} {rt[0]:.1f},{rt[1]:.1f}", cls)


def lock():
    p = Plate(23)
    rng = random.Random(5)

    # faint drafting grid, as on the plates, without the frame
    step = 40
    for i, x in enumerate(range(0, W + 1, step)):
        p.line(x, 0, x, H, "g2" if i % 5 == 0 else "g")
    for i, y in enumerate(range(0, H + 1, step)):
        p.line(0, y, W, y, "g2" if i % 5 == 0 else "g")

    cerebrum = catmull([to_px(*q) for q in CEREBRUM], n=16)
    ccx, ccy, crx, cry, crot = CEREBELLUM
    ccx, ccy = to_px(ccx, ccy)
    crx, cry = crx * BW, cry * BW
    cr = math.radians(crot)

    def in_cerebellum(x, y):
        dx, dy = x - ccx, y - ccy
        u = dx * math.cos(cr) + dy * math.sin(cr)
        v = -dx * math.sin(cr) + dy * math.cos(cr)
        return (u / crx) ** 2 + (v / cry) ** 2 <= 1

    # trunk = brainstem, flaring into the root collar at the ground
    tx_top, ty_top = to_px(0.640, 0.600)
    tx_bot = tx_top + 30
    pts_l, pts_r = [], []
    for k in range(41):
        t = k / 40
        y = ty_top + (GROUND - ty_top) * t
        x = tx_top + (tx_bot - tx_top) * t + 10 * math.sin(t * 2.6)
        w = 30 + 8 * math.exp(-((t - 0.18) / 0.10) ** 2) + 26 * t ** 4   # pons, then root flare
        pts_l.append((x - w, y))
        pts_r.append((x + w, y))
    p.poly(pts_l + pts_r[::-1], "t2", closed=True)
    p.poly(pts_l, "m")
    p.poly(pts_r, "m")
    for k in range(7):
        f = (k + 0.5) / 7 - 0.5
        p.poly([(a[0] + (b[0] - a[0]) * (0.5 + f * 0.86) + 2.5 * math.sin(i * 0.8 + k), a[1])
                for i, (a, b) in enumerate(zip(pts_l, pts_r))], "d")

    # ground, hatched like the oak plate, and shallow dashed roots
    gx0, gx1 = tx_bot - 560, tx_bot + 560
    p.line(gx0, GROUND, gx1, GROUND, "m")
    for i in range(int((gx1 - gx0) / 28)):
        x = gx0 + 20 + i * 28
        p.line(x, GROUND + 4, x - 18, GROUND + 22, "f")

    def root(x, y, ang, length, depth):
        if depth == 0 or length < 10:
            return
        ex, ey = x + length * math.cos(ang), y + length * math.sin(ang)
        p.line(x, y, ex, ey, "h")
        for s in (-1, 1):
            if rng.random() < 0.8:
                a = max(0.12, min(math.pi - 0.12, ang + s * rng.uniform(0.25, 0.6)))
                root(ex, ey, a, length * rng.uniform(0.6, 0.75), depth - 1)

    for a in (0.35, 0.9, 1.6, 2.25, 2.8):
        root(tx_bot + 34 * math.cos(a), GROUND + 6, a, 70, 5)

    # crown skeleton: the branches fan through the brain like the corona radiata
    def branch(x, y, ang, length, depth):
        ex, ey = x + length * math.cos(ang), y + length * math.sin(ang)
        if depth == 0 or not inside(cerebrum, ex, ey):
            return
        bend = rng.uniform(-0.2, 0.2)
        mx, my = x + length * 0.5 * math.cos(ang + bend), y + length * 0.5 * math.sin(ang + bend)
        p.path(f"M{x:.1f},{y:.1f} Q{mx:.1f},{my:.1f} {ex:.1f},{ey:.1f}", "s" if depth > 5 else "f")
        n = 2 if rng.random() < 0.7 else 3
        for i in range(n):
            a = ang + (i - (n - 1) / 2) * 0.55 + rng.uniform(-0.2, 0.2)
            branch(ex, ey, a, length * rng.uniform(0.72, 0.84), depth - 1)

    for a in (-2.45, -1.95, -1.55, -1.15, -0.7):
        branch(tx_top, ty_top + 30, a, 140, 6)

    # folds: leaves pack the gyri, the sulci stay open
    folds = Folds(random.Random(11))
    x0, y0 = BX - 10, BY - 10
    gstep = 6
    nx, ny = int(BW / gstep) + 4, int(0.82 * BW / gstep) + 4
    field, mask = [], []
    for j in range(ny):
        y = y0 + j * gstep
        frow, mrow = [], []
        for i in range(nx):
            x = x0 + i * gstep
            m = inside(cerebrum, x, y)
            mrow.append(m)
            frow.append(folds(x, y) if m else 0.0)
        field.append(frow)
        mask.append(mrow)

    def sample(x, y):
        i, j = (x - x0) / gstep, (y - y0) / gstep
        i0, j0 = int(i), int(j)
        if not (0 <= i0 < nx - 1 and 0 <= j0 < ny - 1):
            return 0.0, 0.0, 0.0
        fx, fy = i - i0, j - j0
        a, b = field[j0][i0], field[j0][i0 + 1]
        c, d = field[j0 + 1][i0], field[j0 + 1][i0 + 1]
        v = a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy
        return v, (b - a + d - c) / (2 * gstep), (c - a + d - b) / (2 * gstep)

    # sulci: the zero set of the field; gyri: both signs, packed with leaves
    for line in marching(field, mask, x0, y0, gstep, nx, ny):
        if len(line) > 6:
            p.poly(line, "d")
    for lm in folds.landmarks:
        p.poly(lm, "s")
    p.poly(cerebrum, "d", closed=True)

    lrng = random.Random(3)
    spacing = 10.0
    yy = BY
    while yy < BY + 0.7 * BW:
        xx = BX
        while xx < BX + BW:
            x, y = xx + lrng.uniform(-4, 4), yy + lrng.uniform(-4, 4)
            if inside(cerebrum, x, y):
                v, gx, gy = sample(x, y)
                if abs(v) > 0.52:
                    along = math.atan2(gy, gx) + math.pi / 2 + lrng.uniform(-0.3, 0.3)
                    L = lrng.uniform(12, 19) * (0.85 + 0.2 * min(abs(v), 1.5))
                    p.path(leaf_path((x, y), (x + L * math.cos(along), y + L * math.sin(along)), L * 0.34), "lf")
            xx += spacing
        yy += spacing * 0.9

    # cerebellum: arched folia, tucked under the occipital lobe
    def ell(u, v):
        uu, vv = u * crx, v * cry
        return ccx + uu * math.cos(cr) - vv * math.sin(cr), ccy + uu * math.sin(cr) + vv * math.cos(cr)

    def runs(points):
        """Split a polyline into the stretches that lie outside the cerebrum."""
        out, cur = [], []
        for q in points:
            if inside(cerebrum, *q):
                if len(cur) > 2:
                    out.append(cur)
                cur = []
            else:
                cur.append(q)
        if len(cur) > 2:
            out.append(cur)
        return out

    for run in runs([ell(math.cos(TAU * i / 160), math.sin(TAU * i / 160)) for i in range(161)]):
        p.poly(run, "s")
    for k in range(1, 9):
        v0 = -1 + 2.3 * k / 9
        pts_ = []
        for i in range(81):
            u = -1 + 2 * i / 80
            v = v0 - 0.45 * (1 - u * u)
            if u * u + v * v < 0.93:
                pts_.append(ell(u, v))
        for run in runs(pts_):
            p.poly(run, "d")
            for q in range(0, len(run) - 1, 2):
                (ax, ay), (bx2, by2) = run[q], run[q + 1]
                L = lrng.uniform(8, 11)
                a = math.atan2(by2 - ay, bx2 - ax) + lrng.uniform(-0.25, 0.25)
                p.path(leaf_path((ax, ay), (ax + L * math.cos(a), ay + L * math.sin(a)), L * 0.34), "lf")

    # take-off: loose leaves at the crown's edge become a ribbon of birds
    brng = random.Random(9)
    P0, P1, P2, P3 = to_px(0.10, 0.17), (1300, 110), (920, 600), (430, 310)

    def path_pt(t):
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        return (a * P0[0] + b * P1[0] + c * P2[0] + d * P3[0], a * P0[1] + b * P1[1] + c * P2[1] + d * P3[1])

    def scatter(t, along, across):
        x, y = path_pt(t)
        x2, y2 = path_pt(min(1.0, t + 0.01))
        L = math.hypot(x2 - x, y2 - y) or 1
        ux, uy = (x2 - x) / L, (y2 - y) / L
        a, c = brng.gauss(0, along), brng.gauss(0, across)
        return x + ux * a - uy * c, y + uy * a + ux * c

    for _ in range(18):
        t = brng.uniform(0.0, 0.12)
        x, y = scatter(t, 30, 26 + 120 * t)
        a = brng.uniform(0, TAU)
        L = brng.uniform(13, 18)
        p.path(leaf_path((x, y), (x + L * math.cos(a), y + L * math.sin(a)), L * 0.34), "lf")

    flock = []
    for _ in range(64):
        t = brng.uniform(0.07, 1.0) ** 0.85
        x, y = scatter(t, 26, 16 + 70 * t)
        s = (6 + 17 * t) * brng.uniform(0.8, 1.2)
        flock.append((t, x, y, s))
    flock.sort()
    for t, x, y, s in flock:
        bird(p, x, y, s, brng.uniform(-0.22, 0.1), brng.uniform(-1, 1), "s" if s < 13 else "m")
    # one bird, ahead of the rest, in the plate accent
    bird(p, 300, 285, 21, -0.14, 0.5, "a")

    p.text(gx1, GROUND + 70, "ARBOR MENTIS", "tt", "end")
    p.text(gx1, GROUND + 102, "Cortex arborescens", "ti", "end")
    return p


if __name__ == "__main__":
    out = sys.argv[1]
    plate = lock()
    for pal in ("dark", "light"):
        d = os.path.join(out, pal)
        os.makedirs(d, exist_ok=True)
        svg = os.path.join(d, "lock.svg")
        with open(svg, "w") as fh:
            fh.write(plate.svg(pal))
        subprocess.run(["rsvg-convert", "-o", svg[:-4] + ".png", svg], check=True)
        os.remove(svg)
        print(svg[:-4] + ".png")
