// Issue #28: tap Escape for the Control Centre, hold three seconds to exit GameNow.
const test = require('node:test');
const assert = require('node:assert/strict');
const E = require('../../gamenow/web/escape.js');

// Runs a list of [event, time] steps and returns every action that came out.
function run(steps) {
  let s = E.initial();
  const actions = [];
  for (const [kind, t, repeat] of steps) {
    let r;
    if (kind === 'down') r = E.press(s, t, Boolean(repeat));
    else if (kind === 'tick') r = E.tick(s, t);
    else if (kind === 'up') r = E.release(s, t);
    else r = { state: E.cancel(), action: null };
    s = r.state;
    if (r.action) actions.push(r.action);
  }
  return { actions, state: s };
}

test('a tap opens the Control Centre on release, not on the press', () => {
  assert.deepEqual(run([['down', 0], ['tick', 50]]).actions, []);
  assert.deepEqual(run([['down', 0], ['tick', 50], ['up', 120]]).actions, ['menu']);
});

test('letting go before the threshold is still a tap', () => {
  assert.deepEqual(run([['down', 0], ['tick', 1500], ['tick', 2950], ['up', 2999]]).actions, ['menu']);
});

test('holding for three seconds exits once, without opening the Control Centre', () => {
  assert.equal(E.HOLD_MS, 3000);
  assert.deepEqual(run([['down', 0], ['tick', 2999]]).actions, []);
  assert.deepEqual(run([['down', 0], ['tick', 3000]]).actions, ['exit']);
  assert.deepEqual(run([['down', 0], ['tick', 3000], ['up', 3100]]).actions, ['exit']);
});

test('a longer hold still exits only once, and the release after it does nothing', () => {
  const steps = [['down', 0]];
  for (let t = 50; t <= 8000; t += 50) steps.push(['tick', t]);
  steps.push(['up', 8100]);
  assert.deepEqual(run(steps).actions, ['exit']);
});

test('a release after the threshold that the timer missed counts as the hold, once', () => {
  assert.deepEqual(run([['down', 0], ['tick', 2900], ['up', 3200], ['tick', 3250]]).actions, ['exit']);
});

test('keyboard auto-repeat is ignored', () => {
  const steps = [['down', 0]];
  for (let t = 30; t < 1000; t += 30) steps.push(['down', t, true]);
  steps.push(['up', 1000]);
  assert.deepEqual(run(steps).actions, ['menu']);
  // Repeats can't restart the clock either.
  const held = [['down', 0], ['down', 2000, true], ['tick', 3000]];
  assert.deepEqual(run(held).actions, ['exit']);
  // A repeat with no first press (the press went to a dialog or the Control Centre) starts nothing.
  assert.deepEqual(run([['down', 0, true], ['tick', 5000], ['up', 5100]]).actions, []);
});

test('focus loss cancels an unfinished hold without acting', () => {
  const r = run([['down', 0], ['tick', 2000], ['cancel', 2100], ['tick', 3500], ['up', 3600]]);
  assert.deepEqual(r.actions, []);
  assert.equal(r.state.down, false);
});

test('a release with no press seen does nothing', () => {
  assert.deepEqual(run([['up', 10]]).actions, []);
});

test('each new press is a new gesture', () => {
  assert.deepEqual(run([['down', 0], ['up', 100], ['down', 200], ['up', 300]]).actions, ['menu', 'menu']);
});

test('the hold bar stays hidden for a tap and fills towards the threshold', () => {
  const s = E.press(E.initial(), 1000, false).state;
  assert.equal(E.progress(s, 1000 + E.HINT_MS - 1), null);
  assert.equal(E.progress(s, 2500), 0.5);
  assert.equal(E.progress(s, 9000), 1);
  assert.equal(E.progress(E.initial(), 2500), null);
  assert.equal(E.progress(E.tick(s, 4000).state, 4000), null);
});
