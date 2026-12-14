// Pure navigation logic for the GameNow front end. No DOM access, so it can be tested in Node.
//
// State: { section, zone: 'rail' | 'row', index, moving, stack, shelf }
//   zone 'rail' is the section tabs across the top (left/right change section, down enters)
//   Settings is a vertical list (up/down move, LT/RT page); every other section is a row
//   shelf: on Home, which shelf (ctx.shelves[shelf]) the row is on; up/down change it
//   stack: places to come back to (focus stack), newest last: [{ section, zone, index }]
// Input names: up, down, left, right, a, b, x, y, lb, rb, lt, rt, view, startmove (from the options menu)
//   A select · B back · X item options · Y search · LB/RB sections · LT/RT a page of tiles
//   View: Settings, and View or B again returns to exactly where you were
// Returns { state, effects }. Effects are requests for the app to carry out:
//   { type: 'activate', id, name } | { type: 'remove', id, name } | { type: 'move', id, delta }
//   | { type: 'options', id, name } | { type: 'search' }
//   | { type: 'browse', section } (Home's All Games card: open that section with everything showing)
(function (root) {
  const SECTIONS = ['home', 'games', 'media', 'utilities', 'settings'];
  // Home's All Games card (sections.ALL_GAMES in Python). The page handles it; it is never sent
  // to Python, and it has no options.
  const ALL_GAMES = 'nav:games';

  function initial() {
    return { section: 'games', zone: 'row', index: 0, moving: false, stack: [], shelf: 0 };
  }

  function libraryItems(items, sort = 'manual', favourites = false) {
    const source = items || [];
    const list = favourites ? source.filter((it) => it.favorite) : source;
    if (sort === 'manual') return list;
    const name = (a, b) => String(a.name || '').localeCompare(String(b.name || ''), undefined, { numeric: true, sensitivity: 'base' });
    if (sort === 'name') return [...list].sort(name);
    const field = sort === 'recent' ? 'lastPlayed' : sort === 'played' ? 'playSeconds' : null;
    return field ? [...list].sort((a, b) => (Number(b[field]) || 0) - (Number(a[field]) || 0) || name(a, b)) : list;
  }

  // Every field read by cardHtml, artHtml or actionArt.
  function cardKey(it) {
    return [it.id, it.kind, it.name, it.subtitle, it.color, it.icon, it.wide, it.hero, it.fullArt,
      it.glyph, it.progress, it.favorite, it.toggle, it.badge, it.busy];
  }

  const UTILITY_GROUPS = [
    ['Game library', ['add', 'import', 'scanfolder', 'syncgames', 'restorehidden']],
    ['Artwork & captures', ['art', 'captures']],
    ['System & activity', ['storage', 'stats']],
  ];

  // One ordered projection feeds both rendering and controller navigation.
  // The dashboard already provides Surprise me; keep the underlying action intact.
  function utilityItems(items) {
    const list = items || [], used = new Set(['action:pick']), out = [];
    for (const [group, ids] of UTILITY_GROUPS) {
      for (const id of ids) {
        const it = list.find(x => x.id === 'action:' + id);
        if (it) { out.push({ ...it, group, fixed: true }); used.add(it.id); }
      }
    }
    list.filter(it => !used.has(it.id)).forEach(it => out.push({ ...it, group: 'More tools', fixed: true }));
    return out;
  }

  function utilityRows(items, columns = 5) {
    const width = Math.max(1, Math.min(5, Math.floor(columns) || 5));
    const rows = [];
    (items || []).forEach((it, index) => {
      const group = it.group || 'More tools';
      let row = rows[rows.length - 1];
      if (!row || row.group !== group || row.indices.length >= width) {
        row = { group, indices: [] };
        rows.push(row);
      }
      row.indices.push(index);
    });
    return rows;
  }

  const PAGE = 5;          // tiles per LT / RT jump
  const VERTICAL = new Set(['settings']);   // sections laid out as a list, not a row
  const STACK_MAX = 8;

  // Focus stack: remember where we are before going somewhere temporary, and come back.
  function push(state) {
    const place = { section: state.section, zone: state.zone, index: state.index, shelf: state.shelf || 0,
      ...(state.zone === 'tools' ? { toolIndex: state.toolIndex || 0 } : {}) };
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
    const section = state.section === 'apps' ? 'media' : state.section;
    const index = Math.max(0, SECTIONS.indexOf(section));
    const i = (index + delta + SECTIONS.length) % SECTIONS.length;
    // Moving on by hand means the remembered places no longer apply.
    return { ...state, section: SECTIONS[i], zone: state.zone === 'tools' ? 'row' : state.zone, index: 0, moving: false, stack: [], shelf: 0 };
  }

  // Select the item with this id (as used to start an app), so coming back from the app lands
  // on the same tile even if lists were reordered meanwhile. Looks in the current section
  // first, then the others. A Recent shortcut ("recent:<id>") and its tile match each other.
  function focusOn(state, itemsBySection, id, shelves, media = []) {
    if (!id || !itemsBySection) return state;
    const bare = String(id).replace(/^recent:/, '');
    const findIn = (list) => {
      list = list || [];
      const exact = list.findIndex((it) => it.id === id);
      return exact >= 0 ? exact : list.findIndex((it) => it.id === bare || it.id === 'recent:' + bare);
    };
    const find = (section) => findIn(itemsBySection[section]);
    // On Home: the same shelf first (lists reorder after playing), then the others.
    function findShelf(all, current) {
      all = all || [];
      const order = [current, ...all.map((_, i) => i).filter((i) => i !== current)];
      for (const k of order) {
        const i = all[k] ? findIn(all[k].items) : -1;
        if (i >= 0) return { ...state, zone: 'row', shelf: k, index: i, moving: false };
      }
      return null;
    }
    const currentSection = state.section === 'apps' ? 'media' : state.section;
    if (isShelfSection(currentSection)) {
      const here = findShelf(currentSection === 'media' ? media : shelves, state.shelf || 0);
      if (here) return { ...here, section: currentSection };
      if (currentSection === 'home') return state;   // keep the existing Home behavior
    } else {
      const here = find(currentSection);
      if (here >= 0) return { ...state, zone: 'row', index: here, moving: false };
    }
    for (const section of SECTIONS) {
      if (section === 'media') {
        const match = findShelf(media, 0);
        if (match) return { ...match, section };
        continue;
      }
      const i = find(section);
      if (i >= 0) return { ...state, section, zone: 'row', index: i, shelf: 0, moving: false };
    }
    return state;
  }

  // Media is a view of existing shelves, never another library or API request. The
  // Podcasts shelf comes from the same state() answer (state.podcasts), not from Home.
  function mediaShelves(shelves, podcasts, apps = []) {
    const byId = new Map((shelves || []).map(sh => [sh.id, sh]));
    if (podcasts && Array.isArray(podcasts.items)) byId.set('podcasts', podcasts);
    const media = ['video', 'music', 'podcasts', 'plex', 'plexnew', 'watchlist'].flatMap(id => {
      const shelf = byId.get(id);
      if (!shelf) return [];
      const items = shelf.items.filter(it => id === 'video' || id === 'music'
        ? it.kind === 'tile' && it.category === id
        : id === 'podcasts' ? it.kind === 'podcast' || it.kind === 'action'
          : it.kind === 'plex');
      return items.length ? [{ ...shelf, items }] : [];
    });
    const listed = new Set(media.flatMap(shelf => shelf.items.map(item => item.id)));
    const otherApps = apps.filter(item => {
      if (listed.has(item.id)) return false;
      listed.add(item.id);
      return true;
    });
    if (otherApps.length) media.unshift({ id: 'apps', title: 'Apps', items: otherApps });
    return media;
  }
  const isShelfSection = section => section === 'home' || section === 'media';
  // Where the All Games card goes: the section's first card, remembering the Home tile so B
  // comes straight back to it (LB/RB clear that, as for any section change by hand).
  function browse(state, section) {
    return { ...push(state), section, zone: 'row', index: 0, moving: false, shelf: 0 };
  }
  function shelvesFor(state, ctx) {
    return (ctx && (state.section === 'media' ? ctx.mediaShelves : ctx.shelves)) || [];
  }

  // The items the row shows: the current shelf, or the section's items.
  function itemsFor(state, ctx) {
    if (isShelfSection(state.section)) {
      const shelf = shelvesFor(state, ctx)[state.shelf || 0];
      return shelf ? shelf.items : [];
    }
    return (ctx && ctx.items && ctx.items[state.section]) || [];
  }

  // Home: up/down step between shelves, keeping the column where the new shelf allows.
  function changeShelf(state, ctx, delta) {
    const shelves = shelvesFor(state, ctx);
    const next = (state.shelf || 0) + delta;
    if (next < 0 || next >= shelves.length) return null;
    return { ...state, shelf: next, index: clamp(state.index, shelves[next].items.length), moving: false };
  }

  function reduce(state, input, ctx) {
    const items = itemsFor(state, ctx);
    const n = items.length;
    const cur = items[clamp(state.index, n)];
    // Recent items are shortcuts (fixed): they launch, but cannot be moved or removed.
    const isTile = !!cur && cur.kind === 'tile' && !cur.fixed;
    // Utilities cards can be rearranged too, but not removed. Settings rows sit in fixed
    // groups, so they are not moved.
    const vertical = VERTICAL.has(state.section);
    const cols = state.section === 'games' && ctx && Number.isInteger(ctx.gridCols) && ctx.gridCols > 0 ? ctx.gridCols : 0;
    const tools = cols && ctx.gameTools ? 3 : 0;
    const mediaApps = state.section === 'media' && shelvesFor(state, ctx)[state.shelf || 0]?.id === 'apps';
    const movable = (isTile || (!!cur && cur.kind === 'action' && !cur.fixed && !vertical)) &&
      !(cols && ctx.gameReorder === false) && (state.section !== 'media' || mediaApps);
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

    // Games toolbar is a controller focus zone, not a mouse-only menu.
    if (s.zone === 'tools' && tools) {
      const i = clamp(s.toolIndex || 0, tools);
      if (input === 'left' || input === 'right') return { state: { ...s, toolIndex: clamp(i + (input === 'right' ? 1 : -1), tools) }, effects };
      if (input === 'up' || input === 'b') return { state: { ...s, zone: 'rail' }, effects };
      if (input === 'down' && n) return { state: { ...s, zone: 'row', index: clamp(s.index, n) }, effects };
      if (input === 'a') effects.push({ type: 'library-tool', index: i });
      return { state: s, effects };
    }

    // Section tabs across the top.
    if (s.zone === 'rail') {
      if (input === 'left') return { state: { ...changeSection(s, -1), zone: 'rail' }, effects };
      if (input === 'right') return { state: { ...changeSection(s, 1), zone: 'rail' }, effects };
      if (tools && (input === 'down' || (input === 'a' && !n))) return { state: { ...s, zone: 'tools', toolIndex: 0 }, effects };
      if ((input === 'down' || input === 'a') && n > 0) {
        return { state: { ...s, zone: 'row', index: clamp(s.index, n), moving: false }, effects };
      }
      return { state: s, effects };
    }

    // Settings: a vertical list.
    if (vertical) {
      switch (input) {
        case 'up':
          if (s.index === 0) return { state: { ...s, zone: 'rail' }, effects };
          return { state: { ...s, index: s.index - 1 }, effects };
        case 'down':
          return { state: { ...s, index: clamp(s.index + 1, n) }, effects };
        case 'lt':
        case 'rt':
          if (!n) return { state: s, effects };
          return { state: { ...s, index: clamp(s.index + (input === 'rt' ? PAGE : -PAGE), n) }, effects };
        case 'a':
          if (cur) effects.push({ type: 'activate', id: cur.id, name: cur.name });
          return { state: s, effects };
        case 'x':
          if (cur) effects.push({ type: 'options', id: cur.id, name: cur.name, movable: false, removable: false });
          return { state: s, effects };
        case 'b':
          if ((s.stack || []).length) return { state: pop(s), effects };
          return { state: { ...s, zone: 'rail' }, effects };
        default:
          return { state: s, effects };
      }
    }

    // Utility rows may be shorter than five cards. Move by their real geometry,
    // rather than treating the next group's first card as the sixth column.
    if (s.section === 'utilities' && ctx && ctx.utilityCols) {
      const rows = utilityRows(items, ctx.utilityCols);
      const r = rows.findIndex(row => row.indices.includes(s.index));
      if (r >= 0 && ['up', 'down', 'left', 'right', 'lt', 'rt'].includes(input)) {
        const c = rows[r].indices.indexOf(s.index);
        if (input === 'left' || input === 'right') {
          s.index = rows[r].indices[clamp(c + (input === 'right' ? 1 : -1), rows[r].indices.length)];
        } else if (input === 'up' && r === 0) {
          s.zone = 'rail';
        } else {
          const delta = input === 'up' || input === 'lt' ? -1 : 1;
          const next = rows[clamp(r + delta * (input === 'lt' || input === 'rt' ? 2 : 1), rows.length)];
          s.index = next.indices[clamp(c, next.indices.length)];
        }
        return { state: { ...s, moving: false }, effects };
      }
    }

    // Row zone
    switch (input) {
      case 'left':
        if (s.moving) {
          if (movable && s.index > 0) {
            effects.push({ type: 'move', id: cur.id, delta: -1,
              ...(mediaApps ? { neighborId: items[s.index - 1].id } : {}) });
            s.index -= 1;
          }
          return { state: s, effects };
        }
        // The tabs are above, not to the left: the first tile is the edge.
        if (!cols || s.index % cols !== 0) s.index = Math.max(0, s.index - 1);
        return { state: s, effects };

      case 'right':
        if (s.moving) {
          if (movable && s.index < n - 1) {
            effects.push({ type: 'move', id: cur.id, delta: 1,
              ...(mediaApps ? { neighborId: items[s.index + 1].id } : {}) });
            s.index += 1;
          }
          return { state: s, effects };
        }
        if (!cols || s.index % cols !== cols - 1) s.index = clamp(s.index + 1, n);
        return { state: s, effects };

      case 'up':
        if (cols && !s.moving) {
          if (s.index >= cols) return { state: { ...s, index: s.index - cols }, effects };
          if (tools) return { state: { ...s, zone: 'tools', toolIndex: 0 }, effects };
        }
        if (isShelfSection(s.section) && !s.moving) {
          const prev = changeShelf(s, ctx, -1);
          if (prev) return { state: prev, effects };
        }
        return { state: { ...s, zone: 'rail', moving: false }, effects };

      case 'down':
        if (cols && !s.moving && n) {
          const nextRow = Math.floor(s.index / cols) + 1;
          if (nextRow * cols < n) s.index = Math.min(s.index + cols, n - 1);
          return { state: s, effects };
        }
        if (isShelfSection(s.section)) {
          const next = changeShelf(s, ctx, 1);
          if (next) return { state: next, effects };
        }
        return { state: s, effects };

      case 'a':
        if (cur && cur.id === ALL_GAMES) effects.push({ type: 'browse', section: 'games' });
        else if (cur) effects.push({ type: 'activate', id: cur.id, name: cur.name });
        return { state: s, effects };

      case 'b':
        if ((s.stack || []).length) return { state: pop(s), effects };
        return { state: { ...s, zone: 'rail', moving: false }, effects };

      case 'lt':
      case 'rt':
        if (s.moving || !n) return { state: s, effects };
        s.index = clamp(s.index + (input === 'rt' ? 1 : -1) * (cols ? cols * 2 : PAGE), n);
        return { state: s, effects };

      case 'x':
        if (cur && cur.id !== ALL_GAMES) effects.push({ type: 'options', id: cur.id, name: cur.name, movable, removable: isTile });
        return { state: s, effects };

      default:
        return { state: s, effects };
    }
  }

  const api = { SECTIONS, ALL_GAMES, PAGE, VERTICAL, initial, reduce, clamp, focusOn, push, pop, itemsFor, libraryItems, utilityItems, utilityRows, cardKey, mediaShelves, isShelfSection, shelvesFor, browse };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_NAV = api;
})(typeof window !== 'undefined' ? window : globalThis);
