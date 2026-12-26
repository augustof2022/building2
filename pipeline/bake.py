"""Bakes light into the scene with Blender Cycles (pip install bpy).

  python bake.py scene.pkl outdir bake  LEVEL PASS SAMPLES     lightmap for one level
  python bake.py scene.pkl outdir vbake PASS SAMPLES           light for the small vertex-lit parts
  python bake.py scene.pkl outdir view  NAME PASS SAMPLES      check render
PASS is sky, room, hall, court or base (the lights on each switch, base is both basements) or sun0 to sun3 (light bounced from the sun, four directions; the direct sun is drawn live in the page); add "-open" to bake with every removable partition taken out.
"""
import bpy, sys, pickle, numpy as np, math, random, mathutils, os
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mats import M, ATLAS
from mats import SUNS
D = pickle.load(open(sys.argv[1], 'rb')); OUT = sys.argv[2]; MODE = sys.argv[3]; os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.device = 'CPU'
cy.max_bounces = 6; cy.diffuse_bounces = 4; cy.glossy_bounces = 1; cy.transparent_max_bounces = 4; cy.caustics_reflective = cy.caustics_refractive = False; cy.use_light_tree = True; cy.sample_clamp_indirect = 8
mats = {}
def mat(n):
    if n in mats: return mats[n]
    m = bpy.data.materials.new(n); m.use_nodes = True; t = m.node_tree; t.nodes.clear()
    o = t.nodes.new('ShaderNodeOutputMaterial'); b = t.nodes.new('ShaderNodeBsdfDiffuse'); b.inputs[0].default_value = (*M[n.split(':')[0]][0], 1); t.links.new(b.outputs[0], o.inputs[0]); mats[n] = m; return m
role = lambda g, own: 'strip' if g.startswith('strip') else 'part' if g.startswith('part') else 'unit' if own else 'rest'
objs = {}
def add(name, V, T, mi, names, uv=None, smooth=None):
    me = bpy.data.meshes.new(name); V = np.asarray(V, float); V = np.column_stack([V[:, 0], -V[:, 1], V[:, 2]]); T = np.asarray(T, int)
    me.from_pydata(V.tolist(), [], T.tolist())
    for n in names: me.materials.append(mat(n))
    me.polygons.foreach_set('material_index', np.asarray(mi, np.int32))
    if smooth is not None: me.polygons.foreach_set('use_smooth', np.asarray(smooth, bool))
    if uv is not None:
        l = me.uv_layers.new(name='lm'); idx = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', idx); l.data.foreach_set('uv', np.asarray(uv)[idx].astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); objs[name] = o; return o
# ---- lightmapped faces. plan to blender mirrors y, so winding is flipped to keep normals outward
G = defaultdict(list)
for f in D['faces']: G[(f['lv'], role(f['grp'], f['own']))].append(f)
for (lv, r), L in G.items():
    V, T, U, mi, names = [], [], [], [], []; b = 0
    for f in L:
        if f['mat'] not in names: names.append(f['mat'])
        V.append(f['P']); U.append(f['lm'] * [1, -1] + [0, 1]); T.append(f['T'] + b); mi += [names.index(f['mat'])] * len(f['T']); b += len(f['P'])
    add(f'lm.{lv}.{r}', np.concatenate(V), np.concatenate(T), mi, names, np.concatenate(U))
# plan→viewer is (x, z, y); plan→blender is (x, -y, z): both are rotations of each other, so the viewer winding is right here too
# ---- vertex-lit parts
G = defaultdict(list)
for i, v in enumerate(D['vx']): v['i'] = i; G[role(v['grp'], v['own'])].append(v)
VX = {}
for r, L in G.items():
    V, T, mi, names, sm = [], [], [], [], []; b = 0
    for v in L:
        if v['mat'] not in names: names.append(v['mat'])
        v['off'] = b; V.append(v['v']); k = names.index(v['mat'])
        for q in v['f']:
            for j in range(1, len(q) - 1): T.append((b + q[0], b + q[j + 1], b + q[j])); mi.append(k); sm.append(v['smooth'])
        b += len(v['v'])
    # winding: make closed shapes face outwards
    o = add(f'vx.{r}', np.concatenate(V), T, mi, names, None, sm); VX[r] = (o, L, b)
    import bmesh
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
# ---- stand-ins that throw shadows: cars, motorcycles, trees, planting
random.seed(4); PV, PT = [], []
def quad(c, a, b):
    k = len(PV); c, a, b = map(np.array, (c, a, b)); PV.extend([c - a - b, c + a - b, c + a + b, c - a + b]); PT.extend([(k, k + 1, k + 2), (k, k + 2, k + 3)])
def pbox(cx, cy_, z, ang, l, w, h, z0=0.0):
    c, s = math.cos(ang), math.sin(ang); a = np.array([c * l / 2, s * l / 2, 0]); b = np.array([-s * w / 2, c * w / 2, 0]); u = np.array([0, 0, h / 2]); o = np.array([cx, cy_, z + z0 + h / 2])
    for x, y, q in ((a, b, u), (a, b, -u)): quad(o + q, x, y)
    for x, q in ((a, b), (a, -b), (b, a), (b, -a)): quad(o + q, x, u)
