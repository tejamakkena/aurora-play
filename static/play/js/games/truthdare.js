/* Truth or Dare. The host phone runs the table (names, level, judging, end);
 * any other phone is a read-only view, except that the player on turn can
 * pick truth or dare and switch for themselves.
 */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, C = AP.C, ui = AP.ui, pd = AP.pd;

  var TINT = C.pink;
  var LEVEL_LABEL = { family: 'Family', teens: 'Teens', adults: 'Adults' };
  var LEVEL_NOTE = { family: 'All ages', teens: 'Cheeky', adults: 'Party' };

  function body(kids) { return h('div', { class: 'col gap16', style: { flex: '1 1 auto', minHeight: 0 } }, kids); }

  function scoreRow(p, current) {
    var on = p.id === current;
    return h('div', { class: 'row', key: 'sc-' + p.id,
      style: { justifyContent: 'space-between', padding: '8px 12px', borderRadius: '12px',
        background: on ? AP.alpha(TINT, 0.22) : C.surface, border: '1px solid ' + (on ? TINT : 'transparent') } },
      h('span', { style: { fontWeight: 700 } }, p.name), h('span', { class: 'c-text2', style: { fontWeight: 800 } }, String(p.score)));
  }

  function endButton(ctx) {
    return ui.ghostButton({ title: 'End game', icon: 'xmark.circle.fill', onClick: function () {
      ui.confirm({ title: 'End the game and show the scores?', confirmTitle: 'End game',
        onConfirm: function () { ctx.send('end', {}); } });
    } });
  }

  AP.controllers.truth_or_dare = function (ctx) {
    var draft = '', dareText = '', dareTarget = '', dareOpen = false, dareSent = false;
    // Everyone but the player on the spot rates the answer or the dare.
    function ratingRow(d) {
      var mine = pd.int(d, 'myRating');
      var stars = [1, 2, 3].map(function (n) {
        return h('button', { class: 'press', style: { border: 'none', background: 'none', color: C.yellow, padding: '0 6px' },
          'aria-label': n + ' stars', onclick: function () { AP.haptic.tap(); ctx.send('rate', { stars: n }); } },
          AP.icon(n <= mine ? 'star.fill' : 'star', 34));
      });
      return h('div', { class: 'col center gap6', key: 'rate', style: { padding: '0 20px 10px' } },
        h('div', { class: 'c-text2', style: { fontSize: '13px', fontWeight: 800 } }, mine ? 'Your rating' : 'Rate it'),
        h('div', { class: 'row', style: { justifyContent: 'center' } }, stars));
    }
    // Write a dare for someone else; it comes up the next time they pick dare.
    function secretDare(d) {
      var targets = pd.dicts(d, 'dareTargets').filter(function (t) { return typeof t.id === 'string' && typeof t.name === 'string'; });
      if (!targets.length) { return null; }
      var waiting = pd.int(d, 'myDaresWaiting');
      var head = h('button', { class: 'row press', style: { gap: '8px', border: 'none', background: 'none', color: C.pink,
          fontSize: '15px', fontWeight: 800, padding: '4px 0' }, onclick: function () { dareOpen = !dareOpen; ctx.refresh(); } },
        AP.icon('envelope.fill', 18), waiting ? 'Secret dares waiting: ' + waiting : 'Write a secret dare');
      if (!dareOpen) { return h('div', { key: 'sd', style: { padding: '0 20px 10px' } }, head); }
      var select = h('select', { style: { width: '100%', padding: '10px', borderRadius: 'var(--r-button)', background: C.surface2,
          color: '#fff', border: 'none', fontSize: '15px' },
          onchange: function (e) { dareTarget = e.target.value; dareSent = false; ctx.refresh(); } },
        [h('option', { value: '' }, 'Pick a player')].concat(targets.map(function (t) {
          return h('option', { value: t.id, selected: dareTarget === t.id }, t.name);
        })));
      return h('div', { class: 'col gap10', key: 'sd', style: { padding: '0 20px 10px' } }, head, select,
        ui.answerField({ key: 'sdtext', placeholder: 'Your dare for them', value: dareText,
          onInput: function (v) { dareText = v; ctx.refresh(); } }),
        ui.ctlButton({ title: dareSent ? 'Sent in secret' : 'Send in secret', icon: 'envelope.fill', tint: C.pink,
          enabled: !!dareTarget && dareText.trim().length > 0,
          onClick: function () { ctx.send('secret_dare', { targetID: dareTarget, text: dareText }); dareText = ''; dareSent = true; ctx.refresh(); } }));
    }
    return function (d) {
      var phase = pd.str(d, 'phase', 'setup');
      var isHost = pd.bool(d, 'isHost');
      var isMyTurn = pd.bool(d, 'isMyTurn');
      var people = pd.dicts(d, 'participants').filter(function (p) { return typeof p.id === 'string' && typeof p.name === 'string'; })
        .map(function (p) { return { id: p.id, name: p.name, score: typeof p.score === 'number' ? p.score : 0 }; });
      var current = pd.str(d, 'currentID');
      var who = pd.str(d, 'currentName');
      var kind = pd.str(d, 'kind');
      var prompt = pd.str(d, 'prompt');
      var level = pd.str(d, 'level', 'family');
      var min = pd.int(d, 'minPlayers') || 2;
      var content;

      if (phase === 'setup') {
        if (!isHost) {
          content = AP.waiting('setup', 'person.3.fill', 'The host is adding players', 'Look at the TV');
        } else {
          var add = function () {
            var v = draft.trim();
            if (!v) { return; }
            draft = '';
            ctx.send('add_names', { names: v });
            ctx.refresh();
          };
          var pad = { padding: '0 20px' };
          content = h('div', { class: 'scroll pop-in', key: 'setup' },
            h('div', { class: 'col gap14', style: { paddingBottom: '20px' } },
              h('div', { class: 'c-text2', style: { fontSize: '15px', fontWeight: 600, padding: '0 20px' } },
                'Type a name and add it. Several names separated by commas work too.'),
              ui.answerField({ key: 'td-name', placeholder: 'Player name', value: draft, maxLength: 20,
                onInput: function (v) { draft = v; ctx.refresh(); }, onSubmit: add }),
              ui.ctlButton({ title: 'Add name', tint: TINT, enabled: draft.trim().length > 0, onClick: add }),
              h('div', { class: 'col gap8', style: pad }, people.map(function (p) {
                return h('div', { class: 'row', key: 'p-' + p.id,
                  style: { justifyContent: 'space-between', padding: '10px 14px', borderRadius: '12px', background: C.surface } },
                  h('span', { style: { fontWeight: 700 } }, p.name),
                  h('button', { class: 'press', 'aria-label': 'Remove ' + p.name,
                    style: { appearance: 'none', background: 'none', border: 0, color: C.text2, fontWeight: 800, fontSize: '16px' },
                    onclick: function () { ctx.send('remove_name', { id: p.id }); } }, 'Remove'));
              })),
              h('div', { class: 'c-text2', style: { fontSize: '13px', fontWeight: 700, letterSpacing: '0.08em', padding: '0 20px' } }, 'LEVEL'),
              h('div', { class: 'row gap8', style: pad }, ['family', 'teens', 'adults'].map(function (l) {
                var sel = level === l;
                return h('button', { class: 'press', key: 'lv-' + l,
                  style: { appearance: 'none', flex: '1 1 0', padding: '10px 6px', borderRadius: '12px', color: '#fff',
                    background: sel ? AP.alpha(TINT, 0.3) : C.surface, border: '1px solid ' + (sel ? TINT : 'transparent') },
                  onclick: function () { ctx.send('set_level', { level: l }); } },
                  h('div', { style: { fontWeight: 800 } }, LEVEL_LABEL[l]),
                  h('div', { class: 'c-text2', style: { fontSize: '12px' } }, LEVEL_NOTE[l]));
              })),
              ui.ctlButton({ title: people.length >= min ? 'Start game' : 'Add at least ' + min + ' players', icon: 'play.fill',
                tint: TINT, enabled: people.length >= min, onClick: function () { ctx.send('start_play', {}); } }),
              h('div', { style: pad }, endButton(ctx))));
        }
      } else if (phase === 'choose') {
        var canPick = isHost || isMyTurn;
        content = h('div', { class: 'col gap16 pop-in', key: 'choose', style: { flex: '1 1 auto', padding: '0 20px 20px', justifyContent: 'center' } },
          h('div', { class: 'txt-center', style: { fontSize: '30px', fontWeight: 800 } }, who),
          h('div', { class: 'txt-center c-text2', style: { fontSize: '17px', fontWeight: 600 } },
            canPick ? 'Truth or dare?' : 'is choosing: truth or dare?'),
          canPick ? h('div', { class: 'col gap12' },
            ui.bigButton({ title: 'Truth', icon: 'bubble.left.and.bubble.right.fill', paint: true, colors: [C.ice, C.blue], onClick: function () { ctx.send('choose', { kind: 'truth' }); } }),
            ui.bigButton({ title: 'Dare', icon: 'flame.fill', paint: true, colors: [C.orange, C.red], onClick: function () { ctx.send('choose', { kind: 'dare' }); } })) : null);
      } else if (phase === 'prompt' || phase === 'punish') {
        var label = kind === 'truth' ? 'TRUTH' : kind === 'dare' ? 'DARE' : 'PUNISHMENT';
        var accent = kind === 'truth' ? C.ice : kind === 'dare' ? C.orange : C.red;
        var canSwitch = pd.bool(d, 'canSwitch') && (isHost || isMyTurn);
        var buttons = [];
        if (isHost) {
          if (phase === 'punish') {
            buttons.push(ui.ctlButton({ title: 'Did the punishment', icon: 'checkmark.circle.fill', tint: C.green, onClick: function () { ctx.send('done', {}); } }));
            buttons.push(ui.ctlButton({ title: 'Refused (-2)', icon: 'xmark.circle.fill', tint: C.red, onClick: function () { ctx.send('skip', {}); } }));
          } else {
            buttons.push(ui.ctlButton({ title: kind === 'truth' ? 'Told the truth (+1)' : 'Did the dare (+2)', icon: 'checkmark.circle.fill',
              tint: C.green, onClick: function () { ctx.send('done', {}); } }));
            if (kind === 'truth') {
              buttons.push(ui.ctlButton({ title: 'Caught lying', icon: 'exclamationmark.triangle.fill', tint: C.red,
                onClick: function () { ctx.send('caught', {}); } }));
            }
            buttons.push(ui.ctlButton({ title: 'Skip (-1)', icon: 'forward.fill', tint: C.text2, onClick: function () { ctx.send('skip', {}); } }));
          }
        }
        if (canSwitch) {
          buttons.push(ui.ctlButton({ title: kind === 'truth' ? 'Switch to a dare' : 'Switch to a truth', icon: 'arrow.left.arrow.right',
            tint: C.purple, onClick: function () { ctx.send('switch', {}); } }));
        }
        content = h('div', { class: 'scroll pop-in', key: 'prompt' },
          h('div', { class: 'col gap14', style: { padding: '0 20px 20px' } },
            h('div', { class: 'txt-center', style: { fontSize: '22px', fontWeight: 800 } }, who),
            pd.bool(d, 'fromFriend') ? h('div', { class: 'txt-center', style: { color: C.pink, fontSize: '12px', fontWeight: 800 } }, 'A friend wrote this one') : null,
            AP.promptCard(prompt, label, accent),
            isHost ? null : h('div', { class: 'txt-center c-text2', style: { fontWeight: 600 } }, 'The host judges this one'),
            buttons));
      } else {
        content = AP.waiting('over', 'party.popper.fill', 'Game over', 'Final scores are on the TV');
      }

      var live = (phase === 'choose' || phase === 'prompt' || phase === 'punish');
      var scores = live
        ? h('div', { class: 'col gap6', style: { padding: '0 20px 12px' } }, people.map(function (p) { return scoreRow(p, current); })) : null;
      var extras = live ? [pd.bool(d, 'canRate') ? ratingRow(d) : null, secretDare(d)] : [];
      var foot = (isHost && phase !== 'setup' && phase !== 'over') ? h('div', { style: { padding: '0 20px 16px' } }, endButton(ctx)) : null;
      return ui.shell({ title: 'Truth or Dare', subtitle: phase === 'setup' ? 'Add the players' : (LEVEL_LABEL[level] || '') + ' level' },
        body([content].concat(extras.slice(0, 1), [scores], extras.slice(1), [foot])));
    };
  };
})();
