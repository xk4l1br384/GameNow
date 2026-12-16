const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const TR = require('../../gamenow/web/inputtrace.js');

const nextTask = () => new Promise((resolve) => setTimeout(resolve, 0));

test('makePageId produces an 8-character lowercase hex identifier', () => {
  const id = TR.makePageId();
  assert.match(id, /^[0-9a-f]{8}$/);
  assert.equal(TR.makePageId(() => 0), '00000000');
  assert.equal(TR.makePageId(() => 0.9999), 'ffffffff');
});

test('isAllowedKey strictly allowlists navigation keys and rejects typed text', () => {
  for (const ok of ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Tab', 'Backspace',
    'Escape', 'Enter', 'Home', 'PageUp', 'PageDown', 'BrowserBack', 'GoBack']) {
    assert.equal(TR.isAllowedKey(ok), true, ok);
  }
  for (const bad of ['a', 'Z', '0', ' ', '@', '/', 'x', 'y', 'Shift', 'Control', '']) {
    assert.equal(TR.isAllowedKey(bad), false, bad);
  }
});

test('isEditableTarget blocks inputs, textareas, selects and contentEditable', () => {
  assert.equal(TR.isEditableTarget('INPUT', false), true);
  assert.equal(TR.isEditableTarget('textarea', false), true);
  assert.equal(TR.isEditableTarget('SELECT', false), true);
  assert.equal(TR.isEditableTarget('DIV', true), true);
  assert.equal(TR.isEditableTarget('BUTTON', false), false);
});

test('classifyTarget emits fixed structural labels only (never text or coordinates)', () => {
  assert.equal(TR.classifyTarget({ railSection: 'home' }), 'rail:home');
  assert.equal(TR.classifyTarget({ railSection: 'utilities' }), 'rail:utilities');
  assert.equal(TR.classifyTarget({ railSection: 'evil:injected' }), 'other');
  assert.equal(TR.classifyTarget({ id: 'heroPlay' }), 'hero:play');
  assert.equal(TR.classifyTarget({ id: 'heroAlt' }), 'hero:alt');
  assert.equal(TR.classifyTarget({ inTools: true }), 'tools');
  assert.equal(TR.classifyTarget({ inModal: true }), 'modal');
  assert.equal(TR.classifyTarget({ inSettingsRow: true }), 'settings_row');
  assert.equal(TR.classifyTarget({ inCard: true }), 'card');
  assert.equal(TR.classifyTarget({}), 'other');
  assert.equal(TR.classifyTarget(null), 'other');
});

test('afterDispatch runs after the current event, not in a microtask', async () => {
  const order = [];
  TR.afterDispatch(() => order.push('trace'));
  await Promise.resolve();
  order.push('page handler');
  await nextTask();
  assert.deepEqual(order, ['page handler', 'trace']);
  let ran = false;
  TR.afterDispatch(() => { ran = true; }, (cb) => cb());
  assert.equal(ran, true);
});

test('pointerEventKind maps each mouse button to exactly one event (no double counting)', () => {
  assert.equal(TR.pointerEventKind('click', 0), 'click');
  assert.equal(TR.pointerEventKind('mousedown', 0), null);
  assert.equal(TR.pointerEventKind('auxclick', 0), null);

  assert.equal(TR.pointerEventKind('auxclick', 1), 'auxclick');
  assert.equal(TR.pointerEventKind('auxclick', 2), 'auxclick');
  assert.equal(TR.pointerEventKind('mousedown', 2), null);

  assert.equal(TR.pointerEventKind('mousedown', 3), 'mousedown_aux');
  assert.equal(TR.pointerEventKind('mousedown', 4), 'mousedown_aux');
  assert.equal(TR.pointerEventKind('auxclick', 3), null);
  assert.equal(TR.pointerEventKind('click', 3), null);
});

