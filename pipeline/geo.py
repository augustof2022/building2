"""Building geometry, transcribed from the floor plans.

Units are metres. Plan axes: x runs from grid A towards E, y runs from grid 1
(rear) towards the street, z is the elevation printed on the plans (street =
0.00, forecourt = +0.90, ground floor = +1.50, basement 1 = -2.40).

Every flat surface becomes a lightmapped face. Small or curved parts (rails,
frames, sanitary ware) are vertex lit. `build()` returns the whole scene plus
the data the viewer needs: units, partitions, doors, colliders, floor heights.
"""
import math
from collections import defaultdict
from shapely.geometry import Polygon, Point, box as sbox
from shapely.ops import unary_union
from shapely import affinity

# ---------------------------------------------------------------- grid
GX = dict(A=0.0, B=4.225, C=8.0, D=14.0)
GY = {1: 0.0, 2: 5.7, 3: 10.475, 4: 13.7, 5: 18.7, 6: 23.7, 7: 28.7, 8: 33.7}
Z = dict(B2=-5.6, B1=-2.4, G=1.5, L2=5.15, L3=8.65, R=12.0)
CH = 3.0            # clear ceiling height in the units (assumed, not on plan)
CT = 0.45           # column size
def yr(x): return 0.1164 * x                       # rear property line
def xo(y): return 19.5 + 0.0705 * (y - 2.27)       # right property line
def xr(y): return xo(y) - 0.2                      # inside face of that wall

faces, vx, glass, solids = [], [], [], []
units, parts, doors, obst, floors, lamps, zones, labels = [], [], [], [], [], [], [], []

# ---------------------------------------------------------------- primitives
def face(lv, grp, mat, pts, n, dens=1.0):
    faces.append(dict(lv=lv, grp=grp, mat=mat, pts=[tuple(map(float, p)) for p in pts], n=n, dens=dens))

BACK = Polygon([(-1, yr(-1) + .06), (25, yr(25) + .06), (25, 60), (-1, 60)])      # inside of the rear property line
def flat(lv, grp, mat, poly, z, up=True, dens=1.0):
    if isinstance(poly, (list, tuple)): poly = Polygon(poly)
    if poly.is_empty: return
    for g in (poly.geoms if hasattr(poly, 'geoms') else [poly]):
        if g.geom_type != 'Polygon' or g.area < 1e-3: continue
        faces.append(dict(lv=lv, grp=grp, mat=mat, poly=g, z=z, n=(0, 0, 1 if up else -1), dens=dens))

def prism(lv, grp, pts, z0, z1, mat, sides=None, top=None, bot=None, dens=1.0, solid=True):
    """Vertical prism. sides: {edge index: material or None}; None drops the face."""
    pg = Polygon(pts)
    if pg.exterior.is_ccw is False: pts = list(reversed(pts)); sides = {(len(pts) - 2 - i) % len(pts): m for i, m in (sides or {}).items()}
    if solid: solids.append((Polygon(pts), z0, z1, grp))
    for i in range(len(pts)):
        m = (sides or {}).get(i, mat)
        if m is None: continue
        a, b = pts[i], pts[(i + 1) % len(pts)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if d < 1e-4: continue
        n = ((b[1] - a[1]) / d, -(b[0] - a[0]) / d, 0)
        face(lv, grp, m, [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], n, dens)
    if top: flat(lv, grp, top, Polygon(pts), z1, True, dens)
    if bot: flat(lv, grp, bot, Polygon(pts), z0, False, dens)

def box(lv, grp, x0, y0, x1, y1, z0, z1, mat, N=0, S=0, E=0, W=0, T=None, B=None, dens=1.0, solid=True):
    f = lambda v: mat if v == 0 else v
    prism(lv, grp, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mat,
          {0: f(N), 1: f(E), 2: f(S), 3: f(W)}, T, B, dens, solid)

def vmesh(lv, grp, mat, V, F, smooth=False):
    vx.append(dict(lv=lv, grp=grp, mat=mat, v=[tuple(map(float, p)) for p in V], f=F, smooth=smooth))

def bar(lv, grp, mat, a, b, w, h, up=(0, 0, 1), step=0.7, bev=0):
    """Rectangular bar from a to b, cut along its length so vertex light has detail."""
    d = [b[i] - a[i] for i in range(3)]; L = math.sqrt(sum(c * c for c in d))
    if L < 1e-5: return
    t = [c / L for c in d]
    if abs(sum(t[i] * up[i] for i in range(3))) > .95: up = (1, 0, 0)
    s = (t[1] * up[2] - t[2] * up[1], t[2] * up[0] - t[0] * up[2], t[0] * up[1] - t[1] * up[0])
    k = math.sqrt(sum(c * c for c in s)); s = [c / k for c in s]
    u = (s[1] * t[2] - s[2] * t[1], s[2] * t[0] - s[0] * t[2], s[0] * t[1] - s[1] * t[0])
    n = max(1, int(L / step)); V = []; F = []; e, k_ = 1 - 2 * bev / w, 1 - 2 * bev / h
    O = [(-1, -1), (1, -1), (1, 1), (-1, 1)] if not bev else [(-e, -1), (e, -1), (1, -k_), (1, k_), (e, 1), (-e, 1), (-1, k_), (-1, -k_)]
    for q in range(len(O)):
        base = len(V)
        c0 = O[q]; c1 = O[(q + 1) % len(O)]
        for i in range(n + 1):
            for c in (c0, c1):
                V.append([a[j] + d[j] * i / n + s[j] * c[0] * w / 2 + u[j] * c[1] * h / 2 for j in range(3)])
        for i in range(n):
            o = base + 2 * i; F.append((o, o + 1, o + 3, o + 2))
    for e in (0, 1):
        base = len(V)
        for c in O:
            V.append([(b if e else a)[j] + s[j] * c[0] * w / 2 + u[j] * c[1] * h / 2 for j in range(3)])
        i_ = tuple(range(base, base + len(O))); F.append(i_ if e else i_[::-1])
    vmesh(lv, grp, mat, V, F)

def vbox(lv, grp, mat, x0, y0, z0, x1, y1, z1):
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    if dx >= dy and dx >= dz: bar(lv, grp, mat, (x0, (y0 + y1) / 2, (z0 + z1) / 2), (x1, (y0 + y1) / 2, (z0 + z1) / 2), dy, dz)
    elif dy >= dz: bar(lv, grp, mat, ((x0 + x1) / 2, y0, (z0 + z1) / 2), ((x0 + x1) / 2, y1, (z0 + z1) / 2), dx, dz)
    else: bar(lv, grp, mat, ((x0 + x1) / 2, (y0 + y1) / 2, z0), ((x0 + x1) / 2, (y0 + y1) / 2, z1), dy, dx, up=(1, 0, 0))

def lathe(lv, grp, mat, c, prof, n=20, sx=1, sy=1, ang=0, shift=None):
    """Surface of revolution. prof = [(radius, z)...]; shift(z_index) moves a ring."""
    V = []; F = []; ca, sa = math.cos(ang), math.sin(ang)
    for i, (r, z) in enumerate(prof):
        ox = shift[i] if shift else 0
        for k in range(n):
            t = 2 * math.pi * k / n; x = r * sx * math.cos(t) + ox; y = r * sy * math.sin(t)
            V.append((c[0] + x * ca - y * sa, c[1] + x * sa + y * ca, c[2] + z))
    for i in range(len(prof) - 1):
        for k in range(n):
            a = i * n + k; b = i * n + (k + 1) % n; F.append((a, b, b + n, a + n))
    vmesh(lv, grp, mat, V, F, True)

def pane(lv, grp, a, b, z0, z1, mat='glass'):
    glass.append(dict(lv=lv, grp=grp, mat=mat, pts=[(*a, z0), (*b, z0), (*b, z1), (*a, z1)]))

def obstacle(lv, pts, z0, z1, part=None, kind='wall'):
    obst.append(dict(lv=lv, p=[[round(float(c), 3) for c in p] for p in pts], z=[round(z0, 3), round(z1, 3)], **({'part': part} if part else {}), **({'kind': kind} if kind != 'wall' else {})))
def orect(lv, x0, y0, x1, y1, z0, z1, part=None, kind='wall'): obstacle(lv, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, part, kind)

def walk(poly, z, slope=None):
    """Walkable surface. slope = (x0, y0, z0, x1, y1, z1) for ramps and stairs."""
    if isinstance(poly, (list, tuple)): poly = Polygon(poly)
    for g in (poly.geoms if hasattr(poly, 'geoms') else [poly]):
        floors.append(dict(p=[[round(a, 3), round(b, 3)] for a, b in g.exterior.coords[:-1]],
                           holes=[[[round(a, 3), round(b, 3)] for a, b in r.coords[:-1]] for r in g.interiors],
                           z=z, **({'s': slope} if slope else {})))

def zone_of(lv, zone): return zone or ('base' if lv[0] == 'B' else 'court' if lv == 'S' else 'hall')
def lamp(lv, x, y, z, power, kind='spot', size=.12, zone=None, **k):
    lamps.append(dict(lv=lv, x=x, y=y, z=z, power=power, kind=kind, size=size, zone=zone_of(lv, zone), **k))
def downlight(lv, x, y, z, power, r=.075, zone=None):
    lathe(lv, 'ceil', 'trim', (x, y, z), [(r + .018, 0), (r + .018, -.008), (r, -.008), (r - .008, .0)], 18)
    lathe(lv, 'ceil', 'lamp:' + zone_of(lv, zone), (x, y, z - .002), [(r - .006, 0), (.001, 0)][::-1], 18)
    lamp(lv, x, y, z - .02, power, 'spot', r, zone)

def coping(lv, a, b, c, d, z, h=.05):
    """Metal cap on a free wall top, 3 cm over each face."""
    P = [a, b, c, d]; prism(lv, 'body', P, z, z + h, 'metalcap', top='metalcap', bot='metalcap', dens=.5, solid=False)
    solids.append((Polygon(P).buffer(-.031, join_style=2), z - .02, z + h - .004, 'body'))
def downpipe(lv, x, y, nx, ny, z0, z1, r=.05):
    """Rain pipe with brackets, standing off a wall that faces (nx, ny)."""
    c = (x + nx * (r + .03), y + ny * (r + .03)); n = max(2, int((z1 - z0) / 1.5))
    lathe(lv, 'body', 'pipe', (*c, z0), [(r, (z1 - z0) * k / n) for k in range(n + 1)], 14)
    for k in range(int((z1 - z0) / 1.8) + 1): q = z0 + .4 + 1.8 * k; q < z1 and lathe(lv, 'body', 'pipe', (*c, q), [(r, 0), (r + .012, 0), (r + .012, .05), (r, .05)], 14)

# ---------------------------------------------------------------- building parts
def column(lv, x, y, z0, z1, s=CT, mat='white', ang=0, obs=True, dens=1.0):
    if abs(x - (xo(y) - .225)) < .01: ang = -math.atan(.0705); x = xo(y) - .04 - s / 2 / math.cos(ang)
    elif abs(x - .225) < .001: x = .04 + s / 2
    p = [(-s / 2, -s / 2), (s / 2, -s / 2), (s / 2, s / 2), (-s / 2, s / 2)]
    c, d = math.cos(ang), math.sin(ang); p = [(x + a * c - b * d, y + a * d + b * c) for a, b in p]
    prism(lv, 'body', p, z0, z1, mat, top='cap', dens=dens)
    if obs: obstacle(lv, p, z0, z1, None, 'col')

def frame_line(lv, a, b, z0, h, dr=None, transom=2.35, dw=1.3, grp='body', mat='frame', part=None, top=None):
    """Aluminium framed glazing from a to b with optional door gaps [(s0, s1)] in metres along it."""
    top = top or h
    L = math.hypot(b[0] - a[0], b[1] - a[1]); t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    P = lambda s: (a[0] + t[0] * s, a[1] + t[1] * s); w, d = .05, .09
    dr = dr or []
    vert = lambda s, zt=h: bar(lv, grp, mat, (*P(s), z0), (*P(s), z0 + zt), w, d, up=(t[0], t[1], 0)) if False else post(lv, grp, mat, P(s), t, w, d, z0, z0 + zt)
    rail = lambda s0, s1, z, hh=.05: bar(lv, grp, mat, (*P(s0), z0 + z), (*P(s1), z0 + z), d, hh)
    cuts = [0] + [c for q in dr for c in q] + [L]
    rail(0, L, h - .025)
    for i in range(0, len(cuts), 2):
        s0, s1 = cuts[i], cuts[i + 1]
        if s1 - s0 < .04: continue
        n = max(1, round((s1 - s0) / dw))
        rail(s0, s1, .05, .1); rail(s0, s1, transom)
        for k in range(n + 1): vert(s0 + (s1 - s0) * k / n)
        for k in range(n):
            q0, q1 = P(s0 + (s1 - s0) * k / n), P(s0 + (s1 - s0) * (k + 1) / n)
            pane(lv, grp, q0, q1, z0 + .1, z0 + transom); pane(lv, grp, q0, q1, z0 + transom, z0 + h - .04)
        hw = .05; nn = (-t[1] * hw, t[0] * hw); A, B = P(s0), P(s1)
        obstacle(lv, [(A[0] + nn[0], A[1] + nn[1]), (B[0] + nn[0], B[1] + nn[1]), (B[0] - nn[0], B[1] - nn[1]), (A[0] - nn[0], A[1] - nn[1])], z0, z0 + h, part, 'glass')
    for s0, s1 in dr:
        rail(s0, s1, transom)
        for s in (s0, s1): vert(s)
        pane(lv, grp, P(s0), P(s1), z0 + transom, z0 + h - .04)
        doors.append(dict(kind='glass', lv=lv, a=[round(c, 3) for c in P(s0)], b=[round(c, 3) for c in P(s1)], z=z0, h=transom - .03, **({'part': part} if part else {})))

def post(lv, grp, mat, p, t, w, d, z0, z1):
    n = (-t[1], t[0]); n_seg = max(1, int((z1 - z0) / .8)); V = []; F = []
    c = [(p[0] + t[0] * i * w / 2 + n[0] * j * d / 2, p[1] + t[1] * i * w / 2 + n[1] * j * d / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for q in range(4):
        base = len(V)
        for i in range(n_seg + 1):
            z = z0 + (z1 - z0) * i / n_seg; V += [(*c[q], z), (*c[(q + 1) % 4], z)]
        for i in range(n_seg): o = base + 2 * i; F.append((o, o + 1, o + 3, o + 2))
    vmesh(lv, grp, mat, V, F)

def railing(lv, pts, z, h=1.08, zs=None, obs=True, grp='body', step=1.25):
    """Black steel and glass guard, as in the render."""
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]; za, zb = (zs[i], zs[i + 1]) if zs else (z, z)
        L = math.hypot(b[0] - a[0], b[1] - a[1]); n = max(1, round(L / step)); t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        P = lambda k: (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, za + (zb - za) * k / n)
        for k in range(n + 1):
            p = P(k); post(lv, grp, 'black', p, t, .035, .05, p[2], p[2] + h)
        for zz, hh in ((h, .045), (.1, .03)):
            bar(lv, grp, 'black', (*a, za + zz), (*b, zb + zz), .055 if zz == h else .03, hh, bev=.008 if zz == h else 0)
        for k in range(n):
            p, q = P(k), P(k + 1); g = .03
            p2 = (p[0] + t[0] * g, p[1] + t[1] * g); q2 = (q[0] - t[0] * g, q[1] - t[1] * g)
            glass.append(dict(lv=lv, grp=grp, mat='glass', pts=[(*p2, p[2] + .13), (*q2, q[2] + .13), (*q2, q[2] + h - .04), (*p2, p[2] + h - .04)]))
        if obs:
            nn = (-t[1] * .05, t[0] * .05)
            obstacle(lv, [(a[0] + nn[0], a[1] + nn[1]), (b[0] + nn[0], b[1] + nn[1]), (b[0] - nn[0], b[1] - nn[1]), (a[0] - nn[0], a[1] - nn[1])], min(za, zb) - .2, max(za, zb) + h, None, 'rail')

def screen(lv, x0, y0, x1, y1, z0, z1):
    """Perforated timber-tone herringbone screen seen on the render's balconies."""
    L = math.hypot(x1 - x0, y1 - y0); t = ((x1 - x0) / L, (y1 - y0) / L)
    P = lambda s, z: (x0 + t[0] * s, y0 + t[1] * s, z)
    for k in range(3): post(lv, 'ceil' if False else 'body', 'corten', P(L * k / 2, 0), t, .05, .06, z0, z1)
    for z in (z0 + .025, z1 - .025): bar(lv, 'body', 'corten', P(0, z), P(L, z), .06, .05)
    w = L / 2; st = .105
    for k in range(2):
        s0 = k * w; z = z0 - w / 2
        while z < z1:
            for a, b, za, zb in ((0, .5, z, z + w * .5), (.5, 1, z + w * .5, z)):
                # clip to the frame
                p, q = [s0 + a * w, za], [s0 + b * w, zb]
                lo, hi = z0 + .03, z1 - .03
                if max(za, zb) > lo and min(za, zb) < hi:
                    def cl(p, q):
                        if p[1] < lo: f = (lo - p[1]) / (q[1] - p[1]); return [p[0] + (q[0] - p[0]) * f, lo]
                        if p[1] > hi: f = (hi - p[1]) / (q[1] - p[1]); return [p[0] + (q[0] - p[0]) * f, hi]
                        return p
                    p, q = cl(p, q), cl(q, p)
                    bar(lv, 'body', 'corten', P(*p), P(*q), .03, .045, up=(0, 0, 1), step=.3, bev=.005)
            z += st
    orect(lv, min(x0, x1) - .05, min(y0, y1) - .05, max(x0, x1) + .05, max(y0, y1) + .05, z0, z1)
    for s in (L * .25, L * .75):
        p = P(s, z0 + .05); lamp(lv, p[0] - .22 * (1 if abs(t[1]) > .5 else 0), p[1] - .22 * (1 if abs(t[0]) > .5 else 0), z0 + .06, 26, 'up', .05)

def wallbox(lv, x0, y0, x1, y1, z0, z1, mat='paint', part=None, obs=True, **k):
    grp = 'part:' + part if part else 'body'
    box(lv, grp, x0, y0, x1, y1, z0, z1, mat, T='cap', **k)
    if obs: orect(lv, x0, y0, x1, y1, z0, z1, part)

def leaf(lv, a, b, z, h=2.1, kind='wood', part=None):
    """Hinged leaf at a, closing towards b. Frame is static, leaf is animated in the viewer."""
    L = math.hypot(b[0] - a[0], b[1] - a[1]); t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    m = 'frame' if kind == 'glass1' else 'woodframe'
    for p in (a, b): post(lv, 'body', m, p, t, .05, .16, z, z + h)
    bar(lv, 'body', m, (*a, z + h), (*b, z + h), .16, .05)
    doors.append(dict(kind=kind, lv=lv, a=[round(c, 3) for c in a], b=[round(c, 3) for c in b], z=z, h=h - .025))

def wc(lv, x, y, z, ang):
    """Toilet, back of the tank at x, y, facing ang."""
    c, s = math.cos(ang), math.sin(ang); P = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
    b = P(.44, 0)
    lathe(lv, 'body', 'ceramic', (*b, z), [(.15, 0), (.145, .1), (.15, .2), (.19, .33), (.2, .39), (.195, .405)], 22, 1.28, .92, ang, [-.08, -.08, -.06, -.02, 0, 0])
    lathe(lv, 'body', 'ceramic', (*b, z + .405), [(.2, 0), (.203, .012), (.2, .035), (.12, .045), (.001, .046)], 22, 1.28, .92, ang)
    def rb(u0, u1, v, z0, z1, m='ceramic'):
        q = [P(u0, -v), P(u1, -v), P(u1, v), P(u0, v)]
        V = [(*p, z + zz) for zz in (z0, z1) for p in q]
        vmesh(lv, 'body', m, V, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)])
    rb(.01, .19, .19, .36, .77); rb(0, .2, .2, .77, .8); rb(.05, .3, .1, 0, .38)
    p = P(.1, 0); lathe(lv, 'body', 'chrome', (*p, z + .8), [(.03, 0), (.03, .008), (.001, .009)], 14)
    q = [P(0, -.22), P(.72, -.22), P(.72, .22), P(0, .22)]; obstacle(lv, q, z, z + .8, None, 'fix')

