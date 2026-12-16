const test = require('node:test');
const assert = require('node:assert/strict');
const sp = require('../../gamenow/web/spines.js');

const g = (id, name, extra) => ({ id, name, category: 'game', color: '#336699', ...(extra || {}) });
const STATE = {
  playing: null,
  items: {
    games: [g('hades', 'Hades'), g('halo', 'Halo Infinite'), g('celeste', 'Celeste'), g('7d', '7 Days to Die'), g('alan', 'alan wake 2')],
    recent: [{ id: 'recent:hades', name: 'Hades', category: 'game' }, { id: 'recent:plex', name: 'Plex', category: 'video' }],
    apps: [{ id: 'stock-plex', name: 'Plex', color: '#e5a00d' }],
    utilities: [{ id: 'action:add', name: 'Add game' }],
    settings: [{ id: 'action:lightres', name: 'Light on resources', toggle: false }, { id: 'action:theme', name: 'Theme', subtitle: 'Obsidian' }],
  },
};

test('spines: sections in order, empty ones left out', () => {
  const m = sp.build(STATE);
  assert.deepEqual(m.sections.map((s) => s.id), ['recent', 'az', 'apps', 'utilities', 'settings']);
  const noRecent = sp.build({ items: { ...STATE.items, recent: [] } });
  assert.deepEqual(noRecent.sections.map((s) => s.id), ['az', 'apps', 'utilities', 'settings']);
});

test('spines: A to Z sorts by name, ignoring case, with # for digits', () => {
  const m = sp.build(STATE);
  const az = m.items.filter((it) => m.sections[it.sec].id === 'az');
  assert.deepEqual(az.map((it) => it.kind === 'div' ? `[${it.letter}]` : it.id),
    ['[#]', '7d', '[A]', 'alan', '[C]', 'celeste', '[H]', 'hades', 'halo']);
});

test('spines: Playing comes first and drops the game from Recent', () => {
  const m = sp.build({ ...STATE, playing: 'hades' });
  assert.equal(m.sections[0].id, 'playing');
  assert.equal(m.items[0].running, true);
  assert.ok(!m.items.some((it) => it.id === 'recent:hades'));
  assert.equal(sp.start(m), 0);
  // a playing id that isn't in the library is ignored
  assert.equal(sp.build({ ...STATE, playing: 'gone' }).sections[0].id, 'recent');
});

test('spines: Recent keeps at most eight and sorts apps as apps', () => {
  const recent = Array.from({ length: 12 }, (_, n) => ({ id: `recent:x${n}`, name: `X${n}`, category: 'game' }));
  const m = sp.build({ items: { ...STATE.items, recent } });
  assert.equal(m.sections[0].end - m.sections[0].start + 1, sp.RECENT_MAX);
  assert.equal(sp.build(STATE).items[1].kind, 'app');
});

test('spines: left and right skip letter markers and stop at the ends', () => {
  const m = sp.build(STATE);
  const f0 = sp.start(m);
  assert.equal(f0, 0);
  assert.equal(sp.step(m, f0, -1), 0);
  const firstAz = m.sections[1].start;          // the [#] marker
  assert.equal(sp.step(m, firstAz - 1, 1), firstAz + 1);
  const lastN = m.items.length - 1;
  assert.equal(sp.step(m, lastN, 1), lastN);
});

test('spines: LB goes to the start of this section first, then the previous one', () => {
  const m = sp.build(STATE);
  const halo = m.items.findIndex((it) => it.id === 'halo');
  const azFirst = m.items.findIndex((it) => it.id === '7d');
  assert.equal(sp.jumpSection(m, halo, -1), azFirst);
  assert.equal(sp.jumpSection(m, azFirst, -1), 0);
  assert.equal(sp.jumpSection(m, 0, -1), 0);
  assert.equal(sp.jumpSection(m, 0, 1), azFirst);
  const set = m.sections[4].start;
  assert.equal(sp.jumpSection(m, set, 1), set);
});

test('spines: letter jump finds the first game under each letter', () => {
  const m = sp.build(STATE);
  const list = sp.letters(m);
  const at = (L) => list.find((x) => x.letter === L).index;
  assert.equal(m.items[at('H')].id, 'hades');
  assert.equal(m.items[at('#')].id, '7d');
  assert.equal(at('Z'), -1);
  const h = list.findIndex((x) => x.letter === 'H');
  assert.equal(list[sp.stepLetter(list, h, 1)].letter, 'H');       // nothing after H
  assert.equal(list[sp.stepLetter(list, h, -1)].letter, 'C');      // skips D to G
  const halo = m.items.findIndex((it) => it.id === 'halo');
  assert.equal(list[sp.letterStart(m, halo, list)].letter, 'H');
  assert.equal(list[sp.letterStart(m, 0, list)].letter, '#');      // from Recent: first with games
});

