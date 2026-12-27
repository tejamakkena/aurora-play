/* Knot Alone: free ropes on a tray. Each rope is a chain of points in three dimensions that
   can be held anywhere. Ropes lie over and under each other and never pass
   through; seen from above, two ropes that meet are "crossed". A rope that
   nothing crosses winds back into its screw.
   Units: the tray is 100 wide. z is up. */
var RopeSim = (function () {
  'use strict';
  var W = 100, H = 126, R = 2.1, SEG = 3, EDGE = 4, SUB = 8, LIFT = 9.5, D = 2 * R;
  var REACH = 0.62;                       // how far a held point may go in one small step

  function Sim(ropes) {
    this.ropes = [];                      // {n, at, screws:[bool,bool], gone}
    var n = 0, i, k, r;
    for (i = 0; i < ropes.length; i++) n += ropes[i].pts.length;
    this.n = n;
    this.x = new Float64Array(n); this.y = new Float64Array(n); this.z = new Float64Array(n);
    this.px = new Float64Array(n); this.py = new Float64Array(n); this.pz = new Float64Array(n);
    this.vx = new Float64Array(n); this.vy = new Float64Array(n); this.vz = new Float64Array(n);
    this.w = new Float64Array(n); this.of = new Int16Array(n);
    for (i = 0, n = 0; i < ropes.length; i++) {
      r = ropes[i];
      this.ropes.push({ n: r.pts.length, at: n, screws: [!!r.screws[0], !!r.screws[1]], gone: false });
      for (k = 0; k < r.pts.length; k++, n++) {
        this.x[n] = r.pts[k][0]; this.y[n] = r.pts[k][1]; this.z[n] = r.pts[k][2] || R;
        this.w[n] = 1; this.of[n] = i;
      }
      if (r.screws[0]) this.w[n - r.pts.length] = 0;
      if (r.screws[1]) this.w[n - 1] = 0;
    }
    this.held = [];                       // {rope, k, x, y}
    this.cross = [];                      // {a, b, sa, sb, over}: over is 1 when a lies on b
    this.slips = 0;
    this.rest = 0;
    this.look();
  }
  var P = Sim.prototype;

  P.save = function () {
    return { x: this.x.slice(), y: this.y.slice(), z: this.z.slice(), gone: this.ropes.map(function (r) { return r.gone; }),
      cross: this.cross.map(function (c) { return { a: c.a, b: c.b, sa: c.sa, sb: c.sb, over: c.over }; }) };
  };
  P.load = function (s) {
    this.x.set(s.x); this.y.set(s.y); this.z.set(s.z);
    this.vx.fill(0); this.vy.fill(0); this.vz.fill(0);
    this.ropes.forEach(function (r, i) { r.gone = s.gone[i]; });
    this.cross = s.cross.map(function (c) { return { a: c.a, b: c.b, sa: c.sa, sb: c.sb, over: c.over }; });
    this.held = []; this.rest = 0; this.look();
  };

  // ---- where ropes cross, seen from above. A crossing keeps who is on top for
  // as long as it lasts, however far the ropes slide.
  P.look = function () {
    var now = [], me = this, x = this.x, y = this.y, z = this.z, ro = this.ropes, a, b, i, j;
    for (a = 0; a < ro.length; a++) {
      if (ro[a].gone) continue;
      for (b = a; b < ro.length; b++) {
        if (ro[b].gone) continue;
        var A = ro[a].at, B = ro[b].at, na = ro[a].n - 1, nb = ro[b].n - 1;
        for (i = 0; i < na; i++) {
          var p = A + i, x1 = x[p], y1 = y[p], dx = x[p + 1] - x1, dy = y[p + 1] - y1;
          for (j = a === b ? i + 3 : 0; j < nb; j++) {
            var q = B + j, ex = x[q] - x1, ey = y[q] - y1;
            if (ex > 9 || ex < -9 || ey > 9 || ey < -9) continue;
            var fx = x[q + 1] - x[q], fy = y[q + 1] - y[q], det = dx * fy - dy * fx;
            if (det === 0) continue;
            var t = (ex * fy - ey * fx) / det, u = (ex * dy - ey * dx) / det;
            if (t < 0 || t >= 1 || u < 0 || u >= 1) continue;
            var za = z[p] + (z[p + 1] - z[p]) * t, zb = z[q] + (z[q + 1] - z[q]) * u;
            now.push({ a: a, b: b, sa: i + t, sb: j + u, over: 0, dz: za - zb });
          }
        }
      }
    }
    var old = this.cross, used = [];
    // nearest pairs first
    var pairs = [];
    now.forEach(function (c, i) {
      old.forEach(function (o, j) {
        if (o.a !== c.a || o.b !== c.b) return;
        var d = Math.abs(o.sa - c.sa) + Math.abs(o.sb - c.sb);
        if (d < 5) pairs.push([d, i, j]);
      });
    });
    pairs.sort(function (p, q) { return p[0] - q[0]; });
    pairs.forEach(function (p) { if (!now[p[1]].over && !used[p[2]]) { used[p[2]] = true; now[p[1]].over = old[p[2]].over; } });
    now.forEach(function (c) { if (!c.over) c.over = me.newOver(c); });
    this.cross = now;
    // two hooked ropes that came apart without an end going by: a slip
    this.lost = old.filter(function (o, j) { return !used[j] && o.a !== o.b; });
    this.byPair = {};
    now.forEach(function (c) { var k = c.a * 32 + c.b; (me.byPair[k] = me.byPair[k] || []).push(c); });
  };
  /** Who goes on top where two ropes first meet: the held one, unless its end is on the way back under. */
  P.newOver = function (c) {
    var a = this.wish(c.a, c.sa, c.b), b = c.a === c.b ? 0 : this.wish(c.b, c.sb, c.a);
    if (a && !b) return a;
    if (b && !a) return -b;
    return c.dz >= 0 ? 1 : -1;
  };
  /** 1 or -1: the side on which a held rope passes another, 0 when it isn't held. */
  P.wish = function (rope, s, other) {
    var h = null, i;
    for (i = 0; i < this.held.length; i++) if (this.held[i].rope === rope) h = this.held[i];
    if (!h) return 0;
    if (h.back && h.back.other === other && Math.abs(s - h.k) < 9) return h.back.over;
    return 1;
  };
  /** The crossing next to a held end, which that end undoes by going back over or under. */
  P.plan = function () {
    var me = this;
    this.held.forEach(function (h) {
      var r = me.ropes[h.rope], best = 1e9;
      h.back = null; h.low = false;
      var end = h.k === 0 || h.k === r.n - 1;
      me.cross.forEach(function (c) {
        var s, over, other;
        if (c.a === h.rope) { s = c.sa; over = c.over; other = c.b; if (c.b === h.rope && Math.abs(c.sb - h.k) < Math.abs(s - h.k)) { s = c.sb; over = -c.over; } }
        else if (c.b === h.rope) { s = c.sb; over = -c.over; other = c.a; } else return;
        var d = Math.abs(s - h.k);
        if (end && d < best) { best = d; h.back = { other: other, over: over }; }
        if (over < 0 && d < (end ? 4 : 5)) h.low = true;
      });
      if (h.back && h.back.over < 0) {     // near the rope it has to go back under
        var o = me.ropes[h.back.other], hx = me.x[r.at + h.k], hy = me.y[r.at + h.k];
        for (var i = 0; i < o.n; i++) {
          if (h.back.other === h.rope && Math.abs(i - h.k) < 6) continue;
          var dx = me.x[o.at + i] - hx, dy = me.y[o.at + i] - hy;
          if (dx * dx + dy * dy < 150) { h.low = true; break; }
        }
      }
    });
  };

  P.crossed = function (rope) {
    return this.cross.some(function (c) { return c.a !== c.b && (c.a === rope || c.b === rope); });
  };
  P.count = function () { return this.cross.filter(function (c) { return c.a !== c.b; }).length; };

  // ---- pairs of pieces that may touch in the next few small steps
  P.pairs = function () {
    var out = [], x = this.x, y = this.y, n = this.n, of = this.of, ro = this.ropes, far = D + SEG + 4.2, list = [], i, j;
    for (i = 0; i < n - 1; i++) if (of[i] === of[i + 1] && !ro[of[i]].gone) list.push(i);
    var cell = 10, cols = 14, grid = {};
    list.forEach(function (i) { var k = Math.floor((x[i] + 20) / cell) + cols * Math.floor((y[i] + 20) / cell); (grid[k] = grid[k] || []).push(i); });
    list.forEach(function (i) {
      var gx = Math.floor((x[i] + 20) / cell), gy = Math.floor((y[i] + 20) / cell);
      for (var ax = gx - 1; ax <= gx + 1; ax++) for (var ay = gy - 1; ay <= gy + 1; ay++) {
        var g = grid[ax + cols * ay]; if (!g) continue;
        for (var m = 0; m < g.length; m++) {
          j = g[m]; if (j <= i || (of[i] === of[j] && j < i + 4)) continue;
          var dx = x[i] + x[i + 1] - x[j] - x[j + 1], dy = y[i] + y[i + 1] - y[j] - y[j + 1];
          if (dx * dx + dy * dy < 4 * far * far) out.push(i, j);
        }
      }
    });
    this.near = out;
  };

  /** What is known of who lies on top where these two pieces are: 1, -1, or 0. sure: a crossing is right here. */
  P.side = function (i, j) {
    var a = this.of[i], b = this.of[j], sa = i - this.ropes[a].at + 0.5, sb = j - this.ropes[b].at + 0.5;
    var list = this.byPair[a * 32 + b], best = 6, over = 0, k, c, d;
    if (list) for (k = 0; k < list.length; k++) {
      c = list[k]; d = Math.abs(c.sa - sa) + Math.abs(c.sb - sb);
      if (d < best) { best = d; over = c.over; }
    }
    this.gap = best;
    if (over) return over;
    var wa = this.wish(a, sa, b), wb = a === b ? 0 : this.wish(b, sb, a);
    this.gap = 99;
    return wa && !wb ? wa : wb && !wa ? -wb : 0;
  };

  P.touch = function () {
    var near = this.near, x = this.x, y = this.y, z = this.z, w = this.w;
    for (var m = 0; m < near.length; m += 2) {
      var i = near[m], j = near[m + 1];
      var ax = x[i], ay = y[i], az = z[i], bx = x[j], by = y[j], bz = z[j];
      var ux = x[i + 1] - ax, uy = y[i + 1] - ay, uz = z[i + 1] - az, vx = x[j + 1] - bx, vy = y[j + 1] - by, vz = z[j + 1] - bz;
      var rx = ax - bx, ry = ay - by, rz = az - bz;
      var a = ux * ux + uy * uy + uz * uz, e = vx * vx + vy * vy + vz * vz, f = vx * rx + vy * ry + vz * rz, c = ux * rx + uy * ry + uz * rz, b = ux * vx + uy * vy + uz * vz;
      var den = a * e - b * b, s = den > 1e-6 ? (b * f - c * e) / den : 0.5; s = s < 0 ? 0 : s > 1 ? 1 : s;
      var t = (b * s + f) / e;
      if (t < 0) { t = 0; s = -c / a; s = s < 0 ? 0 : s > 1 ? 1 : s; } else if (t > 1) { t = 1; s = (b - c) / a; s = s < 0 ? 0 : s > 1 ? 1 : s; }
      var nx = rx + ux * s - vx * t, ny = ry + uy * s - vy * t, nz = rz + uz * s - vz * t, d2 = nx * nx + ny * ny + nz * nz;
      if (d2 >= D * D) {
        // through each other already? then the crossing itself says so
        if (d2 > 4 * D * D) continue;
        var o = this.side(i, j);
        if (!(o && this.gap < 1.1 && nz * o < 0)) continue;
      }
      var side = this.side(i, j), gap = this.gap, d = Math.sqrt(d2) || 1e-6, push;
      nx /= d; ny /= d; nz /= d;
      if (side && gap < 1.1 && nz * side < 0) { nx *= 0.2; ny *= 0.2; nz = side; push = D * 0.55; }  // put it back
      else if (side && gap === 99) {                       // meeting: the held one climbs over (or dives under)
        nz = nz * side > 0.25 ? nz + side * 0.5 : side; nx *= 0.4; ny *= 0.4; push = D - d;
        var hh = Math.sqrt(nx * nx + ny * ny + nz * nz); nx /= hh; ny /= hh; nz /= hh;
      } else push = D - d;
      if (push <= 0) continue;
      if (push > 1.1) push = 1.1;
      var w0 = w[i] * (1 - s) * (1 - s), w1 = w[i + 1] * s * s, w2 = w[j] * (1 - t) * (1 - t), w3 = w[j + 1] * t * t, sum = w0 + w1 + w2 + w3;
      if (sum < 1e-6) continue;
      push /= sum;
      var k0 = push * w[i] * (1 - s), k1 = push * w[i + 1] * s, k2 = push * w[j] * (1 - t), k3 = push * w[j + 1] * t;
      x[i] += nx * k0; y[i] += ny * k0; z[i] += nz * k0;
      x[i + 1] += nx * k1; y[i + 1] += ny * k1; z[i + 1] += nz * k1;
      x[j] -= nx * k2; y[j] -= ny * k2; z[j] -= nz * k2;
      x[j + 1] -= nx * k3; y[j + 1] -= ny * k3; z[j + 1] -= nz * k3;
    }
  };

  function pull(S, i, j, len, stiff, onlyLonger) {
    var x = S.x, y = S.y, z = S.z, dx = x[j] - x[i], dy = y[j] - y[i], dz = z[j] - z[i], d = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1e-6, wi = S.w[i], wj = S.w[j], sum = wi + wj;
    if (!sum || (onlyLonger && d > len)) return;
    var k = stiff * (d - len) / d / sum;
    x[i] += dx * k * wi; y[i] += dy * k * wi; z[i] += dz * k * wi;
    x[j] -= dx * k * wj; y[j] -= dy * k * wj; z[j] -= dz * k * wj;
  }

  P.keep = function (turn) {
    var me = this;
    this.ropes.forEach(function (r) {
      if (r.gone) return;
      var i, e = r.at + r.n - 1;
      if (turn) for (i = r.at; i < e; i++) pull(me, i, i + 1, SEG, 1);
      else for (i = e; i > r.at; i--) pull(me, i - 1, i, SEG, 1);
      for (i = r.at; i < e - 1; i++) pull(me, i, i + 2, SEG * 1.94, 0.5, true);
      for (i = r.at; i < e - 3; i++) pull(me, i, i + 4, SEG * 3.55, 0.3, true);
      for (i = r.at; i < e - 6; i++) pull(me, i, i + 7, SEG * 5.1, 0.12, true);
    });
  };

  P.small = function (h) {
    var i, n = this.n, x = this.x, y = this.y, z = this.z, px = this.px, py = this.py, pz = this.pz, w = this.w, me = this, d, k;
    for (i = 0; i < n; i++) {
      px[i] = x[i]; py[i] = y[i]; pz[i] = z[i];
      if (!w[i] || this.ropes[this.of[i]].gone) continue;
      this.vz[i] -= 420 * h;
      x[i] += this.vx[i] * h; y[i] += this.vy[i] * h; z[i] += this.vz[i] * h;
    }
    this.held.forEach(function (o) {
      var r = me.ropes[o.rope], p = r.at + o.k; if (r.gone || !w[p]) return;
      var dx = o.x - x[p], dy = o.y - y[p], l = Math.sqrt(dx * dx + dy * dy), step = Math.min(REACH, l * 0.5);
      if (l > 1e-6) { x[p] += dx / l * step; y[p] += dy / l * step; }
      z[p] += Math.max(-0.5, Math.min(0.5, (o.low ? R : LIFT) - z[p]));
      me.vz[p] = 0;
    });
    for (k = 0; k < 4; k++) { this.keep(k & 1); this.touch(); this.floor(); }
    for (i = 0; i < n; i++) {
      if (!w[i]) continue;
      var dx = x[i] - px[i], dy = y[i] - py[i];
      d = Math.sqrt(dx * dx + dy * dy);
      if (d < 0.012) { x[i] = px[i]; y[i] = py[i]; dx = dy = 0; }          // it lies still
      else if (d > 0.9) { x[i] = px[i] + dx * 0.9 / d; y[i] = py[i] + dy * 0.9 / d; dx *= 0.9 / d; dy *= 0.9 / d; }
      this.vx[i] = dx / h * 0.8; this.vy[i] = dy / h * 0.8; this.vz[i] = (z[i] - pz[i]) / h * 0.9;
      if (d > this.moved) this.moved = d;
    }
  };
  P.floor = function () {
    var x = this.x, y = this.y, z = this.z;
    for (var i = 0; i < this.n; i++) {
      if (!this.w[i]) continue;
      if (z[i] < R) z[i] = R; else if (z[i] > 24) z[i] = 24;
      if (x[i] < EDGE) x[i] = EDGE; else if (x[i] > W - EDGE) x[i] = W - EDGE;
      if (y[i] < EDGE) y[i] = EDGE; else if (y[i] > H - EDGE) y[i] = H - EDGE;
    }
  };

  /** One frame. Says whether anything moved. */
  P.step = function () {
    if (!this.held.length && this.rest > 20) return false;
    this.moved = 0;
    for (var i = 0; i < SUB; i++) {
      if (i % 4 === 0) { this.plan(); this.pairs(); }
      this.small(1 / 60 / SUB);
      if (i % 4 === 3) this.look();
    }
    this.run();
    this.rest = this.moved < 0.013 ? this.rest + 1 : 0;
    return true;
  };

  /** A rope held in the middle and pulled tight runs through the fingers, towards its loose end. */
  P.run = function () {
    var me = this;
    this.held.forEach(function (h) {
      var r = me.ropes[h.rope], p = r.at + h.k, ax = h.x - me.x[p], ay = h.y - me.y[p], far = Math.sqrt(ax * ax + ay * ay);
      h.tight = far > 5 ? (h.tight || 0) + 1 : 0;
      if (h.tight < 5 || h.k === 0 || h.k === r.n - 1) return;
      var to = me.w[r.at + r.n - 1] ? 1 : me.w[r.at] ? -1 : 0;
      if (to) { h.k += to; h.tight = 3; }
    });
  };

  /** The point of a rope nearest to a finger. Ends are easier to catch, and what is on top wins. */
  P.pick = function (fx, fy, may) {
    var best = 8.5, hit = null, me = this;
    this.ropes.forEach(function (r, ri) {
      if (r.gone || (may && !may(ri))) return;
      for (var k = 0; k < r.n; k++) {
        var i = r.at + k; if (!me.w[i]) continue;
        var end = k === 0 || k === r.n - 1, d = Math.hypot(me.x[i] - fx, me.y[i] - fy) - (end ? 2.6 : 0) - Math.min(1.5, (me.z[i] - R) * 0.12);
        if (d < best) { best = d; hit = { rope: ri, k: k }; }
      }
    });
    if (hit) {                             // close to a loose end is the end
      var r = this.ropes[hit.rope];
      if (hit.k < 3 && this.w[r.at]) hit.k = 0;
      if (hit.k > r.n - 4 && this.w[r.at + r.n - 1]) hit.k = r.n - 1;
    }
    return hit;
  };
  /** Ropes that nothing has crossed for a moment, and nobody holds, wind in. Gives back which. */
  P.wind = function () {
    var me = this, out = []; this.idle = this.idle || [];
    this.ropes.forEach(function (r, i) {
      if (r.gone || me.crossed(i) || me.held.some(function (h) { return h.rope === i; })) { me.idle[i] = 0; return; }
      me.idle[i] = (me.idle[i] || 0) + 1;
      if (me.idle[i] > 14) { r.gone = true; out.push(i); }
    });
    if (out.length) { this.look(); this.rest = 0; }
    return out;
  };
  P.clear = function () { return this.ropes.every(function (r) { return r.gone; }); };

  /** Plays saved pulls: [rope, point, x, y] each. The same steps give the same ropes every time. */
  function Hand(sim, moves) { this.sim = sim; this.moves = moves; this.i = 0; this.h = null; this.wait = 0; this.done = false; }
  Hand.prototype.step = function () {
    var S = this.sim, m, r, h;
    if (!this.h && !this.wait) {
      m = this.moves[this.i]; if (!m || S.clear()) { this.done = true; return false; }
      r = S.ropes[m[0]]; S.vx.fill(0); S.vy.fill(0); S.vz.fill(0); S.idle = []; S.rest = 0; this.end = 0;
      this.h = { rope: m[0], k: m[1], x: S.x[r.at + m[1]], y: S.y[r.at + m[1]] }; S.held = [this.h];
    }
    if (this.h) {
      m = this.moves[this.i]; h = this.h;
      var dx = m[2] - h.x, dy = m[3] - h.y, l = Math.sqrt(dx * dx + dy * dy), s = Math.min(1.7, l);
      if (l > 0.01) { h.x += dx / l * s; h.y += dy / l * s; } else if (++this.end > 24) { this.h = null; S.held = []; this.wait = 34; }
    } else if (!--this.wait) this.i++;
    S.step(); return true;
  };
  return { Hand: Hand, Sim: Sim, W: W, H: H, R: R, SEG: SEG, EDGE: EDGE, LIFT: LIFT };
}());
if (typeof module !== 'undefined') module.exports = RopeSim;
