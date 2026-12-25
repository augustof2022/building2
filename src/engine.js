// Scene loading, baked-light materials, reflections and sky.
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

export const LEVELS = ['B2', 'B1', 'S', 'G', 'L2', 'L3', 'R'];
const BASE = 'assets/';
const gltf = new GLTFLoader(); gltf.setMeshoptDecoder(MeshoptDecoder);
const texLoader = new THREE.TextureLoader();
export const loadGLB = u => gltf.loadAsync(BASE + u);

// texture, roughness, metalness, normal strength
const LOOK = {
  paint: ['paint', .92, 0, .5], ceiling: [null, .95], extwhite: ['paint', .85, 0, .8], extgrey: ['paint', .8, 0, .8], white: ['paint', .8, 0, .5], cap: [null, 1], fascia: [null, .42, .1],
  brick: ['brick', .88, 0, 1.2], soffit: ['boards', .5, 0, .9], tile: ['tile', .17, 0, .35], walktile: ['walktile', .42, 0, .5], steptile: ['walktile', .5, 0, .5], wctile: ['wctile', .3, 0, .5], wcwall: ['wcwall', .16, 0, .5],
  gymfloor: ['rubber', .78, 0, .5], oakfloor: ['herring', .38, 0, .7], pave: ['pave', .72, 0, .7], pavement: ['pave', .8, 0, .7], asphalt: ['asphalt', .86, 0, 1], concrete: ['concrete', .85, 0, .8], rampconc: ['concrete', .8, 0, .8],
  concfloor: ['concrete', .36, 0, .5], conclight: ['concrete', .9, 0, .6], concpaint: ['paint', .7, 0, .6], planter: ['paint', .7, 0, .8], soil: ['asphalt', 1, 0, 1], roofdeck: ['concrete', .9, 0, .6], metalroof: [null, .45, .5], roofrib: [null, .45, .5],
  line: [null, .7], grass: ['grass', 1], maroon: ['paint', .85, 0, 1], ctx1: ['paint', .9], ctx2: ['paint', .9],
  frame: [null, .38, .3], black: [null, .4, .3], corten: [null, .62, .2], ceramic: [null, .08], chrome: [null, .12, 1], counter: [null, .15], cabinet: [null, .5], mirror: [null, .02, 1], dark: [null, .6], grille: [null, .6], trim: [null, .5], woodframe: [null, .45], steel: [null, .35, .6], yellow: [null, .5], red: [null, .35]
};

