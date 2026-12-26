// Picture finishing for the High quality setting: contact shading, a still picture that sharpens over a few frames, soft glow and film-like colour.
import * as THREE from 'three';

const VS = 'varying vec2 uv_; void main(){ uv_=position.xy*.5+.5; gl_Position=vec4(position.xy,0.,1.); }';
const pass = (fs, u) => new THREE.ShaderMaterial({ uniforms: u, vertexShader: VS, fragmentShader: 'varying vec2 uv_;' + fs, depthTest: false, depthWrite: false, blending: THREE.NoBlending, toneMapped: false });
const AO = `uniform sampler2D tD; uniform mat4 uPI; uniform vec2 uR; uniform float uP,uK,uF; 
  vec3 vp(ivec2 c){ c=clamp(c,ivec2(0),textureSize(tD,0)-1); vec4 q=uPI*vec4(vec3((vec2(c)+.5)*uR,texelFetch(tD,c,0).x)*2.-1.,1.); return q.xyz/q.w; }     // whole pixels only, or rounding shows as stripes
  void main(){ ivec2 C=ivec2(gl_FragCoord.xy)*2; vec2 uv0=(vec2(C)+.5)*uR; float z=texelFetch(tD,C,0).x; if(z>.99999){ gl_FragColor=vec4(1.); return; } vec3 p=vp(C), l=vp(C-ivec2(1,0)), r=vp(C+ivec2(1,0)), d=vp(C-ivec2(0,1)), u=vp(C+ivec2(0,1)); vec3 dx=abs(r.z-p.z)<abs(p.z-l.z)?r-p:p-l, dy=abs(u.z-p.z)<abs(p.z-d.z)?u-p:p-d, n=normalize(cross(dx,dy));
    float far=-p.z, rad=.42, px=min(uP*rad/far,.22); float lim=smoothstep(uF,uF*.55,far); if(lim<=0.){ gl_FragColor=vec4(1.); return; } float a=fract(52.9829189*fract(dot(gl_FragCoord.xy+uK*5.588238,vec2(.06711056,.00583715)))), b=fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233))+uK*1.7)*43758.5), o=0.;
    for(int i=0;i<10;i++){ float t=(float(i)+b)/10., g=(a+float(i)*.381966)*6.28318; vec2 s=uv0+vec2(cos(g)*uR.x/uR.y,sin(g))*px*(t*t*.9+.02); if(s.x<0.||s.x>1.||s.y<0.||s.y>1.) continue; vec3 v=vp(ivec2(s/uR))-p; float L=length(v); o+=max(dot(v/max(L,1e-4),n)-.10,0.)*smoothstep(rad*1.25,rad*.15,L); }
    gl_FragColor=vec4(vec3(clamp(1.-o/10.*2.3*lim,0.,1.)),1.); }`;
const MIX = `uniform sampler2D tC,tA,tD,tP; uniform vec2 uR; uniform float uN; void main(){ vec3 c=min(max(texture2D(tC,uv_).rgb,0.),vec3(24.)); float z=texture2D(tD,uv_).x, zl=1./(1.0002-z), s=0., w=0.; for(int y=-1;y<=2;y++) for(int x=-1;x<=2;x++){ vec2 u=uv_+(vec2(float(x),float(y))-.5)*uR*2.; float q=1./(1.0002-texture2D(tD,u).x), k=exp(-abs(q-zl)/zl*24.)+1e-4; s+=texture2D(tA,u).r*k; w+=k; }
  float ao=s/w, L=dot(c,vec3(.2126,.7152,.0722)); ao=mix(ao,1.,smoothstep(1.2,4.,L)); c*=mix(vec3(ao),vec3(1.),.0); vec3 pr=texture2D(tP,uv_).rgb; gl_FragColor=vec4(uN<1.5?c:mix(pr,c,1./uN),1.); }`;