def urinal(lv, x, y, z, ang):
    c, s = math.cos(ang), math.sin(ang); p = (x + .13 * c, y + .13 * s)
    lathe(lv, 'body', 'ceramic', (*p, z + .5), [(.02, 0), (.1, .04), (.15, .14), (.15, .4), (.13, .56), (.1, .62), (.001, .63)], 20, .85, 1.05, ang)
    lathe(lv, 'body', 'dark', (*(x + .19 * c, y + .19 * s), z + .7), [(.001, .0), (.085, .02), (.095, .2), (.07, .3), (.001, .31)], 16, .8, 1, ang)

def basin(lv, x, y, z, ang, w=.95):
    """Counter with basin and mirror, back edge centred at x, y."""
    c, s = math.cos(ang), math.sin(ang); P = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
    def slab(u0, u1, v0, v1, z0, z1, m):
        q = [P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)]; V = [(*p, z + zz) for zz in (z0, z1) for p in q]
        vmesh(lv, 'body', m, V, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)])
    slab(0, .5, -w / 2, w / 2, .8, .85, 'counter'); slab(.02, .46, -w / 2 + .02, w / 2 - .02, .3, .8, 'cabinet')
    q = P(.27, 0)
    lathe(lv, 'body', 'ceramic', (*q, z + .85), [(.15, 0), (.19, .06), (.2, .12), (.19, .122), (.17, .07), (.1, .02), (.001, .015)], 24, 1, 1.12, ang)
    f = P(.06, 0); lathe(lv, 'body', 'chrome', (*f, z + .85), [(.02, 0), (.016, .02), (.014, .22), (.001, .225)], 12)
    g = P(.19, 0); bar(lv, 'body', 'chrome', (*f, z + 1.06), (*g, z + 1.045), .022, .018)
    slab(.004, .02, -w / 2 + .08, w / 2 - .08, 1.12, 2.0, 'mirror')
    obstacle(lv, [P(0, -w / 2), P(.5, -w / 2), P(.5, w / 2), P(0, w / 2)], z, z + .9, None, 'fix')

