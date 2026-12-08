// Pure navigation logic for the GameNow front end. No DOM access, so it can be tested in Node.
//
// State: { section, zone: 'rail' | 'row', index, moving, stack }
//   stack: places to come back to (focus stack), newest last: [{ section, zone, index }]
// Input names: up, down, left, right, a, b, x, y, lb, rb, lt, rt, view, startmove (from the options menu)
//   A select · B back · X item options · Y search · LB/RB sections · LT/RT a page of tiles
//   View: Settings, and View or B again returns to exactly where you were
// Returns { state, effects }. Effects are requests for the app to carry out:
//   { type: 'activate', id, name } | { type: 'remove', id, name } | { type: 'move', id, delta }
//   | { type: 'options', id, name } | { type: 'search' }
(function (root) {
  const SECTIONS = ['recent', 'games', 'apps', 'utilities', 'settings'];

  function initial() {
    return { section: 'games', zone: 'row', index: 0, moving: false, stack: [] };
  }

  const PAGE = 5;          // tiles per LT / RT jump
  const STACK_MAX = 8;

  // Focus stack: remember where we are before going somewhere temporary, and come back.
  function push(state) {
    const place = { section: state.section, zone: state.zone, index: state.index };
    return { ...state, stack: [...(state.stack || []), place].slice(-STACK_MAX) };
  }

  function pop(state) {
    const stack = state.stack || [];
    if (!stack.length) return state;
    const place = stack[stack.length - 1];
    return { ...state, ...place, moving: false, stack: stack.slice(0, -1) };
  }

  function clamp(i, n) {
    if (n <= 0) return 0;
    return Math.min(Math.max(i, 0), n - 1);
  }

  function changeSection(state, delta) {
    const i = clamp(SECTIONS.indexOf(state.section) + delta, SECTIONS.length);
    // Moving on by hand means the remembered places no longer apply.
    return { ...state, section: SECTIONS[i], index: 0, moving: false, stack: [] };
  }

  // Select the item with this id (as used to start an app), so coming back from the app lands
  // on the same tile even if lists were reordered meanwhile. Looks in the current section
  // first, then the others. A Recent shortcut ("recent:<id>") and its tile match each other.
  function focusOn(state, itemsBySection, id) {
    if (!id || !itemsBySection) return state;
    const bare = String(id).replace(/^recent:/, '');
    const find = (section) => {
      const list = itemsBySection[section] || [];
      const exact = list.findIndex((it) => it.id === id);
      return exact >= 0 ? exact : list.findIndex((it) => it.id === bare || it.id === 'recent:' + bare);
    };
    const here = find(state.section);
    if (here >= 0) return { ...state, zone: 'row', index: here, moving: false };
    for (const section of SECTIONS) {
      const i = find(section);
      if (i >= 0) return { ...state, section, zone: 'row', index: i, moving: false };
    }
    return state;
  }

  function reduce(state, input, ctx) {
    const items = (ctx && ctx.items && ctx.items[state.section]) || [];
    const n = items.length;
    const cur = items[clamp(state.index, n)];
    // Recent items are shortcuts (fixed): they launch, but cannot be moved or removed.
    const isTile = !!cur && cur.kind === 'tile' && !cur.fixed;
    // Utilities and Settings cards can be rearranged too, but not removed.
    const movable = isTile || (!!cur && cur.kind === 'action' && !cur.fixed);
    const effects = [];
    const s = { ...state };

    // While moving a tile, A, B and X put it down (left/right keep moving it).
    if (s.moving && (input === 'a' || input === 'b' || input === 'x')) {
      return { state: { ...s, moving: false }, effects };
    }

    // Section switching works from either zone.
    if (input === 'lb') return { state: changeSection(s, -1), effects };
    if (input === 'rb') return { state: changeSection(s, 1), effects };

    // View: Settings, then View again (or B) returns to the exact tile you left.
    if (input === 'view') {
      if (s.section === 'settings' && (s.stack || []).length) return { state: pop(s), effects };
      if (s.section === 'settings') return { state: s, effects };
      return { state: { ...push(s), section: 'settings', zone: 'row', index: 0, moving: false }, effects };
    }

    if (input === 'y') {
      effects.push({ type: 'search' });
      return { state: s, effects };
    }

    // "Move" chosen in the options menu: left/right now move the tile.
    if (input === 'startmove') {
      if (s.zone === 'row' && movable) s.moving = true;
      return { state: s, effects };
    }

    if (s.zone === 'rail') {
      if (input === 'up') return { state: changeSection(s, -1), effects };
      if (input === 'down') return { state: changeSection(s, 1), effects };
      if ((input === 'right' || input === 'a') && n > 0) {
        return { state: { ...s, zone: 'row', index: 0, moving: false }, effects };
      }
      return { state: s, effects };
    }

    // Row zone
    switch (input) {
      case 'left':
        if (s.moving) {
          if (movable && s.index > 0) {
            effects.push({ type: 'move', id: cur.id, delta: -1 });
            s.index -= 1;
          }
          return { state: s, effects };
        }
        if (s.index === 0) return { state: { ...s, zone: 'rail' }, effects };
        s.index -= 1;
        return { state: s, effects };

      case 'right':
        if (s.moving) {
          if (movable && s.index < n - 1) {
            effects.push({ type: 'move', id: cur.id, delta: 1 });
            s.index += 1;
          }
          return { state: s, effects };
        }
        s.index = clamp(s.index + 1, n);
        return { state: s, effects };

      case 'up':
        return { state: { ...s, zone: 'rail', moving: false }, effects };

      case 'a':
        if (cur) effects.push({ type: 'activate', id: cur.id, name: cur.name });
        return { state: s, effects };

      case 'b':
        if ((s.stack || []).length) return { state: pop(s), effects };
        return { state: { ...s, zone: 'rail', moving: false }, effects };

      case 'lt':
      case 'rt':
        if (s.moving || !n) return { state: s, effects };
        s.index = clamp(s.index + (input === 'rt' ? PAGE : -PAGE), n);
        return { state: s, effects };

      case 'x':
        if (cur) effects.push({ type: 'options', id: cur.id, name: cur.name, movable, removable: isTile });
        return { state: s, effects };

      default:
        return { state: s, effects };
    }
  }

  const api = { SECTIONS, PAGE, initial, reduce, clamp, focusOn, push, pop };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_NAV = api;
})(typeof window !== 'undefined' ? window : globalThis);
