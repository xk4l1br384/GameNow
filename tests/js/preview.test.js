const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require.resolve('../../gamenow/web/mock.js'), 'utf8');

function preview(search, existing) {
  const window = existing ? { pywebview: existing } : {};
  vm.runInNewContext(source, { window, URLSearchParams, location: { search }, setTimeout() {} });
  return window.pywebview;
}

test('preview: does not replace an existing bridge', () => {
  const existing = { api: {} };
  assert.equal(preview('', existing), existing);
});

test('preview: requested game counts, including empty and capped libraries', async () => {
  for (const [count, expected] of [[0, 0], [1, 1], [150, 150], [1000, 1000], [9999, 1000]]) {
    const state = await preview('?games=' + count).api.state();
    assert.equal(state.items.games.length, expected);
    assert.equal(new Set(state.items.games.map(it => it.id)).size, expected);
    assert.ok(state.items.apps.length > 0);
  }
});

test('preview: synthetic art and missing art cases', async () => {
  const state = await preview('?games=1').api.state();
  assert.ok(state.items.games[0].hero.startsWith('data:image/svg+xml,'));
  assert.equal(state.items.games[0].fullArt, true);
  const missing = await preview('?games=1&art=missing').api.state();
  assert.equal(missing.items.games[0].hero, null);
  assert.equal(missing.items.games[0].icon, null);
});

test('preview: appearance settings update simulated state', async () => {
  const api = preview('?theme=light&text=larger&contrast=high&motion=reduce&swap=on&size=small&art=off').api;
  let state = await api.state();
  assert.equal(state.theme, 'light');
  assert.equal(state.textSize, 'larger');
  assert.equal(state.highContrast, true);
  assert.equal(state.reduceMotion, true);
  assert.equal(state.swapAB, true);
  assert.equal(state.tileSize, 'small');
  assert.equal(state.dynamicBg, false);
  assert.equal((await api.activate('action:theme')).open, 'theme');
  assert.equal((await api.state()).theme, 'light');
  assert.equal((await api.activate('action:theme-apply:obsidian')).ok, true);
  for (const id of ['textsize','contrast','motion','swapab','size','dynamicbg']) await api.activate('action:' + id);
  state = await api.state();
  assert.equal(state.theme, 'obsidian');
  assert.equal(state.textSize, 'normal');
  assert.equal(state.highContrast, false);
  assert.equal(state.reduceMotion, false);
  assert.equal(state.swapAB, false);
  assert.equal(state.tileSize, 'large');
  assert.equal(state.dynamicBg, true);
});

test('preview: stock streaming logos match packaged artwork on Home and Apps', async () => {
  const state = await preview('?games=0').api.state();
  for (const [name, file] of [['Plex','stock-plex'], ['YouTube','stock-youtube'], ['Netflix','stock-netflix'], ['YouTube Music','stock-ytmusic']]) {
    const app = state.items.apps.find(it => it.name === name);
    assert.ok(app);
    assert.equal(app.icon, 'stock/' + file + '.png');
    assert.equal(app.hero, null);
    assert.equal(app.fullArt, true);
    const shelf = state.shelves.find(sh => sh.id === (name === 'YouTube Music' ? 'music' : 'video'));
    assert.ok(shelf.items.some(it => it.name === name && it.icon === app.icon));
  }
});

test('preview: isolated preview mode is enabled', async () => {
  const state = await preview('').api.state();
  assert.equal(state.preview, true);
});

test('preview: personalization cycles independently', async () => {
  const api = preview('').api;
  for (const id of ['accent','glow','bgintensity','artfit']) await api.activate('action:' + id);
  const state = await api.state();
  assert.equal(state.accent,'ocean');
  assert.equal(state.glow,'soft');
  assert.equal(state.bgIntensity,'subtle');
  assert.equal(state.artFit,'fit');
});


test('preview: manual program category moves between Games and Apps', async () => {
  const api = preview('').api;
  await api.add_tile('program', 'C:/Games/Example.exe', 'Example Game', '');
  let state = await api.state();
  const card = state.items.apps.find(it => it.name === 'Example Game');
  assert.ok(card);
  assert.equal(card.category, 'app');
  await api.item_action(card.id, 'favorite');
  await api.item_action(card.id, 'category');
  state = await api.state();
  assert.equal(state.items.games.find(it => it.id === card.id).category, 'game');
  assert.equal(state.items.games.find(it => it.id === card.id).favorite, true);
  assert.ok(!state.items.apps.some(it => it.id === card.id));
  for (let i = 0; i < 3; i++) await api.item_action(card.id, 'category');
  state = await api.state();
  assert.ok(state.items.apps.some(it => it.id === card.id));
  assert.ok(!state.items.games.some(it => it.id === card.id));
});