def cassette(lv, x, y, z):
    s = .42
    for a, m, h in ((s, 'trim', .03), (.24, 'grille', .034)):
        V = [(x - a, y - a, z - h), (x + a, y - a, z - h), (x + a, y + a, z - h), (x - a, y + a, z - h)] + [(x - a, y - a, z), (x + a, y - a, z), (x + a, y + a, z), (x - a, y + a, z)]
        vmesh(lv, 'ceil', m, V, [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    for dx, dy, w, d in ((0, .33, .56, .05), (0, -.33, .56, .05), (.33, 0, .05, .56), (-.33, 0, .05, .56)):
        vmesh(lv, 'ceil', 'grille', [(x + dx - w / 2, y + dy - d / 2, z - .032), (x + dx + w / 2, y + dy - d / 2, z - .032), (x + dx + w / 2, y + dy + d / 2, z - .032), (x + dx - w / 2, y + dy + d / 2, z - .032)], [(3, 2, 1, 0)])

def unit(id, name, lv, poly, toilet=None, floor='tile', desc='', use='', lights=None, front=None, balcony=0):
    z = Z[lv]; pg = Polygon(poly); room = pg
    if toilet: tb = sbox(*toilet); room = pg.difference(tb.buffer(.1, join_style=2))
    flat(lv, 'body', floor, room, z)
    flat(lv, 'ceil', 'ceiling', room, z + CH, False)
    if toilet: flat(lv, 'body', 'wctile', tb.buffer(.1, join_style=2).intersection(pg), z); flat(lv, 'ceil', 'ceiling', tb, z + CH, False, .7)
    walk(pg, z)
    x0, y0, x1, y1 = room.bounds
    nx = max(2, round((x1 - x0) / 2.5)); ny = max(2, round((y1 - y0) / 2.4)); pts = []
    for i in range(nx):
        for j in range(ny):
            p = Point(x0 + (x1 - x0) * (i + .5) / nx, y0 + (y1 - y0) * (j + .5) / ny)
            if room.buffer(-.35).contains(p): pts.append(p)
    for p in pts: downlight(lv, p.x, p.y, z + CH, 88, zone='room')
    if toilet: cx, cy = tb.centroid.coords[0]; downlight(lv, cx + .2, cy, z + CH, 45, zone='room')
    n = max(1, round(room.area / 45)); c = room.representative_point()
    cc = room.centroid
    long_x = (x1 - x0) > (y1 - y0)
    for i in range(n):
        f = (i + .5) / n; p = (x0 + (x1 - x0) * f, cc.y) if long_x else (cc.x, y0 + (y1 - y0) * f)
        # sit between the light rows
        q = min((abs(p[0] + dx - a.x) < .6 and abs(p[1] + dy - a.y) < .6 for a in pts for dx, dy in ((0, 0),)), default=False)
        px, py = p
        if any(abs(px - a.x) < .6 and abs(py - a.y) < .6 for a in pts): px += (x1 - x0) / nx / 2
        cassette(lv, px, py, z + CH)
    units.append(dict(id=id, name=name, lv=lv, z=z, poly=[[round(a, 3), round(b, 3)] for a, b in pg.exterior.coords[:-1]],
                      area=round(pg.area, 2), toilet=[round(c, 3) for c in toilet] if toilet else None, use=use, front=front,
                      w=round(pg.bounds[2] - pg.bounds[0], 2), d=round(pg.bounds[3] - pg.bounds[1], 2), balcony=round(balcony, 1), ceil=CH))

def partition(a, b, lv, segs, t=.15, axis='h', at=0.0, glassy=False):
    """Removable wall between two units. axis 'h' runs along x at y = at; 'v' along y at x = at."""
    id = f'{a}|{b}'; z = Z[lv]; ar = 0
    for s0, s1 in segs:
        r = (s0, at - t / 2, s1, at + t / 2) if axis == 'h' else (at - t / 2, s0, at + t / 2, s1)
        if not glassy: wallbox(lv, *r, z, z + CH, 'paint', id)
        flat(lv, 'strip:' + id, 'tile' if lv != 'L3' else 'tile', sbox(*r), z); flat(lv, 'strip:' + id, 'ceiling', sbox(*r), z + CH, False)
        ar += (s1 - s0) * t; walk(sbox(*r), z)
    parts.append(dict(id=id, a=a, b=b, lv=lv, axis=axis, at=at, segs=segs, t=t, area=round(ar, 2)))

def toilet_left(lv, y0, y1, door_wall):
    """Toilet against grid A, 2.5 m wide. door_wall 'N' or 'S'."""
    z = Z[lv]; x1 = 2.7; w = .1; h = z + CH; k = dict(mat='paint')
    yy0 = y0 - w if door_wall == 'N' else y0; yy1 = y1 + w if door_wall == 'S' else y1
    wallbox(lv, x1, yy0, x1 + w, yy1, z, h, 'paint', W='wcwall')
    ya, yb = (y0 - w, y0) if door_wall == 'N' else (y1, y1 + w); inn = dict(S='wcwall') if door_wall == 'N' else dict(N='wcwall')
    d0, d1 = 1.72, 2.55
    wallbox(lv, .2, ya, d0, yb, z, h, 'paint', **inn); wallbox(lv, d1, ya, x1, yb, z, h, 'paint', **inn)
    box(lv, 'body', d0, ya, d1, yb, z + 2.12, h, 'paint', T='cap', B='paint', **inn)
    ym = (ya + yb) / 2
    leaf(lv, (d1, ym), (d0, ym), z)
    # inside face of the A wall and of the shared wall
    face(lv, 'body', 'wcwall', [(.204, y1, z), (.204, y0, z), (.204, y0, h), (.204, y1, h)], (1, 0, 0))
    ys, n = (y1 - .004, -1) if door_wall == 'N' else (y0 + .004, 1)
    face(lv, 'body', 'wcwall', [(.2, ys, z), (x1, ys, z), (x1, ys, h), (.2, ys, h)], (0, n, 0))
    s = 1 if door_wall == 'N' else -1; yb = y1 if s > 0 else y0           # shared wall side
    wc(lv, .21, yb - s * 1.12, z, 0); urinal(lv, .21, yb - s * .42, z, 0); basin(lv, 1.95, yb - s * .006, z, -s * math.pi / 2)

def toilet_rear(lv, x0, x1, y0, y1, side):
    """Toilet at the rear of units 6, 13, 14. side: wall that holds the door, 'E' or 'W'."""
    z = Z[lv]; h = z + CH; w = .1; dx = x1 if side == 'E' else x0 - w
    d0, d1 = 4.62, 5.45; inn = dict(W='wcwall') if side == 'E' else dict(E='wcwall')
    wallbox(lv, dx, y0 - .1, dx + w, d0, z, h, 'paint', **inn); wallbox(lv, dx, d1, dx + w, y1 + w, z, h, 'paint', **inn)
    box(lv, 'body', dx, d0, dx + w, d1, z + 2.12, h, 'paint', T='cap', B='paint', **inn)
    wallbox(lv, x0 if side == 'E' else x0, y1, x1, y1 + w, z, h, 'paint', N='wcwall')
    leaf(lv, (dx + w / 2, d1), (dx + w / 2, d0), z)
    xf, n = (x0 + .004, 1) if side == 'E' else (x1 - .004, -1)
    face(lv, 'body', 'wcwall', [(xf, y0, z), (xf, y1, z), (xf, y1, h), (xf, y0, h)], (n, 0, 0))
    face(lv, 'body', 'wcwall', [(x0, y0 + .004, z), (x1, y0 + .004, z), (x1, y0 + .004, h), (x0, y0 + .004, h)], (0, 1, 0))
    door_x = x1 if side == 'E' else x0; s = 1 if side == 'E' else -1; far = x0 if s > 0 else x1
    wc(lv, far + s * 1.05, y0 + .01, z, math.pi / 2); urinal(lv, far + s * .35, y0 + .01, z, math.pi / 2)
    basin(lv, far + s * .006, y0 + 1.75, z, 0 if s > 0 else math.pi)

def awall(lv, y0, y1, z0, z1, mat='paint', dens=1):
    """Inside face of the left boundary wall."""
    face(lv, 'body', mat, [(.2, y1, z0), (.2, y0, z0), (.2, y0, z1), (.2, y1, z1)], (1, 0, 0), dens)
def corner_post(lv, x0, x1, z0, z1):
    """Closes the corner between a side wall and a rear window."""
    n = 6; zs = [z0 + (z1 - z0) * k / n for k in range(n + 1)]; q = [(x0, yr(x0) + .01), (x1, yr(x1) + .01), (x1, yr(x1) + .3), (x0, yr(x0) + .3)]; k = math.hypot(1, .1164); V, F = [], []
    a, b = (x0, x1 + .008) if x0 == 0 else (x0 - .008, x1)          # laps a little over the low wall, so no seam shows
    face(lv, 'body', 'extgrey', [(a, yr(a), z0), (b, yr(b), z0), (b, yr(b), z1), (a, yr(a), z1)], (.1164 / k, -1 / k, 0))
    for i in (1, 2, 3):          # the inside is lit per corner, so it needs no place in the light maps
        a, b, k = q[i], q[(i + 1) % 4], len(V); V += [(*p, z) for z in zs for p in (a, b)]; F += [(k + 2 * j, k + 2 * j + 1, k + 2 * j + 3, k + 2 * j + 2) for j in range(n)]
    vmesh(lv, 'body', 'paint', V, F)
def rwall(lv, y0, y1, z0, z1, mat='paint', dens=1):
    a, b = (xr(y0), y0), (xr(y1), y1); L = math.hypot(b[0] - a[0], b[1] - a[1])
    face(lv, 'body', mat, [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], (-(b[1] - a[1]) / L, (b[0] - a[0]) / L, 0), dens)
def rearwall(lv, x0, x1, z0, z1, mat='paint', dens=1, outer=True, obs=True):
    a, b = (x0, yr(x0) + .2), (x1, yr(x1) + .2)
    if (x1 - x0) < .05: return
    prism(lv, 'body', [(x0, yr(x0)), (x1, yr(x1)), b, a], z0, z1, mat, {0: 'extgrey' if outer else None, 1: mat, 3: mat}, top='cap', dens=dens)
    if obs: obstacle(lv, [(x0, yr(x0)), (x1, yr(x1)), b, a], z0, z1)

def bulkhead(lv, a, b, z, mat_out='fascia', out=(1, 0), name=None):
    """Band over the glazing: finished ceiling side inside, dark sign band outside."""
    z0, z1 = z + 2.7, z + 3.3; t = .1
    x0, x1 = sorted((a[0], b[0])); y0, y1 = sorted((a[1], b[1]))
    if out[0]: box(lv, 'ceil', x0 - t / 2, y0, x0 + t / 2, y1, z0, z1, 'paint', E=mat_out if out[0] > 0 else 'paint', W=mat_out if out[0] < 0 else 'paint', N=None, S=None, B='fascia', solid=False)
    else: box(lv, 'ceil', x0, y0 - t / 2, x1, y0 + t / 2, z0, z1, 'paint', S=mat_out if out[1] > 0 else 'paint', N=mat_out if out[1] < 0 else 'paint', E=None, W=None, B='fascia', solid=False)

# ---------------------------------------------------------------- typical left wing (units 1-4 / 7-10)
CX = 7.95            # glass line on grid C
def left_wing(lv, ids, wc_y):
    z = Z[lv]; ys = [GY[8] - .1] + [GY[k] for k in (7, 6, 5)] + [GY[4]]
    dy = {0: (30.27, 32.03), 1: (25.2, 27.0), 2: (20.15, 21.93), 3: (15.17, 16.95)}
    for k, id in enumerate(ids):
        y1 = ys[k] - (.075 if k else 0); y0 = ys[k + 1] + (.075 if k < 3 else 0)
        t0, t1 = wc_y[k]
        unit(id, id.replace('U', 'Unit '), lv, [(.2, y0), (CX, y0), (CX, y1), (.2, y1)], (.2, t0, 2.7, t1), front='E')
        toilet_left(lv, t0, t1, 'S' if k in (0, 2) else 'N')
        if k in (0, 2): awall(lv, t1, y1, z, z + CH)
        else: awall(lv, y0, t0, z, z + CH)
        c0 = GY[8 - k - 1] + .225; c1 = GY[8 - k] - (.225 if k else .45)
        frame_line(lv, (CX, c0), (CX, c1), z, 2.7, [(dy[k][0] - c0, dy[k][1] - c0)])
        bulkhead(lv, (CX, c0 - .4), (CX, c1 + .2), z)
        labels.append(dict(lv=lv, text=id.replace('U', 'UNIT '), x=CX + .056, y=(dy[k][0] + dy[k][1]) / 2, z=z + 2.99, ry=90, h=.2))
    for k, (a, b) in enumerate(zip(ids, ids[1:])):
        y = ys[k + 1]
        segs = [(4.45, 7.55)] + ([(2.8, 4.0)] if k in (0, 2) else [(.45, 4.0)])
        if k in (0, 2): wallbox(lv, .2, y - .075, 2.8, y + .075, z, z + CH, E='paint')
        partition(a, b, lv, sorted(segs), at=y)
    front8(lv)

def front8(lv):
    z = Z[lv]; y = GY[8] - .06
    frame_line(lv, (.45, y), (4.0, y), z, 2.7, dw=1.8); frame_line(lv, (6.02, y), (7.55, y), z, 2.7, dw=1.6)
    bulkhead(lv, (.2, y), (4.0, y), z, out=(0, 1)); bulkhead(lv, (6.02, y), (7.95, y), z, out=(0, 1))
    prism(lv, 'body', [(4.0, 33.5), (6.02, 33.5), (6.02, 33.76), (4.0, 33.76)], z, z + 3.0, 'brick', {0: 'paint', 1: 'brick', 2: 'brick', 3: 'brick'}, top='cap')
    prism(lv, 'ceil', [(4.0, 33.5), (6.02, 33.5), (6.02, 33.76), (4.0, 33.76)], z + 3.0, z + 3.3, 'brick', {0: None}, solid=False)
    orect(lv, 4.0, 33.5, 6.02, 33.76, z, z + 3)
    lamp(lv, 5.0, 33.95, z + 1.9, 10, 'updown', .05)
    vbox(lv, 'body', 'black', 4.94, 33.76, z + 1.78, 5.06, 33.86, z + 2.02)

def core_stair(lv0, z0, z1):
    """U stair between grids 3 and 4, from level z0 to z1. First flight on the rear side."""
    H = z1 - z0; n = round(H / .178); half = n // 2; r = H / n; run = (4.4 - 1.4) / (half - 1) if half > 1 else .3
    zl = z0 + half * r; f0, f1 = (10.7, 12.07), (12.17, 13.55)
    def flight(x_from, dirn, y0, y1, zs, cnt):
        tr = 3.0 / cnt; prof = []
        for k in range(cnt):
            xa = x_from + dirn * tr * k; xb = xa + dirn * tr; zt = zs + (k + 1) * r
            face(lv0, 'body', 'steptile', [(xa, y0, zt - r), (xa, y1, zt - r), (xa, y1, zt), (xa, y0, zt)], (-dirn, 0, 0), 1)
            flat(lv0, 'body', 'steptile', sbox(min(xa, xb), y0, max(xa, xb), y1), zt)
            bar(lv0, 'body', 'dark', (xa + dirn * .03, y0, zt + .001), (xa + dirn * .03, y1, zt + .001), .03, .004)
        a, b = (x_from, zs), (x_from + dirn * 3.0, zs + cnt * r)
        n_ = (r * dirn, 0, -tr); q = math.hypot(*n_[::2]); th = .16
        pts = [(a[0], y0, a[1] - th + .02), (b[0], y0, b[1] - th - r + .02 + r * .0), (b[0], y1, b[1] - th - r + .02), (a[0], y1, a[1] - th + .02)]
        face(lv0, 'body', 'paint', pts, (n_[0] / q, 0, n_[2] / q), .7)
        for y, ny in ((y0, -1), (y1, 1)):     # stringer sides
            face(lv0, 'body', 'paint', [(a[0], y, a[1] - th), (b[0], y, b[1] - th - r), (b[0], y, b[1]), (a[0], y, a[1] + r)], (0, ny, 0), .5)
        walk(sbox(min(a[0], b[0]) - .02, y0, max(a[0], b[0]) + .02, y1), 0, [a[0], 0, a[1], b[0], 0, b[1]])
    flight(4.4, -1, *f0, z0, half); flight(1.4, 1, *f1, zl, n - half)
    flat(lv0, 'body', 'steptile', sbox(.2, 10.7, 1.4, 13.55), zl); flat(lv0, 'body', 'paint', sbox(.2, 10.7, 1.4, 13.55), zl - .18, False, .7)
    face(lv0, 'body', 'paint', [(1.4, 10.7, zl - .18), (1.4, 13.55, zl - .18), (1.4, 13.55, zl), (1.4, 10.7, zl)], (1, 0, 0), .5)
    walk(sbox(.2, 10.7, 1.42, 13.55), round(zl, 3))
    # centre wall, following the flights
    prism(lv0, 'body', [(1.4, 12.07), (4.4, 12.07), (4.4, 12.17), (1.4, 12.17)], z0, z1, 'paint', top='cap')
    orect(lv0, 1.4, 12.07, 4.4, 12.17, z0, z1 - .3)
    h = .9
    for (xa, za, xb, zb, y) in ((4.35, z0 + r, 1.45, zl, 12.03), (1.45, zl + r, 4.35, z1, 12.21)):
        bar(lv0, 'body', 'black', (xa, y, za + h), (xb, y, zb + h), .042, .042, step=.4, bev=.012); [bar(lv0, 'body', 'black', (xa + (xb - xa) * f_, y, za + (zb - za) * f_ + h - .02), (xa + (xb - xa) * f_, 12.07 if y < 12.1 else 12.17, za + (zb - za) * f_ + h - .07), .012, .012, step=9) for f_ in (.08, .5, .92)]
    lamp(lv0, .9, 12.1, min(z1 - .5, zl + 2.3), 34, 'spot', .1)
    tube_light(lv0, 2.7, 10.8, z0 + 3.0); tube_light(lv0, 2.7, 13.45, zl + 2.75)

HOLE = sbox(.2, 10.7, 4.4, 13.55)

def core_walls(lv, h=None):
    z = Z[lv]; h = h or CH + .3; zt = Z[{'B1': 'G', 'G': 'L2', 'L2': 'L3', 'L3': 'R'}[lv]] - .35
    wallbox(lv, .2, 10.475, 4.0, 10.7, z, z + CH, 'paint'); wallbox(lv, .2, 13.55, 4.0, 13.7, z, z + CH, 'paint')
    if zt > z + CH + .02:
        t_ = 1.2 if lv == 'B1' else zt; box(lv, 'ceil', .2, 10.475, 4.0, 10.7, z + CH, t_, 'paint', N='concpaint' if lv == 'B1' else None, solid=False); box(lv, 'ceil', .2, 13.55, 4.0, 13.7, z + CH, t_, 'paint', S='concpaint' if lv == 'B1' else None, solid=False)
    awall(lv, 10.7, 13.55, z - .35, zt)
    if lv != 'L3':
        zn = zt + .35; hb = z + CH
        face(lv, 'ceil', 'paint', [(.2, 10.7, zt), (4.4, 10.7, zt), (4.4, 10.7, zn), (.2, 10.7, zn)], (0, 1, 0)); face(lv, 'ceil', 'paint', [(.2, 13.55, zt), (4.4, 13.55, zt), (4.4, 13.55, zn), (.2, 13.55, zn)], (0, -1, 0))
        face(lv, 'ceil', 'paint', [(4.0, 10.7, hb), (4.4, 10.7, hb), (4.4, 10.7, zt), (4.0, 10.7, zt)], (0, 1, 0)); face(lv, 'ceil', 'paint', [(4.0, 13.55, hb), (4.4, 13.55, hb), (4.4, 13.55, zt), (4.0, 13.55, zt)], (0, -1, 0))
        face(lv, 'ceil', 'fascia', [(4.4, 10.7, t_ - .005), (4.4, 13.55, t_ - .005), (4.4, 13.55, zn), (4.4, 10.7, zn)], (-1, 0, 0))

def upper_wing_front(lv, gaps_u):
    pass

# ================================================================ BUILD
def build():
    S = 'S'
    # ------------------------------------------------ slabs and fascias
    foot = Polygon([(0, 0), (19.5, 2.27), (xo(12.5), 12.5), (9.8, 12.5), (9.8, 35.5), (0, 35.5)])
    fx = lambda y: xo(y)
    def fascia(lv, z, th, pts, mat='fascia'):
        for a, b in zip(pts, pts[1:]):
            d = math.hypot(b[0] - a[0], b[1] - a[1]); n = (-(b[1] - a[1]) / d, (b[0] - a[0]) / d, 0)
            face(lv, 'body', mat, [(*a, z - th), (*b, z - th), (*b, z), (*a, z)], n)
    for lv, z in (('L2', Z['L2']), ('L3', Z['L3']), ('R', Z['R'] + .12)):
        th = .35 if lv != 'R' else .47
        fascia(lv, z, th, [(xo(12.5) - .2, 12.5), (9.8, 12.5), (9.8, 35.5), (0, 35.5)][::-1])
        solids.append((foot.difference(HOLE) if lv != 'R' else foot, z - th + .03, z - .04, 'body'))
        # structural slab, so nothing shows through at thresholds and wall tops
        dn = {'L2': 'G', 'L3': 'L2', 'R': 'L3'}[lv]; hole = HOLE.buffer(.004, join_style=2) if lv != 'R' else Polygon(); flat(dn, 'ceil', 'conclight', foot.difference(hole), z - th + .02, False, .3)
        if lv != 'R': flat(lv, 'body', 'concfloor', foot.difference(hole).difference(sbox(0, 0, 20, 3.4)), z - .035, True, .3); flat(lv, 'body', 'concfloor', foot.intersection(sbox(0, 0, 20, 3.4)), z - .05, True, .3)
    # balcony soffits, timber as in the render
    soff = lambda lv: Polygon([(CX + .05, 10.65), (xr(10.65), 10.65), (xr(12.5), 12.5), (9.8, 12.5), (9.8, 35.5), (.2, 35.5), (.2, 33.7), (CX + .05, 33.7)])
    for lv, up in (('G', 'L2'), ('L2', 'L3'), ('L3', 'R')):
        flat(lv, 'ceil', 'soffit', soff(lv), Z[up] - .355, False)
        hall = sbox(4.4, 10.6, CX + .06, 13.62)
        flat(lv, 'ceil', 'ceiling', hall if lv != 'L3' else unary_union([hall, HOLE]), Z[up] - .354, False)
        if lv == 'L2': flat(lv, 'ceil', 'soffit', sbox(CX + .05, 5.75, 9.8, 10.66), Z[up] - .355, False)
        z = Z[up] - .355; pw = 60
        for y in (15.9, 18.6, 21.3, 24.0, 26.7, 29.4, 32.1, 34.7): downlight(lv, 8.9, y, z, pw)
        for x in (1.6, 4.9): downlight(lv, x, 34.7, z, pw)
        for x in (8.9, 11.2, 13.6, 16.0, 18.4): downlight(lv, x, 11.55, z, pw)
        downlight(lv, 6.2, 12.1, z, 60)
        if lv == 'L2':
            for y in (6.9, 8.9): downlight(lv, 8.9, y, z, pw)
    # ------------------------------------------------ outer shell faces
    zt = 13.0
    prism('S', 'shell', [(0, 0), (.2, 0), (.2, 35.5), (0, 35.5)], -.3, 1.2, 'extgrey', {1: None, 0: None}, dens=.35)
    prism('S', 'shell', [(0, 0), (19.5, 2.27), (19.5, 2.47), (0, .2)], -.3, 1.5, 'extgrey', {2: None, 3: None, 1: None}, dens=.35)
    prism('S', 'shell', [(19.5, 2.27), (xo(12.5), 12.5), (xr(12.5), 12.5), (19.3, 2.47)], -.3, 1.2, 'extwhite', {1: None, 2: None, 3: None}, dens=.35)
    for lv, z0, z1 in (('G', 1.2, 4.8), ('L2', 4.8, 8.3), ('L3', 8.3, 11.65), ('R', 11.65, 13.0)):
        face(lv, 'body', 'extgrey', [(0, 0, z0), (0, 35.5, z0), (0, 35.5, z1), (0, 0, z1)], (-1, 0, 0), .3)
        solids.append((sbox(0, 0, .2, 35.5), z0, z1, 'body'))
        face(lv, 'body', 'extgrey', [(0, 35.5, z0), (.2, 35.5, z0), (.2, 35.5, z1), (0, 35.5, z1)], (0, 1, 0), .6)
        awall(lv, 33.7, 35.5, z0, z1, 'extwhite')
        a, b = (xo(2.27), 2.27), (xo(12.5), 12.5)
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        face(lv, 'body', 'extwhite', [(*b, z0), (*a, z0), (*a, z1), (*b, z1)], ((b[1] - a[1]) / L, -(b[0] - a[0]) / L, 0), .3)
        face(lv, 'body', 'extwhite', [(xr(12.5), 12.5, z0), (*b, z0), (*b, z1), (xr(12.5), 12.5, z1)], (0, 1, 0), .6)
        solids.append((Polygon([a, b, (xr(12.5), 12.5), (xr(2.27), 2.27)]), z0, z1, 'body'))
        if lv != 'R': orect(lv, -.2, 0, .2, 35.5, z0, z1); obstacle(lv, [(xr(1), 1), (xo(1) + .3, 1), (xo(12.6) + .3, 12.6), (xr(12.6), 12.6)], z0, z1); rwall(lv, 10.6, 12.5, Z[lv], z1, 'extwhite')
    # ------------------------------------------------ GROUND
    lv = 'G'; z = Z['G']
    left_wing(lv, ['U1', 'U2', 'U3', 'U4'], [(28.775, 30.2), (27.2, 28.625), (18.775, 20.35), (17.05, 18.625)])
    flat(lv, 'body', 'concfloor', Polygon([(.1, .05), (4.2, yr(4.2) + .06), (4.2, .95), (.1, .95)]), 1.503); prism(lv, 'body', [(.03, .01), (4.2, yr(4.2) + .02), (4.2, yr(4.2) + .14), (.03, .13)], 1.5, 1.62, 'extgrey', {1: None, 3: None}, top='metalcap', dens=.5)
    unit('U5', 'Unit 5', lv, [(.2, 1.03), (4.2, 1.03), (4.2, yr(4.2) + .2), (14.05, yr(14.05) + .2), (14.05, 10.55), (4.45, 10.55), (4.45, 10.475), (.2, 10.475)], (.2, 1.03, 2.7, 2.43), front='S')
    toilet_left(lv, 1.03, 2.43, 'S'); awall(lv, 2.43, 10.475, z, z + CH)
    wallbox(lv, .2, .9, 4.2, 1.03, z, z + CH, 'paint', N='extgrey'); rearwall(lv, 4.2, 14.05, z, z + CH)
    face(lv, 'body', 'wcwall', [(.2, 1.034, z), (2.7, 1.034, z), (2.7, 1.034, z + CH), (.2, 1.034, z + CH)], (0, 1, 0))
    b6 = Polygon([(14.2, yr(14.2) + .1), (xr(2.3), 2.36), (xr(3.15), 3.15), (15.87, 3.15), (15.87, 2.75), (14.2, 2.75)])
    unit('U6', 'Unit 6', lv, [(14.2, 2.87), (15.87, 2.87), (15.87, 3.3), (xr(3.3), 3.3), (xr(10.55), 10.55), (14.2, 10.55)], (14.2, 2.87, 15.77, 5.55), front='S', balcony=b6.area)
    toilet_rear(lv, 14.2, 15.77, 2.87, 5.55, 'E')
    wallbox(lv, 14.05, yr(14.05), 14.2, 5.65, z, z + CH, 'paint', E='paint')
    partition('U5', 'U6', lv, [(5.925, 10.25)], at=14.125, axis='v')
    site = Polygon([(.2, .05), (19.4, 2.3), (xr(12), 12), (.2, 12)])
    def rear_balcony(lv, poly, x0, x1, wall_y, door, z):
        flat(lv, 'body', 'walktile', poly, z - .03); walk(poly.buffer(.12), z - .02)
        a, b = (x0, yr(x0) + .05), (x1, yr(x1) + .05)
        prism(lv, 'body', [a, b, (b[0], b[1] + .12), (a[0], a[1] + .12)], z - .35, z + .5, 'extwhite', top='extwhite', dens=.6)
        railing(lv, [(a[0], a[1] + .06), (b[0], b[1] + .06)], z + .45, h=.62)
        zc = Z['L2' if lv == 'G' else 'L3'] - .355; flat(lv, 'ceil', 'soffit', poly.buffer(.06, join_style=2).intersection(site), zc, False, .6); P = list(poly.exterior.coords)[:-1]
        if not poly.exterior.is_ccw: P = P[::-1]
        for q0, q1 in zip(P, P[1:] + P[:1]):          # walls carry on up to the slab
            if abs(q0[1] - yr(q0[0])) < .3 and abs(q1[1] - yr(q1[0])) < .3 and abs(q1[0] - q0[0]) > .5: continue
            d = math.hypot(q1[0] - q0[0], q1[1] - q0[1]); face(lv, 'ceil', 'extwhite', [(*q0, z + CH - .02), (*q1, z + CH - .02), (*q1, zc), (*q0, zc)], (-(q1[1] - q0[1]) / d, (q1[0] - q0[0]) / d, 0), .6)
        cx = poly.centroid; downlight(lv, cx.x, cx.y, zc - .005, 30)
        d0, d1 = door
        return d0, d1
    def balcony_wall(lv, x0, x1, y0, y1, z, d, skew=False):
        d0, d1 = d; x1b = x1
        wallbox(lv, x0, y0, d0, y1, z, z + CH, 'paint', N='extwhite')
        if skew:
            prism(lv, 'body', [(d1, y0), (xr(y0), y0), (xr(y1), y1), (d1, y1)], z, z + CH, 'paint', {0: 'extwhite', 1: None}, top='cap'); obstacle(lv, [(d1, y0), (xr(y0), y0), (xr(y1), y1), (d1, y1)], z, z + CH)
        else: wallbox(lv, d1, y0, x1, y1, z, z + CH, 'paint', N='extwhite')
        box(lv, 'body', d0, y0, d1, y1, z + 2.12, z + CH, 'paint', N='extwhite', T='cap', B='paint')
        ym = (y0 + y1) / 2; leaf(lv, (d0, ym), (d1, ym), z, kind='glass1')
    rear_balcony(lv, b6, 14.2, xr(2.4), 3.2, (0, 0), z); balcony_wall(lv, 15.87, None, 3.15, 3.3, z, (16.15, 17.0), True)
    wallbox(lv, 14.2, 2.75, 15.87, 2.87, z, z + CH, 'wcwall', N='extwhite')
    rwall(lv, 2.4, 3.15, z, z + CH, 'extwhite'); rwall(lv, 3.3, 10.6, z, z + CH)
    for x, y in ((.225, 5.7), (4.225, 5.7), (8.0, 5.7), (14.0, 5.7), (xo(5.7) - .225, 5.7), (4.225, 10.475), (7.775, 10.475), (14.0, 10.475), (xo(10.475) - .225, 10.475),
                 (.225, 13.7), (4.225, 13.7), (7.775, 13.7)): column(lv, x, y, z, z + CH)
    for k in (5, 6, 7):
        for x in (.225, 4.225, 7.775): column(lv, x, GY[k], z, z + CH)
    for x in (.225, 7.775): column(lv, x, 33.475, z, z + CH)
    box(lv, 'ceil', 7.55, 33.25, 8.0, 33.7, z + CH, Z['L2'] - .35, 'white', solid=False)
    for x in (GX['B'], GX['C'], GX['D']): column(lv, x, yr(x) + .3, z, z + CH, ang=.116)
    core_walls(lv)
    yg = 10.58
    frame_line(lv, (4.45, yg), (7.55, yg), z, 2.7, dw=1.05); frame_line(lv, (8.0, yg), (13.775, yg), z, 2.7, [(9.97 - 8.0, 11.77 - 8.0)], dw=1.0)
    frame_line(lv, (14.225, yg), (xr(yg) - .25, yg), z, 2.7, [(16.05 - 14.225, 17.85 - 14.225)], dw=1.4)
    bulkhead(lv, (4.45, yg), (xr(yg), yg), z, out=(0, 1))
    frame_line(lv, (4.45, 13.62), (7.55, 13.62), z, 2.7, dw=1.05); bulkhead(lv, (4.45, 13.62), (7.95, 13.62), z, out=(0, -1))
    labels.append(dict(lv=lv, text='UNIT 5', x=10.87, y=yg + .056, z=z + 2.99, ry=0, h=.2)); labels.append(dict(lv=lv, text='UNIT 6', x=16.95, y=yg + .056, z=z + 2.99, ry=0, h=.2))
    # common floor at +1.50 : hall, walkway, landing before the ramp
    com = Polygon([(4.4, 10.6), (xr(10.6), 10.6), (xr(12.5), 12.5), (13.3, 12.5), (13.3, 13.7), (9.8, 13.7), (9.8, 33.7), (CX, 33.7), (CX, 13.62), (4.4, 13.62)])
    flat(lv, 'body', 'walktile', com, z); walk(com.buffer(.03, join_style=2), z)
    core_stair('G', Z['G'], Z['L2'])
    # front edge of the slab above the basement ramp
    box(lv, 'body', .2, 33.66, 9.8, 33.76, .9, z, 'fascia', N='conclight', T='fascia', B='fascia', dens=.6)
    box(lv, 'body', 9.7, 28.7, 9.8, 33.7, .9, z, 'fascia', W=None, S=None, N=None, dens=.5)
    railing(lv, [(8.02, 33.68), (9.78, 33.68)], z)
    railing(lv, [(9.82, 13.72), (13.3, 13.72)], z)
    box(lv, 'body', 9.8, 13.6, 13.3, 13.7, .9, z, 'walktile', N=None, W=None, E=None, dens=.7)
    # ------------------------------------------------ steps, planters, access ramp
    for y0, y1 in ((13.75, 18.7), (23.7, 28.7)):
        for k in range(3):
            x = 9.8 + .3 * (k); zt_ = 1.5 - .15 * (k + 1)
            box(S, 'body', x, y0, x + .3, y1, .9, zt_, 'steptile', N='steptile', S='steptile', W=None, T='steptile')
            bar(S, 'body', 'dark', (x + .27, y0, zt_ + .001), (x + .27, y1, zt_ + .001), .03, .004)
        face(S, 'body', 'steptile', [(9.8, y1, 1.35), (9.8, y0, 1.35), (9.8, y0, 1.5), (9.8, y1, 1.5)], (1, 0, 0))
        walk(sbox(9.79, y0, 10.72, y1), 0, [9.8, 0, 1.5, 10.7, 0, .9])
        for k in range(1, 4):
            x = 9.8 + .3 * (k - 1); zz = 1.5 - .15 * (k - 1); bar(S, 'body', 'lamp:court', (x + .004, y0 + .1, zz - .03), (x + .004, y1 - .1, zz - .03), .008, .014); lamps.append(dict(lv=S, x=x + .02, y=(y0 + y1) / 2, z=zz - .035, power=9, kind='strip', size=y1 - y0 - .2, axis='y', zone='court'))
    plants = []
    for y0, y1 in ((18.75, 23.65), (28.75, 33.7)):
        zt_ = 1.86; w = .08
        for r in ((9.8, y0, 10.38, y0 + w), (9.8, y1 - w, 10.38, y1), (10.38 - w, y0 + w, 10.38, y1 - w), (9.8, y0 + w, 9.8 + w, y1 - w)):
            box(S, 'body', *r, .9, zt_, 'planter', T='planter')
        flat(S, 'body', 'soil', sbox(9.8 + w, y0 + w, 10.38 - w, y1 - w), zt_ - .07)
        orect('G', 9.8, y0, 10.4, y1, .9, zt_)
        for k in range(4): plants.append([10.09, y0 + (y1 - y0) * (k + .5) / 4, zt_ - .08])
        for k in range(3): lamp(S, 10.5, y0 + (y1 - y0) * (k + .5) / 3, 1.0, 7, 'up', .04)
    xe = 18.8
    def rampstrip(y0, y1, xa, za, xb, zb):
        n = (-(zb - za) / (xb - xa), 0, 1); q = math.hypot(n[0], 1)
        face(S, 'body', 'pave', [(xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)], (n[0] / q, 0, 1 / q))
        walk(sbox(xa, y0, xb, y1), 0, [xa, 0, za, xb, 0, zb])
    rampstrip(12.55, 13.65, 13.3, 1.5, xe, 1.2); rampstrip(13.75, 14.95, 13.3, .9, xe, 1.2)
    pl = Polygon([(xe, 12.55), (xr(12.55), 12.55), (xr(15), 14.95), (xe, 14.95)]); flat(S, 'body', 'pave', pl, 1.2); walk(pl, 1.2)
    for y, (a, b) in ((13.7, ((13.3, 1.5), (xe, 1.32))), (15.0, ((13.3, .98), (xe, 1.28)))):
        prism(S, 'body', [(13.3, y - .05), (xe, y - .05), (xe, y + .05), (13.3, y + .05)], .9, 1.28, 'concrete', top='concrete', dens=.7)
    prism(S, 'body', [(xe, 14.95), (xr(15), 14.95), (xr(15.05), 15.05), (xe, 15.05)], .9, 1.28, 'concrete', top='concrete', dens=.7)
    face(S, 'body', 'concrete', [(13.3, 12.52, .9), (xe + .8, 12.52, .9), (xe + .8, 12.52, 1.5), (13.3, 12.52, 1.5)], (0, 1, 0), .5)
    railing('G', [(13.3, 12.5), (xr(12.5), 12.5)], z)
    railing('S', [(13.35, 13.7), (xe, 13.7)], 0, zs=[1.5, 1.24], h=.95); railing('S', [(13.35, 15.0), (xe, 15.0)], 0, zs=[.95, 1.24], h=.95); railing('S', [(xe, 15.0), (xr(15.0), 15.0)], 1.24, h=.95)
    column('S', 14.0, 13.7, .9, 2.3, mat='white')
    # ------------------------------------------------ SECOND FLOOR
    lv = 'L2'; z = Z['L2']
    left_wing(lv, ['U7', 'U8', 'U9', 'U10'], [(28.775, 30.35), (27.05, 28.625), (18.775, 20.35), (17.05, 18.625)])
    unit('U11', 'Unit 11', lv, [(.2, 5.775), (CX, 5.775), (CX, 10.55), (4.45, 10.55), (4.45, 10.475), (.2, 10.475)], (.2, 5.775, 2.7, 7.35), front='E')
    toilet_left(lv, 5.775, 7.35, 'S'); awall(lv, 7.35, 10.475, z, z + CH)
    wallbox(lv, .2, 5.625, 2.8, 5.775, z, z + CH, 'paint')
    partition('U11', 'U12', lv, [(2.8, 4.0), (4.45, 7.775)], at=5.7)
    frame_line(lv, (CX, 5.925), (CX, 10.25), z, 2.7, [(7.14 - 5.925, 8.92 - 5.925)]); bulkhead(lv, (CX, 5.7), (CX, 10.6), z)
    frame_line(lv, (4.45, yg), (7.55, yg), z, 2.7, dw=1.05); bulkhead(lv, (4.45, yg), (7.95, yg), z, out=(0, 1))
    frame_line(lv, (4.45, 13.62), (7.55, 13.62), z, 2.7, dw=1.05); bulkhead(lv, (4.45, 13.62), (7.95, 13.62), z, out=(0, -1))
    b12 = Polygon([(.2, yr(.2) + .15), (2.7, yr(2.7) + .15), (2.7, 1.7), (.2, 1.7)])
    unit('U12', 'Unit 12', lv, [(.2, 1.82), (2.8, 1.82), (2.8, yr(2.8) + .2), (9.8, yr(9.8) + .2), (9.8, 5.625), (.2, 5.625)], (.2, 1.82, 2.7, 3.35), front='S', balcony=b12.area)
    # unit 12 toilet: door on the east wall, balcony door above it
    h = z + CH
    wallbox(lv, 2.7, 1.7, 2.8, 1.92, z, h, 'paint', W='wcwall'); wallbox(lv, 2.7, 2.75, 2.8, 3.45, z, h, 'paint', W='wcwall')
    box(lv, 'body', 2.7, 1.92, 2.8, 2.75, z + 2.12, h, 'paint', W='wcwall', T='cap', B='paint'); leaf(lv, (2.75, 2.75), (2.75, 1.92), z)
    wallbox(lv, .2, 3.35, 2.7, 3.45, z, h, 'paint', N='wcwall'); wallbox(lv, .2, 1.7, 2.7, 1.82, z, h, 'wcwall', N='extwhite')
    awall(lv, 1.82, 3.35, z, h, 'wcwall'); awall(lv, 3.45, 5.625, z, h); awall(lv, .2, 1.7, z, h + .3, 'extwhite')
    wc(lv, .21, 2.25, z, 0); urinal(lv, .21, 2.95, z, 0); basin(lv, 1.55, 3.344, z, -math.pi / 2)
    rear_balcony(lv, b12, .2, 2.7, 0, (0, 0), z)
    wallbox(lv, 2.7, yr(2.7) + .1, 2.8, .82, z, h, 'paint', W='extwhite'); wallbox(lv, 2.7, 1.65, 2.8, 1.7, z, h, 'paint', W='extwhite')
    box(lv, 'body', 2.7, .82, 2.8, 1.65, z + 2.12, h, 'paint', W='extwhite', T='cap', B='paint'); leaf(lv, (2.75, .82), (2.75, 1.65), z, kind='glass1')
    rearwall(lv, 2.75, 9.875, z, h)
    frame_line(lv, (8.225, 5.7), (9.8, 5.7), z, 2.7, [(.1, 1.5)]); bulkhead(lv, (8.0, 5.7), (9.8, 5.7), z, out=(0, 1))
    wallbox(lv, 9.8, yr(9.8), 9.95, 2.97, z, h, 'paint', E='extwhite'); wallbox(lv, 9.8, 5.7, 9.95, 10.63, z, h, 'paint', W='extwhite', S='extwhite')
    box(lv, 'ceil', 9.8, 5.7, 9.95, 10.63, h, h + .3, 'extwhite', E=None, N=None, solid=False)
    partition('U12', 'U13', lv, [(2.97, 5.7)], at=9.875, axis='v')
    b13 = Polygon([(9.95, yr(9.95) + .1), (14.72, yr(14.72) + .1), (14.72, 2.87), (9.95, 2.87)])
    unit('U13', 'Unit 13', lv, [(9.95, 2.97), (14.72, 2.97), (14.72, 10.55), (9.95, 10.55)], (13.12, 2.97, 14.72, 5.55), front='S', balcony=b13.area)
    toilet_rear(lv, 13.12, 14.72, 2.97, 5.55, 'W')
    rear_balcony(lv, b13, 9.95, 14.72, 0, (0, 0), z); balcony_wall(lv, 9.95, 14.72, 2.87, 2.97, z, (11.83, 12.68))
    wallbox(lv, 14.72, yr(14.72) + .1, 14.87, 5.65, z, h, 'paint', dens=.9)
    partition('U13', 'U14', lv, [(5.85, 10.32)], at=14.795, axis='v')
    b14 = Polygon([(14.87, yr(14.87) + .1), (xr(2.3), 2.36), (xr(3.15), 3.15), (16.6, 3.15), (16.6, 2.87), (14.87, 2.87)])
    unit('U14', 'Unit 14', lv, [(14.87, 2.97), (16.6, 2.97), (16.6, 3.3), (xr(3.3), 3.3), (xr(10.55), 10.55), (14.87, 10.55)], (14.87, 2.97, 16.5, 5.55), front='S', balcony=b14.area)
    toilet_rear(lv, 14.87, 16.5, 2.97, 5.55, 'E'); wallbox(lv, 14.87, 2.87, 16.6, 2.97, z, h, 'wcwall', N='extwhite')
    rear_balcony(lv, b14, 14.87, xr(2.4), 0, (0, 0), z); balcony_wall(lv, 16.6, None, 3.15, 3.3, z, (16.98, 17.83), True)
    rwall(lv, 2.4, 3.15, z, h, 'extwhite'); rwall(lv, 3.3, 10.6, z, h)
    frame_line(lv, (9.95, yg), (14.645, yg), z, 2.7, [(11.4 - 9.95, 13.17 - 9.95)], dw=1.45); frame_line(lv, (14.945, yg), (xr(yg) - .25, yg), z, 2.7, [(16.35 - 14.945, 18.1 - 14.945)], dw=1.4)
    bulkhead(lv, (9.8, yg), (xr(yg), yg), z, out=(0, 1))
    for t, x, y, r in (('UNIT 13', 12.28, yg + .056, 0), ('UNIT 14', 17.22, yg + .056, 0), ('UNIT 12', 9.02, 5.756, 0), ('UNIT 11', CX + .056, 8.03, 90)): labels.append(dict(lv=lv, text=t, x=x, y=y, z=z + 2.99, ry=r, h=.2))
    for x, y in ((.225, 5.7), (4.225, 5.7), (8.0, 5.7), (xo(5.7) - .225, 5.7), (4.225, 10.475), (7.775, 10.475), (xo(10.475) - .225, 10.475), (.225, 13.7), (4.225, 13.7), (7.775, 13.7)): column(lv, x, y, z, h)
    for x, y in ((14.795, 5.7), (14.795, 10.475)): column(lv, x, y, z, h, .3)
    for k in (5, 6, 7):
        for x in (.225, 4.225, 7.775): column(lv, x, GY[k], z, h)
    for x in (.225, 7.775): column(lv, x, 33.475, z, h)
    box(lv, 'ceil', 7.55, 33.25, 8.0, 33.7, h, Z['L3'] - .35, 'white', solid=False)
    for x in (GX['B'], GX['C']): column(lv, x, yr(x) + .3, z, h, ang=.116)
    core_walls(lv)
    com2 = Polygon([(4.4, 10.6), (CX, 10.6), (CX, 5.75), (9.8, 5.75), (9.8, 10.63), (xr(10.63), 10.63), (xr(12.5), 12.5), (9.8, 12.5), (9.8, 35.5), (.2, 35.5), (.2, 33.7), (CX, 33.7), (CX, 13.62), (4.4, 13.62)])
    core_stair('L2', Z['L2'], Z['L3'])
    # ------------------------------------------------ THIRD FLOOR
    lv = 'L3'; z = Z['L3']; h = z + CH
    unit('GYM', 'Gym', lv, [(.2, 13.7), (CX, 13.7), (CX, 33.6), (.2, 33.6)], None, 'gymfloor', use='Gym', front='E')
    awall(lv, 13.7, 33.6, z, h)
    c = [13.925, 18.475, 18.925, 23.475, 23.925, 28.475, 28.925, 33.25]
    frame_line(lv, (CX, c[0]), (CX, c[1]), z, 2.7, [(15.13 - c[0], 16.93 - c[0])]); frame_line(lv, (CX, c[2]), (CX, c[3]), z, 2.7, dw=1.5)
    frame_line(lv, (CX, c[4]), (CX, c[5]), z, 2.7, dw=1.5); frame_line(lv, (CX, c[6]), (CX, c[7]), z, 2.7, [(30.2 - c[6], 32.0 - c[6])])
    bulkhead(lv, (CX, 13.62), (CX, 33.5), z); front8(lv)
    frame_line(lv, (4.45, 13.62), (7.55, 13.62), z, 2.7, dw=1.05); bulkhead(lv, (4.45, 13.62), (7.95, 13.62), z, out=(0, -1))
    unit('PROV', 'Provision for coffee shop', lv, [(.2, yr(.2) + .2), (9.78, yr(9.78) + .2), (9.78, 10.55), (4.45, 10.55), (4.45, 10.475), (.2, 10.475)], None, 'tile', use='Coffee shop expansion', front='S')
    unit('CAFE', 'Coffee shop', lv, [(9.94, yr(9.94) + .2), (xr(2.5), yr(xr(2.5)) + .2), (xr(10.55), 10.55), (9.94, 10.55)], None, 'oakfloor', use='Coffee shop', front='S')
    awall(lv, .2, 10.475, z, h); rearwall(lv, 2.7, 9.94, z, h)
    for x0, x1 in ((.45, 2.7), (9.94, 13.78), (14.22, xr(2.4) - .25)):          # low wall with windows on the rear line
        rearwall(lv, x0, x1, z, z + .9); y0, y1 = yr(x0) + .1, yr(x1) + .1
        frame_line(lv, (x0, y0), (x1, y1), z + .9, 2.1, transom=1.5, dw=1.3)
    for x0, x1 in ((0, .45), (xr(2.4) - .25, xo(yr(19.5)) - .002)): corner_post(lv, x0, x1, z, h)          # the corners beside those windows
    rwall(lv, 2.4, 10.6, z, h)
    id = 'CAFE|PROV'; g = 'part:' + id
    partition('CAFE', 'PROV', lv, [(1.35, 10.6)], t=.16, at=9.86, axis='v', glassy=True)
    for y0, y1 in ((1.35, 2.65), (9.2, 10.63)): wallbox(lv, 9.78, y0, 9.94, y1, z, h, 'paint', id)
    frame_line(lv, (9.86, 2.65), (9.86, 9.2), z, 2.7, [(5.03 - 2.65, 6.8 - 2.65)], grp=g, part=id); box(lv, g, 9.78, 2.65, 9.94, 9.2, z + 2.7, h, 'paint', T='cap', B='fascia')
    frame_line(lv, (4.45, yg), (7.55, yg), z, 2.7, dw=1.05); frame_line(lv, (9.94, yg), (14.645, yg), z, 2.7, [(11.36 - 9.94, 13.13 - 9.94)], dw=1.45); frame_line(lv, (14.945, yg), (xr(yg) - .25, yg), z, 2.7, dw=1.55)
    bulkhead(lv, (4.45, yg), (xr(yg), yg), z, out=(0, 1))
    for t, x, y, r in (('GYM', CX + .056, 16.03, 90), ('GYM', CX + .056, 31.1, 90), ('COFFEE SHOP', 12.25, yg + .056, 0)): labels.append(dict(lv=lv, text=t, x=x, y=y, z=z + 2.99, ry=r, h=.22))
    for x, y in ((.225, 5.7), (8.0, 5.7), (xo(5.7) - .225, 5.7), (7.775, 10.475), (xo(10.475) - .225, 10.475), (.225, 13.7), (4.225, 13.7), (7.775, 13.7)): column(lv, x, y, z, h)
    for x, y in ((14.795, 5.7), (14.795, 10.475)): column(lv, x, y, z, h, .3)
    for k in (5, 6, 7):
        for x in (.225, 7.775): column(lv, x, GY[k], z, h)
    for x in (.225, 7.775): column(lv, x, 33.475, z, h)
    for x in (GX['B'], GX['C'], GX['D']): column(lv, x, yr(x) + .3, z, h, ang=.116)
    core_walls(lv)
    com3 = Polygon([(4.4, 10.6), (9.8, 10.6), (9.8, 10.63), (xr(10.63), 10.63), (xr(12.5), 12.5), (9.8, 12.5), (9.8, 35.5), (.2, 35.5), (.2, 33.7), (CX, 33.7), (CX, 13.62), (4.4, 13.62)])
    railing(lv, [(4.4, 10.75), (4.4, 12.1)], z)
    # ------------------------------------------------ balconies
    for lv, com in (('L2', com2), ('L3', com3)):
        z = Z[lv]; flat(lv, 'body', 'walktile', com, z); walk(com.buffer(.03, join_style=2), z)
        railing(lv, [(1.25, 35.42), (9.72, 35.42)], z + .02); railing(lv, [(9.72, 35.42), (9.72, 32.55)], z + .02); railing(lv, [(9.72, 31.25), (9.72, 12.42)], z + .02)
        railing(lv, [(9.72, 12.42), (12.2, 12.42)], z + .02); railing(lv, [(13.5, 12.42), (xr(12.4), 12.42)], z + .02)
        screen(lv, 9.72, 32.55, 9.72, 31.25, z, z + (3.14 if lv == 'L2' else 2.99)); screen(lv, 12.2, 12.42, 13.5, 12.42, z, z + (3.14 if lv == 'L2' else 2.99))
        # ladder type fire exit at the left front corner
        box(lv, 'body', .2, 35.4, 1.25, 35.5, z, z + 1.1, 'extwhite', T='extwhite'); orect(lv, .2, 35.35, 1.25, 35.5, z, z + 1.1)
        for x in (.45, .95): bar(lv, 'body', 'black', (x, 34.0, z), (x, 34.0, z + 3.1), .04, .04)
        for k in range(10): bar(lv, 'body', 'black', (.45, 34.0, z + .3 * k + .15), (.95, 34.0, z + .3 * k + .15), .025, .025, step=9)
        for yy in (33.76, 35.35): post(lv, 'body', 'black', (1.22, yy), (0, 1), .05, .05, z, z + 1.1)
        orect(lv, .2, 33.8, 1.0, 34.2, z, z + 3)
        labels.append(dict(lv=lv, text='FIRE EXIT', x=.72, y=33.765, z=z + 2.85, ry=0, h=.11, c='#1c8f4e')) if False else None
    # ------------------------------------------------ ROOF
    lv = 'R'; z = Z['R'] + .12
    top = Polygon([(0.2, .2), (xr(2.4), 2.47), (xr(12.5), 12.5), (9.8, 12.5), (9.8, 35.5), (.2, 35.5)])
    inner = Polygon([(.2, .2), (xr(2.4), 2.4), (xr(10.2), 10.2), (7.6, 10.2), (7.6, 33.4), (.2, 33.4)])
    flat(lv, 'body', 'roofdeck', top.difference(inner), z, dens=.35)
    rz = lambda d: 12.35 + .62 * d
    A = [(.2, .27, rz(1)), (7.6, 10.2, rz(0)), (7.6, 33.4, rz(0)), (.2, 33.4, rz(1))]; q = math.hypot(.62 / 7.4, 1)
    face(lv, 'body', 'metalroof', A, (.62 / 7.4 / q, 0, 1 / q), .35)
    k = .62 / 9.0; q = math.hypot(k, 1); B = [(.2, .27, rz(1)), (xr(2.4), 2.45, rz(.86)), (xr(10.2), 10.2, rz(0)), (7.6, 10.2, rz(0))]
    face(lv, 'body', 'metalroof', B, (0, k / q, 1 / q), .35)
    for i in range(1, 27):
        y = 33.4 - i * 1.2
        if y > 10.2: bar(lv, 'body', 'roofrib', (.25, y, rz(1) + .02), (7.55, y, rz(0) + .02), .05, .05, step=3)
    for i in range(1, 10):
        x = 7.6 + i * 1.2; bar(lv, 'body', 'roofrib', (x, 10.15, rz(0) + .02), (x, yr(x) + .4, rz(.9) + .01), .05, .05, step=3)
    for r in ([(7.6, 10.2), (7.68, 10.2), (7.68, 33.48), (7.6, 33.48)], [(.2, 33.4), (7.68, 33.4), (7.68, 33.48), (.2, 33.48)], [(7.6, 10.2), (xr(10.2), 10.2), (xr(10.28), 10.28), (7.6, 10.28)]):
        prism(lv, 'body', r, z, rz(0) + .06, 'fascia', top='fascia', dens=.35)
    prism(lv, 'body', [(0, 0), (19.5, 2.27), (19.5, 2.47), (0, .2)], 11.65, 13.05, 'extgrey', top='extgrey', dens=.3)
    flat(lv, 'body', 'extgrey', sbox(0, 0, .2, 35.5), 13.0, dens=.3); face(lv, 'body', 'extgrey', [(.2, 35.5, z), (.2, .2, z), (.2, .2, 13), (.2, 35.5, 13)], (1, 0, 0), .3)
    flat(lv, 'body', 'extwhite', [(xr(2.4), 2.4), (xo(2.4), 2.4), (xo(12.5), 12.5), (xr(12.5), 12.5)], 13.0, dens=.3); rwall(lv, 2.4, 12.5, z, 13.0, 'extwhite', .3)
    t_ = 13.0; coping('R', (-.03, 0), (.23, 0), (.23, 35.53), (-.03, 35.53), t_); coping('R', (xr(2.3) - .03, 2.44), (xo(2.27) + .03, 2.27), (xo(12.5) + .03, 12.53), (xr(12.5) - .03, 12.53), t_)
    coping('R', (.2, -.01), (19.53, 2.24), (19.53, 2.5), (.2, .254), 13.05)
    for y in (4.6, 11.9): downpipe('S', xo(y), y, .9975, -.0703, -.05, 12.95)
    for x in (9.9, 5.6): downpipe('S', x, yr(x), .1156, -.9933, -.05, 11.6)
    # rear outside faces above and between floors
    for lv2, z0, z1 in (('G', 4.5, 4.8), ('L2', 8.15, 8.3)):
        prism(lv2, 'ceil', [(0, 0), (19.5, 2.27), (19.5, 2.47), (0, .2)], z0, z1, 'extgrey', {2: 'extwhite'}, bot='extwhite', dens=.25, solid=False)
    for z0 in (Z['L2'], Z['L3']): prism('L2' if z0 < 6 else 'L3', 'body', [(0, 0), (19.5, 2.27), (19.5, 2.33), (0, .06)], z0 - .35, z0, 'fascia', {2: None}, dens=.3, solid=False)
    flat('L3', 'ceil', 'extwhite', [(0, 0), (19.5, 2.27), (19.5, 2.47), (0, .2)], 11.65, False, .4)
    # ------------------------------------------------ SITE
    rampL = [(3.75, 42.3), (3.65, 37.2), (2.6, 36.3), (1.3, 35.5), (.6, 34.7), (.3, 33.7), (.25, 31.0)]
    rampR = [(8.35, 42.5), (8.15, 37.2), (7.6, 35.5), (6.6, 34.1), (5.0, 32.6), (4.15, 31.4), (4.0, 30.0)]
    rz_ = [0.0, -.72, -.88, -1.02, -1.14, -1.27, -1.62]      # 2.40 m of headroom under the building edge, as noted on the plan
    rpoly = Polygon(rampL + rampR[::-1])
    slope = lambda y: .9 if y < 36.2 else max(0, .9 - .9 * (y - 36.2) / 6.2)
    fc = Polygon([(9.8, 13.7), (13.3, 13.7), (13.3, 15.05), (xr(15.05), 15.05), (xr(36.2), 36.2), (8.05, 36.2), (7.85, 35.9), (6.6, 34.1), (6.2, 33.7), (9.8, 33.7)]).difference(rpoly.buffer(.15))
    flat(S, 'body', 'pave', fc, .9); walk(fc.buffer(.02), .9)
    sl = [(8.3, 36.2), (xr(36.2), 36.2), (xr(42.6), 42.6), (8.5, 42.4)]; q = math.hypot(.9 / 6.2, 1)
    face(S, 'body', 'pave', [(*p, slope(p[1])) for p in sl], (0, .9 / 6.2 / q, 1 / q)); walk([(8.3, 36.15), (xr(36.2), 36.15), (xr(42.7), 42.7), (8.5, 42.7)], 0, [0, 36.2, .9, 0, 42.4, 0])
    for i in range(len(rampL) - 1):
        a, b, c_, d = rampL[i], rampL[i + 1], rampR[i + 1], rampR[i]; za, zb = rz_[i], rz_[i + 1]
        L = math.hypot((b[0] + c_[0] - a[0] - d[0]) / 2, (b[1] + c_[1] - a[1] - d[1]) / 2)
        t = ((b[0] + c_[0] - a[0] - d[0]) / 2 / L, (b[1] + c_[1] - a[1] - d[1]) / 2 / L); g = (zb - za) / L; q = math.hypot(g, 1)
        for tri in ((a, b, c_), (a, c_, d)):
            zz = {a: za, b: zb, c_: zb, d: za}; face(S, 'body', 'rampconc', [(*p, zz[p]) for p in tri], (-t[0] * g / q, -t[1] * g / q, 1 / q), .8)
        m0, m1 = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2), ((b[0] + c_[0]) / 2, (b[1] + c_[1]) / 2)
        walk(Polygon([a, b, c_, d]).buffer(.03), 0, [*m0, za, *m1, zb])
    flat(S, 'body', 'concfloor', Polygon([(9.8, 12.5), (xr(12.5), 12.5), (xr(28.6), 28.6), (9.8, 28.6)]), .865, True, .3)
    def kerb(pts, side, zbs, ztop):
        a, b = pts[0], pts[1]; L = math.hypot(b[0] - a[0], b[1] - a[1]); q_ = (a[0] - (b[1] - a[1]) / L * .16 * side, a[1] + (b[0] - a[0]) / L * .16 * side); face(S, 'body', 'concrete', [(*a, zbs[0] - .1), (*q_, zbs[0] - .1), (*q_, ztop(a)), (*a, ztop(a))], (0, 1, 0), .8)
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]; L = math.hypot(b[0] - a[0], b[1] - a[1]); n = (-(b[1] - a[1]) / L * .16 * side, (b[0] - a[0]) / L * .16 * side)
            z0 = min(zbs[i], zbs[i + 1]) - .1; z1a, z1b = ztop(a), ztop(b)
            q_ = [a, b, (b[0] + n[0], b[1] + n[1]), (a[0] + n[0], a[1] + n[1])]
            solids.append((Polygon(q_), z0, min(z1a, z1b), 'body')); obstacle(S, q_, z0, max(z1a, z1b))
            for p1, p2, z1_, z2_, s in ((a, b, z1a, z1b, -1), (q_[3], q_[2], z1a, z1b, 1)):
                face(S, 'body', 'concrete', [(*p1, z0), (*p2, z0), (*p2, z2_), (*p1, z1_)], (s * n[0] / .16, s * n[1] / .16, 0), .8)
            face(S, 'body', 'concrete', [(*a, z1a), (*b, z1b), (*q_[2], z1b), (*q_[3], z1a)], (0, 0, 1), .8)
    kerb(rampL, 1, rz_, lambda p: .95 if p[1] > 41 else (1.3 if p[1] > 33.75 else 1.2)); kerb(rampR, -1, rz_, lambda p: slope(p[1]) + .75 if p[1] > 33.9 else 1.2)
    gl = Polygon([(.2, 33.75), (3.6, 37.15), (3.7, 42.3), (.2, 42.1)]).difference(rpoly.buffer(.16)); gl = gl if gl.geom_type == 'Polygon' else max(gl.geoms, key=lambda g: g.area)
    flat(S, 'body', 'pave', gl, .05, dens=.5)
    # existing stall, bottom left of the site plan
    box(S, 'body', .3, 37.5, 3.45, 42.0, .05, 2.85, 'extgrey', T='roofdeck', dens=.6); box(S, 'body', .2, 37.4, 3.55, 42.12, 2.85, 3.05, 'fascia', T='roofdeck', dens=.5); flat(S, 'body', 'fascia', sbox(.2, 37.4, 3.55, 42.12).difference(sbox(.3, 37.5, 3.45, 42.0)), 2.85, False, .5)
    for k in range(7): bar(S, 'body', 'grille', (.5, 42.02, .5 + k * .3), (3.25, 42.02, .5 + k * .3), .03, .26)
    orect(S, .2, 37.4, 3.55, 42.1, -1, 3)
    # left boundary wall in front, right boundary wall with columns
    prism(S, 'body', [(0, 35.5), (.2, 35.5), (.2, 42.1), (0, 42.1)], -.3, 3.1, 'extwhite', {0: None}, dens=.7); coping(S, (-.03, 35.5), (.23, 35.5), (.23, 42.13), (-.03, 42.13), 3.1); orect(S, -.2, 35.5, .2, 42.1, -3, 3)
    ys = [12.5, 18.7, 23.7, 28.7, 33.7, 38.2, 42.95]
    for y0, y1 in zip(ys, ys[1:]):
        H = 3.3 if y0 < 38 else 2.4
        prism(S, 'body', [(xr(y0), y0), (xo(y0), y0), (xo(y1), y1), (xr(y1), y1)], -.3, H, 'extwhite', {0: None, 2: 'extwhite' if y1 > 42 or (y0 < 38 < y1 + .5) else None}, top=None, dens=.8)
        coping(S, (xr(y0) - .03, y0), (xo(y0) + .03, y0), (xo(y1) + .03, y1), (xr(y1) - .03, y1), H)
        obstacle(S, [(xr(y0), y0), (xo(y0) + .3, y0), (xo(y1) + .3, y1), (xr(y1), y1)], -1, H)
    for k in (5, 6, 7): column(S, xo(GY[k]) - .225, GY[k], .9, 3.4, mat='extwhite')
    for y in (15.9, 21.2, 26.2, 31.2, 36.0):
        x = xr(y) - .02; vbox(S, 'body', 'black', x - .08, y - .06, 2.5, x, y + .06, 2.72); lamp(S, x - .2, y, 2.45, 22, 'down', .05)
    # painted parking bays, 2.5 x 5.0 m, angled with the right boundary
    a0 = (14.72, 15.8); ang = math.atan(.0705); ux, uy = math.sin(ang), math.cos(ang); wx, wy = math.cos(ang), -math.sin(ang)
    bays = []
    for k in range(9):
        p = (a0[0] + ux * 2.5 * k, a0[1] + uy * 2.5 * k); line(S, p, (p[0] + wx * 5, p[1] + wy * 5), .9, slope)
        if k < 8: bays.append([round(p[0] + wx * 2.5 + ux * 1.25, 3), round(p[1] + wy * 2.5 + uy * 1.25, 3), round(-ang, 4)]); labels.append(dict(lv=S, text=str(8 - k), x=p[0] + wx * .7 + ux * 1.25, y=p[1] + wy * .7 + uy * 1.25, z=.906 if k < 7 else .906, flat=1, h=.45, c='#e9e7df', ry=0))
    line(S, a0, (a0[0] + ux * 20, a0[1] + uy * 20), .9, slope)
    trees = [[xr(15.7) - .1, 15.65, .9], [xr(35.4) - .35, 36.3, .85]]
    # street and pavement
    flat(S, 'body', 'pavement', [(-40, 42.0), (3.6, 42.2), (3.75, 42.3), (8.35, 42.5), (xo(43), 42.65), (60, 44.6), (60, 47.2), (-40, 44.2)], 0, dens=.18)
    flat(S, 'body', 'asphalt', [(-60, 44.1), (80, 47.8), (80, 57), (-60, 53)], -.12, dens=.12)
    flat(S, 'body', 'pavement', [(-60, 53), (80, 57), (80, 61), (-60, 57)], 0, dens=.12)
    face(S, 'body', 'concrete', [(-40, 44.2, -.12), (60, 47.2, -.12), (60, 47.2, 0), (-40, 44.2, 0)], (-.03, 1, 0), .1)
    walk([(-20, 42.0), (3.75, 42.2), (8.4, 42.4), (22, 42.6), (42, 43.6), (42, 46.6), (-20, 44.8)], 0); walk([(-20, 44.2), (42, 46), (42, 55), (-20, 53)], -.12)
    gr = Polygon([(-60, -40), (80, -40), (80, 61), (-60, 57)]).difference(unary_union([Polygon([(0, 0), (19.5, 2.27), (22.3, 43), (0, 42.1)]), Polygon([(-60, 42.0), (3.6, 42.2), (80, 44.8), (80, 62), (-60, 58)])]))
    flat(S, 'body', 'grass', gr.intersection(sbox(-70, -7, 90, 80)), -.02, dens=.08); q = math.hypot(1, .38)
    for i in range(8):          # hillside down towards the city
        xa = -60 + 17.5 * i; face(S, 'body', 'grass', [(xa, -7, hill(-7)), (xa + 17.5, -7, hill(-7)), (xa + 17.5, -40, hill(-40)), (xa, -40, hill(-40))], (0, -.38 / q, 1 / q), .06)
    for i in range(18):
        a = (-30 + i * 4.2, 49 + i * .11); face(S, 'body', 'line', [(a[0], a[1], -.114), (a[0] + 2, a[1] + .05, -.114), (a[0] + 2, a[1] + .19, -.114), (a[0], a[1] + .14, -.114)], (0, 0, 1), .1)
    # neighbours. the maroon wall on the left follows the render
    box(S, 'ctx', -13, 1, -.12, 36, -.3, 13.6, 'maroon', T='roofdeck', dens=.3); prism(S, 'ctx', [(-13.04, .96), (-.09, .96), (-.09, 36.04), (-13.04, 36.04)], 13.6, 13.7, 'metalcap', top='roofdeck', bot='metalcap', dens=.1)
    box(S, 'ctx', -15, 38.5, -4, 41.2, -.1, 3.2, 'extwhite', T='roofdeck', dens=.14)
    context()
    # ------------------------------------------------ BASEMENTS
    basements(rampL, rampR, plants)
    # walking sideways off the site is closed off by simple limits
    for r in ((-21, 40, -20, 60), (42, 40, 43, 60), (-21, 55, 43, 56), (-20, 41.4, -.1, 41.9), (22.6, 41.6, 43, 42.2)): orect(S, *r, -2, 4)
    return dict(units=units, parts=parts, doors=doors, obst=obst, floors=floors, labels=labels, bays=bays, trees=trees, ctrees=ctrees, plants=plants, bikes=bikes, bcars=bcars,
                Z=Z, lamps=[dict(lv=l['lv'], x=round(l['x'], 2), y=round(l['y'], 2), z=round(l['z'], 2)) for l in lamps])