const DOWN = `uniform sampler2D tC; uniform vec2 uR; uniform float uT; void main(){ vec3 s=vec3(0.); float w=0.; for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){ vec3 c=texture2D(tC,uv_+vec2(float(x),float(y))*uR).rgb; if(uT>0.){ float l=max(c.r,max(c.g,c.b)); c*=max(l-uT,0.)/max(l,1e-4); c=min(c,vec3(8.)); } float k=x==0&&y==0?4.:(x==0||y==0)?2.:1.; s+=c*k; w+=k; } gl_FragColor=vec4(s/w,1.); }`;
const UP = `uniform sampler2D tC,tB; uniform vec2 uR; void main(){ vec3 s=vec3(0.); for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){ float k=(x==0?2.:1.)*(y==0?2.:1.); s+=texture2D(tC,uv_+vec2(float(x),float(y))*uR).rgb*k; } gl_FragColor=vec4(texture2D(tB,uv_).rgb+s/16.*.85,1.); }`;
const OUT = `uniform sampler2D tC,tG; uniform vec2 uR; uniform float uE,uB,uV,uK,uTone;
  vec3 aces(vec3 c){ c*=uE/.6; c=mat3(.59719,.07600,.02840,.35458,.90834,.13383,.04823,.01566,.83777)*c; c=(c*(c+.0245786)-.000090537)/(c*(.983729*c+.4329510)+.238081); return clamp(mat3(1.60475,-.10208,-.00327,-.53108,1.10813,-.07276,-.07367,-.00605,1.07602)*c,0.,1.); }
  vec3 agx(vec3 c){ c*=uE; c=mat3(.6274,.0691,.0164,.3293,.9195,.0880,.0433,.0113,.8956)*c; c=mat3(.856627153315983,.137318972929847,.11189821299995,.0951212405381588,.761241990602591,.0767994186031903,.0482516061458583,.101439036467562,.811302368396859)*c; c=clamp((log2(max(c,1e-10))+12.47393)/16.5,0.,1.); vec3 x=c*c, y=x*x; c=15.5*y*x-40.14*y*c+31.96*y-6.868*x*c+.4298*x+.1191*c-.00232;
    c=pow(max(c,0.),vec3(1.22)); float l=dot(c,vec3(.2126,.7152,.0722)); c=l+(c-l)*1.28; c=mat3(1.1271005818144368,-.1413297634984383,-.14132976349843826,-.11060664309660323,1.157823702216272,-.11060664309660294,-.016493938717834573,-.016493938717834257,1.2519364065950405)*c; c=pow(max(c,0.),vec3(2.2)); return clamp(mat3(1.6605,-.1246,-.0182,-.5876,1.1329,-.1006,-.0728,-.0083,1.1187)*c,0.,1.); }
  vec3 tone(vec3 c){ return uTone<.5?aces(c):agx(c); }
  vec3 enc(vec3 c){ return mix(c*12.92,1.055*pow(max(c,1e-5),vec3(1./2.4))-.055,step(.0031308,c)); }
  void main(){ vec3 g=texture2D(tG,uv_).rgb*uB, c=enc(tone(texture2D(tC,uv_).rgb+g)); vec3 b=enc(tone(texture2D(tC,uv_+vec2(uR.x,0.)).rgb+g))+enc(tone(texture2D(tC,uv_-vec2(uR.x,0.)).rgb+g))+enc(tone(texture2D(tC,uv_+vec2(0.,uR.y)).rgb+g))+enc(tone(texture2D(tC,uv_-vec2(0.,uR.y)).rgb+g)); c+=clamp((c-b*.25)*uK,-.06,.06);
    vec2 v=uv_-.5; c*=1.-uV*smoothstep(.25,.95,dot(v,v)*1.9); c+=(fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))-.5)/255.; gl_FragColor=vec4(c,1.); }`;

