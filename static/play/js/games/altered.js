/* Altered Memory: remember the shelf, answer about it, then work out whose
 * copy was altered. Port of AlteredMemoryControllerView.swift.
 *
 * Nobody is told that their copy was the altered one, and nothing the server
 * sends says so, so this page has nothing to hide or hint at.
 */
(function () {
  'use strict';
  var AP = window.AP;
  var h = AP.h, C = AP.C, ui = AP.ui, kit = AP.kit, pd = AP.pd;
  var waiting = AP.waiting;

  var NAMES = {
    ball: ['ball', 'balls'], kite: ['kite', 'kites'], umbrella: ['umbrella', 'umbrellas'], hat: ['hat', 'hats'],
    cup: ['cup', 'cups'], cake: ['cake', 'cakes'], fish: ['fish', 'fish'], drum: ['drum', 'drums'],
    sock: ['sock', 'socks'], key: ['key', 'keys'], book: ['book', 'books'], lamp: ['lamp', 'lamps'],
    car: ['car', 'cars'], mango: ['mango', 'mangoes'], bell: ['bell', 'bells'], leaf: ['leaf', 'leaves']
  };

  // ---- the drawings (static/play/js/memory_art.js) ---------------------------
  function thing(name, colour, size) {
    var art = AP.memoryArt, ink = '#' + art.ink;
    var fill = '#' + (art.colours[colour] || '9C86E0');
    var paints = {
      main: { fill: fill, stroke: ink, 'stroke-width': 4, 'stroke-linejoin': 'round' },
      ink: { fill: ink },
      line: { fill: 'none', stroke: ink, 'stroke-width': 4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' },
      shade: { fill: '#000', 'fill-opacity': 0.18 },
      light: { fill: '#fff', 'fill-opacity': 0.55 }
    };
    return h('svg', { viewBox: '-3 0 106 100', style: { width: size, height: size, display: 'block' }, 'aria-hidden': 'true' },
      (art.things[name] || []).map(function (s) { return h('path', Object.assign({ d: s[1] }, paints[s[0]])); }));
  }

  /** One, a pair, a triangle or a square of the same thing. */
  function pile(item) {
    var n = item.count, size = n === 1 ? '78%' : '46%', kids = [];
    for (var i = 0; i < n; i++) { kids.push(h('div', { style: { width: size, display: 'flex', justifyContent: 'center' } }, thing(item.thing, item.colour, '100%'))); }
    return h('div', { style: { width: '100%', aspectRatio: '1', display: 'flex', flexWrap: 'wrap', gap: '4%',
      alignContent: 'center', justifyContent: 'center' } }, kids);
  }

  function said(item) { return item.count + ' ' + item.colour + ' ' + (NAMES[item.thing] || [item.thing, item.thing])[item.count === 1 ? 0 : 1]; }

  function shelf(items, cols, marked) {
    return h('div', { class: 'altered-shelf', style: { gridTemplateColumns: 'repeat(' + cols + ', 1fr)' } },
      items.map(function (item, i) {
        return h('div', { class: 'altered-spot' + (marked && marked.indexOf(i) >= 0 ? ' changed' : ''),
          role: 'img', 'aria-label': said(item) }, pile(item));
      }));
  }

  // ---- questions ---------------------------------------------------------------
  function optionFace(o) {
    if (o.thing) { return h('span', { class: 'altered-spot small' }, thing(o.thing, null, '40px')); }
    if (o.colour) {
      return h('span', { style: { width: '34px', height: '34px', borderRadius: '50%', flex: '0 0 auto',
        background: '#' + AP.memoryArt.colours[o.colour], border: '3px solid #' + AP.memoryArt.ink } });
    }
    return null;
  }

  function questionCard(q) {
    return h('div', { class: 'col center gap8', style: { padding: '10px 20px' } },
      q.thing ? h('div', { class: 'altered-spot', style: { width: '92px' } }, thing(q.thing, null, '100%')) : null,
      h('div', { class: 'txt-center', style: { fontSize: '25px', fontWeight: 900, lineHeight: 1.15 } }, q.text));
  }

  AP.controllers.altered_memory = function (ctx) {
    return function (d) {
      var phase = pd.str(d, 'phase', 'ready');
      var cols = pd.int(d, 'cols', 3);
      var q = d.question, reveal = d.reveal, content, subtitle = 'Round ' + pd.int(d, 'round') + ' of ' + pd.int(d, 'totalRounds');

      if (!pd.bool(d, 'isPlaying')) {
        content = waiting('late', 'eye.fill', 'You join at the next shelf', 'Listen in. Somebody here is remembering it wrong.');
      } else if (phase === 'ready') {
        content = waiting('ready', 'eye.fill', 'Get ready to remember', 'Hold your phone so nobody else can see it.');
      } else if (phase === 'look') {
        subtitle = 'Things, colours, numbers, places';
        content = h('div', { class: 'col gap14 pop-in px20', key: 'look', style: { flex: '1 1 auto', justifyContent: 'center' } },
          h('div', { class: 'txt-center', style: { fontSize: '26px', fontWeight: 900 } }, 'Remember this shelf'),
          shelf(pd.dicts(d, 'shelf'), cols));
      } else if (phase === 'ask' && q) {
        subtitle = 'Question ' + pd.int(d, 'questionNumber') + ' of ' + pd.int(d, 'questionCount');
        var mine = d.myAnswer;
        content = h('div', { class: 'col gap14 pop-in', key: 'q' + d.questionNumber, style: { flex: '1 1 auto', justifyContent: 'center' } },
          questionCard(q),
          h('div', { class: 'px20', style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' } },
            q.options.map(function (o) {
              return h('button', { class: 'choice-row press' + (mine === o.id ? ' sel' : ''), key: 'o-' + o.id, disabled: !!mine,
                style: { minHeight: '76px', justifyContent: 'center', gap: '10px', opacity: mine && mine !== o.id ? 0.45 : 1 },
                onclick: mine ? null : function () { AP.haptic.tap(); ctx.send('answer', { option: o.id }); } },
                optionFace(o), h('span', { style: { fontSize: '18px', fontWeight: 800 } }, o.label));
            })),
          h('div', { class: 'txt-center c-text2', style: { fontSize: '15px', fontWeight: 700 } },
            mine ? 'Locked in. Keep it to yourself.' : 'Answer what you remember seeing.'));
      } else if (phase === 'compare' && q) {
        subtitle = 'Who said what';
        var who = d.said || {};
        content = h('div', { class: 'col gap10 pop-in', key: 'c' + d.questionNumber, style: { flex: '1 1 auto', justifyContent: 'center' } },
          questionCard(q),
          h('div', { class: 'px20 col gap8' }, q.options.filter(function (o) { return (who[o.id] || []).length; }).map(function (o) {
            return h('div', { class: 'choice-row', key: 's-' + o.id, style: { gap: '12px' } }, optionFace(o),
              h('span', { class: 'grow' }, o.label, h('span', { class: 'detail' }, who[o.id].join(', '))));
          })));
      } else if (phase === 'vote') {
        subtitle = 'Argue, then vote';
        content = h('div', { class: 'col gap10 px20', key: 'vote', style: { padding: '8px 20px 24px' } },
          h('div', { class: 'txt-center', style: { fontSize: '25px', fontWeight: 900 } }, 'Whose shelf was altered?'),
          h('div', { class: 'txt-center c-text2', style: { fontSize: '15px', fontWeight: 700 } }, 'It could be yours. Spotting yourself pays most.'),
          pd.dicts(d, 'suspects').map(function (s) {
            return ui.choiceRow({ text: s.isMe ? s.name + ' (me)' : s.name, selected: d.myVote === s.id,
              onClick: function () { ctx.send('vote', { targetID: s.id }); } });
          }));
      } else if (phase === 'reveal' && reveal) {
        subtitle = '+' + pd.int(d, 'myPoints') + ' for you this round';
        var me = pd.bool(d, 'wasMine');
        content = h('div', { class: 'col gap12 px20 pop-in', key: 'rev', style: { padding: '4px 20px 24px' } },
          h('div', { class: 'txt-center', style: { fontSize: '27px', fontWeight: 900, color: C.yellow } },
            me ? 'It was you' : 'It was ' + reveal.alteredName),
          ui.sectionLabel('What everyone else saw'), shelf(reveal.shelf, cols, reveal.changedSlots),
          ui.sectionLabel(me ? 'What you saw' : 'What ' + reveal.alteredName + ' saw'), shelf(reveal.copy, cols, reveal.changedSlots),
          h('div', { class: 'txt-center', style: { fontSize: '16px', fontWeight: 700 } }, reveal.changes.join('. ') + '.'));
      } else {
        content = waiting('tv', 'tv', 'Look at the TV');
      }
      return ui.shell({ title: 'Altered Memory', subtitle: subtitle, secondsLeft: pd.int(d, 'secondsLeft') },
        h('div', { class: 'scroll', key: 'altered-' + phase, style: { display: 'flex', flexDirection: 'column' } }, content));
    };
  };
})();