export class Engine {
  constructor(canvas) {
    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
    r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1; r.outputColorSpace = THREE.SRGBColorSpace;
    this.scene = new THREE.Scene(); this.camera = new THREE.PerspectiveCamera(50, 1, .06, 400);
    this.levels = {}; this.time = 'eve'; this.open = new Set(); this.mats = new Map(); this.tex = {}; this.lm = {}; this.probes = new Map(); this.dirty = true;
    this.uBoxMin = { value: new THREE.Vector3() }; this.uBoxMax = { value: new THREE.Vector3() }; this.uBoxOn = { value: 0 }; this.uBoxC = { value: new THREE.Vector3() }; this.uTime = { value: 1 };
    this.pmrem = new THREE.PMREMGenerator(r); this.anis = Math.min(8, r.capabilities.getMaxAnisotropy());
    this.phone = matchMedia('(pointer:coarse)').matches; this.pr = Math.min(devicePixelRatio || 1, 2); r.setPixelRatio(this.pr);
    this.buildSky();
    this.sun = new THREE.DirectionalLight(0xfff0d8, 0); this.sun.position.set(.74, .80, .50).multiplyScalar(50); this.scene.add(this.sun);
  }
  async init() {
    const [plan, info] = await Promise.all([fetch(BASE + 'model/plan.json').then(r => r.json()), fetch(BASE + 'tex/textures.json').then(r => r.json())]);
    this.plan = plan; this.info = info; return plan;
  }
  // ------------------------------------------------------------ textures and materials
  texture(name, srgb) {
    const k = name + (srgb ? '' : '_n'); if (this.tex[k]) return this.tex[k];
    const t = texLoader.load(`${BASE}tex/${k}.webp`, () => this.touch()); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = this.anis; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return this.tex[k] = t;
  }
  lightmap(lv, open) {
    const k = lv + (open ? '-open' : ''); let t = this.lm[k];
    if (!t) { t = this.lm[k] = new THREE.Texture(); t.colorSpace = THREE.SRGBColorSpace; t.flipY = false; t.channel = 1; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = Math.min(4, this.anis); t.key = k; t.ready = this.fillLightmap(t); }
    return t;
  }
  async fillLightmap(t) {
    const want = this.time, im = new Image(); im.src = `${BASE}model/lm_${t.key}_${want}.webp`; await im.decode();
    if (want !== this.time) return; t.image = im; t.needsUpdate = true; this.touch();
  }
  // Shared shader patch: light comes from the bake, reflections from the local probe.
  patch(m, kind) {
    m.onBeforeCompile = s => {
      Object.assign(s.uniforms, { uBoxMin: this.uBoxMin, uBoxMax: this.uBoxMax, uBoxOn: this.uBoxOn, uBoxC: this.uBoxC, uTime: this.uTime });
      const vtx = kind === 'vx';
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP;${vtx ? 'attribute vec4 lday; attribute vec4 leve; uniform float uTime; varying vec3 vLit;' : ''}`)
        .replace('#include <project_vertex>', `#include <project_vertex>\nvec4 wpp = vec4(transformed,1.);\n#ifdef USE_INSTANCING\nwpp = instanceMatrix*wpp;\n#endif\nvWP=(modelMatrix*wpp).xyz;${vtx ? 'vLit=mix(lday.rgb,leve.rgb,uTime);' : ''}`);
      const box = `if(uBoxOn>.5 && all(greaterThan(vWP,uBoxMin-.35)) && all(lessThan(vWP,uBoxMax+.35))){ vec3 a=(uBoxMax-vWP)/reflectVec, b=(uBoxMin-vWP)/reflectVec; vec3 f=max(a,b); float d=max(min(min(f.x,f.y),f.z),0.); reflectVec=normalize(vWP+reflectVec*d-uBoxC);} vec4 envMapColor`;
      const env = THREE.ShaderChunk.envmap_physical_pars_fragment.replace(/vec4 envMapColor = textureCubeUV\( envMap, envMapRotation \* reflectVec/, box + ' = textureCubeUV( envMap, envMapRotation * reflectVec');
      let f = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP; uniform vec3 uBoxMin,uBoxMax,uBoxC; uniform float uBoxOn;${vtx ? 'varying vec3 vLit;' : ''}`).replace('#include <envmap_physical_pars_fragment>', env);
      if (kind !== 'dyn') {
        const src = kind === 'lm' ? 'irradiance += texture2D(lightMap,vLightMapUv).rgb*lightMapIntensity;' : kind === 'vx' ? `irradiance += vLit*vLit*${(this.plan.range * Math.PI).toFixed(3)};` : '';
        f = f.replace('#include <lights_fragment_begin>', `vec3 geometryPosition=-vViewPosition; vec3 geometryNormal=normal; vec3 geometryViewDir=normalize(vViewPosition); vec3 geometryClearcoatNormal=vec3(0.);
          vec3 iblIrradiance=vec3(0.); vec3 irradiance=vec3(0.); vec3 radiance=vec3(0.); vec3 clearcoatRadiance=vec3(0.);`)
          .replace('#include <lights_fragment_maps>', `${src}
          #ifdef USE_ENVMAP
          float so=clamp(dot(irradiance,vec3(.1,.22,.03))*2.2,0.,1.); radiance += getIBLRadiance(geometryViewDir,geometryNormal,material.roughness)*so;
          #endif`);
      } else f = f.replace('#include <lights_fragment_begin>', `vec3 geometryPosition=-vViewPosition; vec3 geometryNormal=normal; vec3 geometryViewDir=normalize(vViewPosition); vec3 geometryClearcoatNormal=vec3(0.);
          vec3 iblIrradiance=vec3(0.); vec3 irradiance=vec3(0.); vec3 radiance=vec3(0.); vec3 clearcoatRadiance=vec3(0.);`);
      s.fragmentShader = f;
    };
    m.customProgramCacheKey = () => 'b2' + kind; return m;
  }
  material(name, kind, lv, open) {
    const k = [name, kind, kind === 'lm' ? lv : '', open ? 1 : 0].join('|'); let m = this.mats.get(k); if (m) return m;
    if (name === 'lamp') { m = new THREE.MeshBasicMaterial({ color: new THREE.Color(3.2, 2.7, 2.1), side: 2 }); this.mats.set(k, m); return m; }
    if (name === 'cap') { m = new THREE.MeshBasicMaterial({ color: 0x23272c }); this.mats.set(k, m); return m; }
    const [tx, ro = .8, me = 0, ns = 0] = LOOK[name] || [null, .8], c = this.plan.mats[name] || [.5, .5, .5];
    m = new THREE.MeshStandardMaterial({ roughness: ro, metalness: me, color: new THREE.Color(...c) }); m.name = name;
    if (tx) { const mean = this.info[tx].mean; m.map = this.texture(tx, true); m.color.setRGB(...c.map((v, i) => v / mean[i])); if (this.info[tx].n && ns) { m.normalMap = this.texture(tx, false); m.normalScale.set(ns, ns); } }
    if (kind === 'lm') { m.lightMap = this.lightmap(lv, open); m.lightMapIntensity = this.plan.range * Math.PI; }
    if (kind === 'vx') m.side = THREE.DoubleSide;
    if (['line', 'soffit', 'fascia'].includes(name)) { m.polygonOffset = true; m.polygonOffsetFactor = name === 'line' ? -3 : -1; m.polygonOffsetUnits = name === 'line' ? -40 : -1; }
    this.patch(m, kind); this.mats.set(k, m); return m;
  }
  glassMaterial() {
    if (this.glass) return this.glass;
    const m = this.glass = new THREE.MeshStandardMaterial({ color: 0x000000, roughness: .02, metalness: 0, transparent: true, side: 2, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor }); m.name = 'glass'; this.patch(m, 'glass');
    const o = m.onBeforeCompile; m.onBeforeCompile = s => { o(s); s.fragmentShader = s.fragmentShader.replace(/float so=[^;]+;/, 'float so=.8;').replace('#include <opaque_fragment>', 'float fr=pow(1.-abs(dot(normalize(normal),normalize(vViewPosition))),4.); gl_FragColor=vec4(outgoingLight+vec3(.004,.006,.006), .07+fr*.5);'); }; m.customProgramCacheKey = () => 'b2glass'; return m;
  }
  // model materials (furniture, people, cars): lit by the probe of the room they stand in
  dynMaterial(src, probe, gain = 1.5) {
    const m = src.clone(); m.envMap = probe; m.envMapIntensity = gain; if (m.map) m.map.anisotropy = 4;
    this.patch(m, 'dynp'); m.onBeforeCompile = (o => s => { o(s); s.fragmentShader = s.fragmentShader.replace(/float so=[^;]+; radiance \+=/, 'irradiance+=getIBLIrradiance(geometryNormal)*(.8+.2*normalize(inverseTransformDirection(geometryNormal,viewMatrix)).y); radiance +=').replace('material.roughness)*so', 'material.roughness)*.8'); })(m.onBeforeCompile); m.customProgramCacheKey = () => 'b2dynp';
    return m;
  }
  // ------------------------------------------------------------ level geometry
  async loadLevel(lv) {
    if (this.levels[lv]) return this.levels[lv].ready;
    const g = new THREE.Group(); g.name = lv; const L = this.levels[lv] = { group: g, nodes: [] };
    L.ready = (async () => {
      const d = await loadGLB(`model/${lv}.glb`); d.scene.updateMatrixWorld(true); const ms = []; d.scene.traverse(o => o.isMesh && ms.push(o));
      for (const o of ms) {
        let nm = o.name, p = o; while (!/\//.test(p.userData.name || p.name) && p.parent) p = p.parent; nm = p.userData.name || p.name;
        const [kind, , grp, own] = nm.split('/'), mat = o.material.name, ge = o.geometry;
        if (kind === 'vx') { ge.setAttribute('lday', ge.attributes.color); ge.setAttribute('leve', ge.attributes.color_1); ge.deleteAttribute('color'); ge.deleteAttribute('color_1'); }
        const m = new THREE.Mesh(ge, kind === 'gl' ? this.glassMaterial() : this.material(mat, kind, lv, false)); m.matrixAutoUpdate = false; m.matrix.copy(o.matrixWorld); m.matrixWorldNeedsUpdate = true;
        if (kind === 'gl') m.renderOrder = 5; m.userData = { kind, grp, own, mat, lv }; if (grp.startsWith('strip:')) m.visible = false; g.add(m); L.nodes.push(m);
      }
      await this.lightmap(lv, false).ready; this.scene.add(g); this.applyPartitions(); this.touch();
    })();
    return L.ready;
  }
  // openIds: partition ids that are removed; openUnits: units that lost at least one wall
  setPartitions(openIds, openUnits) { this.open = openIds; this.openUnits = openUnits; this.applyPartitions(); this.clearProbes(true); }
  applyPartitions() {
    for (const lv in this.levels) for (const n of this.levels[lv].nodes) {
      const { grp, own, kind, mat } = n.userData;
      if (grp.startsWith('part:')) n.userData.off = this.open.has(grp.slice(5)); else if (grp.startsWith('strip:')) n.userData.off = !this.open.has(grp.slice(6));
      if (kind === 'lm') { const o = grp.startsWith('strip:') || (own && this.openUnits?.has(own)); const m = this.material(mat, 'lm', lv, !!o && !n.userData.off); if (n.material !== m) n.material = m; }
    }
    this.showLevels();
  }
  // cut: level whose ceiling is lifted, everything above is hidden. null shows the whole building
  showLevels(cut = this.cut, hidden = this.hidden || []) {
    this.cut = cut; this.hidden = hidden; const order = { B2: 0, B1: 1, S: 2, G: 2, L2: 3, L3: 4, R: 5 };
    for (const lv in this.levels) {
      const L = this.levels[lv]; let v = !hidden.includes(lv); if (cut) v = v && (order[lv] <= order[cut]) && !(order[cut] < 2 && order[lv] > order[cut]);
      if (cut && order[cut] < 2) v = lv === cut; L.group.visible = v;
      for (const n of L.nodes) n.visible = !n.userData.off && !(cut === lv && n.userData.grp === 'ceil') && !(cut && (n.userData.grp === 'ctx' || n.userData.mat === 'grass'));
    }
    if (this.far) this.far.visible = !cut && !!this.levels.S?.group.visible; this.touch();
  }
  async setTime(t) {
    if (t === this.time) return; this.time = t; await Promise.all(Object.values(this.lm).map(x => x.ready = this.fillLightmap(x))); this.uTime.value = t === 'eve' ? 1 : 0; this.applySky(); this.clearProbes(); this.touch();
  }
  // ------------------------------------------------------------ reflections
  clearProbes(roomsOnly) { for (const [k, p] of this.probes) if (!roomsOnly || k !== 'out') { this.retired = [...(this.retired || []), p.rt]; this.probes.delete(k); } }
  probe(key, pos) {
    let p = this.probes.get(key); if (p) return p.tex;
    const size = this.phone ? 128 : 256, r = this.renderer; if (!this.cubeRT || this.cubeRT.width !== size) { this.cubeRT = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType, generateMipmaps: false }); this.cube = new THREE.CubeCamera(.08, 300, this.cubeRT); }
    const { cut, hidden } = this, vis = new Map(); this.showLevels(null, []); this.scene.traverse(o => { if (o.userData.noProbe) { vis.set(o, o.visible); o.visible = false; } });
    const tm = r.toneMapping, on = this.uBoxOn.value; r.toneMapping = THREE.NoToneMapping; this.uBoxOn.value = 0; this.cube.position.copy(pos); this.cube.update(r, this.scene); r.toneMapping = tm; this.uBoxOn.value = on;
    vis.forEach((v, o) => o.visible = v); this.showLevels(cut, hidden);
    const rt = this.pmrem.fromCubemap(this.cubeRT.texture); this.probes.set(key, { rt, tex: rt.texture }); return rt.texture;
  }
  useProbe(tex, box, c) {
    this.scene.environment = tex; if (box) { this.uBoxOn.value = 1; this.uBoxMin.value.copy(box.min); this.uBoxMax.value.copy(box.max); this.uBoxC.value.copy(c); } else this.uBoxOn.value = 0; this.touch();
  }
  // ------------------------------------------------------------ sky
  buildSky() {
    const u = this.skyU = { eve: { value: 1 }, sun: { value: new THREE.Vector3(.74, .80, .50).normalize() } };
    const m = new THREE.ShaderMaterial({ uniforms: u, side: THREE.BackSide, depthWrite: false, vertexShader: 'varying vec3 d; void main(){ d=position; vec4 p=projectionMatrix*mat4(mat3(modelViewMatrix))*vec4(position,1.); gl_Position=p.xyww; }',
      fragmentShader: `varying vec3 d; uniform float eve; uniform vec3 sun;
        float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);} float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
        float fb(vec2 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*n(p);p=p*2.03+7.1;a*=.5;}return s;}
        void main(){ vec3 v=normalize(d); float y=max(v.y,0.); vec3 day=mix(vec3(.72,.83,.95),vec3(.16,.36,.78),pow(y,.55)); float s=max(dot(v,sun),0.); day+=vec3(1.,.9,.7)*(pow(s,350.)*6.+pow(s,8.)*.16);
          vec2 q=v.xz/(y+.16)*1.1; float c=smoothstep(.5,.82,fb(q+3.))*smoothstep(.02,.22,y); day=mix(day,vec3(.98,.98,1.)*(.86+.3*fb(q*2.)),c*.75);
          vec3 ev=mix(vec3(.17,.25,.44),vec3(.012,.045,.19),pow(y,.42)); ev+=vec3(.36,.17,.08)*pow(1.-y,14.)*(.35+.65*max(dot(normalize(v.xz),vec2(-.8,-.55)),0.)); ev=mix(ev,ev*1.35+vec3(.012,.012,.02),c*.3);
          vec3 col=mix(day,ev,eve); if(v.y<0.) col=mix(col,mix(vec3(.38,.38,.36),vec3(.035,.04,.055),eve),smoothstep(0.,-.12,v.y)); gl_FragColor=vec4(col,1.);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }` });
    const s = new THREE.Mesh(new THREE.SphereGeometry(100, 32, 20), m); s.frustumCulled = false; s.renderOrder = -10; this.scene.add(s); this.sky = s;
    // plain ground that carries on past the modelled neighbourhood
    const sh = new THREE.Shape([[-400, -400], [400, -400], [400, 400], [-400, 400]].map(p => new THREE.Vector2(...p))); sh.holes.push(new THREE.Path([[-59, 39], [79, 39], [79, -60], [-59, -60]].map(p => new THREE.Vector2(...p))));
    this.far = new THREE.Mesh(new THREE.ShapeGeometry(sh).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0xffffff })); this.far.position.y = -.13; this.scene.add(this.far);
  }
  applySky() { this.skyU.eve.value = this.time === 'eve' ? 1 : 0; this.sun.intensity = this.time === 'eve' ? 0 : 4.6; this.far.material.color.setRGB(...(this.time === 'eve' ? [.028, .036, .052] : [.36, .37, .34])); }
  touch() { this.dirty = true; }
  resize(w, h) { this.renderer.setPixelRatio(this.pr); this.renderer.setSize(w, h, false); this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); this.touch(); }
  render() { if (this.retired) { this.retired.forEach(r => r.dispose()); this.retired = null; } this.renderer.render(this.scene, this.camera); }
}

// Collapses a loaded model into one geometry per material so it can be instanced.
export function flatten(scene) {
  scene.updateMatrixWorld(true); const by = new Map();
  scene.traverse(o => { if (!o.isMesh) return; let g = o.geometry.clone(); const keep = ['position', 'normal', 'uv']; Object.keys(g.attributes).forEach(k => keep.includes(k) || g.deleteAttribute(k));
    for (const k of Object.keys(g.attributes)) { const a = g.attributes[k], n = new Float32Array(a.count * a.itemSize); for (let i = 0; i < a.count; i++) for (let j = 0; j < a.itemSize; j++) n[i * a.itemSize + j] = a.getComponent(i, j); g.setAttribute(k, new THREE.BufferAttribute(n, a.itemSize)); }
    g.applyMatrix4(o.matrixWorld); const l = by.get(o.material) || []; l.push(g); if (o.material.vertexColors) { o.material.vertexColors = false; o.material.needsUpdate = true; } by.set(o.material, l); });
  return [...by].map(([material, l]) => { const uv = l.every(g => g.attributes.uv); if (!uv) l.forEach(g => g.deleteAttribute('uv')); return { material, geometry: l.length > 1 ? mergeGeometries(l) : l[0] }; });
}