test('makeClockAlign, makeKeyEvent, makePointerEvent and makePadEvent record aligned transitions', () => {
  const cfg = { active: true, sessionId: 'a1b2c3d4', armedEpochMs: 1700000000000 };
  const pageId = '1234abcd';

  const align = TR.makeClockAlign(cfg.sessionId, pageId, 512.34, 1700000000125, cfg.armedEpochMs, 'utilities');
  assert.deepEqual(align, {
    kind: 'clock_align',
    session_id: 'a1b2c3d4',
    page_id: '1234abcd',
    page_perf_ms: 512.3,
    page_epoch_ms: 1700000000125,
    armed_epoch_ms: 1700000000000,
    offset_ms: 125,
    section: 'utilities',
  });

  const shiftTab = TR.makeKeyEvent(
    cfg, pageId, 600.0, 1700000000210,
    { key: 'Tab', shiftKey: true, ctrlKey: false, altKey: false, repeat: false },
    'lb',
    { section: 'utilities', zone: 'row', index: 0 },
    { section: 'media', zone: 'row', index: 0 },
  );
  assert.equal(shiftTab.key, 'Tab');
  assert.equal(shiftTab.shift, true);
  assert.equal(shiftTab.repeat, false);
  assert.equal(shiftTab.nav_cmd, 'lb');
  assert.equal(shiftTab.nav_changed, true);

  // Character keys are dropped even if passed directly.
  assert.equal(TR.makeKeyEvent(
    cfg, pageId, 605.0, 1700000000215,
    { key: 's', shiftKey: false, ctrlKey: false, altKey: false, repeat: false },
    null,
    { section: 'utilities', zone: 'row', index: 0 },
    { section: 'utilities', zone: 'row', index: 0 },
  ), null);

  const homeClick = TR.makePointerEvent(
    cfg, pageId, 700.0, 1700000000310, 'click', 0,
    { railSection: 'home' },
    { section: 'utilities', zone: 'row', index: 0 },
    { section: 'home', zone: 'rail', index: 0 },
  );
  assert.equal(homeClick.target, 'rail:home');
  assert.equal(homeClick.section_before, 'utilities');
  assert.equal(homeClick.section_after, 'home');
  assert.equal(homeClick.nav_changed, true);

  const pad = TR.makePadEvent(
    cfg, pageId, 750.0, 1700000000360, 'down',
    { section: 'settings', zone: 'row', index: 0, shelf: 0 },
    { section: 'settings', zone: 'row', index: 1, shelf: 0 },
  );
  assert.equal(pad.cmd, 'down');
  assert.equal(pad.index_before, 0);
  assert.equal(pad.index_after, 1);
  assert.equal(pad.nav_changed, true);

  const lc = TR.makeLifecycleEvent(cfg, pageId, 800.0, 1700000000410, 'blur', 'settings');
  assert.equal(lc.event, 'blur');
  assert.equal(lc.page_id, pageId);
});

