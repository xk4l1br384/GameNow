const test = require('node:test');
const assert = require('node:assert/strict');
const nav = require('../../gamenow/web/nav.js');
const { initial, reduce } = nav;

const ctx = {
  items: {
    recent: [{ id: 'recent:g1', kind: 'tile', name: 'A', fixed: true }],
    games: [{ id: 'g1', kind: 'tile', name: 'A' }, { id: 'g2', kind: 'tile', name: 'B' }],
    apps: [],
    utilities: [{ id: 'action:add', kind: 'action', name: 'Add' }],
    settings: [],
  },
};

test('section tabs: left/right change section and stay on the tabs', () => {
  let s = { ...initial(), zone: 'rail', index: 1 };
  s = reduce(s, 'right', ctx).state;
  assert.deepEqual([s.section, s.zone, s.index], ['media', 'rail', 0]);
  s = reduce(s, 'left', ctx).state;
  assert.deepEqual([s.section, s.zone], ['games', 'rail']);
  assert.equal(reduce(s, 'up', ctx).state.zone, 'rail');   // nothing above the tabs
});

test('lb/rb wrap the rail in both directions, including from the games toolbar', () => {
  assert.equal(reduce(initial(), 'rb', ctx).state.section, 'media');
  assert.equal(reduce({ ...initial(), section: 'media' }, 'rb', ctx).state.section, 'utilities');
  assert.equal(reduce({ ...initial(), zone: 'rail' }, 'lb', ctx).state.section, 'home');
  assert.equal(reduce({ ...initial(), section: 'home' }, 'lb', ctx).state.section, 'settings');
  assert.equal(reduce({ ...initial(), section: 'settings' }, 'rb', ctx).state.section, 'home');
  assert.equal(reduce({ ...initial(), section: 'settings', zone: 'rail' }, 'right', ctx).state.section, 'home');
  assert.equal(reduce({ ...initial(), zone: 'tools' }, 'rb', ctx).state.zone, 'row');
  let s = { ...initial(), section: 'home' };
  for (const section of ['games', 'media', 'utilities', 'settings', 'home']) {
    s = reduce(s, 'rb', ctx).state;
    assert.equal(s.section, section);
  }
});

test('down or A from the tabs enters the row when it has items, back on the same tile', () => {
  const s = reduce({ ...initial(), zone: 'rail' }, 'down', ctx).state;
  assert.deepEqual([s.zone, s.index], ['row', 0]);
  assert.equal(reduce({ ...initial(), zone: 'rail', index: 1 }, 'a', ctx).state.index, 1);
  const empty = reduce({ ...initial(), zone: 'rail', section: 'media' }, 'a', ctx).state;
  assert.equal(empty.zone, 'rail');
});

test('left on the first tile stays there; up and B go to the tabs', () => {
  const s = reduce(initial(), 'left', ctx).state;
  assert.deepEqual([s.zone, s.index], ['row', 0]);
  assert.equal(reduce({ ...initial(), index: 1 }, 'up', ctx).state.zone, 'rail');
  assert.equal(reduce({ ...initial(), index: 1 }, 'b', ctx).state.zone, 'rail');
});

test('right moves through tiles and clamps at the last one', () => {
  let s = reduce(initial(), 'right', ctx).state;
  assert.equal(s.index, 1);
  s = reduce(s, 'right', ctx).state;
  assert.equal(s.index, 1);
});

test('a launches the focused item', () => {
  const r = reduce({ ...initial(), index: 1 }, 'a', ctx);
  assert.deepEqual(r.effects, [{ type: 'activate', id: 'g2', name: 'B' }]);
});

test('y asks for search; it never removes anything', () => {
  assert.deepEqual(reduce(initial(), 'y', ctx).effects, [{ type: 'search' }]);
  const onAction = { ...initial(), section: 'utilities' };
  assert.deepEqual(reduce(onAction, 'y', ctx).effects, [{ type: 'search' }]);
});

