/* Shared Kolam: everyone sees the pattern, each phone taps its own letters.
 * Port of SharedKolamController.swift; the drawing matches KolamView.swift.
 */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, ui = AP.ui, pd = AP.pd;

  // ---- the drawing -----------------------------------------------------------
  // How a pattern is written down is explained at the top of
  // games/native_hub/engines/shared_kolam.py.
  var STEP = 100, RIM = 42, NEAR = 30, OFF = 20, BEND = 27, SLANT = Math.SQRT1_2;
  var OUT = [[0, -1], [1, 0], [0, 1], [-1, 0]];                   // north, east, south, west
  var COLOURS = ['#FF7AB8', '#4FD1C5', '#FFB454', '#8AB4FF', '#B9F26B', '#D9A6FF', '#FF8A73', '#F4F1FF'];
  var ONE = '#FFD84D';

  function centre(dot, n) { return [(dot % n + 0.5) * STEP, (Math.floor(dot / n) + 0.5) * STEP]; }

  /** The knots in order, with the dots each one sits between. */
  function sides(n) {
    var out = [];
    for (var d = 0; d < n * n; d++) {
      if (d % n < n - 1) { out.push([d, d + 1]); }
      if (d < n * (n - 1)) { out.push([d, d + n]); }
    }
    return out;
  }

  function at2(v) { return v[0].toFixed(1) + ' ' + v[1].toFixed(1); }

  /** One curve per arc, from the side it leaves to the side it reaches. */
  function curves(n, knots) {
    var at = {};
    sides(n).forEach(function (pair, i) {
      var east = pair[1] === pair[0] + 1;
      at[pair[0] + ':' + (east ? 1 : 2)] = at[pair[1] + ':' + (east ? 3 : 0)] = knots[i];
    });
    function meet(dot, side, arriving) {
      var c = centre(dot, n), o = OUT[side], t = [-o[1], o[0]], s = arriving ? 1 : -1;
      var knot = at[dot + ':' + side], reach = knot === undefined ? RIM : knot === 'O' ? NEAR : STEP / 2;
      var p = [c[0] + o[0] * reach, c[1] + o[1] * reach], way = t;
      if (knot === '=') { p = [p[0] - s * t[0] * OFF, p[1] - s * t[1] * OFF]; way = [s * o[0], s * o[1]]; }
      if (knot === 'X') { way = [(t[0] + s * o[0]) * SLANT, (t[1] + s * o[1]) * SLANT]; }
      return { p: p, q: [p[0] - s * way[0] * BEND, p[1] - s * way[1] * BEND] };
    }
    var out = [];
    for (var arc = 0; arc < n * n * 4; arc++) {
      var dot = Math.floor(arc / 4), a = meet(dot, arc % 4, false), b = meet(dot, (arc + 1) % 4, true);
      out.push('M' + at2(a.p) + ' C' + at2(a.q) + ', ' + at2(b.q) + ', ' + at2(b.p));
    }
    return out;
  }

  /** The colours of the two threads beside knot i, and which way the first of
   *  them lies (degrees, 0 is east): what a knot's two halves show. */
  function beside(n, i, knots, colours) {
    var pair = sides(n)[i], a = pair[0], b = pair[1], out = b === a + 1 ? 1 : 2;
    if (knots[i] === 'O') { return [colours[a * 4 + out], colours[b * 4 + (out + 2) % 4], out * 90 + 90]; }
    return [colours[a * 4 + (out + 3) % 4], colours[a * 4 + out], out * 90 - 180];
  }
  AP.kolam = { curves: curves, sides: sides, beside: beside };

  /** One lettered knot. Yours are big and bright; the others' are small. */
  function badge(x, y, letter, sees, own, one, tap) {
    var R = own ? 17 : 16;
    function half(colour, turn) {
      return h('path', { d: 'M0 ' + -R + ' A' + R + ' ' + R + ' 0 0 1 0 ' + R + ' Z', fill: one ? ONE : COLOURS[colour % COLOURS.length],
        transform: 'translate(' + x + ' ' + y + ') rotate(' + turn + ')' });
    }
    return h('g', { onclick: tap, style: { cursor: tap ? 'pointer' : 'default' } },
      h('circle', { cx: x, cy: y, r: 34, fill: 'transparent' }),
      h('circle', { cx: x, cy: y, r: R + (own ? 4 : 2), fill: own ? '#fff' : '#24123f' }),
      half(sees[0], sees[2]), half(sees[1], sees[2] + 180),
      own ? null : h('circle', { cx: x, cy: y, r: 12, fill: '#24123f' }),
      h('text', { x: x, y: y + (own ? 7 : 5.5), 'text-anchor': 'middle', 'font-size': own ? 20 : 16, 'font-weight': 900,
        fill: own ? '#24123F' : '#E8DEFF' }, letter));
  }

  function board(d, mine, tap) {
    var n = pd.int(d, 'n', 3), size = n * STEP, colours = d.colours || [], one = pd.int(d, 'threads') === 1, joined = pd.bool(d, 'joined');
    var paths = curves(n, d.knots || ''), pairs = sides(n), kids = [], i;
    var width = n > 4 ? 10 : 9;
    paths.forEach(function (p, arc) {
      kids.push(h('path', { d: p, fill: 'none', 'stroke-linecap': 'round', 'stroke-width': width,
        stroke: one ? ONE : COLOURS[colours[arc] % COLOURS.length] }));
    });
    for (i = 0; i < n * n; i++) { var c = centre(i, n); kids.push(h('circle', { cx: c[0], cy: c[1], r: 7, fill: '#fff' })); }
    pd.dicts(d, 'letters').forEach(function (l) {
      var own = mine.indexOf(l.letter) >= 0;
      l.at.forEach(function (k) {
        var a = centre(pairs[k][0], n), b = centre(pairs[k][1], n), x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2;
        if (d.last && d.last.letter === l.letter) {         // a ring runs out from what was just tapped
          kids.push(h('circle', { key: 'hit-' + k + '-' + d.turnsLeft, class: 'kolam-hit', cx: x, cy: y, r: 24, fill: 'none', stroke: '#fff', 'stroke-width': 5 }));
        }
        if (!joined) { kids.push(badge(x, y, l.letter, beside(n, k, d.knots, colours), own, one, own && tap ? function () { tap(l.letter); } : null)); }
      });
    });
    return h('div', { class: 'kolam-floor' + (one ? ' one' : ''), role: 'img',
      'aria-label': one ? 'The pattern is one thread' : 'The pattern is ' + pd.int(d, 'threads') + ' separate threads' },
      h('svg', { viewBox: '-6 -6 ' + (size + 12) + ' ' + (size + 12), style: { width: '100%', display: 'block' } }, kids));
  }

  function count(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  /** "A, C and F" */
  function listed(names) { return names.length < 2 ? names.join('') : names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1]; }

  function chip(big, small) {
    return h('div', { class: 'kolam-chip' }, h('b', null, big), h('span', null, small));
  }

  /** What the last tap did, so that nobody has to work it out from the picture. */
  function told(last, threads) {
    return last.by + ' tapped ' + last.letter + '. ' +
      (last.did === 'joined' ? 'It joined! ' + count(threads, 'thread', 'threads') + ' left.'
        : last.did === 'split' ? 'That split one: ' + threads + ' threads now.'
        : 'Still ' + count(threads, 'thread', 'threads') + '.');
  }

  AP.controllers.shared_kolam = function (ctx) {
    var busy = {};                         // a double tap would turn it there and back
    function tap(letter) {
      var now = Date.now();
      if (busy[letter] > now) { return; }
      busy[letter] = now + 700;
      AP.haptic.tap();
      ctx.send('turn', { letter: letter });
    }

    return function (d) {
      var phase = pd.str(d, 'phase', 'look'), mine = d.mine || [], playing = phase === 'turn';
      var threads = pd.int(d, 'threads'), turns = pd.int(d, 'turnsLeft'), springs = pd.int(d, 'springs');
      var last = d.last, first = pd.int(d, 'round') === 1, line, foot;

      if (phase === 'look') {
        line = first ? 'Each colour is its own thread. Join them all into one.'
          : 'Look first. Join ' + count(threads, 'thread', 'threads') + ' into one.';
      } else if (playing) {
        line = last ? told(last, threads)
          : springs ? 'Out of taps, so it started again. That cost ' + pd.int(d, 'springCost') + ' seconds.'
          : first ? 'Find a knot with two colours. Tapping it can join them.'
          : 'Talk first, then tap.';
      } else {
        line = pd.bool(d, 'joined') ? 'One thread. You did it together.'
          : 'Out of time. Tapping ' + listed(d.answer || []) + ' joins it.';
      }

      if (phase === 'look' || playing) {
        foot = mine.length
          ? h('div', { class: 'col gap8' },
            h('div', { class: 'txt-center c-text2', style: { fontSize: '15px', fontWeight: 700 } },
              mine.length === 1 ? 'This letter is yours to tap' : 'These letters are yours to tap'),
            h('div', { class: 'kolam-mine' }, mine.map(function (letter) {
              return h('button', { class: 'kolam-turn press', key: 't-' + letter, disabled: !playing,
                'aria-label': 'Tap ' + letter, onclick: playing ? function () { tap(letter); } : null }, letter);
            })))
          : h('div', { class: 'txt-center c-text2', style: { fontSize: '16px', fontWeight: 700 } },
            'You get letters on the next board. Help them see it.');
      }

      return ui.shell({ title: 'Shared Kolam', subtitle: 'Level ' + pd.int(d, 'round') + ' of ' + pd.int(d, 'totalRounds') +
          '. Joined ' + pd.int(d, 'wins') + ', need ' + pd.int(d, 'target'), secondsLeft: pd.int(d, 'secondsLeft') },
        h('div', { class: 'scroll', key: 'kolam-' + d.round, style: { display: 'flex', flexDirection: 'column' } },
          h('div', { class: 'col gap14 px20', style: { flex: '1 1 auto', justifyContent: 'center', padding: '6px 20px 24px' } },
            h('div', { class: 'kolam-chips' }, chip(threads, threads === 1 ? 'thread' : 'threads'),
              chip(turns, turns === 1 ? 'tap left' : 'taps left')),
            board(d, mine, playing ? tap : null),
            h('div', { class: 'txt-center', style: { fontSize: '19px', fontWeight: 800, minHeight: '48px' }, 'aria-live': 'polite' }, line),
            foot)));
    };
  };
})();
