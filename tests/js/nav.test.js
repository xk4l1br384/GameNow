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

test('rail up/down changes section and resets index', () => {
  let s = { ...initial(), zone: 'rail' };
  s = reduce(s, 'down', ctx).state;
  assert.equal(s.section, 'apps');
  s = reduce(s, 'up', ctx).state;
  assert.equal(s.section, 'games');
});

test('lb/rb switch sections from either zone and clamp at the ends', () => {
  assert.equal(reduce(initial(), 'rb', ctx).state.section, 'apps');
  assert.equal(reduce({ ...initial(), zone: 'rail' }, 'lb', ctx).state.section, 'recent');
  assert.equal(reduce({ ...initial(), section: 'recent' }, 'lb', ctx).state.section, 'recent');
  assert.equal(reduce({ ...initial(), section: 'settings' }, 'rb', ctx).state.section, 'settings');
});

test('right or A from the rail enters the row when it has items', () => {
  const s = reduce({ ...initial(), zone: 'rail' }, 'right', ctx).state;
  assert.equal(s.zone, 'row');
  assert.equal(s.index, 0);
  const empty = reduce({ ...initial(), zone: 'rail', section: 'apps' }, 'a', ctx).state;
  assert.equal(empty.zone, 'rail');
});

test('left on the first tile goes back to the rail; b does too', () => {
  assert.equal(reduce(initial(), 'left', ctx).state.zone, 'rail');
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

test('settings and utility cards can be moved but not removed', () => {
  const c = { items: { ...ctx.items, settings: [
    { id: 'action:size', kind: 'action', name: 'Size' },
    { id: 'action:theme', kind: 'action', name: 'Theme' },
  ] } };
  let s = { ...initial(), section: 'settings' };
  assert.deepEqual(reduce(s, 'x', c).effects,
    [{ type: 'options', id: 'action:size', name: 'Size', movable: true, removable: false }]);
  s = reduce(s, 'startmove', c).state;
  assert.equal(s.moving, true);
  const r = reduce(s, 'right', c);
  assert.deepEqual(r.effects, [{ type: 'move', id: 'action:size', delta: 1 }]);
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

test('focusOn finds the tile in another section, and matches a tile to its Recent shortcut', () => {
  const items = { recent: [{ id: 'recent:p' }], games: [{ id: 'a' }], apps: [{ id: 'x' }, { id: 'p' }] };
  const s = nav.focusOn({ section: 'games', zone: 'rail', index: 0, moving: false }, items, 'recent:p');
  assert.deepStrictEqual([s.section, s.zone, s.index], ['recent', 'row', 0]);
  const only = nav.focusOn({ section: 'games', zone: 'row', index: 0, moving: false }, { games: [{ id: 'a' }], apps: [{ id: 'p' }] }, 'recent:p');
  assert.deepStrictEqual([only.section, only.index], ['apps', 0]);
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
