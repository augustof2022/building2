"""Turns the geometry from geo.py into triangles with texture and lightmap coordinates."""
import math, numpy as np, pickle, sys
from collections import defaultdict
from shapely.geometry import Polygon, Point, box as sbox
from shapely.ops import unary_union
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

RANK = dict(brick=6, extwhite=5, extgrey=5, fascia=5, metalcap=6, tile=4, walktile=4, steptile=4, wctile=4, wcwall=4, oakfloor=4, gymfloor=4, soffit=4, ceiling=3, paint=2, concpaint=2, white=1, concfloor=1, conclight=1)
LV = dict(B2=0, B1=1, S=2, G=3, L2=4, L3=5, R=6)

def basis(n):
    """In-plane axes that match the texture coordinates."""
    if abs(n[2]) > .5: a = np.array([1., 0, 0]) - n * n[0]; b = np.array([0, 1., 0]) - n * n[1]; a /= np.linalg.norm(a); b = np.cross(n, a); return a, b
    a = np.array([-n[1], n[0], 0.]); a /= np.linalg.norm(a); a *= np.sign(a[0]) if abs(a[0]) > abs(a[1]) else np.sign(a[1]); return a, np.cross(n, a)

def resolve(F):
    """No two faces may share a plane, or sit a few millimetres apart: the one behind gives way. Overlaps show as thin outlines and flicker."""
    from shapely.strtree import STRtree
    out = []; by = defaultdict(list); cut = 0
    for i, f in enumerate(F):
        n = np.array(f['n'], float); n /= np.linalg.norm(n); f['i'] = i; f['nn'] = n; f['ab'] = basis(n); P = np.asarray(f['P'], float); f['d'] = float((P @ n).mean())
        f['pg'] = unary_union([Polygon(np.column_stack([P[t] @ f['ab'][0], P[t] @ f['ab'][1]])).buffer(0) for t in f['T']]); by[tuple(np.round(n, 2) + 0.)].append(f)
    for L in by.values():
        tree = STRtree([f['pg'] for f in L])
        for f in L:
            if f['mat'] in ('line', 'bayline') or f['grp'].startswith('strip'): out.append(f); continue
            pg = f['pg']; hit = False
            for j in tree.query(pg):
                g = L[j]; dd = g['d'] - f['d']
                if g is f or dd < -.003 or dd > .037 or g['mat'] in ('line', 'bayline', 'cap') or g['grp'].startswith('strip') or f['nn'] @ g['nn'] < .99995: continue
                if g['grp'].startswith('part') and not f['grp'].startswith('part'): continue
                if (f['grp'] == 'ctx') != (g['grp'] == 'ctx'): continue
                if f['grp'] == 'body' and g['grp'] == 'ceil':  # the ceiling can be lifted off, so the wall behind stays whole but steps back a little
                    if abs(dd) < .003 and pg.intersection(g['pg']).area > 1e-3: f['P'] = np.asarray(f['P'], float) - f["nn"] * .003
                    continue
                if g['lv'] != f['lv'] and (f['lv'][0] == 'B' or g['lv'][0] == 'B' or LV[g['lv']] > LV[f['lv']]): continue
                same = dd < .003
                if same and (RANK.get(g['mat'], 3), -g['i']) <= (RANK.get(f['mat'], 3), -f['i']): continue
                q = pg.difference(g['pg'].buffer(-.001 if same else -.012 if abs(f['nn'][2]) < .5 else -.05, join_style=2))
                if q.area < pg.area - 1e-5: pg = q; hit = True
            if not hit: out.append(f); continue
            cut += 1; a, b = f['ab']
            pg = pg.buffer(-.0004, join_style=2).buffer(.0004, join_style=2)
            for q in (pg.geoms if hasattr(pg, 'geoms') else [pg]):
                if q.geom_type != 'Polygon' or q.area < 4e-4: continue
                parts = []; split(q, parts)
                for q in parts:
                    q = q.simplify(1e-5); rings = [np.array(q.exterior.coords[:-1])] + [np.array(r.coords[:-1]) for r in q.interiors]; v = np.concatenate(rings); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32); t = earcut.triangulate_float64(v, ends).reshape(-1, 3)
                    if not len(t): continue
                    P = v[:, :1] * a + v[:, 1:] * b + f['nn'] * f['d']; c = np.array(q.representative_point().coords[0]); h = dict(f, P=P, T=t, st=P[:, :2].copy() if abs(f['nn'][2]) > .5 else np.column_stack([P[:, :2] @ a[:2] / np.linalg.norm(a[:2]), P[:, 2]]), c=tuple(a * c[0] + b * c[1] + f['nn'] * f['d']))
                    out.append(orient(h))
    for f in out: [f.pop(k, None) for k in ('pg', 'ab', 'i', 'd')]
    print('overlaps resolved on', cut, 'faces'); return [f for f in out if len(f['T'])]

def orient(f):
    P, T, n = f['P'], f['T'], np.array(f['n'], float); V = np.asarray(P)[:, [0, 2, 1]]; N = n[[0, 2, 1]]
    c = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]) @ N; T = T.copy(); T[c < 0] = T[c < 0][:, ::-1]; f['T'] = T[np.abs(c) > 1e-9]; return f

def edges(F, sol):
    """Marks which sides of a rectangular face are free outer corners, so the viewer can round them."""
    def inside(p):
        r = np.zeros(len(p), bool)
        for s, a, b, g in sol:
            m = (p[:, 2] > a) & (p[:, 2] < b) & ~r
            if m.any(): r[m] = contains_xy(s, p[m, 0], p[m, 1])
        return r
    for f in F:
        st = f['st']; lo, hi = st.min(0), st.max(0); f['bb'] = (lo, hi); f['free'] = (0, 0, 0, 0)
        if len(st) != 4 or min(hi - lo) < .02 or np.abs(np.minimum(np.abs(st - lo), np.abs(st - hi))).max() > 1e-4 or f['mat'] in ('line', 'bayline', 'grass', 'asphalt') or f['grp'] == 'ctx': continue
        P = np.asarray(f['P'], float); n = np.array(f['n'], float); C = np.linalg.lstsq(np.column_stack([st, np.ones(4)]), P, rcond=None)[0]; fr = []
        for ax, v, sg in ((0, lo[0], -1), (0, hi[0], 1), (1, lo[1], -1), (1, hi[1], 1)):
            u = np.linspace(lo[1 - ax], hi[1 - ax], 9)[1:-1]; q = np.zeros((7, 3)); q[:, ax] = v + sg * .012; q[:, 1 - ax] = u; q[:, 2] = 1; p = q @ C
            fr.append(int((~inside(p - n * .012) & ~inside(p + n * .012)).mean() > .7))
        f['free'] = tuple(fr)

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
    print('faces', len(F), '->', len(keep)); F = keep; edges(F, sol); F = resolve(F)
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