test('spines: layout keeps the open spine at the anchor once past the start', () => {
  const m = sp.build(STATE);
  const G = sp.GEOMETRY;
  const first = sp.layout(m, 0);
  assert.equal(first[0].left, G.mx);
  assert.equal(first[0].width, G.open);
  assert.equal(first[1].width, G.spine);
  const deep = m.items.findIndex((it) => it.id === 'halo');
  const pos = sp.layout(m, deep);
  assert.equal(pos[deep].left, G.anchor);
  assert.equal(pos[deep].width, G.open);
  const marker = m.items.findIndex((it) => it.kind === 'div');
  assert.equal(pos[marker].width, G.div);
  // a section gap before each new section
  const azFirst = m.sections[1].start;
  assert.equal(pos[azFirst].left - (pos[azFirst - 1].left + pos[azFirst - 1].width), G.gap + G.sectionGap);
});

test('spines: only items on screen are listed as visible', () => {
  const pos = [{ left: -500, width: 112 }, { left: 0, width: 112 }, { left: 1900, width: 112 }, { left: 3000, width: 112 }];
  assert.deepEqual(sp.visible(pos, 1920, 0), [1, 2]);
  assert.deepEqual(sp.visible(pos, 1920, 400), [0, 1, 2]);
});

test('spines: map shows a bar per item, blocks of ten in a big section', () => {
  const m = sp.build(STATE);
  const map = sp.map(m, 0);
  assert.equal(map[0].cur, true);
  assert.equal(map[0].bars.length, 2);
  assert.equal(map[1].bars.length, 5);          // markers have no bar
  assert.equal(map[4].bars[0].color, null);     // settings are grey
  const many = Array.from({ length: 95 }, (_, n) => g(`g${n}`, `Game ${String(n).padStart(2, '0')}`));
  const big = sp.build({ items: { games: many } });
  const bars = sp.map(big, big.items.findIndex((it) => it.id === 'g25'))[0].bars;
  assert.equal(bars.length, 10);
  assert.ok(bars.every((b) => b.block));
  assert.equal(bars.filter((b) => b.cur).length, 1);
});

test('spines: label words', () => {
  const now = new Date(2026, 11, 16, 20, 0).getTime() / 1000;
  const yesterday = new Date(2026, 11, 15, 22, 0).getTime() / 1000;
  const tile = g('hades', 'Hades', { lastPlayed: yesterday, playSeconds: 34 * 3600, provider: 'steam', favorite: true });
  assert.deepEqual(sp.label({ kind: 'game', tile }, now).meta, ['Played yesterday', '34 hours', 'Steam', 'Favourite']);
  assert.deepEqual(sp.label({ kind: 'game', tile, running: true }, now).meta, ['Running now', '34 hours', 'Steam', 'Favourite']);
  assert.deepEqual(sp.label({ kind: 'game', tile: g('x', 'X') }, now).meta, []);
  assert.equal(sp.hoursText(5400), '1.5 hours');
  assert.equal(sp.hoursText(1200), '');
  const set = sp.label({ kind: 'set', tile: { name: 'Light on resources', toggle: true } });
  assert.equal(set.switch, true);
  assert.deepEqual(set.meta, ['On']);
  assert.deepEqual(sp.label({ kind: 'set', tile: { name: 'Theme', subtitle: 'Light' } }).meta, ['Light']);
  assert.deepEqual(sp.hints({ kind: 'set', tile: { toggle: false } }), [['a', 'Turn on']]);
  assert.deepEqual(sp.hints({ kind: 'game', running: true })[0], ['a', 'Resume']);
});

test('spines: start keeps the same item after a refresh', () => {
  const m = sp.build(STATE);
  const key = m.items[m.items.findIndex((it) => it.id === 'halo')].key;
  const m2 = sp.build({ ...STATE, playing: 'hades' });
  assert.equal(m2.items[sp.start(m2, key)].id, 'halo');
  assert.equal(sp.isDark('#101010'), true);
  assert.equal(sp.isDark('#f0f0f0'), false);
  assert.equal(sp.isDark('nope'), false);
});
