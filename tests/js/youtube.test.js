const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const YT = require('../../gamenow/web/youtube.js');

const appSource = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
const mockSource = fs.readFileSync(require.resolve('../../gamenow/web/mock.js'), 'utf8');

function buildAppHarness(activateImpl, initialData) {
  const ytStart = appSource.indexOf('  function closeYoutubeReturn(origin)');
  const ytEnd = appSource.indexOf('  function openAdd()', ytStart);
  assert.ok(ytStart >= 0 && ytEnd > ytStart, 'locate production YouTube modal functions in app.js');
  const optStart = appSource.indexOf('  const CATEGORY_LABELS =');
  const optEnd = appSource.indexOf('  function openOptions(e)', optStart);
  assert.ok(optStart >= 0 && optEnd > optStart, 'locate production optionEntries in app.js');
  const closeStart = appSource.indexOf('  function closeModal()');
  const closeEnd = appSource.indexOf('  function button(label', closeStart);
  assert.ok(closeStart >= 0 && closeEnd > closeStart, 'locate production closeModal in app.js');

  const keyMapStart = appSource.indexOf('  const KEY_MAP = {');
  const keyMapEnd = appSource.indexOf('  let data = null;', keyMapStart);
  assert.ok(keyMapStart >= 0 && keyMapEnd > keyMapStart, 'locate production KEY_MAP in app.js');
  const handleStart = appSource.indexOf('  function handle(name)');
  const handleEnd = appSource.indexOf('  function pressed()', handleStart);
  assert.ok(handleStart >= 0 && handleEnd > handleStart, 'locate production handle in app.js');
  const handleModalStart = appSource.indexOf('  function handleModal(name)');
  const handleModalEnd = appSource.indexOf('  function modalButtonCount()', handleModalStart);
  assert.ok(handleModalStart >= 0 && handleModalEnd > handleModalStart, 'locate production handleModal in app.js');
  const keydownStart = appSource.indexOf("  document.addEventListener('keydown', (ev) => {");
  const keydownEnd = appSource.indexOf('  // --- Escape:', keydownStart);
  assert.ok(keydownStart >= 0 && keydownEnd > keydownStart, 'locate production keydown listener in app.js');

  const slice = [
    appSource.slice(keyMapStart, keyMapEnd),
    appSource.slice(handleStart, handleEnd),
    appSource.slice(ytStart, ytEnd),
    appSource.slice(optStart, optEnd),
    appSource.slice(closeStart, closeEnd),
    appSource.slice(handleModalStart, handleModalEnd),
    appSource.slice(keydownStart, keydownEnd),
    'this._api = { openYoutubeSetup, handleYoutubeSetup, renderYoutubeSetup, openYoutubePlayer, handleYoutubePlayer, renderYoutubePlayer, restored, closeModal, optionEntries, getModal: () => modal, setModal: (m) => { modal = m; }, getState: () => st };',
  ].join('\n');

  const calls = [];
  const toasts = [];
  const focused = [];
  const listeners = {};
  let loadCount = 0;
  let renderCount = 0;
  let modalHidden = true;

  const ctx = {
    YOUTUBE: YT,
    modal: null,
    coveredName: null,
    splashName: null,
    appMovePending: false,
    data: initialData || { items: { apps: [{ id: 'stock-youtube', kind: 'tile', category: 'video', padMode: 'off', padModeLocked: true }] } },
    st: { section: 'home', index: 0 },
    wake: () => false,
    sound: () => {},
    form: () => null,
    document: {
      addEventListener: (type, fn) => {
        (listeners[type] ||= []).push(fn);
      },
    },
    esc: (s) => String(s ?? ''),
    $: () => ({ classList: { add: () => { modalHidden = true; }, remove: () => { modalHidden = false; } } }),
    splash: () => {},
    renderModal: () => { modalHidden = false; },
    render: () => { renderCount++; },
    toast: (m) => { toasts.push(m); },
    focusItem: (id) => { focused.push(id); return { section: 'home', focused: id }; },
    load: () => { loadCount++; return Promise.resolve(); },
    bridge: () => ({
      activate: (id) => {
        calls.push(id);
        return activateImpl ? activateImpl(id) : Promise.resolve({ refresh: false });
      },
    }),
  };
  vm.runInNewContext(slice, ctx);
  return {
    ...ctx._api,
    calls,
    toasts,
    focused,
    dispatchKeydown: (ev) => {
      for (const fn of listeners.keydown || []) fn(ev);
    },
    stats: () => ({ loadCount, renderCount, modalHidden }),
  };
}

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
  assert.match(YT.playerNote({ player: 'vacuumtube' }), /YouTube tile/);
  assert.match(YT.playerNote({ player: 'vacuumtube' }), /already-open windows to fullscreen/);
  assert.match(YT.playerNote({ player: 'vacuumtube' }), /Fullscreen inside VacuumTube settings/);
});

