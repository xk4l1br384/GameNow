const test = require('node:test');
const assert = require('node:assert/strict');
const search = require('../../gamenow/web/search.js');

const items = {
  recent: [{ id: 'recent:g2', name: 'Iron Hollow' }, { id: 'recent:a1', name: 'Plex' }],
  games: [
    { id: 'g1', name: 'Neon Drift', category: 'game', provider: 'steam', subtitle: 'Steam game', playCount: 2 },
    { id: 'g2', name: 'Iron Hollow', category: 'game', provider: 'steam', subtitle: 'Steam game', playCount: 9 },
    { id: 'g3', name: 'Pokémon Café', category: 'game', provider: 'custom', subtitle: 'Program' },
    { id: 'bigpicture', name: 'Steam Big Picture', category: 'game', provider: 'steam', subtitle: 'Steam Big Picture' },
  ],
  apps: [
    { id: 'a1', name: 'Plex', category: 'video', provider: 'stock', subtitle: 'App', favorite: true },
    { id: 'a2', name: 'YouTube Music', category: 'music', provider: 'stock', subtitle: 'App' },
  ],
  utilities: [{ id: 'action:import', kind: 'action', name: 'Import Steam games', kicker: 'Utility' }],
  settings: [{ id: 'action:startup', kind: 'action', name: 'Start with Windows', kicker: 'Setting' },
    { id: 'action:sounds', kind: 'action', name: 'Sounds', kicker: 'Setting' }],
};
const all = search.collect(items);
const names = (q) => search.search(all, q).map((it) => it.name);

test('collect tags sections and skips recent shortcuts', () => {
  assert.equal(all.length, 9);
  assert.equal(all.find((it) => it.id === 'a1').section, 'apps');
  assert.ok(!all.some((it) => it.id.startsWith('recent:')));
});

test('name start beats word start beats contains', () => {
  assert.deepEqual(names('iron'), ['Iron Hollow']);
  assert.equal(names('hol')[0], 'Iron Hollow');
  assert.deepEqual(names('drift'), ['Neon Drift']);
});

test('initials and letters in order', () => {
  assert.equal(names('nd')[0], 'Neon Drift');
  assert.equal(names('ytm')[0], 'YouTube Music');
  assert.equal(names('nndrft')[0], 'Neon Drift');
});

test('accents and case do not matter', () => {
  assert.deepEqual(names('POKEMON cafe'), ['Pokémon Café']);
});

test('shelf and source words', () => {
  assert.deepEqual(names('music'), ['YouTube Music']);
  assert.ok(names('movies').includes('Plex'));
  assert.ok(names('settings').includes('Sounds'));
  assert.ok(names('steam').includes('Iron Hollow'));
});

test('every word must match', () => {
  assert.deepEqual(names('neon hollow'), []);
  assert.deepEqual(names('steam big'), ['Steam Big Picture']);
});

test('games before settings on an equal match, then most played', () => {
  assert.deepEqual(names('st').slice(0, 2), ['Steam Big Picture', 'Start with Windows']);
  const tie = search.search([{ name: 'Alpha', section: 'games' }, { name: 'Alpine', section: 'games', playCount: 3 }], 'al');
  assert.deepEqual(tie.map((it) => it.name), ['Alpine', 'Alpha']);
});

test('empty query gives suggestions: recent, then favourites', () => {
  assert.deepEqual(names(''), []);
  assert.deepEqual(search.suggestions(items).map((it) => it.id), ['g2', 'a1']);
});
