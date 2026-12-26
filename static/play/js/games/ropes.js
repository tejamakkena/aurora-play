/* Knot Alone: everyone sees the knot, each phone drags its own ropes.
 * Port of KnotAloneController.swift; the drawing matches RopeView.swift and
 * the rules match games/native_hub/engines/knot_alone.py.
 */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, ui = AP.ui, pd = AP.pd;

  // ---- the drawing -----------------------------------------------------------
  // Ropes that look solid: braided, lit from the top left, a shadow on whatever
  // they lie across. Everything is in hundredths of the board.
  var W = 5, PEG = 4.2, LIGHT = [-0.5, -0.87];
  function mix(hex, to, t) {
    var a = parseInt(hex.slice(1), 16), b = parseInt(to.slice(1), 16);
    function part(s) { var x = a >> s & 255, y = b >> s & 255; return Math.round(x + (y - x) * t); }
    return 'rgb(' + part(16) + ',' + part(8) + ',' + part(0) + ')';
  }
  function dark(c, t) { return mix(c, '#12042e', t); }
  function pale(c, t) { return mix(c, '#ffffff', t); }
  function hexMix(c, t) {
    return '#' + pale(c, t).match(/\d+/g).map(function (v) { return ('0' + (+v).toString(16)).slice(-2); }).join('');
  }

  /** Points along a rope: straight, with a little slack and any wobble. */
  function along(a, b, bend) {
    var dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1, n = Math.max(6, Math.round(len / 2.2)), out = [];
    var nx = -dy / len, ny = dx / len;
    for (var i = 0; i <= n; i++) {
      var t = i / n, o = Math.sin(Math.PI * t) * bend + Math.sin(2 * Math.PI * t) * 0.55 * Math.min(1, len / 40);
      out.push([a[0] + dx * t + nx * o, a[1] + dy * t + ny * o]);
    }
    return out;
  }
  function line(g, pts, ox, oy) {
    g.beginPath();
    pts.forEach(function (p, i) { if (i) { g.lineTo(p[0] + ox, p[1] + oy); } else { g.moveTo(p[0] + ox, p[1] + oy); } });
  }
  function stroke(g, colour, width, alpha) { g.globalAlpha = alpha === undefined ? 1 : alpha; g.strokeStyle = colour; g.lineWidth = width; g.stroke(); g.globalAlpha = 1; }

  function rope(g, a, b, colour, o) {
    var pts = along(a, b, o.bend || 0), up = o.lift || 0, i;
    g.lineCap = 'round'; g.lineJoin = 'round';
    // what it lies on is in its shadow
    line(g, pts, 0.7 + up * 0.5, 1.5 + up); stroke(g, '#0b0220', W + 1.8, 0.16);
    line(g, pts, 0.5 + up * 0.4, 1.1 + up * 0.8); stroke(g, '#0b0220', W + 0.4, 0.34);
    if (o.free) { line(g, pts, 0, 0); stroke(g, '#ffe27a', W + 5, 0.28); stroke(g, '#ffe27a', W + 2.4, 0.6); }
    line(g, pts, 0, 0); stroke(g, dark(colour, 0.55), W);
    line(g, pts, 0, 0); stroke(g, colour, W * 0.88);
    // which side is lit
    var dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
    if (nx * LIGHT[0] + ny * LIGHT[1] < 0) { nx = -nx; ny = -ny; }
    line(g, pts, -nx * W * 0.26, -ny * W * 0.26); stroke(g, dark(colour, 0.6), W * 0.36, 0.42);
    line(g, pts, nx * W * 0.14, ny * W * 0.14); stroke(g, pale(colour, 0.45), W * 0.36, 0.5);
    // the strands: a groove between each two, and a shine beside it
    var grooves = [], shines = [], total = 0, next = 1.1, STEP = 2.05;
    for (i = 1; i < pts.length; i++) {
      var p = pts[i - 1], q = pts[i], l = Math.hypot(q[0] - p[0], q[1] - p[1]), tx = (q[0] - p[0]) / l, ty = (q[1] - p[1]) / l, sx = -ty, sy = tx;
      if (sx * nx + sy * ny < 0) { sx = -sx; sy = -sy; }
      while (next <= total + l) {
        var c = [p[0] + tx * (next - total), p[1] + ty * (next - total)];
        grooves.push([c, tx, ty, sx, sy]); next += STEP;
      }
      total += l;
    }
    function at(c, u, v) { return [c[0][0] + c[1] * u + c[3] * v, c[0][1] + c[2] * u + c[4] * v]; }
    g.beginPath();
    grooves.forEach(function (c) {
      var s = at(c, -1.35, -W * 0.45), m = at(c, -0.95, -W * 0.05), k = at(c, 0.95, W * 0.05), e = at(c, 1.35, W * 0.45);
      g.moveTo(s[0], s[1]); g.bezierCurveTo(m[0], m[1], k[0], k[1], e[0], e[1]);
    });
    g.lineCap = 'butt'; stroke(g, dark(colour, 0.72), 0.42, 0.75);
    g.beginPath();
    grooves.forEach(function (c) {
      var s = at(c, 0.55, -W * 0.02), k = at(c, 1.35, W * 0.12), e = at(c, 1.75, W * 0.32);
      g.moveTo(s[0], s[1]); g.quadraticCurveTo(k[0], k[1], e[0], e[1]);
    });
    g.lineCap = 'round'; stroke(g, '#ffffff', 0.62, o.free ? 0.85 : 0.55);
  }

  function disc(g, x, y, r, fill, alpha) { g.globalAlpha = alpha === undefined ? 1 : alpha; g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = fill; g.fill(); g.globalAlpha = 1; }
  function ball(g, x, y, r, from, to) { var f = g.createRadialGradient(x - r * 0.35, y - r * 0.45, r * 0.1, x, y, r); f.addColorStop(0, from); f.addColorStop(1, to); return f; }

  function hole(g, x, y, hot) {   // hot: 1 a place to go, 2 the one under the finger
    disc(g, x, y + 0.45, PEG * 0.86, '#ffffff', 0.16);
    var f = g.createLinearGradient(x, y - PEG, x, y + PEG); f.addColorStop(0, '#12042e'); f.addColorStop(1, '#3a1f73');
    disc(g, x, y, PEG * 0.82, f);
    if (hot) { g.beginPath(); g.arc(x, y, PEG * (hot > 1 ? 1.12 : 0.98), 0, 7); stroke(g, '#ffd84d', hot > 1 ? 1.5 : 0.7); }
  }
  function peg(g, x, y, colour, o) {
    var up = o.lift || 0, r = PEG * (1 + up * 0.06);
    disc(g, x + 0.5 + up * 0.5, y + 1.3 + up, r + 0.5, '#0b0220', 0.3);
    if (o.nailed) {                                            // a steel plate and screw
      disc(g, x, y, r, ball(g, x, y, r, '#f4f2fb', '#77708f'));
      disc(g, x, y, r * 0.72, ball(g, x, y + 0.6, r * 0.72, '#aaa4bf', '#dcd8ea'));
      g.beginPath(); g.moveTo(x - 1.6, y - 0.7); g.lineTo(x + 1.6, y + 0.7); g.moveTo(x + 0.7, y - 1.6); g.lineTo(x - 0.7, y + 1.6);
      g.lineCap = 'round'; stroke(g, '#4a4363', 0.95);
      g.beginPath(); g.arc(x, y, r * 0.86, 0, 7); stroke(g, colour, 0.9);
      return;
    }
    if (o.ring) { g.beginPath(); g.arc(x, y, r + 0.9, 0, 7); stroke(g, o.ring, 0.85); }
    disc(g, x, y + 0.75, r, dark(colour, 0.55));               // its side
    disc(g, x, y, r, ball(g, x, y, r * 1.15, pale(colour, 0.35), dark(colour, 0.16)));
    disc(g, x, y + 0.1, r * 0.62, ball(g, x, y + 0.9, r * 0.62, dark(colour, 0.12), dark(colour, 0.32)));
    disc(g, x, y + 0.25, r * 0.55, ball(g, x, y, r * 0.6, pale(colour, 0.25), colour));
    g.beginPath(); g.arc(x, y, r * 0.8, Math.PI * 1.08, Math.PI * 1.52); g.lineCap = 'round'; stroke(g, '#ffffff', 0.75, 0.9);
    if (o.letter) { g.font = '900 ' + r * 1.02 + 'px Nunito, ui-rounded, system-ui'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#1d0c42'; g.fillText(o.letter, x, y + 0.42); }
  }
  function tray(g, won) {
    var f = g.createLinearGradient(0, 0, 0, 100); f.addColorStop(0, '#7a4fd0'); f.addColorStop(1, '#5a34a8');
    g.fillStyle = f; g.fillRect(0, 0, 100, 100);
    var s = g.createRadialGradient(30, 18, 4, 50, 50, 80); s.addColorStop(0, won ? 'rgba(255,226,122,.55)' : 'rgba(255,255,255,.24)'); s.addColorStop(1, 'rgba(20,4,50,.28)');
    g.fillStyle = s; g.fillRect(0, 0, 100, 100);
  }

  // ---- the rules -------------------------------------------------------------
  function cross(a, b, c, d) {
    function side(p, q, r) { return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]); }
    return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
  }
  /** knot: { holes: [[x, y]], ends: [[hole, hole]], order: [rope, lowest first] } */
  function crosses(knot, i, j) {
    var p = knot.holes, a = knot.ends[i], b = knot.ends[j];
    return cross(p[a[0]], p[a[1]], p[b[0]], p[b[1]]);
  }
  /** The ropes lying on this one. */
  function over(knot, rope) {
    return knot.order.slice(knot.order.indexOf(rope) + 1).filter(function (j) { return crosses(knot, rope, j); });
  }
  function lit(knot, rope) { return knot.order.every(function (j) { return j === rope || !crosses(knot, rope, j); }); }
  function moved(knot, rope, end, hole) {
    return { holes: knot.holes, order: knot.order.filter(function (i) { return i !== rope; }).concat(rope),
      ends: knot.ends.map(function (pair, i) { return i !== rope ? pair : end ? [pair[0], hole] : [hole, pair[1]]; }) };
  }
  AP.ropes = { over: over, lit: lit, moved: moved };

  // Everybody's colour, in the order people first hold a rope (RopeInk.people).
  var INK = [['red', '#f2453d'], ['blue', '#2f8df5'], ['yellow', '#ffc21a'], ['green', '#33c052'],
    ['pink', '#ff6fb5'], ['orange', '#ff8420'], ['white', '#f3efe6'], ['teal', '#22c7c9']];
  var GOLD = '#ffd84d';

  function count(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  AP.controllers.knot_alone = function (ctx) {
    var d = {}, canvas = null, frame = 0, drag = null, picked = null, target = null, said = '', saidFor = -1;
    var wobble = {}, sent = null, seenMove = null;
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function ropes() { return (d.side || {}).ropes || []; }
    /** The knot to show: the server's, with this phone's own last move on it
     *  until the server has answered. */
    function knot() {
      var now = { holes: d.holes || [], ends: ropes().map(function (r) { return r.ends; }), order: (d.side || {}).order || [] };
      if (sent && (Date.now() > sent.until || !now.ends[sent.rope] || now.ends[sent.rope][sent.end] === sent.hole)) { sent = null; }
      return sent ? moved(now, sent.rope, sent.end, sent.hole) : now;
    }
    function playing() { return pd.str(d, 'phase') === 'free'; }
    function mine(i) { return (d.mine || []).indexOf(i) >= 0; }
    /** A person's second rope is paler, so that their own don't run together. */
    function ink(i) {
      var all = ropes(), before = 0;
      for (var j = 0; j < i; j++) { if (all[j].owner === all[i].owner) { before++; } }
      var c = INK[all[i].colour % INK.length][1];
      return before % 2 ? hexMix(c, 0.42) : c;
    }
    function whose(i) { return ropes()[i].name + "'s rope"; }

    function shake(rope, size) { if (!still) { wobble[rope] = { at: performance.now(), size: size }; } kick(); }
    function kick() { if (!frame && canvas) { frame = requestAnimationFrame(paint); } }

    function paint() {
      frame = 0;
      if (!canvas || !canvas.isConnected || !ropes().length) { return; }
      var px = Math.round(canvas.clientWidth * Math.min(3, window.devicePixelRatio || 1)), now = performance.now(), k = knot();
      if (!px) { return; }
      if (canvas.width !== px) { canvas.width = canvas.height = px; }
      var g = canvas.getContext('2d'), used = {}, busy = drag && drag.moved, again = false;
      g.setTransform(px / 100, 0, 0, px / 100, 0, 0);
      tray(g, k.order.every(function (i) { return lit(k, i); }));
      k.ends.forEach(function (pair, i) { pair.forEach(function (p, e) { if (!(busy && drag.rope === i && drag.end === e)) { used[p] = true; } }); });
      k.holes.forEach(function (p, i) {
        if (!used[i]) { hole(g, p[0], p[1], picked || busy ? (i === target ? 2 : 1) : 0); }
      });
      var order = busy ? k.order.filter(function (i) { return i !== drag.rope; }).concat(drag.rope) : k.order;
      function ends(i) { return k.ends[i].map(function (p, e) { return busy && drag.rope === i && drag.end === e ? [drag.x, drag.y] : k.holes[p]; }); }
      order.forEach(function (i) {
        var at = ends(i), w = wobble[i], t = w ? (now - w.at) / 520 : 1, bend = 0;
        if (t < 1) { bend = w.size * Math.sin(t * 20) * (1 - t) * (1 - t); again = true; } else { delete wobble[i]; }
        var held = busy && drag.rope === i;
        rope(g, at[0], at[1], ink(i), { bend: bend, lift: held ? 1.6 : 0, free: !held && lit(k, i) });
      });
      order.forEach(function (i) {
        ends(i).forEach(function (p, e) {
          var r = ropes()[i], held = busy && drag.rope === i && drag.end === e, on = picked && picked.rope === i && picked.end === e;
          var can = playing() && mine(i) && !r.nailed[e] && !over(k, i).length;
          peg(g, p[0], p[1], ink(i), { nailed: r.nailed[e], lift: held ? 2 : on ? 1 : 0, ring: on || held ? GOLD : can ? '#ffffff' : null,
            letter: mine(i) || r.nailed[e] ? '' : r.name.slice(0, 1).toUpperCase() });
        });
      });
      if (again) { kick(); }
    }

    // ---- fingers
    function near(k, x, y, reach, only) {
      var best = null;
      k.holes.forEach(function (p, i) {
        var far = Math.hypot(p[0] - x, p[1] - y);
        if (far < reach && (!only || only(i))) { reach = far; best = i; }
      });
      return best;
    }
    function empty(k) { var used = {}; k.ends.forEach(function (pair) { used[pair[0]] = used[pair[1]] = true; }); return function (i) { return !used[i]; }; }
    function endAt(k, at) {
      for (var i = 0; i < k.ends.length; i++) { for (var e = 0; e < 2; e++) { if (k.ends[i][e] === at) { return { rope: i, end: e }; } } }
      return null;
    }
    function tell(words) { said = words; saidFor = pd.int(d.side || {}, 'moves'); ctx.refresh(); }
    /** Why this end can't move, or null when it can. */
    function stuck(k, at) {
      if (!mine(at.rope)) { return "That's " + whose(at.rope) + '. Only they can move it.'; }
      if (ropes()[at.rope].nailed[at.end]) { return 'That end is nailed down. Try the other one.'; }
      var on = over(k, at.rope), top = on[on.length - 1];
      if (!on.length) { return null; }
      shake(top, 2.4);
      return mine(top) ? 'Your other rope lies on it. Move that one first.' : ropes()[top].name + ' is lying on it. Ask them to go first.';
    }
    function send(rope, end, to) {
      picked = null; target = null; said = '';
      sent = { rope: rope, end: end, hole: to, until: Date.now() + 1500 };
      AP.haptic.tap();
      shake(rope, 2);
      ctx.send('move', { rope: rope, end: end, hole: to });
    }
    function tap(k, at) {
      var end = endAt(k, at);
      if (!end) { if (picked) { send(picked.rope, picked.end, at); } return; }
      var why = stuck(k, end);
      if (why === null) {
        picked = picked && picked.rope === end.rope && picked.end === end.end ? null : end;
        tell(picked ? 'Now tap an empty hole.' : '');
      } else { picked = null; tell(why); }
      kick();
    }
    function place(ev) {
      var box = canvas.getBoundingClientRect(), up = ev.pointerType === 'touch' ? 5 : 0;      // seen above the finger
      return { x: (ev.clientX - box.left) / box.width * 100, y: (ev.clientY - box.top) / box.height * 100, up: up };
    }
    function down(ev) {
      if (!playing()) { return; }
      var p = place(ev), k = knot(), at = near(k, p.x, p.y, 9), end = at === null ? null : endAt(k, at);
      if (at === null) { return; }
      if (end && stuck(k, end) === null) {
        drag = { rope: end.rope, end: end.end, at: at, x: p.x, y: p.y, x0: p.x, y0: p.y, moved: false };
        try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* an old browser */ }
      } else { tap(k, at); }
    }
    function move(ev) {
      if (!drag) { return; }
      var p = place(ev);
      if (Math.hypot(p.x - drag.x0, p.y - drag.y0) > 2.5) { drag.moved = true; picked = null; }
      drag.x = p.x; drag.y = p.y - (drag.moved ? p.up : 0);
      if (drag.moved) { var k = knot(); target = near(k, p.x, p.y - p.up / 2, 13, empty(k)); kick(); }
    }
    function release() {
      var was = drag, k = knot(), to = target;
      drag = null; target = null;
      if (!was) { return; }
      if (!was.moved) { tap(k, was.at); return; }
      // Somebody may have put a rope over it, or taken the hole, meanwhile.
      if (to !== null && empty(k)(to) && !over(k, was.rope).length) { send(was.rope, was.end, to); }
      else { tell(over(k, was.rope).length ? 'Somebody just landed on it.' : 'Let go over an empty hole.'); kick(); }
    }
    function cancel() { drag = null; target = null; kick(); }

    // ---- words
    function line() {
      var phase = pd.str(d, 'phase', 'look'), side = d.side || {}, k = knot(), all = ropes().length;
      var held = (d.mine || [])[0], race = pd.bool(d, 'race'), moves = pd.int(side, 'moves'), best = pd.int(d, 'best');
      if (phase === 'done' || phase === 'final') {
        if (pd.bool(d, 'skipped')) { return 'Skipped. This is how it comes free.'; }
        if (!pd.bool(d, 'won')) { return ((d.rivals || [])[0] || {}).team + ' freed it first.'; }
        return 'Every rope is lit, in ' + count(moves, 'move', 'moves') + '. ' + (moves <= best ? "That's the fewest possible." : 'The fewest is ' + best + '.');
      }
      if (held === undefined) { return 'You get ropes on the next knot. Help them see it.'; }
      var colour = INK[ropes()[held].colour % INK.length][0];
      if (phase === 'look') {
        return 'Your ' + (d.mine.length === 1 ? 'rope is ' : 'ropes are ') + colour + '. ' + (race ? 'Free the knot before the other team.' : 'Get every rope clear of the others.');
      }
      if (said && saidFor === moves) { return said; }
      if (!d.mine.some(function (i) { return !over(k, i).length; })) { return 'Yours are all buried. Ask whoever is on top.'; }
      if (side.last) { return side.last.by + ' moved. ' + pd.int(side, 'lit') + ' of ' + all + ' ropes lit.'; }
      return pd.int(d, 'round') === 1 ? 'Drag a ringed end to an empty hole.' : 'Talk first, then drag.';
    }
    function ask(wish, title) {
      var a = (d.asks || {})[wish] || {}, on = pd.str(d, 'asking') === wish;
      return h('button', { class: 'rope-ask press' + (on ? ' on' : ''), key: 'ask-' + wish, 'aria-pressed': on ? 'true' : 'false',
        onclick: function () { AP.haptic.tap(); ctx.send('ask', { 'for': wish }); } },
        h('b', null, title), h('span', null, a.asked ? a.asked + ' of ' + a.need + ' want to' : a.need + ' must agree'));
    }

    return function (state) {
      d = state;
      var side = d.side || {}, rivals = d.rivals || [], last = side.last, race = pd.bool(d, 'race');
      var id = last ? d.round + ':' + last.id : null;
      if (id !== seenMove) {                              // somebody else's rope lands with a wobble
        seenMove = id;
        if (last && !mine(last.rope)) { shake(last.rope, 2); }
        if (picked && over(knot(), picked.rope).length) { picked = null; }
      }
      if (!playing()) { drag = picked = target = null; said = ''; }
      canvas = null;
      var board = h('canvas', { key: 'ropes', class: 'rope-board', role: 'img',
        'aria-label': pd.int(side, 'lit') + ' of ' + ropes().length + ' ropes are clear of the others',
        onpointerdown: down, onpointermove: move, onpointerup: release, onpointercancel: cancel });
      requestAnimationFrame(function () { canvas = document.querySelector('.rope-board'); kick(); });
      return ui.shell({ title: 'Knot Alone', secondsLeft: pd.int(d, 'secondsLeft'),
        subtitle: race ? side.team + ' ' + pd.int(side, 'wins') + ', ' + rivals.map(function (r) { return r.team + ' ' + r.wins; }).join(', ')
          : 'Knot ' + pd.int(d, 'round') + ' of ' + pd.int(d, 'totalRounds') + '. Freed ' + pd.int(side, 'wins') + ', need ' + pd.int(d, 'target') },
        h('div', { class: 'scroll', key: 'knot', style: { display: 'flex', flexDirection: 'column' } },
          h('div', { class: 'col gap14 px20', style: { flex: '1 1 auto', justifyContent: 'center', padding: '6px 20px 24px' } },
            h('div', { class: 'txt-center', style: { fontSize: '19px', fontWeight: 800, minHeight: '54px' }, 'aria-live': 'polite' }, line()),
            board,
            race && playing() ? h('div', { class: 'txt-center c-text2', style: { fontSize: '15px', fontWeight: 700 } },
              rivals.map(function (r) { return r.team + ': ' + r.lit + ' of ' + ropes().length + ' lit'; }).join(', ')) : null,
            playing() ? h('div', { class: 'rope-asks' }, ask('again', 'Start again'), ask('skip', 'Skip this knot')) : null)));
    };
  };
})();
