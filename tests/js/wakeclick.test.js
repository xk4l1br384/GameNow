// Issue #45: one click on the screensaver or the dark screen wakes GameNow and does nothing else.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const start = app.indexOf('  // A deliberate click on the screensaver');
const end = app.indexOf('  // --- startup animation', start);
assert.ok(start >= 0 && end > start, 'locate the production wake-on-click code');
const code = app.slice(start, end);

// Runs that code against small stand-ins for the page, the clock and wake().
function page(wakes) {
  const now = { t: 1000 };
  const handlers = { ambient: {}, dim: {}, document: {} };
  const node = (name) => ({ addEventListener: (type, fn, opts) => { handlers[name][type] = { fn, opts }; } });
  const woke = [];
  vm.runInNewContext(code, {
    $: (id) => node(id),
    document: node('document'),
    Date: { now: () => now.t },
    wake: () => { woke.push(now.t); return wakes.shift() ?? false; },
  });
  return { now, handlers, woke };
}

function event() {
  const ev = { prevented: false, stopped: false, stoppedNow: false };
  ev.preventDefault = () => { ev.prevented = true; };
  ev.stopPropagation = () => { ev.stopped = true; };
  ev.stopImmediatePropagation = () => { ev.stoppedNow = true; };
  return ev;
}

test('a click on either idle screen wakes it and goes no further', () => {
  for (const overlay of ['ambient', 'dim']) {
    const p = page([true]);
    const ev = event();
    p.handlers[overlay].click.fn(ev);
    assert.deepEqual(p.woke, [1000]);
    assert.ok(ev.prevented && ev.stopped);
  }
});

test('a click or double click straight after the waking click is dropped', () => {
  const p = page([true]);
  const guard = p.handlers.document.click;
  assert.equal(guard.opts.capture, true, 'checked before any tile handler sees it');
  p.handlers.ambient.click.fn(event());
  for (const type of ['click', 'dblclick']) {
    p.now.t = 1300;
    const ev = event();
    p.handlers.document[type].fn(ev);
    assert.ok(ev.prevented && ev.stoppedNow, type);
  }
});

test('the next deliberate click works normally', () => {
  const p = page([true]);
  p.handlers.dim.click.fn(event());
  p.now.t = 1400;
  const ev = event();
  p.handlers.document.click.fn(ev);
  assert.ok(!ev.prevented && !ev.stoppedNow);
});

test('clicks are never dropped when nothing was asleep', () => {
  const p = page([]);
  const ev = event();
  p.handlers.document.click.fn(ev);
  assert.ok(!ev.prevented && !ev.stoppedNow);
  p.handlers.ambient.click.fn(event());   // overlay already gone: wake() finds nothing
  const after = event();
  p.handlers.document.click.fn(after);
  assert.ok(!after.prevented && !after.stoppedNow);
});

test('moving the mouse still only resets the idle clock', () => {
  assert.match(app, /addEventListener\('mousemove', \(\) => \{ lastInput = Date\.now\(\); \}, \{ passive: true \}\);/);
  assert.doesNotMatch(code, /mousemove|pointermove/);
});
