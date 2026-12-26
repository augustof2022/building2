"""Seamless textures for the viewer. Photographic sources are CC0 Poly Haven maps (see CREDITS.md).
   python textures.py <folder with source maps> <folder with 2K maps> <output folder>
   Each <name>_n.webp packs the normal in red and green and how rough the spot is in blue."""
import sys, os, json, numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
src, hi, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True); rng = np.random.default_rng(7); info = {}
lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); srgb = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - .055)
def load(n, s=None):
    im = Image.open(f'{src}/{n}.png').convert('RGB'); im = im.resize((s, s), Image.LANCZOS) if s else im; return np.asarray(im, np.float32) / 255
def hires(n, s): return np.asarray(Image.open(f'{hi}/{n}').convert('RGB').resize((s, s), Image.LANCZOS), np.float32) / 255
def save(n, a, h=None, k=1., rough=None, nor=None, q=84, ns=None):
    """a colour, h height map with normal strength k (or nor, a ready normal map), rough variation around 0"""
    a = np.clip(a, 0, 1); m = lin(a).mean((0, 1)); Image.fromarray((a * 255 + .5).astype(np.uint8)).save(f'{out}/{n}.webp', quality=q, method=6); info[n] = dict(mean=[round(float(x), 4) for x in m])
    N = nor if nor is not None else nmap(h, k); N = N.copy(); N[..., 2] = .5 + (0 if rough is None else np.asarray(Image.fromarray(np.asarray(rough, np.float32)).resize(N.shape[1::-1], Image.BILINEAR)))
    im = Image.fromarray((np.clip(N, 0, 1) * 255 + .5).astype(np.uint8)); im = im.resize((ns, ns), Image.LANCZOS) if ns else im; im.save(f'{out}/{n}_n.webp', quality=88, method=6); info[n]['n'] = 1
def nmap(h, k):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k; dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k; n = np.dstack([-dx, dy, np.ones_like(h)]); return n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5
def noise(s, sig, r=rng):
    """tileable noise with unit spread; sig is the blur in pixels, one number or (down, across)"""
    f = np.fft.rfft2(r.normal(size=(s, s))); sy, sx = sig if isinstance(sig, tuple) else (sig, sig); u = np.fft.fftfreq(s)[:, None]; v = np.fft.rfftfreq(s)[None]
    a = np.fft.irfft2(f * np.exp(-2 * (np.pi ** 2) * ((u * sy) ** 2 + (v * sx) ** 2)), (s, s)); return (a / a.std()).astype(np.float32)
blur = lambda a, s: gaussian_filter(a, s, mode='wrap')
def cracks(s, n, length, wob=.35):
    """thin wandering cracks, 1 where cracked"""
    m = np.zeros((s, s), np.float32)
    for _ in range(n):
        x, y, a = rng.random() * s, rng.random() * s, rng.random() * 6.28; w = 1.
        for k in range(int(length * s * (.4 + rng.random()))):
            a += rng.normal() * wob * .35; x += np.cos(a); y += np.sin(a); w = max(.25, min(1, w + rng.normal() * .08)); m[int(y) % s, int(x) % s] = w
    return np.clip(blur(m, .7) * 2.6, 0, 1)
def spots(s, n, r0, r1):
    """soft round stains"""
    y, x = np.mgrid[0:s, 0:s]; m = np.zeros((s, s), np.float32); wob = noise(s, 9) * .16
    for _ in range(n):
        r = r0 + rng.random() ** 3 * (r1 - r0); cx, cy = rng.random(2) * s; dx = np.abs(x - cx); dy = np.abs(y - cy); d = np.hypot(np.minimum(dx, s - dx), np.minimum(dy, s - dy) * (.7 + rng.random() * .6)) / r; m = np.maximum(m, np.clip(1.15 - d + wob, 0, 1) * (.35 + rng.random() * .65))
    return m