test('x opens the options for the focused tile; Move from there swaps tiles', () => {
  assert.deepEqual(reduce(initial(), 'x', ctx).effects,
    [{ type: 'options', id: 'g1', name: 'A', movable: true, removable: true }]);
  let s = reduce(initial(), 'startmove', ctx).state;
  assert.equal(s.moving, true);
  let r = reduce({ ...s, index: 1 }, 'left', ctx);
  assert.deepEqual(r.effects, [{ type: 'move', id: 'g2', delta: -1 }]);
  assert.equal(r.state.index, 0);
  r = reduce({ ...s, index: 0 }, 'right', ctx);
  assert.deepEqual(r.effects, [{ type: 'move', id: 'g1', delta: 1 }]);
  assert.equal(r.state.index, 1);
  for (const key of ['a', 'b', 'x']) {
    const done = reduce(s, key, ctx);
    assert.equal(done.state.moving, false, key);
    assert.deepEqual(done.effects, [], key);   // putting a tile down never launches it
  }
});

test('moving a tile never leaves the row; up returns to the rail and ends move mode', () => {
  const r = reduce({ ...initial(), moving: true }, 'left', ctx);
  assert.deepEqual(r.effects, []);
  assert.equal(r.state.zone, 'row');
  const up = reduce({ ...initial(), moving: true }, 'up', ctx).state;
  assert.equal(up.zone, 'rail');
  assert.equal(up.moving, false);
});

test('recent shortcuts launch and have options, but cannot be removed or moved', () => {
  const s = { ...initial(), section: 'recent' };
  assert.deepEqual(reduce(s, 'a', ctx).effects, [{ type: 'activate', id: 'recent:g1', name: 'A' }]);
  assert.deepEqual(reduce(s, 'x', ctx).effects,
    [{ type: 'options', id: 'recent:g1', name: 'A', movable: false, removable: false }]);
  assert.equal(reduce(s, 'startmove', ctx).state.moving, false);
});

test('utility cards can be moved but not removed', () => {
  const c = { items: { ...ctx.items, utilities: [
    { id: 'action:add', kind: 'action', name: 'Add' },
    { id: 'action:art', kind: 'action', name: 'Art' },
  ] } };
  let s = { ...initial(), section: 'utilities' };
  assert.deepEqual(reduce(s, 'x', c).effects,
    [{ type: 'options', id: 'action:add', name: 'Add', movable: true, removable: false }]);
  s = reduce(s, 'startmove', c).state;
  assert.equal(s.moving, true);
  const r = reduce(s, 'right', c);
  assert.deepEqual(r.effects, [{ type: 'move', id: 'action:add', delta: 1 }]);
});

test('settings is a vertical list: up/down move, up from the top reaches the tabs, rows do not move', () => {
  const rows = Array.from({ length: 12 }, (_, i) => ({ id: `action:s${i}`, kind: 'action', name: `S${i}` }));
  const c = { items: { ...ctx.items, settings: rows } };
  let s = { ...initial(), section: 'settings' };
  s = reduce(s, 'down', c).state;
  assert.equal(s.index, 1);
  assert.equal(reduce(s, 'right', c).state.index, 1);         // left/right do nothing
  s = reduce(s, 'rt', c).state;
  assert.equal(s.index, 6);
  s = reduce({ ...s, index: 11 }, 'down', c).state;
  assert.equal(s.index, 11);                                    // clamps at the end
  assert.equal(reduce({ ...s, index: 0 }, 'up', c).state.zone, 'rail');
  assert.deepEqual(reduce({ ...s, index: 2 }, 'a', c).effects, [{ type: 'activate', id: 'action:s2', name: 'S2' }]);
  assert.deepEqual(reduce({ ...s, index: 2 }, 'x', c).effects,
    [{ type: 'options', id: 'action:s2', name: 'S2', movable: false, removable: false }]);
  assert.equal(reduce({ ...s, index: 2 }, 'startmove', c).state.moving, false);
});

