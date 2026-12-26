import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Engine, loadGLB, flatten } from './engine.js';
import { Nav, inPoly, bounds } from './nav.js';
import { Space, SETS, blobTexture } from './fitout.js';

const $ = s => document.querySelector(s), el = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
const LV = { L3: 'Third floor', L2: 'Second floor', G: 'Ground floor', B1: 'Basement 1', B2: 'Basement 2' }, EYE = 1.6;
const m2 = v => (Math.round(v * 10) / 10).toFixed(1), V3 = THREE.Vector3;

// sun: direction from the street side and height, for a front that faces about west (estimated from the site photos); the rest are percentages, kelvin and camera stops
const TIMES = { morning: { az: 150, alt: 30, sun: 100, sky: 100, room: 40, hall: 20, court: 0, temp: 3400, ev: 0, base: 100 }, midday: { az: 88, alt: 64, sun: 100, sky: 100, room: 40, hall: 0, court: 0, temp: 3400, ev: 0, base: 100 }, golden: { az: 24, alt: 9, sun: 120, sky: 95, room: 75, hall: 80, court: 60, temp: 3200, ev: 0, base: 100 }, evening: { az: 28, alt: -6, sun: 100, sky: 100, room: 100, hall: 110, court: 110, temp: 3600, ev: 0, base: 100 } };
const TNAME = { morning: 'Morning', midday: 'Midday', golden: 'Sunset', evening: 'Evening' };
const SLIDERS = [['room', 'Rooms', 0, 250, 5, '%'], ['hall', 'Hallways and balconies', 0, 250, 5, '%'], ['court', 'Courtyard', 0, 250, 5, '%'], ['base', 'Basements', 0, 250, 5, '%'], ['temp', 'Light colour', 2200, 6500, 100, ' K'], ['az', 'Sun direction', -180, 180, 1, '°'], ['alt', 'Sun height', -6, 90, 1, '°'], ['sun', 'Sun strength', 0, 200, 5, '%'], ['sky', 'Sky brightness', 0, 200, 5, '%'], ['ev', 'Exposure', -2, 2, .1, '']];
const LAMPS = ['room', 'hall', 'court', 'base'], LINK = ['az', 'alt', 'sun', 'sky', 'room', 'hall', 'court', 'temp', 'ev', 'base'], store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { } } };

