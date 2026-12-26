/* Knot Alone: everyone sees the knot, each phone pulls its own ropes.
 * Port of KnotAloneController.swift. The tray itself is js/ropes/tray.js, which
 * the iPhone app shows too.
 */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, ui = AP.ui, pd = AP.pd;

  // Everybody's colour, in the order people first hold a rope (RopeInk.people).
  var INK = [['red', '#f2453d'], ['blue', '#2f8df5'], ['yellow', '#ffc21a'], ['green', '#33c052'],
    ['pink', '#ff6fb5'], ['orange', '#ff8420'], ['white', '#f3efe6'], ['teal', '#22c7c9']];

  function paler(hex) {
    return '#' + [1, 3, 5].map(function (i) { var v = parseInt(hex.slice(i, i + 2), 16); return ('0' + Math.round(v + (255 - v) * 0.45).toString(16)).slice(-2); }).join('');
  }
  /** A person's second rope is paler, so that their own don't run together. */
  function inks(ropes) {
    var had = {};
    return ropes.map(function (r) {
      var c = INK[r.colour % INK.length][1];
      had[r.owner] = (had[r.owner] || 0) + 1;
      return had[r.owner] % 2 ? c : paler(c);
    });
  }
  function count(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  AP.controllers.knot_alone = function (ctx) {
    var d = {}, tray = null, canvas = null, said = '', saidFor = '', broken = false;

    function ropes() { return (d.side || {}).ropes || []; }
    function playing() { return pd.str(d, 'phase') === 'free'; }
    function mine(i) { return (d.mine || []).indexOf(i) >= 0; }
    function moment() { return (d.side || {}).deal + ':' + pd.int(d.side || {}, 'pulls'); }

    function heard(event, data) {
      if (event === 'send') { ctx.send(data.action, data.data); }
      else if (event === 'pull') { AP.haptic.tap(); }
      else if (event === 'gone') { AP.haptic.success(); }
      else if (event === 'nope') { said = "That's " + ropes()[data.rope].name + "'s rope. Only they can pull it."; saidFor = moment(); ctx.refresh(); }
      else if (event === 'fail') { broken = true; ctx.refresh(); }
    }
    function frame(r) { if (tray && AP.S.room && r.roomCode === AP.S.room.code) { tray.frame(r.frame); } }
    function stop() { if (tray) { tray.end(); tray = canvas = null; AP.net.off('game_frame', frame); } }

    /** Puts what the server says on the canvas that is on the page. */
    function show() {
      var now = document.querySelector('.rope-board');
      if (now !== canvas) { stop(); }
      if (!now || !ropes().length) { return; }
      if (!tray) {
        canvas = now;
        tray = window.RopeTray.mount(canvas, heard);
        AP.net.on('game_frame', frame);
        var watch = setInterval(function () { if (!canvas || !canvas.isConnected) { clearInterval(watch); stop(); } }, 1000);
      }
      tray.room(d, { colours: inks(ropes()), letters: ropes().map(function (r, i) { return mine(i) ? '' : r.name.slice(0, 1).toUpperCase(); }) });
    }

    // ---- words
    function line() {
      var phase = pd.str(d, 'phase', 'look'), side = d.side || {}, all = ropes().length, gone = all - pd.int(side, 'left');
      var held = (d.mine || [])[0], race = pd.bool(d, 'race'), pulls = pd.int(side, 'pulls'), best = pd.int(d, 'best');
      if (broken) { return "This browser can't draw the ropes. Try Safari or Chrome."; }
      if (phase === 'done' || phase === 'final') {
        if (pd.bool(d, 'skipped')) { return 'Skipped. The next knot is on its way.'; }
        if (!pd.bool(d, 'won')) { return ((d.rivals || [])[0] || {}).team + ' freed it first.'; }
        return 'All free in ' + count(pulls, 'pull', 'pulls') + '. ' + (pulls <= best ? "We don't know a way with fewer." : 'It can be done in ' + best + '.');
      }
      if (phase === 'look') {
        if (held === undefined) { return 'You get ropes on the next knot. Help them see it.'; }
        return 'Your ' + (d.mine.length === 1 ? 'rope is ' : 'ropes are ') + INK[ropes()[held].colour % INK.length][0] + '. '
          + (race ? 'Free the knot before the other team.' : 'Get every rope out of the knot.');
      }
      if (said && saidFor === moment()) { return said; }
      if (held === undefined) { return ropes().some(function (r) { return r.owner === d.me; }) ? 'Yours are out. Help the others see theirs.' : 'You get ropes on the next knot. Help them see it.'; }
      if (!side.last) { return pd.int(d, 'round') === 1 ? 'Hold your rope anywhere and drag it anywhere.' : 'Talk first, then pull.'; }
      return side.last.by + ' pulled last. ' + gone + ' of ' + all + ' ropes out.';
    }
    function ask(wish, title) {
      var a = (d.asks || {})[wish] || {}, on = pd.str(d, 'asking') === wish;
      return h('button', { class: 'rope-ask press' + (on ? ' on' : ''), key: 'ask-' + wish, 'aria-pressed': on ? 'true' : 'false',
        onclick: function () { AP.haptic.tap(); ctx.send('ask', { 'for': wish }); } },
        h('b', null, title), h('span', null, a.asked ? a.asked + ' of ' + a.need + ' want to' : a.need + ' must agree'));
    }

    return function (state) {
      d = state;
      var side = d.side || {}, rivals = d.rivals || [], race = pd.bool(d, 'race');
      if (!playing()) { said = ''; }
      requestAnimationFrame(show);
      return ui.shell({ title: 'Knot Alone', secondsLeft: pd.int(d, 'secondsLeft'),
        subtitle: race ? side.team + ' ' + pd.int(side, 'wins') + ', ' + rivals.map(function (r) { return r.team + ' ' + r.wins; }).join(', ')
          : 'Knot ' + pd.int(d, 'round') + ' of ' + pd.int(d, 'totalRounds') + '. Freed ' + pd.int(side, 'wins') + ', need ' + pd.int(d, 'target') },
        h('div', { class: 'scroll', key: 'knot', style: { display: 'flex', flexDirection: 'column' } },
          h('div', { class: 'col gap14 px20', style: { flex: '1 1 auto', justifyContent: 'center', padding: '6px 20px 24px' } },
            h('div', { class: 'txt-center', style: { fontSize: '19px', fontWeight: 800, minHeight: '54px' }, 'aria-live': 'polite' }, line()),
            h('canvas', { key: 'ropes', class: 'rope-board', role: 'img', 'aria-label': pd.int(side, 'left') + ' of ' + ropes().length + ' ropes are still in the knot' }),
            race && playing() ? h('div', { class: 'txt-center c-text2', style: { fontSize: '15px', fontWeight: 700 } },
              rivals.map(function (r) { return r.team + ': ' + (ropes().length - r.left) + ' of ' + ropes().length + ' out'; }).join(', ')) : null,
            playing() ? h('div', { class: 'rope-asks' }, ask('again', 'Start again'), ask('skip', 'Skip this knot')) : null)));
    };
  };
})();
