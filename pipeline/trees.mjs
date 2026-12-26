// Trees and shrubs from ez-tree presets (MIT), sized in metres, inner leaves shaded, leaf normals puffed outwards.
// node trees.mjs <ez-tree package folder> <out folder>      (bundle first: esbuild --bundle --platform=node --external:sharp --external:@gltf-transform/*)
import { Tree } from 'EZ/tree.js';
import { Document, NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import sharp from 'sharp';
const [, , PK, OUT] = process.argv, io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const leafTint = { ash: [.86, 1.0, .74], oak: [.80, .95, .66], aspen: [.86, .98, .7] };
async function make(name, preset, height, tweak) {
  const t = new Tree(); const { loadPreset } = await import('EZ/presets/index.js'); const j = structuredClone(loadPreset(preset)); tweak?.(j); t.options.copy(j); t.generate();
  const B = t.branches, L = t.leaves; let top = 0, cx = 0, cz = 0, cy = 0; const nL = L.verts.length / 3; for (let i = 0; i < nL; i++) { top = Math.max(top, L.verts[i * 3 + 1]); cx += L.verts[i * 3] / nL; cy += L.verts[i * 3 + 1] / nL; cz += L.verts[i * 3 + 2] / nL; } const k = height / top, d = new Document(), buf = d.createBuffer(), ms = d.createMesh(name);
  const R = [0, 1, 2].map(a => { let m = 0; for (let i = 0; i < nL; i++) m += (L.verts[i * 3 + a] - [cx, cy, cz][a]) ** 2; return Math.sqrt(m / nL) * 1.75; });
  const tex = async (n, file, size, tint) => { let s = sharp(`${PK}/src/lib/assets/${file}`).resize(size, size); if (tint) s = s.ensureAlpha().linear([...tint, 1], [0, 0, 0, 0]); return d.createTexture(n).setMimeType('image/png').setImage(await s.png().toBuffer()); };
  const add = async (g, n, leaf) => { const N = g.verts.length / 3, P = new Float32Array(g.verts).map(v => v * k), Q = new Float32Array(g.normals), C = new Float32Array(N * 3).fill(1);
    if (leaf) for (let i = 0; i < N; i++) { const v = [0, 1, 2].map(a => (g.verts[i * 3 + a] - [cx, cy, cz][a]) / R[a]), r = Math.hypot(...v) || 1, l = Math.hypot(...v), m = [0, 1, 2].map(a => .75 * v[a] / r + .35 * Q[i * 3 + a] + (a === 1 ? .22 : 0)), q = Math.hypot(...m) || 1; for (let a = 0; a < 3; a++) Q[i * 3 + a] = m[a] / q; const s = Math.min(1, .34 + .62 * l ** 1.5) * (.86 + .14 * Math.max(0, v[1])); C.fill(s, i * 3, i * 3 + 3); }
    const uv = new Float32Array(g.uvs); if (!leaf) for (let i = 0; i < uv.length; i += 2) uv[i + 1] *= .25;
    const m = d.createMaterial(n).setRoughnessFactor(leaf ? .55 : .95).setMetallicFactor(0); if (leaf) m.setBaseColorTexture(await tex('leaf', `leaves/${j.leaves.type}_color.png`, 512, leafTint[j.leaves.type])).setAlphaMode('MASK').setAlphaCutoff(.4).setDoubleSided(true); else m.setBaseColorTexture(await tex('bark', `bark/${j.bark.type}_color_1k.jpg`, 512)).setNormalTexture(await tex('barkn', `bark/${j.bark.type}_normal_1k.jpg`, 512));
    const at = (a, y) => d.createAccessor().setArray(a).setType(y).setBuffer(buf), p = d.createPrimitive().setIndices(at(new Uint32Array(g.indices), 'SCALAR')).setAttribute('POSITION', at(P, 'VEC3')).setAttribute('NORMAL', at(Q, 'VEC3')).setAttribute('TEXCOORD_0', at(uv, 'VEC2')).setMaterial(m); if (leaf) p.setAttribute('COLOR_0', at(C, 'VEC3')); ms.addPrimitive(p); return g.indices.length / 3; };
  const a = await add(B, 'bark', 0), b = await add(L, 'leaf', 1); d.createScene().addChild(d.createNode(name).setMesh(ms)); await io.write(`${OUT}/${name}.glb`, d); console.log(name, 'bark', a, 'leaves', b, 'spread', R.map(v => +(v * k).toFixed(2)), 'crown', +(cy * k).toFixed(2));
}
await make('tree', 'Ash Medium', 6.1, j => { j.leaves.count = 20; j.leaves.size = 3.1; j.branch.children[0] = 9; j.branch.segments = { 0: 10, 1: 5, 2: 3, 3: 3 }; j.branch.sections = { 0: 10, 1: 6, 2: 4, 3: 2 }; j.branch.length[0] = 38; });
await make('tree2', 'Oak Medium', 6.4, j => { j.leaves.count = Math.round(j.leaves.count * 1.25); j.branch.segments = { 0: 10, 1: 5, 2: 3, 3: 3 }; j.branch.sections = { 0: 10, 1: 6, 2: 4, 3: 2 }; });
await make('shrub', 'Bush 1', 1.5, j => { });