def tiles(s, n, joint, base, var, joint_c, mottle, bevel=1.6, dirt=.06, rough=0):
    y, x = np.mgrid[0:s, 0:s]; c = s / n; dx = np.minimum(x % c, c - x % c); dy = np.minimum(y % c, c - y % c); d = np.minimum(dx, dy); g = np.clip((d - joint) / 1.2, 0, 1)
    t = rng.normal(size=(n, n))[(y // c).astype(int) % n, (x // c).astype(int) % n] * var; a = (base + t)[..., None] * (1 + mottle) * (1 - dirt * np.exp(-d / (c * .035)))[..., None]
    a = a * g[..., None] + (np.array(joint_c) * (1 + noise(s, 5)[..., None] * .08)) * (1 - g[..., None]); h = np.clip((d - joint) / (bevel * 2), 0, 1)
    tx, ty = (rng.normal(size=(n, n))[(y // c).astype(int) % n, (x // c).astype(int) % n] * .010 for _ in range(2)); N = nmap(blur(h, .8), 1.1); N[..., 0] += tx * g; N[..., 1] += ty * g      # tiles are never laid perfectly level
    return a, N, (1 - g) * .42 + rough * g
S = 1024; cloud = noise(S, 60) * .5 + noise(S, 22) * .3 + noise(S, 6) * .12; vein = np.exp(-np.abs(noise(S, 34)) * 14) * .5; fine = noise(S, .8); smear = noise(S, (40, 16)) * .5 + noise(S, (7, 26)) * .35
a, n, r = tiles(S, 2, 1.3, .80, .008, (.55, .54, .52), ((cloud * .016 - vein * .035 + fine * .006)[..., None] * [1, 1.02, 1.06]), rough=smear * .07); save('tile', a, nor=n, rough=r)
sp = np.clip(noise(S, 1.1) - 1.1, 0, 1) * .16 - np.clip(noise(S, 1.4) - 1.2, 0, 1) * .16; st = spots(S, 9, 20, 110)
a, n, r = tiles(S, 2, 2, .62, .02, (.33, .325, .31), ((cloud * .035 + sp + fine * .02 - st * .06)[..., None] * [1, 1.01, 1.03]), dirt=.12, rough=smear * .06 - st * .05); save('walktile', a, nor=n, rough=r)
a, n, r = tiles(512, 2, 1.4, .60, .02, (.38, .375, .36), ((noise(512, 20) * .03 + noise(512, 1) * .02)[..., None]), dirt=.1, rough=noise(512, 14) * .05); save('wctile', a, nor=n, rough=r)
a, n, r = tiles(512, 3, 1.1, .86, .008, (.66, .655, .64), ((noise(512, 40) * .008)[..., None]), rough=noise(512, 20) * .03); save('wcwall', a, nor=n, rough=r)
b = load('wall.brick-red_diff', S); g = b.mean(2, keepdims=True); save('brick', (b * .82 + g * .18) * (1 + (noise(S, 70) * .035)[..., None]), nor=load('wall.brick-red_nor_gl'), rough=.03 + (g[..., 0] - g.mean()) * .3)
o = load('floor.oak_diff', S); g = o.mean(2); save('wood', o, nor=load('floor.oak_nor_gl'), rough=(g.mean() - g) * .5)
o = load('floor.oak-herringbone_diff', S); g = o.mean(2); save('herring', o * (1 + (cloud * .03)[..., None]), nor=load('floor.oak-herringbone_nor_gl'), rough=(g.mean() - g) * .55 + smear * .04)
# timber soffit and screen boards: eight tongue-and-groove planks per tile, each cut from another part of a 2K grain map
W = hires('Wood027_2K-JPG/Wood027_2K_Color.jpg', 2048); W = W / W.mean((0, 1)); y, x = np.mgrid[0:S, 0:S]; k = y // 128; oy = rng.integers(0, 1900, 8)[k]; ox = rng.integers(0, 2048, 8)[k]; G = W[(y % 128 + oy) % 2048, (x * 2 + ox) % 2048]
tv = rng.normal(size=8) * .11; tw = rng.normal(size=8) * .025; tone = np.stack([(1 + tv + tw)[k], (1 + tv)[k], (1 + tv - tw * 1.6)[k]], 2); d = np.minimum(y % 128, 127 - y % 128); ends = (np.array([160, 700, 420, 960, 240, 820, 540, 60])[k] - x); e = np.minimum(np.abs(ends), 8); g = np.clip(np.minimum((d - .6) / 3, (e - .2) / 1.6), 0, 1)
gl = G.mean(2); a = np.array([.60, .46, .34]) * np.clip(1 + (G - 1) * .62, .4, 1.6) * tone * (1 - .07 * np.exp(-d / 10.))[..., None] * (.16 + .84 * g)[..., None]; save('boards', a, blur(g * 1.2 + gl * .35, .6), 1.0, (1 - gl) * .28 + (1 - g) * .3)
# plaster, poured concrete, trowelled floor
p = load('wall.plaster-white_diff', S); l = p.mean(2); l = l / blur(l, 90); l = l / l.mean(); wc = load('wall.concrete_diff', S).mean(2); wc = wc / blur(wc, 120); wc /= wc.mean(); pit = np.clip(noise(S, 1.6) - 2.35, 0, 1); drip = np.clip(noise(S, (90, 7)) - .8, 0, 2); cr = cracks(S, 5, .5)
a = .62 * (1 + (l - 1) * .9 + cloud * .045 + fine * .018 - pit * .3 - drip * .035 - cr * .16); save('concrete', a[..., None] * [1, .99, .965], blur(l * 3 + fine * .05 - pit * 2 - cr * 1.1, .6), 1., cloud * .03 + drip * .04)
tr = noise(S, (5, 34)) * .4 + noise(S, (30, 8)) * .5; cr = cracks(S, 7, .7); st = spots(S, 7, 16, 90); a = .60 * (1 + cloud * .06 + tr * .03 + fine * .012 - cr * .22 - st * .08); save('trowel', a[..., None] * [1, .995, .98], blur(tr * .12 - cr * .9 + fine * .03, .7), 1., -tr * .05 + cr * .3 + st * .06 + cloud * .03)
rl = noise(512, 2.2) * .6 + noise(512, 4.5) * .5; a = .90 * (1 + noise(512, 40) * .006 + rl * .004); save('paint', a[..., None] * [1, 1, 1], blur(rl * .22, .5), .5, noise(512, 24) * .04, q=90)
sd = noise(S, 1.1) * .5 + noise(S, 2.6) * .5; fl = noise(S, (16, 24)); a = .86 * (1 + cloud * .014 + sd * .008 - np.clip(noise(S, (120, 9)) - .9, 0, 2) * .014); save('render', a[..., None] * [1, .995, .985], blur(sd * .30 + fl * .8, .5), .55, cloud * .03)
# sun-bleached courtyard slabs, 3 m each: broom finish, joints, stains, hairline cracks and patched wear
S = 2048; y, x = np.mgrid[0:S, 0:S]; c = S // 2; d = np.minimum(np.minimum(x % c, c - x % c), np.minimum(y % c, c - y % c)) + noise(S, 5) * .35; j = np.clip((d - 3.4) / 2.2, 0, 1); cloud = noise(S, 130) * .5 + noise(S, 45) * .35 + noise(S, 12) * .2; fine = noise(S, .9); bro = noise(S, (.9, 26)); wear = np.clip(noise(S, 70) * .8 + noise(S, 8) * .35 - .7, 0, 1); st = spots(S, 16, 14, 150); cr = cracks(S, 7, .5); agg = np.clip(noise(S, 1.7) - 1.5, 0, 1)
slab = np.array([[.02, -.035], [-.02, .03]])[(y // c) % 2, (x // c) % 2]; a = .62 * (1 + slab + cloud * .055 + bro * .022 * (1 - wear) + fine * .03 - st * .13 - cr * .42 - wear * .05 + agg * .13 * wear - np.exp(-d / 26.) * .09); a = a * (.30 + .70 * j)
save('pave', a[..., None] * (np.array([1, .975, .92]) + (cloud * .008)[..., None] * [1, 0, -1.5]), blur(j * 2.2 + bro * .10 * (1 - wear) - cr * 1.2 + agg * wear * .5 + fine * .04, .7), .9, st * -.12 + wear * .05, q=80, ns=1024)
cr = cracks(S, 11, .7); tar = spots(S, 12, 20, 180); trk = np.exp(-(((y % S) / S - .28) / .09) ** 2) + np.exp(-(((y % S) / S - .74) / .09) ** 2); gro = np.sin(x * 2 * np.pi / 16) * .5 * (noise(S, 20) > -1.2)
a = .55 * (1 + cloud * .06 + fine * .035 + gro * .022 - cr * .38 - tar * .16 - trk * .07 + agg * .1); save('asphalt', np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((1024, 1024), Image.LANCZOS), np.float32)[..., None] / 255 * [1, .985, .95], blur(gro * .35 - cr * 1.4 + fine * .08, .7), .8, -tar * .1, ns=1024)
S = 1024; y, x = np.mgrid[0:S, 0:S]; cloud = noise(S, 60) * .5 + noise(S, 22) * .3 + noise(S, 6) * .12; fine = noise(S, .8)
# metal cladding: panels 1.2 m wide with a shadow joint, slightly oil-canned, faint rain marks
d = np.minimum(x % 512, 512 - x % 512); j = np.clip((d - 2) / 2., 0, 1); can = noise(S, (150, 60)); rain = np.clip(noise(S, (120, 3)) - .7, 0, 2); t = np.array([.012, -.012])[(x // 512) % 2]; a = .60 * (1 + t + can * .012 - rain * .03 + fine * .01) * (.22 + .78 * j); N = nmap(blur(j * 1.6, .8), 1.); cn = nmap(can, .9); N[..., :2] += cn[..., :2] - .5; save('panel', a[..., None] * [1, 1, 1], nor=N, rough=rain * .08 + can * .02 + (1 - j) * .3, ns=512)
# corrugated sheet roof, ribs every 20 cm, sheet laps and a little rust
w = np.sin(x * 2 * np.pi * 8 / S); lap = np.minimum(y % 512, 512 - y % 512); ru = np.clip(noise(S, (30, 5)) * .7 + noise(S, 40) * .6 - 1.25, 0, 1); a = .60 * (1 + cloud * .05 - (lap < 3) * .4 + w * .05); save('corr', a[..., None] * [1, 1, 1] * (1 - ru[..., None]) + np.array([.42, .27, .17]) * ru[..., None], blur(w * 9 + np.clip(lap / 3, 0, 1) * 1.5, .6), .5, ru * .3, ns=512)
# grass and ground cover, from two aerial and ground maps with the yellow taken down
ga = hires('aerial_grass_rock_2k_jpg/aerial_grass_rock_diff_2k.jpg', S); fg = hires('forrest_ground_03_2k_jpg/forrest_ground_03_diff_2k.jpg', S); gl = fg.mean(2); gl = gl / blur(gl, 60); bl = noise(S, (3, 1.3)) * .5 + noise(S, 1) * .4; dry = np.clip(noise(S, 50) * .4 + .28, 0, .8)[..., None]
a = np.array([.30, .37, .17]) * (1 + bl[..., None] * .22 + (gl - 1)[..., None] * .5); a = a * (1 - dry) + np.array([.44, .41, .25]) * (gl * (1 + bl * .1))[..., None] * dry; save('grass', a, blur(bl * .5, .6), .8, None, ns=512, q=80)
rb = np.clip(noise(512, .7) - 1.6, 0, 1); save('rubber', (.30 + rb * .28)[..., None] * [1, 1, 1], noise(512, 1) * .3, .3, noise(512, 20) * .05)
# close-up grain, blended in as you walk up to a surface: normal in red and green, light and dark in blue
def detail(n, h, k, t): N = nmap(h, k); N[..., 2] = np.clip(.5 + t, 0, 1); Image.fromarray((np.clip(N, 0, 1) * 255 + .5).astype(np.uint8)).save(f'{out}/d_{n}.webp', quality=90, method=6)
f, pit = noise(512, .8), np.clip(noise(512, 1.5) - 2.1, 0, 1); ag = noise(512, 3) * .5 + noise(512, 1.3) * .5; detail('conc', ag * .16 + f * .07 - pit * 1.6, .9, ag * .05 + f * .045 - pit * .35 + np.clip(noise(512, 1.1) - 2, 0, 1) * .25)
rl = noise(512, 3) * .7 + noise(512, 7) * .7; detail('paint', rl * .30 + noise(512, 1) * .035, .6, rl * .018 + noise(512, 1) * .012)
gr = noise(512, (.8, 40)) * .6 + noise(512, (2.2, 90)) * .6; pore = np.clip(noise(512, (.7, 12)) - 1.7, 0, 1); detail('wood', gr * .16 - pore * .8, .8, gr * .07 - pore * .3)
br = noise(512, (.6, 70)) * .6 + noise(512, (1.5, 30)) * .3; sc = np.clip(noise(512, (.6, 22)) - 2.6, 0, 1); detail('metal', br * .05 + noise(512, 4) * .06, .5, br * .03 + noise(512, 14) * .03 + sc * .3)
json.dump(info, open(f'{out}/textures.json', 'w')); print({k: v['mean'] for k, v in info.items()})
