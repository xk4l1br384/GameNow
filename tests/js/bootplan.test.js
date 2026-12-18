const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { plan, afterPlayed, INTRO_SRC } = require('../../gamenow/web/bootplan.js');

const s = JSON.stringify;

test('a first start, with nothing stored, plays the intro video', () => {
  assert.deepEqual(plan(null, null), { intro: true, normal: 'intro', video: '' });
});

test('a build from before the intro (boot stored, intro not) plays it once', () => {
  assert.equal(plan(s({ mode: 'intro' }), null).intro, true);
  assert.equal(plan(s({ mode: 'off' }), null).intro, true);
});

test('the intro plays for first and always, not for no', () => {
  assert.equal(plan(null, s('first')).intro, true);
  assert.equal(plan(null, s('always')).intro, true);
  assert.equal(plan(null, s('no')).intro, false);
});

test('a damaged or unknown stored intro value does not play it', () => {
  assert.equal(plan(null, '{oops').intro, false);
  assert.equal(plan(null, s('sometimes')).intro, false);
});

test('when the intro does not play, the Startup animation decides as before', () => {
  assert.deepEqual(plan(s({ mode: 'off' }), s('no')), { intro: false, normal: 'off', video: '' });
  assert.deepEqual(plan(s({ mode: 'intro' }), s('no')), { intro: false, normal: 'intro', video: '' });
  assert.deepEqual(plan(s({ mode: 'video', video: 'file:///C:/x/boot.mp4' }), s('no')),
    { intro: false, normal: 'video', video: 'file:///C:/x/boot.mp4' });
  // A video mode without a video was never shown (as before this change).
  assert.equal(plan(s({ mode: 'video' }), s('no')).normal, 'off');
  assert.equal(plan('{bad', s('no')).normal, 'intro');
  assert.equal(plan(s({ mode: 'spin' }), s('no')).normal, 'intro');
});

test('after the intro has played, the stored answer stops it, unless it is every start', () => {
  assert.equal(afterPlayed('first'), 'no');
  assert.equal(afterPlayed('always'), 'always');
});

test('the intro file is bundled next to the page, and both pages load the plan first', () => {
  const web = path.join(__dirname, '../../gamenow/web');
  assert.ok(fs.statSync(path.join(web, INTRO_SRC)).size > 0);
  for (const page of ['index.html', 'preview.html']) {
    const html = fs.readFileSync(path.join(web, page), 'utf8');
    const plan = html.indexOf('<script src="bootplan.js">');
    assert.ok(plan > 0, page);
    assert.ok(plan < html.indexOf('<script src="app.js">'), page);
    assert.match(html, /<video id="bootVideo"/);
  }
});