test('production app.js trace hooks stay silent when disarmed and emit valid events when armed', async () => {
  const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
  const a1 = app.indexOf('  // --- opt-in input diagnostic trace');
  const a2 = app.indexOf('  // Any input wakes a dimmed screen', a1);
  const b1 = app.indexOf('  // Keyboard: arrows, Enter, Escape');
  const b2 = app.indexOf('  // --- Escape: tap for the Control Centre', b1);
  assert.ok(a1 >= 0 && a2 > a1 && b1 >= 0 && b2 > b1, 'locate production trace hooks in app.js');

  const sent = [];
  const docHandlers = {};
  const winHandlers = {};
  const ctx = {
    window: {
      GN_INPUT_TRACE: TR,
      pywebview: { api: { activate: (id) => { sent.push(id); return Promise.resolve({ refresh: false }); } } },
      addEventListener: (t, fn) => { winHandlers[t] = fn; },
    },
    document: {
      hidden: false,
      addEventListener: (t, fn) => { docHandlers[t] = fn; },
    },
    bridge: () => ctx.window.pywebview.api,
    performance: { now: () => 250.0 },
    Date: { now: () => 1700000000250 },
    Promise,
    st: { section: 'utilities', zone: 'row', index: 0, shelf: 0 },
    modal: null,
    data: { inputTrace: { enabled: true, active: false } },
    coveredName: null,
    KEY_MAP: { ArrowDown: 'down', Home: 'view', Backspace: 'b' },
    wake: () => false,
    handle: (cmd) => {
      if (cmd === 'lb') ctx.st = { ...ctx.st, section: 'media' };
      else if (cmd === 'down') ctx.st = { ...ctx.st, index: ctx.st.index + 1 };
    },
    handleModal: () => {},
    handleOsk: () => {},
    closeModal: () => {},
    submitForm: () => {},
    form: () => null,
    setFieldValue: () => {},
    renderModal: () => {},
    escapeDown: () => {},
    openSearch: () => {},
    toast: () => {},
    load: () => {},
  };
  vm.runInNewContext(app.slice(a1, a2) + '\n' + app.slice(b1, b2) + '\nthis.__apply = applyInputTrace; this.__onInput = onInput;', ctx);

  // Disarmed: neither controller nor keyboard nor pointer sends any trace event.
  ctx.__onInput('down');
  docHandlers.keydown({ key: 'ArrowDown', shiftKey: false, ctrlKey: false, altKey: false, repeat: false, target: {}, preventDefault: () => {} });
  assert.equal(sent.length, 0);

  // Arm session: clock_align + page_load sent immediately.
  ctx.__apply({ active: true, sessionId: 'a1b2c3d4', armedEpochMs: 1700000000000 });
  assert.equal(sent.length, 2);
  const firstEvents = sent.map((s) => JSON.parse(s.replace(/^action:inputtrace-web:/, '')));
  assert.deepEqual(firstEvents.map((e) => e.kind), ['clock_align', 'web_lifecycle']);

  // Typed character 'a' is never logged; Shift+Tab is logged with shift=true and nav_cmd='lb'.
  sent.length = 0;
  docHandlers.keydown({ key: 'a', shiftKey: false, ctrlKey: false, altKey: false, repeat: false, target: {}, preventDefault: () => {} });
  assert.equal(sent.length, 0);
  docHandlers.keydown({ key: 'Tab', shiftKey: true, ctrlKey: false, altKey: false, repeat: false, target: {}, preventDefault: () => {} });
  assert.equal(sent.length, 1);
  const keyEv = JSON.parse(sent[0].replace(/^action:inputtrace-web:/, ''));
  assert.equal(keyEv.kind, 'web_key');
  assert.equal(keyEv.key, 'Tab');
  assert.equal(keyEv.shift, true);
  assert.equal(keyEv.nav_cmd, 'lb');
  assert.equal(keyEv.section_before, 'utilities');
  assert.equal(keyEv.section_after, 'media');

  // Primary mousedown + click on rail:home logs exactly once (never double-counted).
  sent.length = 0;
  const fakeTabTarget = {
    id: '',
    closest: (sel) => (sel === '#rail .tab' ? { dataset: { section: 'home' } } : null),
  };
  // A real click runs queued microtasks between listeners, so the trace's capture listener
  // finishes and microtasks run before the rail's own click handler changes the section.
  // The pointer event must still report the screen after that handler.
  docHandlers.mousedown({ type: 'mousedown', button: 0, target: fakeTabTarget });
  docHandlers.click({ type: 'click', button: 0, target: fakeTabTarget });
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(sent.length, 0, 'pointer event waits until the click has been handled');
  ctx.st = { ...ctx.st, section: 'home', zone: 'rail' };
  await nextTask();
  assert.equal(sent.length, 1);
  const ptrEv = JSON.parse(sent[0].replace(/^action:inputtrace-web:/, ''));
  assert.equal(ptrEv.kind, 'web_pointer');
  assert.equal(ptrEv.target, 'rail:home');
  assert.equal(ptrEv.section_after, 'home');
  assert.equal(ptrEv.nav_changed, true);

  // Focusing an editable input immediately stops capture with editable_ui bound to the session.
  sent.length = 0;
  docHandlers.focusin({ target: { tagName: 'INPUT', isContentEditable: false } });
  assert.deepEqual(sent, ['action:inputtrace-stop:editable_ui:a1b2c3d4']);

  // Second capture on the same page still gets a fresh clock_align marker.
  sent.length = 0;
  ctx.__apply({ active: true, sessionId: 'b2c3d4e5', armedEpochMs: 1700000010000 });
  assert.equal(sent.length, 1);
  const secondAlign = JSON.parse(sent[0].replace(/^action:inputtrace-web:/, ''));
  assert.equal(secondAlign.kind, 'clock_align');
  assert.equal(secondAlign.session_id, 'b2c3d4e5');

  // Clicking an editable target stops capture and emits no web_pointer event.
  sent.length = 0;
  docHandlers.click({ type: 'click', button: 0, target: { tagName: 'INPUT', isContentEditable: false } });
  await nextTask();
  assert.deepEqual(sent, ['action:inputtrace-stop:editable_ui:b2c3d4e5']);

  // Controller input opening OSK stops capture cleanly without emitting web_pad.
  sent.length = 0;
  ctx.__apply({ active: true, sessionId: 'c3d4e5f6', armedEpochMs: 1700000020000 });
  sent.length = 0;
  const origHandle = ctx.handle;
  ctx.handle = (cmd) => {
    if (cmd === 'y') ctx.modal = { kind: 'search', osk: { field: 'search' } };
    else origHandle(cmd);
  };
  ctx.__onInput('y');
  assert.deepEqual(sent, ['action:inputtrace-stop:editable_ui:c3d4e5f6']);

  // Ctrl+Shift+F12 refuses to arm while OSK is open.
  sent.length = 0;
  let toasted = '';
  ctx.toast = (m) => { toasted = m; };
  docHandlers.keydown({ key: 'F12', ctrlKey: true, shiftKey: true, altKey: false, repeat: false, target: {}, preventDefault: () => {} });
  assert.equal(sent.length, 0);
  assert.match(toasted, /keyboard|text field/i);
  ctx.modal = null;
  ctx.handle = origHandle;

  // Window blur logs blur lifecycle event and sends a session-bound stop, even if re-armed before the promise settles.
  let releaseBlurEvent;
  const origActivate = ctx.window.pywebview.api.activate;
  ctx.window.pywebview.api.activate = (id) => {
    sent.push(id);
    if (id.startsWith('action:inputtrace-web:') && id.includes('"blur"')) {
      return new Promise((resolve) => { releaseBlurEvent = resolve; });
    }
    return Promise.resolve({ refresh: false });
  };
  ctx.__apply({ active: true, sessionId: 'd4e5f607', armedEpochMs: 1700000030000 });
  sent.length = 0;
  winHandlers.blur();
  assert.equal(sent.length, 1);
  assert.equal(JSON.parse(sent[0].replace(/^action:inputtrace-web:/, '')).event, 'blur');
  // Re-arm a new capture before the earlier blur continuation runs.
  ctx.__apply({ active: true, sessionId: 'e5f60718', armedEpochMs: 1700000040000 });
  releaseBlurEvent({ refresh: false });
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(sent.at(-1), 'action:inputtrace-stop:blur:d4e5f607');

  // Visibility hidden also binds its stop to the originating session.
  ctx.window.pywebview.api.activate = origActivate;
  sent.length = 0;
  ctx.document.hidden = true;
  docHandlers.visibilitychange();
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(sent.length, 2);
  assert.equal(JSON.parse(sent[0].replace(/^action:inputtrace-web:/, '')).event, 'visibility_hidden');
  assert.equal(sent[1], 'action:inputtrace-stop:visibility_hidden:e5f60718');
});

