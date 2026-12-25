"""Small modelled props: motorcycle, counters, desk, shop shelving, gym equipment. python props.py outdir"""
import bpy, sys, math, random, mathutils
OUT = sys.argv[1]; V3 = mathutils.Vector
C = dict(black=((.02, .02, .022), .45, 0), rubber=((.018, .018, .018), .9, 0), steel=((.55, .56, .57), .3, .9), oak=((.40, .25, .13), .5, 0), white=((.8, .8, .79), .35, 0), stone=((.62, .61, .59), .25, 0), grey=((.22, .22, .23), .5, 0), seat=((.03, .03, .03), .6, 0), paint=((.45, .02, .02), .25, .2), red=((.5, .03, .02), .4, 0), screen=((.01, .012, .016), .08, 0), glow=((1, .85, .65), .5, 0), blue=((.05, .14, .35), .45, 0))
for k, c in enumerate([(.75, .55, .12), (.12, .35, .22), (.68, .12, .08), (.1, .2, .42), (.82, .78, .68), (.55, .3, .12), (.35, .5, .55)]): C[f'pack{k}'] = (c, .55, 0)
def start(): bpy.ops.wm.read_factory_settings(use_empty=True); global ms; ms = {}
def mt(n):
    if n not in ms:
        m = bpy.data.materials.new(n); b = m.node_tree.nodes['Principled BSDF'] if m.node_tree else None
        if b is None: m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
        c, r, me = C[n]; b.inputs['Base Color'].default_value = (*c, 1); b.inputs['Roughness'].default_value = r; b.inputs['Metallic'].default_value = me
        if n == 'glow': b.inputs['Emission Color'].default_value = (*c, 1); b.inputs['Emission Strength'].default_value = 3
        ms[n] = m
    return ms[n]
def fin(o, m, bev=0):
    o.data.materials.append(mt(m))
    if bev: b = o.modifiers.new('b', 'BEVEL'); b.width = bev; b.segments = 2; b.limit_method = 'ANGLE'; b.harden_normals = True
    for p in o.data.polygons: p.use_smooth = True
    if not bev: w = o.modifiers.new('e', 'EDGE_SPLIT'); w.split_angle = .7
    return o
def box(m, x, y, z, w, d, h, bev=.008, rot=(0, 0, 0)): bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + h / 2), rotation=rot); o = bpy.context.object; o.scale = (w, d, h); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); return fin(o, m, bev)
def rod(m, a, b, r, n=10, r2=None):
    a, b = V3(a), V3(b); bpy.ops.mesh.primitive_cone_add(vertices=n, radius1=r, radius2=r if r2 is None else r2, depth=(b - a).length, location=(a + b) / 2, rotation=(b - a).to_track_quat('Z', 'Y').to_euler()); return fin(bpy.context.object, m)
def torus(m, x, y, z, R, r, rot=(math.pi / 2, 0, 0), n=28): bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=n, minor_segments=8, location=(x, y, z), rotation=rot); return fin(bpy.context.object, m)
def ball(m, x, y, z, sx, sy, sz, rot=(0, 0, 0)): bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=10, radius=1, location=(x, y, z), rotation=rot); o = bpy.context.object; o.scale = (sx, sy, sz); return fin(o, m)
def save(n):
    bpy.ops.object.select_all(action='SELECT'); bpy.context.view_layer.objects.active = bpy.data.objects[0]; bpy.ops.object.convert(target='MESH'); bpy.ops.object.join(); o = bpy.context.object; bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])
    print(n, sum(len(p.vertices) - 2 for p in o.data.polygons), [round(d, 2) for d in o.dimensions]); bpy.ops.export_scene.gltf(filepath=f'{OUT}/{n}.glb', export_animations=False)
# motorcycle, forward +x
start()
for x in (-.63, .63):
    torus('rubber', x, 0, .29, .245, .048); torus('steel', x, 0, .29, .19, .018); rod('steel', (x, -.05, .29), (x, .05, .29), .05)
    for k in range(5): a = k * 1.2566; rod('steel', (x, 0, .29), (x + .19 * math.cos(a), 0, .29 + .19 * math.sin(a)), .013, 6)