def wall_openings(a, b, z0, z1, cols, sill, head, mat='ctxglass', shop=False):
    """Rows of windows drawn 4 cm proud of a neighbour's wall from a to b (outside on the right-hand side)."""
    L = math.hypot(b[0] - a[0], b[1] - a[1]); t = ((b[0] - a[0]) / L, (b[1] - a[1]) / L); n = (t[1], -t[0]); w = L / cols * (.86 if shop else .42)
    for k in range(cols):
        c = L * (k + .5) / cols; P = lambda s, o: (a[0] + t[0] * s + n[0] * o, a[1] + t[1] * s + n[1] * o)
        face('S', 'ctx', mat, [(*P(c - w / 2, .02), z0 + sill), (*P(c + w / 2, .02), z0 + sill), (*P(c + w / 2, .02), z0 + head), (*P(c - w / 2, .02), z0 + head)], (n[0], n[1], 0), .1)
        for zz in (sill, head): bar('S', 'ctx', 'trim', (*P(c - w / 2 - .06, .03), z0 + zz), (*P(c + w / 2 + .06, .03), z0 + zz), .1, .08, step=9)
        for s_ in ((-.5, 0, .5) if not shop else (-.5, -.17, .17, .5)): p = P(c + w * s_, .03); bar('S', 'ctx', 'trim', (*p, z0 + sill), (*p, z0 + head), .07, .06, up=(t[0], t[1], 0), step=9)

