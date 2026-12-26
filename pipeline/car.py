"""Parked SUV for the walkthrough, from the sample vehicle in Autoware's sample_vehicle_launch (Apache-2.0).
   Drops the badges, sorts faces into paint, glass, trim and lamps by their colour, adds alloy wheels and blank plates.
   python car.py <folder with lexus.dae and lexus.jpg> car.glb      (pip install bpy trimesh pycollada scipy pillow)"""
import bpy, bmesh, sys, math, numpy as np, trimesh, scipy.sparse as sp
from PIL import Image
D, OUT = sys.argv[1], sys.argv[2]; m = list(trimesh.load(D + '/lexus.dae').geometry.values())[0]
im = np.asarray(Image.open(D + '/lexus.jpg').convert('RGB')).astype(int); V, T = np.asarray(m.vertices), np.asarray(m.faces); H, W = im.shape[:2]; c = m.visual.uv[T].mean(1)
r, g, b = im[np.clip(((1 - c[:, 1]) * H).astype(int), 0, H - 1), np.clip((c[:, 0] * W).astype(int), 0, W - 1)].T; x, y, z = V[T].mean(1).T; az = np.abs(z)
PAINT, GLASS, TAIL, HEAD, TRIM, CHROME = range(6); FRONT = 8; mat = np.zeros(len(T), int); lum = (r + g + b) / 3
mat[lum < 150] = GLASS; mat[(r > g + 50) & (r > b + 50)] = TAIL; mat[(b > r + 20) & (g > r + 15)] = HEAD; door = (az > .7) & (np.abs(x) < 1.25) & (y < .985); mat[door] = PAINT; mat[(x > -1.6) & (mat == HEAD)] = PAINT
_, key = np.unique(np.round(V, 4), axis=0, return_inverse=True); K = key.ravel()[T]; n = K.max() + 1; _, lab = sp.csgraph.connected_components(sp.coo_matrix((np.ones(len(K) * 2), (np.r_[K[:, 0], K[:, 1]], np.r_[K[:, 1], K[:, 2]])), (n, n)), False); L = lab[K[:, 0]]
WX = (-1.445, 1.345)
keep = np.ones(len(T), bool)
for i in np.unique(L):
    q = L == i; p = V[T[q]].reshape(-1, 3); a, e = p.min(0), p.max(0); s = e - a; mid = (a + e) / 2
    if a[2] * e[2] > 0 and abs(mid[2]) > .55 and e[1] < .80 and max(s[0], s[1]) < .80 and min(abs(mid[0] - w) for w in WX) < .12 and abs(mid[1] - .37) < .1 and s[1] > .1: keep[q] = False; continue      # old wheels
    if s.max() < .45 and abs(mid[2]) < .05 and (mid[0] < -2.3 or mid[0] > 2.05) and mid[1] > .55: keep[q] = False; continue      # badges
    if e[1] < .42 or (s[0] > 3.5 and e[1] < .8): mat[q] = TRIM                                                        # bumper bottoms, sills and arches
    elif a[0] < -2.3 and (e[0] < -2.27 or (e[0] < -2.09 and s[2] > .9)) and max(-a[2], e[2]) < .66 and q.sum() < 1100: mat[q] = FRONT      # grille
    elif mid[0] > 2.05 and s[0] < .1 and .38 < mid[1] < .56 and abs(mid[2]) > .7: mat[q] = TAIL
    elif a[1] > 1.4 and s[0] > 1.2 and s[2] < .2: mat[q] = TRIM                                                       # roof rails
print('kept', keep.sum(), np.bincount(mat[keep], minlength=9))
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
COL = {PAINT: ('paint', (.7, .7, .7), .22, 0), GLASS: ('glass', (.012, .014, .016), .04, 0), TAIL: ('tail', (.42, .012, .012), .12, 0), HEAD: ('head', (.62, .66, .70), .08, .3), TRIM: ('trim', (.018, .018, .02), .5, 0), CHROME: ('rim', (.55, .56, .58), .28, .9), 6: ('tyre', (.014, .014, .015), .85, 0), 8: ('trim', (.018, .018, .02), .5, 0), 7: ('plate', (.82, .82, .80), .5, 0)}
M = {}
for k, (nm, cc, ro, me) in COL.items(): q = bpy.data.materials.new(nm); q.use_nodes = True; B = q.node_tree.nodes['Principled BSDF']; B.inputs['Base Color'].default_value = (*cc, 1); B.inputs['Roughness'].default_value = ro; B.inputs['Metallic'].default_value = me; M[k] = q
M[8] = M[4]
def obj(P, F, k, ratio=1, ang=38, weld=.0006):
    me = bpy.data.meshes.new('m'); me.from_pydata([(p[0], -p[2], p[1]) for p in P], [], [tuple(int(v) for v in f) for f in F]); bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld); bm.to_mesh(me); bm.free(); o = bpy.data.objects.new(COL[k][0], me); sc.collection.objects.link(o); me.materials.append(M[k]); bpy.context.view_layer.objects.active = o; [q.select_set(False) for q in sc.objects]; o.select_set(True)
    if ratio < 1: d = o.modifiers.new('d', 'DECIMATE'); d.ratio = ratio; d.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier='d')
    if ang: bpy.ops.object.shade_smooth_by_angle(angle=math.radians(ang))
    return o
