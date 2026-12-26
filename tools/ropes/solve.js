// Finds a short way out by trying drags: which rope, where to hold it, where to take it.
const { Hand } = require('../../static/play/js/ropes/sim.js');
const P = (sim, r, k) => [sim.x[sim.ropes[r].at + k], sim.y[sim.ropes[r].at + k]],
  T = (v) => Math.round(v * 10) / 10;
const one = (sim, m) => {
  const h = new Hand(sim, [m]);
  while (h.step()) sim.wind();
};
function tries(sim, rnd, wide) {
  const out = [];
  sim.ropes.forEach((r, i) => {
    if (r.gone || !sim.crossed(i)) return;
    const cr = sim.cross.filter((c) => c.a !== c.b && (c.a === i || c.b === i)).map((c) => (c.a === i ? c.sa : c.sb)),
      holds = new Set();
    for (const k of [0, r.n - 1]) if (sim.w[r.at + k]) holds.add(k);
    for (const s of cr) for (const d of [-2, 3]) holds.add(Math.max(1, Math.min(r.n - 2, Math.round(s + d))));
    const scr = sim.w[r.at] ? r.n - 1 : 0,
      [sx, sy] = P(sim, i, scr);
    for (const k of holds) {
      if (!sim.w[r.at + k]) continue;
      const [x, y] = P(sim, i, k);
      for (let a = 0; a < (wide ? 10 : 7); a++) {
        const an = (a / (wide ? 10 : 7)) * 6.283 + rnd() * 0.6;
        for (const l of wide ? [25, 50, 80] : [30, 65]) {
          const tx = x + Math.cos(an) * l,
            ty = y + Math.sin(an) * l;
          if (tx < 3 || ty < 3 || tx > 97 || ty > 123) continue;
          out.push([i, k, T(tx), T(ty)]);
        }
      }
      out.push([i, k, T(sx + (50 - sx) * 0.12), T(sy + (63 - sy) * 0.12)]);
    }
  });
  return out;
}
const score = (sim) => {
  let s = sim.count() * 10;
  sim.ropes.forEach((r, i) => {
    if (r.gone) s -= 6;
  });
  return s;
};
function solve(sim, rnd, { most = 12, ms = 9000 } = {}) {
  const t0 = Date.now(),
    moves = [],
    first = sim.save();
  while (sim.ropes.some((r) => !r.gone) && moves.length < most && Date.now() - t0 < ms) {
    const here = sim.save(),
      before = score(sim);
    let best = null;
    let c = tries(sim, rnd, moves.length && moves.at(-1).stuck);
    for (let i = c.length - 1; i > 0; i--) {
      const j = Math.floor(rnd() * (i + 1));
      [c[i], c[j]] = [c[j], c[i]];
    }
    c = c.slice(0, 70);
    for (const m of c) {
      sim.load(here);
      one(sim, m);
      const v = score(sim) + rnd() * 2;
      if (!best || v < best.v) best = { v, m, after: sim.save() };
      if (Date.now() - t0 > ms) break;
    }
    if (!best) break;
    sim.load(best.after);
    moves.push({ m: best.m, v: best.v, stuck: best.v > before - 5 });
  }
  const done = sim.ropes.every((r) => r.gone);
  sim.load(first);
  return { done, n: moves.length, moves: moves.map((m) => m.m) };
}
const replay = (sim, moves) => {
  const h = new Hand(sim, moves);
  while (h.step()) sim.wind();
  return sim.clear();
};
module.exports = { solve, replay };
