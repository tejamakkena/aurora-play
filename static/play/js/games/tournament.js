/* Winner stays on: Four in a Row and Sea Battle with more players than the
 * board seats. The two players in a match get the normal controls; everyone
 * else (and everyone between matches) picks the winner or watches.
 * Port of TournamentController.swift. Loads after classic.js and duel.js
 * (files load in name order) and wraps their controllers. */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, C = AP.C, ui = AP.ui, pd = AP.pd;

  function panel(ctx, t) {
    var phase = t.phase || '';
    var champ = t.champion || '', chal = t.challenger || '';
    var mine = t.myPick || '';
    var content;
    if (phase === 'predict' && t.canPick) {
      var btn = function (id, name, label) {
        var picked = mine === id;
        return h('button', { class: 'press', key: 'pk-' + id,
          style: { appearance: 'none', width: '100%', minHeight: '96px', borderRadius: 'var(--r-card)', color: '#fff',
            fontSize: '24px', fontWeight: 900, background: picked ? AP.grad([C.orange, C.red]) : C.surface,
            border: 'none', opacity: mine && !picked ? 0.5 : 1 },
          onclick: function () { AP.haptic.tap(); ctx.send('pick', { playerID: id }); } },
          h('div', { style: { fontSize: '12px', letterSpacing: '3px', opacity: 0.8 } }, label.toUpperCase()), name);
      };
      content = h('div', { class: 'col gap14 pop-in', key: 'pick', style: { padding: '0 20px 20px' } },
        h('div', { class: 'txt-center', style: { fontWeight: 900, fontSize: '20px' } }, 'Who wins this one?'),
        btn(t.challengerID, chal, 'Challenger'), btn(t.championID, champ, 'Champion'),
        h('div', { class: 'txt-center c-text2', style: { fontWeight: 600 } }, 'A right call scores 50.'));
    } else if (phase === 'predict') {
      content = AP.waiting('up', 'flag.checkered', "You're up!", chal + ' vs ' + champ + '. The room is picking a winner.');
    } else if (phase === 'match') {
      content = AP.waiting('watch', 'tv', chal + ' vs ' + champ,
        mine ? 'You backed ' + (mine === t.championID ? champ : chal) : 'Watch the TV');
    } else if (phase === 'result') {
      var last = t.last || {};
      content = AP.waiting('res', 'trophy.fill', last.winner ? last.winner + ' wins' : 'A draw',
        (last.winner || last.champion || '') + ' stays on');
    } else {
      content = AP.waiting('tv', 'tv', 'Look at the TV');
    }
    return ui.shell({ title: 'Winner stays on', subtitle: 'Match ' + (t.match || 0) + ' of ' + (t.totalMatches || 0),
      secondsLeft: typeof t.secondsLeft === 'number' ? t.secondsLeft : null }, content);
  }

  ['connect4', 'battleship'].forEach(function (id) {
    var inner = AP.controllers[id];
    if (!inner) { return; }
    AP.controllers[id] = function (ctx) {
      var render = inner(ctx);
      return function (d) {
        var t = d && d.tournament;
        if (t && typeof t === 'object' && !(t.role === 'player' && t.phase === 'match')) { return panel(ctx, t); }
        return render(d);
      };
    };
  });
})();
