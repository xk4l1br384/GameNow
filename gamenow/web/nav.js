// Pure navigation logic for the GameNow front end. No DOM access, so it can be tested in Node.
//
// State: { section, zone: 'rail' | 'row', index, moving }
// Input names: up, down, left, right, a, b, x, y, lb, rb
// Returns { state, effects }. Effects are requests for the app to carry out:
//   { type: 'activate', id, name } | { type: 'remove', id, name } | { type: 'move', id, delta }
(function (root) {
  const SECTIONS = ['recent', 'games', 'apps', 'utilities', 'settings'];

  function initial() {
    return { section: 'games', zone: 'row', index: 0, moving: false };
  }

  function clamp(i, n) {
    if (n <= 0) return 0;
    return Math.min(Math.max(i, 0), n - 1);
  }

  function changeSection(state, delta) {
    const i = clamp(SECTIONS.indexOf(state.section) + delta, SECTIONS.length);
    return { ...state, section: SECTIONS[i], index: 0, moving: false };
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

    // Section switching works from either zone.
    if (input === 'lb') return { state: changeSection(s, -1), effects };
    if (input === 'rb') return { state: changeSection(s, 1), effects };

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
        return { state: { ...s, zone: 'rail', moving: false }, effects };

      case 'y':
        if (isTile) effects.push({ type: 'remove', id: cur.id, name: cur.name });
        return { state: s, effects };

      case 'x':
        if (movable) s.moving = !s.moving;
        return { state: s, effects };

      default:
        return { state: s, effects };
    }
  }

  const api = { SECTIONS, initial, reduce, clamp, focusOn };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_NAV = api;
})(typeof window !== 'undefined' ? window : globalThis);
