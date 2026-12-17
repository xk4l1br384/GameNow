const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const begin = app.indexOf('  function startSteamPhone()');
const end = app.indexOf('  function steamCatalogError(', begin);

function context(api) {
  const timers = [];
  const ctx = {modal: {}, ownedGames: [1], libraryOwned: true, ownedRequest: 0,
    bridge: () => api, renderModal() {}, toast() {}, load: async () => {},
    closeModal() { ctx.modal = null; }, setTimeout(fn) { timers.push(fn); return timers.length; }};
  vm.createContext(ctx);
  vm.runInContext(app.slice(begin, end) + '\nthis.start = startSteamPhone;', ctx);
  return {ctx, timers};
}

test('phone setup polls and updates library on completion', async () => {
  const {ctx, timers} = context({steam_setup_start: async () => ({ok: true, url: 'url', svg: '<svg/>'}),
    steam_setup_status: async () => ({state: 'complete'})});
  await ctx.start();
  assert.equal(ctx.modal.url, 'url');
  await timers.shift()();
  assert.equal(ctx.modal, null);
  assert.equal(ctx.libraryOwned, false);
  assert.equal(ctx.ownedGames.length, 0);
});

test('closing while start is pending cancels only that setup', async () => {
  let resolve, cancelled;
  const {ctx} = context({steam_setup_start: () => new Promise(r => { resolve = r; }),
    steam_setup_cancel: url => { cancelled = url; }});
  const pending = ctx.start();
  ctx.modal = null;
  resolve({ok: true, url: 'old'});
  await pending;
  assert.equal(cancelled, 'old');
});

test('expired setup is shown without polling again', async () => {
  const {ctx, timers} = context({steam_setup_start: async () => ({ok: true, url: 'url', svg: '<svg/>'}),
    steam_setup_status: async () => ({state: 'expired'})});
  await ctx.start();
  await timers.shift()();
  assert.match(ctx.modal.error, /expired/);
  assert.equal(timers.length, 0);
});