CARS = [6, 5, 2, 0]                                       # bays 2, 3, 6 and 8, as on the plan (index counts from the rear)
def car(x, y, z, ang): pbox(x, y, z, ang, 4.2, 1.8, .5, .16); pbox(x, y, z, ang, 2.6, 1.5, .5, .6); [pbox(x + math.cos(ang) * dx - math.sin(ang) * dy, y + math.sin(ang) * dx + math.cos(ang) * dy, z, ang, .6, .24, .6) for dx in (-1.35, 1.4) for dy in (-.8, .8)]
for k in CARS: x, y, a = D['bays'][k]; car(x, y, .9, a)
for x, y, z, a, _ in D['bcars']: car(x, y, z, a)
for x, y, z, a, _ in D['bikes']: pbox(x, y, z, a, 1.3, .3, .5, .35); pbox(x + .62 * math.cos(a), y + .62 * math.sin(a), z, a, .55, .1, .55); pbox(x - .62 * math.cos(a), y - .62 * math.sin(a), z, a, .55, .1, .55)
for x, y, z, k_ in [(*t[:3], t[3] if len(t) > 3 else 1) for t in D['trees'] + D['ctrees']]:
    pbox(x, y, z, 0, .22, .22, 2.6 * k_)
    for _ in range(900 if k_ == 1 else 260):
        d = np.random.default_rng(_).normal(size=3); d /= np.linalg.norm(d); r = random.random() ** .4; p = np.array([x, y, z + 4.0 * k_]) + d * r * np.array([1.7, 1.7, 1.5]) * k_
        a = np.array([random.gauss(0, 1) for _ in range(3)]); a /= np.linalg.norm(a); b = np.cross(a, d); b /= np.linalg.norm(b) + 1e-6; quad(p, a * (.11 if k_ == 1 else .22), b * (.08 if k_ == 1 else .16))
for x, y, z in D['plants']:
    for _ in range(60):
        t = random.random() * 6.28; r = random.random() * .3; quad((x + r * math.cos(t), y + r * math.sin(t) * 1.4, z + .1 + random.random() * .5), (.07 * math.cos(t), .07 * math.sin(t), .03), (-.06 * math.sin(t), .06 * math.cos(t), .02))
mats['proxy'] = None; M['proxy'] = ((.12, .13, .1), 1); del mats['proxy']; add('proxy', PV, PT, [0] * len(PT), ['proxy'])

# ---- light
def world(col_top, col_hor, strength):
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; t = w.node_tree; bg = t.nodes['Background']
    tc = t.nodes.new('ShaderNodeTexCoord'); sx = t.nodes.new('ShaderNodeSeparateXYZ'); r = t.nodes.new('ShaderNodeValToRGB')
    t.links.new(tc.outputs['Generated'], sx.inputs[0]); t.links.new(sx.outputs[2], r.inputs[0]); t.links.new(r.outputs[0], bg.inputs[0]); r.color_ramp.elements[0].color = (*col_hor, 1); r.color_ramp.elements[1].color = (*col_top, 1); r.color_ramp.elements[1].position = .6; bg.inputs[1].default_value = strength
def setup(p):
    k = p.replace('-open', '')
    if k[:3] == 'sun':
        world((0, 0, 0), (0, 0, 0), 0); az, al = (math.radians(v) for v in SUNS[int(k[3])]); d = (math.sin(az) * math.cos(al), math.cos(az) * math.cos(al), math.sin(al))
        l = bpy.data.lights.new('sun', 'SUN'); l.energy = math.pi; l.angle = .02; o = bpy.data.objects.new('sun', l); sc.collection.objects.link(o); o.rotation_euler = mathutils.Vector((-d[0], d[1], -d[2])).to_track_quat('-Z', 'Y').to_euler()
    elif k == 'sky': world((.52,) * 3, (.90,) * 3, 1.0)
    else:
        world((0, 0, 0), (0, 0, 0), 0)
        W = N = C = (1, 1, 1)      # white here, the page gives it its colour
        for l in D['lampdefs']:
            if l['zone'] != k: continue
            kd = l['kind']; inside = l['power'] >= 40 and l['lv'] in ('G', 'L2', 'L3') and l['power'] != 60 and kd == 'spot'
            if kd == 'strip':
                a = bpy.data.lights.new('t', 'AREA'); a.shape = 'RECTANGLE'; a.size = .012; a.size_y = l['size']; a.energy = l['power']; o = bpy.data.objects.new('t', a); o.rotation_euler = (0, math.radians(-35), 0); o.location = (l['x'], -l['y'], l['z']); sc.collection.objects.link(o); continue
            if kd == 'tube':
                a = bpy.data.lights.new('t', 'AREA'); a.shape = 'RECTANGLE'; a.size = l['size']; a.size_y = .06; a.energy = l['power'] * .75; a.color = C; o = bpy.data.objects.new('t', a); o.rotation_euler = (0, 0, 0 if l['axis'] == 'x' else math.pi / 2); o.location = (l['x'], -l['y'], l['z']); sc.collection.objects.link(o); continue
            for down in ((True, False) if kd == 'updown' else (kd != 'up',)):
                a = bpy.data.lights.new('s', 'SPOT'); a.energy = l['power'] * (1.0 if inside else 1.15) * (2.2 if kd != 'spot' else 1); a.color = N if inside else W; a.spot_size = math.radians(135 if inside else 100 if kd == 'spot' else 95); a.spot_blend = .9 if inside else .8; a.shadow_soft_size = max(l['size'], .05)
                o = bpy.data.objects.new('s', a); o.location = (l['x'], -l['y'], l['z']); o.rotation_euler = (0, 0, 0) if down else (math.pi, 0, 0); sc.collection.objects.link(o)
