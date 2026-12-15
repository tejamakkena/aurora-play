/* Two Truths and a Lie (game id host_lies, which used to be The Host Is Lying).
 * Write two truths and a lie about yourself, then take turns in the hot seat
 * while everyone else picks the lie. Port of HostLiesController.swift. */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, C = AP.C, ui = AP.ui, pd = AP.pd;

  function body(kids) { return h('div', { class: 'col gap16', style: { flex: '1 1 auto', minHeight: 0 } }, kids); }

  AP.controllers.host_lies = function (ctx) {
    var facts = ['', '', ''], lie = null;
    return function (d) {
      var phase = pd.str(d, 'phase', 'write');
      var subject = pd.str(d, 'subject');
      var amSubject = pd.bool(d, 'amSubject');
      var statements = pd.strings ? pd.strings(d, 'statements')
        : (Array.isArray(d.statements) ? d.statements.filter(function (s) { return typeof s === 'string'; }) : []);
      var myVote = typeof d.myVote === 'number' ? d.myVote : null;
      var rev = d.reveal && typeof d.reveal === 'object' ? d.reveal : null;

      function list(selectable) {
        return h('div', { class: 'col gap10', key: 'list', style: { padding: '0 20px' } }, statements.map(function (s, i) {
          return ui.choiceRow({ text: (i + 1) + '. ' + s, selected: myVote === i, disabled: !selectable || myVote !== null,
            onClick: function () { ctx.send('vote', { index: i }); } });
        }));
      }

      var content, subtitle = '';
      if (phase === 'write') {
        subtitle = 'Two truths, one lie';
        if (pd.bool(d, 'hasWritten')) {
          content = AP.waiting('ready', 'checkmark.circle.fill', "You're ready", 'Waiting for everyone else to finish theirs');
        } else {
          var ready = lie !== null && facts.every(function (f) { return f.trim().length > 0; });
          content = h('div', { class: 'scroll pop-in', key: 'write' },
            h('div', { class: 'col gap12', style: { padding: '0 20px 20px' } },
              h('div', { class: 'txt-center c-text2', style: { fontWeight: 600, fontSize: '15px' } },
                'Write three things about yourself. Two true, one lie. Tap Mark as lie on the fake one.'),
              [0, 1, 2].map(function (i) {
                return h('div', { class: 'col gap8', key: 'f' + i },
                  ui.answerField({ key: 'fact' + i, placeholder: 'Statement ' + (i + 1), value: facts[i],
                    onInput: function (v) { facts[i] = v; ctx.refresh(); } }),
                  h('button', { class: 'press', key: 'lie' + i,
                    style: { appearance: 'none', alignSelf: 'flex-end', padding: '8px 14px', borderRadius: '999px', color: '#fff',
                      fontSize: '14px', fontWeight: 800, border: 'none', background: lie === i ? C.red : C.surface },
                    onclick: function () { AP.haptic.tap(); lie = i; ctx.refresh(); } }, lie === i ? 'This is my lie' : 'Mark as lie'));
              }),
              ui.ctlButton({ title: 'Lock in', icon: 'paperplane.fill', tint: C.orange, enabled: ready,
                onClick: function () {
                  ctx.send('submit', { facts: facts.map(function (f) { return f.trim(); }), lie: lie });
                } })));
        }
      } else if (phase === 'grill') {
        subtitle = amSubject ? "You're in the hot seat" : 'Grill ' + subject;
        content = amSubject
          ? AP.waiting('hot', 'flame.fill', "You're in the hot seat", "Answer their questions. Don't give away your lie.")
          : h('div', { class: 'col gap12 pop-in', key: 'grill' }, list(false),
              h('div', { class: 'txt-center c-text2', style: { fontWeight: 600, padding: '0 20px' } },
                'Ask ' + subject + ' questions out loud. Voting opens soon.'));
      } else if (phase === 'vote') {
        subtitle = amSubject ? 'Keep a straight face' : 'Find the lie';
        content = pd.bool(d, 'canVote')
          ? h('div', { class: 'col gap12 pop-in', key: 'vote' },
              h('div', { class: 'txt-center', style: { fontWeight: 900, fontSize: '18px' } }, 'Tap the lie'), list(true))
          : AP.waiting('pick', 'eye.fill', "They're picking your lie", 'Keep a straight face');
      } else if (phase === 'reveal') {
        subtitle = 'The truth comes out';
        var li = rev && typeof rev.lieIndex === 'number' ? rev.lieIndex : -1;
        var lieText = li >= 0 && li < statements.length ? 'The lie: ' + statements[li] : '';
        if (amSubject) { content = AP.waiting('rs', 'theatermasks.fill', 'Your lie is out', 'Check the TV to see who you fooled'); }
        else if (rev && typeof rev.spotted === 'boolean') {
          content = AP.waiting('rv', rev.spotted ? 'checkmark.seal.fill' : 'xmark.circle.fill',
            rev.spotted ? 'You spotted it!' : 'You were fooled', lieText);
        } else { content = AP.waiting('rt', 'tv', 'Look at the TV', lieText); }
      } else {
        content = AP.waiting('tv', 'tv', 'Look at the TV');
      }
      return ui.shell({ title: 'Two Truths and a Lie', subtitle: subtitle, secondsLeft: pd.int(d, 'secondsLeft') },
        body([content]));
    };
  };
})();
