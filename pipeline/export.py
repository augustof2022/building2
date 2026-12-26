"""Combines the light passes and writes what the viewer loads.
   python export.py scene.pkl bakedir outdir [levels]"""
import sys, os, json, pickle, struct, ctypes, numpy as np
from collections import defaultdict
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter
from mats import M, ATLAS, SUNS
D = pickle.load(open(sys.argv[1], 'rb')); B = sys.argv[2]; OUT = sys.argv[3]; os.makedirs(OUT, exist_ok=True)
for i, v in enumerate(D['vx']): v['i'] = i
# The page mixes these itself, so sun, sky and lamps can be turned up and down. Stored as sqrt(value / range).
LAMPS = ('room', 'hall', 'court', 'base'); RANGE = dict(sky=1., lamps=3., sun=.6); SUN = [f'sun{i}' for i in range(4)]; LUM = np.array([.2126, .7152, .0722], np.float32)
enc8 = lambda a, r: (np.sqrt(np.clip(a / r, 0, 1)) * 255 + .5).astype(np.uint8)
try:
    import oidn
    from oidn import capi
    dev = oidn.NewDevice(); oidn.CommitDevice(dev)
except Exception as e: print('no denoiser:', e); dev = None
def denoise(a):
    if dev is None: return a
    a = np.ascontiguousarray(a, np.float32); r = np.zeros_like(a); f = oidn.NewFilter(dev, 'RTLightmap')
    oidn.SetSharedFilterImage(f, 'color', a, oidn.FORMAT_FLOAT3, a.shape[1], a.shape[0]); oidn.SetSharedFilterImage(f, 'output', r, oidn.FORMAT_FLOAT3, a.shape[1], a.shape[0])
    oidn.CommitFilter(f); oidn.ExecuteFilter(f); oidn.ReleaseFilter(f); return r
def load(lv, p):
    """Cleans one baked pass: drops texels hidden in other solids, fills them from the same surface, then denoises surface by surface."""
    fn = f'{B}/{lv}.{p}.npy'
    if not os.path.exists(fn): return None
    a = np.load(fn); S = a.shape[0]; F = ATLAS[lv]; K = np.unpackbits(D['mask'][lv + ('-open' if p.endswith('-open') else '')])[:F * F].reshape(F, F).astype(bool); q = F // S; K = K[q // 2::q, q // 2::q] & (a[..., 3] > 0); out = np.zeros((S, S, 3), np.float32); big = np.zeros((S, S), bool)
    mid = np.median(a[..., :3][K], 0) if K.any() else 0
    for x, y, w, h in D['charts'][lv]:
        x, y, w, h = x // q, y // q, max(w // q, 1), max(h // q, 1); m = K[y:y + h, x:x + w]; c = a[y:y + h, x:x + w, :3]
        if not m.any(): out[y:y + h, x:x + w] = mid; continue
        g = 24; M = np.pad(m, g); c = np.pad(c * m[..., None], ((g, g), (g, g), (0, 0)))
        if min(m.any(0).sum(), m.any(1).sum()) >= 27:
            # mirror the surface across its edges first, otherwise edge noise is stretched into streaks
            I = np.indices(M.shape); f = c.copy(); have = M.copy(); near = distance_transform_edt(~M, return_distances=False, return_indices=True)
            for t in (1., .6, .3, 0.):
                j = np.rint(near + (near - I) * t).astype(int); j[0] = np.clip(j[0], 0, M.shape[0] - 1); j[1] = np.clip(j[1], 0, M.shape[1] - 1); new = ~have & M[j[0], j[1]]; f[new] = c[j[0][new], j[1][new]]; have |= new
            c = np.maximum(denoise(f), 0)
        else:
            r = (9, 2.5) if h > w else (2.5, 9); c = np.stack([gaussian_filter(c[..., k], r) for k in range(3)], -1) / np.maximum(gaussian_filter(M.astype(np.float32), r), 1e-4)[..., None]
        near = distance_transform_edt(~M, return_distances=False, return_indices=True); out[y:y + h, x:x + w] = c[near[0], near[1]][g:-g, g:-g]
    return out, K