test('focusOn selects the launched tile in the current section', () => {
  const items = { recent: [{ id: 'recent:b' }, { id: 'recent:a' }], games: [{ id: 'a' }, { id: 'b' }, { id: 'c' }], apps: [{ id: 'p' }] };
  const from = { section: 'games', zone: 'row', index: 0, moving: true };
  assert.deepStrictEqual(nav.focusOn(from, items, 'c'), { section: 'games', zone: 'row', index: 2, moving: false });
});

test('focusOn follows a Recent shortcut after the list was reordered', () => {
  const items = { recent: [{ id: 'recent:b' }, { id: 'recent:a' }], games: [{ id: 'a' }, { id: 'b' }] };
  const s = nav.focusOn({ section: 'recent', zone: 'row', index: 1, moving: false }, items, 'recent:b');
  assert.strictEqual(s.section, 'recent');
  assert.strictEqual(s.index, 0);
});

test('focusOn finds a Recent app in the combined Media & Apps shelf', () => {
  const apps = [{ id: 'x' }, { id: 'p' }];
  const items = { recent: [{ id: 'recent:p' }], games: [{ id: 'a' }], apps };
  const media = nav.mediaShelves([], null, apps);
  const s = nav.focusOn({ section: 'games', zone: 'rail', index: 0 }, items, 'recent:p', [], media);
  assert.deepEqual([s.section, s.zone, s.shelf, s.index], ['media', 'row', 0, 1]);
  assert.equal(nav.focusOn({ ...s, section: 'apps' }, items, 'p', [], media).section, 'media');
});

test('focusOn leaves the selection alone when the item is gone', () => {
  const from = { section: 'games', zone: 'row', index: 1, moving: false };
  assert.strictEqual(nav.focusOn(from, { games: [{ id: 'a' }] }, 'zzz'), from);
  assert.strictEqual(nav.focusOn(from, { games: [{ id: 'a' }] }, null), from);
});

const many = { items: { ...ctx.items, games: Array.from({ length: 12 }, (_, i) => ({ id: 'g' + i, kind: 'tile', name: 'G' + i })) } };

test('lt / rt jump a page of tiles and clamp at the ends', () => {
  let s = initial();
  s = reduce(s, 'rt', many).state;
  assert.equal(s.index, 5);
  s = reduce(s, 'rt', many).state;
  s = reduce(s, 'rt', many).state;
  assert.equal(s.index, 11);
  s = reduce(s, 'lt', many).state;
  assert.equal(s.index, 6);
  assert.equal(reduce({ ...s, index: 2 }, 'lt', many).state.index, 0);
  assert.equal(reduce({ ...s, zone: 'rail' }, 'rt', many).state.index, 6);   // rail: nothing
});

test('view goes to Settings and back to the exact tile; B also returns', () => {
  const from = { ...initial(), section: 'games', index: 7 };
  const inSettings = reduce(from, 'view', many).state;
  assert.deepEqual([inSettings.section, inSettings.zone, inSettings.index], ['settings', 'row', 0]);
  const back = reduce({ ...inSettings, index: 2 }, 'view', many).state;
  assert.deepEqual([back.section, back.zone, back.index, back.stack.length], ['games', 'row', 7, 0]);
  const viaB = reduce(inSettings, 'b', many).state;
  assert.deepEqual([viaB.section, viaB.index], ['games', 7]);
  // With nothing to return to, B in a row still goes to the rail.
  assert.equal(reduce(initial(), 'b', many).state.zone, 'rail');
});

test('switching sections by hand forgets the way back', () => {
  const inSettings = reduce({ ...initial(), index: 3 }, 'view', many).state;
  const moved = reduce(inSettings, 'lb', many).state;
  assert.deepEqual(moved.stack, []);
  assert.equal(reduce(moved, 'b', many).state.zone, 'rail');
});

test('the focus stack is bounded', () => {
  let s = initial();
  for (let i = 0; i < 20; i++) s = nav.push({ ...s, index: i });
  assert.equal(s.stack.length, 8);
  assert.equal(nav.pop(s).index, 19);
  assert.strictEqual(nav.pop(initial()).section, 'games');
});