def show(op):
    for n, o in objs.items():
        r = n.split('.')[-1]; o.hide_render = (r == 'part') if op else (r == 'strip')
def select(L):
    for o in objs.values(): o.select_set(False)
    for o in L: o.select_set(True)
    bpy.context.view_layer.objects.active = L[0]

if MODE == 'bake':
    lv, p, sp = sys.argv[4], sys.argv[5], int(sys.argv[6]); setup(p); op = p.endswith('-open'); show(op); S = int(ATLAS[lv] * float(os.environ.get('BAKE_SCALE', 1)))
    img = bpy.data.images.new('lm', S, S, float_buffer=True, alpha=True); img.colorspace_settings.name = 'Non-Color'; img.pixels.foreach_set(np.full(S * S * 4, -1, np.float32))
    L = [objs[f'lm.{lv}.{r}'] for r in (('unit', 'strip') if op else ('rest', 'unit', 'part')) if f'lm.{lv}.{r}' in objs]
    for m in {m for o in L for m in o.data.materials}:
        n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = img; m.node_tree.nodes.active = n
    select(L); cy.samples = sp; cy.use_adaptive_sampling = False
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'INDIRECT'} if p[:3] == 'sun' else {'DIRECT', 'INDIRECT'}, margin=0, use_clear=False, target='IMAGE_TEXTURES')
    a = np.empty(S * S * 4, np.float32); img.pixels.foreach_get(a); np.save(f'{OUT}/{lv}.{p}.npy', a.reshape(S, S, 4)[::-1]); print('baked', lv, p, float((a[3::4] > 0).mean()))
elif MODE == 'vbake':
    p, sp = sys.argv[4], int(sys.argv[5]); setup(p); show(False); L = [VX[r][0] for r in VX]
    for o in L: a = o.data.color_attributes.new('c', 'FLOAT_COLOR', 'CORNER'); o.data.color_attributes.active_color = a
    select(L); cy.samples = sp; bpy.ops.object.bake(type='DIFFUSE', pass_filter={'INDIRECT'} if p[:3] == 'sun' else {'DIRECT', 'INDIRECT'}, target='VERTEX_COLORS'); res = {}
    for r, (o, LL, n) in VX.items():
        me = o.data; c = np.empty(len(me.loops) * 4, np.float32); me.color_attributes['c'].data.foreach_get('color', c); c = c.reshape(-1, 4)[:, :3]; idx = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', idx)
        s = np.zeros((n, 3)); w = np.zeros(n); np.add.at(s, idx, c); np.add.at(w, idx, 1); s /= np.maximum(w, 1)[:, None]
        for v in LL: res[v['i']] = s[v['off']:v['off'] + len(v['v'])].astype(np.float32)
    pickle.dump(res, open(f'{OUT}/vx.{p}.pkl', 'wb')); print('vbaked', p)
else:
    nm, p, sp = sys.argv[4], sys.argv[5], int(sys.argv[6]); setup(p); show(False)
    V = dict(front=((22, 52, 4), (8, 24, 5), 26), court=((16, 34, 2.6), (6, 16, 4.6), 20), top=((9, 20, 70), (9.0, 20.01, 0), 50), unit=((7.2, 32.9, 3.1), (1, 29, 2.3), 18), b1=((18, 26, -.9), (9, 10, -1.6), 18), walk=((8.8, 33, 3.1), (9, 12, 2.9), 20), rear=((13, 9.8, 6.8), (10.5, 3, 6.2), 18))
    if os.environ.get('VIEW'): V[nm] = eval(os.environ['VIEW'])
    c, t, f = V[nm]; cam = bpy.data.cameras.new('c'); cam.lens = f; cam.clip_end = 500; o = bpy.data.objects.new('c', cam); sc.collection.objects.link(o); sc.camera = o; o.location = (c[0], -c[1], c[2]); o.rotation_euler = (mathutils.Vector((t[0], -t[1], t[2])) - o.location).to_track_quat('-Z', 'Y').to_euler()
    if nm == 'top':
        for n, q in objs.items():
            pass
    sc.render.resolution_x = 900; sc.render.resolution_y = 620; cy.samples = sp; cy.use_denoising = True; sc.view_settings.view_transform = 'AgX'; sc.view_settings.exposure = 0 if p == 'sky' else 0.3; sc.render.filepath = f'{OUT}/view_{nm}_{p}.png'; bpy.ops.render.render(write_still=True)