for y in (-.075, .075): rod('steel', (.63, y, .29), (.45, y, .86), .02); rod('black', (-.63, y, .29), (-.05, y * .8, .36), .022); rod('steel', (-.6, y * 1.5, .32), (-.42, y * 1.5, .68), .02)
ball('paint', .5, 0, .62, .1, .1, .16, (0, .3, 0)); ball('paint', .13, 0, .74, .25, .13, .12, (0, -.12, 0)); ball('seat', -.33, 0, .77, .36, .12, .055); ball('paint', -.55, 0, .67, .26, .105, .09, (0, .22, 0)); ball('black', .02, 0, .42, .2, .14, .17); ball('grey', .12, 0, .5, .13, .16, .1)
ball('white', .56, 0, .84, .055, .085, .075); rod('black', (.42, -.33, .95), (.42, .33, .95), .014); [rod('rubber', (.41, s * .24, .95), (.38, s * .35, .95), .02) for s in (-1, 1)]; [rod('black', (.42, s * .2, .95), (.46, s * .3, 1.12), .006, 6) for s in (-1, 1)]; [ball('black', .46, s * .3, 1.14, .015, .06, .035) for s in (-1, 1)]
rod('steel', (.1, -.13, .27), (-.62, -.16, .36), .035, 10, .045); ball('red', -.8, 0, .72, .03, .07, .035); box('black', -.86, 0, .5, .02, .16, .12); [rod('paint', (.63 + .3 * math.cos(a), 0, .29 + .3 * math.sin(a)), (.63 + .3 * math.cos(a + .5), 0, .29 + .3 * math.sin(a + .5)), .05, 8) for a in (.7, 1.2, 1.7, 2.2)]; rod('steel', (-.05, .1, .3), (-.13, .24, .03), .012, 6)
save('bike')
# service counter with coffee machine, 2.2 m, front towards -y in blender (viewer +z)
start(); box('oak', 0, 0, .08, 2.2, .6, .92); box('black', 0, .02, 0, 2.12, .54, .09); box('stone', 0, 0, 1.0, 2.28, .68, .045)
for k in range(21): box('oak', -1.06 + k * .106, -.31, .1, .055, .025, .88, .004)
box('steel', -.55, .08, 1.045, .62, .42, .40, .03); box('black', -.55, -.14, 1.12, .54, .03, .17); [rod('black', (-.7 + k * .3, -.13, 1.24), (-.7 + k * .3, -.22, 1.22), .016) for k in (0, 1)]; rod('black', (-.02, .1, 1.045), (-.02, .1, 1.24), .075, 16); rod('grey', (-.02, .1, 1.24), (-.02, .1, 1.42), .05, 16, .09)
box('white', .62, .02, 1.045, .2, .16, .02); box('screen', .62, .02, 1.09, .3, .02, .2, .006, (-.35, 0, 0)); box('screen', .62, .034, 1.09, .3, .012, .2, .004, (-.35, 0, 0))
for k in range(4): rod('white', (.95, -.05 + .0 * k, 1.045 + .05 * k), (.95, -.05, 1.1 + .05 * k), .032, 14, .04)
save('counter')
# desk with laptop, user sits on +y side
start(); box('oak', 0, 0, .705, 1.4, .7, .035, .006); [rod('black', (x * .64, y * .3, 0), (x * .64, y * .3, .7), .022, 4) for x in (-1, 1) for y in (-1, 1)]; box('black', 0, -.3, .4, 1.24, .02, .3, .003); box('grey', .05, .06, .742, .33, .23, .015, .005); box('screen', .05, -.07, .752, .33, .012, .22, .004, (.3, 0, 0)); box('white', -.42, .08, .742, .21, .3, .02, .003); rod('blue', (.5, -.1, .742), (.5, -.1, .83), .04, 16)
box('grey', .48, .02, .1, .36, .5, .55, .008)
save('desk')
# double sided shop shelving with stock
start(); random.seed(3); box('white', 0, 0, 0, 1.25, .8, .14); box('white', 0, 0, .14, 1.25, .03, 1.36, .004)
for s in (-1, 1):
    for i, z in enumerate((.14, .5, .82, 1.13)):
        d = .38 - .04 * i; box('white', 0, s * (.02 + d / 2), z + .02, 1.22, d, .022, .003); box('grey', 0, s * (.02 + d), z + .012, 1.22, .012, .035, .002); x = -.58
        while x < .5:
            k = random.randrange(7); w = random.uniform(.07, .13); h = random.uniform(.13, .25); n = random.randint(1, 3)
            for _ in range(n):
                if x + w > .6: break
                if k % 3: box(f'pack{k}', x + w / 2, s * (.04 + d * .55), z + .042, w * .92, d * .62, h, .004)
                else: rod(f'pack{k}', (x + w / 2, s * (.04 + d * .62), z + .042), (x + w / 2, s * (.04 + d * .62), z + .042 + h), w * .42, 12)
                x += w
            x += .015
