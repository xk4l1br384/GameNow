// The start screen's intro video (D-92): the production code from app.js, run against small
// stand-ins for the page, the video element, local storage, timers and the Python bridge.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const bootplan = require('../../gamenow/web/bootplan.js');

const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const start = app.indexOf('  // --- startup animation');
const end = app.indexOf('  let steamPollBusy', start);
assert.ok(start >= 0 && end > start, 'locate the production start-screen code');
const code = app.slice(start, end) +
  '\nglobalThis.__boot = { bootReady, skipBoot, get kind() { return bootKind; }, get booting() { return booting; } };';

function classes() {
  const set = new Set();
  return { add: (c) => set.add(c), remove: (c) => set.delete(c), contains: (c) => set.has(c), set };
}

// play: 'ok' (plays), 'blocked' (refused with sound, plays muted), 'fail' (refused either way).
function page({ store = {}, play = 'ok' } = {}) {
  const clock = { t: 1000 };
  const timers = [];
  const calls = [];
  const video = {
    hidden: true, muted: false, duration: 10, src: '', paused: true, plays: [],
    play() {
      this.plays.push({ src: this.src, muted: this.muted });
      if (play === 'ok' || (play === 'blocked' && this.muted)) { this.paused = false; return Promise.resolve(); }
      return Promise.reject(new Error('NotAllowedError'));
    },
    pause() { this.paused = true; },
    removeAttribute(name) { if (name === 'src') this.src = ''; },
  };
  const boot = { classList: classes() };
  boot.classList.add('hidden');
  const local = { ...store };
  const ctx = {
    $: (id) => ({ boot, bootVideo: video })[id],
    Date: { now: () => clock.t },
    Number,
    setTimeout: (fn, ms) => { const t = { at: clock.t + ms, fn, live: true }; timers.push(t); return t; },
    clearTimeout: (t) => { if (t) t.live = false; },
    localStorage: { getItem: (k) => (k in local ? local[k] : null), setItem: (k, v) => { local[k] = String(v); } },
    window: { GN_BOOTPLAN: bootplan },
    bridge: () => ({ activate: (id) => { calls.push(id); return Promise.resolve({}); } }),
    data: null,
  };
  vm.runInNewContext(code, ctx);
  const run = async (ms) => {
    await Promise.resolve(); await Promise.resolve(); await Promise.resolve();
    clock.t += ms;
    for (;;) {
      const due = timers.filter(t => t.live && t.at <= clock.t).sort((a, b) => a.at - b.at)[0];
      if (!due) break;
      due.live = false;
      due.fn();
      await Promise.resolve();
    }
  };
  const ready = (intro = 'first') => { ctx.data = { intro }; ctx.__boot.bootReady(); };
  return { ctx, boot, video, local, calls, run, ready, api: ctx.__boot };
}

test('first start: the intro plays with sound and is marked as played when it ends', async () => {
  const p = page();
  assert.equal(p.api.kind, 'introvideo');
  assert.equal(p.boot.classList.contains('hidden'), false);
  assert.equal(p.video.src, 'intro.mp4');
  assert.deepEqual(p.video.plays, [{ src: 'intro.mp4', muted: false }]);
  p.video.onplaying();
  p.ready('first');
  await p.run(3000);
  assert.equal(p.api.booting, true, 'the library being ready does not cut the video short');
  p.video.onended();
  assert.equal(p.api.booting, false);
  assert.ok(p.boot.classList.contains('done'));
  assert.deepEqual(p.calls, ['action:intro-seen']);
  assert.equal(p.local['gn.intro'], '"no"', 'a quick quit does not play it again');
});

test('a button skips it; Every start is not reported as seen', async () => {
  const p = page({ store: { 'gn.intro': '"always"', 'gn.boot': '{"mode":"off"}' } });
  assert.equal(p.api.kind, 'introvideo');
  p.video.onplaying();
  p.ready('always');
  assert.equal(p.api.skipBoot(), true);
  assert.equal(p.api.booting, false);
  assert.equal(p.video.paused, true);
  assert.deepEqual(p.calls, []);
});

test('seen and Startup animation off: nothing is shown', () => {
  const p = page({ store: { 'gn.intro': '"no"', 'gn.boot': '{"mode":"off"}' } });
  assert.equal(p.api.booting, false);
  assert.ok(p.boot.classList.contains('hidden'));
  assert.deepEqual(p.video.plays, []);
});

test('a skip while the library loads stops the video and shows the logo until it is there', async () => {
  const p = page();
  p.video.onplaying();
  assert.equal(p.api.skipBoot(), true);
  assert.equal(p.api.booting, true);
  assert.equal(p.video.hidden, true);
  assert.equal(p.video.paused, true);
  assert.equal(p.boot.classList.contains('video'), false);
  await p.run(7000);   // no fallback video starts after the skip
  assert.equal(p.video.plays.length, 1);
  p.ready('first');
  await p.run(0);
  assert.equal(p.api.booting, false);
  assert.deepEqual(p.calls, ['action:intro-seen']);
});

test('an intro that cannot play falls back to the logo, and is not marked as seen', async () => {
  const p = page({ play: 'fail' });
  await p.run(0);
  assert.equal(p.api.kind, 'intro');
  assert.equal(p.video.hidden, true);
  p.ready('first');
  await p.run(1800);
  assert.equal(p.api.booting, false);
  assert.deepEqual(p.calls, []);
});

test('a decode error falls back to the user\'s boot.mp4 when that is their animation', async () => {
  const p = page({ store: { 'gn.boot': '{"mode":"video","video":"file:///C:/g/boot.mp4"}' } });
  p.video.onerror();
  assert.equal(p.api.kind, 'video');
  assert.equal(p.video.src, 'file:///C:/g/boot.mp4');
  p.ready('first');
  p.video.onended();
  assert.equal(p.api.booting, false);
  assert.deepEqual(p.calls, []);
});

test('blocked sound: it plays muted rather than not at all', async () => {
  const p = page({ play: 'blocked' });
  await p.run(0);
  assert.deepEqual(p.video.plays.map(x => x.muted), [false, true]);
  assert.equal(p.api.kind, 'introvideo');
});

test('a video that never starts gives way to the logo after a few seconds', async () => {
  const p = page();
  p.ready('first');
  await p.run(6000);
  assert.equal(p.api.kind, 'intro');
  await p.run(1800);
  assert.equal(p.api.booting, false);
  assert.deepEqual(p.calls, []);
});

test('a video that runs long past its length is ended', async () => {
  const p = page();
  p.video.onplaying();
  p.ready('first');
  await p.run(13000);
  assert.equal(p.api.booting, false);
  assert.deepEqual(p.calls, ['action:intro-seen']);
});