const homeCtx = {
  items: { home: [] },
  shelves: [
    { id: 'jump', title: 'Jump Back In', items: [{ id: 'recent:b', kind: 'tile', name: 'B', fixed: true }, { id: 'recent:a', kind: 'tile', name: 'A', fixed: true }] },
    { id: 'game', title: 'Your Games', items: [0, 1, 2, 3].map((i) => ({ id: 'g' + i, kind: 'tile', name: 'G' + i, fixed: true })) },
    { id: 'video', title: 'Movies & TV', items: [{ id: 'v0', kind: 'tile', name: 'V0', fixed: true }] },
  ],
};
const home = { ...initial(), section: 'home' };

test('home: up/down move between shelves, keeping the column where possible', () => {
  let s = reduce({ ...home, index: 1 }, 'down', homeCtx).state;
  assert.deepEqual([s.shelf, s.index], [1, 1]);
  s = reduce({ ...s, index: 3 }, 'down', homeCtx).state;
  assert.deepEqual([s.shelf, s.index], [2, 0]);          // shorter shelf: last tile
  assert.equal(reduce(s, 'down', homeCtx).state.shelf, 2); // bottom: stays
  s = reduce(s, 'up', homeCtx).state;
  assert.equal(s.shelf, 1);
  s = reduce(reduce(s, 'up', homeCtx).state, 'up', homeCtx).state;
  assert.equal(s.zone, 'rail');                            // above the top shelf: the rail
});

test('home: A launches and X gives options for the shelf item; nothing moves on Home', () => {
  const s = { ...home, shelf: 1, index: 2 };
  assert.deepEqual(reduce(s, 'a', homeCtx).effects, [{ type: 'activate', id: 'g2', name: 'G2' }]);
  assert.deepEqual(reduce(s, 'x', homeCtx).effects, [{ type: 'options', id: 'g2', name: 'G2', movable: false, removable: false }]);
  assert.equal(reduce(s, 'startmove', homeCtx).state.moving, false);
  assert.equal(reduce(s, 'rt', homeCtx).state.index, 3);
});

test('home: leaving and coming back starts at the top shelf; View returns to the same shelf', () => {
  const s = { ...home, shelf: 2, index: 0 };
  assert.equal(reduce(reduce(s, 'rb', homeCtx).state, 'lb', homeCtx).state.shelf, 0);
  const back = reduce(reduce(s, 'view', homeCtx).state, 'view', homeCtx).state;
  assert.deepEqual([back.section, back.shelf, back.index], ['home', 2, 0]);
});

test('home: focusOn finds the launched item on the same shelf first, then other shelves', () => {
  const reordered = { ...homeCtx, shelves: [{ ...homeCtx.shelves[0], items: [...homeCtx.shelves[0].items].reverse() }, ...homeCtx.shelves.slice(1)] };
  let s = nav.focusOn({ ...home, shelf: 0, index: 0 }, reordered.items, 'recent:b', reordered.shelves);
  assert.deepEqual([s.shelf, s.index], [0, 1]);
  s = nav.focusOn({ ...home, shelf: 0 }, homeCtx.items, 'v0', homeCtx.shelves);
  assert.deepEqual([s.section, s.shelf, s.index], ['home', 2, 0]);
  s = nav.focusOn({ ...home, shelf: 1, index: 2 }, homeCtx.items, 'gone', homeCtx.shelves);
  assert.deepEqual([s.section, s.shelf, s.index], ['home', 1, 2]);
});

test('itemsFor gives the current shelf on Home and the section elsewhere', () => {
  assert.equal(nav.itemsFor({ ...home, shelf: 2 }, homeCtx)[0].id, 'v0');
  assert.deepEqual(nav.itemsFor({ ...home, shelf: 9 }, homeCtx), []);
  assert.equal(nav.itemsFor(initial(), ctx)[0].id, 'g1');
});