def house(x0, y0, x1, y1, H, wall, roof, floors_=2, rise=1.9, eave=.7, along='x'):
    """Neighbouring house with a pitched sheet-metal roof."""
    S = 'S'; Q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]; prism(S, 'ctx', Q, -.3, H, wall, dens=.12)
    e = eave; X0, X1, Y0, Y1 = x0 - e, x1 + e, y0 - e, y1 + e; zb = H - .05
    if along == 'x': r0, r1 = (X0 + .02, (Y0 + Y1) / 2), (X1 - .02, (Y0 + Y1) / 2); sl = [([(X0, Y0), (X1, Y0)], [r1, r0], (0, -1)), ([(X1, Y1), (X0, Y1)], [r0, r1], (0, 1))]; half = (Y1 - Y0) / 2; G = [((x0, y0), (x0, y1), (-1, 0)), ((x1, y0), (x1, y1), (1, 0))]
    else: r0, r1 = ((X0 + X1) / 2, Y0 + .02), ((X0 + X1) / 2, Y1 - .02); sl = [([(X1, Y0), (X1, Y1)], [r1, r0], (1, 0)), ([(X0, Y1), (X0, Y0)], [r0, r1], (-1, 0))]; half = (X1 - X0) / 2; G = [((x0, y0), (x1, y0), (0, -1)), ((x0, y1), (x1, y1), (0, 1))]
    q = math.hypot(rise, half); k = (half - e) / half
    for (a, b), (c, d), n in sl:
        face(S, 'ctx', roof, [(*a, zb), (*b, zb), (*c, zb + rise), (*d, zb + rise)], (n[0] * rise / q, n[1] * rise / q, half / q), .1); face(S, 'ctx', 'extwhite', [(*a, zb - .12), (*b, zb - .12), (*c, zb + rise - .12), (*d, zb + rise - .12)], (-n[0] * rise / q, -n[1] * rise / q, -half / q), .08)
        bar(S, 'ctx', 'trim', (*a, zb - .06), (*b, zb - .06), .14, .16, step=6)
    bar(S, 'ctx', 'trim', (*r0, zb + rise + .02), (*r1, zb + rise + .02), .3, .06, step=6)
    for (a, b, n) in G:
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); face(S, 'ctx', wall, [(*a, H), (*b, H), (*m, H + rise * k)], (*n, 0), .12); o = (n[0] * e * .98, n[1] * e * .98); f_ = (half) / (half - e)
        for p in (a, b): w = (m[0] + (p[0] - m[0]) * f_ + o[0], m[1] + (p[1] - m[1]) * f_ + o[1]); bar(S, 'ctx', 'trim', (*w, zb - .04), (m[0] + o[0], m[1] + o[1], zb + rise - .04), .05, .2, step=6)
    fh = H / floors_
    for i in range(4):
        a, b = Q[i], Q[(i + 1) % 4]; L = math.hypot(b[0] - a[0], b[1] - a[1])
        for f in range(floors_): wall_openings(a, b, f * fh, f * fh + fh, max(1, round(L / 3.4)), 1.0, 2.25)