test('app.js youtubesetup modal navigates, dismisses recovery on Back, and dispatches attempt-scoped browser open', async () => {
  const h = buildAppHarness((id) => {
    if (id === 'action:youtube-open-browser:7') return Promise.resolve({ refresh: false });
    return Promise.resolve({ refresh: false });
  });
  h.openYoutubeSetup({ id: 'recent:stock-youtube', reason: 'missing', attempt: 7 });
  assert.equal(h.getModal().kind, 'youtubesetup');
  assert.equal(h.getModal().choice, 0);
  // Down to Open in browser, press A -> sends attempt 7 without redundant dismiss.
  h.handleYoutubeSetup('down');
  assert.equal(h.getModal().choice, 1);
  await h.handleYoutubeSetup('a');
  assert.deepEqual(h.calls, ['action:youtube-open-browser:7']);
  assert.equal(h.getModal(), null);

  // Opening again and pressing B sends attempt-scoped dismiss and restores focus to origin.
  h.calls.length = 0;
  h.focused.length = 0;
  h.openYoutubeSetup({ id: 'recent:stock-youtube', reason: 'unset', attempt: 8 });
  h.handleYoutubeSetup('b');
  assert.deepEqual(h.calls, ['action:youtube-recovery-dismiss:8']);
  assert.deepEqual(h.focused, ['recent:stock-youtube']);
  assert.equal(h.getModal(), null);
});

test('app.js ignores stale delayed async YouTube setup responses and closes modal on restored', async () => {
  let resolveSetup;
  const h = buildAppHarness((id) => {
    if (id === 'action:youtubetv') return new Promise((r) => { resolveSetup = r; });
    return Promise.resolve({ refresh: false });
  });
  h.openYoutubeSetup({ id: 'stock-youtube', reason: 'unset', attempt: 3 });
  const pending = h.handleYoutubeSetup('a');
  // Late app success / restored closes the recovery modal before setup resolves.
  await h.restored('recent:stock-youtube');
  assert.equal(h.getModal(), null);
  assert.deepEqual(h.focused, ['recent:stock-youtube']);
  // Resolving the stale setup response must NOT reopen the modal.
  resolveSetup({ open: 'youtubeplayer', player: 'vacuumtube', pathStatus: 'unset' });
  await pending;
  assert.equal(h.getModal(), null);
});

test('app.js optionEntries hides inert padmode cycle when padModeLocked is true', () => {
  const h = buildAppHarness(null, {
    items: {
      apps: [
        { id: 'stock-youtube', kind: 'tile', category: 'video', padMode: 'off', padModeLocked: true },
        { id: 'other-app', kind: 'tile', category: 'app', padMode: 'mouse', padModeLocked: false },
      ],
    },
  });
  h.setModal({ kind: 'options', id: 'stock-youtube', movable: false, removable: false, choice: 0 });
  assert.equal(h.optionEntries().some((e) => e.act === 'padmode'), false);
  h.setModal({ kind: 'options', id: 'other-app', movable: false, removable: false, choice: 0 });
  assert.equal(h.optionEntries().some((e) => e.act === 'padmode'), true);
});

