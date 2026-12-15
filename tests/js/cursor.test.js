const test = require('node:test');
const assert = require('node:assert/strict');
const cursor = require('../../gamenow/web/cursor.js');

function fakeTimers() {
  let nextId = 1;
  const active = new Map();
  return {
    setTimeout(fn, ms) {
      const id = nextId++;
      active.set(id, { fn, ms });
      return id;
    },
    clearTimeout(id) {
      active.delete(id);
    },
    fireAll() {
      const list = Array.from(active.entries());
      active.clear();
      for (const [, entry] of list) entry.fn();
    },
    count() {
      return active.size;
    },
  };
}

test('starts hidden, ignores initial/jitter mousemove, and reveals on deliberate movement then auto-hides', () => {
  const timers = fakeTimers();
  const states = [];
  const guard = cursor.createCursorGuard({
    setHidden: (h) => states.push(h),
    setTimeout: timers.setTimeout,
    clearTimeout: timers.clearTimeout,
    idleMs: 2000,
    moveThreshold: 4,
  });

  assert.equal(guard.isHidden(), true);
  assert.deepEqual(states, [true]);

  // First coordinate sets baseline without flashing parked cursor.
  assert.equal(guard.onPointerMove(500, 300), false);
  assert.equal(guard.isHidden(), true);

  // Same-coordinate synthetic mousemove or tiny <4px jitter stays hidden.
  assert.equal(guard.onPointerMove(500, 300), false);
  assert.equal(guard.onPointerMove(502, 301), false);
  assert.equal(guard.isHidden(), true);
  assert.equal(timers.count(), 0);

  // Deliberate movement >=4px reveals and arms the 2s idle timer.
  assert.equal(guard.onPointerMove(506, 300), true);
  assert.equal(guard.isHidden(), false);
  assert.equal(timers.count(), 1);
  assert.deepEqual(states, [true, false]);

  // Idle timer fires -> hides cursor again.
  timers.fireAll();
  assert.equal(guard.isHidden(), true);
  assert.deepEqual(states, [true, false, true]);
});

test('controller input and restore hide immediately and cancel pending idle timer', () => {
  const timers = fakeTimers();
  const states = [];
  const guard = cursor.createCursorGuard({
    setHidden: (h) => states.push(h),
    setTimeout: timers.setTimeout,
    clearTimeout: timers.clearTimeout,
  });

  guard.onPointerDown(100, 100);
  assert.equal(guard.isHidden(), false);
  assert.equal(timers.count(), 1);

  guard.onControllerInput();
  assert.equal(guard.isHidden(), true);
  assert.equal(timers.count(), 0);

  // Synthetic mousemove at the same position after controller nav stays hidden.
  assert.equal(guard.onPointerMove(100, 100), false);
  assert.equal(guard.isHidden(), true);

  // Wheel reveals for accessibility; onRestore hides immediately.
  guard.onWheel();
  assert.equal(guard.isHidden(), false);
  guard.onRestore();
  assert.equal(guard.isHidden(), true);
  assert.equal(timers.count(), 0);
});

test('attach wires document listeners and toggles html.cursor-hidden', () => {
  const timers = fakeTimers();
  const listeners = {};
  const classes = new Set();
  const fakeDoc = {
    documentElement: {
      classList: {
        toggle(name, force) {
          if (force) classes.add(name);
          else classes.delete(name);
        },
      },
    },
    addEventListener(type, fn) {
      listeners[type] = fn;
    },
  };

  const guard = cursor.attach(fakeDoc, {
    setTimeout: timers.setTimeout,
    clearTimeout: timers.clearTimeout,
  });

  assert.equal(classes.has('cursor-hidden'), true);
  listeners.mousemove({ clientX: 20, clientY: 20 });
  assert.equal(classes.has('cursor-hidden'), true);
  listeners.mousemove({ clientX: 30, clientY: 20 });
  assert.equal(classes.has('cursor-hidden'), false);
  guard.onControllerInput();
  assert.equal(classes.has('cursor-hidden'), true);
  listeners.mousedown({ clientX: 30, clientY: 20 });
  assert.equal(classes.has('cursor-hidden'), false);
  timers.fireAll();
  assert.equal(classes.has('cursor-hidden'), true);
});
