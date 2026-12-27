/* Knot Alone: a tray you can put your fingers on. Used by the browser phone
 * (js/games/ropes.js) and, through native.html, by the iPhone app, so that the
 * ropes feel the same on both.
 *
 *   var tray = RopeTray.mount(canvas, function (event, data) { ... });
 *   tray.solo(board, colours)      a level: the ropes are worked out here
 *   tray.undo() .again() .show()   show plays the known way out
 *   tray.room(view, me)            a room's knot, from the server's private state
 *   tray.frame(frame)              what moved since (the game_frame event)
 *   tray.end()
 *
 * Events: solo sends 'state' {left, pulls, best, undo, won, shown, showing};
 * a room sends 'send' {action, data} for the server and 'nope' {rope} when a
 * finger lands on somebody else's rope. Both send 'pull', 'gone' {count}, and
 * 'fail' when this device can't draw it.
 *
 * In a room one phone round each knot is its keeper and works the ropes out;
 * games/native_hub/engines/knot_alone.py explains who that is.
 */
var RopeTray = (function () {
  'use strict';
  var S = window.RopeSim, HERE = (document.currentScript || {}).src || '';
  var TELL = 125, STEP = 1000 / 60;                     // a keeper speaks eight times a second

  // ---- how ropes travel: x, y and z of each point in hundredths, as base64
  function unpack(text) {
    var raw = atob(text), out = [], i, v;
    for (i = 0; i + 1 < raw.length; i += 2) { v = raw.charCodeAt(i) | raw.charCodeAt(i + 1) << 8; out.push((v > 32767 ? v - 65536 : v) / 100); }
    return out;
  }
  function pack(sim, r) {
    var raw = '', k, i;
    function put(v) { v = Math.round(v * 100) & 65535; raw += String.fromCharCode(v & 255, v >> 8); }
    for (k = 0; k < r.n; k++) { i = r.at + k; put(sim.x[i]); put(sim.y[i]); put(sim.z[i]); }
    return btoa(raw);
  }
  function rope(points, screws) {
    var flat = unpack(points), pts = [], i;
    for (i = 0; i < flat.length; i += 3) { pts.push([flat[i], flat[i + 1], flat[i + 2]]); }
    return { pts: pts, screws: screws };
  }

  var loading = null;
  /** three.js, once, only when somebody plays. */
  function three() {
    if (window.ROPE3) { return Promise.resolve(window.ROPE3); }
    loading = loading || new Promise(function (ok, no) {
      var s = document.createElement('script');
      s.src = HERE.replace('tray.js', 'three.js'); s.onload = function () { ok(window.ROPE3); }; s.onerror = function () { loading = null; no(new Error('three.js')); };
      document.head.appendChild(s);
    });
    return loading;
  }

  function mount(canvas, on) {
    var sim = null, view = null, raf = 0, last = 0, owed = 0, over = false, watch = null;
    var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var level = null, colours = [], letters = null, past = [], pulls = 0, won = false, shown = false, demo = null;
    var fingers = {}, count = 0;                        // pointer id -> what it holds
    var room = null;                                    // see enter()

    // ---- drawing, only while something moves
    function wake() { if (sim) { sim.rest = 0; } if (!raf && view && sim && !over) { last = 0; raf = requestAnimationFrame(loop); } }
    function ready() { if (view && sim) { view.build(sim, colours, letters); wake(); } }
    function loop(now) {
      var moved = false, busy = false, i;
      raf = 0;
      if (over || !sim) { return; }
      if (!last) { last = now - STEP; }
      owed = Math.min(50, owed + now - last); last = now;
      if (demo) { for (i = 0; i < (calm ? 6 : 2) && demo; i++) { moved = lead() || moved; } owed = 0; }
      while (owed >= STEP) { owed -= STEP + 0.01; moved = (room && !keeping() ? follow() : work()) || moved; }
      if (room) { report(now); }
      sim.ropes.forEach(function (r, i) { if (!r.gone) { var free = !sim.crossed(i); view.glow(i, free); busy = busy || free; } });
      busy = view.draw(moved) || busy;
      if (!room && !won && sim.clear()) { won = true; tell(); }
      if (moved || busy || demo || count || (room && awake())) { raf = requestAnimationFrame(loop); }
    }
    /** One step of the ropes themselves. */
    function work() {
      if (room) { autos(); }
      var moved = sim.step(), out = sim.wind();
      if (out.length) { gone(out); }
      return moved;
    }
    function gone(out) {
      var all = sim.ropes.filter(function (r) { return r.gone; }).length;
      out.forEach(function (_, i) { on('gone', { count: all - out.length + i + 1 }); });
      drop(out);
      if (!room) { tell(); }
    }
    /** Fingers on ropes that have gone hold nothing any more. */
    function drop(out) {
      Object.keys(fingers).forEach(function (id) { if (out.indexOf(fingers[id].rope) >= 0) { lift(id); } });
    }

    // ---- one person's level
    function tell() {
      on('state', { left: sim.ropes.filter(function (r) { return !r.gone; }).length, pulls: pulls, best: level.b, undo: past.length > 0 && !demo,
        won: won, shown: shown, showing: !!demo });
    }
    function begin() {
      sim = new S.Sim(level.r.map(function (r) { return rope(r.p, [r.s[0] === '1', r.s[1] === '1']); }));
      past = []; pulls = 0; won = shown = false; demo = null; fingers = {}; count = 0;
      ready(); tell();
    }
    /** Plays the known way out. */
    function lead() {
      var go = demo.step(), out = sim.wind();
      if (out.length) { gone(out); }
      if (!go) { demo = null; }
      canvas.dispatchEvent(new CustomEvent('ropehand', { detail: go && demo.h ? view.screen(demo.h.x, demo.h.y) : null }));
      if (!go) { tell(); }
      return true;
    }

    // ---- a room's knot
    function enter(side, key) {
      room = { key: key, keeper: '', hands: [], goal: null, told: [], said: 0, mine: [], open: false, me: room ? room.me : '', finished: [], guess: 0, wound: 0 };
      sim = new S.Sim(side.ropes.map(function (r) { return rope(r.points, r.screws); }));
      side.ropes.forEach(function (r, i) { sim.ropes[i].gone = r.gone; });
      fingers = {}; count = 0; demo = null; level = null;
      sim.look();
    }
    function keeping() { return !!room && (room.keeper === room.me || (!room.keeper && room.guess > performance.now())); }
    function awake() { return keeping() ? room.keeper === room.me : !!room.goal; }
    /** Takes in how the ropes lie on the keeper's phone. */
    function aim(ropes) {
      room.goal = room.goal || { x: sim.x.slice(), y: sim.y.slice(), z: sim.z.slice() };
      Object.keys(ropes).forEach(function (i) {
        var r = sim.ropes[i], flat = unpack(ropes[i]), k;
        for (k = 0; k < r.n; k++) { room.goal.x[r.at + k] = flat[k * 3]; room.goal.y[r.at + k] = flat[k * 3 + 1]; room.goal.z[r.at + k] = flat[k * 3 + 2]; }
      });
    }
    /** Slides towards that, instead of jumping eight times a second. The rope in
     *  this phone's own hand answers the finger at once, and is only nudged. */
    function follow() {
      var own = sim.held.length ? sim.held[0].rope : -1, moved = own >= 0 && sim.step();
      if (!room.goal) { return moved; }
      var g = room.goal, far = 0, i, part;
      for (i = 0; i < sim.n; i++) {
        part = sim.of[i] === own ? 0.04 : 0.22;
        var dx = g.x[i] - sim.x[i], dy = g.y[i] - sim.y[i], dz = g.z[i] - sim.z[i];
        sim.x[i] += dx * part; sim.y[i] += dy * part; sim.z[i] += dz * part;
        far = Math.max(far, Math.abs(dx), Math.abs(dy), Math.abs(dz));
      }
      if (far < 0.02) { room.goal = null; }
      sim.look();
      return true;
    }
    function lost(now) {
      var out = [];
      now.forEach(function (g, i) { if (g && !sim.ropes[i].gone) { sim.ropes[i].gone = true; out.push(i); } });
      if (out.length) { sim.look(); gone(out); }
    }
    /** Everybody's hands, as this phone works them out: its own finger, the others' and the bots'. */
    function grip() {
      var before = sim.held, held = Object.keys(fingers).map(function (id) { return fingers[id]; });
      room.hands.forEach(function (o) {
        if (o.id === room.me || sim.ropes[o.rope].gone || room.finished.indexOf(o.id) >= 0) { return; }
        var h = before.filter(function (b) { return b.id === o.id && b.first === o.point && b.rope === o.rope; })[0];
        if (!h) {
          var p = sim.ropes[o.rope].at + o.point;
          h = { id: o.id, rope: o.rope, k: o.point, first: o.point, x: sim.x[p], y: sim.y[p], auto: o.auto, wait: 0 };
        }
        if (o.auto) { h.to = [o.x, o.y]; } else { h.x = o.x; h.y = o.y; }
        held.push(h);
      });
      sim.held = held;
      wake();
    }
    /** A bot's hand goes there at an easy pace, waits and lets go. */
    function autos() {
      sim.held.slice().forEach(function (h) {
        if (!h.auto) { return; }
        var dx = h.to[0] - h.x, dy = h.to[1] - h.y, l = Math.sqrt(dx * dx + dy * dy), s = Math.min(1.2, l);
        if (l > 0.01) { h.x += dx / l * s; h.y += dy / l * s; } else if (++h.wait > 20) {
          room.finished.push(h.id); sim.held = sim.held.filter(function (o) { return o !== h; });
        }
      });
    }
    /** What this phone has to tell the server. */
    function report(now) {
      var f = Object.keys(fingers).map(function (id) { return fingers[id]; })[0], ropes = {}, some = false;
      if (now - room.said < TELL) { return; }
      if (!keeping()) {
        if (f && f.fresh) { f.fresh = false; room.said = now; on('send', { action: 'drag', data: { x: f.x, y: f.y } }); }
        return;
      }
      if (room.keeper !== room.me) { return; }          // not said yet, only guessed
      sim.ropes.forEach(function (r, i) {
        var was = room.told[i], far = 9, k;
        if (was) { for (far = 0, k = 0; k < r.n * 3; k++) { far = Math.max(far, Math.abs([sim.x, sim.y, sim.z][k % 3][r.at + (k / 3 | 0)] - was[k])); } }
        if (far > 0.12 && !(r.gone && was)) {
          some = true; ropes[i] = pack(sim, r); room.told[i] = [];
          for (k = 0; k < r.n; k++) { room.told[i].push(sim.x[r.at + k], sim.y[r.at + k], sim.z[r.at + k]); }
        }
      });
      var out = sim.ropes.map(function (r, i) { return r.gone ? i : -1; }).filter(function (i) { return i >= 0; });
      var rest = !sim.held.length && sim.rest > 20 && !some;
      room.said = now;
      on('send', { action: 'lay', data: { ropes: ropes, gone: out, done: room.finished.slice(), rest: rest } });
      if (rest) { room.keeper = ''; }                    // it lies still: whoever pulls next keeps it
    }
    function hear(side, whole) {
      var mine = keeping();
      room.keeper = side.keeper;
      if (side.keeper) { room.guess = 0; }
      if (side.hands) { room.hands = side.hands; room.finished = room.finished.filter(function (id) { return side.hands.some(function (o) { return o.id === id; }); }); }
      if (keeping() && !mine) {                          // it is this phone's turn: start from where they were going
        if (room.goal) { sim.x.set(room.goal.x); sim.y.set(room.goal.y); sim.z.set(room.goal.z); room.goal = null; }
        var now = sim.save(); now.cross = []; sim.load(now); room.told = [];
      } else if (!keeping()) {
        sim.held = Object.keys(fingers).map(function (id) { return fingers[id]; });
        aim(whole || side.ropes || {});
        lost(side.gone);
      } else if (whole) {                                // the server didn't agree that a rope had gone
        side.gone.forEach(function (g, i) {
          if (!g && sim.ropes[i].gone) { room.wound = room.wound || performance.now(); if (performance.now() - room.wound > 1500) { sim.ropes[i].gone = false; room.told[i] = null; room.wound = 0; } }
        });
        if (side.gone.every(function (g, i) { return g === sim.ropes[i].gone; })) { room.wound = 0; }
      }
      if (keeping()) { lost(side.gone); grip(); } else { wake(); }
    }

    // ---- fingers
    function point(ev) { return view.spot(ev.clientX, ev.clientY); }
    function down(ev) {
      if (!view || !sim || demo || won || (room && (!room.open || count))) { return; }
      var p = point(ev), h = sim.pick(p[0], p[1], room ? function (i) { return room.mine.indexOf(i) >= 0; } : null);
      if (!h) {
        h = room && sim.pick(p[0], p[1]);
        if (h) { on('nope', { rope: h.rope }); }
        return;
      }
      ev.preventDefault();
      try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* an old browser */ }
      var i = sim.ropes[h.rope].at + h.k;
      var f = { rope: h.rope, k: h.k, x: sim.x[i], y: sim.y[i], ox: sim.x[i] - p[0], oy: sim.y[i] - p[1], x0: p[0], y0: p[1], was: room || sim.held.length ? null : sim.save() };
      fingers[ev.pointerId] = f; count++;
      if (room) {
        if (!room.keeper) { room.guess = performance.now() + 1500; room.goal = null; }
        on('send', { action: 'hold', data: { rope: f.rope, point: f.k, x: f.x, y: f.y } }); on('pull', {});
        if (keeping()) { grip(); }
      } else { sim.held.push(f); }
      wake();
    }
    function move(ev) {
      var f = fingers[ev.pointerId], p;
      if (!f) { return; }
      p = point(ev); f.x = Math.max(-40, Math.min(150, p[0] + f.ox)); f.y = Math.max(-40, Math.min(180, p[1] + f.oy)); f.fresh = true;
      if (!room && !f.moved && Math.abs(p[0] - f.x0) + Math.abs(p[1] - f.y0) > 3) {
        f.moved = true; pulls++; if (f.was) { past.push([f.was, pulls - 1]); }
        on('pull', {}); tell();
      }
      wake();
    }
    function lift(id) {
      var f = fingers[id];
      if (!f) { return; }
      delete fingers[id]; count--;
      sim.held = sim.held.filter(function (h) { return h !== f; });
      if (room) {
        if (f.fresh && !keeping()) { on('send', { action: 'drag', data: { x: f.x, y: f.y } }); }
        on('send', { action: 'drop', data: {} });
      }
      wake();
    }
    function up(ev) { lift(ev.pointerId); }
    function restored() { if (view) { view.again(); wake(); } }
    var LISTEN = { pointerdown: down, pointermove: move, pointerup: up, pointercancel: up, lostpointercapture: up, webglcontextrestored: restored };
    Object.keys(LISTEN).forEach(function (name) { canvas.addEventListener(name, LISTEN[name]); });

    three().then(function (THREE) {
      if (over) { return; }
      view = window.ropeView(THREE, canvas);
      watch = new ResizeObserver(function () { view.size(); wake(); }); watch.observe(canvas);
      view.size(); ready();
    }).catch(function () { on('fail', {}); });

    return {
      get sim() { return sim; }, get view() { return view; }, wake: wake,
      solo: function (board, inks) { room = null; level = board; colours = inks; letters = null; begin(); },
      undo: function () {
        var p = past.pop();
        if (!p) { return; }
        sim.load(p[0]); pulls = p[1]; won = false; fingers = {}; count = 0; if (view) { view.draw(true); } tell(); wake();
      },
      again: function () { if (level) { begin(); } },
      show: function () { if (level) { begin(); shown = true; demo = new S.Hand(sim, level.m); tell(); wake(); } },
      /** view: the private state. o: {colours, letters}. */
      room: function (state, o) {
        var side = state.side, key = side.deal, fresh = !room || room.key !== key;
        if (fresh) { enter(side, key); }
        room.me = state.me; room.mine = state.mine || []; room.open = state.phase === 'free'; room.side = state.sideIndex;
        if (fresh || JSON.stringify([o.colours, o.letters]) !== JSON.stringify([colours, letters])) { colours = o.colours; letters = o.letters; ready(); }
        var ropes = {}; side.ropes.forEach(function (r, i) { ropes[i] = r.points; });
        hear({ keeper: side.keeper, hands: side.hands, gone: side.ropes.map(function (r) { return r.gone; }) }, ropes);
      },
      frame: function (f) { if (room && f.deal === room.key && f.side === room.side) { hear(f); } },
      end: function () {
        over = true; if (raf) { cancelAnimationFrame(raf); }
        Object.keys(LISTEN).forEach(function (name) { canvas.removeEventListener(name, LISTEN[name]); });
        if (watch) { watch.disconnect(); }
        if (view) { view.end(); }
      }
    };
  }
  return { mount: mount, load: three };
}());
