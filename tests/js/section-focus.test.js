const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const NAV = require('../../gamenow/web/nav');
const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const start = app.indexOf('  function rememberSection()');
const end = app.indexOf('  function focusItem(', start);
assert.ok(start >= 0 && end > start);

test('app focus memory restores the same game across tab switches and list changes', () => {
  let games = [{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'd' }];
  const ctx = vm.createContext({
    NAV, sectionFocus: new Map(), st: { ...NAV.initial(), index: 3 },
    currentItems: () => ctx.st.section === 'games' ? games : [],
    currentShelves: () => [],
  });
  vm.runInContext(app.slice(start, end), ctx);
  ctx.rememberSection();
  ctx.st = NAV.reduce(ctx.st, 'rb', {}).state;
  games = [games[3], ...games.slice(0, 3)];
  ctx.st = NAV.reduce(ctx.st, 'lb', {}).state;
  ctx.restoreSection();
  assert.equal(ctx.st.section, 'games');
  assert.equal(games[ctx.st.index].id, 'd');
});