test('mock.js preview fixture exposes YouTube setting and handles player actions', async () => {
  const win = {};
  vm.runInNewContext(mockSource, { window: win, URLSearchParams, location: { search: '' }, setTimeout() {} });
  const api = win.pywebview.api;
  const st0 = await api.state();
  const card0 = st0.items.settings.find((c) => c.id === 'action:youtubetv');
  assert.ok(card0);
  assert.equal(card0.subtitle, 'TV interface');
  const opened = await api.activate('action:youtubetv');
  assert.equal(opened.open, 'youtubeplayer');
  const vt = await api.activate('action:youtube-player:vacuumtube');
  assert.equal(vt.player, 'vacuumtube');
  const browsed = await api.activate('action:youtube-vacuumtube-browse');
  assert.equal(browsed.pathStatus, 'ok');
  const st1 = await api.state();
  assert.equal(st1.items.settings.find((c) => c.id === 'action:youtubetv').subtitle, 'VacuumTube');
});

test('app.js handles Escape keyboard route, picker cancel, and real nav.js focusOn after shelf reorder', async () => {
  const nav = require('../../gamenow/web/nav.js');
  // Picker cancellation calls action:youtube-vacuumtube-browse and keeps youtubeplayer open without error.
  const h = buildAppHarness((id) => {
    if (id === 'action:youtube-vacuumtube-browse') {
      return Promise.resolve({ open: 'youtubeplayer', player: 'vacuumtube', pathStatus: 'unset', cancelled: true, refresh: false });
    }
    return Promise.resolve({ refresh: false });
  });
  h.openYoutubePlayer({ player: 'vacuumtube', pathStatus: 'unset', detected: false }, 'recent:stock-youtube');
  h.handleYoutubePlayer('down');
  h.handleYoutubePlayer('down');
  h.handleYoutubePlayer('down'); // Choose VacuumTube.exe
  await h.handleYoutubePlayer('a');
  assert.deepEqual(h.calls, ['action:youtube-vacuumtube-browse']);
  assert.equal(h.getModal().kind, 'youtubeplayer');
  assert.equal(h.getModal().error, '');
  assert.equal(h.getModal().info.cancelled, true);

  // Real Escape keydown event flows through app.js keydown -> KEY_MAP ('Escape' -> 'b')
  // -> handle('b') -> handleModal('b') -> handleYoutubeSetup('b') -> attempt-scoped dismiss & focus restore.
  h.calls.length = 0;
  h.focused.length = 0;
  h.openYoutubeSetup({ id: 'recent:stock-youtube', reason: 'early_exit', attempt: 11 });
  let prevented = false;
  h.dispatchKeydown({ key: 'Escape', target: { tagName: 'BODY' }, preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);
  assert.deepEqual(h.calls, ['action:youtube-recovery-dismiss:11']);
  assert.deepEqual(h.focused, ['recent:stock-youtube']);
  assert.equal(h.getModal(), null);

  // Real nav.js focusOn locates recent:stock-youtube after Jump Back In reorder.
  const shelves = [
    { id: 'jump', items: [{ id: 'recent:other' }, { id: 'recent:stock-youtube' }] },
    { id: 'video', items: [{ id: 'stock-youtube' }] },
  ];
  const items = { recent: [{ id: 'recent:other' }, { id: 'recent:stock-youtube' }], apps: [{ id: 'stock-youtube' }] };
  const nextState = nav.focusOn({ section: 'home', zone: 'row', shelf: 0, index: 0, moving: false }, items, 'recent:stock-youtube', shelves);
  assert.equal(nextState.shelf, 0);
  assert.equal(nextState.index, 1);
});
