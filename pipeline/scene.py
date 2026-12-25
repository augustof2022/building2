"""Turns the geometry from geo.py into triangles with texture and lightmap coordinates."""
import math, numpy as np, pickle, sys
from collections import defaultdict
from shapely.geometry import Polygon, Point, box as sbox
from shapely import prepare, contains_xy
import mapbox_earcut as earcut
import geo
from mats import M, ATLAS
PAD = 4

def split(pg, out, lim=.62):
    x0, y0, x1, y1 = pg.bounds; w, h = x1 - x0, y1 - y0
    if (pg.area / max(w * h, 1e-9) > lim and max(w, h) < 24) or max(w, h) < 1.2: out.append(pg); return
    m = (x0 + x1) / 2 if w > h else (y0 + y1) / 2
    for b in ((sbox(x0, y0, m, y1), sbox(m, y0, x1, y1)) if w > h else (sbox(x0, y0, x1, m), sbox(x0, m, x1, y1))):
        g = pg.intersection(b)
        for q in (g.geoms if hasattr(g, 'geoms') else [g]):
            if q.geom_type == 'Polygon' and q.area > 1e-3: split(q, out, lim)

def make():
    data = geo.build(); F = []
    for f in geo.faces:
        if 'poly' in f:
            out = []; split(f['poly'], out)
            for pg in out:
                rings = [np.array(pg.exterior.coords[:-1])] + [np.array(r.coords[:-1]) for r in pg.interiors]
                v = np.concatenate(rings); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
                t = earcut.triangulate_float64(v, ends).reshape(-1, 3)
                P = np.column_stack([v, np.full(len(v), f['z'])]); F.append(dict(f, P=P, T=t, st=v.copy(), c=(*pg.representative_point().coords[0], f['z'])))
        else:
            P = np.array(f['pts']); n = np.array(f['n'], float)
            if abs(n[2]) > .5: st = P[:, :2].copy()
            else:
                a = P[1, :2] - P[0, :2]; a /= max(np.linalg.norm(a), 1e-9)
                if abs(a[0]) > abs(a[1]): a = a * np.sign(a[0])
                else: a = a * np.sign(a[1])
                st = np.column_stack([P[:, :2] @ a, P[:, 2]])
            F.append(dict(f, P=P, T=np.array([(0, i, i + 1) for i in range(1, len(P) - 1)]), st=st, c=tuple(P.mean(0))))
    # orient triangles with the normal. plan (x, y down, z up) maps to viewer (x, z, y)
    for f in F:
        P, T, n = f['P'], f['T'], np.array(f['n'], float); V = P[:, [0, 2, 1]]; N = n[[0, 2, 1]]
        c = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]) @ N
        T = T.copy(); T[c < 0] = T[c < 0][:, ::-1]; f['T'] = T[np.abs(c) > 1e-9]
    # drop faces buried in other solids
    sol = [(p, a, b, g) for p, a, b, g in geo.solids]; [prepare(s[0]) for s in sol]; keep = []
    for f in F:
        P, T = f['P'], f['T']
        if not len(T): continue
        w = np.array([(1/3, 1/3, 1/3), (.9, .05, .05), (.05, .9, .05), (.05, .05, .9), (.5, .45, .05), (.05, .5, .45), (.45, .05, .5)])
        S = np.einsum('kc,tcd->tkd', w, P[T]).reshape(-1, 3) + np.array(f['n'], float) * .015
        inside = np.zeros(len(S), bool); isp = f['grp'].startswith('part')
        for p, a, b, g in sol:
            if g.startswith('part') and not isp: continue       # partitions can be taken away
            m = (S[:, 2] > a + .002) & (S[:, 2] < b - .002) & ~inside
            if m.any(): inside[m] = contains_xy(p, S[m, 0], S[m, 1])
        if not inside.all(): keep.append(f)
    print('faces', len(F), '->', len(keep)); F = keep
    # which unit does a face look into
    U = [(u['id'], u['lv'], u['z'], Polygon(u['poly'])) for u in data['units']]
    def owner(lv, c, n):
        q = np.array(c) + np.array(n, float) * .05
        for id, l, z, pg in U:
            if l == lv and z - .06 < q[2] < z + geo.CH + .06 and pg.contains(Point(q[0], q[1])): return id
        return ''
    for f in F: f['own'] = '' if f['grp'][:4] in ('part', 'stri') else owner(f['lv'], f['c'], f['n'])
    # lightmap packing, one atlas per level
    for lv, size in ATLAS.items():
        L = [f for f in F if f['lv'] == lv]
        for f in L:
            s = f['st']; f['o'] = s.min(0); f['wh'] = (s.max(0) - s.min(0)) * f['dens']; f['rot'] = f['wh'][1] > f['wh'][0]
        def pack(d):
            R = []
            for i, f in enumerate(L):
                w, h = f['wh'][::-1] if f['rot'] else f['wh']; R.append((int(math.ceil(h * d)) + 1 + 2 * PAD, int(math.ceil(w * d)) + 1 + 2 * PAD, i))
            R.sort(reverse=True); pos = {}; shelves = []; top = 0
            for h, w, i in R:
                if w > size: return None
                for s in shelves:
                    if s[2] + w <= size and h <= s[1]: pos[i] = (s[2], s[0]); s[2] += w; break
                else:
                    if top + h > size: return None
                    shelves.append([top, h, w]); pos[i] = (0, top); top += h
            return pos
        lo, hi = 1, 200
        for _ in range(18):
            m = (lo + hi) / 2
            if pack(m): lo = m
            else: hi = m
        pos = pack(lo); print(lv, 'atlas', size, 'density %.1f px/m' % lo, len(L))
        for i, f in enumerate(L):
            q = (f['st'] - f['o']) * f['dens'] * lo
            if f['rot']: q = q[:, ::-1]
            f['lm'] = (q + np.array(pos[i]) + PAD + .5) / size
            w, h = f['wh'][::-1] if f['rot'] else f['wh']; x, y = pos[i]; f['px'] = (int(x), int(y), int(math.ceil(w * lo)) + 1 + 2 * PAD, int(math.ceil(h * lo)) + 1 + 2 * PAD)
        # texels that sit inside another solid would bake black and bleed, so mark the good ones
        for op in (0, 1):
            K = np.zeros((size, size), bool); SL = [q for q in sol if not (op and q[3].startswith('part'))]
            for f in L:
                x, y, w, h = f['px']; u, v = np.meshgrid(np.arange(w) - PAD, np.arange(h) - PAD); q = np.stack([u, v], -1).reshape(-1, 2) / lo / f['dens']
                if f['rot']: q = q[:, ::-1]
                n = np.array(f['n'], float); st = f['st']; A = np.column_stack([st, np.ones(len(st))]); C = np.linalg.lstsq(A, f['P'], rcond=None)[0]      # st to position
                p = np.column_stack([q + f['o'], np.ones(len(q))]) @ C + n * .012; ok = np.zeros(len(p), bool)
                for t in f['T']:
                    a, b, c = f['st'][t]; M2 = np.column_stack([b - a, c - a]); d = np.linalg.det(M2)
                    if abs(d) < 1e-12: continue
                    r = (q + f['o'] - a) @ np.linalg.inv(M2).T; e = .75 / lo / f['dens'] / max(math.sqrt(abs(d)), 1e-3); ok |= (r[:, 0] > -e) & (r[:, 1] > -e) & (r.sum(1) < 1 + e)
                x0, y0, z0 = p.min(0); x1, y1, z1 = p.max(0)
                for s, a, b, g in SL:
                    if b < z0 or a > z1: continue
                    B = s.bounds
                    if B[0] > x1 or B[2] < x0 or B[1] > y1 or B[3] < y0: continue
                    m = ok & (p[:, 2] > a - .002) & (p[:, 2] < b + .002)
                    if m.any(): j = np.flatnonzero(m); ok[j[contains_xy(s, p[j, 0], p[j, 1])]] = False
                K[y:y + h, x:x + w] = ok.reshape(h, w)
            data.setdefault('mask', {})[lv + ('-open' if op else '')] = np.packbits(K); data.setdefault('charts', {})[lv] = [f['px'] for f in L]
    data['zones'] = geo.zones; data['faces'] = F; data['vx'] = geo.vx; data['glass'] = geo.glass; data['lampdefs'] = geo.lamps
    for v in geo.vx:
        P = np.array(v['v']); c = P.mean(0); v['own'] = '' if v['grp'][:4] == 'part' else owner(v['lv'], c, (0, 0, 0)); v['v'] = P
    return data

if __name__ == '__main__':
    d = make(); pickle.dump(d, open(sys.argv[1], 'wb')); print('triangles', sum(len(f['T']) for f in d['faces']))
