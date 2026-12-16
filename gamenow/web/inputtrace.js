// Opt-in frontend input diagnostic helpers for attributing controller, keyboard, pointer,
// and page-lifecycle navigation events. Pure logic (no DOM globals required), so it is
// unit-tested in Node.
//
// Privacy and safety rules:
// - Strictly allowlisted non-character keys only (never a key logger).
// - Never records while an editable field or the on-screen keyboard is active.
// - Pointer targets use fixed structural labels (e.g. "rail:home"), never coordinates, text,
//   item titles, or URLs.
// - Counts resulting pointer navigation once rather than logging mousedown + click twice.
(function (root) {
  const SECTIONS = new Set(['home', 'games', 'media', 'utilities', 'settings', 'apps', 'recent']);
  const ZONES = new Set(['rail', 'row', 'tools', 'modal']);
  const NAV_CMDS = new Set([
    'up', 'down', 'left', 'right',
    'a', 'b', 'x', 'y',
    'lb', 'rb', 'lt', 'rt', 'start', 'view',
  ]);
  const WEB_KEY_ALLOWLIST = new Set([
    'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
    'Tab', 'Backspace', 'Escape', 'Enter', 'Home',
    'PageUp', 'PageDown', 'ContextMenu',
    'BrowserBack', 'BrowserForward', 'GoBack', 'GoForward',
  ]);
  const LIFECYCLE_EVENTS = new Set([
    'page_load', 'blur', 'visibility_hidden', 'popstate', 'beforeunload', 'pagehide',
  ]);
  const EDITABLE_TAGS = new Set(['INPUT', 'TEXTAREA', 'SELECT']);

  function round1(n) {
    return Math.round(Number(n) * 10) / 10;
  }

  function makePageId(randFn) {
    const fn = randFn || Math.random;
    let out = '';
    for (let i = 0; i < 8; i += 1) {
      out += Math.floor(fn() * 16).toString(16);
    }
    return out;
  }

  function isEditableTarget(tagName, isContentEditable) {
    if (isContentEditable) return true;
    return EDITABLE_TAGS.has(String(tagName || '').toUpperCase());
  }

  function classifyTarget(info) {
    if (!info || typeof info !== 'object') return 'other';
    const rail = info.railSection;
    if (rail && SECTIONS.has(rail) && ['home', 'games', 'media', 'utilities', 'settings'].includes(rail)) {
      return `rail:${rail}`;
    }
    if (info.id === 'heroPlay') return 'hero:play';
    if (info.id === 'heroAlt') return 'hero:alt';
    if (info.inTools) return 'tools';
    if (info.inModal) return 'modal';
    if (info.inSettingsRow) return 'settings_row';
    if (info.inCard) return 'card';
    return 'other';
  }

  // Map every mouse button 1-to-1 to a single event so no press is ever counted twice:
  // primary (0) -> click, middle/right (1, 2) -> auxclick, back/forward (3, 4) -> mousedown_aux.
  function pointerEventKind(domType, button) {
    const b = Number(button);
    if (!Number.isInteger(b) || b < 0 || b > 4) return null;
    if (domType === 'click' && b === 0) return 'click';
    if (domType === 'auxclick' && (b === 1 || b === 2)) return 'auxclick';
    if (domType === 'mousedown' && (b === 3 || b === 4)) return 'mousedown_aux';
    return null;
  }

  // Run fn once the current event has finished dispatching (a timer task, not a microtask):
  // for a real click, microtasks run between listeners, so a microtask queued in a capture
  // listener would see the screen before the page's own click handlers changed it.
  function afterDispatch(fn, schedule) {
    const run = schedule || ((cb) => setTimeout(cb, 0));
    run(fn);
  }

  function isAllowedKey(key) {
    return typeof key === 'string' && WEB_KEY_ALLOWLIST.has(key);
  }

  function navChanged(before, after) {
    if (!before || !after) return false;
    return before.section !== after.section
      || before.zone !== after.zone
      || before.index !== after.index
      || (before.shelf || 0) !== (after.shelf || 0);
  }

  function makeClockAlign(sessionId, pageId, nowPerfMs, nowEpochMs, armedEpochMs, section) {
    if (!SECTIONS.has(section)) return null;
    return {
      kind: 'clock_align',
      session_id: sessionId,
      page_id: pageId,
      page_perf_ms: round1(nowPerfMs),
      page_epoch_ms: Math.round(nowEpochMs),
      armed_epoch_ms: Math.round(armedEpochMs),
      offset_ms: round1(nowEpochMs - armedEpochMs),
      section,
    };
  }

  function makeKeyEvent(cfg, pageId, nowPerfMs, nowEpochMs, evInfo, navCmd, before, after) {
    if (!cfg || !cfg.active || !isAllowedKey(evInfo && evInfo.key)) return null;
    if (!before || !after || !SECTIONS.has(before.section) || !SECTIONS.has(after.section)) return null;
    if (!ZONES.has(before.zone) || !ZONES.has(after.zone)) return null;
    const cmd = navCmd && NAV_CMDS.has(navCmd) ? navCmd : null;
    return {
      kind: 'web_key',
      session_id: cfg.sessionId,
      page_id: pageId,
      t_ms: round1(nowEpochMs - cfg.armedEpochMs),
      perf_ms: round1(nowPerfMs),
      key: evInfo.key,
      shift: Boolean(evInfo.shiftKey),
      ctrl: Boolean(evInfo.ctrlKey),
      alt: Boolean(evInfo.altKey),
      repeat: Boolean(evInfo.repeat),
      nav_cmd: cmd,
      section_before: before.section,
      section_after: after.section,
      zone_before: before.zone,
      zone_after: after.zone,
      index_before: Number.isInteger(before.index) ? before.index : null,
      index_after: Number.isInteger(after.index) ? after.index : null,
      nav_changed: navChanged(before, after),
    };
  }

  function makePointerEvent(cfg, pageId, nowPerfMs, nowEpochMs, domType, button, targetInfo, before, after) {
    if (!cfg || !cfg.active) return null;
    const event = pointerEventKind(domType, button);
    if (!event) return null;
    if (!before || !after || !SECTIONS.has(before.section) || !SECTIONS.has(after.section)) return null;
    if (!ZONES.has(before.zone) || !ZONES.has(after.zone)) return null;
    return {
      kind: 'web_pointer',
      session_id: cfg.sessionId,
      page_id: pageId,
      t_ms: round1(nowEpochMs - cfg.armedEpochMs),
      perf_ms: round1(nowPerfMs),
      event,
      button: Number(button),
      target: classifyTarget(targetInfo),
      section_before: before.section,
      section_after: after.section,
      zone_before: before.zone,
      zone_after: after.zone,
      nav_changed: navChanged(before, after),
    };
  }

  function makePadEvent(cfg, pageId, nowPerfMs, nowEpochMs, cmd, before, after) {
    if (!cfg || !cfg.active || !NAV_CMDS.has(cmd)) return null;
    if (!before || !after || !SECTIONS.has(before.section) || !SECTIONS.has(after.section)) return null;
    if (!ZONES.has(before.zone) || !ZONES.has(after.zone)) return null;
    return {
      kind: 'web_pad',
      session_id: cfg.sessionId,
      page_id: pageId,
      t_ms: round1(nowEpochMs - cfg.armedEpochMs),
      perf_ms: round1(nowPerfMs),
      cmd,
      section_before: before.section,
      section_after: after.section,
      zone_before: before.zone,
      zone_after: after.zone,
      index_before: Number.isInteger(before.index) ? before.index : null,
      index_after: Number.isInteger(after.index) ? after.index : null,
      shelf_before: Number.isInteger(before.shelf) ? before.shelf : null,
      shelf_after: Number.isInteger(after.shelf) ? after.shelf : null,
      nav_changed: navChanged(before, after),
    };
  }

  function makeLifecycleEvent(cfg, pageId, nowPerfMs, nowEpochMs, event, section) {
    if (!cfg || !cfg.active || !LIFECYCLE_EVENTS.has(event) || !SECTIONS.has(section)) return null;
    return {
      kind: 'web_lifecycle',
      session_id: cfg.sessionId,
      page_id: pageId,
      t_ms: round1(nowEpochMs - cfg.armedEpochMs),
      perf_ms: round1(nowPerfMs),
      event,
      section,
    };
  }

  const api = {
    SECTIONS,
    ZONES,
    NAV_CMDS,
    WEB_KEY_ALLOWLIST,
    LIFECYCLE_EVENTS,
    makePageId,
    isEditableTarget,
    classifyTarget,
    pointerEventKind,
    afterDispatch,
    isAllowedKey,
    navChanged,
    makeClockAlign,
    makeKeyEvent,
    makePointerEvent,
    makePadEvent,
    makeLifecycleEvent,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_INPUT_TRACE = api;
})(typeof window !== 'undefined' ? window : globalThis);
