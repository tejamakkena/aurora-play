/* Writes static/play/js/ropes/boards.json from the boards that make.js found.
 *
 *   node tools/ropes/pack.js folder
 *
 * 100 levels for one person, easier ones first, and eight boards for a room at
 * each number of ropes. A rope is its points as base64 (16-bit, hundredths),
 * like the ropes that travel between phones.
 */
const fs = require('fs'), path = require('path');
const OUT = path.join(__dirname, '../../static/play/js/ropes/boards.json');
const SETS = [['Learn', { 2: 4, 3: 10 }], ['Woven', { 4: 21 }], ['Crowded', { 5: 25 }], ['Knotted', { 6: 24 }], ['Expert', { 7: 8, 8: 8 }]];

function read(folder, kind) {
  return fs.readdirSync(folder).filter((f) => f.startsWith(kind + '-')).sort()
    .flatMap((f) => fs.readFileSync(path.join(folder, f), 'utf8').split('\n').filter(Boolean).map(JSON.parse))
    .sort((a, b) => a.b - b.b || a.x - b.x);
}
function text(points) {                                        // make.js counts in tenths
  const raw = Buffer.alloc(points.length * 2);
  points.forEach((v, i) => raw.writeInt16LE(v * 10, i * 2));
  return raw.toString('base64');
}
const short = (l) => ({ b: l.b, m: l.m, r: l.r.map((r) => ({ s: r.s.join(''), p: text(r.p) })) });
/** So many of them, spread evenly from the easiest to the hardest. */
const some = (list, n) => (list.length <= n ? list : Array.from({ length: n }, (_, i) => list[Math.round(i * (list.length - 1) / (n - 1))]));

function pack(folder) {
  const levels = [], sets = [], rooms = {};
  for (const [name, sizes] of SETS) {
    for (const [ropes, n] of Object.entries(sizes)) levels.push(...some(read(folder, 's' + ropes), n));
    sets.push({ title: name, last: levels.length });
  }
  for (const n of [4, 5, 6, 7, 8]) rooms[n] = some(read(folder, 'r' + n), 8).map(short);
  return { sets, levels: levels.map(short), rooms };
}
if (require.main === module) {
  const boards = pack(process.argv[2]);
  fs.writeFileSync(OUT, JSON.stringify(boards) + '\n');
  console.log(boards.levels.length, 'levels,', Object.values(boards.rooms).map((r) => r.length).join('+'), 'for rooms');
}
module.exports = { pack };