const gridCtx = { ...many, gridCols: 4, gameTools: true, gameReorder: true };
test('games grid: physical directions, short final row and toolbar focus', () => {
  let s = { ...initial(), index: 3 };
  assert.equal(reduce(s, 'right', gridCtx).state.index, 3);
  s = reduce(s, 'down', gridCtx).state;
  assert.equal(s.index, 7);
  const short = { ...gridCtx, items: { ...many.items, games: many.items.games.slice(0, 10) } };
  s = reduce(s, 'down', short).state;
  assert.equal(s.index, 9);
  assert.equal(reduce(s, 'down', short).state.index, 9);
  s = reduce({ ...initial(), index: 1 }, 'up', gridCtx).state;
  assert.equal(s.zone, 'tools');
  s = reduce(s, 'right', gridCtx).state;
  assert.deepEqual(reduce(s, 'a', gridCtx).effects, [{ type: 'library-tool', index: 1 }]);
  assert.equal(reduce(s, 'up', gridCtx).state.zone, 'rail');
  assert.equal(reduce(s, 'down', gridCtx).state.index, 1);
  assert.equal(reduce(s, 'rb', gridCtx).state.zone, 'row');
  assert.equal(reduce(initial(), 'rt', gridCtx).state.index, 8);
});
test('games grid: empty favourites can still operate the toolbar', () => {
  const empty = { ...gridCtx, items: { ...many.items, games: [] } };
  const s = reduce({ ...initial(), zone: 'rail' }, 'a', empty).state;
  assert.equal(s.zone, 'tools');
  assert.equal(reduce(s, 'down', empty).state.zone, 'tools');
  assert.deepEqual(reduce({ ...s, toolIndex: 2 }, 'a', empty).effects, [{ type: 'library-tool', index: 2 }]);
});
test('sorting and filtering leave source intact; projections disable reorder', () => {
  const list = [{ id: 'b', name: 'Game 10', favorite: true, lastPlayed: 4, playSeconds: 1 },
    { id: 'a', name: 'Game 2', lastPlayed: 2, playSeconds: 10 }];
  assert.deepEqual(nav.libraryItems(list, 'name').map(x => x.id), ['a', 'b']);
  assert.deepEqual(nav.libraryItems(list, 'recent').map(x => x.id), ['b', 'a']);
  assert.deepEqual(nav.libraryItems(list, 'played').map(x => x.id), ['a', 'b']);
  assert.deepEqual(nav.libraryItems(list, 'manual', true).map(x => x.id), ['b']);
  assert.deepEqual(list.map(x => x.id), ['b', 'a']);
  const c = { ...gridCtx, gameReorder: false };
  assert.equal(reduce(initial(), 'x', c).effects[0].movable, false);
  assert.equal(reduce(initial(), 'startmove', c).state.moving, false);
});
test('card key invalidates independently changed artwork, progress and favourite status', () => {
  const base = { id: 'g', name: 'Game', hero: 'a', progress: 0, favorite: false };
  for (const change of [{ hero: 'b' }, { progress: 0.5 }, { favorite: true }, { color: '#fff' }, { fullArt: true }, { glyph: 'G' }, { busy: true }]) {
    assert.notDeepEqual(nav.cardKey(base), nav.cardKey({ ...base, ...change }));
  }
});

