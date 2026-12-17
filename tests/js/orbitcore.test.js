// Obsidian Orbit's rules (D-85, docs/design/orbit.md): rings, arrangements, the lens and the dial.
const test = require('node:test');
const assert = require('node:assert/strict');
const O = require('../../gamenow/web/orbitcore.js');

const game = (id, extra = {}) => ({ id, name: id, hue: 0, playSeconds: 0, days: 3, ...extra });

test('rings: today sits nearest the middle, never-played on the edge', () => {
  assert.equal(O.ringR(0), O.RMIN);
  assert.ok(O.ringR(1) < O.ringR(7) && O.ringR(7) < O.ringR(30));
  assert.equal(O.ringR(O.NEVER_DAYS), O.RMAX);
  assert.equal(O.daysSince(0, Date.now()), null);
  assert.ok(Math.abs(O.daysSince(1000, 1000 * 1000 + 86400 * 1000) - 1) < 1e-9);
});

test('last played reads as plain words', () => {
  assert.equal(O.lastText(null, false), 'Not played yet');
  assert.equal(O.lastText(0.2, false), 'Played today');
  assert.equal(O.lastText(1.5, false), 'Played yesterday');
  assert.equal(O.lastText(3, false), 'Played 3 days ago');
  assert.equal(O.lastText(500, false), 'Played over a year ago');
  assert.equal(O.lastText(3, true), 'Playing now');
});

test('colour: tile colour hue, cover pixels hue, grey covers keep none', () => {
  assert.equal(O.hexHue('#ff0000'), 0);
  assert.equal(Math.round(O.hexHue('#00ff00')), 120);
  assert.equal(O.hexHue('nonsense'), 210);
  const px = (r, g, b, n = 200) => Uint8ClampedArray.from({ length: n * 4 }, (_, i) => [r, g, b, 255][i % 4]);
  assert.ok(Math.abs(O.hueFromPixels(px(20, 40, 230)) - 234) < 6);
  assert.equal(O.hueFromPixels(px(128, 128, 128)), null);
  assert.equal(O.colourName(0), 'red');
  assert.equal(O.colourName(225), 'blue');
});

test('A to Z skips "The" and puts digits before A', () => {
  assert.equal(O.letterIndex('The Witcher 3'), 22);
  assert.equal(O.letterIndex('2064: Read Only Memories'), 0);
  const a = O.angles([game('Hades'), game('Celeste'), game('The Last Campfire')], 'az');
  assert.ok(a.Celeste < a.Hades && a.Hades < a['The Last Campfire']);
});

test('most played goes clockwise from the top, most hours first', () => {
  const a = O.angles([game('a', { playSeconds: 10 }), game('b', { playSeconds: 900 }), game('c', { playSeconds: 50 })], 'played');
  assert.ok(a.b < a.c && a.c < a.a);
});

test('layout keeps covers apart and puts the running game in the middle', () => {
  const games = Array.from({ length: 40 }, (_, i) => game(`g${i}`, { hue: (i * 37) % 360, days: i % 5 }));
  const P = O.layout(games, 'colour', 'g7');
  assert.deepEqual(P[7], { x: 0, y: 0 });
  const { min } = O.spacing(games.length);
  for (let i = 0; i < P.length; i++) {
    for (let j = i + 1; j < P.length; j++) assert.ok(O.dist(P[i], P[j]) > min * 0.8, `${i} and ${j} overlap`);
  }
  assert.ok(P.every((p) => Math.hypot(p.x, p.y) <= 451));
});

test('bigger libraries pack closer with smaller covers', () => {
  const small = O.spacing(20), big = O.spacing(300);
  assert.ok(big.min < small.min && big.base < small.base);
  assert.ok(big.base >= 0.15);
});

