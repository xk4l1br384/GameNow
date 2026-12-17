// Home layouts (D-85): the registry app.js uses to pick and feed a page layout.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function fresh() {
  const ctx = { window: {} };
  vm.runInNewContext(fs.readFileSync(require.resolve('../../gamenow/web/layouts.js'), 'utf8'), ctx);
  return ctx.window.GN_LAYOUTS;
}
const noop = () => {};
const homeOnly = (extra = {}) => ({ id: 'orbit', takes: (s) => s === 'home', mount: noop, show: noop, hide: noop, onInput: () => true, ...extra });

test('a layout needs an id and every hook; classic is reserved', () => {
  const L = fresh();
  assert.throws(() => L.register({ id: 'classic', takes: noop, mount: noop, show: noop, hide: noop, onInput: noop }));
  assert.throws(() => L.register({ id: 'x', takes: noop }));
  L.register(homeOnly());
  assert.deepEqual(Array.from(L.ids()), ['classic', 'orbit']);
});

test('a layout shows only on the sections it takes, and never behind a game', () => {
  const L = fresh();
  const orbit = L.register(homeOnly());
  assert.equal(L.active('orbit', 'home', false), orbit);
  assert.equal(L.active('orbit', 'games', false), null);
  assert.equal(L.active('orbit', 'home', true), null);
  assert.equal(L.active('classic', 'home', false), null);
  assert.equal(L.active('spines', 'home', false), null);   // not loaded: Classic stays
});

test('the stick and Start go to the page only while nothing covers the layout', () => {
  const L = fresh();
  const plain = L.register(homeOnly());
  assert.equal(L.wantsInput(plain, false), false);
  const orbit = L.register(homeOnly({ analog: true, wantsStart: true }));
  assert.equal(L.wantsInput(orbit, false), true);
  assert.equal(L.wantsInput(orbit, true), false);
  assert.equal(L.wantsInput(null, false), false);
});

