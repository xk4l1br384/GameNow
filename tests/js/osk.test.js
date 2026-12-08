const test = require('node:test');
const assert = require('node:assert/strict');
const osk = require('../../gamenow/web/osk.js');

const press = (st, ...inputs) => {
  let r = { state: st, result: null };
  for (const i of inputs) r = osk.reduce(r.state, i);
  return r;
};

test('every row is the same width', () => {
  for (const layer of Object.values(osk.LAYOUTS)) {
    for (const row of layer) assert.equal(row.reduce((n, k) => n + k.w, 0), osk.WIDTH);
  }
});

test('starts on q and types it', () => {
  const st = osk.create('');
  assert.equal(osk.keyAt(st, st.row, st.col).k, 'q');
  assert.equal(press(st, 'right', 'a').state.value, 'w');
});

test('capitalize makes the first letter upper case only', () => {
  const r = press(osk.create('', { capitalize: true }), 'a', 'a');
  assert.equal(r.state.value, 'Qq');
});

test('shift cycles once, lock, off', () => {
  let st = osk.create('');
  st = press(st, 'lt').state; assert.equal(st.shift, 'once');
  st = press(st, 'lt').state; assert.equal(st.shift, 'lock');
  st = press(st, 'a', 'a').state; assert.equal(st.value, 'QQ');
  st = press(st, 'lt').state; assert.equal(st.shift, 'off');
});

test('X deletes, Y adds a space, B cancels, Done returns the value', () => {
  let r = press(osk.create('ab'), 'x', 'y');
  assert.equal(r.state.value, 'a ');
  assert.deepEqual(press(r.state, 'b').result, { type: 'cancel' });
  r = press(r.state, 'rt');
  assert.equal(osk.keyAt(r.state, r.state.row, r.state.col).k, 'done');
  assert.deepEqual(press(r.state, 'a').result, { type: 'done', value: 'a ' });
});

test('moving down through a wide key keeps the column', () => {
  let st = osk.create('');
  st = press(st, 'down', 'down', 'right', 'right', 'right').state;   // row 3: z x c [v]
  assert.equal(osk.keyAt(st, st.row, st.col).k, 'v');
  st = press(st, 'down').state;
  assert.equal(osk.keyAt(st, st.row, st.col).k, 'space');
  st = press(st, 'up').state;
  assert.equal(osk.keyAt(st, st.row, st.col).k, 'v');
});

test('left and right wrap; up from the top wraps to the bottom row', () => {
  let st = osk.create('');
  st = press(st, 'left').state;
  assert.equal(osk.keyAt(st, st.row, st.col).k, 'p');
  st = press(st, 'up', 'up').state;
  assert.equal(osk.keyAt(st, st.row, st.col).k, 'done');
});

test('symbols layer and .com', () => {
  let st = press(osk.create('site'), 'rt', 'left', 'left', 'a').state;   // .com
  assert.equal(st.value, 'site.com');
  st = press(st, 'left', 'left', 'a').state;   // .com → Space → &123
  assert.equal(st.layer, 'symbols');
  assert.equal(osk.label(st, { k: 'sym' }), 'abc');
});

test('max length is respected', () => {
  const st = osk.create('abc', { max: 3 });
  assert.equal(press(st, 'a').state.value, 'abc');
});
