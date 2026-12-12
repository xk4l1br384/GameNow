const test = require('node:test');
const assert = require('node:assert/strict');
const { label, detail, stampTime } = require('../../gamenow/web/buildinfo.js');

const ci = { dev: false, number: 142, commit: 'b2d7d26', time: '2026-12-12T15:40:00Z' };

test('a packaged build shows its number and its own build time in local time with the zone', () => {
  assert.equal(label(ci, 'en-US', 'America/New_York'), 'Build 142 · Dec 12, 2026, 10:40 AM EST');
  assert.equal(label(ci, 'en-GB', 'UTC'), 'Build 142 · 12 Dec 2026, 15:40 UTC');
  assert.equal(detail(ci), 'Commit b2d7d26');
});

test('the label depends only on the stamp, not on the clock', () => {
  const RealDate = Date;
  const first = label(ci, 'en-US', 'UTC');
  global.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [0])); } static now() { return 0; } };
  try { assert.equal(label(ci, 'en-US', 'UTC'), first); } finally { global.Date = RealDate; }
});

test('missing parts are left out, never made up', () => {
  assert.equal(label({ dev: false, number: 142, commit: 'b2d7d26', time: null }, 'en-US', 'UTC'), 'Build 142');
  assert.equal(label({ dev: false, number: null, commit: 'b2d7d26', time: null }, 'en-US', 'UTC'), 'Build b2d7d26');
  assert.equal(label({ dev: true, number: null, commit: null, time: null }, 'en-US', 'UTC'), 'Development build');
  assert.equal(label({ dev: false, number: null, commit: null, time: null }, 'en-US', 'UTC'), 'Build details unavailable');
});

test('malformed stamps are handled without errors', () => {
  for (const bad of [undefined, null, 'x', 5, []]) assert.equal(typeof label(bad), 'string');
  assert.equal(label({ number: -1, commit: 'ZZZ', time: 'yesterday' }, 'en-US', 'UTC'), 'Build details unavailable');
  assert.equal(label({ number: '142', commit: null, time: '2026-02-30T99:00:00Z' }, 'en-US', 'UTC'), 'Build details unavailable');
  assert.equal(stampTime('2026-12-12T15:40:00+01:00'), '');
  assert.equal(stampTime(12345), '');
  assert.equal(detail({ commit: '../etc' }), '');
  assert.equal(label(undefined), '');
});