def shops(x0, y0, x1, y1, H, wall, floors_):
    S = 'S'; Q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]; prism(S, 'ctx', Q, -.3, H, wall, top='roofdeck', dens=.12); fh = H / floors_
    prism(S, 'ctx', [(x0 - .15, y0 - .15), (x1 + .15, y0 - .15), (x1 + .15, y1 + .15), (x0 - .15, y1 + .15)], H, H + .4, 'extwhite', top='roofdeck', dens=.07); flat(S, 'ctx', 'extwhite', Polygon([(x0 - .15, y0 - .15), (x1 + .15, y0 - .15), (x1 + .15, y1 + .15), (x0 - .15, y1 + .15)]).difference(sbox(x0, y0, x1, y1)), H, False, .07)
    for i in range(4):
        a, b = Q[i], Q[(i + 1) % 4]; L = math.hypot(b[0] - a[0], b[1] - a[1])
        for f in range(floors_): wall_openings(a, b, f * fh, f * fh + fh, max(1, round(L / (4.5 if f == 0 and i == 0 else 3.0))), .15 if f == 0 and i == 0 else .95, 2.8 if f == 0 and i == 0 else 2.2, shop=f == 0 and i == 0)
    box(S, 'ctx', x0 + .3, y0 - 1.6, x1 - .3, y0, 2.95, 3.07, 'fascia', T='roofdeck', B='extwhite', S=None, dens=.08)

def commercial(x0, y0, x1, y1):
    """Left-hand neighbour: four storeys, terracotta end bays with a grey glazed middle and thin roof slabs."""
    S = 'S'; H = 13.2; Q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]; prism(S, 'ctx', Q, -.3, H, 'ctxorange', top='roofdeck', dens=.12); fh = H / 4
    for i in (1, 3): 
        for f in range(1, 4): wall_openings(Q[i], Q[(i + 1) % 4], f * fh, f * fh + fh, 6, .9, 2.4)
    for f in range(1, 4): wall_openings(Q[0], Q[1], f * fh, f * fh + fh, 5, .9, 2.4)
    xa, xb = x0 + 3.4, x1 - 3.4; box(S, 'ctx', xa, y1, xb, y1 + .7, 3.5, H - .1, 'ctxgrey', T='roofdeck', B='ctxgrey', N=None, dens=.08)
    for f in range(1, 4): wall_openings((xb, y1 + .7), (xa, y1 + .7), f * fh, f * fh + fh, 5, .45, 2.75)
    wall_openings((x1, y1), (x0, y1), 0, fh, 4, .15, 2.7, shop=True); box(S, 'ctx', x0 - .2, y1, x1 + .2, y1 + 1.9, 3.12, 3.3, 'ctxgrey', T='roofdeck', B='extwhite', N=None, dens=.08)
    for z, e in ((H + .02, .7), (H - fh + .1, .45)): 
        if z > H: box(S, 'ctx', x0 - e, y0 - e, x1 + e, y1 + .7 + e, z, z + .28, 'ctxorange', T='roofdeck', B='extwhite', dens=.08)
    box(S, 'ctx', xa + 2, y0 + 6, xb - 2, y1 - 6, H + .3, H + 2.6, 'ctxgrey', T='roofdeck', B=None, dens=.06)

def unfinished(x0, y0, x1, y1):
    """Right-hand neighbour: a bare concrete frame, two slabs on columns, block wall at street level."""
    S = 'S'; nx, ny = 3, 5; X = [x0 + .2 + (x1 - x0 - .4) * i / nx for i in range(nx + 1)]; Y = [y0 + .2 + (y1 - y0 - .4) * i / ny for i in range(ny + 1)]
    prism(S, 'ctx', [(x0 + .1, y0 + .1), (x1 - .1, y0 + .1), (x1 - .1, y1 - .1), (x0 + .1, y1 - .1)], -.3, 3.0, 'ctxraw', dens=.1)
    for k, z in enumerate((3.0, 6.3)):
        box(S, 'ctx', x0 - .5, y0 - .5, x1 + .5, y1 + .5, z, z + .32, 'ctxraw', T='roofdeck', B='ctxraw', dens=.1)
        for i, x in enumerate(X):
            for j, y in enumerate(Y):
                if 0 < i < nx and 0 < j < ny and k: continue
                h = 2.98 if k == 0 else (1.5 if (i + j) % 2 else 2.4); box(S, 'ctx', x - .2, y - .2, x + .2, y + .2, z + .32, z + .32 + h, 'ctxraw', T='ctxraw', B=None, dens=.2)
        if k == 0: box(S, 'ctx', x1 - .3, y0 + .5, x1 - .12, y1 - .5, z + .32, z + 1.5, 'ctxraw', T='ctxraw', B=None, dens=.1)

ctrees = []
def hill(y): return -.02 - max(0, -7 - y) * .38          # the ground falls away behind the building
def context():
    house(25.0, 2, 36, 12.5, 5.6, 'ctx1', 'gired', 2); unfinished(26, 23.5, 38.5, 44)
    commercial(-21, 17, -3.2, 43); house(-20, 1, -7, 12, 5.4, 'ctx1', 'gired', 2); house(-41, 24, -26, 38, 5.6, 'ctx2', 'gigrey', 2); house(43, 4, 57, 17, 5.5, 'ctx1', 'gired', 2, along='y'); house(42.5, 22, 56, 38, 6, 'ctx2', 'gigreen', 2)
    for x0, x1, H, w, f in ((-36, -22, 6.8, 'ctx1', 2), (-19.5, -8, 9.8, 'ctx3', 3), (-5, 9, 6.6, 'ctx2', 2), (12, 27, 10, 'ctx1', 3), (30, 43, 6.6, 'ctx3', 2), (46, 62, 9.6, 'ctx2', 3)): y = 61.5 + .0286 * (x0 + 60) ; shops(x0, y, x1, y + 13, H, w, f)
    # power poles and lines along the far kerb
    top = []
    for x in (-34, -8, 18, 44):
        y = 53.6 + .0286 * (x + 60); lathe('S', 'ctx', 'ctxpole', (x, y, -.1), [(.17, 0), (.15, 4), (.12, 9.2), (.001, 9.21)], 12); bar('S', 'ctx', 'ctxpole', (x, y - 1.0, 8.6), (x, y + 1.0, 8.6), .1, .12, step=9); top.append((x, y))
        lathe('S', 'ctx', 'grille', (x + .38, y, 6.6), [(.001, 0), (.26, .01), (.26, .85), (.001, .86)], 14); bar('S', 'ctx', 'grille', (x, y, 7.6), (x, y - 1.9, 7.9), .06, .06, step=9); bar('S', 'ctx', 'trim', (x, y - 1.7, 7.88), (x, y - 2.3, 7.93), .16, .07, step=9)
    for (xa, ya), (xb, yb) in zip(top, top[1:]):
        for o, z in ((-.9, 8.68), (0, 8.7), (.9, 8.68), (-.12, 6.9), (.05, 6.8), (.14, 6.62), (.05, 6.4), (-.1, 6.2), (.05, 6.05)):
            P = [(xa + (xb - xa) * t / 12, ya + o + (yb - ya) * t / 12, z - (.8 + (o * 7 + z * 3) % .5) * 4 * (t / 12) * (1 - t / 12)) for t in range(13)]
            for p, q in zip(P, P[1:]): bar('S', 'ctx', 'dark', p, q, .017, .017, step=99)
    ctrees.extend([[24.2, 14.6, -.02, 1.15], [33.5, 18.6, -.02, 1.0], [24.0, 19.6, -.02, .9], [-24, 19, -.02, 1.2], [-24.4, 42.6, 0, .95], [40, 14, -.02, 1.3], [39.6, 40, -.02, 1.1], [-27, 60, 0, 1.0], [10.4, 60.6, 0, 1.1], [28.6, 61.4, 0, .95], [-6.4, 59.8, 0, .9]] + [[x, y, hill(y), k] for x, y, k in ((-17, -13, 1.2), (-6, -21, 1.0), (4.5, -26, 1.25), (15, -23, 1.0), (23, -28, 1.3), (31, -17, 1.1), (43, -14, 1.25), (-30, -20, 1.2), (52, -24, 1.2))])

