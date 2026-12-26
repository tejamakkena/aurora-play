/* Rumpus web controller: join, loading, error, rules and results.
 *
 * Ports of JoinRoomView, LoadingJoinView, ErrorJoinView, RulesInterstitialView
 * (.card layout) and ResultsControllerView from the iOS app.
 */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, C = AP.C, ui = AP.ui, S = AP.S, A = AP.act;

  var TV_COLORS = [C.cyan, C.indigo];
  var join = { code: '', name: '', shake: false, seeded: false, focusDone: false };

  // ---- Join ---------------------------------------------------------------

  function canJoin() { return join.code.length === 6 && join.name.trim().length > 0; }

  function attemptJoin() {
    if (!canJoin()) {
      AP.haptic.warning();
      join.shake = true;
      AP.changed();
      setTimeout(function () { join.shake = false; AP.changed(); }, 500);
      return;
    }
    if (document.activeElement && document.activeElement.blur) { document.activeElement.blur(); }
    AP.haptic.success();
    A.joinRoom(join.code, join.name.trim());
  }

  AP.screens = {};

  AP.screens.join = function () {
    if (!join.seeded) {
      join.seeded = true;
      join.name = AP.store('aurora_player_name') || '';
    }
    if (S.pendingJoinCode && S.pendingJoinCode !== join.lastPending) {
      join.code = S.pendingJoinCode;
      join.lastPending = S.pendingJoinCode;
    }

    var resume = S.resumableRoomCode;

    var top = h('div', { class: 'topbar', style: { justifyContent: 'flex-end' } },
      h('div', { class: 'status-pill' },
        h('span', { class: 'dot' + (S.serverUp ? '' : ' bad') }),
        S.serverUp ? 'Server connected' : 'Reconnecting...'));

    var header = h('div', { class: 'col center gap4 pop-in' },
      ui.rumpo('tv', 170, 170),
      h('div', { class: 't-hero' }, 'Play on TV'),
      h('div', { class: 'c-text2', style: { fontSize: '16px' } }, 'Your phone becomes the controller'));

    var codeCard = ui.card({},
      h('div', { class: 'col gap10' },
        ui.sectionLabel('Room code'),
        h('input', {
          class: 'field code' + (join.shake ? ' bad shake' : ''),
          key: 'join-code',
          type: 'text',
          placeholder: 'ABC123',
          value: join.code,
          maxlength: 6,
          autocomplete: 'off', autocorrect: 'off', autocapitalize: 'characters', spellcheck: 'false',
          inputmode: 'text',
          oninput: function (ev) {
            var clean = ev.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6);
            join.code = clean;
            if (clean.length === 6) { AP.haptic.tap(); }
            if (ev.target.value !== clean) { ev.target.value = clean; }
            AP.changed();
          },
          onkeydown: function (ev) {
            if (ev.key === 'Enter') { var n = document.querySelector('[data-key-name]'); if (n) { n.focus(); } }
          }
        }),
        h('div', { class: 'c-text3', style: { fontSize: '13px' } }, 'It is on the TV screen, under the QR code')));

    var nameCard = ui.card({},
      h('div', { class: 'col gap10' },
        ui.sectionLabel('Your name'),
        h('input', {
          class: 'field name', key: 'join-name', 'data-key-name': '1',
          type: 'text', placeholder: 'Enter name', value: join.name, maxlength: 20,
          autocomplete: 'off', autocapitalize: 'words',
          oninput: function (ev) { join.name = ev.target.value.slice(0, 20); AP.changed(); },
          onkeydown: function (ev) { if (ev.key === 'Enter') { attemptJoin(); } }
        })));

    var joinBtn = h('div', { onclick: function () { if (!canJoin()) { attemptJoin(); } } },
      ui.bigButton({ title: 'Join game', icon: 'arrow.right.circle.fill', colors: TV_COLORS,
                     enabled: canJoin(), onClick: attemptJoin }));

    var qr = ui.card({},
      h('div', { class: 'row gap14' },
        h('div', { class: 'row center', style: { width: '52px', height: '52px', borderRadius: 'var(--r-button)',
                   background: 'var(--panel-lit)', flex: '0 0 auto', justifyContent: 'center' } },
          AP.icon('qrcode.viewfinder', 28)),
        h('div', { class: 'col gap4 grow' },
          h('div', { style: { fontSize: '17px', fontWeight: 800 } }, 'Scan the QR instead'),
          h('div', { class: 'c-text2', style: { fontSize: '13px' } },
            'Point your camera at the QR code on the TV. It opens this page with the code filled in.'))));

    var resumeCard = resume ? ui.card({ tint: C.green },
      h('div', { class: 'col gap10' },
        h('div', { style: { fontSize: '17px', fontWeight: 800 } }, 'Back to your TV game'),
        h('div', { class: 'c-text2', style: { fontSize: '13px' } }, 'Room ' + resume + ' is still open for you.'),
        ui.bigButton({ title: 'Rejoin ' + resume, icon: 'arrow.counterclockwise',
                       colors: [C.green, C.cyan], onClick: A.resumeTVGame }))) : null;

    return h('div', { class: 'screen' }, top,
      h('div', { class: 'scroll' },
        h('div', { class: 'col gap20', style: { padding: '6px 20px 28px' } },
          header, resumeCard, codeCard, nameCard, joinBtn, qr,
          h('div', { class: 'txt-center c-text3', style: { fontSize: '11px' } },
            'Rumpus web controller. Some trivia questions come from Open Trivia DB (opentdb.com), CC BY-SA 4.0.'))));
  };

  // ---- Loading ------------------------------------------------------------

  var dots = { n: 0, timer: null };
  AP.screens.loading = function () {
    if (!dots.timer) {
      dots.timer = setInterval(function () {
        dots.n = (dots.n + 1) % 4;
        if (S.screen === 'loading') { AP.changed(); } else { clearInterval(dots.timer); dots.timer = null; }
      }, 450);
    }
    return h('div', { class: 'screen center', style: { gap: '28px' } },
      h('div', { class: 'col center', style: { gap: '28px' } },
        ui.rumpo('tv', 200, 200),
        h('div', { class: 'col center gap8' },
          h('div', { style: { fontSize: '26px', fontWeight: 900 } }, 'Joining room' + new Array(dots.n + 1).join('.')),
          h('div', { class: 'c-text2', style: { fontSize: '15px' } }, 'Finding your seat at the TV')),
        ui.spinner()),
      h('div', { class: 'w100', style: { padding: '0 32px', position: 'absolute', bottom: '24px' } },
        ui.ghostButton({ title: 'Cancel', icon: 'xmark', onClick: A.returnHome })));
  };

  // ---- Error --------------------------------------------------------------

  AP.screens.error = function () {
    return h('div', { class: 'screen center' },
      h('div', { class: 'col center', style: { gap: '24px', flex: 1, justifyContent: 'center' } },
        ui.rumpo('hotPotato', 200, 200),
        h('div', { class: 'col center gap8' },
          h('div', { class: 'txt-center', style: { fontSize: '26px', fontWeight: 900, padding: '0 24px' } },
            S.errorHint ? S.errorMessage : 'Could not join'),
          h('div', { class: 'c-text2 txt-center', style: { fontSize: '17px', padding: '0 32px' } }, S.errorHint || S.errorMessage))),
      h('div', { class: 'col gap12 w100', style: { padding: '0 32px 24px' } },
        ui.bigButton({ title: 'Try Again', icon: 'arrow.counterclockwise', colors: TV_COLORS, onClick: A.returnToJoin }),
        ui.ghostButton({ title: 'Back to home', icon: 'house.fill', onClick: A.returnHome })));
  };

  // ---- Rules --------------------------------------------------------------

  function leaveFab(size) {
    return h('div', { class: 'leave-fab' },
      h('button', {
        class: 'btn-round press' + (size === 'sm' ? ' sm' : ''), 'aria-label': 'Leave game',
        onclick: function () {
          AP.haptic.tap();
          ui.confirm({ title: 'Leave this game?', confirmTitle: 'Leave Game', onConfirm: A.leaveRoom });
        }
      }, AP.icon('xmark', size === 'sm' ? 13 : 15)));
  }
  AP.leaveFab = leaveFab;

  AP.screens.rules = function () {
    var rules = S.rules || { title: AP.game(S.room.gameID).name, objective: '', rules: [], controls: '' };
    var host = AP.isHost();
    var rows = (rules.rules || []).map(function (rule, i) {
      return h('div', { class: 'row slide-in', style: { alignItems: 'flex-start', gap: '12px', animationDelay: (0.1 + i * 0.06) + 's' } },
        h('div', { class: 'rule-num' }, String(i + 1)),
        h('div', { style: { fontSize: '15px', fontWeight: 600, color: 'rgba(255,255,255,0.92)', paddingTop: '4px' } }, rule));
    });
    var action = host
      ? h('div', { style: { paddingTop: '4px' } },
          ui.bigButton({ title: 'Begin game', icon: 'play.fill', onClick: A.beginGame }))
      : h('div', { class: 'row pulse', style: { justifyContent: 'center', gap: '10px', padding: '16px',
          borderRadius: 'var(--r-button)', background: C.surface2 } },
          ui.spinner(), h('span', { class: 'c-text2', style: { fontSize: '15px', fontWeight: 800 } }, 'Waiting for host to begin...'));

    return h('div', { class: 'screen' },
      leaveFab(),
      h('div', { class: 'scroll col' },
        h('div', { class: 'rules-card col gap16' },
          h('div', { class: 'row gap10' },
            ui.rumpo(ui.sceneRumpo(), 104, 104),
            h('div', { class: 'col gap4 grow' },
              h('div', { class: 'label' }, 'How to play'),
              h('div', { style: { fontSize: '28px', fontWeight: 900, lineHeight: 1.1 } }, rules.title))),
          h('div', { style: { fontSize: '17px', fontWeight: 700, color: C.yellow } }, rules.objective),
          h('div', { class: 'col gap10' }, rows),
          h('div', { class: 'row gap10', style: { padding: '12px 14px', borderRadius: 'var(--r-chip)', background: C.surface2 } },
            h('span', { style: { color: C.yellow, display: 'inline-flex' } }, AP.icon('hand.tap.fill', 15)),
            h('div', { class: 'c-text2', style: { fontSize: '14px' } }, rules.controls)),
          action)));
  };

  // ---- Results ------------------------------------------------------------

  function rankColor(rank) {
    return rank === 1 ? C.yellow : rank === 2 ? '#cccccc' : rank === 3 ? C.orange : 'rgba(255,255,255,0.1)';
  }
  AP.rankColor = rankColor;

  /* The finished game's ranking, best first: the server's own (room.results)
   * so a game that only knows its winner never lists the host first by
   * accident; older servers fall back to the seats sorted by score. Rows are
   * {id, name, score, scoreText, rank, detail}; equal ranks are a tie. scoreText is
   * what the score means in this game ("12 pts", "Winner"); "" shows none. */
  AP.finalRanking = function (room) {
    if (room.results && room.results.length) {
      return room.results.map(function (r) {
        return { id: r.playerID, name: r.name, score: r.score, rank: r.rank, detail: r.detail || null,
                 scoreText: typeof r.scoreLabel === 'string' ? r.scoreLabel : r.score + ' pts' };
      });
    }
    var rows = [];
    room.players.slice().sort(function (a, b) { return b.score - a.score; }).forEach(function (p, i) {
      var prev = rows[i - 1];
      rows.push({ id: p.id, name: p.name, score: p.score, rank: prev && prev.score === p.score ? prev.rank : i + 1, detail: null, scoreText: p.score + ' pts' });
    });
    return rows;
  };

  AP.screens.results = function () {
    var room = S.room;
    var sorted = AP.finalRanking(room);
    var me = null;
    sorted.forEach(function (p) { if (p.id === S.playerID) { me = p; } });
    var myRank = me ? me.rank : sorted.length;
    var tiedMe = sorted.filter(function (p) { return p.rank === myRank; }).length > 1;
    // Everyone wins or loses these together, so there is no "2nd".
    var coop = ['defuse', 'heist_escape', 'shared_kolam'].indexOf(room.gameID) >= 0
      || (room.gameID === 'knot_alone' && sorted.every(function (p) { return p.rank === 1; }));   // not a race
    // No winner by design (Truth or Dare): the server sends no score text.
    var social = sorted.every(function (p) { return p.scoreText === ''; });
    // Nobody scored a thing: that is a draw, not a table full of winners.
    var draw = !coop && !social && sorted.length > 1 && sorted.every(function (p) { return p.score === 0; });
    var won = coop ? !!me && me.score > 0 : myRank === 1 && !draw;
    var headline = coop ? (won ? 'You all did it!' : 'Not this time')
      : social ? 'Good game!'
      : draw ? "It's a draw!"
      : won ? (tiedMe ? 'You tied for the win!' : 'You won!')
      : (tiedMe ? 'You tied for ' : 'You came ') + AP.ordinal(myRank);
    // How close it was: the nudge towards one more game. Points games only.
    var gap = '';
    if (coop) { gap = won ? '' : 'One more go? You know how it works now.'; }
    else if (draw) { gap = 'Nobody scored. Settle it with a rematch?'; }
    else if (me && /pts$/.test(me.scoreText)) {
      var near = won ? sorted.filter(function (p) { return p.rank > 1; })[0]
        : sorted.filter(function (p) { return p.rank < me.rank; }).pop();
      var by = near ? (won ? me.score - near.score : near.score - me.score) : 0;
      if (by > 0) { gap = won ? by + ' ahead of ' + near.name : by + " more and you'd have caught " + near.name; }
    }
    var summary = me ? [me.detail, me.scoreText].filter(Boolean).join(', ') : '';

    var header = h('div', { class: 'col center gap4 pop-in txt-center', style: { padding: 'calc(16px + var(--safe-top)) 20px 0' } },
      ui.rumpo(won && !social ? 'crown' : AP.gameRumpo(room.gameID), 170, 170, won ? 'won' : undefined),
      h('div', { style: { fontSize: '36px', fontWeight: 900, lineHeight: 1.1, color: won ? C.yellow : '#fff' } }, headline),
      summary ? h('div', { style: { fontSize: '18px', fontWeight: 700 } }, summary) : null,
      h('div', { class: 'c-text2', style: { fontSize: '15px' } }, gap || AP.game(room.gameID).name));

    var board = h('div', { class: 'col gap8', style: { padding: '18px 20px 0' } },
      ui.sectionLabel('Leaderboard'),
      sorted.map(function (p, index) {
        var mine = p.id === S.playerID, top = p.rank <= 3;
        return h('div', { class: 'row gap12 rise-in', style: { padding: '10px 14px', borderRadius: 'var(--r-button)',
            background: mine ? 'var(--panel-lit)' : 'var(--panel)',
            border: mine ? '2.5px solid var(--yellow)' : '1px solid rgba(255,255,255,0.12)', animationDelay: (0.15 + Math.min(index, 8) * 0.05) + 's' } },
          h('div', { class: 'row', style: { width: '30px', height: '30px', borderRadius: '50%', justifyContent: 'center',
              fontSize: '14px', fontWeight: 800, color: top ? C.ink : 'rgba(255,255,255,0.75)',
              background: top ? rankColor(p.rank) : C.surface2, flex: '0 0 auto' } }, String(p.rank)),
          h('div', { class: 'col grow', style: { minWidth: 0 } },
            h('div', { style: { fontSize: '17px', fontWeight: mine ? 800 : 600, color: '#fff',
                whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' } }, p.name),
            p.detail ? h('div', { class: 'c-text2', style: { fontSize: '12px', fontWeight: 600, whiteSpace: 'nowrap',
                overflow: 'hidden', textOverflow: 'ellipsis' } }, p.detail) : null),
          mine ? ui.tag('YOU', C.yellow) : null,
          p.scoreText ? h('div', { class: 'num', style: { fontSize: '18px', fontWeight: 900 } }, p.scoreText) : null);
      }));

    // One tap after every game: which games land at real parties.
    var fb = S.feedback && S.feedback.room === room.code && S.feedback.results === room.results ? S.feedback.verdict : null;
    var tally = room.feedback || {};
    function fbPill(key, title, icon, tint, count) {
      var picked = fb === key;
      return h('button', { class: 'row grow press', style: { justifyContent: 'center', gap: '6px', padding: '12px 0',
          borderRadius: 'var(--r-button)', border: 'none', fontSize: '15px', fontWeight: 800,
          background: picked ? tint : C.surface2, color: picked ? C.ink : '#fff' },
          onclick: function () { A.sendFeedback(key); } },
        AP.icon(icon, 16), title, count > 0 ? h('span', { class: 'num', style: { opacity: 0.8 } }, String(count)) : null);
    }
    var feedbackRow = h('div', { class: 'col gap8', style: { padding: '0 20px 12px' } },
      h('div', { class: 'c-text2 txt-center', style: { fontSize: '13px', fontWeight: 800 } },
        fb ? 'Thanks! Tap again to change it' : 'Play this again?'),
      h('div', { class: 'row', style: { gap: '10px' } },
        fbPill('love', 'Loved it', 'heart.fill', C.yellow, tally.love || 0),
        fbPill('skip', 'Skip next time', 'forward.fill', C.text3, tally.skip || 0)));

    var host = AP.isHost();
    var footer;
    if (room.night && AP.nightResultsPanel) {
      footer = h('div', { style: { padding: '0 20px 12px' } }, AP.nightResultsPanel(room));
    } else if (host) {
      footer = h('div', { style: { padding: '0 20px 12px' } },
        ui.bigButton({ title: 'Play again', icon: 'arrow.clockwise', colors: [C.purple, C.pink], onClick: A.playAgain }));
    } else {
      footer = h('div', { class: 'row', style: { padding: '0 20px 12px', justifyContent: 'center', gap: '8px' } },
        ui.spinner(), h('span', { class: 'c-text2', style: { fontSize: '15px' } }, 'Waiting for the host to start a rematch'));
    }

    return h('div', { class: 'screen' },
      h('div', { class: 'scroll' }, header, board),
      feedbackRow,
      footer,
      h('div', { style: { padding: '0 20px calc(28px + var(--safe-bottom))' } },
        ui.ghostButton({ title: 'Leave Room', icon: 'arrow.left.circle', onClick: A.leaveRoom })));
  };

  // ---- Playing: the controller + chrome ---------------------------------

  AP.screens.retired = function (game) {
    return ui.waitingState('gamecontroller.fill', game.name, 'This game has been retired. Pick another game on the TV.');
  };
})();
