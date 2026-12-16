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
  assert.match(app, /\['Appearance', \['layout', 'lightres'/);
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
