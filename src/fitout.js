// Furniture and people placed inside a unit (or a set of combined units).
import * as THREE from 'three';
import { loadGLB, flatten } from './engine.js';
import { inPoly } from './nav.js';

// footprint w (x) by d (y) in metres, file, contact shadow; models face +y on plan unless turned
const ITEMS = {
  counter: ['counter', 2.3, .7], desk: ['desk', 1.4, .7], gondola: ['gondola', 1.25, .82], treadmill: ['treadmill', 1.75, .8], bench: ['bench', 1.45, 2.1], dumbbells: ['dumbbells', 1.96, .52], rack: ['rack', 1.41, 2.1],
  cafe: ['outdoor_table-set', .8, 1.75], office: ['chair_shell-stacking', .57, .68], sofa: ['sofa_two-seat', 1.81, .82], lounge: ['chair_arm-modern', .82, .99], coffee: ['table_coffee-round', 1.3, 1.3], cabinet: ['cabinet_wood-modern', 2.44, .52], shelf: ['shelf_steel-modern', 2.35, .72], oak: ['shelf_display-oak', 1.08, .38],
  plant: ['plant_floor-02', .7, .66], tall: ['plant_floor-tall', .59, .63], pendant: ['light_pendant-modern', 0, 0], stool: ['stool_bar-metal', .46, .47]
};
export const SETS = { empty: 'Empty', shop: 'Shop', cafe: 'Café', office: 'Office', gym: 'Gym' };
const models = {}; const model = f => models[f] ||= loadGLB(f).then(d => flatten(d.scene));

