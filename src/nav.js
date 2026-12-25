// Walking: collision against the plan's walls, stairs and ramps as slopes, point queries for furnishing.
export function inPoly(x, y, p) { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const a = p[i], b = p[j]; if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; }
export function polyArea(p) { let s = 0; for (let i = 0, j = p.length - 1; i < p.length; j = i++) s += p[j][0] * p[i][1] - p[i][0] * p[j][1]; return Math.abs(s / 2); }
export class Nav {
  constructor(plan) {
    this.floors = plan.floors.map(f => ({ ...f, b: bounds(f.p) })); this.obst = plan.obst.map(o => ({ ...o, b: bounds(o.p) })); this.open = new Set(); this.extra = [];
  }
  height(x, y, z, up = .55, down = 1.2) {
    let best = null;
    for (const f of this.floors) {
      if (x < f.b[0] || x > f.b[2] || y < f.b[1] || y > f.b[3] || !inPoly(x, y, f.p) || f.holes.some(h => inPoly(x, y, h))) continue;
      let h = f.z; if (f.s) { const [x0, y0, z0, x1, y1, z1] = f.s, dx = x1 - x0, dy = y1 - y0; h = z0 + (z1 - z0) * Math.max(0, Math.min(1, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy))); }
      if (h <= z + up && h >= z - down && (best === null || h > best)) best = h;
    }
    return best;
  }
  near(x, y, z, r, fn) { for (const L of [this.obst, this.extra]) for (const o of L) { if (o.part && this.open.has(o.part)) continue; if (o.z[1] < z + .3 || o.z[0] > z + 1.7) continue; if (x < o.b[0] - r || x > o.b[2] + r || y < o.b[1] - r || y > o.b[3] + r) continue; fn(o); } }
  push(x, y, z, r) {
    for (let it = 0; it < 4; it++) {
      let hit = false;
      this.near(x, y, z, r, o => { const q = closest(x, y, o.p), ins = inPoly(x, y, o.p); let dx = x - q[0], dy = y - q[1], d = Math.hypot(dx, dy); if (!ins && d >= r) return; if (d < 1e-6) { dx = 1; dy = 0; d = 1; } const k = ins ? -(r + d) / d : (r - d) / d; x += dx * k; y += dy * k; hit = true; });
      if (!hit) break;
    }
    return [x, y];
  }
  clear(x, y, z, r) { let ok = true; this.near(x, y, z, r, o => { if (ok && (inPoly(x, y, o.p) || Math.hypot(...sub([x, y], closest(x, y, o.p))) < r)) ok = false; }); return ok; }
  // moves p = {x, y, z} by dx, dy in small steps
  move(p, dx, dy, r = .24) {
    const n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / .1)); let moved = false;
    for (let i = 0; i < n; i++) {
      const [x, y] = this.push(p.x + dx / n, p.y + dy / n, p.z, r); let h = null; for (const [a, b] of [[0, 0], [.06, 0], [-.06, 0], [0, .06], [0, -.06]]) { h = this.height(x + a, y + b, p.z); if (h !== null) break; }
      if (h === null || Math.hypot(x - p.x, y - p.y) > .4) return moved; if (Math.hypot(x - p.x, y - p.y) > 1e-4) moved = true; p.x = x; p.y = y; p.z = h;
    }
    return moved;
  }
}
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
export function bounds(p) { const xs = p.map(a => a[0]), ys = p.map(a => a[1]); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; }
function closest(x, y, p) { let best = 1e9, q = p[0]; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const a = p[j], b = p[i], dx = b[0] - a[0], dy = b[1] - a[1], t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1))), cx = a[0] + dx * t, cy = a[1] + dy * t, d = (cx - x) ** 2 + (cy - y) ** 2; if (d < best) { best = d; q = [cx, cy]; } } return q; }