test('the lens swells the game under it and keeps covers on screen', () => {
  const q = O.placeOne({ x: 100, y: 0 }, { x: 100, y: 0 }, 0.3);
  assert.ok(Math.abs(q.s - 1) < 1e-9);
  const far = O.placeOne({ x: -300, y: 0 }, { x: 300, y: 0 }, 0.3);
  assert.ok(Math.abs(far.s - 0.3) < 1e-9);
  const edge = O.placeOne({ x: 450, y: 0 }, { x: 450, y: 0 }, 0.3);
  assert.ok(edge.x + O.ITW / 2 <= 540 + 1e-9);
});

test('the lens keeps its game until another is clearly nearer', () => {
  const pts = [{ x: 0, y: 0 }, { x: 40, y: 0 }];
  assert.equal(O.pickNearest(pts, { x: 25, y: 0 }, 0), 0);
  assert.equal(O.pickNearest(pts, { x: 38, y: 0 }, 0), 1);
  assert.equal(O.pickNearest([], { x: 0, y: 0 }, 0), -1);
});

test('the D-pad steps to the nearest game in that direction', () => {
  const pts = [{ x: 0, y: 0 }, { x: 150, y: 10 }, { x: 300, y: 0 }, { x: 0, y: -150 }, { x: -150, y: 0 }];
  assert.equal(O.step(pts, 0, 'right'), 1);
  assert.equal(O.step(pts, 0, 'up'), 3);
  assert.equal(O.step(pts, 0, 'left'), 4);
  assert.equal(O.step(pts, 0, 'down'), 0);
  assert.equal(O.centreMost(pts), 0);
});

test('filters: Most played first and the default, then A to Z, Favourites, Colour (D-88)', () => {
  assert.deepEqual(O.ARRANGEMENTS, ['played', 'az', 'favourites', 'colour']);
  assert.equal(O.DEFAULT_ARRANGEMENT, 'played');
  for (const a of O.ARRANGEMENTS) {
    assert.equal(typeof O.ARR_LABEL[a], 'string');
    assert.equal(typeof O.ARR_SAY[a], 'string');
  }
});

test('Favourites is offered only while at least one game is a favourite', () => {
  const none = [game('a'), game('b')];
  const some = [game('a'), game('b', { favorite: true })];
  assert.deepEqual(O.arrangements(none), ['played', 'az', 'colour']);
  assert.deepEqual(O.arrangements(some), ['played', 'az', 'favourites', 'colour']);
  assert.deepEqual(O.arrangements([]), ['played', 'az', 'colour']);
  assert.deepEqual(O.visibleGames(some, 'favourites').map((g) => g.id), ['b']);
  assert.deepEqual(O.visibleGames(some, 'az').map((g) => g.id), ['a', 'b']);
});

test('a saved filter that cannot apply falls back to Most played', () => {
  const none = [game('a')];
  const some = [game('a', { favorite: true })];
  assert.equal(O.resolveArrangement('favourites', none), 'played');   // the last favourite went
  assert.equal(O.resolveArrangement('favourites', some), 'favourites');
  assert.equal(O.resolveArrangement('colour', none), 'colour');
  assert.equal(O.resolveArrangement('bogus', none), 'played');
  assert.equal(O.resolveArrangement(null, some), 'played');
});

test('LT and RT go round the filters on offer, skipping Favourites when there are none', () => {
  const none = [game('a')];
  const some = [game('a', { favorite: true })];
  assert.equal(O.nextArrangement('played', 1, none), 'az');
  assert.equal(O.nextArrangement('az', 1, none), 'colour');
  assert.equal(O.nextArrangement('colour', 1, none), 'played');
  assert.equal(O.nextArrangement('played', -1, none), 'colour');
  assert.equal(O.nextArrangement('az', 1, some), 'favourites');
  assert.equal(O.nextArrangement('favourites', 1, some), 'colour');
  assert.equal(O.nextArrangement('colour', -1, some), 'favourites');
  assert.equal(O.nextArrangement('favourites', 1, none), 'played');   // not on offer: from the start
  assert.equal(O.nextArrangement('played', 1), 'az');                 // no games given: all four
});

