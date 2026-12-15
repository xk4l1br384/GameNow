const test = require('node:test');
const assert = require('node:assert/strict');
const tree = require('../../gamenow/web/foldertree.js');

// Drives C: and G:, with G: open on Games and Emulators (Python's folders-open answer).
const opened = () => tree.create({
  token: 't1', focus: 3,
  nodes: [
    { id: 0, name: 'C:', parent: -1 },
    { id: 1, name: 'G:', parent: -1, open: true, loaded: true },
    { id: 2, name: 'Emulators', parent: 1 },
    { id: 3, name: 'Games', parent: 1 },
  ],
});
const press = (st, ...inputs) => {
  let r = { state: st, effect: null };
  for (const i of inputs) r = tree.reduce(r.state, i);
  return r;
};
const shown = (st) => tree.rows(st).map((r) => r.kind === 'folder' ? `${'  '.repeat(r.depth)}${r.name}` : `(${r.kind})`);

test('opens with the remembered folder focused and its drive open', () => {
  const st = opened();
  assert.equal(st.focus, 3);
  assert.deepEqual(shown(st), ['C:', 'G:', '  Emulators', '  Games']);
  assert.deepEqual(tree.trail(st, st.focus), ['G:', 'Games']);
});

test('focus falls back to the first drive', () => {
  const st = tree.create({ token: 't', nodes: [{ id: 0, name: 'C:', parent: -1 }, { id: 1, name: 'D:', parent: -1 }], focus: 99 });
  assert.equal(st.focus, 0);
});

test('up and down move through visible folders and stop at the ends', () => {
  const st = opened();
  assert.equal(press(st, 'up').state.focus, 2);
  assert.equal(press(st, 'up', 'up', 'up', 'up').state.focus, 0);
  assert.equal(press(st, 'down').state.focus, 3);
  assert.equal(press(st, 'lt').state.focus, 0);
  assert.equal(press(st, 'up', 'up', 'up', 'rt').state.focus, 3);
});

test('right on an unopened folder asks Python for its folders, once', () => {
  let r = press(opened(), 'right');
  assert.deepEqual(r.effect, { type: 'load', id: 3 });
  assert.deepEqual(shown(r.state), ['C:', 'G:', '  Emulators', '  Games', '(loading)']);
  r = tree.reduce(r.state, 'right');
  assert.equal(r.effect, null);   // still opening: no second request
  const st = tree.loaded(r.state, 3, [{ id: 4, name: 'Hades' }, { id: 5, name: 'Celeste' }], false);
  assert.deepEqual(shown(st), ['C:', 'G:', '  Emulators', '  Games', '    Hades', '    Celeste']);
  assert.equal(st.nodes[4].parent, 3);
  // Right again goes into the open folder; the tree doesn't ask again after closing and reopening.
  assert.equal(press(st, 'right').state.focus, 4);
  const again = press(st, 'left', 'right');
  assert.equal(again.effect, null);
  assert.deepEqual(shown(again.state), shown(st));
});

test('left closes an open folder, then goes up to its parent', () => {
  const st = opened();
  assert.equal(press(st, 'left').state.focus, 1);
  const closed = press(st, 'left', 'left').state;
  assert.equal(closed.focus, 1);
  assert.deepEqual(shown(closed), ['C:', 'G:']);
  assert.equal(press(closed, 'left').state.focus, 1);   // a drive has no parent
});

test('a folder with nothing inside says so and right does nothing more', () => {
  let r = press(opened(), 'right');
  const st = tree.loaded(r.state, 3, [], false);
  assert.deepEqual(shown(st).slice(-1), ['(empty)']);
  assert.equal(tree.rows(st).find((x) => x.id === 3).leaf, true);
  r = press(st, 'left', 'right');
  assert.equal(r.effect, null);
  assert.deepEqual(shown(r.state), ['C:', 'G:', '  Emulators', '  Games']);
});

test('a long folder notes that more were not shown', () => {
  const r = press(opened(), 'right');
  const st = tree.loaded(r.state, 3, [{ id: 4, name: 'A' }], true);
  assert.deepEqual(shown(st).slice(-2), ['    A', '(more)']);
  // Note rows never take focus.
  assert.equal(press(st, 'right', 'down', 'down').state.focus, 4);
});

test('a folder closed while opening stays closed when the answer arrives', () => {
  const r = press(opened(), 'right', 'left');
  const st = tree.loaded(r.state, 3, [{ id: 4, name: 'Hades' }], false);
  assert.deepEqual(shown(st), ['C:', 'G:', '  Emulators', '  Games']);
  assert.equal(st.nodes[3].loaded, true);
});

test('a failed listing closes the folder so it can be tried again', () => {
  const r = press(opened(), 'right');
  const st = tree.failed(r.state, 3);
  assert.deepEqual(shown(st), ['C:', 'G:', '  Emulators', '  Games']);
  assert.deepEqual(tree.reduce(st, 'right').effect, { type: 'load', id: 3 });
});

test('answers for a stale or unknown folder are ignored', () => {
  const st = opened();
  assert.equal(tree.loaded(st, 42, [{ id: 9, name: 'X' }], false), st);
  assert.equal(tree.loaded(st, 1, [{ id: 9, name: 'X' }], false), st);   // already loaded
});

test('A chooses the focused folder by number; Y types a path; B goes back', () => {
  assert.deepEqual(press(opened(), 'a').effect, { type: 'pick', id: 3 });
  assert.deepEqual(press(opened(), 'up', 'up', 'a').effect, { type: 'pick', id: 1 });
  assert.deepEqual(press(opened(), 'y').effect, { type: 'type' });
  assert.deepEqual(press(opened(), 'b').effect, { type: 'back' });
  assert.equal(press(opened(), 'x').effect, null);
});

test('an empty tree only goes back', () => {
  const st = tree.create({ token: 't', nodes: [] });
  assert.deepEqual(tree.rows(st), []);
  assert.deepEqual(tree.reduce(st, 'b').effect, { type: 'back' });
  assert.equal(tree.reduce(st, 'a').effect, null);
});
