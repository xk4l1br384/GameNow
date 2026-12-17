const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const start = app.indexOf('  function activateLibraryTool(i)');
const end = app.indexOf('  function renderRow()', start);

test('Games filter requests owned catalog only when selected and restores focus safely', async () => {
  assert.ok(start >= 0 && end > start);
  let calls = 0;
  const ctx = { libraryFavourites: false, libraryOwned: false, ownedGames: [], ownedRequest: 0,
    librarySort: 0, LIBRARY_SORTS: [['manual', 'My order']], libraryGames: [],
    currentItems: () => [], syncLibrary() { ctx.libraryGames = ctx.ownedGames; },
    data: { steamCatalog: { connected: false } }, st: { index: 0 }, render() {}, toast() {},
    bridge: () => ({ steam_catalog_games: async () => { calls++; return {items: [{id: 'owned-steam:12'}]}; } }) };
  vm.createContext(ctx);
  vm.runInContext(app.slice(start, end) + '\nthis.select = activateLibraryTool;', ctx);
  ctx.select(2);
  assert.equal(ctx.libraryFavourites, true);
  assert.equal(calls, 0);
  ctx.select(2);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(calls, 1);
  assert.equal(ctx.libraryOwned, true);
  assert.equal(ctx.libraryGames[0].id, 'owned-steam:12');
  assert.equal(ctx.st.index, 0);
  ctx.select(2);
  assert.equal(ctx.libraryOwned, false);
});

test('refresh and disconnect use the bridge and clear old catalog on success', async () => {
  const begin = app.indexOf('  function steamCatalogError(code)');
  const finish = app.indexOf('  function openKey()', begin);
  let called = [], messages = [];
  const ctx = { ownedGames: [{id: 'old'}], ownedRequest: 0, libraryOwned: true,
    toast: x => messages.push(x), load: () => Promise.resolve(),
    bridge: () => ({ steam_catalog_refresh: async () => { called.push('refresh'); return {ok: true}; },
      steam_catalog_disconnect: async () => { called.push('disconnect'); return {ok: true}; } }) };
  vm.createContext(ctx);
  vm.runInContext(app.slice(begin, finish) + '\nthis.act = steamCatalogAction;', ctx);
  await ctx.act('steam_catalog_refresh');
  assert.equal(ctx.libraryOwned, false);
  assert.equal(ctx.ownedGames.length, 0);
  await ctx.act('steam_catalog_disconnect');
  assert.deepEqual(called, ['refresh', 'disconnect']);
  assert.equal(messages.length, 2);
});

test('connect submits masked form values and clears the key after success', async () => {
  const begin = app.indexOf("    if (modal.step === 'steamcatalog') {");
  const end = app.indexOf("    if (modal.step === 'key') {", begin);
  const modal = {step: 'steamcatalog', fields: {account: 'account', key: 'key'}};
  let sent;
  const ctx = {modal, ownedGames: [1], libraryOwned: true, ownedRequest: 0,
    bridge: () => ({steam_catalog_connect: async (account, key) => { sent = [account, key]; return {ok: true}; }}),
    toast() {}, closeModal() {}, load: async () => {}, renderModal() {}, steamCatalogError: x => x};
  vm.createContext(ctx);
  vm.runInContext('async function submit() { const f = modal.fields;\n' + app.slice(begin, end) + '\n}\nthis.submit = submit;', ctx);
  await ctx.submit();
  assert.deepEqual(sent, ['account', 'key']);
  assert.equal(modal.fields.key, '');
  assert.equal(ctx.libraryOwned, false);
  assert.equal(ctx.ownedGames.length, 0);
});

test('owned Steam artwork uses a validated AppID and falls back through CDN images', () => {
  const begin = app.indexOf('  function artHtml(');
  const end = app.indexOf('  function cardHtml(', begin);
  const ctx = {esc: x => String(x), initials: () => 'O'};
  vm.createContext(ctx);
  vm.runInContext(app.slice(begin, end) + '\nthis.artHtml = artHtml;', ctx);
  const html = ctx.artHtml({id: 'owned-steam:123', name: 'Owned'});
  assert.match(html, /shared\.fastly\.steamstatic\.com\/store_item_assets\/steam\/apps\/123\/library_600x900_2x\.jpg/);
  assert.doesNotMatch(ctx.artHtml({id: 'owned-steam:123/evil', name: 'Owned'}), /steamstatic/);
  assert.match(app, /cdn\.akamai\.steamstatic\.com\/steam\/apps\/\$\{id\}\/header\.jpg/);
});