test('preview: rename keeps identity, category and original name', async () => {
  const api = preview('').api;
  await api.add_tile('program', 'C:/Games/Example.exe', 'Original', '');
  const before = (await api.state()).items.apps.find(it => it.name === 'Original');
  await api.item_action(before.id, 'category');
  assert.equal((await api.rename_item(before.id, ' My Game ')).ok, true);
  let card = (await api.state()).items.games.find(it => it.id === before.id);
  assert.equal(card.name, 'My Game');
  assert.equal(card.originalName, 'Original');
  assert.equal(card.category, 'game');
  assert.equal((await api.rename_item(before.id, ' ')).ok, false);
  assert.equal((await api.rename_item(before.id, 'Original')).ok, true);
  card = (await api.state()).items.games.find(it => it.id === before.id);
  assert.equal(card.name, 'Original');
});

test('preview supplies all ten utility actions for grouped dashboard', async () => {
  const state = await preview('').api.state();
  for (const id of ['add','import','scanfolder','syncgames','restorehidden','art','captures','storage','stats','pick'])
    assert.ok(state.items.utilities.some(it=>it.id==='action:'+id), id);
});

test('preview: explicit non-Steam entry goes to Games and does not duplicate', async () => {
  const api = preview('?games=0').api;
  const path = 'C:/Games/Standalone/Game.exe';
  assert.equal((await api.add_tile('nonsteam', path, 'Standalone Game')).ok, true);
  assert.equal((await api.add_tile('nonsteam', path, 'Duplicate')).ok, false);
  const state = await api.state();
  const game = state.items.games.find(x => x.name === 'Standalone Game');
  assert.ok(game);
  assert.equal(state.items.apps.some(x => x.id === game.id), false);
  // Home leads with Jump Back In, so the game is reached through the All Games card, not a
  // Your Games shelf that would repeat Jump Back In.
  assert.equal(state.shelves.some(x => x.title === 'Your Games'), false);
  assert.equal(state.shelves[0].id, 'jump');
  assert.equal(state.shelves[0].items.at(-1).id, 'nav:games');
});

test('preview: games expose distinct portrait, wide and hero art and support Change artwork slots', async () => {
  const api = preview('').api;
  const before = (await api.state()).items.games.find(x => x.id === 't2');
  assert.ok(before.icon && before.wide && before.hero);
  assert.notEqual(before.wide, before.hero, 'Home wide card artwork is distinct from Hero backdrop');
  assert.notEqual(before.icon, before.wide, 'Games portrait cover is distinct from Home wide card');
  assert.equal(before.canPickArt, true);

  const listed = await api.item_action('t2', 'art:list:wide');
  assert.equal(listed.ok, true);
  assert.equal(listed.slot, 'wide');
  assert.ok(listed.items.length >= 3);
  const picked = await api.item_action('t2', `art:pick:${listed.token}:2`);
  assert.equal(picked.ok, true);
  const after = (await api.state()).items.games.find(x => x.id === 't2');
  assert.notEqual(after.wide, before.wide);
  assert.equal(after.icon, before.icon);
  assert.equal(after.hero, before.hero);
  assert.deepEqual(Array.from(after.customArt), ['wide']);

  const reset = await api.item_action('t2', 'art:reset:wide');
  assert.equal(reset.ok, true);
  const restored = (await api.state()).items.games.find(x => x.id === 't2');
  assert.equal(restored.wide, before.wide);
  assert.deepEqual(Array.from(restored.customArt), []);
});

test('preview: Light on resources turns the look settings off and puts them back', async () => {
  const api = preview('?games=1').api;
  let state = await api.state();
  assert.equal(state.items.settings.find((it) => it.id === 'action:lightres').toggle, false);
  await api.activate('action:glow');                 // balanced -> soft
  await api.activate('action:lightres');
  state = await api.state();
  assert.equal(state.reduceMotion, true);
  assert.equal(state.dynamicBg, false);
  assert.equal(state.glow, 'off');
  assert.equal(state.items.settings.find((it) => it.id === 'action:lightres').toggle, true);
  await api.activate('action:lightres');
  state = await api.state();
  assert.equal(state.reduceMotion, false);
  assert.equal(state.dynamicBg, true);
  assert.equal(state.glow, 'soft');
});

test('preview: clock options cycle like the real setting', async () => {
  const api = preview('?hours=24&date=date&clock=large').api;
  let state = await api.state();
  assert.deepEqual({ ...state.clock }, { format: '24', date: 'date', size: 'large' });
  assert.equal(state.items.settings.find(it => it.id === 'action:clock').subtitle, '24-hour · Day and date · Large');
  assert.equal((await api.activate('action:clock')).open, 'clock');
  await api.activate('action:clock-format');
  await api.activate('action:clock-date:back');
  await api.activate('action:clock-size');
  state = await api.state();
  assert.deepEqual({ ...state.clock }, { format: 'auto', date: 'day', size: 'normal' });
});
