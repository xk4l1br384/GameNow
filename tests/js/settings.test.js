const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const start = app.indexOf('  const SETTING_GROUPS = [');
const end = app.indexOf('  // Home shelves', start);
assert.ok(start >= 0 && end > start, 'locate the production Settings grouping');
const groupSettings = vm.runInNewContext(app.slice(start, end) + '\ngroupSettings');

test('Settings puts both updater controls first, with or without an offer', () => {
  for (const subtitle of ['Up to date', 'New update available']) {
    const rows = groupSettings([
      { id: 'action:theme' }, { id: 'action:startup' },
      { id: 'action:update-channel' }, { id: 'action:update-check', subtitle },
    ]);
    assert.deepEqual(Array.from(rows, row => row.id), [
      'action:update-check', 'action:update-channel', 'action:theme', 'action:startup',
    ]);
    assert.equal(rows[0].subtitle, subtitle);
    assert.equal(rows[1].group, 'Updates');
  }
});

test('Settings puts the older update row first without adding unavailable controls', () => {
  const rows = groupSettings([{ id: 'action:theme' }, { id: 'action:update' }]);
  assert.deepEqual(Array.from(rows, row => row.id), ['action:update', 'action:theme']);
  const noUpdater = groupSettings([{ id: 'action:theme' }]);
  assert.deepEqual(Array.from(noUpdater, row => row.group), ['Appearance']);
});
