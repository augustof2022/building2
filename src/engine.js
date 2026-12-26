// Scene loading, baked-light materials, reflections and sky.
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { Post } from './post.js';
import { View } from './view.js';

export const LEVELS = ['B2', 'B1', 'S', 'G', 'L2', 'L3', 'R'];
const BASE = 'assets/';
const gltf = new GLTFLoader(); gltf.setMeshoptDecoder(MeshoptDecoder);
const texLoader = new THREE.TextureLoader();
export const loadGLB = u => gltf.loadAsync(BASE + u);

// texture, roughness, metalness, normal strength, close-up grain [kind, metres per repeat, relief, shade, large-scale mottling], outdoor wear
const G = { conc: ['conc', .55, .55, .8, .5], pour: ['conc', .7, .4, .7, .55], stone: ['conc', .3, .08, .25, .12], pl: ['paint', .5, .5, 1, .35], wall: ['paint', .34, .30, .5, .10], fine: ['paint', .3, .2, .4, .08], wood: ['wood', .45, .35, .8, .3], metal: ['metal', .5, .16, 1, .5], dull: ['conc', .22, .12, .3, .2] };
const LOOK = {
  paint: ['paint', .82, 0, .45, G.wall], ceiling: ['paint', .93, 0, .35, G.fine], extwhite: ['render', .84, 0, .5, G.pl, 1], extgrey: ['render', .8, 0, .28, G.wall, 1], white: ['render', .74, 0, .5, G.wall], cap: [null, 1], fascia: ['panel', .40, .15, .8, G.metal, .4],
  brick: ['brick', .86, 0, 1.25, G.dull, .4], soffit: ['boards', .50, 0, .9, G.wood], tile: ['tile', .15, 0, .5, G.stone], walktile: ['walktile', .42, 0, .8, G.stone], steptile: ['walktile', .5, 0, .8, G.stone], wctile: ['wctile', .3, 0, .6, G.stone], wcwall: ['wcwall', .15, 0, .6],
  gymfloor: ['rubber', .78, 0, .5, G.dull], oakfloor: ['herring', .36, 0, .9, G.wood], pave: ['pave', .80, 0, 1, G.conc, 0], pavement: ['pave', .84, 0, 1, G.conc], asphalt: ['asphalt', .86, 0, 1, G.conc], concrete: ['concrete', .84, 0, 1, G.pour, .7], rampconc: ['trowel', .78, 0, .9, G.conc],
  concfloor: ['trowel', .38, 0, .7, G.pour], conclight: ['concrete', .88, 0, .8, G.pour], concpaint: ['paint', .7, 0, .6, G.wall], planter: ['concrete', .72, 0, .8, G.pour, .5], soil: ['asphalt', 1, 0, 1, G.conc], roofdeck: ['trowel', .9, 0, .8, G.conc], metalroof: ['panel', .42, .5, .5, G.metal, .3], roofrib: [null, .45, .5, 0, G.metal],
  line: [null, .75, 0, 0, G.conc], bayline: [null, .8, 0, 0, G.conc], grass: ['grass', 1, 0, .8], maroon: ['render', .85, 0, .5, G.pl, 1], ctx1: ['render', .9, 0, .8, G.pl, 1], ctx2: ['render', .9, 0, .8, G.pl, 1], ctx3: ['render', .9, 0, .8, G.pl, 1], ctxorange: ['render', .85, 0, .8, G.pl, .6], ctxgrey: ['render', .8, 0, .8, G.pl, .6], ctxraw: ['concrete', .9, 0, 1, G.pour, .9], ctxglass: [null, .05, 0], metalcap: [null, .45, .4, 0, G.metal], gired: ['corr', .55, .2, 1], gigreen: ['corr', .55, .2, 1], gigrey: ['corr', .5, .4, 1],
  frame: [null, .36, .35, 0, G.metal], black: [null, .42, .3, 0, G.metal], corten: [null, .58, .12, 0, G.wood], ceramic: [null, .06], chrome: [null, .16, 1, 0, G.metal], counter: [null, .14, 0, 0, G.stone], cabinet: [null, .45, 0, 0, G.wood], mirror: [null, .02, 1], dark: [null, .6], grille: [null, .55, .3, 0, G.metal], trim: [null, .5], woodframe: [null, .45, 0, 0, G.wood], steel: [null, .32, .8, 0, G.metal], yellow: [null, .5, 0, 0, G.metal], red: [null, .35, 0, 0, G.metal], pipe: [null, .4, 0, 0, G.fine], ctxpole: [null, .85, 0, 0, G.conc]
};