bikes, bcars = [], []
def line(lv, a, b, z, zf=None, w=.1, mat='bayline', grp='body'):
    L = math.hypot(b[0] - a[0], b[1] - a[1]); n = (-(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2)
    pts = [(a[0] + n[0], a[1] + n[1]), (b[0] + n[0], b[1] + n[1]), (b[0] - n[0], b[1] - n[1]), (a[0] - n[0], a[1] - n[1])]
    if zf: z = min(zf(a[1]), zf(b[1]))
    if zf and abs(zf(a[1]) - zf(b[1])) > .001:
        return
    face(lv, grp, mat, [(*p, z + .004) for p in pts], (0, 0, 1), .5)

def bay_col(lv, x0, x1, y0, n, step, z, num, d=1, skew=0):
    """Motorcycle bays: n bays of `step`, running along y."""
    for k in range(n + 1): line(lv, (x0 + skew * k * step, y0 + step * k), (x1 + skew * k * step, y0 + step * k), z, w=.06)
    for k in range(n):
        labels.append(dict(lv=lv, text=str(num + k * d), x=(x0 + x1) / 2 + skew * k * step, y=y0 + step * (k + .5), z=z + .006, flat=1, h=.26, c='#e9e7df', ry=0))
def bay_row(lv, y0, y1, x0, n, step, z, num, d=1):
    for k in range(n + 1): line(lv, (x0 + step * k, y0), (x0 + step * k, y1), z, w=.06)
    for k in range(n): labels.append(dict(lv=lv, text=str(num + k * d), x=x0 + step * (k + .5), y=(y0 + y1) / 2, z=z + .006, flat=1, h=.26, c='#e9e7df', ry=0))

def tube_light(lv, x, y, z, L=1.2, axis='x'):
    a, b = ((x - L / 2, y, z), (x + L / 2, y, z)) if axis == 'x' else ((x, y - L / 2, z), (x, y + L / 2, z))
    bar(lv, 'ceil', 'trim', a, b, .09, .05); bar(lv, 'ceil', 'lamp:' + zone_of(lv, None), (*a[:2], z - .035), (*b[:2], z - .035), .05, .02)
    lamps.append(dict(lv=lv, x=x, y=y, z=z - .06, power=42, kind='tube', size=L, axis=axis, zone=zone_of(lv, None)))

foot_g = Polygon([(.2, .1), (xr(2.4), 2.4), (xr(12.5), 12.5), (9.8, 12.5), (9.8, 33.7), (.2, 33.7)])
def basements(rampL, rampR, plants):
    y7 = 28.7; ST = sbox(8.1, 1.25, 11.0, 5.7)
    # The main ramp passes the opening between grids 5 and 6; the side ramp turns off it, up to the basement 1 floor.
    OY0, OY1, SX = 19.225, 23.175, 8.0; SIDE = sbox(3.95, OY0, SX, OY1)
    PR = [(31.0, -1.62), (28.7, -1.86), (23.7, Z['B1']), (21.3, -2.55), (19.225, -3.0), (13.7, -4.8), (12.5, -5.13), (10.4, -5.3)]
    def zr(y):
        for (ya, za), (yb, zb) in zip(PR, PR[1:]):
            if yb <= y <= ya: return za + (zb - za) * (ya - y) / (ya - yb)
    def tri(lv, grp, mat, P, up=True, dens=1):
        a, b, c = [[q[k] - P[0][k] for k in range(3)] for q in P]; n = [b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0]]; q = math.sqrt(sum(v * v for v in n)) * (1 if (n[2] > 0) == up else -1); face(lv, grp, mat, P, tuple(v / q for v in n), dens)
    def under_wall(x, n, lv, ya, yb, top, mat='concpaint', z0=None):
        ys = [ya] + sorted(y for y, _ in PR if ya < y < yb) + [yb]
        for a, b in zip(ys, ys[1:]): face(lv, 'body', mat, [(x, a, z0 if z0 is not None else zr(a) - .05), (x, b, z0 if z0 is not None else zr(b) - .05), (x, b, top(b)), (x, a, top(a))], (n, 0, 0), .8)
    def ramps():
        th = .3; ysd = [OY0, 21.3, OY1]; B1 = Z['B1']
        for a, b in zip(ysd, ysd[1:]):
            A, B, C, D = (3.95, a, zr(a)), (3.95, b, zr(b)), (SX, b, B1), (SX, a, B1); dn = lambda p: (p[0], p[1], p[2] - th)
            for P in ((A, B, C), (A, C, D)): tri('B1', 'body', 'rampconc', P); tri('B2', 'ceil', 'conclight', [dn(p) for p in P], False, .7)
        for i in range(8):                                   # ruled surface, walked in strips
            ya, yb = OY0 + (OY1 - OY0) * i / 8, OY0 + (OY1 - OY0) * (i + 1) / 8; walk(sbox(3.9, ya - .02, SX + .02, yb + .02), 0, [3.95, 0, zr((ya + yb) / 2), SX, 0, B1])
        for y, n in ((OY0, 1), (OY1, -1)):                   # kerbs either side, and the slab edge seen from below
            face('B1', 'body', 'concrete', [(3.95, y, zr(y)), (SX, y, B1), (SX, y, B1 + .12), (3.95, y, B1 + .12)], (0, n, 0), .8)
            box('B1', 'body', 4.1, y - .15 if n > 0 else y, SX, y if n > 0 else y + .15, B1, B1 + .12, 'concrete', **{'S' if n > 0 else 'N': None}, T='yellow' if False else 'concrete', dens=.7, solid=False)
            y_ = y - .012 * n; face('B2', 'ceil', 'conclight', [(3.95, y_, zr(y) - th), (SX, y_, B1 - th), (3.95, y_, B1 - th)], (0, -n, 0), .6)
            orect('B1', 4.0, min(y, y - .15 * n), SX, max(y, y - .15 * n), B1 - .2, B1 + 1)
            for x in (4.6, 5.9, 7.2, 7.95): post('B1', 'body', 'yellow', (x, y - .075 * n), (1, 0), .07, .07, B1 + .1, B1 + .95)
            bar('B1', 'body', 'yellow', (4.35, y - .075 * n, B1 + .93), (7.98, y - .075 * n, B1 + .93), .05, .05)
        # ramp from the street end down to basement 1
        L, Rr = [(.25, 31.0), (.2, 28.7), (.2, 23.7)], [(4.0, 30.0), (3.95, 28.7), (3.95, 23.7)]; H = [-1.62, zr(28.7), B1]
        for i in range(2):
            a, b, c, d = (*L[i], H[i]), (*L[i + 1], H[i + 1]), (*Rr[i + 1], H[i + 1]), (*Rr[i], H[i])
            for P in ((a, b, c), (a, c, d)): tri('B1', 'body', 'rampconc', P)
        walk([(.2, 28.68), (3.98, 28.68), (4.03, 30.02), (.22, 31.03)], 0, [0, 30.5, -1.62, 0, 28.7, zr(28.7)]); walk(sbox(.2, 23.68, 3.98, 28.72), 0, [0, 28.7, zr(28.7), 0, 23.7, B1])
        # wall on the inner side of the ramp, full height
        for a, b in ((OY1, y7 + .1), (13.7, OY0)):
            under_wall(3.95, -1, 'B1', a, b, lambda y: 1.2); solids.append((sbox(3.96, a, 4.09, b), -2.6, 1.2, 'body')); orect('B1', 3.95, a, 4.1, b, min(zr(a), zr(b)), 1.2)
            if a < 20: face('B1', 'body', 'concpaint', [(4.1, a, B1), (4.1, b, B1), (4.1, b, 1.2), (4.1, a, 1.2)], (1, 0, 0))
            else: face('B1', 'body', 'concpaint', [(4.1, a, B1), (4.1, 23.8, B1), (4.1, 23.8, 1.2), (4.1, a, 1.2)], (1, 0, 0))
        face('B1', 'body', 'concpaint', [(3.95, OY1, zr(OY1)), (4.1, OY1, B1), (4.1, OY1, 1.2), (3.95, OY1, 1.2)], (0, -1, 0)); face('B1', 'body', 'concpaint', [(3.95, OY0, zr(OY0)), (4.1, OY0, B1), (4.1, OY0, 1.2), (3.95, OY0, 1.2)], (0, 1, 0))
        orect('B1', 3.96, 28.6, 4.3, 30.2, -2.4, 1.2)
        # between ramp wall and cashier office
        wallbox('B1', 4.1, 23.7, 4.4, 23.95, B1, 1.2, 'concpaint')
        # ticket dispenser and exit terminal on an island at the top of the side ramp
        for y, m in ((20.1, 'frame'), (22.2, 'frame')):
            vbox('B1', 'body', m, 8.15, y - .16, B1, 8.5, y + .16, B1 + 1.25); vbox('B1', 'body', 'yellow', 8.14, y - .17, B1 + .95, 8.51, y + .17, B1 + 1.02); orect('B1', 8.15, y - .16, 8.5, y + .16, B1, B1 + 1.3)
        labels.append(dict(lv='B1', text='TICKET', x=8.52, y=22.2, z=B1 + 1.14, ry=90, h=.062, c='#fff')); labels.append(dict(lv='B1', text='EXIT', x=8.52, y=20.1, z=B1 + 1.14, ry=90, h=.062, c='#fff'))
        labels.append(dict(lv='B1', text='BASEMENT 1', x=3.945, y=21.2, z=.75, ry=-90, h=.24)) if False else None
        face('B1', 'ceil', 'fascia', [(3.94, OY0, .45), (3.94, OY1, .45), (3.94, OY1, 1.2), (3.94, OY0, 1.2)], (-1, 0, 0)); face('B1', 'ceil', 'fascia', [(4.1, OY0, .45), (4.1, OY1, .45), (4.1, OY1, 1.2), (4.1, OY0, 1.2)], (1, 0, 0)); flat('B1', 'ceil', 'fascia', sbox(3.94, OY0, 4.1, OY1), .45, False)
        labels.append(dict(lv='B1', text='BASEMENT 1 PARKING', x=3.93, y=21.2, z=.82, ry=-90, h=.24)); labels.append(dict(lv='B1', text='EXIT TO STREET', x=4.11, y=21.2, z=.82, ry=90, h=.24))
    # stair between the basements
    def bstair():
        z0, z1 = Z['B2'], Z['B1']; H = z1 - z0; n = 18; r = H / n; tr = (5.7 - 2.4) / 9; zl = z0 + 9 * r
        for (x0, x1, d, ys, zs) in ((8.15, 9.45, -1, 5.7, z0), (9.6, 10.95, 1, 2.4, zl)):
            for k in range(9):
                ya = ys + d * tr * k; yb = ya + d * tr; zt = zs + (k + 1) * r
                face('B2', 'body', 'concrete', [(x0, ya, zt - r), (x1, ya, zt - r), (x1, ya, zt), (x0, ya, zt)], (0, -d, 0)); flat('B2', 'body', 'concrete', sbox(x0, min(ya, yb), x1, max(ya, yb)), zt)
                bar('B2', 'body', 'yellow', (x0, ya + d * .03, zt + .001), (x1, ya + d * .03, zt + .001), .04, .004)
            ye = ys + d * 3.3; ze = zs + 9 * r; q = math.hypot(r, tr)
            face('B2', 'body', 'concrete', [(x0, ys, zs - .15), (x1, ys, zs - .15), (x1, ye, ze - .3), (x0, ye, ze - .3)], (0, d * r / q, -tr / q), .6)
            for x, nx in ((x0, -1), (x1, 1)): face('B2', 'body', 'concrete', [(x, ys, zs - .15), (x, ye, ze - .3), (x, ye, ze), (x, ys, zs + r)], (nx, 0, 0), .5)
            walk(sbox(x0 - .07, min(ys, ye) - .02, x1 + .07, max(ys, ye) + .02), 0, [0, ys, zs, 0, ye, ze])
        flat('B2', 'body', 'concrete', sbox(8.1, 1.3, 11.0, 2.4), zl); flat('B2', 'body', 'concrete', sbox(8.1, 1.3, 11.0, 2.4), zl - .18, False, .6); walk(sbox(8.1, 1.25, 11, 2.42), zl)
        prism('B2', 'body', [(9.47, 2.4), (9.58, 2.4), (9.58, 5.6), (9.47, 5.6)], z0, z1 - .3, 'concrete', top='concrete'); orect('B2', 9.47, 2.4, 9.58, 5.6, z0, z1 + 1)
        railing('B1', [(8.15, 5.66), (9.5, 5.66)], z1); railing('B1', [(9.53, 5.66), (9.53, 2.4)], z1, obs=False)
    bstair(); ramps()
    orect('B2', 8.1, 1.25, 11.0, 2.4, Z['B2'], Z['B2'] + 1.1); orect('B2', 9.6, 2.4, 11.0, 4.4, Z['B2'], Z['B2'] + 1.1); orect('B2', 8.1, 2.4, 9.5, 4.6, Z['B2'], Z['B2'] + .8)      # no crawling under the stair
    for lv in ('B1', 'B2'):
        z = Z[lv]; cz = {'B1': 1.2, 'B2': Z['B1'] - .3}[lv]
        full = Polygon([(.2, .2 + yr(.2)), (xr(2.4), 2.4), (xr(y7), y7 - .2), (.2, y7 - .2)])
        RH = sbox(.2, 13.7, 3.95, y7)
        fl = full
        if lv == 'B1': fl = full.difference(unary_union([ST, RH, SIDE]))
        else: fl = full.difference(Polygon([(.2, 5.8), (4.0, 5.8), (7.5, 5.8), (7.5, 5.8), (4.0, 10.45), (4.0, y7), (.2, y7)]).buffer(0).union(sbox(.2, 6.2, 4.05, y7)).union(sbox(4.0, 6.2, 7.5, 10.3)))
        # rooms
        rooms = []
        def room(name, poly, wallmat='paint', floor='tile'):
            p = Polygon(poly); rooms.append((name, p)); flat(lv, 'body', floor, p, z + .012); c = p.representative_point(); tube_light(lv, c.x, c.y, z + 2.75)
            flat(lv, 'ceil', 'ceiling', p, z + 2.8, False, .6)
        if lv == 'B1':
            room('Admin office', [(.2, 2.05), (7.7, 2.05), (7.7, 5.4), (4.45, 5.4), (4.45, 5.7), (.2, 5.7)])
            wallbox(lv, .2, 1.95, 7.85, 2.05, z, cz, 'paint', N='concrete'); wallbox(lv, 7.7, 1.2, 7.85, 5.6, z, cz, 'paint', E='concrete')
            wallbox(lv, .2, 5.7, 4.0, 5.85, z, cz, 'paint', S='concpaint'); wallbox(lv, 4.45, 5.4, 5.05, 5.5, z, cz, 'paint', S='concpaint'); wallbox(lv, 6.85, 5.4, 7.7, 5.5, z, cz, 'paint', S='concpaint')
            box(lv, 'body', 5.05, 5.4, 6.85, 5.5, z + 2.12, cz, 'paint', S='concpaint', T='cap', B='paint'); doors.append(dict(kind='glass', lv=lv, a=[5.05, 5.45], b=[6.85, 5.45], z=z, h=2.1))
            wallbox(lv, 11.0, 1.35, 11.15, 5.75, z, cz, 'concpaint')
            room('Toilet', [(17.55, 4.0), (xr(4.0), 4.0), (xr(5.5), 5.5), (17.55, 5.5)], floor='wctile'); wallbox(lv, 17.45, 2.4, 17.55, 4.2, z, cz, 'concpaint', E='wcwall'); wallbox(lv, 17.45, 5.05, 17.55, 5.6, z, cz, 'concpaint', E='wcwall')
            box(lv, 'body', 17.45, 4.2, 17.55, 5.05, z + 2.12, cz, 'concpaint', T='cap', B='paint'); leaf(lv, (17.5, 4.2), (17.5, 5.05), z)
            wallbox(lv, 17.55, 3.9, xr(3.9), 4.0, z, cz, 'wcwall'); wallbox(lv, 17.55, 5.5, xr(5.5), 5.6, z, cz, 'wcwall')
            wc(lv, xr(4.45) - .02, 4.4, z + .012, math.pi); urinal(lv, xr(5.1) - .02, 5.1, z + .012, math.pi)
            room('Electrical room', [(17.55, 5.6), (xr(5.6), 5.6), (xr(10.4), 10.4), (17.55, 10.4)], floor='concfloor')
            wallbox(lv, 17.45, 5.6, 17.55, 7.6, z, cz, 'concpaint'); wallbox(lv, 17.45, 8.5, 17.55, 10.5, z, cz, 'concpaint'); box(lv, 'body', 17.45, 7.6, 17.55, 8.5, z + 2.12, cz, 'concpaint', T='cap', B='paint'); leaf(lv, (17.5, 8.5), (17.5, 7.6), z)
            wallbox(lv, 17.45, 10.4, xr(10.4), 10.5, z, cz, 'concpaint')
            for k in range(3): vbox(lv, 'body', 'steel', xr(6.5) - .42, 6.0 + k * .75, z + .02, xr(6.5) - .02, 6.7 + k * .75, z + 1.95)
            core_walls('B1'); core_stair('B1', Z['B1'], Z['G'])
            box(lv, 'body', 1.4, 12.17, 4.4, 13.55, z, z + .9, 'paint', E='paint', dens=.5) if False else None
            wallbox(lv, 4.3, 12.17, 4.4, 13.55, z, 1.14, 'concpaint')
            railing(lv, [(.25, 13.78), (3.95, 13.78)], z)
            bay_row(lv, 8.0, 10.3, 1.0, 7, 1.0, z, 5); bay_col(lv, 10.05, 12.55, 9.0, 10, 1.0, z, 12); bay_col(lv, 12.55, 15.05, 9.0, 8, 1.25, z, 22) if False else bay_col(lv, 12.55, 15.05, 9.0, 1, 1.35, z, 22)
            bay_col(lv, 12.55, 15.05, 10.6, 7, 1.0, z, 23); bay_col(lv, 17.05, 19.55, 10.6, 9, 1.0, z, 30); bay_row(lv, 3.0, 5.6, 11.75, 1, 1.1, z, 39); bay_row(lv, 3.0, 5.6, 12.85, 1, 1.35, z, 40); bay_row(lv, 3.0, 5.6, 14.2, 3, .97, z, 41)
            for x in (10.95, 14.25, 16.75, 19.2): line(lv, (x, 23.55), (x, 28.45), z)
            for x, n in ((12.5, 1), (15.45, 2), (17.95, 3)): labels.append(dict(lv=lv, text=f'ADMIN {n}', x=x, y=27.9, z=z + .006, flat=1, h=.26, c='#e9e7df', ry=0)); bcars.append([x, 25.9, z, -math.pi / 2, n])
            bay_col(lv, 4.85, 8.0, 14.0, 4, 1.13, z, 1); 
            for k in (0, 1, 3): bikes.append([6.4, 14.57 + 1.13 * k, z, math.pi if k % 2 else 0, k])
            for x, y, a in ((1.5, 9.15, 1.57), (3.5, 9.15, 1.57), (4.5, 9.15, 1.57), (6.5, 9.15, 1.57), (11.3, 10.5, 0), (11.3, 13.5, 0), (13.8, 13.1, 3.14), (13.8, 16.1, 3.14), (18.3, 13.1, 3.14), (18.3, 14.1, 3.14), (18.3, 17.1, 3.14)): bikes.append([x, y, z, a, len(bikes)])
        else:
            room('Admin office', [(.2, 2.0), (7.7, 2.0), (7.7, 4.6), (4.45, 4.6), (2.7, 4.6), (.2, 4.6)])
            wallbox(lv, .2, 1.9, 7.85, 2.0, z, cz, 'paint', N='concrete'); wallbox(lv, 7.7, 1.2, 7.85, 5.6, z, cz, 'paint', E='concrete')
            wallbox(lv, .2, 4.6, 5.05, 4.7, z, cz, 'paint', S='concpaint'); wallbox(lv, 6.85, 4.6, 7.7, 4.7, z, cz, 'paint', S='concpaint'); box(lv, 'body', 5.05, 4.6, 6.85, 4.7, z + 2.12, cz, 'paint', S='concpaint', T='cap', B='paint')
            doors.append(dict(kind='glass', lv=lv, a=[5.05, 4.65], b=[6.85, 4.65], z=z, h=2.1)); wallbox(lv, .2, 5.7, 4.2, 5.85, z, cz, 'concpaint'); wallbox(lv, 4.2, 4.7, 4.35, 5.85, z, cz, 'concpaint')
            wallbox(lv, 11.0, 1.35, 11.15, 5.7, z, cz, 'concpaint')
            room('Maintenance', [(11.15, 2.35), (xr(2.4), 2.45), (xr(5.5), 5.5), (11.15, 5.5)], floor='concfloor')
            wallbox(lv, 11.15, 5.5, 11.5, 5.6, z, cz, 'concpaint'); wallbox(lv, 13.3, 5.5, xr(5.5), 5.6, z, cz, 'concpaint'); box(lv, 'body', 11.5, 5.5, 13.3, 5.6, z + 2.12, cz, 'concpaint', T='cap', B='paint'); doors.append(dict(kind='wood2', lv=lv, a=[11.5, 5.55], b=[13.3, 5.55], z=z, h=2.1))
            for nm, y0, y1, d0 in (('Generator / electrical room', 5.6, 10.45, 7.7), ('Fire protection room', 10.55, 13.75, 11.7)):
                room(nm, [(14.25, y0), (xr(y0), y0), (xr(y1), y1), (14.25, y1)], floor='concfloor'); wallbox(lv, 14.1, y0, 14.25, d0, z, cz, 'concpaint'); wallbox(lv, 14.1, d0 + .9, 14.25, y1, z, cz, 'concpaint')
                box(lv, 'body', 14.1, d0, 14.25, d0 + .9, z + 2.12, cz, 'concpaint', T='cap', B='paint'); leaf(lv, (14.17, d0), (14.17, d0 + .9), z); wallbox(lv, 14.1, y1, xr(y1), y1 + .1, z, cz, 'concpaint')
            vbox(lv, 'body', 'yellow', 16.2, 6.9, z + .15, 18.6, 8.2, z + 1.55); vbox(lv, 'body', 'dark', 16.1, 6.85, z, 18.7, 8.25, z + .15); orect(lv, 16.1, 6.85, 18.7, 8.25, z, z + 1.6)
            for x in (16.4, 18.0): lathe(lv, 'body', 'red', (x, 12.2, z), [(.5, 0), (.5, 1.7), (.4, 1.9), (.001, 1.95)], 24); orect(lv, x - .5, 11.7, x + .5, 12.7, z, z + 2)
            # ramp from basement 1, turning at the bottom
            pr = PR[2:]
            for (ya, za), (yb, zb) in zip(pr, pr[1:]):
                q = math.hypot(ya - yb, za - zb); face(lv, 'body', 'rampconc', [(.2, ya, za), (3.95, ya, za), (3.95, yb, zb), (.2, yb, zb)], (0, -(za - zb) / q, (ya - yb) / q)); walk(sbox(.2, yb, 3.98, ya + .02), 0, [0, ya, za, 0, yb, zb])
            face(lv, 'body', 'rampconc', [(.2, 10.4, -5.3), (4.05, 10.4, -5.3), (4.05, 5.85, -5.3), (.2, 5.85, -5.3)], (0, 0, 1)); walk(sbox(.2, 5.85, 4.07, 10.42), -5.3)
            q = math.hypot(3.45, .3); face(lv, 'body', 'rampconc', [(4.05, 5.85, -5.3), (7.5, 5.85, -5.6), (7.5, 10.4, -5.6), (4.05, 10.4, -5.3)], (.3 / q, 0, 3.45 / q)); walk(sbox(4.05, 5.85, 7.52, 10.42), 0, [4.05, 0, -5.3, 7.5, 0, -5.6])
            flat(lv, 'body', 'concfloor', sbox(4.45, 4.7, 7.7, 5.86), z); walk(sbox(4.35, 4.6, 7.7, 5.9), z)
            
            face(lv, 'body', 'concpaint', [(3.95, 10.4, -5.5), (3.95, 13.7, -5.5), (3.95, 13.7, -2.4), (3.95, 10.4, -2.4)], (-1, 0, 0)); prism(lv, 'body', [(3.95, 10.4), (4.1, 10.4), (4.1, 10.41), (3.95, 10.41)], z, cz, 'concpaint', {1: None, 2: None, 3: None}, solid=False)
            for a, b, tp in ((10.3, OY0, None), (OY0, OY1, 1), (OY1, y7 - .2, None)): under_wall(4.1, 1, lv, a, b, (lambda y: min(cz, zr(y) - .2)) if tp else (lambda y: cz), z0=z)
            solids.append((sbox(3.96, 10.4, 4.09, y7 - .2), z, -3.4, 'body')); orect(lv, 3.95, 10.4, 4.1, y7 - .2, z, -3.35); orect(lv, 3.95, 10.4, 4.1, OY0, z, cz)
            wallbox(lv, 4.1, 10.3, 7.55, 10.45, z, cz, 'concpaint')
            bay_col(lv, 5.0, 7.9, 10.9, 10, 1.22, z, 1); bay_col(lv, 11.2, 13.2, 6.3, 8, 1.0, z, 11); bay_col(lv, 11.8, 13.8, 16.2, 8, 1.0, z, 19); bay_col(lv, 13.8, 15.8, 16.2, 8, 1.0, z, 27); bay_col(lv, 17.8, 19.8, 15.3, 9, 1.0, z, 35, 1, .0705); bay_row(lv, 26.0, 28.3, 8.7, 12, 1.0, z, 55, -1)
            for x, y, a in ((6.5, 12.7, 0), (6.5, 15.2, 0), (6.5, 18.8, 0), (12.2, 7.8, 0), (12.2, 10.8, 0), (12.7, 17.7, 0), (12.7, 20.7, 0), (14.9, 18.7, 3.14), (14.9, 21.7, 3.14), (18.9, 17.8, 3.14), (19.1, 20.8, 3.14), (10.2, 27.1, 1.57), (13.2, 27.1, 1.57), (15.2, 27.1, 1.57), (18.2, 27.1, 1.57)): bikes.append([x, y, z, a, len(bikes)])
        # cashier office
        room('Cashier office', [(4.45, 23.95), (7.7, 23.95), (7.7, y7 - .2), (4.45, y7 - .2)]); wallbox(lv, 4.35, 23.8, 7.85, 23.95, z, cz, 'paint', N='concpaint'); wallbox(lv, 4.35, 23.95, 4.47, y7 - .2, z, cz, 'paint', W='concpaint')
        wallbox(lv, 7.7, 23.95, 7.85, 24.2, z, cz, 'paint', E='concpaint'); wallbox(lv, 7.7, 25.3, 7.85, 25.75, z, cz, 'paint', E='concpaint'); wallbox(lv, 7.7, 26.6, 7.85, y7 - .2, z, cz, 'paint', E='concpaint')
        wallbox(lv, 7.7, 24.2, 7.85, 25.3, z, z + 1.0, 'paint', E='concpaint'); [box(lv, 'body', 7.7, ya_, 7.85, yb_, z + 2.12, cz, 'paint', E='concpaint', T='cap', B='paint') for ya_, yb_ in ((24.2, 25.3), (25.75, 26.6))]; pane(lv, 'body', (7.78, 24.2), (7.78, 25.3), z + 1.0, z + 2.12); leaf(lv, (7.775, 25.75), (7.775, 26.6), z)
        labels.append(dict(lv=lv, text='CASHIER', x=7.856, y=24.75, z=z + 2.4, ry=90, h=.18, c='#f4efe4'))
        # parking floor and ceilings
        used = unary_union([p for _, p in rooms]); pk = fl.difference(used.buffer(.02)).difference(sbox(.2, 0, 7.75, 1.95 if lv == 'B1' else 1.9))
        flat(lv, 'body', 'concfloor', pk, z); walk(full if lv == 'B2' else unary_union([full.difference(unary_union([ST, RH, HOLE, SIDE])), HOLE]), z) if lv == 'B1' else walk(fl.union(used), z)
        cz = 1.2 if lv == 'B1' else Z['B1'] - .3; bldg = Polygon([(.2, 0.3), (xr(2.4), 2.4), (xr(12.5), 12.5), (9.8, 12.5), (9.8, y7), (.2, y7)])
        if lv == 'B1':
            flat(lv, 'ceil', 'conclight', bldg.difference(HOLE).difference(used), cz, False, .7); court = Polygon([(9.8, 12.5), (xr(12.5), 12.5), (xr(y7), y7), (9.8, y7)]); flat(lv, 'ceil', 'conclight', court, .6, False, .7)
            face(lv, 'ceil', 'conclight', [(9.8, 12.5, .6), (9.8, y7, .6), (9.8, y7, 1.2), (9.8, 12.5, 1.2)], (-1, 0, 0), .5); face(lv, 'ceil', 'conclight', [(9.8, 12.5, .6), (xr(12.5), 12.5, .6), (xr(12.5), 12.5, 1.2), (9.8, 12.5, 1.2)], (0, -1, 0), .5)
            flat(lv, 'ceil', 'conclight', sbox(.2, y7, 8.0, 33.7), 1.2, False, .6); solids.append((sbox(0, 0, 9.8, 33.7).intersection(BACK).difference(HOLE), 1.23, 1.46, 'body')); flat(lv, 'ceil', 'conclight', sbox(.2, 0, 9.8, 33.7).intersection(BACK).difference(HOLE.buffer(.004, join_style=2)), 1.215, False, .3); flat('G', 'body', 'concfloor', foot_g.difference(HOLE.buffer(.004, join_style=2)), 1.465, True, .3); solids.append((court, .63, .85, 'body'))
        else: flat(lv, 'ceil', 'conclight', full.difference(unary_union([ST, RH, used, SIDE])), cz, False, .7); sl = full.difference(unary_union([ST, RH, SIDE])); solids.append((sl, Z['B1'] - .27, Z['B1'] - .04, 'body')); flat('B2', 'ceil', 'conclight', sl, Z['B1'] - .285, False, .3); flat('B1', 'body', 'concfloor', sl, Z['B1'] - .035, True, .3)
        if lv == 'B2':
            t0, t1 = Z['B1'] - .3, Z['B1']
            face(lv, 'ceil', 'concrete', [(8.1, 5.7, t0), (11.0, 5.7, t0), (11.0, 5.7, t1), (8.1, 5.7, t1)], (0, -1, 0)); face(lv, 'ceil', 'concrete', [(8.1, 1.25, t0), (8.1, 5.7, t0), (8.1, 5.7, t1), (8.1, 1.25, t1)], (1, 0, 0)); face(lv, 'ceil', 'concrete', [(11.0, 1.25, t0), (11.0, 5.7, t0), (11.0, 5.7, t1), (11.0, 1.25, t1)], (-1, 0, 0))
            face(lv, 'ceil', 'concrete', [(.2, 13.7, t0), (3.95, 13.7, t0), (3.95, 13.7, t1), (.2, 13.7, t1)], (0, 1, 0))
            rearwall(lv, 8.0, 11.1, t0, t1, 'concrete', .7, False, False)
        # retaining walls
        awall(lv, .2, 10.475 if lv == 'B1' else y7, z, cz if lv == 'B1' else Z['B1'], 'concrete', .8)
        if lv == 'B1': awall(lv, 13.7, 33.7, z, 1.2, 'concrete', .8)
        rwall(lv, 2.4, y7, z, cz, 'concrete', .8); rearwall(lv, .2, xr(2.4), z, cz, 'concrete', .7, False)
        xs = 4.15 if lv == 'B1' else .2
        prism(lv, 'body', [(xs, y7 - .2), (xr(y7), y7 - .2), (xr(y7), y7 + .1), (xs, y7 + .1)], z, cz if lv == 'B2' else .9, 'concrete', {2: None, 1: None}, dens=.8); orect(lv, xs, y7 - .2, 23, y7 + .1, z, cz)
        if lv == 'B1':
            face(lv, 'body', 'concrete', [(xs, y7 - .2, .9), (9.8, y7 - .2, .9), (9.8, y7 - .2, 1.2), (xs, y7 - .2, 1.2)], (0, -1, 0), .5)
        orect(lv, -.3, 0, .2, 34, z, cz); obstacle(lv, [(xr(0), 0), (23, 0), (24, 29), (xr(29), 29)], z, cz)
        # columns and beams
        zt = cz
        cols = [(.225, 5.7), (4.225, 5.7), (7.95, 5.7), (14, 5.7), (xo(5.7) - .225, 5.7), (4.225, 10.475), (7.775, 10.475), (14, 10.475), (xo(10.475) - .225, 10.475), (4.225, 13.7), (7.775, 13.7), (14, 13.7)]
        for k in (5, 6, 7): cols += [(.225, GY[k]), (4.225, GY[k]), (7.775, GY[k]), (14, GY[k]), (xo(GY[k]) - .225, GY[k])]
        for x in (8.0, 14.0): cols.append((x, yr(x) + .42))
        for x, y in cols:
            y = min(y, y7 - .3); top_ = zt if (lv == 'B2' or (y < 12.5 or x < 9.8)) else .6
            column(lv, x, y, z, top_, mat='concpaint')
            if x > 4.5 and y > 6: 
                for s in (.225,): lathe(lv, 'body', 'yellow', (x, y, z + .5), [(.3195, 0), (.3195, .5)], 4, ang=math.pi / 4)
        for y in (5.7, 10.475, 13.7, 18.7, 23.7):
            hz = zt if (lv == 'B2' or y < 12.5) else .6
            if lv == 'B1' and y > 12: box(lv, 'ceil', 4.0, y - .15, 9.8, y + .15, 1.2 - .4, 1.2, 'conclight', B='conclight', W=None, dens=.5, solid=False)
            box(lv, 'ceil', 9.8 if y > 12.5 or lv == 'B1' else (11.15 if y < 6 else 7.6), y - .15, xr(y), y + .15, hz - .35, hz, 'conclight', B='conclight', E=None, dens=.5, solid=False)
        hz = zt if lv == 'B2' else .6
        box(lv, 'ceil', 13.85, 5.7, 14.15, y7 - .2, hz - .35, hz, 'conclight', B='conclight', N=None, S=None, dens=.5, solid=False)
        # exposed services
        for x, m, r_ in ((9.0, 'red', .05), (9.25, 'steel', .035)): bar(lv, 'ceil', m, (x, 6.2, hz - .42), (x, y7 - .4, hz - .42), r_ * 2, r_ * 2, step=1.2)
        for y in (8.2, 12.2, 16.2, 20.2, 24.6):
            for x in (10.6, 12.6, 16.2):
                if lv == 'B2' and x > 14 and y < 14: continue
                tube_light(lv, x, y + .01, hz - .1 if x < 13 or True else hz)
        for y in (15, 19, 22): tube_light(lv, 6, y, zt - .45)
        for y in ((8.0,) if lv == 'B1' else (8.0,)): tube_light(lv, 2.5, y, zt - .3); tube_light(lv, 5.8, y, zt - .3)
        for y in (16.0, 20.5, 25.5, 30.0):
            if lv == 'B1' or y < 24: tube_light(lv, 2.1, y, (1.2 if lv == 'B1' else min(-2.75, 0)) - .1 if lv == 'B1' or y < 13.6 else -2.5 + 0) if lv == 'B1' else None
        for nm, p in rooms: zones.append(dict(lv=lv, name=nm, poly=[[round(a, 2), round(b, 2)] for a, b in p.exterior.coords[:-1]], area=round(p.area, 1)))
    # openings in the ground slab seen from below, ramp opening front edge
    face('B1', 'body', 'concrete', [(3.95, 28.7, -1.95), (4.0, 30.03, -1.8), (4.0, 30.03, 1.2), (3.95, 28.7, 1.2)], (-1, 0, 0), .8)

if __name__ == '__main__':
    import json
    P = build()
    for u in P['units']: print(u['id'], u['area'], u['w'], u['d'], 'balcony', u['balcony'])
    for p in P['parts']: print(p['id'], p['area'])
    print(len(faces), 'faces', len(vx), 'vx', sum(len(v['f']) for v in vx), len(glass), len(lamps), len(obst), len(floors))
    ar = defaultdict(float)
    for f in faces: 
        if 'poly' in f: ar[f['lv']] += f['poly'].area * f['dens'] ** 2
        else:
            p = f['pts']; a = [p[1][i] - p[0][i] for i in range(3)]; b = [p[-1][i] - p[0][i] for i in range(3)]
            c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]); ar[f['lv']] += math.sqrt(sum(q * q for q in c)) * f['dens'] ** 2
    print(dict(ar))
