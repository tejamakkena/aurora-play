/* Finds boards for Knot Alone and a way to clear each one.
 *
 *   node tools/ropes/make.js folder worker seconds
 *
 * Run a few at once, each with its own worker number: every one adds what it
 * finds to folder/<kind><ropes>-<worker>.jsonl, until there are enough of each
 * kind. Then tools/ropes/pack.js picks from them. "s" boards are levels for one
 * person, and some of their ropes are screwed down at both ends; "r" boards are
 * for a room, where every rope has a loose end.
 */
const fs = require('fs'), path = require('path');
const { lay, settle, setSeed, rnd, text } = require('./lay.js');
const { solve, replay } = require('./solve.js');
const { Sim } = require('../../static/play/js/ropes/sim.js');

const WANT = { s2: 4, s3: 10, s4: 21, s5: 25, s6: 24, s7: 8, s8: 8, r4: 8, r5: 8, r6: 8, r7: 8, r8: 8 };
const CROSSINGS = { 2: [2, 4], 3: [2, 5], 4: [3, 8], 5: [5, 11], 6: [6, 13], 7: [8, 15], 8: [8, 17] };
const LEAST = { 2: 1, 3: 1, 4: 2, 5: 2, 6: 3, 7: 3, 8: 3 };                // pulls: fewer than this is dull

function read(board) {
  return new Sim(board.r.map((r) => {
    const pts = [];
    for (let i = 0; i < r.p.length; i += 3) pts.push([r.p[i] / 10, r.p[i + 1] / 10, r.p[i + 2] / 10]);
    return { screws: r.s, pts };
  }));
}

/** One try. Null when the ropes don't settle, are hard to read, or can't be cleared. */
function board(kind) {
  const n = +kind[1];
  const bars = kind[0] === 's' && n > 3 && rnd() < 0.4 ? (n > 6 && rnd() < 0.4 ? 2 : 1) : 0;
  const laid = lay({ ropes: n, bars, barLate: rnd() < 0.5, len: n < 4 ? [26, 36] : n < 7 ? [25, 38] : [22, 34], cross: CROSSINGS[n], turns: n < 3 ? 2 : 3 });
  if (!laid) return null;
  const settled = settle(laid);
  if (!settled.ok || settled.bad) return null;
  const made = { r: text(settled.sim).map((r) => ({ s: r.s, p: r.p.flat() })) }, sim = read(made);
  for (let f = 0; f < 60; f++) sim.step();                                 // it has to lie still when it is dealt
  if (sim.count() !== settled.sim.count() || sim.cross.some((c) => c.a !== c.b && c.dz * c.over < 2)) return null;
  let best = null;
  for (let t = 0; t < (n < 6 ? 2 : 1); t++) {
    const way = solve(read(made), rnd, { ms: n < 5 ? 6000 : n < 7 ? 14000 : 24000, most: best ? best.n - 1 : n + 3 });
    if (way.done && (!best || way.n < best.n)) best = way;
    if (!best) return null;
  }
  if (best.n < LEAST[n] || !replay(read(made), best.moves)) return null;
  return { b: best.n, x: sim.count(), m: best.moves, r: made.r };
}

if (require.main === module) {
  const [folder, worker, seconds] = process.argv.slice(2), until = Date.now() + seconds * 1000;
  const have = (kind) => fs.readdirSync(folder).filter((f) => f.startsWith(kind + '-'))
    .reduce((n, f) => n + fs.readFileSync(path.join(folder, f), 'utf8').split('\n').filter(Boolean).length, 0);
  setSeed((Date.now() % 1e7) * 8 + worker * 7919);
  while (Date.now() < until) {
    const open = Object.keys(WANT).filter((kind) => have(kind) < WANT[kind]);
    if (!open.length) break;
    const kind = open[Math.floor(rnd() * open.length)], found = board(kind);
    if (found) fs.appendFileSync(path.join(folder, `${kind}-${worker}.jsonl`), JSON.stringify(found) + '\n');
  }
}
module.exports = { board, read };