export class Engine {
  constructor(canvas, quality) {
    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
    r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1; r.outputColorSpace = THREE.SRGBColorSpace;
    this.scene = new THREE.Scene(); this.camera = new THREE.PerspectiveCamera(50, 1, 1, 5200);
    this.levels = {}; this.night = 1; this.open = new Set(); this.mats = new Map(); this.tex = {}; this.lm = {}; this.probes = new Map(); this.dirty = true;
    this.uBoxMin = { value: new THREE.Vector3() }; this.uBoxMax = { value: new THREE.Vector3() }; this.uBoxOn = { value: 0 }; this.uBoxC = { value: new THREE.Vector3() }; this.uL = { uSky: { value: new THREE.Color() }, uLamp: { value: new THREE.Color() }, uZone: { value: new THREE.Vector3() }, uFrame: { value: 0 }, uShadow: { value: new THREE.Vector4() }, uSunC: { value: new THREE.Color() }, uBounce: { value: new THREE.Vector4() } }; this.uB = { uLamp: { value: new THREE.Color(1, .96, .9) }, uZone: { value: new THREE.Vector3(1, 0, 0) } };
    this.pmrem = new THREE.PMREMGenerator(r); this.anis = Math.min(8, r.capabilities.getMaxAnisotropy());
    this.phone = matchMedia('(pointer:coarse)').matches; this.hq = quality !== 'light'; this.pr = this.maxPR(); r.setPixelRatio(this.pr); this.post = Post.supported(r) ? new Post(r) : null; this.acc = 0;
    this.buildSky();
    // the sun itself is live, so its direction can change; everything it bounces off is baked
    r.shadowMap.enabled = true; r.shadowMap.type = THREE.PCFSoftShadowMap; r.shadowMap.autoUpdate = false;
    const s = this.sun = new THREE.DirectionalLight(0xffffff, 0); s.castShadow = true; s.shadow.mapSize.setScalar(this.hq ? 4096 : 2048); s.shadow.bias = -.00012; s.shadow.normalBias = .03; s.shadow.radius = 1.6; this.scene.add(s, s.target);
  }
  maxPR() { return Math.min(devicePixelRatio || 1, this.hq ? (this.phone ? 1.6 : 2) : 1.25); }
  // High quality: soft sun shadows, finer light, contact shading, bloom and a picture that sharpens while you stand still. Lighter leaves those out.
  async setQuality(q) {
    const hq = q !== 'light'; if (hq === this.hq) return; this.hq = hq; this.pr = this.maxPR(); this.sun.shadow.mapSize.setScalar(hq ? 4096 : 2048); this.sun.shadow.map?.dispose(); this.sun.shadow.map = null;
    const old = [...this.mats.values()], lms = Object.values(this.lm); this.mats.clear(); this.lm = {}; const keys = Object.keys(this.levels); await Promise.all(keys.map(lv => this.lightmap(lv, false).ready)); if (this.open.size) await Promise.all([...new Set(this.plan.parts.filter(p => this.open.has(p.id)).map(p => p.lv))].map(lv => this.lightmap(lv, true).ready));
    for (const lv of keys) for (const n of this.levels[lv].nodes) if (n.userData.kind !== 'gl') n.material = this.material(n.userData.mat, n.userData.kind, lv, false); this.applyPartitions(); old.forEach(m => m.dispose()); lms.forEach(t => { t.light.dispose(); t.sun.dispose(); t.tint.dispose(); });
    this.scene.traverse(o => { if (o.isMesh && o.material.userData.b2) o.material.needsUpdate = true; }); if (!hq) this.post?.free(); this.cubeRT?.dispose(); this.cubeRT = null; this.clearProbes(); this.shadowDirty = true; this.touch();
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
  // Light maps of a level: sky, room, hall and courtyard lights in one picture, sun bounced from four directions in another, and the colour picked up from walls and floors.
  lightmap(lv, open) {
    const k = lv + (open ? '-open' : ''); let t = this.lm[k]; if (t) return t; const hq = this.hq;
    const data = () => { const d = new THREE.DataTexture(new Uint8Array(4), 1, 1); d.channel = 1; d.generateMipmaps = true; d.minFilter = THREE.LinearMipmapLinearFilter; d.magFilter = THREE.LinearFilter; d.anisotropy = Math.min(4, this.anis); return d; };
    t = this.lm[k] = { light: data(), sun: data(), tint: new THREE.Texture() }; Object.assign(t.tint, { flipY: false, channel: 1, minFilter: THREE.LinearMipmapLinearFilter }); const get = async (n, of = k) => { const im = new Image(); im.src = `${BASE}model/lm_${of}_${n}.webp`; await im.decode(); return im; };
    const c = document.createElement('canvas'), x = c.getContext('2d', { willReadFrequently: true });
    const pack = (d, n, list) => { c.width = c.height = n; const out = new Uint8Array(n * n * 4); list.forEach(([im, sx, sy, sn], q) => { if (!im) return; x.drawImage(im, sx, sy, sn, sn, 0, 0, n, n); const p = x.getImageData(0, 0, n, n).data; for (let i = q, j = 0; i < out.length; i += 4, j += 4) out[i] = p[j]; }); d.image = { data: out, width: n, height: n }; d.needsUpdate = true; };
    const have = this.plan.lm[k] || [], shut = this.plan.lm[lv] || []; t.ready = Promise.all([Promise.all(['sky', 'room', 'hall', 'court'].map(n => have.includes(n) ? get(n) : shut.includes(n) ? get(n, lv) : null)).then(L => { const w = L.find(Boolean).width, n = hq ? w : Math.max(512, w / 2); pack(t.light, n, L.map(im => [im, 0, 0, w])); }),
      get('sun').then(im => { const n = im.width / 2; pack(t.sun, n, [0, 1, 2, 3].map(q => [im, q % 2 * n, (q >> 1) * n, n])); }), get('tint').then(im => { t.tint.image = im; t.tint.needsUpdate = true; })]).then(() => { c.width = c.height = 1; this.touch(); });
    return t;
  }
  // Shared shader patch. kind: lm (light from the bake), vx (light per corner), dyn (things that can move, lit by the room around them), glass
  patch(m, kind, { lm, lv, det, wear = 0, leaf = 0, amb } = {}) {
    m.dithering = true; m.userData.b2 = 1; const R = this.plan.range;
    m.onBeforeCompile = s => {
      const hq = this.hq, D = det && this.detail(det[0]), base = lv && lv[0] === 'B'; Object.assign(s.uniforms, { uBoxMin: this.uBoxMin, uBoxMax: this.uBoxMax, uBoxOn: this.uBoxOn, uBoxC: this.uBoxC, ...this.uL }, base ? this.uB : null);
      if (lm) Object.assign(s.uniforms, { lmSun: { value: lm.sun }, lmTint: { value: lm.tint } }); if (D) Object.assign(s.uniforms, { tDet: { value: D } });
      const vx = kind === 'vx', L = kind === 'lm', f3 = v => v.toFixed(4);
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP; varying vec3 vWN;${vx ? 'attribute vec4 lday; attribute vec4 leve; varying vec4 vLa; varying vec4 vLb;' : ''}${L ? 'attribute vec4 _edge; varying vec4 vE;' : ''}`)
        .replace('#include <project_vertex>', `#include <project_vertex>\nvec4 wpp = vec4(transformed,1.); vec3 wnn = objectNormal;\n#ifdef USE_INSTANCING\nwpp = instanceMatrix*wpp; wnn = mat3(instanceMatrix)*wnn;\n#endif\nvWP=(modelMatrix*wpp).xyz; vWN=mat3(modelMatrix)*wnn;${vx ? 'vLa=lday; vLb=leve;' : ''}${L ? 'vE=_edge;' : ''}`);
      const box = `if(uBoxOn>.5 && all(greaterThan(vWP,uBoxMin-.35)) && all(lessThan(vWP,uBoxMax+.35))){ vec3 a=(uBoxMax-vWP)/reflectVec, b=(uBoxMin-vWP)/reflectVec; vec3 f=max(a,b); float d=max(min(min(f.x,f.y),f.z),0.); reflectVec=normalize(vWP+reflectVec*d-uBoxC);} vec4 envMapColor`;
      const env = THREE.ShaderChunk.envmap_physical_pars_fragment.replace(/vec4 envMapColor = textureCubeUV\( envMap, envMapRotation \* reflectVec/, box + ' = textureCubeUV( envMap, envMapRotation * reflectVec');
      const cubic = hq && L ? `vec4 smoothTex(sampler2D t, vec2 uv){ vec2 sz=vec2(textureSize(t,0)); vec2 g=max(abs(dFdx(uv)),abs(dFdy(uv)))*sz; if(max(g.x,g.y)>.8) return texture2D(t,uv);
          uv=uv*sz-.5; vec2 f=fract(uv), i=floor(uv); vec2 w0=(1.-f)*(1.-f)*(1.-f)/6., w1=(4.-6.*f*f+3.*f*f*f)/6., w3=f*f*f/6., w2=1.-w0-w1-w3; vec2 a=w0+w1, b=w2+w3, p=(i-.5+w1/a)/sz, q=(i+1.5+w3/b)/sz;
          return (textureLod(t,vec2(p.x,p.y),0.)*a.x+textureLod(t,vec2(q.x,p.y),0.)*b.x)*a.y+(textureLod(t,vec2(p.x,q.y),0.)*a.x+textureLod(t,vec2(q.x,q.y),0.)*b.x)*b.y; }` : 'vec4 smoothTex(sampler2D t, vec2 uv){ return texture2D(t,uv); }';
      let f = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vWP; varying vec3 vWN; uniform vec3 uBoxMin,uBoxMax,uBoxC,uZone; uniform float uBoxOn,uFrame; uniform vec3 uSky,uLamp,uSunC; uniform vec4 uBounce,uShadow;${vx ? 'varying vec4 vLa; varying vec4 vLb;' : ''}${L ? 'varying vec4 vE; uniform sampler2D lmSun,lmTint;' : ''}${D ? 'uniform sampler2D tDet;' : ''}\nfloat lumi(vec3 c){return dot(c,vec3(.2126,.7152,.0722));}\n${cubic}`).replace('#include <envmap_physical_pars_fragment>', env);
      // relief: packed normal and roughness map, close-up grain in world space, rounded outer corners, rain marks and splash at the foot of outside walls
      f = f.replace('#include <normal_fragment_maps>', `vec3 flatN=normal;
          #ifdef USE_NORMALMAP_TANGENTSPACE
          { vec3 q=texture2D(normalMap,vNormalMapUv).xyz; vec2 o=(q.xy*2.-1.)*normalScale; normal=normalize(tbn*vec3(o,sqrt(max(.05,1.-dot(o,o))))); roughnessFactor=clamp(roughnessFactor*(.5+q.z),.04,1.); }
          #endif
          ${D || wear ? `vec3 wN=normalize(vWN), aN=abs(wN); vec2 dp=vWP.xz; vec3 dT=vec3(1.,0.,0.), dB=vec3(0.,0.,-1.); if(aN.y<.6){ if(aN.x>aN.z){dp=vWP.zy;dT=vec3(0.,0.,1.);dB=vec3(0.,1.,0.);} else {dp=vWP.xy;dB=vec3(0.,1.,0.);} }` : ''}
          ${D ? `{ vec3 q=texture2D(tDet,dp/${f3(det[1])}).xyz; vec2 o=(q.xy*2.-1.)*${f3(det[2])}; normal=normalize(normal+mat3(viewMatrix)*(dT*o.x+dB*o.y)); float b=texture2D(tDet,dp*${f3(.19 / det[1])}+.37).z+texture2D(tDet,dp.yx*${f3(.043 / det[1])}+.11).z-1.; diffuseColor.rgb*=1.+(q.z-.5)*${f3(2 * det[3])}+b*${f3(det[4])}; roughnessFactor=clamp(roughnessFactor*(1.-b*${f3(det[4] * .8)}),.04,1.);
            ${wear ? `if(aN.y<.6){ float r=(texture2D(tDet,vec2(dp.x*.17,dp.y*.021)).z+texture2D(tDet,vec2(dp.x*.071,dp.y*.013)).z-1.)*clamp(.5+2.*b,0.,1.); float h=vWP.y+.02; diffuseColor.rgb*=1.-${f3(wear)}*(clamp(-r*1.2,0.,.10)+.16*exp(-max(h,0.)*3.2)*(.7+b)); }` : ''} }` : ''}
          ${L ? `{ vec3 ax=dFdx(-vViewPosition), ay=dFdy(-vViewPosition), r1=cross(ay,flatN), r2=cross(flatN,ax); float dt=dot(ax,r1); vec4 ex=dFdx(vE), ey=dFdy(vE); float px=length(ax)+length(ay), w=clamp(px*1.3,.010,.035); vec4 k=clamp(1.-vE/w,0.,1.); if(max(max(k.x,k.y),max(k.z,k.w))>0. && abs(dt)>1e-12){ k*=k*min(1.,.016/w); vec3 b=vec3(0.); b-=k.x*normalize(ex.x*r1+ey.x*r2+1e-9); b-=k.y*normalize(ex.y*r1+ey.y*r2+1e-9); b-=k.z*normalize(ex.z*r1+ey.z*r2+1e-9); b-=k.w*normalize(ex.w*r1+ey.w*r2+1e-9); normal=normalize(normal+b*sign(dt)*.9); diffuseColor.rgb*=1.+.05*max(max(k.x,k.y),max(k.z,k.w)); } }` : ''}`);
      const mix = (a, b, t) => `{ vec4 a_=${a}, b_=${b}; a_*=a_; irradiance += (a_.x*${f3(R.sky)}*uSky + dot(a_.yzw,uZone)*${f3(R.lamps)}*uLamp + dot(b_*b_,uBounce)*${f3(R.sun)}*uSunC)*${t}*PI; }`;
      const src = L ? mix('smoothTex(lightMap,vLightMapUv)', 'smoothTex(lmSun,vLightMapUv)', '(texture2D(lmTint,vLightMapUv).rgb*2.)') : vx ? mix('vLa', 'vLb', '1.') : '';
      // soft sun: the shadow edge widens with distance from whatever casts it
      const pcss = `float softSun(sampler2D m, vec4 c, float nl){ c.xyz/=c.w; if(c.x<0.||c.x>1.||c.y<0.||c.y>1.||c.z>1.) return 1.; float an=fract(52.9829189*fract(dot(gl_FragCoord.xy+uFrame*5.588238,vec2(.06711056,.00583715))))*6.28318, av=0., n=0., tn=min(sqrt(1.-nl*nl)/max(nl,.05),14.);
          for(int i=0;i<6;i++){ float r=sqrt((float(i)+.5)/6.)*.14, a=an+float(i)*2.39996; float z=unpackRGBAToDepth(texture2D(m,c.xy+vec2(cos(a),sin(a))*r*uShadow.xy)); if(z<c.z-(.02+r*tn)*uShadow.z){av+=z;n+=1.;} } if(n<.5) return 1.; float pr=clamp((c.z-av/n)/uShadow.z*.0105,.008,.16), s=0.;
          for(int i=0;i<12;i++){ float r=sqrt((float(i)+.5)/12.)*pr, a=an+float(i)*2.39996; s+=step(c.z-(.012+r*tn)*uShadow.z,unpackRGBAToDepth(texture2D(m,c.xy+vec2(cos(a),sin(a))*r*uShadow.xy))); } return s/12.; }`;
      if (hq && kind !== 'glass') f = f.replace('#include <shadowmap_pars_fragment>', `#include <shadowmap_pars_fragment>\n#if defined(USE_SHADOWMAP) && NUM_DIR_LIGHT_SHADOWS > 0\n${pcss}\n#endif`);
      const sun = kind === 'glass' ? '' : `
          #if NUM_DIR_LIGHTS > 0
          { float nl=dot(geometryNormal,directionalLights[0].direction)${leaf ? ', tr=max(-nl,0.)*.45+.12; nl=max(nl,0.)+tr' : ''}; if(nl>0. && uSunC.r>0.){ float sh=1.;
          #if defined(USE_SHADOWMAP) && NUM_DIR_LIGHT_SHADOWS > 0
          sh=${hq ? 'softSun(directionalShadowMap[0],vDirectionalShadowCoord[0],clamp(dot(flatN,directionalLights[0].direction),.05,1.))' : 'getShadow(directionalShadowMap[0],directionalLightShadows[0].shadowMapSize,1.,directionalLightShadows[0].shadowBias,directionalLightShadows[0].shadowRadius,vDirectionalShadowCoord[0])'};
          #endif
          vec3 dl=uSunC*PI*nl*sh; irradiance+=dl; ${kind === 'dyn' || hq ? `reflectedLight.directSpecular+=uSunC*PI*max(dot(geometryNormal,directionalLights[0].direction),0.)*sh*BRDF_GGX(directionalLights[0].direction,geometryViewDir,geometryNormal,material);` : ''} } }
          #endif`;
      // reflections fade where little light arrives, so dark corners do not glow
      const spec = kind === 'glass' ? 'radiance += getIBLRadiance(geometryViewDir,geometryNormal,material.roughness)*.95;' : kind === 'dyn' ? `irradiance+=getIBLIrradiance(geometryNormal)*(.8+.2*normalize(vWN).y);${amb ? ` irradiance+=uLamp*dot(uZone,vec3(${amb.map(f3)}))*PI*(.62+.38*normalize(vWN).y);` : ''} radiance += getIBLRadiance(geometryViewDir,geometryNormal,material.roughness)*.85;`
        : `${hq && (D || L) ? '{ vec3 dn=geometryNormal-flatN; irradiance*=clamp(1.+dot(dn,normalize(mat3(viewMatrix)*vec3(.35,.8,.45)))*.55,.7,1.3); }' : ''} float so=clamp(dot(irradiance,vec3(.1,.22,.03))*2.2,0.,1.); radiance += getIBLRadiance(geometryViewDir,geometryNormal,material.roughness)*so;`;
      f = f.replace('#include <lights_fragment_begin>', `vec3 geometryPosition=-vViewPosition; vec3 geometryNormal=normal; vec3 geometryViewDir=normalize(vViewPosition); vec3 geometryClearcoatNormal=vec3(0.);
          vec3 iblIrradiance=vec3(0.); vec3 irradiance=vec3(0.); vec3 radiance=vec3(0.); vec3 clearcoatRadiance=vec3(0.);`)
        .replace('#include <lights_fragment_maps>', `${src}
          #ifdef USE_ENVMAP
          ${spec}
          #endif${sun}`);
      // tinted glazing: darkens a little what is behind it, mirrors the surroundings more at a slant, and is never perfectly flat
      if (kind === 'glass') f = f.replace('vec3 flatN=normal;', `vec3 flatN=normal; { vec2 w=(abs(vWN.y)>.6?vWP.xz:abs(vWN.x)>abs(vWN.z)?vWP.zy:vWP.xy); normal=normalize(normal+.0045*vec3(sin(w.x*2.3+sin(w.y*1.7)*1.4),cos(w.y*2.1+sin(w.x*1.3)*1.6),0.)); }`)
        .replace('#include <opaque_fragment>', 'float cosv=abs(dot(normalize(flatN),normalize(vViewPosition))), fr=.045+.955*pow(1.-cosv,5.); vec3 mir=radiance*(fr*1.55+.02); gl_FragColor=vec4(mir+vec3(.002,.003,.003), clamp(.13+fr*.85,0.,1.));');
      s.fragmentShader = f;
    };
    const key = ['b2', kind, this.hq ? 1 : 0, det ? det.join() : '', wear, leaf, amb || ''].join('|'); m.customProgramCacheKey = () => key.replace(/^(b2\|\w+\|)\d/, '$1' + (this.hq ? 1 : 0)); return m;
  }
  detail(n) { const k = 'd_' + n; if (this.tex[k]) return this.tex[k]; const t = texLoader.load(`${BASE}tex/${k}.webp`, () => this.touch()); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = this.anis; return this.tex[k] = t; }
  material(name, kind, lv, open) {
    const k = [name, kind, kind === 'lm' ? lv : lv[0] === 'B' ? 'B' : '', open ? 1 : 0].join('|'); let m = this.mats.get(k); if (m) return m;
    if (name.startsWith('lamp:')) { m = new THREE.MeshBasicMaterial({ side: 2 }); m.name = 'lamp'; this.paintLamp(m, name.slice(5)); this.mats.set(k, m); return m; }
    if (name === 'cap') { m = new THREE.MeshBasicMaterial({ color: 0x23272c }); this.mats.set(k, m); return m; }
    const [tx, ro = .8, me = 0, ns = 0, det, wear] = LOOK[name] || [null, .8], c = this.plan.mats[name] || [.5, .5, .5];
    m = new THREE.MeshStandardMaterial({ roughness: ro, metalness: me, color: new THREE.Color(...c) }); m.name = name;
    if (tx) { const mean = this.info[tx].mean; m.map = this.texture(tx, true); m.color.setRGB(...c.map((v, i) => v / mean[i])); if (this.info[tx].n && ns) { m.normalMap = this.texture(tx, false); m.normalScale.set(ns, ns); } }
    const lm = kind === 'lm' ? this.lightmap(lv, open) : null; if (lm) m.lightMap = lm.light; m.shadowSide = THREE.DoubleSide;
    if (kind === 'vx') m.side = THREE.DoubleSide;
    if (/line$/.test(name)) { m.polygonOffset = true; m.polygonOffsetFactor = -3; m.polygonOffsetUnits = -40; }
    this.patch(m, kind, { lm, lv, det, wear }); this.mats.set(k, m); return m;
  }
  paintLamp(m, zone) { const b = zone === 'base', u = b ? this.uB : this.uL, z = u.uZone.value, v = b ? z.x : { room: z.x, hall: z.y, court: z.z }[zone] ?? z.y; m.color.copy(u.uLamp.value).multiplyScalar(3.4 * v).addScalar(.05); m.userData.zone = zone; }
  glassMaterial() {
    if (this.glass) return this.glass;
    const m = this.glass = new THREE.MeshStandardMaterial({ color: 0x000000, roughness: .02, metalness: 0, transparent: true, side: 2, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor }); m.name = 'glass'; return this.patch(m, 'glass');
  }
  // things that can move (furniture, people, cars, plants): lit by the probe of the room they stand in
  // amb: how much of the room, hallway and courtyard lamps reaches things that stand outside the rooms
  dynMaterial(src, probe, gain = 1.5, amb) {
    const m = src.clone(), leaf = /lea(f|v)|foliage/i.test(src.name); m.name = src.name; m.envMap = probe; m.envMapIntensity = gain; if (m.map) m.map.anisotropy = 4; m.shadowSide = THREE.DoubleSide;
    if (m.alphaTest || m.transparent) { m.alphaTest = .42; m.transparent = false; m.side = 2; }
    if (/^(paint|glass)$/.test(m.name)) m.envMapIntensity = gain * 1.1; m.userData = {}; return this.patch(m, 'dyn', { leaf: +leaf, amb });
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
        if (kind === 'gl') m.renderOrder = 5; else { m.receiveShadow = true; m.castShadow = !/^(lamp|line|bayline|grass|ctxglass)/.test(mat); } m.userData = { kind, grp, own, mat, lv }; if (grp.startsWith('strip:')) m.visible = false; g.add(m); L.nodes.push(m);
      }
      await this.lightmap(lv, false).ready; this.scene.add(g); this.applyPartitions(); this.shadowDirty = true; this.touch();
    })();
    return L.ready;
  }
  // openIds: partition ids that are removed; openUnits: units that lost at least one wall
  setPartitions(openIds, openUnits) { this.open = openIds; this.openUnits = openUnits; this.applyPartitions(); this.clearProbes(true); this.shadowDirty = true; }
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
      if (cut && order[cut] < 2) v = lv === cut || (cut === 'B1' && lv === 'B2'); L.group.visible = v;
      for (const n of L.nodes) n.visible = !n.userData.off && !(cut === lv && n.userData.grp === 'ceil') && !(cut && (n.userData.grp === 'ctx' || n.userData.mat === 'grass'));
    }
    if (this.view) this.view.group.visible = !cut && !!this.levels.S?.group.visible; this.touch();
  }
  // ------------------------------------------------------------ light the visitor controls
  // L = { az, alt: degrees, sun, sky, room, hall, court, base: percent, temp: kelvin, ev: stops }
  setLight(L) {
    this.L = L; const st = (a, b, x) => { x = Math.max(0, Math.min(1, (x - a) / (b - a))); return x * x * (3 - 2 * x); }, u = this.uL, up = st(-5, 13, L.alt), gold = Math.exp(-(((L.alt - 6) / 7) ** 2)), a = L.az * Math.PI / 180, b = Math.max(L.alt, 2) * Math.PI / 180;
    this.night = 1 - up; const d = this.sunDir = new THREE.Vector3(Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b)), k = 1.66 * st(-1, 16, L.alt) * L.sun / 100;
    const mix = (x, y, t) => x.map((v, i) => v + (y[i] - v) * t); u.uSky.value.setRGB(...mix([.36, .38, .47], [.88, 1.08, 1.42], up).map((v, i) => (v + [.34, .12, -.08][i] * gold) * L.sky / 100)); u.uSunC.value.setRGB(...mix([1, .40, .13], [1, .93, .82], st(0, 32, L.alt)).map(v => v * k));
    const w = this.plan.suns.map(([z, h]) => { z *= Math.PI / 180; h *= Math.PI / 180; return Math.max(0, Math.sin(z) * Math.cos(h) * d.x + Math.sin(h) * d.y + Math.cos(z) * Math.cos(h) * d.z) ** 5; }), sum = w.reduce((p, q) => p + q, 1e-6), low = .45 + .55 * st(0, 35, L.alt); u.uBounce.value.set(...w.map(v => v / sum * low));
    // black body colour, evened out to the same brightness
    const T = L.temp / 100, lin = v => (Math.max(0, Math.min(255, v)) / 255) ** 2.2, c = [lin(T <= 66 ? 255 : 329.7 * (T - 60) ** -.1332), lin(T <= 66 ? 99.47 * Math.log(T) - 161.12 : 288.1 * (T - 60) ** -.0755), lin(T >= 66 ? 255 : 138.52 * Math.log(T - 10) - 305.04)].map((v, i) => .55 * v + .45 * [1, .9, .78][i]), y = .2126 * c[0] + .7152 * c[1] + .0722 * c[2];
    u.uLamp.value.setRGB(...c.map(v => v / y)); u.uZone.value.set(L.room / 100, L.hall / 100, L.court / 100); this.uB.uZone.value.set(L.base / 100, 0, 0); for (const m of this.mats.values()) if (m.name === 'lamp') this.paintLamp(m, m.userData.zone);
    this.skyU.eve.value = this.night; this.skyU.gold.value = gold * st(-5, 3, L.alt); this.skyU.sun.value.copy(d); this.skyU.disc.value = st(-1, 6, L.alt) * Math.min(1.3, L.sun / 100); this.skyU.gain.value = .25 + .75 * L.sky / 100; this.view.light(this, { up, gold, night: this.night, sky: L.sky / 100 });
    this.sun.intensity = 1; this.fitSun(); this.shadowDirty = true; this.touch();
  }
  fitSun() {
    const s = this.sun, c = s.shadow.camera, t = s.target.position.set(11, 3, 21.5); s.position.copy(t).addScaledVector(this.sunDir, 110); s.updateMatrixWorld(); s.target.updateMatrixWorld(); const M = new THREE.Matrix4().lookAt(s.position, t, new THREE.Vector3(0, 1, 0)).setPosition(s.position).invert(), v = new THREE.Vector3(); let x0 = 99, x1 = -99, y0 = 99, y1 = -99;
    for (let i = 0; i < 8; i++) { v.set(i & 1 ? 23.5 : -1, i & 2 ? 13.2 : -2.6, i & 4 ? 45 : -1).applyMatrix4(M); x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); y0 = Math.min(y0, v.y); y1 = Math.max(y1, v.y); }
    Object.assign(c, { left: x0, right: x1, bottom: y0, top: y1, near: 20, far: 200 }); c.updateProjectionMatrix(); this.uL.uShadow.value.set(1 / (x1 - x0), 1 / (y1 - y0), 1 / 180, 0);
  }
  // draws the sun's shadow map with every floor in place, whatever the view has cut away
  shadows() {
    this.shadowDirty = false; if (this.uL.uSunC.value.r <= 0) return; const r = this.renderer, { cut, hidden } = this, d = this.dirty; this.shRT ||= new THREE.WebGLRenderTarget(1, 1); this.shCam ||= new THREE.PerspectiveCamera(1, 1, .1, .2); this.shCam.position.set(0, 900, 0); this.shCam.lookAt(0, 1000, 1); this.shCam.updateMatrixWorld();
    this.showLevels(null, []); r.shadowMap.needsUpdate = true; r.setRenderTarget(this.shRT); r.render(this.scene, this.shCam); r.setRenderTarget(null); this.showLevels(cut, hidden); this.dirty = d;
  }
  // ------------------------------------------------------------ reflections
  clearProbes(roomsOnly) { for (const [k, p] of this.probes) if (!roomsOnly || k !== 'out') { this.retired = [...(this.retired || []), p.rt]; this.probes.delete(k); } }
  probe(key, pos) {
    let p = this.probes.get(key); if (p) return p.tex;
    const size = this.hq ? (this.phone ? 256 : 512) : 128, r = this.renderer; if (!this.cubeRT || this.cubeRT.width !== size) { this.cubeRT = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType, generateMipmaps: false }); this.cube = new THREE.CubeCamera(.08, 5200, this.cubeRT); }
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
    this.view = new View(this.scene); this.skyU = this.view.u; this.sky = this.view.sky;
  }
  touch() { this.dirty = true; }
  resize(w, h) { this.renderer.setPixelRatio(this.pr); this.renderer.setSize(w, h, false); this.post?.free(); this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); this.touch(); }
  // fresh: something moved. Otherwise the still picture is refined by another slightly shifted frame.
  render(fresh = true) {
    if (this.shadowDirty) this.shadows(); if (this.retired) { this.retired.forEach(r => r.dispose()); this.retired = null; } this.acc = fresh ? 1 : this.acc + 1; this.uL.uFrame.value = this.hq ? (this.acc - 1) % 64 : 0;
    if (this.hq && this.post) this.post.render(this.scene, this.camera, this.acc, { night: this.night }); else this.renderer.render(this.scene, this.camera);
  }
  get refining() { return this.hq && !!this.post && this.acc < (this.phone ? 16 : 28); }
}