class App {
  constructor() {
    this.canvas = $('#view'); const q = new URLSearchParams(location.hash.slice(1)).get('q') || store.get('b2-quality'); this.chosen = /^(high|light)$/.test(q || ''); this.quality = this.chosen ? q : (navigator.deviceMemory || 8) < 4 ? 'light' : 'high'; this.engine = new Engine(this.canvas, this.quality); this.lampWas = {}; this.removed = new Set(); this.spaces = new Map(); this.prefs = new Map(); this.mode = 'over'; this.cut = null; this.sel = null; this.dims = false; this.keys = {}; this.stick = [0, 0]; this.yaw = 0; this.pitch = 0; this.p = { x: 9, y: 34, z: 1.5 }; this.fov = 50;
  }
  async start() {
    const e = this.engine, bar = $('#load i'); const h = new URLSearchParams(location.hash.slice(1)); let removed = [];
    try {
      this.plan = await e.init(); this.light = { ...(TIMES[h.get('t') === 'day' ? 'morning' : h.get('t')] || TIMES.evening) }; const raw = h.get('l') || ''; let own = raw.split(',').map(Number); if (own.length === 7) own = [...own.slice(0, 4), own[4], own[4], own[4], own[5], own[6], 100]; if (raw && own.length === 10 && own.every(isFinite)) LINK.forEach((k, i) => { const [, , a, b] = SLIDERS.find(q => q[0] === k); this.light[k] = Math.max(a, Math.min(b, own[i])); }); e.setLight(this.light);
      this.nav = new Nav(this.plan); this.units = new Map(this.plan.units.map(u => [u.id, u]));
      removed = (h.get('u') || '').split(',').filter(k => this.units.has(k)); for (const p of this.plan.parts) if (removed.includes(p.a) && removed.includes(p.b)) this.removed.add(p.id);
      this.setTimeUI(); this.regroup(); let n = 0; const steps = ['S', 'G', 'L2', 'L3', 'R'];
      const tick = () => bar.style.transform = `scaleX(${++n / (steps.length + 1)})`; if (removed.length) { const lv = this.units.get(removed[0]).lv; e.lightmap(lv, true); steps.open = lv; } await Promise.all([...(steps.open ? [e.lightmap(steps.open, true).ready] : []), ...steps.map(l => e.loadLevel(l).then(tick)), this.dressing().then(tick)]);
    } catch (err) { console.error(err); $('#load p').textContent = 'The 3D model could not load. Check your connection and reload the page.'; $('#load').classList.add('err'); return; }
    this.controls = new OrbitControls(e.camera, this.canvas); Object.assign(this.controls, { enableDamping: true, dampingFactor: .09, maxPolarAngle: 1.5, minDistance: 4, maxDistance: 95, zoomSpeed: .9, rotateSpeed: .6 }); this.controls.addEventListener('change', () => e.touch());
    this.buildDoors(); this.buildSigns(); this.buildUI(); this.input(); this.onResize(); addEventListener('resize', () => this.onResize());
    e.useProbe(e.probe('out', new V3(13.5, 3.2, 24))); this.dressLights();
    // the shops the plan already names open furnished
    this.setLevel(null, true); $('#load').classList.add('gone'); setTimeout(() => $('#load').remove(), 700);
    this.last = performance.now(); requestAnimationFrame(t => this.frame(t)); this.ready = true; document.body.dataset.ready = 1;
    this.prefs.set('GYM', { set: 'gym', people: 5 }); this.prefs.set('CAFE', { set: 'cafe', people: 9 });
    if (removed.length) { const g = this.groupOf(removed[0]); this.prefs.set(g.key, { set: h.get('f') || 'empty', people: +h.get('p') || 0 }); this.setLevel(g.lv, true); this.select(g.key, true); }
    setTimeout(() => { for (const k of new Set(['GYM', 'CAFE', this.sel])) if (this.groups.has(k)) this.furnish(k); this.passersby(); }, 60); setTimeout(() => { e.loadLevel('B1').then(() => e.loadLevel('B2')).then(() => this.dressBasement()); }, 1500);
  }
  // ---------------------------------------------------------------- units and groups
  regroup() {
    const parent = {}; const find = a => parent[a] === a ? a : parent[a] = find(parent[a]); for (const u of this.plan.units) parent[u.id] = u.id;
    const openUnits = new Set(); for (const p of this.plan.parts) if (this.removed.has(p.id)) { parent[find(p.a)] = find(p.b); openUnits.add(p.a); openUnits.add(p.b); }
    this.nav.open = this.removed; const G = new Map(); for (const u of this.plan.units) { const r = find(u.id); if (!G.has(r)) G.set(r, []); G.get(r).push(u); }
    this.groups = new Map(); this.unitGroup = {};
    for (const us of G.values()) {
      const ids = us.map(u => u.id), parts = this.plan.parts.filter(p => this.removed.has(p.id) && ids.includes(p.a)); const strips = parts.flatMap(p => p.segs.map(([a, b]) => p.axis === 'h' ? [a, p.at - p.t / 2, b, p.at + p.t / 2] : [p.at - p.t / 2, a, p.at + p.t / 2, b]));
      const all = us.flatMap(u => u.poly), b = bounds(all), z = us[0].z; let c = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; if (!us.some(u => inPoly(...c, u.poly))) { const q = bounds(us[0].poly); c = [(q[0] + q[2]) / 2, (q[1] + q[3]) / 2]; }
      // reflections are captured from here, so keep it out of columns and off thin air
      for (let r = 0, k = 0; k < 90 && !(us.some(u => inPoly(...c, u.poly)) && this.nav.clear(c[0], c[1], z, .7)); k++) { r = .12 * Math.sqrt(k) * 3; const m = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; c = [m[0] + r * Math.cos(k * 2.4), m[1] + r * Math.sin(k * 2.4)]; }
      const g = { key: ids.join('+'), units: us, parts, strips, z, lv: us[0].lv, area: us.reduce((s, u) => s + u.area, 0) + parts.reduce((s, p) => s + p.area, 0), box: new THREE.Box3(new V3(b[0], z, b[1]), new V3(b[2], z + 3, b[3])), eye: new V3(c[0], z + 1.5, c[1]) };
      g.name = us.length === 1 ? us[0].name : us.every(u => /^Unit/.test(u.name)) ? 'Units ' + us.map(u => u.name.slice(5)).sort((a, b) => a - b).join(' + ') : us.map(u => u.name).join(' + '); const dr = this.doorOf(g); if (dr) g.entry = [(dr.a[0] + dr.b[0]) / 2, (dr.a[1] + dr.b[1]) / 2]; this.groups.set(g.key, g); ids.forEach(i => this.unitGroup[i] = g);
    }
    this.nav.open = this.removed; this.engine.setPartitions(new Set(this.removed), openUnits);
  }
  groupOf(id) { return this.unitGroup[id]; }
  pref(k) { let p = this.prefs.get(k); if (!p) this.prefs.set(k, p = { set: 'empty', people: 0 }); return p; }
  async toggleWall(id) {
    if (this.joining) return; this.joining = true; try { await this.engine.lightmap(this.plan.parts.find(p => p.id === id).lv, true).ready; } finally { this.joining = false; }   // the light for the joined room
    const part = this.plan.parts.find(p => p.id === id), was = this.removed.has(id), ga = this.groupOf(part.a), gb = this.groupOf(part.b), pa = { ...this.pref(ga.key) }, pb = { ...this.pref(gb.key) };
    was ? this.removed.delete(id) : this.removed.add(id); for (const k of new Set([ga.key, gb.key])) { this.spaces.get(k)?.dispose(); this.spaces.delete(k); this.prefs.delete(k); }
    this.regroup(); this.refreshProbe(true);
    if (!was) { const g = this.groupOf(part.a), src = pa.set !== 'empty' ? pa : pb.set !== 'empty' ? pb : pa; this.prefs.set(g.key, { set: src.set, people: Math.min(40, pa.people + pb.people) }); this.furnish(g.key); this.select(g.key); this.toast(`Partition removed. ${g.name} is about ${m2(g.area)} m².`); }
    else { for (const i of [part.a, part.b]) { const g = this.groupOf(i); if (!this.prefs.has(g.key)) this.prefs.set(g.key, { set: pa.set, people: Math.floor(pa.people / 2) }); this.furnish(g.key); } this.select(this.groupOf(this.anchor && [part.a, part.b].includes(this.anchor) ? this.anchor : part.a).key); this.toast('Partition put back.'); }
    for (const [k, s] of this.spaces) s.build(); this.doorsDirty = true; this.chips();
  }
  furnish(k) {
    const g = this.groups.get(k); if (!g) return; const p = this.pref(k); let s = this.spaces.get(k); if (!s) this.spaces.set(k, s = new Space(this, g));
    if (s.set !== p.set) s.layout(p.set); p.placed = s.crowd(p.people + (s.pinned?.length || 0)); return s.build();
  }
  refreshBlocks() { this.nav.extra = [...this.spaces.values()].flatMap(s => s.blocks || []); if (this.mode === 'walk') { const [x, y] = this.nav.push(this.p.x, this.p.y, this.p.z, .24); if (this.nav.height(x, y, this.p.z) !== null) { this.p.x = x; this.p.y = y; } } }
  // ---------------------------------------------------------------- site dressing
  async dressing() {
    const [car, tree, plant, bike, tree2, shrub] = await Promise.all(['props/car.glb', 'props/tree.glb', 'props/plant_floor-02.glb', 'props/bike.glb', 'props/tree2.glb', 'props/shrub.glb'].map(f => loadGLB(f).then(d => flatten(d.scene)))); this.md = { car, tree, plant, bike, tree2, shrub };
  }
  instanced(parts, at, tint, probe = null, gain = 1.25, amb) {
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), Y = new V3(0, 1, 0); return parts.map(({ geometry, material }) => { const mat = this.engine.dynMaterial(material, probe, gain, amb); const m = new THREE.InstancedMesh(geometry, mat, at.length); at.forEach((a, i) => { m.setMatrixAt(i, M.compose(new V3(a[0], a[2], a[1]), Q.setFromAxisAngle(Y, a[3] || 0), new V3(1, 1, 1).multiplyScalar(a[4] || 1))); if (tint && /paint/.test(material.name)) { mat.color.set(0xffffff); m.setColorAt(i, new THREE.Color(...tint[i % tint.length])); } }); m.frustumCulled = false; m.userData.model = 1; m.castShadow = m.receiveShadow = true; return m; });
  }
  dressLights() {
    const e = this.engine, { bays, trees, plants } = this.plan, out = this.outdoor = new THREE.Group(), md = this.md;
    const paint = [[.60, .61, .62], [.018, .02, .024], [.66, .655, .63], [.17, .185, .20]], pr = e.probes.get('out').tex, add = (parts, at, tint, gain) => at.length && out.add(...this.instanced(parts, at, tint, pr, gain, [.035, .10, .06]));
    add(md.car, [6, 5, 2, 0].map((k, i) => [bays[k][0], bays[k][1], .9, -bays[k][2] + (i % 2 ? 0 : Math.PI), [.97, .95, .98, .96][i]]), paint);
    add(md.tree, trees.map((t, i) => [t[0], t[1], t[2], i * 2.1, 1])); const C = this.plan.ctrees, own = out.children.length; add(md.tree, C.filter((t, i) => i % 2).map((t, i) => [t[0], t[1], t[2], i * 1.7, t[3]])); add(md.tree2, C.filter((t, i) => !(i % 2)).map((t, i) => [t[0], t[1], t[2], i * 2.3, t[3]]));
    out.children.slice(own).forEach(m => m.userData.street = 1); const leaves = md.plant.filter(q => /lea|plant/i.test(q.material.name) && !/pot(?!ted)/i.test(q.material.name)); add(leaves.length ? leaves : md.plant, plants.flatMap((t, i) => i % 2 ? [] : [[t[0] - .02, t[1] - .2, t[2] - .28, i * 1.7, 1.05]])); add(md.shrub, plants.flatMap((t, i) => [[t[0] + .03, t[1] + (i % 2 ? 0 : .32), t[2] - .06, i * 2.3 + 1, .40 + (i * .37 % 1) * .14], [t[0] - .04, t[1] - (i % 2 ? .34 : .52), t[2] - .06, i * 1.9 + 4, .30 + (i * .61 % 1) * .12]]));
    const A = [8.2, 42.47], B = [21.9, 42.617], len = Math.hypot(B[0] - A[0], B[1] - A[1]), dr = new THREE.BoxGeometry(len, .03, .16), dm = e.dynMaterial(new THREE.MeshStandardMaterial({ color: 0x3a3b3c, roughness: .6, metalness: .3 }), pr, 1.2, [.02, .06, .04]), drain = new THREE.Mesh(dr, dm); drain.position.set((A[0] + B[0]) / 2, -.012, (A[1] + B[1]) / 2); drain.rotation.y = -Math.atan2(B[1] - A[1], B[0] - A[0]); drain.receiveShadow = true; out.add(drain);     // slot drain where the forecourt meets the pavement
    out.traverse(o => { o.userData.noProbe = false; }); e.scene.add(out); this.blobs(out, [6, 5, 2, 0].map(k => [bays[k][0], bays[k][1], .9, -bays[k][2], 5.0, 2.2]));
    this.glow();
  }
  // soft dark patch under things that stand outside
  blobs(g, L) { const m = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ map: blobTexture(), transparent: true, opacity: .62, color: 0x070605, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }), L.length), M = new THREE.Matrix4(), Q = new THREE.Quaternion(), Y = new V3(0, 1, 0); L.forEach((a, i) => m.setMatrixAt(i, M.compose(new V3(a[0], a[2] + .012, a[1]), Q.setFromAxisAngle(Y, a[3]), new V3(a[4], 1, a[5])))); m.frustumCulled = false; m.renderOrder = 1; g.add(m); }
  dressBasement() {
    const e = this.engine; this.under = {}; const cols = [[.45, .02, .02], [.03, .03, .035], [.05, .12, .32], [.6, .6, .58], [.5, .3, .03]];
    for (const lv of ['B1', 'B2']) { const z = this.plan.Z[lv], g = this.under[lv] = new THREE.Group(), pr = e.probe(lv, new V3(9.6, z + 1.5, 15)), at = this.plan.bikes.filter(b => b[2] === z).map(b => [b[0], b[1], z, -b[3]]); g.add(...this.instanced(this.md.bike, at, cols)); if (lv === 'B1') g.add(...this.instanced(this.md.car, this.plan.bcars.map(b => [b[0], b[1], z, -b[3]]), [[.62, .62, .61], [.03, .035, .04], [.28, .3, .33]])); g.traverse(o => { if (o.isMesh) o.material.envMap = pr; }); g.visible = false; e.scene.add(g); }
    this.visibility();
  }
  async passersby() {
    // a few people outside for scale, on the walkway, steps and balconies
    const g = this.walkers = new THREE.Group(), e = this.engine, L = [[1, 8.9, 27.2, 1.5, .4], [0, 9.0, 28.1, 1.5, 2.9], [12, 11.9, 21.4, .9, .25], [13, 13.4, 29.6, .9, 3.0], [14, 6.2, 43.4, 0, 1.6], [7, 9.05, 20.6, 5.15, 1.4], [6, 11.4, 11.6, 8.65, .1], [5, 6.6, 34.6, 8.65, .2], [15, 15.2, 11.7, 1.5, -1.5]], pr = e.probes.get('out')?.tex || e.scene.environment;
    await Promise.all(L.map(async ([m, x, y, z, f]) => { const parts = await loadGLB(`people/p${m}.glb`).then(d => flatten(d.scene)); for (const q of this.instanced(parts, [[x, y, z, f]], null, pr, 1.5, z > 1 ? [.10, .20, .02] : [.06, .12, .06])) { q.userData.z = z; g.add(q); } }));
    for (const z of new Set(L.map(a => a[3]))) { const q = new THREE.Group(); this.blobs(q, L.filter(a => a[3] === z).map(a => [a[1], a[2], z, a[4], .8, .66])); q.children[0].userData.z = z; g.add(q.children[0]); } e.scene.add(g); this.visibility(); e.shadowDirty = true; e.touch();
  }
  glow() {
    // soft halo at every fitting, strongest in the evening
    const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d'), gr = x.createRadialGradient(32, 32, 0, 32, 32, 32); gr.addColorStop(0, 'rgba(255,214,160,1)'); gr.addColorStop(.18, 'rgba(255,196,130,.42)'); gr.addColorStop(1, 'rgba(255,170,90,0)'); x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
    this.glowTex = new THREE.CanvasTexture(c); this.glowTex.colorSpace = THREE.SRGBColorSpace; this.glows = {};
    for (const lv of ['S', 'G', 'L2', 'L3']) for (const zone of ['room', 'hall', 'court']) { const P = this.plan.lamps.filter(l => l.lv === lv && l.zone === zone); if (!P.length) continue; const g = new THREE.BufferGeometry().setFromPoints(P.map(l => new V3(l.x, l.z - .03, l.y))), m = new THREE.Points(g, new THREE.PointsMaterial({ map: this.glowTex, size: .55, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: .5 })); Object.assign(m.userData, { noProbe: true, lv, zone }); m.renderOrder = 6; this.glows[lv + zone] = m; this.engine.scene.add(m); }
  }
  shine(m) { m.material.opacity = (.05 + .30 * this.engine.night) * Math.min(1.6, this.light[m.userData.zone] / 100); }
  buildSigns() {
    // unit signs and bay numbers share one texture
    const S = 1024, c = document.createElement('canvas'); c.width = c.height = S; const x = c.getContext('2d'); let px = 4, py = 4, rh = 0; const at = {}; x.fillStyle = '#fff'; x.textBaseline = 'middle';
    for (const l of this.plan.labels) { const k = (l.flat ? 'f' : 's') + l.text; if (at[k]) continue; const fs = l.flat ? 40 : 44; x.font = `${l.flat ? 600 : 600} ${fs}px Archivo, sans-serif`; x.letterSpacing = l.flat ? '0px' : '4px'; const w = Math.ceil(x.measureText(l.text).width) + 10, h = fs + 8; if (px + w > S) { px = 4; py += rh + 6; rh = 0; } x.fillText(l.text, px + 5, py + h / 2 + 2); at[k] = [px, py, w, h]; px += w + 6; rh = Math.max(rh, h); }
    const t = new THREE.CanvasTexture(c); t.anisotropy = 8; this.signs = {}; const by = {};
    for (const l of this.plan.labels) { const [u, v, w, h] = at[(l.flat ? 'f' : 's') + l.text], H = l.h * 1.25, W = H * w / h, g = new THREE.PlaneGeometry(W, H), uv = g.attributes.uv; for (let i = 0; i < 4; i++) uv.setXY(i, (u + uv.getX(i) * w) / S, 1 - (v + (1 - uv.getY(i)) * h) / S); if (l.flat) g.rotateX(-Math.PI / 2); else g.rotateY(l.ry * Math.PI / 180); g.translate(l.x, l.z, l.y); (by[l.lv + (l.flat ? 'f' : 's')] ||= []).push(g); }
    for (const k in by) { const n = by[k].reduce((s, g) => s + 4, 0), P = new Float32Array(n * 3), U = new Float32Array(n * 2), I = []; by[k].forEach((g, i) => { P.set(g.attributes.position.array, i * 12); U.set(g.attributes.uv.array, i * 8); I.push(...[0, 2, 1, 2, 3, 1].map(a => a + i * 4)); }); const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('uv', new THREE.BufferAttribute(U, 2)); g.setIndex(I); const m = this.signs[k] = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ map: t, alphaMap: t, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 })); m.renderOrder = 2; this.engine.scene.add(m); }
  }
  // ---------------------------------------------------------------- doors open as you come near
  buildDoors() {
    const e = this.engine, L = this.leaves = []; for (const d of this.plan.doors) { const A = new THREE.Vector2(...d.a), B = new THREE.Vector2(...d.b), w = A.distanceTo(B), ang = Math.atan2(-(B.y - A.y), B.x - A.x); if (d.kind === 'glass' || d.kind === 'wood2') { L.push({ d, x: A.x, y: A.y, a: ang, s: 1, w: w / 2 - .035, g: d.kind === 'glass' }, { d, x: B.x, y: B.y, a: ang + Math.PI, s: -1, w: w / 2 - .035, g: d.kind === 'glass' }); } else L.push({ d, x: A.x, y: A.y, a: ang, s: 1, w: w - .06, g: d.kind === 'glass1' }); }
    L.forEach(l => { l.o = 0; l.cx = (l.d.a[0] + l.d.b[0]) / 2; l.cy = (l.d.a[1] + l.d.b[1]) / 2; });
    const bx = (x0, x1, y0, y1, t, q = 0) => new THREE.BoxGeometry(x1 - x0, y1 - y0, t).translate((x0 + x1) / 2, (y0 + y1) / 2, q); const merge = a => flatten({ updateMatrixWorld() { }, traverse(f) { const m = new THREE.MeshBasicMaterial(); a.forEach(g => f({ isMesh: 1, geometry: g, matrixWorld: new THREE.Matrix4(), material: m })); } })[0].geometry;
    const frame = merge([bx(.03, .1, 0, 1, .045), bx(.93, 1, 0, 1, .045), bx(.03, 1, 0, .045, .045), bx(.03, 1, .96, 1, .045)]), handle = merge([bx(.86, .885, .38, .62, .03, .06), bx(.86, .885, .38, .62, .03, -.06)]), pane = bx(.09, .94, .04, .97, .012), wood = merge([bx(.03, 1, .004, 1, .04)]), knob = merge([bx(.86, .97, .455, .475, .02, .05), bx(.86, .97, .455, .475, .02, -.05)]);
    const std = (c, r, m) => { const q = new THREE.MeshStandardMaterial({ color: c, roughness: r, metalness: m }); e.patch(q, 'dynp'); const o = q.onBeforeCompile; q.onBeforeCompile = s => { o(s); s.fragmentShader = s.fragmentShader.replace(/float so=[^;]+; radiance \+=/, 'irradiance+=getIBLIrradiance(geometryNormal); radiance +=').replace('material.roughness)*so', 'material.roughness)*.8'); }; q.customProgramCacheKey = () => 'b2dynp'; return q; };
    const black = std(0x0b0b0c, .4, .3), steel = std(0xb8b8b8, .25, 1), oak = std(0x7a4a2a, .5, 0), nG = L.filter(l => l.g), nW = L.filter(l => !l.g); this.doorSets = [[nG, [[frame, black], [handle, steel], [pane, e.glassMaterial()]]], [nW, [[wood, oak], [knob, steel]]]].map(([list, gs]) => ({ list, ms: gs.map(([g, m]) => { const q = new THREE.InstancedMesh(g, m, list.length); q.frustumCulled = false; if (m === e.glassMaterial()) q.renderOrder = 5; e.scene.add(q); return q; }) })); this.doorsDirty = true;
  }
  doors(dt) {
    let mv = false; for (const l of this.leaves) { const near = this.mode === 'walk' && Math.abs(this.p.z - l.d.z) < .6 && Math.hypot(this.p.x - l.cx, this.p.y - l.cy) < (l.d.kind === 'glass' ? 2.1 : 1.5); const t = near ? 1 : 0; if (l.o !== t) { l.o += Math.sign(t - l.o) * Math.min(Math.abs(t - l.o), dt * 2.4); mv = true; } } if (!mv && !this.doorsDirty) return; this.doorsDirty = false;
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), Y = new V3(0, 1, 0); for (const { list, ms } of this.doorSets) { list.forEach((l, i) => { const hide = (l.d.part && this.removed.has(l.d.part)) || !this.levelShown(l.d.lv), k = l.o * l.o * (3 - 2 * l.o); M.compose(new V3(l.x, l.d.z + .01, l.y), Q.setFromAxisAngle(Y, l.a + l.s * k * 1.45), hide ? new V3(0, 0, 0) : new V3(l.w, l.d.h, 1)); ms.forEach(m => m.setMatrixAt(i, M)); }); ms.forEach(m => m.instanceMatrix.needsUpdate = true); } this.engine.touch();
  }
  // ---------------------------------------------------------------- what is visible
  levelShown(lv) { return this.engine.levels[lv]?.group.visible ?? false; }
  visibility() {
    const e = this.engine, under = this.mode === 'walk' && this.p.z < -1, cutB = this.cut === 'B1' || this.cut === 'B2'; if (this.mode === 'walk') e.showLevels(null, under ? ['L2', 'L3', 'R'].concat(this.p.z < -4 ? ['G'] : []) : this.p.z < 2 ? [] : ['B2']); else e.showLevels(this.cut, this.cut ? [] : ['B1', 'B2']);
    const order = { G: 2, L2: 3, L3: 4 }, top = this.cut && !cutB ? order[this.cut] : 9; if (this.outdoor) { this.outdoor.visible = this.levelShown('S'); this.outdoor.children.forEach(m => { if (m.userData.street) m.visible = !this.cut || this.mode === 'walk'; }); } for (const lv in this.under || {}) this.under[lv].visible = this.levelShown(lv); this.walkers?.children.forEach(m => m.visible = this.levelShown('G') && (m.userData.z < 5 || order[m.userData.z < 8 ? 'L2' : 'L3'] <= top));
    for (const [k, s] of this.spaces) s.root.visible = this.levelShown(s.group.lv); for (const k in this.signs || {}) { const lv = k.slice(0, -1); this.signs[k].visible = this.levelShown(lv) && !(this.cut === lv && k.endsWith('s') && this.mode !== 'walk'); this.signs[k].material.color.setScalar(k.endsWith('s') ? 1.6 : lv[0] === 'B' ? .55 : (.9 - .74 * e.night)); }
    for (const k in this.glows || {}) { const m = this.glows[k], lv = m.userData.lv; this.shine(m); m.visible = this.light[m.userData.zone] > 0 && this.levelShown(lv) && !(this.cut === lv && this.mode !== 'walk'); } this.doorsDirty = true; this.marks(); e.touch();
  }
  // ---------------------------------------------------------------- overview
  setLevel(lv, instant) {
    if ((lv === 'B1' || lv === 'B2') && !this.engine.levels[lv]?.nodes.length) { this.engine.loadLevel(lv).then(() => this.setLevel(lv)); return; }
    if (this.mode === 'walk') this.leaveWalk(true); this.cut = lv; if (this.sel && this.groups.get(this.sel)?.lv !== lv) this.sel = null; this.visibility(); document.querySelectorAll('#levels button').forEach(b => b.setAttribute('aria-pressed', b.dataset.l === (lv || '')));
    this.panel(); this.view(lv, instant); this.chips();
  }
  view(lv, instant) {
    const Z = this.plan.Z; if (!lv) { const wide = innerWidth > innerHeight; this.fly(wide ? new V3(21, 6.4, 50) : new V3(15.2, 7.6, 57.5), new V3(wide ? 5.6 : 9, wide ? 5.4 : 1.9, 20), wide ? 46 : 54, instant); return; }
    const g = this.sel && this.groups.get(this.sel), b = g ? g.box.clone().expandByScalar(1) : new THREE.Box3(new V3(0, Z[lv], 0), new V3(lv[0] === 'B' ? 21 : lv === 'G' ? 21 : 20, Z[lv] + 3, lv[0] === 'B' ? 32 : 36)); this.fit(b, innerWidth > 820 ? new V3(.16, 1.3, .62) : new V3(.05, 1.3, .34), 36, instant);
  }
  fit(b, dir, fov, instant) {
    const d = dir.clone().normalize(), w = innerWidth, h = innerHeight, side = w > 820, pad = side ? { l: 390, r: 30, t: 70, b: 30 } : { l: 58, r: 14, t: 74, b: Math.min($('#sheet').offsetHeight || 220, h * .5) + 8 };
    const c = new THREE.PerspectiveCamera(fov, w / h, .1, 500), ctr = b.getCenter(new V3()); let lo = 3, hi = 120; const P = []; for (let i = 0; i < 8; i++) P.push(new V3(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z));
    const ext = r => { c.position.copy(ctr).addScaledVector(d, r); c.lookAt(ctr); c.updateMatrixWorld(); let x0 = 9, x1 = -9, y0 = 9, y1 = -9; for (const p of P) { const q = p.clone().project(c); x0 = Math.min(x0, q.x); x1 = Math.max(x1, q.x); y0 = Math.min(y0, q.y); y1 = Math.max(y1, q.y); } return [x0, x1, y0, y1]; };
    const aw = 2 * (w - pad.l - pad.r) / w, ah = 2 * (h - pad.t - pad.b) / h, tan = Math.tan(fov * Math.PI / 360), off = new V3();
    for (let k = 0; k < 5; k++) {   // size first, then slide so the box sits in the free part of the screen
      for (lo = 3, hi = 120; hi - lo > .02;) { const m = (lo + hi) / 2, [x0, x1, y0, y1] = ext(m); if (x1 - x0 < aw && y1 - y0 < ah) hi = m; else lo = m; }
      const [x0, x1, y0, y1] = ext(hi), nx = (x0 + x1) / 2 - (pad.l - pad.r) / w, ny = (y0 + y1) / 2 - (pad.b - pad.t) / h; off.setFromMatrixColumn(c.matrixWorld, 0).multiplyScalar(nx * tan * hi * w / h).addScaledVector(new V3().setFromMatrixColumn(c.matrixWorld, 1), ny * tan * hi); ctr.add(off);
    }
    this.fly(ctr.clone().addScaledVector(d, hi), ctr, fov, instant);
  }
  fly(pos, tgt, fov, instant) {
    const c = this.engine.camera; if (instant || matchMedia('(prefers-reduced-motion:reduce)').matches) { c.position.copy(pos); this.controls.target.copy(tgt); c.fov = fov; c.updateProjectionMatrix(); this.controls.update(); this.anim = null; this.engine.touch(); return; }
    this.anim = { t: 0, p0: c.position.clone(), q0: this.controls.target.clone(), f0: c.fov, p1: pos, q1: tgt, f1: fov }; this.controls.enabled = false;
  }
  select(key, move) {
    this.sel = key && this.groups.has(key) ? key : null; if (!this.sel) this.placing = false; if (this.sel) this.anchor = this.groups.get(this.sel).units[0].id; if (this.sel) this.engine.lightmap(this.groups.get(this.sel).lv, true); this.marks(); this.panel(); this.chips(); if (move && this.mode === 'over') this.view(this.cut); this.engine.touch(); this.hash();
  }
  marks() {
    if (this.mark) { this.engine.scene.remove(this.mark); this.mark.traverse(o => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); }); this.mark = null; } const g = this.sel && this.groups.get(this.sel); if (!g || !this.levelShown(g.lv)) return; const M = this.mark = new THREE.Group(); M.userData.noProbe = true;
    if (this.mode === 'over' && this.cut) { const add = pts => { const s = new THREE.Shape(pts.map(p => new THREE.Vector2(p[0], -p[1]))), q = new THREE.Mesh(new THREE.ShapeGeometry(s).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xd8662c, transparent: true, opacity: .26, depthWrite: false })); q.position.y = g.z + .03; q.renderOrder = 3; M.add(q); }; g.units.forEach(u => add(u.poly)); g.strips.forEach(r => add([[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]])); }
    if (this.dims) {
      const seg = [], y = g.z + .05, b = g.box, w = b.max.x - b.min.x, d = b.max.z - b.min.z; const line = (a, c, label) => { seg.push(new V3(...a), new V3(...c)); const dx = c[0] - a[0], dz = c[2] - a[2], L = Math.hypot(dx, dz), n = [-dz / L * .12, dx / L * .12]; for (const p of [a, c]) seg.push(new V3(p[0] - n[0], y, p[2] - n[1]), new V3(p[0] + n[0], y, p[2] + n[1])); const cv = document.createElement('canvas'); cv.width = 256; cv.height = 72; const x = cv.getContext('2d'); x.font = '600 44px Archivo, sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; const tw = x.measureText(label).width + 36; x.fillStyle = '#d8662c'; x.beginPath(); x.roundRect(128 - tw / 2, 4, tw, 64, 12); x.fill(); x.fillStyle = '#fff'; x.fillText(label, 128, 38); const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, toneMapped: false, depthTest: false })); const k = this.mode === 'walk' ? .22 : this.wide() ? .55 : .7; s.scale.set(k * 256 / 72, k, 1); s.position.set((a[0] + c[0]) / 2, y + (this.mode === 'walk' ? .16 : .1), (a[2] + c[2]) / 2); s.renderOrder = 9; M.add(s); };
      for (const u of g.units) { const q = bounds(u.poly), yy = q[3] - .55, z0 = q[1], xs = this.span(u, yy), xm = q[2] - .75, ys = this.span(u, xm, true); if (xs) line([xs[0], y, yy], [xs[1], y, yy], (xs[1] - xs[0]).toFixed(2) + ' m'); if (ys) line([xm, y, ys[0]], [xm, y, ys[1]], (ys[1] - ys[0]).toFixed(2) + ' m'); }
      const ls = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(seg), new THREE.LineBasicMaterial({ color: 0xff8a4a, toneMapped: false })); ls.renderOrder = 4; M.add(ls);
    } this.engine.scene.add(M);
  }
  // clear length across a unit outline at a given line
  span(u, at, vert) { const X = []; const p = u.poly; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const [a, b] = vert ? [[p[j][1], p[j][0]], [p[i][1], p[i][0]]] : [p[j], p[i]]; if ((a[1] > at) !== (b[1] > at)) X.push(a[0] + (b[0] - a[0]) * (at - a[1]) / (b[1] - a[1])); } return X.length > 1 ? [Math.min(...X), Math.max(...X)] : null; }
  chips() {
    const box = $('#chips'); box.innerHTML = ''; this.chip = []; if (this.mode !== 'over' || !this.cut || this.cut[0] === 'B') { if (this.mode === 'over' && this.cut) for (const z of this.plan.zones.filter(z => z.lv === this.cut)) { const b = bounds(z.poly), e = el('span', 'zone', z.name); box.append(e); this.chip.push([e, new V3((b[0] + b[2]) / 2, this.plan.Z[z.lv] + .4, (b[1] + b[3]) / 2)]); } return; }
    for (const g of this.groups.values()) if (g.lv === this.cut) { const e = el('button', 'chip', `<b>${g.units.length > 1 ? g.units.map(u => u.name.replace('Unit ', '')).join(' + ') : g.units[0].name.replace('Unit ', '').replace('Provision for coffee shop', 'Provision')}</b><span>${m2(g.area)} m²</span>`); e.setAttribute('aria-label', `${g.name}, about ${m2(g.area)} square metres`); e.setAttribute('aria-pressed', g.key === this.sel); e.onclick = () => this.select(g.key === this.sel ? null : g.key, true); box.append(e); this.chip.push([e, g.eye.clone().setY(g.z + .4)]); }
  }
  placeChips() { const c = this.engine.camera, w = innerWidth, h = innerHeight; for (const [e, p] of this.chip || []) { const q = p.clone().project(c); e.style.transform = `translate(${((q.x + 1) / 2 * w).toFixed(1)}px,${((1 - q.y) / 2 * h).toFixed(1)}px) translate(-50%,-50%)`; e.style.visibility = q.z < 1 ? 'visible' : 'hidden'; } }
  // ---------------------------------------------------------------- walking
  doorOf(g) { return this.plan.doors.find(d => d.kind === 'glass' && d.lv === g.lv && !(d.part && this.removed.has(d.part)) && g.units.some(u => this.touches(d, u))); }
  enter(key) {
    const g = this.groups.get(key), d = this.doorOf(g); let x = g.eye.x, y = g.eye.z, tx = x, ty = y; const cx = x, cy = y;
    if (d) { const mx = (d.a[0] + d.b[0]) / 2, my = (d.a[1] + d.b[1]) / 2; const u = g.units.find(u => this.touches(d, u)), o = [[0, -1], [0, 1], [-1, 0], [1, 0]].find(o => inPoly(mx + o[0] * .5, my + o[1] * .5, u.poly)) || [0, -1]; x = mx + o[0] * .55; y = my + o[1] * .55; tx = mx + o[0] * 6 + (g.eye.x - mx) * .25; ty = my + o[1] * 6 + (g.eye.z - my) * .25; }
    this.walkAt(x, y, g.z, Math.atan2(-(tx - x), -(ty - y)));
  }
  touches(d, u) { const mx = (d.a[0] + d.b[0]) / 2, my = (d.a[1] + d.b[1]) / 2; return [[0, -.5], [0, .5], [-.5, 0], [.5, 0]].some(o => inPoly(mx + o[0], my + o[1], u.poly)); }
  walkAt(x, y, z, yaw) {
    const f = $('#fade'); f.classList.add('on'); setTimeout(() => {
      this.mode = 'walk'; this.engine.camera.near = .09; this.engine.camera.updateProjectionMatrix(); this.anim = null; this.controls.enabled = false; this.dest = null; const [a, b] = this.nav.push(x, y, z, .24); this.p = { x: a, y: b, z: this.nav.height(a, b, z) ?? z }; this.eyeZ = this.p.z; this.yaw = yaw; this.pitch = -.04; this.fov = innerWidth > innerHeight ? 62 : 74; document.body.classList.add('walk'); this.cut = null; this.zoneKey = undefined; this.visibility(); this.chips(); this.where(); this.collapse(true); this.panel(); this.engine.camera.near = .09; f.classList.remove('on'); this.engine.touch();
      if (!this.hinted) { this.hinted = 1; this.toast(this.engine.phone ? 'Drag to look around. Use the pad or tap the floor to walk.' : 'Drag to look around. Walk with W A S D or the arrow keys, or click the floor.', 5200); }
    }, 230);
  }
  leaveWalk(stay) { this.mode = 'over'; this.engine.camera.near = 1; this.engine.camera.updateProjectionMatrix(); document.body.classList.remove('walk'); this.dest = null; this.controls.enabled = true; this.zoneKey = undefined; this.engine.useProbe(this.engine.probe('out', new V3(13.5, 3.2, 24))); this.collapse(false); if (!stay) { const lv = this.lvOf(); this.setLevel(lv, true); } }
  lvOf() { const z = this.p.z; return z > 7.6 ? 'L3' : z > 4 ? 'L2' : z > .3 ? 'G' : z > -3.6 ? 'B1' : 'B2'; }
  zone() { for (const g of this.groups.values()) if (Math.abs(g.z - this.p.z) < .3 && (g.units.some(u => inPoly(this.p.x, this.p.y, u.poly)) || g.strips.some(r => this.p.x > r[0] && this.p.x < r[2] && this.p.y > r[1] && this.p.y < r[3]))) return g; return null; }
  where() {
    const g = this.zone(), under = this.p.z < -.9, k = g ? g.key : under ? (this.p.z < -4 ? 'B2' : 'B1') : 'out', t = $('#here'); if (k !== this.zoneKey) {
      this.zoneKey = k; this.refreshProbe(); if (g) { if (g.key !== this.sel) this.select(g.key); } else if (this.sel) this.select(null); this.visibility();
    } const lv = LV[this.lvOf()]; const s = g ? `<b>${g.name}</b><span>${m2(g.area)} m² approx.</span>` : `<b>${under ? lv : this.p.z < 1.45 && this.p.z > -.2 ? 'Outside' : lv}</b><span>${under ? 'Parking' : this.p.z < 1.45 ? 'Forecourt and street' : 'Walkway'}</span>`; if (t.innerHTML !== s) t.innerHTML = s;
    const un = this.p.z < -1 ? 1 + (this.p.z < -4) : this.p.z > 2 ? 3 : 0; if (un !== this.wasUnder) { this.wasUnder = un; this.visibility(); } const fl = this.lvOf(); if (!g && fl !== this.wasFl) this.panel(); this.wasFl = g ? null : fl;
  }
  refreshProbe(force) {
    if (this.mode !== 'walk') { this.engine.useProbe(this.engine.probe('out', new V3(13.5, 3.2, 24))); return; } const g = this.zone(), e = this.engine; if (g) e.useProbe(e.probe('u:' + g.key, g.eye), g.box, g.eye); else if (this.p.z < -.9) { const lv = this.p.z < -4 ? 'B2' : 'B1', c = new V3(9.6, this.plan.Z[lv] + 1.5, 15); if (e.levels[lv]?.nodes.length) e.useProbe(e.probe(lv, c), new THREE.Box3(new V3(.2, this.plan.Z[lv], .5), new V3(21, this.plan.Z[lv] + 3, 28.5)), c); } else e.useProbe(e.probe('out', new V3(13.5, 3.2, 24)));
  }
  step(dt) {
    let fx = this.stick[0], fy = this.stick[1]; const k = this.keys; if (k.w || k.arrowup) fy += 1; if (k.s || k.arrowdown) fy -= 1; if (k.a) fx -= 1; if (k.d) fx += 1; if (k.arrowleft || k.q) this.yaw += dt * 1.7; if (k.arrowright || k.e) this.yaw -= dt * 1.7; const m = Math.hypot(fx, fy); let moving = !!(k.arrowleft || k.arrowright || k.q || k.e);
    if (m > .05) { this.dest = null; if (m > 1) { fx /= m; fy /= m; } const v = (k.shift ? 4.2 : 2.3) * dt, s = Math.sin(this.yaw), c = Math.cos(this.yaw); this.nav.move(this.p, (-s * fy + c * fx) * v, (-c * fy - s * fx) * v); moving = true; }
    else if (this.dest) { const dx = this.dest[0] - this.p.x, dy = this.dest[1] - this.p.y, d = Math.hypot(dx, dy), v = Math.min(d, 2.9 * dt); if (d < .08 || !this.nav.move(this.p, dx / d * v, dy / d * v) || (this.stuck = Math.hypot(this.dest[0] - this.p.x, this.dest[1] - this.p.y) > d - v * .15 ? (this.stuck || 0) + 1 : 0) > 12) { this.dest = null; this.stuck = 0; } moving = true; }
    const ez = this.p.z - this.eyeZ; if (Math.abs(ez) > .001) { this.eyeZ += ez * Math.min(1, dt * 11); moving = true; } if (moving) { this.where(); this.engine.touch(); }
    const c = this.engine.camera; c.position.set(this.p.x, this.eyeZ + EYE, this.p.y); c.rotation.set(this.pitch, this.yaw, 0, 'YXZ'); if (c.fov !== this.fov) { c.fov = this.fov; c.updateProjectionMatrix(); }
  }
  // ---------------------------------------------------------------- input
  input() {
    const c = this.canvas; let P = new Map(), start = null; const ray = new THREE.Raycaster();
    c.addEventListener('pointerdown', e => { P.set(e.pointerId, [e.clientX, e.clientY]); if (P.size === 1) start = [e.clientX, e.clientY, performance.now()]; else start = null; if (this.mode === 'walk') c.setPointerCapture(e.pointerId); });
    c.addEventListener('pointermove', e => { const q = P.get(e.pointerId); if (!q) return; const dx = e.clientX - q[0], dy = e.clientY - q[1]; if (this.mode === 'walk') { if (P.size === 2) { const o = [...P].find(([i]) => i !== e.pointerId)[1], a = Math.hypot(q[0] - o[0], q[1] - o[1]), b = Math.hypot(e.clientX - o[0], e.clientY - o[1]); this.fov = Math.max(35, Math.min(85, this.fov * a / Math.max(b, 1))); } else { const k = this.fov / innerHeight * Math.PI / 180 * 1.25; this.yaw += dx * k; this.pitch = Math.max(-1.35, Math.min(1.35, this.pitch + dy * k)); } this.engine.touch(); } q[0] = e.clientX; q[1] = e.clientY; });
    const up = e => { P.delete(e.pointerId); if (!start || e.type === 'pointercancel') return; const [x, y, t] = start; start = null; if (Math.hypot(e.clientX - x, e.clientY - y) > 8 || performance.now() - t > 450) return; ray.setFromCamera(new THREE.Vector2(e.clientX / innerWidth * 2 - 1, 1 - e.clientY / innerHeight * 2), this.engine.camera); this.tap(ray.ray); };
    c.addEventListener('pointerup', up); c.addEventListener('pointercancel', up); c.addEventListener('wheel', e => { if (this.mode === 'walk') { this.fov = Math.max(35, Math.min(85, this.fov + Math.sign(e.deltaY) * 3)); this.engine.touch(); } }, { passive: true });
    const typing = e => /INPUT|SELECT|TEXTAREA/.test(e.target.tagName); addEventListener('keydown', e => { if (typing(e) || e.ctrlKey || e.metaKey) return; const k = e.key.toLowerCase(); if (this.mode === 'walk' && (/^arrow/.test(k) || k === ' ') && e.target === document.body) e.preventDefault(); this.keys[k] = true; if (k === 'shift') this.keys.shift = true; if (k === 'escape' && this.mode === 'walk') this.leaveWalk(); }); addEventListener('keyup', e => { this.keys[e.key.toLowerCase()] = false; }); addEventListener('blur', () => this.keys = {});
    const s = $('#stick'), n = s.firstElementChild; let id = null; const mv = e => { const r = s.getBoundingClientRect(), R = r.width / 2; let x = (e.clientX - r.left - R) / R * 1.35, y = (e.clientY - r.top - R) / R * 1.35; const m = Math.hypot(x, y); if (m > 1) { x /= m; y /= m; } this.stick = [x, -y]; n.style.transform = `translate(${x * R * .55}px,${y * R * .55}px)`; }; s.addEventListener('pointerdown', e => { id = e.pointerId; s.setPointerCapture(id); mv(e); e.preventDefault(); }); s.addEventListener('pointermove', e => e.pointerId === id && mv(e)); const end = e => { if (e.pointerId !== id) return; id = null; this.stick = [0, 0]; n.style.transform = ''; }; s.addEventListener('pointerup', end); s.addEventListener('pointercancel', end);
  }
  tap(r) {
    const z = this.mode === 'walk' ? this.p.z : this.cut ? this.plan.Z[this.cut] : null; if (z === null) return; const t = (z - r.origin.y) / r.direction.y; if (!(t > 0) || (this.mode === 'walk' && t > 25)) return; const x = r.origin.x + r.direction.x * t, y = r.origin.z + r.direction.z * t;
    if (this.placing) { const g = this.sel && this.groups.get(this.sel), s = g && (this.spaces.get(g.key) || (this.furnish(g.key), this.spaces.get(g.key))); if (s && s.inside(x, y)) { (s.pinned ||= []).push({ x, y, f: Math.atan2(r.origin.x - x, r.origin.z - y), m: s.pinned.length * 3 % 8 }); this.furnish(g.key); this.panel(); } else this.toast('Tap a spot on the floor inside the selected unit.'); return; }
    if (this.mode === 'walk') { this.dest = [x, y]; this.stuck = 0; this.ring(x, y, z); return; } const g = [...this.groups.values()].find(g => g.lv === this.cut && g.units.some(u => inPoly(x, y, u.poly))); this.select(g ? g.key : null, !!g);
  }
  ring(x, y, z) { if (!this.rg) { this.rg = new THREE.Mesh(new THREE.RingGeometry(.16, .21, 36).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, depthWrite: false, toneMapped: false })); this.rg.userData.noProbe = true; this.rg.renderOrder = 4; this.engine.scene.add(this.rg); } this.rg.position.set(x, z + .02, y); this.rgT = 1; }
  // ---------------------------------------------------------------- interface
  buildUI() {
    const L = $('#levels'); for (const [k, n, t] of [['', 'All', 'Whole building'], ['L3', '3F', LV.L3], ['L2', '2F', LV.L2], ['G', 'GF', LV.G], ['B1', 'B1', LV.B1], ['B2', 'B2', LV.B2]]) { const b = el('button', '', n); b.dataset.l = k; b.title = t; b.setAttribute('aria-label', t); b.onclick = () => this.setLevel(k || null); L.append(b); }
    $('#time').onclick = () => this.lightPanel(); this.buildLight();
    $('#exit').onclick = () => this.leaveWalk(); $('#grab').onclick = () => this.collapse(!$('#sheet').classList.contains('min')); $('#share').onclick = () => this.share();
  }
  // ---------------------------------------------------------------- light controls
  preset() { return Object.keys(TIMES).find(k => SLIDERS.every(([q]) => TIMES[k][q] === this.light[q])); }
  setTimeUI() {
    const k = this.preset(), b = $('#time'), l = this.light; b.innerHTML = k ? TNAME[k] : 'Light'; b.dataset.t = this.engine.night > .6 ? 'eve' : 'day'; b.setAttribute('aria-label', `Light: ${k ? TNAME[k] : 'own setting'}. Change the sun and the lights`); if (!this.sl) return;
    document.querySelectorAll('#times button').forEach(q => q.setAttribute('aria-pressed', q.dataset.k === k)); for (const [q, , a, z, , unit] of SLIDERS) { const [i, o] = this.sl[q], v = l[q]; i.value = v; i.style.setProperty('--p', (v - a) / (z - a) * 100 + '%'); const t = q === 'az' ? this.side(v) : q === 'alt' && v <= -2 ? 'Set' : q === 'ev' ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1) : v + unit; o.textContent = t; i.setAttribute('aria-valuetext', t); } for (const q of LAMPS) { const w = this.sw[q], on = l[q] > 0; w.setAttribute('aria-checked', on); } $('#lreset').disabled = k === 'evening'; document.querySelectorAll('#quality button').forEach(b => b.setAttribute('aria-pressed', b.dataset.q === this.quality));
  }
  side(a) { return ['Street', 'Street right', 'Parking side', 'Rear right', 'Rear', 'Rear left', 'Left side', 'Street left'][Math.round(((a + 360) % 360) / 45) % 8]; }
  buildLight() {
    const P = $('#light'), T = el('div', 'seg'); T.id = 'times'; for (const k in TIMES) { const b = el('button', '', TNAME[k]); b.dataset.k = k; b.onclick = () => { this.light = { ...TIMES[k] }; this.relight(true); }; T.append(b); } this.sl = {}; this.sw = {}; const A = el('div', 'lamps'), G = el('div', 'sliders');
    const slider = ([k, n, a, b, st]) => { const i = el('input'); Object.assign(i, { type: 'range', min: a, max: b, step: st }); i.oninput = () => { this.light[k] = +i.value; this.relight(); }; i.onchange = () => this.relight(true); return i; };
    for (const d of SLIDERS) {
      const [k, n] = d, i = slider(d);
      if (LAMPS.includes(k)) { const r = el('div', 'lamp'), w = el('button', 'sw', `<span>${n}</span><i></i>`), o = el('output'); w.setAttribute('role', 'switch'); i.setAttribute('aria-label', `${n} brightness`); w.onclick = () => { if (this.light[k] > 0) { this.lampWas[k] = this.light[k]; this.light[k] = 0; } else this.light[k] = this.lampWas[k] || 100; this.relight(true); }; r.append(w, i, o); A.append(r); this.sl[k] = [i, o]; this.sw[k] = w; }
      else { const L = el('label', '', `<span>${n}<output></output></span>`); L.append(i); G.append(L); this.sl[k] = [i, L.querySelector('output')]; }
    }
    const r = el('button', '', 'Reset'); r.id = 'lreset'; r.onclick = () => { this.light = { ...TIMES.evening }; this.relight(true); }; G.append(r); const Q = el('div', 'seg'); Q.id = 'quality'; for (const [k, n] of [['high', 'High quality'], ['light', 'Lighter, for slower phones']]) { const b = el('button', '', n); b.dataset.q = k; b.onclick = () => this.setQuality(k, true); Q.append(b); }
    P.append(T, el('h3', '', 'Lights'), A, el('h3', '', 'Sun, sky and colour'), G, el('h3', '', 'Picture'), Q); $('#lclose').onclick = () => this.lightPanel(false); this.setTimeUI();
  }
  async setQuality(q, chosen) {
    if (chosen) { this.chosen = true; store.set('b2-quality', q); } if (q === this.quality || this.switching) return; this.switching = true; this.quality = q; this.setTimeUI(); if (chosen) this.toast(q === 'high' ? 'Loading the high quality picture.' : 'Switching to the lighter picture.', 6000);
    await this.engine.setQuality(q); this.engine.resize(innerWidth, innerHeight); this.engine.setLight(this.light); this.reflect(); this.switching = false; this.slow = .016; this.busy = 0; if (chosen) this.toast(q === 'high' ? 'High quality is on.' : 'The lighter picture is on.');
  }
  lightPanel(on = !document.body.classList.contains('lit')) { document.body.classList.toggle('lit', on); $('#time').setAttribute('aria-expanded', on); $('#light').inert = !on; if (on) $('#toast').classList.remove('on'); }
  // while a slider moves only the light itself changes; reflections follow once it rests
  relight(done) {
    this.engine.setLight(this.light); this.setTimeUI(); clearTimeout(this.lt); this.lt = setTimeout(() => this.reflect(), done ? 30 : 260);
    for (const k in this.glows || {}) { const m = this.glows[k]; this.shine(m); if (!this.light[m.userData.zone]) m.visible = false; }
  }
  reflect() {
    const e = this.engine; e.clearProbes(); this.refreshProbe(); const o = e.probe('out', new V3(13.5, 3.2, 24)), put = m => { if (m.isMesh && m.material.isMeshStandardMaterial) m.material.envMap = o; }; this.outdoor?.traverse(put); this.walkers?.children.forEach(put); for (const s of this.spaces.values()) s.build();
    for (const lv in this.under || {}) { const p = e.probe(lv, new V3(9.6, this.plan.Z[lv] + 1.5, 15)); this.under[lv].traverse(m => { if (m.isMesh) m.material.envMap = p; }); } this.visibility(); this.hash();
  }
  collapse(v) { $('#sheet').classList.toggle('min', v); $('#grab').setAttribute('aria-expanded', !v); $('#grab').setAttribute('aria-label', v ? 'Show details' : 'Hide details'); }
  hash() { const g = this.sel && this.groups.get(this.sel), h = new URLSearchParams(); const pk = this.preset(); if (!pk) h.set('l', LINK.map(k => +this.light[k].toFixed(1)).join(',')); else if (pk !== 'evening') h.set('t', pk); if (g) { const p = this.pref(g.key); h.set('u', g.units.map(u => u.id).join(',')); if (p.set !== 'empty') h.set('f', p.set); if (p.people) h.set('p', p.people); } history.replaceState(null, '', '#' + h.toString().replace(/%2C/g, ',')); }
  async share() { this.hash(); const d = { title: document.title, url: location.href }; try { if (navigator.share && this.engine.phone) await navigator.share(d); else { await navigator.clipboard.writeText(d.url); this.toast('Link copied. It opens on this unit.'); } } catch (e) { if (e.name !== 'AbortError') this.toast('Copy the address from your browser to share this unit.'); } }
  panel() {
    const B = $('#body'), g = this.sel && this.groups.get(this.sel); $('#sheet').classList.toggle('floor', !g && !!this.cut); B.innerHTML = ''; B.scrollTop = 0; $('#share').hidden = !g;
    if (!g) {
      const lv = this.mode === 'walk' ? this.lvOf() : this.cut; const lvs = lv ? [lv] : ['L3', 'L2', 'G'], groups = [...this.groups.values()].filter(q => lvs.includes(q.lv)), tot = groups.reduce((s, q) => s + q.area, 0);
      if (lv && lv[0] === 'B') { B.append(el('h2', '', LV[lv]), el('p', 'sub', lv === 'B1' ? 'Motorcycle bays, three admin car spaces, admin office, cashier and electrical room.' : 'Motorcycle bays, admin office, maintenance, generator and fire protection rooms.')); const b = el('button', 'go', 'Walk around here'); b.onclick = () => this.walkAt(9.2, lv === 'B1' ? 12.5 : 15, this.plan.Z[lv], Math.PI); B.append(b); return; }
      B.append(el('h2', '', lv ? LV[lv] : 'Spaces for lease'), el('p', 'sub', `<b>${m2(tot)} m²</b> in ${groups.reduce((s, q) => s + q.units.length, 0)} spaces, approximate.${lv ? ' Tap one to see inside or join it with its neighbour.' : ''}`)); if (!lv) { const b = el('button', 'go', 'Walk in from the street'); b.onclick = () => this.walkAt(15.5, 41, 0, .42); B.append(b); } const ul = el('ul', 'list'); for (const l of lvs) { if (!lv) ul.append(el('li', 'cap', LV[l])); for (const q of groups.filter(q => q.lv === l).sort((a, b) => (+a.units[0].id.slice(1) || 99) - (+b.units[0].id.slice(1) || 99))) { const li = el('li'), b = el('button', '', `<span>${q.name}</span><b>${m2(q.area)} m²</b>`); b.onclick = () => { if (this.mode === 'walk') { this.enter(q.key); return; } this.sel = q.key; if (this.cut !== q.lv) this.setLevel(q.lv); this.select(q.key, true); }; li.append(b); ul.append(li); } } B.append(ul, this.credit()); return;
    }
    const p = this.pref(g.key), sp = this.spaces.get(g.key), one = g.units.length === 1, u = g.units[0]; const head = el('div', 'head', `<h2>${g.name}</h2><p class="area">${m2(g.area)}<small> m²</small></p>`); B.append(head);
    const bal = g.units.reduce((s, q) => s + q.balcony, 0), wc = g.units.filter(q => q.toilet).length; B.append(el('p', 'sub', [LV[g.lv], one ? `up to ${u.w.toFixed(2)} × ${u.d.toFixed(2)} m` : g.units.map(q => `${q.name.replace('Unit ', '')}: ${m2(q.area)}`).join(', ') + ` m², plus ${m2(g.parts.reduce((s, q) => s + q.area, 0))} m² from the removed walls`, wc ? (wc > 1 ? `${wc} toilets` : 'own toilet') : 'no toilet on plan', bal ? `rear balcony ${m2(bal)} m² extra` : ''].filter(Boolean).map(t => t[0].toUpperCase() + t.slice(1)).join('. ') + '.'));
    if (this.mode !== 'walk') { const b = el('button', 'go', 'Walk inside'); b.onclick = () => this.enter(g.key); B.append(b); }
    const ids = g.units.map(q => q.id), adj = this.plan.parts.filter(q => ids.includes(q.a) || ids.includes(q.b)); if (adj.length) { const r = el('div', 'row', '<h3>Combine</h3>'), w = el('div', 'opts'); for (const q of adj) { const off = this.removed.has(q.id), other = this.units.get(ids.includes(q.a) && !(ids.includes(q.b) && q.a !== ids[0]) ? q.b : q.a); const nm = i => this.units.get(i).name.replace('Provision for coffee shop', 'Provision'); const b = el('button', off ? 'on' : '', off ? `Put back wall ${nm(q.a).replace('Unit ', '')} | ${nm(q.b).replace('Unit ', '')}` : `Join ${nm(ids.includes(q.a) ? q.b : q.a)}`); b.onclick = () => this.toggleWall(q.id); w.append(b); } r.append(w); B.append(r); }
    const f = el('div', 'row', '<h3>Furnish</h3>'), fw = el('div', 'seg'); for (const k in SETS) { if (k === 'gym' && g.area < 60) continue; const b = el('button', '', SETS[k]); b.setAttribute('aria-pressed', p.set === k); b.onclick = () => { p.set = k; this.furnish(g.key); this.panel(); this.hash(); }; fw.append(b); } f.append(fw); B.append(f);
    const n = p.people + (sp?.pinned?.length || 0), r = el('div', 'row', '<h3>People</h3>'), c = el('div', 'count'), minus = el('button', '', '−'), num = el('output', '', String(n)), plus = el('button', '', '+'), place = el('button', 'place', this.placing ? 'Done placing' : 'Place by tapping'); minus.setAttribute('aria-label', 'Fewer people'); plus.setAttribute('aria-label', 'More people'); minus.disabled = n === 0; plus.disabled = n >= 40;
    minus.onclick = () => { if (p.people) p.people--; else sp.pinned.pop(); this.furnish(g.key); this.panel(); this.hash(); }; plus.onclick = () => { p.people++; this.furnish(g.key); const got = p.placed; if (got < p.people + (this.spaces.get(g.key).pinned?.length || 0)) { p.people = Math.max(0, got - (this.spaces.get(g.key).pinned?.length || 0)); this.toast('No more free floor for another person with this layout.'); } this.panel(); this.hash(); }; place.setAttribute('aria-pressed', !!this.placing); place.onclick = () => { this.placing = !this.placing; this.panel(); if (this.placing) { this.toast('Tap the floor where someone should stand.'); if (!this.wide()) this.collapse(true); } }; c.append(minus, num, plus, place); r.append(c); if (n) r.append(el('p', 'note', `${m2(g.area / n)} m² of floor for each person`)); B.append(r);
    const d = el('div', 'row', '<h3>Measure</h3>'), db = el('button', 'tog', this.dims ? 'Hide room lengths' : 'Show room lengths'); db.setAttribute('aria-pressed', this.dims); db.onclick = () => { this.dims = !this.dims; this.marks(); this.engine.touch(); this.panel(); }; d.append(db); B.append(d, el('p', 'fine', 'Areas are worked out from the floor plan dimensions, wall face to wall face, with the toilet included and columns not deducted. Ceiling height of 3.0 m, finishes and furniture are assumed for this preview.'), this.credit());
  }
  credit() { return el('p', 'fine', '<a href="https://github.com/augustof2022/building2/blob/HEAD/CREDITS.md" target="_blank" rel="noopener">Model and texture credits</a>'); }
  wide() { return innerWidth > 820; }
  toast(t, ms = 3200) { const e = $('#toast'); e.textContent = t; e.classList.add('on'); clearTimeout(this.tt); this.tt = setTimeout(() => e.classList.remove('on'), ms); }
  onResize() { this.engine.resize(innerWidth, innerHeight); if (this.mode === 'over' && this.controls && !this.anim) this.view(this.cut, true); if (this.mode === 'walk') this.fov = innerWidth > innerHeight ? 62 : 74; }
  exposure(dt) { const e = this.engine, n = e.night, stair = this.p.x < 4.4 && this.p.y > 10.7 && this.p.y < 13.55, inside = this.mode === 'walk' && (this.zoneKey !== 'out' || stair), under = /^B/.test(this.zoneKey || this.cut || ''); const t = (under ? 1.4 : (inside ? 2.0 : this.cut && this.mode === 'over' ? 1.0 : .76) * (1 - n) + (inside ? 1.4 : 1.25) * n) * 2 ** this.light.ev, c = e.renderer.toneMappingExposure, d = t - c; if (Math.abs(d) > .003) { e.renderer.toneMappingExposure = Math.abs(d) < .01 ? t : c + d * Math.min(1, dt * 3.2); e.touch(); } }
  frame(t) {
    requestAnimationFrame(q => this.frame(q)); const raw = (t - this.last) / 1000, dt = Math.min(.05, raw), e = this.engine; this.last = t;
    if (this.anim) { const a = this.anim; a.t = Math.min(1, a.t + dt / 1.1); const k = a.t < .5 ? 4 * a.t ** 3 : 1 - (-2 * a.t + 2) ** 3 / 2; e.camera.position.lerpVectors(a.p0, a.p1, k); this.controls.target.lerpVectors(a.q0, a.q1, k); e.camera.fov = a.f0 + (a.f1 - a.f0) * k; e.camera.updateProjectionMatrix(); e.camera.lookAt(this.controls.target); e.touch(); if (a.t === 1) { this.anim = null; this.controls.enabled = this.mode === 'over'; } }
    else if (this.mode === 'walk') this.step(dt); else this.controls.update(); this.doors(dt); this.exposure(dt); if (this.rgT > 0) { this.rgT -= dt * 1.6; this.rg.material.opacity = Math.max(0, this.rgT); this.rg.visible = this.rgT > 0; e.touch(); }
    if (e.dirty) {
      e.dirty = false; e.render(); this.placeChips(); this.slow = raw < .25 ? (this.slow || .016) * .93 + raw * .07 : this.slow; this.busy = (this.busy || 0) + 1;
      // keep it smooth: first fewer pixels, then, unless the visitor chose High quality, the lighter picture
      if (this.busy > 45 && this.slow > .038 && !this.fixedPR && !this.switching) { this.busy = 0; this.slow = .016; if (e.pr > (e.hq ? 1.25 : 1)) { e.pr = Math.max(e.hq ? 1.25 : 1, e.pr - .25); e.resize(innerWidth, innerHeight); } else if (e.hq && !this.chosen) this.setQuality('light').then(() => this.toast('Switched to the lighter picture to keep it smooth. You can change this under Light.', 5200)); }
    } else if (e.refining && !this.fixedPR) e.render(false);
  }
}
try { const app = window.app = new App(); app.canvas.addEventListener('webglcontextlost', () => location.reload()); document.fonts.load('600 44px Archivo').finally(() => app.start()); }
catch (e) { console.error(e); $('#load p').textContent = 'This browser cannot show 3D. Try the latest Chrome, Safari or Edge.'; $('#load').classList.add('err'); }
