"""Seamless textures for the viewer. Photographic sources are CC0 Poly Haven maps (see CREDITS.md).
   python textures.py <folder with source maps> <output folder>"""
import sys, os, json, numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True); rng = np.random.default_rng(7); info = {}
lin = lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); srgb = lambda a: np.where(a <= .0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - .055)
def load(n, s=None):
    im = Image.open(f'{src}/{n}.png').convert('RGB'); im = im.resize((s, s), Image.LANCZOS) if s else im; return np.asarray(im, np.float32) / 255
def save(n, a, nor=None, q=84):
    a = np.clip(a, 0, 1); m = lin(a).mean((0, 1)); Image.fromarray((a * 255 + .5).astype(np.uint8)).save(f'{out}/{n}.webp', quality=q, method=6); info[n] = dict(mean=[round(float(x), 4) for x in m])
    if nor is not None: Image.fromarray((np.clip(nor, 0, 1) * 255 + .5).astype(np.uint8)).save(f'{out}/{n}_n.webp', quality=88, method=6); info[n]['n'] = 1
def nmap(h, k):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k; dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k; n = np.dstack([-dx, dy, np.ones_like(h)]); return n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5
def noise(s, sig): a = gaussian_filter(rng.normal(size=(s, s)), sig, mode='wrap'); return a / a.std()
def tiles(s, n, joint, base, var, joint_c, mottle, bevel=1.6):
    y, x = np.mgrid[0:s, 0:s]; c = s / n; dx = np.minimum(x % c, c - x % c); dy = np.minimum(y % c, c - y % c); d = np.minimum(dx, dy); g = np.clip((d - joint) / 1.2, 0, 1)
    t = rng.normal(size=(n, n))[(y // c).astype(int) % n, (x // c).astype(int) % n] * var; a = (base + t)[..., None] * (1 + mottle)
    a = a * g[..., None] + np.array(joint_c) * (1 - g[..., None]); h = np.clip((d - joint) / (bevel * 2), 0, 1); return a, nmap(gaussian_filter(h, .8, mode='wrap'), 1.1)
S = 1024
cloud = noise(S, 60) * .5 + noise(S, 22) * .3 + noise(S, 6) * .12; vein = np.exp(-np.abs(noise(S, 34)) * 14) * .5; fine = noise(S, .8)
a, n = tiles(S, 2, 1.2, .80, .008, (.62, .61, .59), ((cloud * .016 - vein * .035 + fine * .006)[..., None] * [1, 1.02, 1.06])); save('tile', a, n)
sp = np.clip(noise(S, 1.1) - 1.1, 0, 1) * .16 - np.clip(noise(S, 1.4) - 1.2, 0, 1) * .16
a, n = tiles(S, 2, 1.6, .66, .015, (.42, .42, .41), ((cloud * .025 + sp + fine * .02)[..., None])); save('walktile', a, n)
a, n = tiles(512, 2, 1.4, .60, .02, (.40, .40, .39), ((noise(512, 20) * .03 + noise(512, 1) * .02)[..., None])); save('wctile', a, n)
a, n = tiles(512, 3, 1.1, .86, .006, (.68, .68, .66), ((noise(512, 40) * .008)[..., None])); save('wcwall', a, n)
b = load('wall.brick-red_diff'); g = b.mean(2, keepdims=True); save('brick', (b * .82 + g * .18), load('wall.brick-red_nor_gl'))
o = load('floor.oak_diff'); save('wood', o, load('floor.oak_nor_gl')); o = load('floor.oak-herringbone_diff'); save('herring', o, load('floor.oak-herringbone_nor_gl'))
# soffit boards: five tongue-and-groove planks per tile, cut from the oak map
W = load('wall.oak_diff', 512); y, x = np.mgrid[0:512, 0:512]; k = (y // 64); a = np.stack([W[(x + k * 137) % 512, (y * 2 + k * 191) % 512, c] for c in range(3)], 2); a *= (1 + rng.normal(size=8)[k] * .06)[..., None]; d = np.minimum(y % 64, 63 - y % 64); g = np.clip(d / 2.2, 0, 1); a *= (.25 + .75 * g)[..., None]; save('boards', a, nmap(gaussian_filter(g, .7, mode='wrap'), 1.2))
p = load('wall.plaster-white_diff', S); l = p.mean(2); l = l / gaussian_filter(l, 90, mode='wrap'); l = l / l.mean()
save('concrete', ((.62 * (1 + (l - 1) * .9 + cloud * .03 + fine * .015))[..., None] * [1, .995, .98]), load('wall.plaster-white_nor_gl', 512)); 
save('paint', np.ones((8, 8, 3)) * .9, .5 + (load('wall.plaster-white_nor_gl', 512) - .5) * [.35, .35, 1])
ag = noise(S, .9) * .5 + noise(S, 1.8) * .5; h = gaussian_filter(np.abs(noise(S, 1.3)), .6, mode='wrap')
save('asphalt', (.36 * (1 + ag * .16 + cloud * .05))[..., None] * [1, 1, 1.01], nmap(h, .55))
# brushed concrete paving with saw-cut joints every 3 m
y, x = np.mgrid[0:S, 0:S]; d = np.minimum(np.minimum(x, S - x), np.minimum(y, S - y)); g = np.clip((d - 1.5) / 1.5, 0, 1); st = gaussian_filter(rng.normal(size=(S, S)), (0.6, 14), mode='wrap'); st /= st.std()
a = .56 * (1 + (l - 1) * .8 + cloud * .045 + st * .022 + fine * .02); save('pave', (a * (.35 + .65 * g))[..., None] * [1, .99, .965], nmap(gaussian_filter(g * 2 + st * .06, .7, mode='wrap'), .8))
gr = noise(S, 1.2) * .5 + noise(S, 5) * .35 + noise(S, 40) * .3; save('grass', np.clip(np.array([.33, .40, .20]) * (1 + gr[..., None] * .22), 0, 1))
rb = np.clip(noise(512, .7) - 1.6, 0, 1); save('rubber', (.30 + rb * .28)[..., None] * [1, 1, 1], nmap(noise(512, 1) * .3, .3))
Image.open(f'{out}/asphalt_n.webp').resize((512, 512), Image.LANCZOS).save(f'{out}/asphalt_n.webp', quality=80, method=6)
json.dump(info, open(f'{out}/textures.json', 'w')); print({k: v['mean'] for k, v in info.items()})