TARGET = {PAINT: 15000, GLASS: 900, TAIL: 700, HEAD: 420, TRIM: 5000, FRONT: 9999}
for k, t in TARGET.items():
    F = T[keep & (mat == k)]; u, iv = np.unique(F, return_inverse=True); obj(V[u], iv.reshape(-1, 3), k, min(1, t / max(len(F), 1)))
# ---- wheels: tyre, rim lip, ten twin spokes, hub
R, RR, TW = .362, .245, .235
def lathe(pr, k, seg=40, cx=0, cz=0, sgn=1):
    P = [(cx + r_ * math.cos(6.28318 * i / seg), R + r_ * math.sin(6.28318 * i / seg), cz + sgn * d) for r_, d in pr for i in range(seg)]; F = [(j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i) for j in range(len(pr) - 1) for i in range(seg)]; return P, F
for wx in WX:
    for sg in (-1, 1):
        zc = sg * .80; out = lambda d: d
        t = [(RR + .004, .098), (RR + .03, .112), (R - .03, .114), (R - .012, .104), (R - .002, .085), (R, .03), (R, -.03), (R - .002, -.085), (R - .03, -.112), (RR, -.1)]
        obj(*lathe(t, 6, 44, wx, zc, sg), 6, ang=50); obj(*lathe([(RR + .006, .100), (RR + .002, .108), (RR - .008, .106), (RR - .016, .085), (RR - .022, .0), (RR - .03, -.06)], 5, 44, wx, zc, sg), 5, ang=40); obj(*lathe([(RR - .028, -.02), (.02, -.02), (.001, -.02)], 4, 28, wx, zc, sg), 4); obj(*lathe([(.15, -.012), (.148, .004), (.05, .004)], 5, 28, wx, zc, sg), 5)
        P, F = [], []
        for i in range(10):
            a = 6.28318 * (i // 2 + (.5 + (i % 2 - .5) * .42)) / 5; ca, sa = math.cos(a), math.sin(a); b0 = len(P)
            for r_, w, d1, d0 in ((.03, .022, .078, .02), (.10, .016, .074, .035), (.18, .013, .088, .05), (RR - .010, .019, .098, .05)):
                for s_, d in ((-1, d0), (-.55, d1), (.55, d1), (1, d0)): P.append((wx + r_ * ca - s_ * w * sa, R + r_ * sa + s_ * w * ca, zc + sg * d))
            F += [(b0 + 4 * j + q, b0 + 4 * j + 4 + q, b0 + 4 * j + 5 + q, b0 + 4 * j + 1 + q) for j in range(3) for q in range(3)]
        obj(P, F, 5, ang=30); obj(*lathe([(.052, .06), (.048, .084), (.03, .092), (.001, .093)], 5, 24, wx, zc, sg), 5, ang=40)
def plate(px_, py_, s):
    w, h = .19, .07; obj([(px_, py_ - h, -w), (px_, py_ - h, w), (px_ + .012 * s, py_ + h, w), (px_ + .012 * s, py_ + h, -w)], [(0, 1, 2, 3)], 7, ang=0)
xr = V[T][(mat[:] == PAINT) & (az < .15) & (y > .70) & (y < .86) & (x > 2)][..., 0].max(); plate(xr + .006, .78, -1); plate(-2.485, .43, 1)
bpy.ops.object.select_all(action='SELECT'); bpy.context.view_layer.objects.active = sc.objects[0]; bpy.ops.object.join(); o = bpy.context.object; bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update(); bm.to_mesh(o.data); bm.free(); print('triangles', sum(len(p.vertices) - 2 for p in o.data.polygons), 'size', o.dimensions[:])
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_yup=True)