test('Favourites goes round the circle by hours played, like Most played', () => {
  const games = [game('a', { playSeconds: 10 }), game('b', { playSeconds: 500 })];
  assert.deepEqual(O.angles(games, 'favourites'), O.angles(games, 'played'));
});

test('input routing: Start tap, Start hold, bumpers and triggers (D-88)', () => {
  assert.equal(O.route('start', false), 'cc');          // tap: the Control Centre
  assert.equal(O.route('start-hold', false), 'dial');   // 2 s hold (or M): the dial
  assert.equal(O.route('start', true), 'close');        // dial open: tap closes it, no Control Centre
  assert.equal(O.route('start-hold', true), 'close');   // M toggles the dial
  assert.equal(O.route('lb', false), 'tabs');           // tabs, as in Classic
  assert.equal(O.route('rb', false), 'tabs');
  assert.equal(O.route('lb', true), 'dial-input');      // never switch tabs behind the dial
  assert.equal(O.route('rb', true), 'dial-input');
  assert.equal(O.route('lt', false), 'arr-prev');
  assert.equal(O.route('rt', false), 'arr-next');
  assert.equal(O.route('lt', true), 'dial-input');
  assert.equal(O.route('b', true), 'dial-input');       // B: back or close, in the dial
  for (const n of ['a', 'b', 'x', 'y', 'view', 'up', 'down', 'left', 'right']) assert.equal(O.route(n, false), 'field');
});

test('the bottom-left tip goes after seven seconds', () => {
  assert.equal(O.LEGEND_MS, 7000);
});

test('the dial: fixed directions, Back to game only while one runs', () => {
  const idle = O.dialSlots('main', {});
  assert.equal(idle.length, 8);
  assert.ok(idle[0].dis);
  assert.equal(O.dialStart('main', {}), 2);
  const run = O.dialSlots('main', { running: { name: 'Hades' } });
  assert.ok(!run[0].dis);
  assert.equal(run[0].n, 'Hades');
  assert.equal(O.dialStart('main', { running: { name: 'Hades' } }), 0);
  assert.deepEqual(idle.map((s) => s.t), O.dialSlots('main', {}).map((s) => s.t));
  const net = O.dialSlots('net', {});
  assert.equal(net[0].id, 'action:wifi');
  assert.equal(net[4].id, 'action:bluetooth');
  assert.equal(O.dialMove(net, 0, 'right'), 4);
  assert.equal(O.dialMove(net, 4, 'up'), 0);
  // Every dial item is something the launcher already does: sections, search, Wi-Fi and
  // Bluetooth screens, or the Control Centre.
  for (const s of idle.concat(net).filter(Boolean)) assert.ok(['resume', 'search', 'section', 'open', 'cc', 'action'].includes(s.k));
});

test('the stick points at a wedge; the middle points at none', () => {
  assert.equal(O.dialIndex(0, -1), 0);
  assert.equal(O.dialIndex(1, 0), 2);
  assert.equal(O.dialIndex(0, 1), 4);
  assert.equal(O.dialIndex(-0.8, -0.8), 7);
  assert.equal(O.dialIndex(0.1, 0.1), -1);
  assert.match(O.wedgePath(3), /^M.*Z$/);
});

test('a full library of never-played games still spreads out', () => {
  const games = Array.from({ length: O.MAX_GAMES }, (_, i) => game(`n${i}`, { hue: (i * 29) % 360, days: null }));
  const P = O.layout(games, 'colour', null);
  const { min } = O.spacing(games.length);
  let worst = Infinity;
  for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) worst = Math.min(worst, O.dist(P[i], P[j]));
  assert.ok(worst > min * 0.7, `closest pair ${worst.toFixed(1)} of ${min.toFixed(1)}`);
});