let blob; export function blobTexture() { if (blob) return blob; const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'), im = g.createImageData(128, 128); for (let y = 0; y < 128; y++) for (let x = 0; x < 128; x++) { const f = v => { const t = Math.min(1, Math.max(0, (1 - Math.abs(v / 63.5 - 1)) / .42)); return t * t * (3 - 2 * t); }; im.data[(y * 128 + x) * 4 + 3] = 255 * f(x) * f(y); } g.putImageData(im, 0, 0); return blob = new THREE.CanvasTexture(c); }

export class Space {
  constructor(app, group) { this.app = app; this.group = group; this.root = new THREE.Group(); this.root.userData.noProbe = true; this.items = []; this.people = []; app.engine.scene.add(this.root); }
  inside(x, y) { const { plan } = this.app; return this.group.units.some(u => inPoly(x, y, u.poly) && !(u.toilet && x > u.toilet[0] - .15 && x < u.toilet[2] + .15 && y > u.toilet[1] - .15 && y < u.toilet[3] + .15)) || this.group.strips.some(r => x >= r[0] - .02 && x <= r[2] + .02 && y >= r[1] - .02 && y <= r[3] + .02); }
  free(...a) { const n = this.app.nav, ex = n.extra; n.extra = []; const r = this.fits(...a); n.extra = ex; return r; }   // furniture is checked against this.items, so skip the walkers' copy
  fits(x, y, w, d, rot, m = .06) {
    const z = this.group.z, nav = this.app.nav, c = Math.cos(rot), s = Math.sin(rot), nx = Math.max(2, Math.ceil(w / .3)), ny = Math.max(2, Math.ceil(d / .3));
    for (let i = 0; i <= nx; i++) for (let j = 0; j <= ny; j++) { const a = (i / nx - .5) * w, b = (j / ny - .5) * d, px = x + a * c - b * s, py = y + a * s + b * c; if (!this.inside(px, py) || !nav.clear(px, py, z, m)) return false; for (const k of this.keep) if (Math.hypot(px - k[0], py - k[1]) < k[2]) return false; for (const o of this.items) if (!o.air) { const u = px - o.x, v = py - o.y, co = Math.cos(-o.r), si = Math.sin(-o.r), q = u * co - v * si, t = u * si + v * co; if (Math.abs(q) < o.w / 2 + (o.pad ?? .1) && Math.abs(t) < o.d / 2 + (o.pad ?? .1)) return false; } }
    return true;
  }
  put(kind, x, y, r, o = {}) { const [f, w, d] = ITEMS[kind]; if (!o.force && !o.air && !this.free(x, y, o.fw || w, o.fd || d, r, o.m)) return null; const it = { kind, x, y, r, w, d, ...o }; this.items.push(it); return it; }
  layout(set) {
    const g = this.group, U = g.units, z = g.z; this.items = []; this.seats = []; this.set = set;
    // keep doorways clear
    this.keep = this.app.plan.doors.filter(d => d.lv === g.lv && Math.abs(d.z - z) < .1).map(d => { const w = Math.hypot(d.b[0] - d.a[0], d.b[1] - d.a[1]); return [(d.a[0] + d.b[0]) / 2, (d.a[1] + d.b[1]) / 2, w > 1.2 ? 1.6 : .85]; });
    if (set === 'empty') return;
    const b = g.box, front = U[0].front, E = front === 'E', H = Math.PI / 2;
    const wall = (kind, n, sides, pad) => { let c = 0; for (const [ax, at, face] of sides) { const [, w, d] = ITEMS[kind]; const lo = ax === 'x' ? b.min.x : b.min.z, hi = ax === 'x' ? b.max.x : b.max.z; for (let s = lo + w / 2 + .1; s < hi - w / 2 && c < n; s += .2) { const o = d / 2 + .07, p = ax === 'x' ? [s, at + (face > 0 ? o : -o), face > 0 ? 0 : Math.PI] : [at + (face > 0 ? o : -o), s, face > 0 ? -H : H]; if (this.put(kind, ...p, { pad, m: .05 })) { c++; s += w; } } } return c; };
    // walls of every unit in the group, back wall first
    const W = []; for (const u of U) { const q = u.poly, xs = q.map(p => p[0]), ys = q.map(p => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys); if (E) W.push(['y', x0, 1], ['x', y0, 1], ['x', y1, -1]); else W.push(['x', y0 + .05, 1], ['x', y0 + .4, 1], ['x', y0 + .85, 1], ['x', y0 + 1.3, 1], ['x', y0 + 1.8, 1], ['y', x0, 1], ['y', x1 - .25, -1]); }
    const big = g.area > 60;
    if (set === 'cafe') {
      const back = E ? [['y', b.min.x + .95, 1], ['y', b.min.x + 3.6, 1]] : [['x', b.min.z + 1.6, 1], ['x', b.min.z + 2.4, 1], ['x', b.min.z + 3.7, 1]]; const n = wall('counter', big ? 2 : 1, back, .6); wall('shelf', big ? 2 : 1, W, .15);
      for (const it of this.items.filter(i => i.kind === 'counter')) for (const k of [-.6, .6]) this.put('pendant', it.x + Math.cos(it.r) * k, it.y + Math.sin(it.r) * k, 0, { air: 1, lift: 2.05 });
      wall('tall', 2, W, .1);
      for (let x = b.min.x + .8; x < b.max.x; x += .25) for (let y = b.min.z + 1.05; y < b.max.z; y += .25) { const t = this.put('cafe', x, y, E ? 0 : H, { pad: .42, m: .2 }); if (t) { const c = Math.cos(t.r), s = Math.sin(t.r); for (const k of [-1, 1]) this.seats.push({ x: x - s * .60 * k, y: y + c * .60 * k, f: Math.atan2(-(-s * k), -(c * k)), h: .0 }); } }
    } else if (set === 'shop') {
      const near = E ? [['y', b.max.x - 2.4, -1], ['y', b.max.x - 3.2, -1]] : [['x', b.max.z - 2.2, -1], ['x', b.max.z - 3, -1]]; wall('counter', 1, near, .7); wall('shelf', big ? 5 : 2, W, .75); wall('oak', big ? 6 : 3, W, .75);
      for (let x = b.min.x + 1.6; x < b.max.x - 1.2; x += .2) for (let y = b.min.z + 1.1; y < b.max.z - .9; y += .2) this.put('gondola', x, y, E ? 0 : H, { pad: 0, fw: 1.27, fd: 2.4, m: .1 });
    } else if (set === 'office') {
      wall('cabinet', 1, W, .5); wall('oak', big ? 3 : 1, W, .4); const s = E ? [b.max.x - 2.9, b.max.z - 1.0] : [b.min.x + 1.8, b.max.z - 3]; wall('sofa', 1, W, .8); wall('tall', 2, W, .1);
      for (let x = b.min.x + 1; x < b.max.x - .8; x += .25) for (let y = b.min.z + 1; y < b.max.z - .8; y += .25) { const t = this.put('desk', x, y, 0, { pad: .4, fd: 1.9, m: .12 }); if (t) { this.put('office', x, y - .62, Math.PI, { force: 1, pad: .3 }); this.seats.push({ x, y: y - .60, f: 0, h: 0 }); } }
    } else if (set === 'gym') {
      for (let y = b.min.z + 2.6; y < b.max.z - 1; y += .15) this.put('treadmill', b.max.x - 1.25, y, 0, { pad: .16, m: .1 }); wall('dumbbells', big ? 3 : 1, W, .7);
      let k = 0; for (let y = b.min.z + 1.5; y < b.max.z - 1.2; y += .2) for (const x of [b.min.x + 1.6, b.min.x + 4]) if (this.put(k % 3 === 1 ? 'rack' : 'bench', x, y, 0, { pad: .3, m: .15 })) k++; wall('tall', 2, W, .1);
    }
  }
  // spreads people through the free floor area; people sit first when there are chairs
  crowd(n) {
    const want = [], seed = i => { const v = Math.sin(i * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); }, b = this.group.box; const seats = [...(this.seats || [])]; this.keep ||= [];
    const kept = this.keep; this.keep = [];
    let tries = 0, i = 0; const pts = this.pinned ? [...this.pinned] : [];
    for (const p of pts) want.push(p);
    while (want.length < n && tries < 4000) {
      if (seats.length && want.length % 3 !== 2) { const s = seats.splice(Math.floor(seed(want.length + 5) * seats.length), 1)[0]; want.push({ x: s.x, y: s.y, f: s.f, m: 8 + want.length % 4, sit: 1, h: s.h }); continue; }
      tries++; const x = b.min.x + seed(tries * 2 + 1) * (b.max.x - b.min.x), y = b.min.z + seed(tries * 2 + 2) * (b.max.z - b.min.z), gap = tries < 1500 ? 1.15 : tries < 3000 ? .8 : .6;
      if (!this.free(x, y, .5, .5, 0, .22) || (this.group.entry && Math.hypot(this.group.entry[0] - x, this.group.entry[1] - y) < 2.2) || (this.app.mode === 'walk' && Math.abs(this.app.p.z - this.group.z) < 1 && Math.hypot(this.app.p.x - x, this.app.p.y - y) < 1.5) || want.some(q => Math.hypot(q.x - x, q.y - y) < gap)) continue;
      const pal = want.find(q => !q.sit && !q.pal && Math.hypot(q.x - x, q.y - y) < 2.2); const p = { x, y, f: seed(tries + 50) * 6.28, m: [1, 0, 4, 5, 7, 2, 3, 6][i++ % 8] }; if (pal) { p.f = Math.atan2(pal.x - x, pal.y - y); pal.f = p.f + Math.PI; p.pal = pal.pal = 1; } want.push(p);
    }
    this.keep = kept; this.people = want; return want.length;
  }
  async build() {
    const token = this.token = {}; const e = this.app.engine, z = this.group.z, probe = e.probe('u:' + this.group.key, this.group.eye); const by = {};
    for (const it of this.items) (by['props/' + ITEMS[it.kind][0]] ||= []).push({ x: it.x, y: it.y, r: -it.r, h: it.lift || 0 });
    for (const p of this.people) (by['people/p' + p.m] ||= []).push({ x: p.x, y: p.y, r: p.f, h: p.sit ? p.h : 0 });
    for (const k in by) by[k].person = k.startsWith('people'); const L = await Promise.all(Object.entries(by).map(async ([f, at]) => [await model(f + '.glb'), at])); if (token !== this.token) return; this.clearMeshes();
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0), P = new THREE.Vector3(), one = new THREE.Vector3(1, 1, 1);
    for (const [parts, at] of L) for (const { geometry, material } of parts) { const m = new THREE.InstancedMesh(geometry, e.dynMaterial(material, probe, at.person ? 1.6 : 1.35, [at.person ? .15 : .05, 0, 0]), at.length); m.castShadow = m.receiveShadow = true; e.shadowDirty = true; at.forEach((a, i) => m.setMatrixAt(i, M.compose(P.set(a.x, z + a.h + .002, a.y), Q.setFromAxisAngle(Y, a.r), one))); m.frustumCulled = false; this.root.add(m); }
    const sh = [...this.items.filter(i => !i.air).map(i => [i.x, i.y, -i.r, i.w * 1.28 + .12, i.d * 1.28 + .12]), ...this.people.map(p => p.sit ? [p.x, p.y, p.f, .6, .8] : [p.x, p.y, p.f, .78, .62])];
    if (sh.length) { const g = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2), m = new THREE.InstancedMesh(g, new THREE.MeshBasicMaterial({ map: blobTexture(), transparent: true, opacity: .5, color: 0x0a0806, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }), sh.length); sh.forEach((a, i) => m.setMatrixAt(i, M.compose(P.set(a[0], z + .006, a[1]), Q.setFromAxisAngle(Y, a[2]), new THREE.Vector3(a[3], 1, a[4])))); m.frustumCulled = false; m.renderOrder = 1; this.root.add(m); }
    // walkers cannot pass through furniture
    this.blocks = this.items.filter(i => !i.air).map(i => { const c = Math.cos(i.r), s = Math.sin(i.r), p = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => { const u = a * i.w / 2 * .92, v = b * i.d / 2 * .92; return [i.x + u * c - v * s, i.y + u * s + v * c]; }); return { p, z: [z, z + 1.2], b: [Math.min(...p.map(q => q[0])), Math.min(...p.map(q => q[1])), Math.max(...p.map(q => q[0])), Math.max(...p.map(q => q[1]))] }; }); this.app.refreshBlocks(); e.touch();
  }
  clearMeshes() { this.app.engine.shadowDirty = true; for (const m of [...this.root.children]) { this.root.remove(m); m.material.dispose(); m.dispose?.(); } }
  dispose() { this.token = null; this.clearMeshes(); this.app.engine.scene.remove(this.root); }
}
