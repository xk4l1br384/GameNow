// Spines registers itself as a Home layout (D-85, layouts.js) and stands in for Home only.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function load() {
  const ctx = { window: {} };
  for (const file of ['layouts.js', 'spines.js', 'spinesview.js']) {
    vm.runInNewContext(fs.readFileSync(require.resolve(`../../gamenow/web/${file}`), 'utf8'), ctx);
  }
  return ctx.window;
}

test('Spines is a registered layout that takes Home only', () => {
  const w = load();
  const L = w.GN_LAYOUTS;
  assert.deepEqual(Array.from(L.ids()), ['classic', 'spines']);
  const def = L.get('spines');
  assert.equal(L.active('spines', 'home', false), def);
  for (const section of ['games', 'apps', 'utilities', 'settings']) assert.equal(L.active('spines', section, false), null);
  assert.equal(L.active('spines', 'home', true), null);   // a game covers the page
});

test('Spines leaves the stick and Start to Classic, and ignores input before it is drawn', () => {
  const w = load();
  const def = w.GN_LAYOUTS.get('spines');
  assert.equal(w.GN_LAYOUTS.wantsInput(def, false), false);   // Start still opens the Control Centre
  assert.equal(def.onInput('a'), false);
  assert.doesNotThrow(() => def.hide());
});

test('without the layout registry Spines stays out of the way', () => {
  const ctx = { window: {} };
  for (const file of ['spines.js', 'spinesview.js']) {
    vm.runInNewContext(fs.readFileSync(require.resolve(`../../gamenow/web/${file}`), 'utf8'), ctx);
  }
  assert.equal(ctx.window.GN_LAYOUTS, undefined);
});
