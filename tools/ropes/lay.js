// Lays ropes on the tray in turns, so later pieces lie over earlier ones, and lets them settle.
const S = require('../../static/play/js/ropes/sim.js'),
  { W, H, R, SEG } = S;
let seed = 1;
const rnd = () => {
  seed |= 0;
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const setSeed = (s) => (seed = s);
const M = 9;
function perimeter(t) {
  const w = W - 2 * M,
    h = H - 2 * M,
    p = 2 * (w + h);
  t = (((t % 1) + 1) % 1) * p;
  if (t < w) return [M + t, M, Math.PI / 2];
  t -= w;
  if (t < h) return [W - M, M + t, Math.PI];
  t -= h;
  if (t < w) return [W - M - t, H - M, -Math.PI / 2];
  t -= w;
  return [M, H - M - t, 0];
}
function wander(start, n) {
  // smooth random line of n points
  let [x, y, a] = start;
  a += (rnd() - 0.5) * 1;
  let c = (rnd() - 0.5) * 0.1;
  const p = [[x, y]];
  for (let i = 1; i < n; i++) {
    c += (rnd() - 0.5) * 0.07;
    c = Math.max(-0.2, Math.min(0.2, c));
    let tx = 0,
      ty = 0;
    const m = 17;
    if (x < m) tx += 1;
    if (x > W - m) tx -= 1;
    if (y < m) ty += 1;
    if (y > H - m) ty -= 1;
    if ((tx || ty) && i > 4) {
      const want = Math.atan2(ty, tx);
      let d = Math.atan2(Math.sin(want - a), Math.cos(want - a));
      c = c * 0.7 + Math.sign(d) * Math.min(0.24, Math.abs(d) * 0.2) * 0.5;
    }
    a += c;
    x += Math.cos(a) * SEG;
    y += Math.sin(a) * SEG;
    p.push([x, y]);
  }
  return p;
}
function bar() {
  const t = rnd(),
    A = perimeter(t),
    B = perimeter(t + 0.35 + rnd() * 0.3),
    d = Math.hypot(A[0] - B[0], A[1] - B[1]),
    n = Math.round(d / SEG) + 1,
    p = [],
    b = 0,
    nx = -(B[1] - A[1]) / d,
    ny = (B[0] - A[0]) / d;
  for (let i = 0; i < n; i++) {
    const u = i / (n - 1),
      o = Math.sin(u * Math.PI) * b;
    p.push([A[0] + (B[0] - A[0]) * u + nx * o, A[1] + (B[1] - A[1]) * u + ny * o]);
  }
  return p;
}
const X = (p, q, r, s) => {
  const dx = q[0] - p[0],
    dy = q[1] - p[1],
    fx = s[0] - r[0],
    fy = s[1] - r[1],
    det = dx * fy - dy * fx;
  if (!det) return null;
  const ex = r[0] - p[0],
    ey = r[1] - p[1],
    t = (ex * fy - ey * fx) / det,
    u = (ex * dy - ey * dx) / det;
  return t >= 0 && t < 1 && u >= 0 && u < 1 ? [t, u, Math.abs(det) / 9] : null;
};
function meet(a, b, self) {
  const o = [];
  for (let i = 0; i < a.length - 1; i++)
    for (let j = self ? i + 3 : 0; j < b.length - 1; j++) {
      const h = X(a[i], a[i + 1], b[j], b[j + 1]);
      if (h) o.push([i + h[0], j + h[1], h[2]]);
    }
  return o;
}
/** null when the line would be hard to read */
function fits(p, others, o) {
  for (const q of p) if (q[0] < 7 || q[1] < 7 || q[0] > W - 7 || q[1] > H - 7) return null;
  const mine = [];
  const self = meet(p, p, true);
  if (self.length > (o.loops || 0)) return null;
  for (const c of self) if (c[2] < 0.6 || c[0] < 4 || c[1] > p.length - 5) return null;
  let all = self.flatMap((c) => [c[0], c[1]]);
  const per = [];
  for (const q of others) {
    const m = meet(p, q);
    if (m.length > 3) return null;
    for (const c of m) {
      if (c[2] < 0.62 || c[0] < 3 || c[1] < 3 || c[0] > p.length - 4 || c[1] > q.length - 4) return null;
    }
    all.push(...m.map((c) => c[0]));
    per.push(m.length);
    const on = m.map((c) => c[1]);
    q.cr = q.cr || [];
    for (const v of on) for (const u of q.cr) if (Math.abs(u - v) < 2.6) return null;
    // side by side for a stretch
    for (let i = 0; i < p.length; i++)
      for (let j = 0; j < q.length; j++) {
        const d = Math.hypot(p[i][0] - q[j][0], p[i][1] - q[j][1]);
        if (d < 6.2 && !m.some((c) => Math.abs(c[0] - i) + Math.abs(c[1] - j) < 6)) return null;
        if ((i === 0 || i === p.length - 1 || j === 0 || j === q.length - 1) && d < 8.5) return null;
      }
    mine.push(on);
  }
  for (let i = 0; i < p.length; i++)
    for (let j = i + 7; j < p.length; j++)
      if (Math.hypot(p[i][0] - p[j][0], p[i][1] - p[j][1]) < 6.2 && !self.some((c) => Math.abs(c[0] - i) + Math.abs(c[1] - j) < 6))
        return null;
  all.sort((a, b) => a - b);
  for (let i = 1; i < all.length; i++) if (all[i] - all[i - 1] < 2.6) return null;
  return { on: mine, n: all.length, per };
}
function lay(o) {
  // o: ropes, bars, len, cross[min,max], stages
  for (let tries = 0; tries < 400; tries++) {
    const L = [];
    let ok = true;
    const base = rnd();
    for (let k = 0; k < o.ropes && ok; k++) {
      const isBar = k < (o.bars || 0);
      let got = null;
      for (let t = 0; t < 700 && !got; t++) {
        const len = o.len[0] + Math.floor(rnd() * (o.len[1] - o.len[0] + 1));
        const p = isBar ? bar() : wander(perimeter(base + (k + (rnd() - 0.5) * 0.5) / o.ropes), len),
          f = fits(
            p,
            L.map((l) => l.p),
            o,
          );
        if (!f) continue;
        if (k && !f.per.some((v) => v)) continue;
        if (isBar && k && f.n) continue;
        got = [p, f];
      }
      if (!got) {
        ok = false;
        break;
      }
      got[1].on.forEach((v, i) => L[i].p.cr.push(...v));
      got[0].cr = meet(got[0], got[0], true).flatMap((c) => [c[0], c[1]]);
      for (const q of L) got[0].cr.push(...meet(got[0], q.p).map((c) => c[0]));
      L.push({ p: got[0], bar: isBar });
    }
    if (!ok) continue;
    let total = 0;
    const deg = L.map(() => 0);
    for (let i = 0; i < L.length; i++)
      for (let j = 0; j < i; j++) {
        const c = meet(L[i].p, L[j].p).length;
        total += c;
        if (c) {
          deg[i]++;
          deg[j]++;
        }
      }
    if (total < o.cross[0] || total > o.cross[1] || deg.some((d) => !d)) continue;
    // turns: pieces between crossings, laid in rounds; a bar goes down in one piece, early
    const order = L.map((_, i) => i);
    for (let i = order.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      [order[i], order[j]] = [order[j], order[i]];
    }
    const time = L.map((l, i) => {
      const at = order.indexOf(i),
        n = l.p.length;
      if (l.bar) return () => (o.barLate ? at / 20 + Math.floor(o.turns / 2) : -1 + at / 20);
      const cut = [];
      for (let c = 1; c < o.turns; c++) {
        const w = (c * n) / o.turns;
        let b = w,
          bd = 1e9;
        const cr = [...l.p.cr].sort((a, b) => a - b);
        for (let s = 2; s < n - 2; s += 0.5) {
          const near = Math.min(...cr.map((v) => Math.abs(v - s)));
          const d = Math.abs(s - w) - Math.min(near, 2.5) * 4;
          if (d < bd) {
            bd = d;
            b = s;
          }
        }
        cut.push(b);
      }
      return (s) => cut.filter((c) => s > c).length + at / 20;
    });
    return { L, time };
  }
  return null;
}
function settle(g) {
  const ropes = g.L.map((l) => ({ screws: [1, l.bar ? 1 : 0], pts: l.p.map((q) => [q[0], q[1], R]) })),
    sim = new S.Sim(ropes);
  for (const c of sim.cross) c.over = g.time[c.a](c.sa) > g.time[c.b](c.sb) ? 1 : -1;
  // lift each piece that lies over another, then let go
  const want = sim.cross.map((c) => [c.a, c.b, c.over]).join();
  for (let r = 0; r < 30; r++)
    for (const c of sim.cross) {
      const top = c.over > 0 ? [c.a, c.sa] : [c.b, c.sb],
        low = c.over > 0 ? [c.b, c.sb] : [c.a, c.sa];
      const zl = sim.z[sim.ropes[low[0]].at + Math.round(low[1])],
        t = sim.ropes[top[0]];
      for (let k = -2; k <= 3; k++) {
        const i = t.at + Math.floor(top[1]) + k;
        if (i >= t.at && i < t.at + t.n && sim.w[i]) sim.z[i] = Math.max(sim.z[i], zl + 2 * R - (Math.abs(k - 0.5) - 0.5) * 1.4);
      }
    }
  for (let f = 0; f < 240; f++) {
    sim.rest = 0;
    sim.step();
  }
  const now = sim.cross.map((c) => [c.a, c.b, c.over]).join();
  return { sim, ok: want === now, bad: [...sim.x, ...sim.y, ...sim.z].some((v) => !isFinite(v)) };
}
const text = (sim) =>
  sim.ropes.map((r) => {
    const p = [];
    for (let k = 0; k < r.n; k++) p.push([sim.x[r.at + k], sim.y[r.at + k], sim.z[r.at + k]].map((v) => Math.round(v * 10)));
    return { s: [sim.w[r.at] ? 0 : 1, sim.w[r.at + r.n - 1] ? 0 : 1], p };
  });
module.exports = { lay, settle, setSeed, rnd, text };