export class Post {
  static supported(r) { return r.capabilities.isWebGL2 && (r.extensions.has('EXT_color_buffer_float') || r.extensions.has('EXT_color_buffer_half_float')) && r.extensions.has('OES_texture_float_linear') !== undefined; }
  constructor(r) {
    this.r = r; this.scene = new THREE.Scene(); this.cam = new THREE.Camera(); const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3)); this.quad = new THREE.Mesh(g); this.quad.frustumCulled = false; this.scene.add(this.quad); const v = x => ({ value: x }), v2 = () => v(new THREE.Vector2()); this.tone = 1;
    this.ao = pass(AO, { tD: v(null), uPI: v(new THREE.Matrix4()), uR: v2(), uP: v(1), uK: v(0), uF: v(30) }); this.mix = pass(MIX, { tC: v(null), tA: v(null), tD: v(null), tP: v(null), uR: v2(), uN: v(1) }); this.down = pass(DOWN, { tC: v(null), uR: v2(), uT: v(0) }); this.up = pass(UP, { tC: v(null), tB: v(null), uR: v2() }); this.out = pass(OUT, { tC: v(null), tG: v(null), uR: v2(), uE: v(1), uB: v(.05), uV: v(.16), uK: v(.22), uTone: v(1) });
  }
  free() { this.all?.forEach(t => t.dispose()); this.all = null; this.size = ''; }
  setup() {
    const s = this.r.getDrawingBufferSize(new THREE.Vector2()), k = s.x + 'x' + s.y; if (k === this.size) return; this.free(); this.size = k; const T = (w, h, o = {}) => new THREE.WebGLRenderTarget(Math.max(1, w | 0), Math.max(1, h | 0), { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, ...o });
    const D = new THREE.DepthTexture(s.x, s.y, THREE.UnsignedIntType); this.main = T(s.x, s.y, { depthBuffer: true, samples: 4, depthTexture: D }); this.aoT = T(s.x / 2, s.y / 2, { type: THREE.UnsignedByteType }); this.acc = [T(s.x, s.y), T(s.x, s.y)]; this.bl = [], this.bu = []; let w = s.x, h = s.y; for (let i = 0; i < 6; i++) { w /= 2; h /= 2; this.bl.push(T(w, h)); if (i < 5) this.bu.push(T(w, h)); } this.all = [this.main, this.aoT, ...this.acc, ...this.bl, ...this.bu]; this.w = s.x; this.h = s.y;
  }
  draw(m, t) { this.quad.material = m; this.r.setRenderTarget(t); this.r.render(this.scene, this.cam); }
  render(scene, camera, n, { night }) {
    this.setup(); const r = this.r, { w, h } = this, j = i => { const a = (n * [.7548776662466927, .5698402909980532][i]) % 1; return a - .5; }, exp = r.toneMappingExposure * (this.gain || 1.4), clear = r.autoClear; const inf = r.info; inf.autoReset = false; inf.reset(); camera.setViewOffset(w, h, n > 1 ? j(0) : 0, n > 1 ? j(1) : 0, w, h); r.setRenderTarget(this.main); r.render(scene, camera); camera.clearViewOffset(); const calls = inf.render.calls;
    let u = this.ao.uniforms; u.tD.value = this.main.depthTexture; u.uPI.value.copy(camera.projectionMatrixInverse); u.uR.value.set(1 / w, 1 / h); u.uP.value = .5 / Math.tan(camera.fov * Math.PI / 360); u.uK.value = n % 64; u.uF.value = 95 * Math.sqrt(camera.near);     // further away the depth buffer is too coarse for this
    this.draw(this.ao, this.aoT);
    const [cur, prev] = n % 2 ? this.acc : [this.acc[1], this.acc[0]]; u = this.mix.uniforms; u.tC.value = this.main.texture; u.tA.value = this.aoT.texture; u.tD.value = this.main.depthTexture; u.tP.value = prev.texture; u.uR.value.set(1 / w, 1 / h); u.uN.value = n; this.draw(this.mix, cur);
    u = this.down.uniforms; let src = cur; this.bl.forEach((t, i) => { u.tC.value = src.texture; u.uR.value.set(1 / src.width, 1 / src.height); u.uT.value = i ? 0 : .9 / exp; this.draw(this.down, t); src = t; }); u = this.up.uniforms; for (let i = 4; i >= 0; i--) { u.tC.value = src.texture; u.tB.value = this.bl[i].texture; u.uR.value.set(1 / src.width, 1 / src.height); this.draw(this.up, this.bu[i]); src = this.bu[i]; }
    u = this.out.uniforms; u.tC.value = cur.texture; u.tG.value = src.texture; u.uR.value.set(1 / w, 1 / h); u.uE.value = exp; u.uB.value = .05 + .05 * night; u.uTone.value = this.tone; this.draw(this.out, null); inf.autoReset = true; inf.render.calls = calls;
  }
}
