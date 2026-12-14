const test = require('node:test');
const assert = require('node:assert/strict');
const YT = require('../../gamenow/web/youtube.js');

test('setupChoices puts Set up VacuumTube first with Open in browser and Back', () => {
  const choices = YT.setupChoices();
  assert.deepEqual(choices.map((c) => c.id), ['setup', 'browser', 'back']);
  assert.equal(choices[0].label, 'Set up VacuumTube');
});

test('failureTitle and failureMessage explain each reason without embedding paths', () => {
  for (const reason of ['unset', 'missing', 'not_file', 'remote', 'wrong_exe', 'early_exit', 'timeout', 'launch_failed']) {
    const title = YT.failureTitle(reason);
    const msg = YT.failureMessage(reason);
    assert.ok(title.length > 0);
    assert.ok(msg.length > 0);
    assert.equal(msg.includes(':\\'), false);
  }
  assert.equal(YT.failureTitle('early_exit'), 'VacuumTube did not start');
  assert.equal(YT.failureTitle('unset'), 'VacuumTube is not set up');
});

test('playerEntries marks current mode, reflects pathStatus, and gates auto-detect', () => {
  const unset = YT.playerEntries({ player: 'edge_tv', pathStatus: 'unset', detected: false });
  assert.equal(unset[0].value, 'Selected');
  assert.equal(unset.find((e) => e.id === 'action:youtube-vacuumtube-browse').value, 'Not set');
  assert.equal(unset.some((e) => e.id === 'action:youtube-vacuumtube-detect'), false);
  assert.equal(unset.at(-1).label, 'Close');

  const detected = YT.playerEntries({ player: 'vacuumtube', pathStatus: 'missing', detected: true });
  assert.equal(detected[2].value, 'Selected');
  assert.equal(detected.find((e) => e.id === 'action:youtube-vacuumtube-browse').value, 'Missing — choose again');
  assert.equal(detected.some((e) => e.id === 'action:youtube-vacuumtube-detect'), true);

  const ready = YT.playerEntries({ player: 'vacuumtube', pathStatus: 'ok', detected: true });
  assert.equal(ready.find((e) => e.id === 'action:youtube-vacuumtube-browse').value, 'VacuumTube.exe ready');
  assert.equal(ready.some((e) => e.id === 'action:youtube-vacuumtube-detect'), false);
  assert.match(YT.playerNote({ player: 'vacuumtube' }), /Fullscreen/);
});