test('Layout sits first in Settings > Appearance', () => {
  const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
  assert.match(app, /\['Appearance', \['layout', 'theme'/);
});

test('mounted layouts are hidden whenever another layout is active', () => {
  const css = fs.readFileSync(require.resolve('../../gamenow/web/style.css'), 'utf8');
  assert.match(css, /body:not\(\[data-layout="orbit"\]\)\s+#orbit\s*,\s*body:not\(\[data-layout="spines"\]\)\s+#spines\s*\{\s*display:\s*none\s*;/);
});

test('Orbit registers as a Home-only layout that wants the stick and Start', () => {
  const ctx = { window: {} };
  for (const f of ['layouts.js', 'orbitcore.js', 'orbit.js']) {
    vm.runInNewContext(fs.readFileSync(require.resolve(`../../gamenow/web/${f}`), 'utf8'), ctx);
  }
  const L = ctx.window.GN_LAYOUTS;
  const orbit = L.get('orbit');
  assert.ok(orbit, 'orbit is registered');
  assert.equal(orbit.takes('home'), true);
  assert.equal(orbit.takes('games'), false);
  assert.equal(orbit.analog, true);
  assert.equal(orbit.wantsStart, true);
  assert.equal(L.active('orbit', 'home', false), orbit);
  assert.equal(L.active('orbit', 'settings', false), null);
});

// --- Orbit's input on a stand-in page (D-88) ----------------------------------------------
// Just enough of a DOM for orbit.js to mount, show and take input in node: every element is a
// stub that keeps its classes, and timers are recorded so the 7 s tip can be fired by hand.
function stubEl() {
  const cls = new Set();
  const kids = new Map();
  const e = {
    _html: '', _kids: null, style: {}, dataset: {}, attrs: {}, textContent: '', offsetWidth: 0,
    clientWidth: 1920, clientHeight: 1080,
    classList: {
      add: (...c) => c.forEach((x) => cls.add(x)),
      remove: (...c) => c.forEach((x) => cls.delete(x)),
      toggle: (c, on) => { const v = on === undefined ? !cls.has(c) : Boolean(on); if (v) cls.add(c); else cls.delete(c); return v; },
      contains: (c) => cls.has(c),
    },
    get innerHTML() { return this._html; },
    set innerHTML(v) { this._html = String(v); this._kids = null; },
    get children() {
      if (!this._kids) this._kids = Array.from({ length: (this._html.match(/class="o-gi/g) || []).length }, stubEl);
      return this._kids;
    },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener() {},
    insertAdjacentHTML() {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 1920, height: 1080 }),
    querySelector(sel) { if (!kids.has(sel)) kids.set(sel, stubEl()); return kids.get(sel); },
    querySelectorAll: () => [],
  };
  return e;
}

function orbitPage(games, stored) {
  const timers = [];
  const store = new Map(stored ? [['gn.orbit.arr', stored]] : []);
  const root = stubEl();
  const host = stubEl();
  host.querySelector = (sel) => (sel === '#orbit' ? root : stubEl());
  const win = { addEventListener() {} };
  const ctx = {
    window: win, Math, JSON, Date, Map, Set, Array, Number, String, Boolean, Object, Promise,
    localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)) },
    matchMedia: () => ({ matches: false }),
    performance: { now: () => 0 },
    requestAnimationFrame: () => 1, cancelAnimationFrame() {},
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    clearTimeout: (id) => { if (timers[id - 1]) timers[id - 1].fn = null; },
    setInterval: () => 0,
    document: { addEventListener() {}, hidden: false },
    Image: function Image() {},
  };
  ctx.window = Object.assign(win, ctx);
  for (const f of ['layouts.js', 'orbitcore.js', 'orbit.js']) {
    vm.runInNewContext(fs.readFileSync(require.resolve(`../../gamenow/web/${f}`), 'utf8'), ctx);
  }
  const calls = { cc: 0, toasts: [] };
  const api = {
    label: (b) => String(b).toUpperCase(), esc: (s) => String(s), playTime: (s) => `${s}s`,
    sound() {}, toast: (t) => calls.toasts.push(t), controlCentre: () => { calls.cc += 1; },
    activate() {}, section() {}, favourite() {}, options() {}, search() {}, coverSample: async () => null,
  };
  const orbit = ctx.window.GN_LAYOUTS.get('orbit');
  orbit.mount(host, api);
  const data = (list) => ({
    reduceMotion: true, dynamicBg: true,
    items: { games: list.map((g, i) => ({ kind: 'tile', id: g.id, name: g.id, playSeconds: g.played || 0, lastPlayed: 0, favorite: Boolean(g.fav), color: '#336699', ...g, i })) },
  });
  orbit.show(data(games));
  return {
    orbit, root, calls, store, timers,
    show: (list) => orbit.show(data(list)),
    pills: () => (root.querySelector('.o-arr').innerHTML.match(/o-pill[^>]*>[^<]+/g) || []).map((s) => s.replace(/.*>/, '')),
    current: () => (root.querySelector('.o-arr').innerHTML.match(/o-pill cur">([^<]+)/) || [])[1],
    field: () => root.querySelector('.o-items').innerHTML,
    fire: (ms) => timers.filter((x) => x.ms === ms && x.fn).forEach((x) => { const fn = x.fn; x.fn = null; fn(); }),
  };
}

test('Orbit: Most played is the default and LT / RT badges frame the filters', () => {
  const p = orbitPage([{ id: 'a' }, { id: 'b' }]);
  assert.equal(p.current(), 'Most played');
  assert.deepEqual(p.pills(), ['Most played', 'A to Z', 'Colour']);   // no favourites: no pill
  const bar = p.root.querySelector('.o-arr').innerHTML;
  assert.match(bar, /^<span class="o-gl">LT<\/span>/);
  assert.match(bar, /<span class="o-gl">RT<\/span>$/);
  assert.doesNotMatch(bar, />LB<|>RB</);
});

test('Orbit: RT and LT step the filters and remember the choice', () => {
  const p = orbitPage([{ id: 'a', fav: true }, { id: 'b' }]);
  assert.deepEqual(p.pills(), ['Most played', 'A to Z', 'Favourites', 'Colour']);
  assert.equal(p.orbit.onInput('rt'), true);
  assert.equal(p.current(), 'A to Z');
  assert.equal(p.store.get('gn.orbit.arr'), 'az');
  p.orbit.onInput('rt');
  assert.equal(p.current(), 'Favourites');
  assert.match(p.field(), /data-i="0"/);
  assert.doesNotMatch(p.field(), /data-i="1"/);   // only the one favourite on the field
  p.orbit.onInput('lt');
  assert.equal(p.current(), 'A to Z');
  assert.match(p.field(), /data-i="1"/);
});

test('Orbit: unfavouriting the last favourite on Favourites falls back to Most played', () => {
  const p = orbitPage([{ id: 'a', fav: true }, { id: 'b' }], 'favourites');
  assert.equal(p.current(), 'Favourites');
  p.show([{ id: 'a' }, { id: 'b' }]);
  assert.equal(p.current(), 'Most played');
  assert.equal(p.store.get('gn.orbit.arr'), 'played');
  assert.match(p.field(), /data-i="1"/);   // never stuck empty
});

test('Orbit: a stored Favourites with no favourites, or an unknown value, opens on Most played', () => {
  assert.equal(orbitPage([{ id: 'a' }], 'favourites').current(), 'Most played');
  assert.equal(orbitPage([{ id: 'a' }], 'bogus').current(), 'Most played');
  assert.equal(orbitPage([{ id: 'a' }], 'colour').current(), 'Colour');
});

test('Orbit: LB and RB go to the launcher tabs, but not while the dial is open', () => {
  const p = orbitPage([{ id: 'a' }]);
  assert.equal(p.orbit.onInput('lb'), false);   // app.js switches tabs, as in Classic
  assert.equal(p.orbit.onInput('rb'), false);
  p.orbit.onInput('start-hold');
  assert.equal(p.root.classList.contains('dialon'), true);
  assert.equal(p.orbit.onInput('lb'), true);    // swallowed behind the dial
  assert.equal(p.orbit.onInput('rb'), true);
  assert.equal(p.root.classList.contains('dialon'), true);
});

test('Orbit: Start tap opens the Control Centre, a 2 s hold opens the dial, a tap closes it', () => {
  const p = orbitPage([{ id: 'a' }]);
  assert.equal(p.orbit.onInput('start'), true);
  assert.equal(p.calls.cc, 1);
  assert.equal(p.root.classList.contains('dialon'), false);
  p.orbit.onInput('start-hold');
  assert.equal(p.root.classList.contains('dialon'), true);
  assert.equal(p.calls.cc, 1);                  // the hold never also opens the Control Centre
  p.orbit.onInput('start');
  assert.equal(p.root.classList.contains('dialon'), false);
  assert.equal(p.calls.cc, 1);                  // closing the dial is all a tap does then
  p.orbit.onInput('start-hold');
  p.orbit.onInput('b');
  assert.equal(p.root.classList.contains('dialon'), false);
  p.orbit.onInput('start-hold');                // M on a keyboard toggles
  p.orbit.onInput('start-hold');
  assert.equal(p.root.classList.contains('dialon'), false);
});

test('Orbit: the bottom-left tip goes after 7 s, and at once when Details opens', () => {
  const p = orbitPage([{ id: 'a' }]);
  assert.equal(p.root.classList.contains('legend-gone'), false);
  assert.ok(p.timers.some((x) => x.ms === 7000 && x.fn));
  p.fire(7000);
  assert.equal(p.root.classList.contains('legend-gone'), true);

  const q = orbitPage([{ id: 'a' }]);
  q.orbit.onInput('x');
  assert.equal(q.root.classList.contains('deton'), true);
  assert.equal(q.root.classList.contains('legend-gone'), true);
  assert.equal(q.timers.filter((x) => x.ms === 7000 && x.fn).length, 0);   // no timer left to re-show it
  q.orbit.onInput('x');
  assert.equal(q.root.classList.contains('deton'), false);
});

test('app.js: M toggles a layout dial and a stray Start hold does nothing elsewhere', () => {
  const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
  assert.match(app, /ev\.key === 'm' \|\| ev\.key === 'M'\)\) \{\s*ev\.preventDefault\(\);\s*return handle\('start-hold'\);/);
  assert.match(app, /layoutShown\.onInput\(name\)\) return syncLayoutInput\(\);\s*if \(name === 'start-hold'\) return;/);
  assert.match(app, /if \(modal\) \{\s*if \(name === 'start-hold'\) return;/);
});

test('Orbit keeps its brand element for the brand module', () => {
  const src = fs.readFileSync(require.resolve('../../gamenow/web/orbit.js'), 'utf8');
  assert.match(src, /<div class="o-brand">/);
});