test('simulated mid-capture page reload emits a new page_id with clock_align and page_load', () => {
  const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
  const a1 = app.indexOf('  // --- opt-in input diagnostic trace');
  const a2 = app.indexOf('  // Any input wakes a dimmed screen', a1);
  const runPage = () => {
    const sent = [];
    const ctx = {
      window: {
        GN_INPUT_TRACE: TR,
        pywebview: { api: { activate: (id) => { sent.push(id); return Promise.resolve({ refresh: false }); } } },
      },
      document: { activeElement: null },
      bridge: () => ctx.window.pywebview.api,
      performance: { now: () => 42.0 },
      Date: { now: () => 1700000000500 },
      Promise,
      st: { section: 'utilities', zone: 'row', index: 0, shelf: 0 },
      modal: null,
      coveredName: null,
      handle: () => {},
    };
    vm.runInNewContext(app.slice(a1, a2) + '\nthis.__apply = applyInputTrace; this.__pageId = PAGE_TRACE_ID;', ctx);
    ctx.__apply({ active: true, sessionId: 'a1b2c3d4', armedEpochMs: 1700000000000 });
    return { pageId: ctx.__pageId, events: sent.map((s) => JSON.parse(s.replace(/^action:inputtrace-web:/, ''))) };
  };
  const first = runPage();
  const reloaded = runPage();
  assert.deepEqual(first.events.map((e) => e.kind), ['clock_align', 'web_lifecycle']);
  assert.deepEqual(reloaded.events.map((e) => e.kind), ['clock_align', 'web_lifecycle']);
  assert.equal(reloaded.events[1].event, 'page_load');
  assert.equal(reloaded.events[0].page_id, reloaded.pageId);
  assert.equal(reloaded.events[1].page_id, reloaded.pageId);
});
