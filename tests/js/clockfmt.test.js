const test = require('node:test');
const assert = require('node:assert/strict');
const clock = require('../../gamenow/web/clockfmt.js');

// Wednesday 16 December 2026, 7:05 in the evening and five past midnight (local time).
const evening = new Date(2026, 11, 16, 19, 5);
const midnight = new Date(2026, 11, 16, 0, 5);

test('clock: defaults and bad values', () => {
  assert.deepEqual(clock.prefs(undefined), { format: 'auto', date: 'off', size: 'normal' });
  assert.deepEqual(clock.prefs({ format: '24', date: 'always', size: 'huge' }), { format: '24', date: 'off', size: 'normal' });
  assert.deepEqual(clock.prefs('large'), clock.DEFAULTS);
});

test('clock: automatic keeps the display language hour style', () => {
  assert.equal(clock.timeText(evening, {}, 'en-US'), '7:05 PM');
  assert.equal(clock.timeText(evening, {}, 'en-GB'), '19:05');
});

test('clock: 12-hour and 24-hour override the language', () => {
  assert.equal(clock.timeText(evening, { format: '12' }, 'en-GB'), '7:05 pm');
  assert.equal(clock.timeText(midnight, { format: '12' }, 'en-GB'), '12:05 am');
  assert.equal(clock.timeText(evening, { format: '24' }, 'en-US'), '19:05');
  assert.equal(clock.timeText(midnight, { format: '24' }, 'en-US'), '00:05');
});

test('clock: the date is off, the day, or the day and date', () => {
  assert.deepEqual(clock.parts(evening, { format: '24' }, 'en-US'), { time: '19:05', date: '' });
  assert.equal(clock.dateText(evening, { date: 'day' }, 'en-US'), 'Wed');
  assert.equal(clock.dateText(evening, { date: 'date' }, 'en-US'), 'Wed, Dec 16');
  assert.equal(clock.dateText(evening, { date: 'date' }, 'en-GB'), 'Wed 16 Dec');
});