test('media view is a fixed-order, non-mutating projection of existing shelves', () => {
  const tile = (id, category) => ({ id, kind: 'tile', category, fixed: true, name: id });
  const video = tile('netflix', 'video');
  const music = tile('music', 'music');
  const movie = { id: 'plex:5', kind: 'plex', name: 'Movie' };
  const all = [{ id: 'music', items: [music] }, { id: 'game', items: [tile('g', 'game')] },
    { id: 'plex', items: [movie] }, { id: 'video', items: [video, { id: 'action:pick', kind: 'action' }] },
    { id: 'watchlist', items: [] }];
  const media = nav.mediaShelves(all);
  assert.deepEqual(media.map(s => s.id), ['video', 'music', 'plex']);
  assert.deepEqual(media[0].items, [video]);
  assert.equal(all[3].items.length, 2);
  assert.deepEqual(nav.mediaShelves([]), []);
  const c = { ...ctx, shelves: all, mediaShelves: media };
  let s = { ...initial(), section: 'media' };
  assert.equal(nav.itemsFor(s, c)[0].id, 'netflix');
  assert.deepEqual(reduce(s, 'a', c).effects, [{ type: 'activate', id: 'netflix', name: 'netflix' }]);
  assert.equal(reduce(s, 'x', c).effects[0].movable, false);
  s = reduce(s, 'down', c).state;
  assert.equal(nav.itemsFor(s, c)[0].id, 'music');
  s = reduce(s, 'down', c).state;
  assert.equal(nav.itemsFor(s, c)[0].id, 'plex:5');
  assert.equal(reduce(s, 'down', c).state.shelf, 2);
  assert.equal(reduce(s, 'up', c).state.shelf, 1);
  assert.equal(nav.focusOn(s, ctx.items, 'netflix', [], media).shelf, 0);
  assert.equal(nav.focusOn(s, ctx.items, 'g1', [], media).section, 'games');
  assert.equal(reduce({ ...s, zone: 'rail' }, 'a', { ...c, mediaShelves: [] }).state.zone, 'rail');
});

test('utilities: grouped five-wide rows, no horizontal wrapping and short rows clamp', () => {
  const raw = ['stats','pick','storage','art','captures','syncgames','import','restorehidden','scanfolder','add','future'].map(id => ({id:'action:'+id,kind:'action',name:id}));
  const utilities = nav.utilityItems(raw);
  assert.deepEqual(utilities.map(x=>x.name), ['add','import','scanfolder','syncgames','restorehidden','art','captures','storage','stats','future']);
  assert.equal(raw.length,11);
  assert.deepEqual(nav.utilityRows(utilities,5).map(r=>r.indices), [[0,1,2,3,4],[5,6],[7,8],[9]]);
  assert.deepEqual(nav.utilityRows(utilities,3).map(r=>r.indices), [[0,1,2],[3,4],[5,6],[7,8],[9]]);
  assert.ok(nav.utilityRows(utilities,99).every(r=>r.indices.length<=5));
  const c = {...ctx,items:{...ctx.items,utilities},utilityCols:5,gridCols:7,gameTools:true};
  let s = {...initial(),section:'utilities',index:4};
  assert.equal(reduce(s,'right',c).state.index,4);
  s=reduce(s,'down',c).state; assert.equal(s.index,6);
  assert.equal(reduce(s,'right',c).state.index,6);
  s=reduce(s,'down',c).state; assert.equal(s.index,8);
  assert.equal(reduce(s,'a',c).effects[0].id,'action:stats');
  assert.equal(reduce(s,'x',c).effects[0].movable,false);
  assert.equal(reduce(s,'startmove',c).state.moving,false);
  s=reduce(s,'up',c).state; assert.equal(s.index,6);
  s=reduce(s,'up',c).state; assert.equal(s.index,1);
  assert.equal(reduce(s,'up',c).state.zone,'rail');
  assert.equal(reduce({...s,index:0},'rt',c).state.index,7);
});