stats = {}
def half(a, n):
    while a.shape[0] > n: a = (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
    return a
made = {}; PASSES = lambda lv: ['sky'] + (['base'] if lv[0] == 'B' else ['room', 'hall', 'court']); RK = lambda p: 'sun' if p[:3] == 'sun' else 'sky' if p == 'sky' else 'lamps'
def level(job):
    lv, op = job; st = {}; H = ATLAS[lv] // 2; big = {}; fin = {}; ok = made.setdefault(lv + op, []); save = lambda im, k, q: Image.fromarray(im).save(f'{OUT}/lm_{lv}{op}_{k}.webp', quality=q, method=5)
    for p in PASSES(lv) + SUN:
        r = load(lv, p + op)
        if r is None: continue
        a, m = r; g = a @ LUM; k = RK(p); st[f'{lv}{op}.{p}'] = [round(float(np.percentile(g[m], q)), 3) for q in (5, 50, 95, 99.5)]
        if k == 'sun': i = int(p[3]); T = big.setdefault('sun', np.zeros((2 * H, 2 * H), np.uint8)); T[(i // 2) * H:(i // 2 + 1) * H, (i % 2) * H:(i % 2 + 1) * H] = enc8(half(g, H), RANGE[k])
        elif np.percentile(g[m], 99.8) > .004: q = 'room' if p == 'base' else p; ok.append(q); save(enc8(g, RANGE[k]), q, 95)
        else: continue
        fin[p] = half(a, H)
    if 'sun' in big: save(big['sun'], 'sun', 93)
    if fin:         # colour that light picks up from the walls and floors around, as a tint
        a = sum(v * (.6 if RK(k) == 'lamps' else 1) for k, v in fin.items()) + .002; t = a / np.maximum(a @ LUM, 1e-5)[..., None]; save((np.clip(t / 2, 0, 1) * 255 + .5).astype(np.uint8), 'tint', 90)
    return st
from multiprocessing.pool import ThreadPool
for r in ThreadPool(4).imap_unordered(level, [(l, o) for l in (sys.argv[4].split(',') if len(sys.argv) > 4 else ATLAS) for o in ('', '-open') if any(os.path.exists(f'{B}/{l}.{p}{o}.npy') for p in ['sky', 'room', 'base'])]): stats.update(r)
print(json.dumps(stats))
# ---- vertex light
VL = {}
for p in ['sky', 'room', 'hall', 'court', 'base'] + SUN:
    fn = f'{B}/vx.{p}.pkl'
    if os.path.exists(fn): VL[p] = pickle.load(open(fn, 'rb'))
def vlight(i, n):
    a = [enc8(VL[p][i] @ LUM, RANGE[RK(p)]) if p in VL else np.zeros(n, np.uint8) for p in (['sky', 'base', '-', '-'] if D['vx'][i]['lv'][0] == 'B' else ['sky', 'room', 'hall', 'court']) + SUN]
    if D['vx'][i]['lv'][0] == 'B': a[1] = np.maximum(a[1], 58)      # pipes and light fittings sit in their own shadow
    return np.column_stack(a)
# ---- glb writer
class GLB:
    def __init__(s): s.buf = bytearray(); s.j = dict(asset=dict(version='2.0', generator='building2 pipeline'), scene=0, scenes=[dict(nodes=[])], nodes=[], meshes=[], accessors=[], bufferViews=[], materials=[], buffers=[]); s.m = {}
    def acc(s, a, typ, target, norm=False, mm=False):
        while len(s.buf) % 4: s.buf.append(0)
        ct = {'f': 5126, 'I': 5125, 'B': 5121, 'b': 5120}[a.dtype.char if a.dtype.char != 'L' else 'I']; s.j['bufferViews'].append(dict(buffer=0, byteOffset=len(s.buf), byteLength=a.nbytes, target=target, **({'byteStride': a.itemsize * a.shape[1]} if target == 34962 else {}))); s.buf += a.tobytes()
        d = dict(bufferView=len(s.j['bufferViews']) - 1, componentType=ct, count=len(a), type=typ)
        if norm: d['normalized'] = True
        if mm: d['min'] = a.min(0).tolist(); d['max'] = a.max(0).tolist()
        s.j['accessors'].append(d); return len(s.j['accessors']) - 1
    def mesh(s, name, mat, idx, attrs):
        if mat not in s.m: s.m[mat] = len(s.j['materials']); s.j['materials'].append(dict(name=mat))
        A = {}
        for k, a in attrs.items():
            if a.dtype == np.uint8: A[k] = s.acc(a, 'VEC4', 34962, True)
            elif a.dtype == np.int8: A[k] = s.acc(a, 'VEC4' if a.shape[1] == 4 else 'VEC3', 34962, True)
            else: A[k] = s.acc(a.astype(np.float32), f'VEC{a.shape[1]}', 34962, mm=k == 'POSITION')
        s.j['meshes'].append(dict(name=name, primitives=[dict(attributes=A, indices=s.acc(idx.astype(np.uint32).reshape(-1, 1), 'SCALAR', 34963), material=s.m[mat])])); s.j['nodes'].append(dict(name=name, mesh=len(s.j['meshes']) - 1)); s.j['scenes'][0]['nodes'].append(len(s.j['nodes']) - 1)
    def save(s, fn):
        while len(s.buf) % 4: s.buf.append(0)
        s.j['buffers'] = [dict(byteLength=len(s.buf))]; j = json.dumps(s.j, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4)
        open(fn, 'wb').write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(s.buf)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(s.buf), 0x004E4942) + bytes(s.buf))
view = lambda P: np.asarray(P, float)[:, [0, 2, 1]]
# faces with no open air in front of them, with or without the partitions, never show except as black hairlines at corners
bits = {k: np.unpackbits(v)[:ATLAS[k.split('-')[0]] ** 2].reshape(ATLAS[k.split('-')[0]], -1) for k, v in D['mask'].items()}
seen = lambda f: any(bits[f['lv'] + o][f['px'][1]:f['px'][1] + f['px'][3], f['px'][0]:f['px'][0] + f['px'][2]].any() for o in ('', '-open'))
n0 = len(D['faces']); D['faces'] = [f for f in D['faces'] if seen(f)]; print('buried faces dropped', n0 - len(D['faces']))
# wall ends that only show once a partition is gone travel with that partition's floor strip
def exposed_by(f):
    if f['grp'] != 'body' or f['lv'] + '-open' not in bits: return None
    x, y, w, h = f['px']
    if bits[f['lv']][y:y + h, x:x + w].sum() > .5 * bits[f['lv'] + '-open'][y:y + h, x:x + w].sum(): return None
    c = f['c']
    for p in D['parts']:
        k = 0 if p['axis'] == 'h' else 1
        if p['lv'] == f['lv'] and abs(c[1 - k] - p['at']) < p['t'] and min(min(abs(c[k] - a), abs(c[k] - b)) for a, b in p['segs']) < .3: return 'strip:' + p['id']
n0 = 0
for f in D['faces']:
    g = exposed_by(f)
    if g: f['grp'] = g; f['own'] = ''; n0 += 1
print('moved to strips', n0)
# toilet walls are tiled inside; the plain wall face behind the tiles is dropped so the two do not fight
tiles = [f for f in D['faces'] if f['mat'] == 'wcwall' and abs(f['n'][2]) < .5]
def tiled(f):
    if f['mat'] != 'paint' or abs(f['n'][2]) > .5: return False
    P = np.asarray(f['P']); k = int(np.argmax(np.abs(f['n']))); o = 1 - k
    for t in tiles:
        Q = np.asarray(t['P'])
        if t['lv'] == f['lv'] and np.dot(t['n'], f['n']) > .9 and abs(Q[0, k] - P[0, k]) < .03 and min(P[:, o].max(), Q[:, o].max()) - max(P[:, o].min(), Q[:, o].min()) > .8 * np.ptp(P[:, o]): return True
    return False
n0 = len(D['faces']); D['faces'] = [f for f in D['faces'] if not tiled(f)]; print('tiled over', n0 - len(D['faces']))
# the plain slabs under the floors stop 2 cm short of every edge, so their rims do not flicker through the wall faces
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
rim = lambda f: f['dens'] == .3 and f['mat'] in ('concfloor', 'conclight'); by = defaultdict(list)
for f in D['faces']:
    if rim(f): by[(f['lv'], round(f['P'][0, 2], 3))].append(f)
for L in by.values():
    U = unary_union([Polygon(f['P'][t][:, :2]).buffer(1e-5) for f in L for t in f['T']])
    for f in L:
        f['P'] = np.array(f['P'], float)
        for v in f['P']:
            if U.boundary.distance(Point(v[:2])) < 1e-3:
                q = [v[:2] + np.array([i, j]) * .02 for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]; q = [p for p in q if U.contains(Point(p))]
                if q: v[:2] = max(q, key=lambda p: U.boundary.distance(Point(p)))
AX = {p['id']: 0 if p['axis'] == 'h' else 1 for p in D['parts']}
def tuck(f):
    """Runs partition ends 8 mm into the walls they meet, so no hairline gap shows at the corner."""
    if f['lv'] == 'S' and f['mat'] == 'concrete' and abs(f['n'][0]) > .05 and abs(f['n'][1]) > .05:      # bent ramp walls: close the wedge at each bend
        P = np.array(f['P'], float); a = np.array([-f['n'][1], f['n'][0]]); u = P[:, :2] @ a; P[:, :2] += np.where(u > u.mean(), .05, -.05)[:, None] * a; return P
    if not f['grp'].startswith('part:') or abs(f['n'][2]) > .5: return f['P']
    P = np.array(f['P'], float); k = AX[f['grp'][5:]]
    if abs(f['n'][k]) < .5: lo, hi = P[:, k].min(), P[:, k].max(); P[:, k] += np.where(P[:, k] < lo + 1e-6, -.008, np.where(P[:, k] > hi - 1e-6, .008, 0))
    return P
for lv in ATLAS:
    g = GLB(); G = defaultdict(list)
    for f in D['faces']:
        if f['lv'] == lv: G[(f['grp'], f['mat'], f['own'])].append(f)
    for (grp, m, own), L in sorted(G.items()):
        V, N, U, W, I, Ed = [], [], [], [], [], []; b = 0
        for f in L:
            V.append(view(tuck(f))); N.append(np.tile(np.array(f['n'], float)[[0, 2, 1]], (len(f['P']), 1))); U.append(f['st'] * [1, -1] / M[m][1]); W.append(f['lm']); I.append(f['T'] + b); b += len(f['P']); lo, hi = f['bb']; fr = np.array(f['free'], bool); Ed.append(np.where(fr, np.column_stack([f['st'][:, 0] - lo[0], hi[0] - f['st'][:, 0], f['st'][:, 1] - lo[1], hi[1] - f['st'][:, 1]]), 9.))
        g.mesh(f'lm/{lv}/{grp}/{own}', m, np.concatenate(I).ravel(), dict(POSITION=np.concatenate(V), NORMAL=np.concatenate(N), TEXCOORD_0=np.concatenate(U), TEXCOORD_1=np.concatenate(W), _EDGE=np.concatenate(Ed)))
    G = defaultdict(list)
    for v in D['vx']:
        if v['lv'] == lv: G[(v['grp'], v['mat'])].append(v)
    for (grp, m), L in sorted(G.items()):
        V, N, I, C0 = [], [], [], []; b = 0
        for v in L:
            P = view(v['v']); T = np.array([(q[0], q[j], q[j + 1]) for q in v['f'] for j in range(1, len(q) - 1)]); fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); c = [vlight(v['i'], len(P))]
            if v['smooth']:
                n = np.zeros_like(P); [np.add.at(n, T[:, k], fn) for k in range(3)]
            else:
                # one normal per quad corner; corners are already split per side by the primitives
                n = np.zeros_like(P); u = np.unique(T); cnt = np.bincount(T.ravel(), minlength=len(P)); [np.add.at(n, T[:, k], fn) for k in range(3)]
                fu = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12); nn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
                if (np.einsum('ij,ij->i', nn[T[:, 0]], fu) < .98).any():         # shared corners: split fully
                    ix = T.ravel(); P = P[ix]; c = [q[ix] for q in c]; n = np.repeat(fn, 3, 0); T = np.arange(len(ix)).reshape(-1, 3)
            n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
            V.append(P); N.append(n); I.append(T + b); C0.append(c[0]); b += len(P)
        C = np.concatenate(C0)
        g.mesh(f'vx/{lv}/{grp}/', m, np.concatenate(I).ravel(), dict(POSITION=np.concatenate(V), NORMAL=np.concatenate(N), COLOR_0=C[:, :4].copy(), COLOR_1=C[:, 4:].copy()))
    G = defaultdict(list)
    for q in D['glass']:
        if q['lv'] == lv: G[q['grp']].append(q)
    for grp, L in G.items():
        V = np.concatenate([view(q['pts']) for q in L]); n = np.cross(V[1::4] - V[0::4], V[3::4] - V[0::4]); n /= np.linalg.norm(n, axis=1, keepdims=True); I = (np.arange(len(L))[:, None] * 4 + [0, 1, 2, 0, 2, 3]).ravel()
        g.mesh(f'gl/{lv}/{grp}/', 'glass', I, dict(POSITION=V, NORMAL=np.repeat(n, 4, 0)))
    g.save(f'{OUT}/raw_{lv}.glb')
J = {k: D[k] for k in ('units', 'parts', 'doors', 'obst', 'floors', 'labels', 'bays', 'trees', 'ctrees', 'plants', 'bikes', 'bcars', 'Z')}
J['lamps'] = [dict(lv=l['lv'], x=round(l['x'], 2), y=round(l['y'], 2), z=round(l['z'], 2), zone=l['zone']) for l in D['lampdefs'] if l['kind'] not in ('tube', 'strip') and l['lv'][0] != 'B']; J['zones'] = D.get('zones', []); J['range'] = RANGE; J['lm'] = made; J['suns'] = SUNS; J['mats'] = {k: v[0] for k, v in M.items()}
json.dump(J, open(f'{OUT}/plan.json', 'w'), separators=(',', ':'), default=lambda o: float(o))