save('gondola')
# treadmill, runner faces +x
start(); box('black', 0, 0, .06, 1.75, .8, .14, .03); box('rubber', -.08, 0, .2, 1.45, .5, .012, .003); [box('steel', -.05, s * .33, .2, 1.5, .1, .02, .006) for s in (-1, 1)]; [rod('grey', (.72, s * .36, .15), (.55, s * .36, 1.2), .03) for s in (-1, 1)]; [rod('black', (.56, s * .36, 1.02), (.05, s * .36, .98), .025) for s in (-1, 1)]; box('black', .56, 0, 1.12, .1, .74, .3, .03, (0, .35, 0)); box('screen', .51, 0, 1.2, .02, .42, .2, .005, (0, .35, 0)); save('treadmill')
# bench press
start(); box('seat', 0, 0, .4, 1.2, .28, .08, .03); [box('black', x, 0, 0, .08, .4, .05) for x in (-.5, .5)]; [rod('grey', (x, 0, .03), (x, 0, .42), .035, 4) for x in (-.5, .5)]; [rod('black', (.55, s * .55, 0), (.55, s * .55, 1.05), .035, 4) for s in (-1, 1)]; [box('black', .55, s * .55, 0, .6, .08, .05) for s in (-1, 1)]; rod('steel', (.5, -1.05, 1.0), (.5, 1.05, 1.0), .014)
for s in (-1, 1):
    for k, r in enumerate((.225, .225, .16)): rod('rubber', (.5, s * (.8 + k * .05), 1.0), (.5, s * (.84 + k * .05), 1.0), r, 28)
save('bench')
# dumbbell rack
start(); [box('black', x, 0, 0, .06, .5, .9, .006) for x in (-.95, .95)]
for i, z in enumerate((.3, .7)):
    box('black', 0, .1 * i, z, 1.9, .32, .03, .004, (.2, 0, 0))
    for k in range(7):
        x = -.78 + k * .26; r = .055 + .006 * k if i else .075 + .004 * k; [rod('rubber', (x, .1 * i + s * .1, z + .1), (x, .1 * i + s * .17, z + .1), r, 6) for s in (-1, 1)]; rod('steel', (x, .1 * i - .1, z + .1), (x, .1 * i + .1, z + .1), .014)
save('dumbbells')
# exercise bike / power rack
start(); [rod('black', (x * .55, y * .6, 0), (x * .55, y * .6, 2.2), .035, 4) for x in (-1, 1) for y in (-1, 1)]; [rod('black', (x * .55, -.6, z), (x * .55, .6, z), .03, 4) for x in (-1, 1) for z in (.05, 2.17)]; [rod('black', (-.55, y * .6, 2.17), (.55, y * .6, 2.17), .03, 4) for y in (-1, 1)]; rod('steel', (.6, -1.05, 1.35), (.6, 1.05, 1.35), .014); [rod('rubber', (.6, s * .8, 1.35), (.6, s * .87, 1.35), .225, 28) for s in (-1, 1)]; [rod('red', (.6, s * .89, 1.35), (.6, s * .93, 1.35), .17, 24) for s in (-1, 1)]
save('rack')