// Collapses a loaded model into one geometry per material so it can be instanced.
export function flatten(scene) {
  scene.updateMatrixWorld(true); const by = new Map();
  scene.traverse(o => { if (!o.isMesh) return; let g = o.geometry.clone(); const leaf = /lea(f|v)/i.test(o.material.name) && g.attributes.color, keep = ['position', 'normal', 'uv', ...(leaf ? ['color'] : [])]; Object.keys(g.attributes).forEach(k => keep.includes(k) || g.deleteAttribute(k));
    for (const k of Object.keys(g.attributes)) { const a = g.attributes[k], n = new Float32Array(a.count * a.itemSize); for (let i = 0; i < a.count; i++) for (let j = 0; j < a.itemSize; j++) n[i * a.itemSize + j] = a.getComponent(i, j); g.setAttribute(k, new THREE.BufferAttribute(n, a.itemSize)); }
    g.applyMatrix4(o.matrixWorld); const l = by.get(o.material) || []; l.push(g); if (o.material.vertexColors && !leaf) { o.material.vertexColors = false; o.material.needsUpdate = true; } by.set(o.material, l); });
  return [...by].map(([material, l]) => { const uv = l.every(g => g.attributes.uv); if (!uv) l.forEach(g => g.deleteAttribute('uv')); return { material, geometry: l.length > 1 ? mergeGeometries(l) : l[0] }; });
}
