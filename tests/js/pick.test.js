const test = require('node:test');
const assert = require('node:assert/strict');
const pick = require('../../gamenow/web/pick.js');

const NOW = 1_800_000_000;
const DAY = 86400;
const items = {
  games: [
    { id: 'bigpicture', kind: 'tile', name: 'Steam Big Picture', category: 'game' },
    { id: 'new', kind: 'tile', name: 'Never Played', category: 'game' },
    { id: 'old', kind: 'tile', name: 'Old Favourite', category: 'game', lastPlayed: NOW - 90 * DAY, playCount: 3, avgSession: 1800, favorite: true },
    { id: 'today', kind: 'tile', name: 'Played Today', category: 'game', lastPlayed: NOW - 3600, playCount: 9, avgSession: 7200 },
    { id: 'week', kind: 'tile', name: 'Last Week', category: 'game', lastPlayed: NOW - 7 * DAY, playCount: 1, avgSession: 2400, coop: true },
    { id: 'app', kind: 'tile', name: 'Not A Game', category: 'app' },
    { id: 'action:import', kind: 'action', name: 'Import', category: 'game' },
  ],
};

test('candidates leave out Big Picture, apps and action cards', () => {
  assert.deepEqual(pick.candidates(items, 'any', NOW).map((it) => it.id), ['new', 'old', 'today', 'week']);
});

test('Anything keeps unknown games and skips a known missing favourite', () => {
  const unknown = { id: 'manual', kind: 'tile' };
  const missing = { id: 'offline', kind: 'tile', favorite: true, installationMissing: true };
  assert.deepEqual(pick.candidates({ games: [missing, unknown] }, 'any', NOW), [unknown]);
});

test('Couch co-op returns to the picker when its missing game is detected again', () => {
  const game = { id: 'coop', kind: 'tile', coop: true, installationMissing: true };
  const shelf = { games: [game] };
  assert.deepEqual(pick.candidates(shelf, 'coop', NOW), []);
  assert.ok(!pick.filters(shelf, NOW).some((f) => f.id === 'coop'));
  game.installationMissing = false;
  assert.deepEqual(pick.candidates(shelf, 'coop', NOW), [game]);
  assert.ok(pick.filters(shelf, NOW).some((f) => f.id === 'coop'));
});

test('filters', () => {
  assert.deepEqual(pick.candidates(items, 'short', NOW).map((it) => it.id), ['old', 'week']);
  assert.deepEqual(pick.candidates(items, 'stale', NOW).map((it) => it.id), ['new', 'old']);
  assert.deepEqual(pick.candidates(items, 'coop', NOW).map((it) => it.id), ['week']);
  assert.deepEqual(pick.filters({ games: items.games.filter((it) => !it.coop) }, NOW).map((f) => f.id), ['any', 'short', 'stale']);
});

test('weights favour the unplayed and the long untouched', () => {
  const w = (id) => pick.weight(items.games.find((it) => it.id === id), NOW);
  assert.ok(w('old') > w('new'));     // 90 days (capped at 60) and a favourite
  assert.ok(w('new') > w('week'));
  assert.ok(w('week') > w('today'));
  assert.ok(w('today') < 1);
});

test('pick follows the weights and never repeats the last pick', () => {
  const list = pick.candidates(items, 'any', NOW);
  assert.equal(pick.pick(list, NOW, () => 0).id, 'new');
  assert.equal(pick.pick(list, NOW, () => 0.999).id, 'week');
  for (let i = 0; i < 50; i++) assert.notEqual(pick.pick(list, NOW, Math.random, 'old').id, 'old');
  assert.equal(pick.pick([list[0]], NOW, Math.random, list[0].id).id, list[0].id);   // only one: allowed
  assert.equal(pick.pick([], NOW), null);
});

test('reason', () => {
  const find = (id) => items.games.find((it) => it.id === id);
  assert.equal(pick.reason(find('new'), NOW), 'You have never played it');
  assert.equal(pick.reason(find('old'), NOW), 'Last played 3 months ago');
  assert.equal(pick.reason(find('week'), NOW), 'Last played 7 days ago');
  assert.equal(pick.reason(find('today'), NOW), 'Back for more');
});