test('media view: the Podcasts shelf comes from state.podcasts, after music, episodes and its actions only', () => {
  const music = { id: 'music', kind: 'tile', category: 'music', fixed: true, name: 'music' };
  const ep = { id: 'pod:e1', kind: 'podcast', name: 'Episode', fixed: true };
  const setup = { id: 'action:podcasts-setup', kind: 'action', name: 'Podcast list', fixed: true };
  const stray = { id: 'g1', kind: 'tile', category: 'game' };
  const podcasts = { id: 'podcasts', title: 'Podcasts', items: [ep, stray, setup] };
  const shelves = [{ id: 'music', items: [music] }, { id: 'plex', items: [{ id: 'plex:1', kind: 'plex' }] }];
  const media = nav.mediaShelves(shelves, podcasts);
  assert.deepEqual(media.map(s => s.id), ['music', 'podcasts', 'plex']);
  assert.deepEqual(media[1].items.map(it => it.id), ['pod:e1', 'action:podcasts-setup']);
  assert.deepEqual(nav.mediaShelves(shelves).map(s => s.id), ['music', 'plex']);   // Home never gets it
  assert.deepEqual(nav.mediaShelves(shelves, { id: 'podcasts', items: [] }).map(s => s.id), ['music', 'plex']);
  const s = { ...initial(), section: 'media', shelf: 1 };
  assert.deepEqual(reduce(s, 'a', { ...ctx, mediaShelves: media }).effects, [{ type: 'activate', id: 'pod:e1', name: 'Episode' }]);
});

test('combined Media & Apps keeps ordinary apps and does not repeat streaming tiles', () => {
  const app = { id: 'custom', kind: 'tile', name: 'Custom app' };
  const video = { id: 'video', name: 'Video', kind: 'tile', category: 'video', fixed: true };
  const mediaShelves = nav.mediaShelves([{ id: 'video', items: [video] }], null, [video, app]);
  assert.deepEqual(mediaShelves.map(s => [s.id, s.items.map(i => i.id)]), [
    ['apps', ['custom']], ['video', ['video']],
  ]);
  const s = { ...initial(), section: 'media' };
  const c = { ...ctx, mediaShelves };
  assert.deepEqual(reduce(s, 'a', c).effects, [{ type: 'activate', id: 'custom', name: 'Custom app' }]);
  assert.equal(reduce(s, 'x', c).effects[0].removable, true);
});

test('moving an app names its visible neighbour and leaves media shelves fixed', () => {
  const apps = ['one', 'two'].map(id => ({ id, kind: 'tile' }));
  const video = { id: 'service', name: 'Service', kind: 'tile', category: 'video', fixed: true };
  const mediaShelves = nav.mediaShelves([{ id: 'video', items: [video] }], null, [apps[0], video, apps[1]]);
  const c = { ...ctx, mediaShelves };
  let s = { ...initial(), section: 'media' };
  assert.equal(reduce(s, 'x', c).effects[0].movable, true);
  s = reduce(s, 'startmove', c).state;
  assert.deepEqual(reduce(s, 'right', c).effects, [
    { type: 'move', id: 'one', delta: 1, neighborId: 'two' },
  ]);
  assert.deepEqual(reduce({ ...s, index: 1 }, 'left', c).effects, [
    { type: 'move', id: 'two', delta: -1, neighborId: 'one' },
  ]);
  assert.equal(reduce({ ...s, moving: false, shelf: 1 }, 'startmove', c).state.moving, false);
});

test("Home's All Games card opens the Games tab and B comes back to it", () => {
  const allGames = { id: nav.ALL_GAMES, kind: 'action', name: 'All Games', fixed: true };
  const shelves = [{ id: 'jump', title: 'Jump Back In', items: [ctx.items.recent[0], allGames] }];
  const home = { ...initial(), section: 'home', zone: 'row', shelf: 0, index: 1 };
  const homeCtx = { ...ctx, shelves };
  const pressed = reduce(home, 'a', homeCtx);
  assert.deepEqual(pressed.effects, [{ type: 'browse', section: 'games' }]);   // never sent to Python
  assert.deepEqual(reduce(home, 'x', homeCtx).effects, []);                    // no options to offer
  const games = nav.browse(home, 'games');
  assert.deepEqual([games.section, games.zone, games.index], ['games', 'row', 0]);
  const back = reduce(games, 'b', ctx).state;
  assert.deepEqual([back.section, back.shelf, back.index], ['home', 0, 1]);
  // Any other Home card still asks Python to open it.
  assert.equal(reduce({ ...home, index: 0 }, 'a', homeCtx).effects[0].type, 'activate');
});
