"""The Atlas subjects as point clouds (see cloud.py), one function per plate.

Each returns (cloud, sheet): the cloud of the subject and the drafting sheet
it sits on, with callouts placed at projected 3D points. Subjects are built in
screen pixels around the view centre, y down; negative z is toward the viewer.
"""

import math
import random

from cloud import Cloud, View, sheet, TAU


# -- geometry helpers ---------------------------------------------------------
def _cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit3(v):
    L = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / L for x in v)


def _lerp3(a, b, t):
    return tuple(a[j] + (b[j] - a[j]) * t for j in range(3))


def _quad(a, m, b):
    """Quadratic Bezier from a to b with control point m."""
    return lambda t: tuple((1 - t) ** 2 * a[j] + 2 * (1 - t) * t * m[j] + t * t * b[j] for j in range(3))


def _basis(axis):
    """Two unit vectors perpendicular to axis."""
    a = _unit3(axis)
    ref = (0, 0, 1) if abs(a[2]) < 0.9 else (1, 0, 0)
    u = _unit3(_cross3(a, ref))
    return u, _cross3(a, u)


def _circle_pt(ctr, u, v, r, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    return tuple(ctr[j] + r * (u[j] * ca + v[j] * sa) for j in range(3))


def _fib_dirs(n, seed=0.5):
    """n roughly even unit directions (Fibonacci sphere)."""
    ga = math.pi * (3 - math.sqrt(5))
    out = []
    for i in range(n):
        y = 1 - 2 * (i + seed) / n
        r = math.sqrt(1 - y * y)
        out.append((r * math.cos(ga * i), y, r * math.sin(ga * i)))
    return out


# -- drawing helpers ----------------------------------------------------------
def _ring(c, ctr, axis, r, a0=0.0, a1=TAU, **kw):
    u, v = _basis(axis)
    c.curve(lambda a: _circle_pt(ctr, u, v, r, a), max(24, int(r)), a0, a1, **kw)


def _disk(c, ctr, axis, r0, r1, turns, **kw):
    """Flat spiral from r0 to r1: a disc of dotted rings."""
    u, v = _basis(axis)
    c.curve(lambda t: _circle_pt(ctr, u, v, r0 + (r1 - r0) * t, TAU * turns * t), int(turns * 60), **kw)


def _ellipsoid(c, ctr, radii, turns=14, **kw):
    c.sphere_spiral(ctr, 1.0, turns, n=turns * 60, squash=radii, **kw)


def _bundle(c, spine, radius, k=4, twist=0.3, n=300, phase=0.0, **kw):
    """A stem, rod or branch: k strands wound loosely along spine(t)."""
    for i in range(k):
        c.tube(spine, radius, turns=twist, n=n, phase=phase + TAU * i / k, **kw)


def _filament(c, base, d, length, drift, wave=0.05, freq=3.0, phase=0.0, **kw):
    """A tendril from base along d that bends toward `drift` and ripples as it goes."""
    side = _unit3(_cross3(d, (0.3, 1, 0.2)))

    def f(t):
        r = length * t
        w = wave * math.sin(TAU * freq * t + phase) * t
        return tuple(base[j] + d[j] * r + drift[j] * r * t * t + side[j] * w for j in range(3))
    c.curve(f, 80, **kw)


def _dome(c, hw, y0, y1, height, longs, crosses, x0=0.0, w0=-1.0, w1=1.0, lift=0.5, **kw):
    """A vaulted body part over x in +-hw(u), y0..y1: longitudinal and cross strands."""
    def D(u, w):
        z = -height * max(0.0, 1 - w * w) ** 0.5 * max(0.0, math.sin(math.pi * u)) ** lift
        return (x0 + hw(u) * w, y0 + (y1 - y0) * u, z)
    al = kw.pop("alpha", 1.0)
    for k in range(longs):
        w = w0 + (w1 - w0) * (k + 0.5) / longs
        c.curve(lambda u, w=w: D(u, w), 140, alpha=al, **kw)
    for k in range(crosses):
        u = 0.03 + 0.94 * k / max(1, crosses - 1)
        c.curve(lambda w, u=u: D(u, w), 40, w0, w1, alpha=al * 0.5, **kw)
    c.curve(lambda u: D(u, w0), 140, alpha=al * 2.0, **kw)
    c.curve(lambda u: D(u, w1), 140, alpha=al * 2.0, **kw)
    return D


def _revolve(c, profile, gens=48, rings=(), phase=0.0, skip=None, n=120, **kw):
    """Surface of revolution about the x axis; profile(t) -> (x, r). skip(phi) hides a sector."""
    for k in range(gens):
        ph = phase + TAU * k / gens
        if skip and skip(ph):
            continue
        c.curve(lambda t, ph=ph: (profile(t)[0], -profile(t)[1] * math.cos(ph), profile(t)[1] * math.sin(ph)), n, **kw)
    al = kw.pop("alpha", 1.0)
    for t in rings:
        x, r = profile(t)
        c.curve(lambda ph: (x, -r * math.cos(ph), r * math.sin(ph)), max(40, int(r * 0.8)), 0, TAU, alpha=al * 1.4, **kw)


def _cylinder_y(c, top, r, h, gens=36, rings=(), **kw):
    """Vertical cylinder of strands: top centre, radius, height (downwards)."""
    for k in range(gens):
        a = TAU * k / gens
        c.strand([(top[0] + r * math.cos(a), top[1], top[2] + r * math.sin(a)),
                  (top[0] + r * math.cos(a), top[1] + h, top[2] + r * math.sin(a))], **kw)
    al = kw.pop("alpha", 1.0)
    for t in rings:
        _ring(c, (top[0], top[1] + h * t, top[2]), (0, 1, 0), r, alpha=al * 1.8, **kw)


# ---------------------------------------------------------------------------
def engine():
    v = View(1250, 860, 0.92, yaw=0.55, pitch=0.3, persp=0.0002)
    c = Cloud(v, depth_fade=0.5)
    X = (1, 0, 0)
    crank = 0.7
    xs = (-450, -150, 150, 450)
    throws = (0.0, math.pi, math.pi, 0.0)
    yc, rt, rod = 360, 95, 290
    for i, (x, th) in enumerate(zip(xs, throws)):
        a = crank + th
        pin = (x, yc - rt * math.cos(a), rt * math.sin(a))
        yp = yc - (rt * math.cos(a) + math.sqrt(rod ** 2 - (rt * math.sin(a)) ** 2))
        # crank pin, webs with counterweights
        _bundle(c, lambda t, pin=pin: (pin[0] - 45 + 90 * t, pin[1], pin[2]), lambda t: 34, k=8, twist=0.1, n=30, alpha=1.0)
        for sx in (-62, 62):
            ctr = (x + sx, yc, 0)
            _disk(c, ctr, X, 30, 118, 6, alpha=0.5)
            _ring(c, ctr, X, 124, a + math.pi - 1.3, a + math.pi + 1.3, alpha=1.8)
            _ring(c, (pin[0] + sx, pin[1], pin[2]), X, 52, alpha=1.3)
        # connecting rod: two flanks, big and small ends
        top = (x, yp, 0)
        for dz in (-16, 16):
            c.strand([(pin[0], pin[1] - 50, pin[2] + dz), (top[0], top[1] + 22, top[2] + dz)], alpha=1.5)
        _ring(c, pin, X, 60, alpha=1.6)
        _ring(c, top, X, 24, alpha=1.6)
        # piston: skirt, ring grooves, crown
        _cylinder_y(c, (x, yp - 70, 0), 108, 150, gens=40, rings=(0.0, 0.08, 0.16, 0.26, 1.0), alpha=0.6)
        _disk(c, (x, yp - 70, 0), (0, 1, 0), 4, 108, 8, alpha=0.5)
        # cylinder liner, faint; two valves and their cams above
        _cylinder_y(c, (x, -330, 0), 122, 560, gens=28, rings=(0.0, 1.0), alpha=0.22)
        for k, dz in enumerate((-46, 46)):
            vx = (x, -340, dz)
            _disk(c, vx, (0, 1, 0), 4, 40, 4, alpha=1.0)
            c.strand([vx, (vx[0], -560, vx[2])], alpha=1.6)
            ph = crank * 0.5 + i * 1.57 + k * 1.2

            def lobe(t, vx=vx, ph=ph):
                r = 32 + 24 * max(0.0, math.cos(t + ph)) ** 3
                return (vx[0], -610 + r * math.cos(t), vx[2] + r * math.sin(t))
            c.curve(lobe, 70, 0, TAU, alpha=1.6)
    for x in (-600, -300, 0, 300, 600):                      # main journals
        _bundle(c, lambda t, x=x: (x - 40 + 80 * t, yc, 0), lambda t: 44, k=10, twist=0.1, n=30, alpha=1.0)
        _ring(c, (x - 40, yc, 0), X, 44, alpha=1.4)
        _ring(c, (x + 40, yc, 0), X, 44, alpha=1.4)
    _bundle(c, lambda t: (-700 + 1400 * t, -610, 0), lambda t: 18, k=5, twist=0.4, n=200, alpha=0.7)   # camshaft
    # flywheel, timing pulleys and belt
    _disk(c, (760, yc, 0), X, 60, 270, 13, alpha=0.5)
    _ring(c, (760, yc, 0), X, 280, alpha=2.0)
    _ring(c, (760, yc, 0), X, 60, alpha=1.6)
    for k in range(96):
        a = TAU * k / 96
        c.strand([(760, yc - 280 * math.cos(a), 280 * math.sin(a)), (760, yc - 298 * math.cos(a), 298 * math.sin(a))], alpha=1.2)
    for py, r in ((yc, 120), (-610, 150)):
        _disk(c, (-760, py, 0), X, 20, r, 6, alpha=0.7)
        _ring(c, (-760, py, 0), X, r + 10, alpha=1.8)
    for z in (-130, 130):
        c.strand([(-760, yc, z * 0.98), (-760, -610, z * 1.2)], alpha=1.8)
    # turbocharger: volute spiral, exhaust streaming away
    tc = (-600, -170, -300)
    _disk(c, tc, (0, 0, 1), 8, 70, 9, alpha=0.9, accent=True)
    vol = lambda t: (tc[0] + (90 + 70 * t) * math.cos(TAU * 0.95 * t), tc[1] + (90 + 70 * t) * math.sin(TAU * 0.95 * t), tc[2])
    c.tube(vol, lambda t: 12 + 40 * t, turns=46, n=2800, alpha=0.75)
    rng = random.Random(21)
    for k in range(22):
        p0 = (tc[0] + rng.uniform(-40, 40), tc[1] - 120 + rng.uniform(-30, 30), tc[2])
        _filament(c, p0, _unit3((-0.35, -1, -0.2)), rng.uniform(260, 520), (-0.35, 0, 0), wave=rng.uniform(15, 40),
                  phase=rng.uniform(0, TAU), alpha=1.0, spacing=8, fade=lambda t: 1 - t)

    s = sheet(1, "DIESEL ENGINE", "inline four, turbocharged", "CUTAWAY, OBLIQUE", "1:6",
              ("Firing order 1-3-4-2", "Throws at 0-180-180-0 deg", "Valves: two per cylinder shown"), seed=7)
    s.label(*c.at((xs[0] - 62, yc + 124, 0)), 520, 1420, "CRANKSHAFT", 1, anchor="end")
    s.label(*c.at((xs[1], yc - 160, 16)), 520, 1180, "CONNECTING ROD", 2, anchor="end")
    s.label(*c.at((xs[3] + 108, -140, 0)), 2150, 640, "PISTON", 3)
    s.label(*c.at((300, -610, 18)), 2150, 220, "CAMSHAFT", 4)
    s.label(*c.at((tc[0] - 160, tc[1], tc[2])), 520, 360, "TURBOCHARGER", 5, anchor="end")
    s.label(*c.at((760, yc - 300, 0)), 2150, 980, "FLYWHEEL", 6)
    return c, s


# ---------------------------------------------------------------------------
def fern():
    v = View(1300, 900, 1.0, yaw=0.2, pitch=0.3, persp=0.0002)
    c = Cloud(v, depth_fade=0.45)

    def rach(t):
        return (-560 + 1250 * t - 330 * t * t, 760 - 1480 * t + 330 * t ** 3, -90 * math.sin(math.pi * t))

    def tan(t):
        a, b = rach(max(0, t - 0.01)), rach(min(1, t + 0.01))
        return _unit3(tuple(b[j] - a[j] for j in range(3)))

    _bundle(c, rach, lambda t: 10 * (1 - 0.8 * t), k=4, twist=2.0, n=900, alpha=1.0)
    rng = random.Random(9)
    n_p = 19
    pinnae = []
    for k in range(n_p):
        t = 0.17 + 0.8 * k / n_p
        for side in (1, -1):
            tt = t + (0.4 / n_p if side < 0 else 0)
            base = rach(tt)
            T = tan(tt)
            Nn = _unit3(_cross3(T, (0, 0, 1)))
            q = k / n_p
            L = 470 * math.sin(math.pi * (0.1 + 0.9 * q)) ** 0.8 * (1 - 0.45 * q) + 25
            d = _unit3(tuple(side * Nn[j] + 0.5 * T[j] for j in range(3)))

            def costa(u, base=base, d=d, L=L, side=side):
                return (base[0] + d[0] * L * u, base[1] + d[1] * L * u + 40 * u * u,
                        base[2] + d[2] * L * u - 70 * side * u * u)
            c.curve(costa, 40, alpha=1.5)
            pinnae.append(costa)
            npn = max(2, int(L / 28))
            for j in range(npn):
                u = (j + 0.7) / (npn + 0.5)
                lp = 34 * (1 - 0.7 * u) * min(1, L / 200) + 6
                p0 = costa(u)
                for s2 in (1, -1):
                    pd = _unit3(tuple(s2 * _cross3(d, (0, 0, 1))[i] + 0.8 * d[i] for i in range(3)))
                    pn = _unit3(_cross3(pd, (0, 0, 1)))
                    w = 0.3 * lp

                    def loop(a, p0=p0, pd=pd, pn=pn, lp=lp, w=w):
                        g = (1 - math.cos(a)) / 2
                        return tuple(p0[i] + pd[i] * lp * g + pn[i] * w * math.sin(a) for i in range(3))
                    c.curve(loop, 20, 0, TAU, alpha=0.8, spacing=5)
                    if k < 13 and s2 == 1 and j % 2 == 0 and lp > 16:      # sori
                        _ring(c, loop(math.pi * 0.5), (0, 0, 1), 3, alpha=1.2, accent=True, spacing=3)
    # crozier: a young frond still coiled beside it
    cb = rach(0.03)
    b_ = 0.17
    th1 = 4.0 * math.pi
    cc = (cb[0] - 330, cb[1] - 420, 30)

    def coil(th):
        r = 7 * math.exp(b_ * th)
        return (cc[0] + r * math.cos(-th + 0.6), cc[1] + r * math.sin(-th + 0.6), cc[2])
    start = coil(th1)
    stalk = _quad((cb[0] - 40, cb[1] + 30, 0), (start[0] + 60, cb[1] - 60, 0), start)
    path = lambda t: stalk(t / 0.45) if t < 0.45 else coil(th1 * (1 - (t - 0.45) / 0.55) + 0.3)
    _bundle(c, path, lambda t: 11 * (1 - 0.75 * t), k=4, twist=3.0, n=1600, alpha=1.1)
    for k in range(70):
        th = 0.6 + (th1 - 0.6) * k / 70
        p = coil(th)
        r = 8 + 20 * k / 70
        _ring(c, p, (math.cos(-th + 0.6), math.sin(-th + 0.6), 0.2), r, 0, math.pi, alpha=0.5)
    # rhizome scales at the base
    for k in range(70):
        p = (rach(0)[0] + rng.uniform(-90, 70), rach(0)[1] + rng.uniform(-40, 60), 0)
        _filament(c, p, _unit3((rng.uniform(-1, 1), rng.uniform(-0.2, 1), 0)), rng.uniform(20, 80), (0, 0.4, 0),
                  wave=6, alpha=0.9, spacing=5)

    s = sheet(2, "FERN", "Dryopteris filix-mas", "FROND + CROZIER", "1:4",
              ("Pinnae alternate, bipinnate", "Sori reniform, indusiate", "Crozier: circinate vernation"), seed=19)
    s.label(*c.at(rach(0.82)), 2150, 260, "RACHIS", 1)
    s.label(*c.at(pinnae[22](0.75)), 2150, 640, "PINNA", 2)
    s.label(*c.at(coil(3.0)), 520, 300, "CROZIER", 3, anchor="end")
    s.label(*c.at(pinnae[9](0.5)), 520, 760, "SORUS", 4, anchor="end")
    s.label(*c.at(rach(0.0)), 520, 1450, "RHIZOME", 5, anchor="end")
    return c, s


# ---------------------------------------------------------------------------
def nautilus():
    v = View(1000, 830, 1.0, yaw=0.3, pitch=-0.12, persp=0.0002)
    c = Cloud(v, depth_fade=0.55)
    b = 0.1745
    th_end = 4.6 * math.pi
    A = 700 / math.exp(b * th_end)
    rot = math.pi / 2 + 0.3 - th_end
    t0 = th_end - 3 * TAU

    def Ro(th):
        return A * math.exp(b * th)

    def S(th, ph, k=1.0):
        """Shell surface: whorl section around the spiral, ph = 0 at the venter."""
        rc = (Ro(th) + Ro(th - TAU)) / 2
        h = (Ro(th) - Ro(th - TAU)) / 2 * k
        a = th + rot
        r = rc + h * math.cos(ph)
        return (-r * math.cos(a), r * math.sin(a), 0.8 * h * math.sin(ph))  # mirrored: aperture faces right

    for k in range(22):                                       # spiral strands along the whorls
        ph = TAU * k / 22
        c.curve(lambda t, ph=ph: S(t, ph), 900, t0, th_end, alpha=0.9)
    th = th_end                                               # growth lines
    while th > t0 + 0.4:
        outer = th > th_end - TAU
        c.curve(lambda p, th=th: S(th, p), 160, 0, TAU, alpha=0.7 if outer else 0.28)
        th -= 0.085 if outer else 0.16
    c.curve(lambda p: S(th_end, p), 220, 0, TAU, alpha=1.4)   # aperture lip

    def septum(th, u, zf):
        """Point on a septum: u across the section (venter 0 .. dorsum 1), zf lateral."""
        k = math.sqrt(1 - zf * zf)
        t = th - 0.28 * math.sin(math.pi * u) * k
        rc = (Ro(t) + Ro(t - TAU)) / 2
        h = (Ro(t) - Ro(t - TAU)) / 2
        r = rc + h * math.cos(math.pi * u) * k
        a = t + rot
        return (-r * math.cos(a), r * math.sin(a), 0.8 * h * zf)

    th = th_end - 2.4
    sipho = []
    while th > t0 + TAU * 0.6:
        for zf in (-0.6, -0.3, 0.0, 0.3, 0.6):
            c.curve(lambda u, th=th, zf=zf: septum(th, u, zf), 40, alpha=0.7 if zf == 0 else 0.4)
        sipho.append(septum(th, 0.5, 0.0))
        th -= 0.36
    c.strand(sipho, accent=True, alpha=1.6, spacing=4)
    # the animal: hood over the aperture, eye, and tentacles reaching out
    for k in range(9):
        ph = math.pi - 1.0 + 2.0 * k / 8
        c.curve(lambda t, ph=ph: S(th_end + 0.3 * t, ph, 0.92 - 0.3 * t * t), 30, alpha=1.0)
    for k in range(4):
        tt = 0.3 * (k + 1) / 4
        c.curve(lambda p, tt=tt: S(th_end + tt, p, 0.92 - 0.3 * (tt / 0.3) ** 2), 60, math.pi - 1.0, math.pi + 1.0, alpha=0.8)
    eye = S(th_end + 0.1, math.pi * 0.62)
    _ellipsoid(c, eye, (24, 24, 24), 6, alpha=1.8)
    rng = random.Random(5)
    tents = []
    for k in range(84):
        ph = math.pi * rng.uniform(0.15, 0.85) * (1 if k % 2 else -1)
        base = S(th_end + rng.uniform(0.0, 0.12), ph, rng.uniform(0.2, 0.75))
        d = _unit3((1.0, rng.uniform(-0.05, 0.55), rng.uniform(-0.5, 0.5)))
        L = rng.uniform(300, 760)
        _filament(c, base, d, L, (0.0, 0.42, 0.08), wave=rng.uniform(15, 45), freq=rng.uniform(1.2, 2.6),
                  phase=rng.uniform(0, TAU), alpha=1.4, fade=lambda t: (1 - t) ** 0.8)
        tents.append((base, d, L))

    s = sheet(3, "NAUTILUS", "Nautilus pompilius", "LATERAL, ALIVE", "1:1",
              ("Logarithmic spiral, b = 0.1745", "Septa spaced 20.6 deg", "About 90 tentacles, 84 shown"), seed=3)
    s.label(*c.at(sipho[len(sipho) // 3]), 380, 300, "SIPHUNCLE", 1, anchor="end")
    s.label(*c.at(S(th_end - 2.2, 0.0)), 1500, 140, "BODY WHORL", 2)
    s.label(*c.at(S(th_end + 0.3, math.pi, 0.62)), 2200, 330, "HOOD", 3)
    s.label(*c.at(eye), 2200, 470, "EYE", 4)
    base, d, L = tents[10]
    s.label(*c.at(tuple(base[j] + d[j] * L * 0.4 for j in range(3))), 2200, 1300, "TENTACLES", 5)
    s.label(*c.at(S(th_end - TAU * 1.25, 0.0)), 380, 1250, "INNER WHORL", 6, anchor="end")
    return c, s


# ---------------------------------------------------------------------------
def dragonfly():
    v = View(1300, 830, 1.0, yaw=0.12, pitch=0.5, persp=0.00022)
    c = Cloud(v, depth_fade=0.35)

    def wing(root, span, chord, bow, sweep, s, broad, flutter, phase):
        def f(u, w):
            x = root[0] + s * span * u
            y = root[1] - bow * math.sin(math.pi * u * 0.9) + sweep * u * u
            ch = chord * (1 - u ** 2.4) ** 0.55 * (1 + broad * (1 - u) ** 3) + 6
            x -= s * 0.1 * ch * w * u
            y += ch * w
            z = 50 * math.sin(math.pi * w) * (1 - u) + flutter * math.sin(2.3 * math.pi * u + 1.8 * w + phase) * u
            return (x, y, z)
        for k in range(13):                                    # longitudinal veins, denser at the costa
            w = (k / 12) ** 1.35
            c.curve(lambda u, w=w: f(u, w), 140, alpha=0.95)
        c.surface(f, 34, 24, along="v", u=(0.03, 0.97), alpha=0.45)   # cross veins
        c.curve(lambda u: f(u, 0.0), 160, alpha=2.4)          # costa
        c.curve(lambda u: f(u, 1.0), 160, alpha=1.3)
        for k in range(3):                                     # pterostigma
            c.curve(lambda u, k=k: f(0.85 + 0.06 * u, 0.015 + 0.025 * k), 10, alpha=1.4, spacing=4, accent=True)
        return f

    fw = [wing((s * 34, -300), 1000, 150, 40, -50, s, 0.0, 45, 0.0) for s in (1, -1)]
    hw = [wing((s * 34, -228), 930, 190, 20, 30, s, 0.55, 55, 1.1) for s in (1, -1)]
    _ellipsoid(c, (0, -255, 0), (92, 118, 82), 18, alpha=1.0)  # thorax
    for s in (1, -1):                                          # compound eyes, frons
        _ellipsoid(c, (s * 52, -432, -14), (64, 60, 58), 15, alpha=1.15)
    _ellipsoid(c, (0, -372, -40), (46, 26, 26), 7)

    def spine(t):
        return (22 * math.sin(1.7 * t), -140 + 920 * t, -36 * math.sin(math.pi * t))
    radius = lambda t: 19 + 21 * math.exp(-(t / 0.09) ** 2) + 4 * math.sin(math.pi * t) - 5 * t ** 4
    c.tube(spine, radius, turns=78, n=6000, rings=10, ring_alpha=1.6)   # abdomen, S1-S10
    for s in (1, -1):                                          # cerci
        c.curve(_quad(spine(1.0), (s * 30, 830, -20), (s * 46, 880, -10)), 20, alpha=1.6)
    for s in (1, -1):                                          # legs, folded under the thorax
        for k, (y0, a) in enumerate(((-300, -0.5), (-250, 0.2), (-205, 0.8))):
            p0 = (s * 60, y0, 30)
            p1 = (s * (150 + 20 * k), y0 + 70 * math.sin(a) - 40, 60)
            p2 = (s * (190 + 40 * k), y0 + 130 * math.sin(a) + 20, 90)
            c.strand([p0, p1, p2], alpha=1.4)

    s = sheet(4, "DRAGONFLY", "Anax imperator", "DORSAL, OBLIQUE", "2:1",
              ("Wing venation schematic", "Hindwing base broader", "Abdomen S1-S10"), seed=23)
    s.label(*c.at(fw[0](0.55, 0.0)), 1900, 200, "COSTA", 1)
    s.label(*c.at(fw[0](0.88, 0.04)), 2320, 330, "PTEROSTIGMA", 2)
    s.label(*c.at(hw[1](0.4, 0.6)), 560, 1250, "HINDWING", 3, anchor="end")
    s.label(*c.at((-52 - 50, -440, -14)), 700, 230, "COMPOUND EYE", 4, anchor="end")
    s.label(*c.at(spine(0.62)), 1760, 1420, "ABDOMEN, S6", 5)
    return c, s


# ---------------------------------------------------------------------------
def turbofan():
    v = View(1300, 860, 0.95, yaw=-0.95, pitch=0.3, persp=0.00025)
    c = Cloud(v, depth_fade=0.5)
    # nacelle: outer cowl and bypass duct, cut away over the near upper quarter
    skip = lambda ph: 0.15 < (ph % TAU) < 2.0
    cowl = lambda t: (-720 + 1250 * t, 520 + 45 * math.sin(math.pi * min(1, t * 1.6)) - 90 * t * t)
    _revolve(c, cowl, gens=64, rings=(0.0, 0.3, 0.65, 1.0), skip=skip, alpha=0.7)
    duct = lambda t: (-700 + 1200 * t, 485 - 70 * t * t)
    _revolve(c, duct, gens=40, skip=skip, alpha=0.35)
    _revolve(c, lambda t: (-720, 485 + 35 * t), gens=72, n=6, alpha=1.2)          # intake lip
    _revolve(c, lambda t: (-720 + 10 * t, 506), gens=1, rings=(0.0,), alpha=1.6)
    # fan: 22 swept, twisted blades
    xf = -540
    for k in range(22):
        ph0 = TAU * k / 22

        def blade(u, w, ph0=ph0):
            r = 140 + 340 * u
            stag = 0.55 + 0.6 * u
            ch = 150 + 50 * u
            x = xf + ch * math.cos(stag) * (w - 0.5) + 40 * u * u
            ph = ph0 + ch * math.sin(stag) * (w - 0.5) / r + 0.25 * u * u
            return (x, -r * math.cos(ph), r * math.sin(ph))
        for j in range(5):
            c.curve(lambda u, j=j, ph0=ph0: blade(u, j / 4, ph0), 40, alpha=1.5 if j == 0 else 0.7)
        c.curve(lambda w, ph0=ph0: blade(1.0, w, ph0), 12, alpha=1.4)
    _revolve(c, lambda t: (xf, 140), gens=1, rings=(0.0,), alpha=1.4)                # fan hub
    c.curve(lambda t: (-740 + 200 * t, -140 * t ** 0.6 * math.cos(TAU * 16 * t), 140 * t ** 0.6 * math.sin(TAU * 16 * t)),
            1600, alpha=1.1)                                                       # spinner
    # core: casing, compressor and turbine stages, combustor, exhaust cone
    _revolve(c, lambda t: (-430 + 900 * t, 240 - 40 * math.sin(math.pi * t) - 60 * t), gens=36, rings=(0.0, 0.5, 1.0),
             skip=skip, alpha=0.6)
    stages = [(-360, 120, 230, 30), (-300, 120, 222, 34), (-240, 120, 214, 38), (-180, 118, 206, 40),
              (-120, 116, 198, 44), (-60, 114, 190, 46), (160, 110, 186, 36), (230, 110, 198, 34),
              (300, 112, 210, 30), (370, 114, 220, 28)]
    for k, (x, r0, r1, n) in enumerate(stages):
        for j in range(n):
            ph = TAU * j / n + 0.1 * k
            c.strand([(x - 12, -r0 * math.cos(ph), r0 * math.sin(ph)), (x + 12, -r1 * math.cos(ph + 0.08), r1 * math.sin(ph + 0.08))],
                     alpha=0.9, accent=(k >= 6 and j % 9 == 0))
    _revolve(c, lambda t: (30 + 90 * t, 150 + 25 * math.sin(math.pi * t)), gens=30, rings=(0.5,), alpha=0.9, accent=True)
    _revolve(c, lambda t: (470 + 320 * t, 130 * (1 - t) ** 1.2 + 4), gens=24, rings=(0.0, 0.5), alpha=0.8)
    # airflow: bypass and core streams, swirling after the fan, trailing out
    rng = random.Random(13)
    for k in range(40):
        core = k % 3 == 0
        r = rng.uniform(150, 210) if core else rng.uniform(300, 460)
        ph = rng.uniform(0, TAU)

        def flow(t, r=r, ph=ph, core=core):
            x = -1300 + 2800 * t
            rr = r * (1 - 0.25 * math.exp(-((x + 540) / 300) ** 2)) * (0.75 if core and x > 470 else 1)
            sw = 0.6 * max(0, min(1, (x + 540) / 200)) * (1.8 if core else 1)
            return (x, -rr * math.cos(ph + sw), rr * math.sin(ph + sw))
        c.curve(flow, 200, alpha=0.9, spacing=9, fade=lambda t: math.sin(math.pi * t) ** 0.7)

    s = sheet(5, "TURBOFAN", "high-bypass, two spool", "CUTAWAY, OBLIQUE", "1:25",
              ("Bypass ratio 9:1", "22 fan blades, swept", "Airflow traced, core 1 : bypass 2"), seed=13)
    s.label(*c.at((xf, 380, 0)), 520, 1350, "FAN", 1, anchor="end")
    s.label(*c.at((-680, 0, 0)), 520, 760, "SPINNER", 2, anchor="end")
    s.label(*c.at((75, -170, 0)), 2150, 260, "COMBUSTOR", 3)
    s.label(*c.at((300, 0, 210)), 2150, 640, "HP TURBINE", 4)
    s.label(*c.at((-100, 545, 0)), 2150, 1000, "NACELLE", 5)
    return c, s


# ---------------------------------------------------------------------------
def flower():
    v = View(1160, 900, 1.2, yaw=0.35, pitch=0.2, persp=0.0002)
    c = Cloud(v, depth_fade=0.45)
    B = (-80, 120, 0)
    A = _unit3((0.62, -0.78, 0.1))
    e1, e2 = _basis(A)

    def at(a, r, ang):
        return tuple(B[j] + A[j] * a + r * (e1[j] * math.cos(ang) + e2[j] * math.sin(ang)) for j in range(3))

    def tepal(k, inner):
        al = TAU * k / 3 + (math.pi / 3 if inner else 0) + 0.2
        L = 1.0 if inner else 0.97

        def T(u, w):
            uu = u * L
            r = 40 + 330 * uu ** 1.5 + 1040 * max(0, uu - 0.7) ** 1.6
            a = 640 * uu - 1900 * max(0, uu - 0.72) ** 1.8
            hw = (0.55 if inner else 0.42) * math.sin(math.pi * min(1, uu ** 0.7)) + 0.05
            cup = 1 - 0.1 * (1 - w * w) * math.sin(math.pi * uu)
            return at(a, r * cup, al + w * hw)
        for j in range(9):
            w = -1 + 2 * j / 8
            c.curve(lambda u, w=w: T(u, w), 140, alpha=1.7 if j == 4 else (1.4 if j in (0, 8) else 0.85))
        for j in range(16):
            u = 0.06 + 0.92 * j / 15
            c.curve(lambda w, u=u: T(u, w), 30, -1, 1, alpha=0.35)
        return T

    tps = [tepal(k, False) for k in range(3)] + [tepal(k, True) for k in range(3)]
    # stamens with versatile anthers, pistil with a three-lobed stigma
    rng = random.Random(7)
    anthers = []
    for k in range(6):
        ang = TAU * k / 6 + 0.5
        tip_a, tip_r = 560 + 30 * math.sin(k), 150 + 30 * math.cos(2 * k)
        fil = lambda t, ang=ang, tip_a=tip_a, tip_r=tip_r: at(tip_a * t, 20 + tip_r * t ** 1.4, ang + 0.15 * t)
        c.curve(fil, 80, alpha=1.6)
        q = fil(1.0)
        anthers.append(q)
        _ellipsoid(c, q, (32, 10, 10), 4, alpha=1.3, accent=True)
        for g in range(4):                                     # pollen drifting off
            d = _unit3((rng.uniform(0.2, 1), rng.uniform(0.1, 0.8), rng.uniform(-0.4, 0.4)))
            _filament(c, q, d, rng.uniform(100, 260), (0, 0.5, 0), wave=12, alpha=0.9, spacing=14,
                      accent=g % 2 == 0, fade=lambda t: 1 - t)
    sty = lambda t: at(640 * t, 10 + 30 * t * t, 0)
    _bundle(c, sty, lambda t: 9 + 5 * t, k=3, twist=0.5, n=200, alpha=1.2)
    for k in range(3):
        _ellipsoid(c, _lerp3(sty(1.0), at(660, 30, TAU * k / 3), 0.6), (14, 14, 14), 4, alpha=1.4, accent=True)
    _ellipsoid(c, at(-30, 0, 0), (55, 55, 55), 8, alpha=1.0)  # ovary
    # stem, a bud on its pedicel, leaves
    stem = lambda t: (B[0] - 120 * t ** 1.3 + 30 * math.sin(2 * t), B[1] + 40 + 620 * t, 40 * t)
    _bundle(c, stem, lambda t: 18 + 4 * t, k=5, twist=0.6, n=400, alpha=1.0)
    bs = stem(0.3)
    ped = _quad(bs, (bs[0] - 160, bs[1] - 60, 0), (bs[0] - 230, bs[1] - 260, 0))
    _bundle(c, ped, lambda t: 8, k=3, twist=0.5, n=120, alpha=1.0)
    p1 = ped(1.0)
    bud = lambda t: (p1[0] - 40 * t, p1[1] - 330 * t, -10 * t)
    c.tube(bud, lambda t: 6 + 60 * math.sin(math.pi * min(1, t * 1.05)) ** 0.8 * (1 - 0.5 * t), turns=34, n=2600, alpha=0.95)
    for k in range(3):
        a0 = TAU * k / 3
        c.curve(lambda t, a0=a0: (p1[0] - 40 * t + 52 * math.sin(math.pi * t) * math.cos(a0) * (1 - 0.5 * t), p1[1] - 330 * t,
                                  52 * math.sin(math.pi * t) * math.sin(a0) * (1 - 0.5 * t)), 60, alpha=1.5)
    for t0, side, L in ((0.45, 1, 420), (0.6, -1, 380), (0.75, 1, 340), (0.9, -1, 300)):
        p0 = stem(t0)
        d = _unit3((side * 0.85, -0.55, 0.3 * side))
        n_ = _unit3(_cross3(d, (0, 0, 1)))

        def leaf(u, w, p0=p0, d=d, n_=n_, L=L):
            hw = 34 * math.sin(math.pi * u ** 0.8)
            return (p0[0] + d[0] * L * u + n_[0] * hw * w, p0[1] + d[1] * L * u + 120 * u * u + n_[1] * hw * w,
                    p0[2] + d[2] * L * u + 25 * w * w)
        for j in range(5):
            w = -1 + j / 2
            c.curve(lambda u, w=w, leaf=leaf: leaf(u, w), 60, alpha=1.3 if j in (0, 2, 4) else 0.7)

    s = sheet(6, "LILY", "Lilium candidum", "FLOWER, OBLIQUE", "2:1",
              ("Tepals six in two whorls", "Stamens six, anthers versatile", "Stigma three-lobed"), seed=37)
    s.label(*c.at(tps[1](0.55, 0.0)), 2150, 1300, "TEPAL", 1)
    s.label(*c.at(anthers[2]), 2150, 240, "ANTHER", 2)
    s.label(*c.at(sty(1.0)), 2150, 520, "STIGMA", 3)
    s.label(*c.at(bud(0.5)), 380, 560, "BUD", 4, anchor="end")
    s.label(*c.at(stem(0.62)), 380, 1350, "STEM", 5, anchor="end")
    return c, s


# ---------------------------------------------------------------------------
def fish():
    v = View(1290, 820, 1.0, yaw=0.32, pitch=0.12, persp=0.0002)
    c = Cloud(v, depth_fade=0.45)
    X0, X1, H0 = -900, 560, 330

    def hh(u):
        return H0 * u ** 0.55 * (1 - u) ** 0.75 / 0.412 + 70 * u

    def yc(u):
        return -40 * math.sin(math.pi * u) + 20 * u

    def bend(u):  # swimming curve, into the depth
        return 90 * math.sin(math.pi * 1.2 * u - 0.6) * u

    def X(u):
        return X0 + (X1 - X0) * u

    def S(u, ph):
        return (X(u), yc(u) - hh(u) * math.cos(ph), bend(u) + 0.42 * hh(u) * math.sin(ph))

    for k in range(16):                                       # skin, scale rows
        c.curve(lambda u, ph=TAU * k / 16: S(u, ph), 220, 0.005, 1.0, alpha=0.75)
    for k in range(30):
        u = 0.04 + 0.94 * k / 29
        c.curve(lambda p, u=u: S(u, p), 120, 0, TAU, alpha=0.32)
    c.curve(lambda u: S(u, 0.3 * math.pi), 220, 0.18, 0.98, alpha=1.4, accent=True)  # lateral line
    # vertebral column, ribs, neural and haemal spines
    col = lambda u: (X(u), yc(u) - 0.12 * hh(u), bend(u))
    c.tube(lambda t: col(0.2 + 0.8 * t), lambda t: 14 - 5 * t, turns=10, n=800, rings=38, ring_alpha=1.8)
    for k in range(38):
        u = 0.2 + 0.8 * (k + 0.5) / 38
        p0 = col(u)
        top = S(u, 0.0)
        c.curve(_quad(p0, (p0[0] + 20, (p0[1] + top[1]) / 2, p0[2]), (top[0] + 50, top[1] + 30, top[2])), 20, alpha=1.0)
        if k < 14:      # ribs arc down to the belly
            bot = S(u + 0.06, math.pi * 0.95)
            for dz, al in ((60, 1.15), (-60, 0.6)):
                c.curve(_quad(p0, (p0[0] + 50, p0[1] + 0.6 * (bot[1] - p0[1]), p0[2] + dz),
                              (bot[0], bot[1] - 25, bot[2] + dz * 0.66)), 30, alpha=al)
        elif k > 18:    # haemal spines
            bot = S(u, math.pi)
            c.curve(_quad(p0, (p0[0] + 20, (p0[1] + bot[1]) / 2, p0[2]), (bot[0] + 50, bot[1] - 30, bot[2])), 20, alpha=1.0)

    def fin(u0, u1, ph, n, lens, sweep, spiny=False):
        """Median fin: rays from the body at angle ph, from u0 to u1; lens(t) = ray length."""
        tips = []
        for k in range(n):
            t = k / (n - 1)
            base = S(u0 + (u1 - u0) * t, ph)
            dy = -1 if math.cos(ph) > 0 else 1
            L = lens(t)
            tip = (base[0] + sweep * L, base[1] + dy * L * (1 - abs(sweep) * 0.4), base[2])
            mid = _lerp3(base, tip, 0.5)
            c.curve(_quad(base, (mid[0] - 0.08 * L, mid[1], mid[2]), tip), 30, alpha=1.5 if spiny else 1.1)
            tips.append(tip)
        edge = []                                             # membrane, scalloped between the rays
        root = S((u0 + u1) / 2, ph)
        for a, b_ in zip(tips, tips[1:]):
            edge += [a, _lerp3(_lerp3(a, b_, 0.5), root, 0.28 if spiny else 0.06)]
        edge.append(tips[-1])
        c.strand(edge, alpha=0.9)

    def paired(base, a0, a1, n, L, lift):
        """Paired fin: a fan of rays from one base point, angles a0..a1 (screen plane)."""
        tips = []
        for k in range(n):
            a = a0 + (a1 - a0) * k / (n - 1)
            l = L * (1 - 0.35 * abs(k / (n - 1) - 0.35))
            tip = (base[0] + l * math.cos(a), base[1] + l * math.sin(a), base[2] + lift * l)
            c.curve(_quad(base, _lerp3(base, tip, 0.5), tip), 30, alpha=1.1)
            tips.append(tip)
        c.strand(tips, alpha=0.9)

    fin(0.30, 0.53, 0.0, 13, lambda t: 240 * math.sin(math.pi * (0.15 + 0.7 * t)) + 40, 0.35, spiny=True)
    fin(0.58, 0.78, 0.0, 14, lambda t: 190 * (1 - 0.6 * t), 0.45)
    fin(0.63, 0.76, math.pi, 10, lambda t: 170 * (1 - 0.5 * t), 0.45)
    paired(S(0.25, math.pi * 0.62), -0.1, 0.65, 12, 210, -0.25)      # pectoral
    paired(S(0.31, math.pi * 0.96), 0.55, 1.05, 7, 190, -0.15)       # pelvic
    pe = S(1.0, math.pi / 2)                                  # caudal fin, forked
    for k in range(19):
        t = k / 18
        a = (t - 0.5) * 1.9
        L = 360 * (1.0 - 0.32 * math.cos(math.pi * (t - 0.5)) ** 2)
        tip = (pe[0] + L * math.cos(a * 0.55), pe[1] + L * math.sin(a * 0.75), pe[2] + 60 * math.sin(a))
        c.curve(_quad((pe[0], pe[1] + (t - 0.5) * 90, pe[2]), (pe[0] + L * 0.5, pe[1] + (t - 0.5) * 200, pe[2] + 20), tip),
                40, alpha=1.15)
    eye = S(0.09, 0.6)                                        # head: eye, operculum, jaw
    eye = (eye[0] + 20, eye[1] + 40, eye[2] + 30)
    _ellipsoid(c, eye, (40, 40, 22), 9, alpha=1.4)
    c.curve(lambda t: S(0.205 + 0.03 * math.sin(math.pi * t), 0.25 * math.pi + 0.7 * math.pi * t), 80, alpha=1.6)
    c.curve(lambda t: S(0.17 + 0.02 * math.sin(math.pi * t), 0.3 * math.pi + 0.6 * math.pi * t), 80, alpha=0.9)
    c.curve(_quad(S(0.0, math.pi / 2), S(0.05, 0.62 * math.pi), S(0.11, 0.7 * math.pi)), 40, alpha=1.6)

    s = sheet(7, "PERCH", "Perca fluviatilis", "LATERAL, X-RAY", "1:2",
              ("38 vertebrae, 14 rib pairs", "Spiny first dorsal, 13 rays", "Lateral line shown"), seed=31)
    s.label(*c.at(S(0.38, 0.0)), 820, 170, "FIRST DORSAL", 1, anchor="end")
    s.label(*c.at(eye), 380, 640, "EYE", 2, anchor="end")
    s.label(*c.at(S(0.62, 0.3 * math.pi)), 1800, 230, "LATERAL LINE", 3)
    s.label(*c.at(col(0.45)), 1500, 1500, "VERTEBRAL COLUMN", 4)
    s.label(*c.at(S(0.36, math.pi * 0.9)), 700, 1450, "RIB", 5, anchor="end")
    return c, s


# ---------------------------------------------------------------------------
def earth():
    R = 430
    v = View(1240, 880, 1.0, yaw=0.0, pitch=0.3, roll=-0.409, persp=0.0002)
    c = Cloud(v, depth_fade=0.55)
    lo, hi = math.pi / 2, math.pi            # the cut: northern quarter facing the viewer

    def sph(lat, lon, r=R):
        return (r * math.cos(lat) * math.sin(lon), -r * math.sin(lat), r * math.cos(lat) * math.cos(lon))

    def cut(lat, lon):
        return lat > 0 and lo < lon % TAU < hi

    def masked(fn, n, **kw):
        seg = []
        for i in range(n + 1):
            lat, lon = fn(i / n)
            if cut(lat, lon):
                if len(seg) > 1:
                    c.strand(seg, **kw)
                seg = []
            else:
                seg.append(sph(lat, lon))
        if len(seg) > 1:
            c.strand(seg, **kw)

    for k in range(1, 36):                                    # graticule
        lat = -math.pi / 2 + math.pi * k / 36
        masked(lambda t, lat=lat: (lat, TAU * t), 360, alpha=1.5 if k == 18 else 0.9)
    for k in range(24):
        lon = TAU * k / 24
        masked(lambda t, lon=lon: (-math.pi / 2 + math.pi * t, lon), 180, alpha=0.45)
    # the cut faces: layer boundaries as concentric arcs, the inner core in accent
    layers = (0.19, 0.55, 0.985, 1.0)
    for fr in sorted(set(layers) | {0.19 + 0.04 * k for k in range(1, 20)}):
        r = R * fr
        al = 1.8 if fr in layers else 0.75
        for f in (lambda t, r=r: sph(0, lo + (hi - lo) * t, r), lambda t, r=r: sph(math.pi / 2 * t, lo, r),
                  lambda t, r=r: sph(math.pi / 2 * t, hi, r)):
            c.curve(f, 60, alpha=al, accent=fr == 0.19)
    c.sphere_spiral((0, 0, 0), R * 0.19, 12, n=800, alpha=0.9, accent=True)
    # magnetic field lines: dipole loops r = L cos^2(lat), outside the crust
    for k in range(12):
        lon = TAU * k / 12 + 0.2
        for L in (1.45, 1.9, 2.5):
            lim = math.acos(math.sqrt(1 / L))
            c.curve(lambda t, lon=lon, L=L, lim=lim: sph(-lim + 2 * lim * t, lon, R * L * math.cos(-lim + 2 * lim * t) ** 2),
                    160, alpha=0.8 / L ** 0.5)
    c.curve(lambda t: (0, -R * 1.35 + 2.7 * R * t, 0), 60, alpha=1.0, spacing=12)  # axis
    c.curve(lambda a: (1050 * math.cos(a), 0, 1050 * math.sin(a) * 0.55), 400, 0, TAU, alpha=0.45, spacing=11)
    mp = (1050 * math.cos(-0.5), 0, 1050 * math.sin(-0.5) * 0.55)
    c.sphere_spiral(mp, 70, 14, n=900, alpha=1.0)             # moon

    s = sheet(8, "EARTH", "Terra, 3rd planet", "CUTAWAY + FIELD", "1:2.5x10⁷",
              ("Graticule 5 deg", "Layers to mean radius 6 371 km", "Dipole field lines, L = 1.45-2.5"), seed=43)
    s.label(*c.at(sph(0.0, 2.4, R * 0.12)), 2050, 1500, "INNER CORE  1 220 km", 1)
    s.label(*c.at(sph(0.0, 2.6, R * 0.4)), 2050, 1420, "OUTER CORE  2 260 km", 2)
    s.label(*c.at(sph(0.0, 2.8, R * 0.75)), 2050, 1340, "MANTLE  2 890 km", 3)
    s.label(*c.at(sph(-0.5, 2.6)), 520, 1250, "CRUST", 4, anchor="end")
    lon, L = 0.2 + TAU / 12 * 9, 1.9
    s.label(*c.at(sph(0.5, lon, R * L * math.cos(0.5) ** 2)), 520, 330, "FIELD LINE", 5, anchor="end")
    s.label(*c.at((mp[0], mp[1] + 70, mp[2])), 2300, 1150, "MOON", 6)
    return c, s


# ---------------------------------------------------------------------------
def tree():
    v = View(1250, 900, 1.0, yaw=0.0, pitch=0.12, persp=0.0002)
    c = Cloud(v, depth_fade=0.5)
    rng = random.Random(17)
    G = 430
    tips = []

    def branch(p, d, L, r, depth, down=False):
        q = (p[0] + d[0] * L, p[1] + d[1] * L, p[2] + d[2] * L)
        k = max(1, min(7, int(r / 5)))
        _bundle(c, lambda t: _lerp3(p, q, t), lambda t: r * (1 - 0.25 * t), k=k, twist=L / 300,
                n=max(10, int(L / 6)), phase=rng.uniform(0, TAU), alpha=0.6 if down else 0.85)
        if not down and depth <= 4:
            tips.append((q, d))
        if depth == 0 or r < 1.6:
            return
        nb = 2 if down else rng.choice((2, 2, 3))
        for i in range(nb):
            if down:
                yaw = rng.uniform(-1.4, 1.4)
                nd = _unit3((d[0] + 0.9 * math.sin(yaw), d[1] * 0.6 + rng.uniform(0.0, 0.5), d[2] + rng.uniform(-0.6, 0.6)))
            else:
                spread = rng.uniform(0.3, 0.7) * (1 if i % 2 else -1)
                nd = (d[0] * math.cos(spread) - d[1] * math.sin(spread),
                      d[1] * math.cos(spread) + d[0] * math.sin(spread),
                      d[2] + rng.uniform(-0.5, 0.5))
                nd = _unit3((nd[0] * 1.05, nd[1] - 0.3, nd[2]))    # reach outwards, lean up to the light
            branch(q, nd, L * rng.uniform(0.68, 0.8), r * 0.68, depth - 1, down)

    branch((0, G, 0), (0, -1, 0), 290, 42, 8)
    for k in range(6):
        a = -0.9 + 1.8 * k / 5
        branch((14 * math.sin(a), G + 10, 0), _unit3((math.sin(a) * 1.4, 0.55, rng.uniform(-0.5, 0.5))), 170, 16, 5, down=True)
    # oak leaves (lobed) along the outer twigs, a few acorns
    for i, (q, d) in enumerate(tips):
        if rng.random() < 0.55:
            continue
        for j in range(1):
            a0 = rng.uniform(0, TAU)
            ctr = (q[0] + 26 * math.cos(a0), q[1] + 26 * math.sin(a0), q[2] + rng.uniform(-20, 20))
            sz = rng.uniform(14, 22)
            rot = rng.uniform(0, TAU)
            cr, sr = math.cos(rot), math.sin(rot)

            def lf(a, ctr=ctr, sz=sz, cr=cr, sr=sr):
                L = sz * (1 + 0.22 * math.sin(7 * a)) * math.cos(a)
                w = sz * 0.55 * math.sin(a)
                return (ctr[0] + L * cr - w * sr, ctr[1] + L * sr + w * cr, ctr[2])
            c.curve(lf, 36, 0, TAU, alpha=0.6, spacing=5)
            c.strand([lf(math.pi), lf(0)], alpha=0.45, spacing=5)
        if i % 61 == 0:
            _ellipsoid(c, (q[0], q[1] + 14, q[2]), (8, 11, 8), 4, alpha=1.8, accent=True)
    c.curve(lambda t: (-1150 + 2300 * t, G, 0), 200, alpha=1.8)   # ground line, soil strata
    for k in range(1, 6):
        c.curve(lambda t, k=k: (-1100 + 2200 * t, G + 60 * k + 8 * math.sin(6 * t + k), 0), 200, alpha=0.35 / k ** 0.3, spacing=14)

    s = sheet(9, "OAK", "Quercus robur", "ELEVATION + ROOTS", "1:150",
              ("Root spread ~ crown spread", "Branching ratio 0.68", "Leaves lobed, 5-7 pairs"), seed=41)
    s.label(*c.at((0, G - 150, 0)), 2050, 1150, "TRUNK", 1)
    s.label(*c.at(min(tips, key=lambda q: q[0][0])[0]), 380, 300, "CROWN", 2, anchor="end")
    s.label(*c.at((-250, G + 130, 0)), 520, 1500, "ROOT PLATE", 3, anchor="end")
    s.label(*c.at((900, G, 0)), 2050, 1350, "GROUND LINE", 4)
    return c, s


# ---------------------------------------------------------------------------
def beetle():
    v = View(1290, 870, 1.0, yaw=-0.15, pitch=0.42, persp=0.00022)
    c = Cloud(v, depth_fade=0.4)
    # elytra: striae over each vaulted wing case, meeting at the suture
    ely = lambda u: 245 * (1 - u ** 3.5) ** 0.45 + 4
    for s_ in (1, -1):
        _dome(c, ely, -120, 700, 170, 9, 26, w0=0.0 if s_ > 0 else -1.0, w1=1.0 if s_ > 0 else 0.0, lift=0.35, alpha=1.0)
    _dome(c, lambda u: 250 * math.sin(math.pi * (0.12 + 0.76 * u)) ** 0.35, -400, -110, 110, 14, 10, lift=0.6, alpha=0.9)  # pronotum
    _dome(c, lambda u: 175 * math.sin(math.pi * (0.1 + 0.8 * u)) ** 0.4, -610, -400, 70, 10, 7, lift=0.6, alpha=0.9)      # head
    c.strand([(-34, -112, -60), (0, -40, -110), (34, -112, -60)], alpha=1.5)                          # scutellum
    for s_ in (1, -1):
        _ellipsoid(c, (s_ * 178, -520, -10), (24, 30, 24), 6, alpha=1.6)                           # eyes
        # mandible: a curved crescent with a tooth on its inner edge
        outer = _quad((s_ * 120, -600, -30), (s_ * 205, -720, -30), (s_ * 40, -790, -30))
        inner = _quad((s_ * 55, -610, -30), (s_ * 125, -690, -30), (s_ * 40, -790, -30))
        for f, al in ((outer, 2.0), (inner, 1.6), (lambda t: _lerp3(outer(t), inner(t), 0.5), 0.8)):
            c.curve(f, 60, alpha=al)
        q = inner(0.45)
        c.strand([inner(0.35), (q[0] - s_ * 28, q[1] - 6, q[2]), inner(0.55)], alpha=1.6)
        # antenna: long scape, beaded funicle, a club of four lamellae
        sc0, sc1 = (s_ * 150, -575, -40), (s_ * 330, -690, -40)
        _bundle(c, lambda t: _lerp3(sc0, sc1, t), lambda t: 8, k=3, twist=0.2, n=60, alpha=1.3)
        p = sc1
        for k in range(6):
            p = (p[0] + s_ * 22, p[1] - 18, p[2])
            _ring(c, p, (s_ * 1, -0.8, 0), 9, alpha=1.5)
        for k in range(4):
            c.curve(_quad(p, (p[0] + s_ * 26, p[1] - 14 + 12 * k, p[2]), (p[0] + s_ * 52, p[1] - 30 + 22 * k, p[2])),
                    16, alpha=1.8, accent=k == 0)
        # legs: femur and toothed tibia as segments, five tarsomeres, claws
        for y0, ang, lens in ((-330, -0.8, (150, 200)), (-80, 0.05, (190, 240)), (40, 0.6, (220, 270))):
            p0 = (s_ * 190, y0, 20)
            a = ang
            for i, L in enumerate(lens):
                p1 = (p0[0] + s_ * L * math.cos(a), p0[1] + L * math.sin(a), p0[2] + 20)
                r0, r1 = (18, 13) if i == 0 else (12, 9)
                _bundle(c, lambda t, p0=p0, p1=p1: _lerp3(p0, p1, t), lambda t, r0=r0, r1=r1: r0 + (r1 - r0) * t,
                        k=3, twist=0.15, n=60, alpha=1.2)
                _ring(c, p1, tuple(p1[j] - p0[j] for j in range(3)), r1, alpha=1.6)
                if i == 1:
                    for j in range(4):
                        h = _lerp3(p0, p1, 0.35 + 0.18 * j)
                        c.strand([h, (h[0] + s_ * 14 * math.cos(a + 0.9), h[1] + 14 * math.sin(a + 0.9) + 8, h[2])], alpha=1.4)
                p0 = p1
                a += 0.55 if i == 0 else 0.25
            for i in range(5):
                p1 = (p0[0] + s_ * 24 * math.cos(a), p0[1] + 24 * math.sin(a), p0[2])
                _ring(c, _lerp3(p0, p1, 0.5), (s_ * math.cos(a), math.sin(a), 0), 7, alpha=1.5)
                p0 = p1
            for d in (-0.5, 0.5):
                c.strand([p0, (p0[0] + s_ * 20 * math.cos(a + d), p0[1] + 20 * math.sin(a + d), p0[2])], alpha=1.7)

    s = sheet(10, "STAG BEETLE", "Lucanus cervus (f.)", "DORSAL, OBLIQUE", "3:1",
              ("Elytral striae, 9 per side", "Antennal club, 4 lamellae", "Tarsal formula 5-5-5"), seed=29)
    s.label(*c.at((150, 320, -150)), 2000, 1400, "ELYTRON", 1)
    s.label(*c.at((150, -260, -90)), 2000, 420, "PRONOTUM", 2)
    s.label(*c.at((-150, -700, -30)), 650, 150, "MANDIBLE", 3, anchor="end")
    s.label(*c.at((-470, -820, -40)), 650, 330, "ANTENNAL CLUB", 4, anchor="end")
    s.label(*c.at((-420, -60, 40)), 560, 1150, "MESOTHORACIC LEG", 5, anchor="end")
    return c, s


# ---------------------------------------------------------------------------
def radiolarian():
    v = View(1240, 880, 430, yaw=0.4, pitch=0.35, persp=0.12)
    c = Cloud(v, depth_fade=0.5)
    # lattice shells: a spiral and a fainter counter-spiral each, rippled
    for r, turns, amp in ((1.0, 30, 0.03), (0.6, 19, 0.025), (0.3, 11, 0.02)):
        for sign, al, ph in ((1, 1.0, 0.0), (-1, 0.55, 0.7)):
            def f(t, r=r, turns=turns, amp=amp, sign=sign, ph=ph):
                p = math.acos(1 - 2 * t)
                th = sign * TAU * turns * t + ph
                rr = r * (1 + amp * math.sin(6 * p + 3 * th))
                return (rr * math.sin(p) * math.cos(th), -rr * math.cos(p), rr * math.sin(p) * math.sin(th))
            c.curve(f, turns * 120, alpha=al)
    for d in _fib_dirs(26, 0.3):                              # radial beams between the shells
        c.curve(lambda t, d=d: tuple(d[j] * (0.3 + 0.7 * t) for j in range(3)), 20, alpha=1.3)
    # main spines, tapering out of the outer shell, bent a little by the current
    drift = (0.22, 0.12, 0.0)
    spines = _fib_dirs(20)
    for d in spines:
        _filament(c, d, d, 0.75, drift, wave=0.0, alpha=3.5, spacing=4, fade=lambda t: 1 - 0.75 * t)
    # axopodia: long fine filaments drifting in the current, rippling as they fade
    rng = random.Random(11)
    for d in _fib_dirs(110, 0.7):
        _filament(c, d, d, rng.uniform(0.9, 1.6), drift, wave=rng.uniform(0.03, 0.09),
                  freq=rng.uniform(1.5, 3.5), phase=rng.uniform(0, TAU),
                  alpha=0.9, spacing=8, fade=lambda t: (1 - t) ** 1.3)

    s = sheet(11, "RADIOLARIAN", "Actinomma arcadophorum", "AFTER HAECKEL", "800:1",
              ("Three lattice shells, r = 1 : 0.6 : 0.3", "20 main spines, 110 axopodia"), seed=47)
    s.label(*c.at((-0.21, -0.2, -0.1)), 640, 300, "MEDULLARY SHELL", 1, anchor="end")
    s.label(*c.at((0.78, -0.62, 0.1)), 1960, 300, "CORTICAL SHELL", 2)
    best = max(spines, key=lambda d: c.at(d)[0] - 0.3 * c.at(d)[1])
    s.label(*c.at(tuple(1.35 * x + 0.03 for x in best)), 1960, 1450, "MAIN SPINE", 3)
    s.label(*c.at((-1.9, 0.75, 0.3)), 520, 1300, "AXOPODIUM", 4, anchor="end")
    return c, s


CLOUDS = {
    "engine": engine,
    "fern": fern,
    "nautilus": nautilus,
    "dragonfly": dragonfly,
    "turbofan": turbofan,
    "flower": flower,
    "fish": fish,
    "earth": earth,
    "tree": tree,
    "beetle": beetle,
    "radiolarian": radiolarian,
}
