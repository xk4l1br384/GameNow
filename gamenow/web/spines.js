// Obsidian "Spines" layout: the shelf model. Pure, no DOM, so it can be tested in Node.
// app.js draws from it and spines.css styles it. Everything comes from state(): the page only
// ever sends back an item's id, which Python looks up again (D-37).
//
// A model is { sections: [{ id, title, start, end }], items: [...] } where each item is
//   { kind: 'game' | 'app' | 'set' | 'div', id, sec, first, key, tile, letter? }
// 'div' items are the letter markers in A to Z: drawn, never focused.
(function (root) {
  const RECENT_MAX = 8;
  const BLOCK_OVER = 40;      // a section with more items than this shows one map bar per block
  const BLOCK_SIZE = 10;
  // Reference geometry (1920 x 1080 px); app.js multiplies by the measured --px.
  const GEOMETRY = { spine: 112, open: 1040, div: 76, gap: 14, sectionGap: 56, mx: 96, anchor: 348 };

  function letterOf(name) {
    const c = String(name || '').trim().charAt(0).toUpperCase();
    return c >= 'A' && c <= 'Z' ? c : '#';
  }

  function byName(a, b) {
    return String(a.name || '').localeCompare(String(b.name || ''), undefined, { sensitivity: 'base', numeric: true });
  }

  // state: the page's state(). Hidden or missing games follow the Games tab: the caller passes
  // the list it already shows (games), so Spines never disagrees with it.
  function build(state, games) {
    const items = (state && state.items) || {};
    const lib = Array.isArray(games) ? games : (items.games || []);
    const byId = new Map(lib.map((t) => [t.id, t]));
    const sections = [];
    const add = (id, title, list) => { if (list.length) sections.push({ id, title, list }); };

    const playing = state && state.playing ? byId.get(state.playing) : null;
    if (playing) add('playing', 'Playing', [{ kind: 'game', id: playing.id, tile: playing, running: true }]);

    const recent = (items.recent || [])
      .filter((t) => !playing || t.id !== `recent:${playing.id}`)
      .slice(0, RECENT_MAX)
      .map((t) => ({ kind: t.category === 'game' || !t.category ? 'game' : 'app', id: t.id, tile: t }));
    add('recent', 'Recent', recent);

    const az = [];
    let last = null;
    lib.slice().sort(byName).forEach((t) => {
      const L = letterOf(t.name);
      if (L !== last) { az.push({ kind: 'div', letter: L, id: null }); last = L; }
      az.push({ kind: 'game', id: t.id, tile: t, letter: L });
    });
    add('az', 'A to Z', az);

    add('apps', 'Apps', (items.apps || []).map((t) => ({ kind: 'app', id: t.id, tile: t })));
    // Utilities (Add game, Scan, Captures...) keep their own section so nothing is lost.
    add('utilities', 'Utilities', (items.utilities || []).map((t) => ({ kind: 'set', id: t.id, tile: t, tool: true })));
    add('settings', 'Settings', (items.settings || []).map((t) => ({ kind: 'set', id: t.id, tile: t })));

    const flat = [];
    const out = sections.map((s, si) => {
      const start = flat.length;
      s.list.forEach((it, k) => {
        it.sec = si;
        it.first = k === 0;
        it.key = `${s.id}:${it.id || it.letter}`;
        flat.push(it);
      });
      return { id: s.id, title: s.title, start, end: flat.length - 1 };
    });
    return { sections: out, items: flat };
  }

  const focusable = (m, n) => !!m.items[n] && m.items[n].kind !== 'div';

  // Where the shelf opens: on the game being played, else the first Recent item, else the
  // first thing that can be focused. keepKey keeps the focus on the same item after a refresh.
  function start(m, keepKey) {
    if (keepKey) {
      const n = m.items.findIndex((it) => it.key === keepKey);
      if (n >= 0) return n;
    }
    return m.items.findIndex((it, n) => focusable(m, n));
  }

  // Left / Right: one focusable item; stops at the ends.
  function step(m, f, d) {
    let n = f + d;
    while (n >= 0 && n < m.items.length && !focusable(m, n)) n += d;
    return n >= 0 && n < m.items.length ? n : f;
  }

  function firstOf(m, si) {
    const s = m.sections[si];
    let n = s.start;
    while (n <= s.end && !focusable(m, n)) n++;
    return n;
  }

  // LB / RB (and Up / Down): next section's first item. LB inside a section goes to the start
  // of that section first, then to the previous section.
  function jumpSection(m, f, d) {
    if (!m.items[f]) return f;
    const si = m.items[f].sec;
    if (d < 0) {
      const here = firstOf(m, si);
      if (f !== here) return here;
      return si > 0 ? firstOf(m, si - 1) : f;
    }
    return si < m.sections.length - 1 ? firstOf(m, si + 1) : f;
  }

  // The letter jump: A to Z plus '#', each with the first game under it (or -1 when none).
  const LETTERS = '#ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('');
  function letters(m) {
    return LETTERS.map((L) => {
      const n = m.items.findIndex((it) => it.kind === 'game' && it.letter === L && m.sections[it.sec].id === 'az');
      return { letter: L, index: n };
    });
  }
  // Left / Right in the letter jump skips letters with no games.
  function stepLetter(list, i, d) {
    let n = i + d;
    while (n >= 0 && n < list.length && list[n].index < 0) n += d;
    return n >= 0 && n < list.length ? n : i;
  }
  // The letter to start on: the focused game's, else the first one with games.
  function letterStart(m, f, list) {
    const it = m.items[f];
    const L = it && it.letter && m.sections[it.sec].id === 'az' ? it.letter : null;
    const n = L ? list.findIndex((x) => x.letter === L) : -1;
    return n >= 0 ? n : list.findIndex((x) => x.index >= 0);
  }

  // Positions in reference px: each item's left and width, with the open item at the anchor
  // once the shelf has moved past its first two items.
  function layout(m, f, g) {
    const geo = { ...GEOMETRY, ...(g || {}) };
    let x = 0;
    const pos = m.items.map((it, n) => {
      if (it.first && it.sec > 0) x += geo.sectionGap;
      const w = it.kind === 'div' ? geo.div : n === f ? geo.open : geo.spine;
      const p = { x, w };
      x += w + geo.gap;
      return p;
    });
    const off = pos[f] ? Math.min(geo.mx, geo.anchor - pos[f].x) : geo.mx;
    return pos.map((p) => ({ left: p.x + off, width: p.w }));
  }

  // Only the items that can be seen (plus a margin) need drawing on a big library.
  function visible(pos, viewWidth, margin) {
    const lo = -(margin || 0), hi = viewWidth + (margin || 0);
    const out = [];
    pos.forEach((p, n) => { if (p.left + p.width >= lo && p.left <= hi) out.push(n); });
    return out;
  }

  // The map: per section, its bars. A big section shows one bar per block of ten items.
  function map(m, f) {
    return m.sections.map((s, si) => {
      const idx = [];
      for (let n = s.start; n <= s.end; n++) if (focusable(m, n)) idx.push(n);
      const blocks = idx.length > BLOCK_OVER;
      const size = blocks ? BLOCK_SIZE : 1;
      const bars = [];
      for (let k = 0; k < idx.length; k += size) {
        const part = idx.slice(k, k + size);
        const it = m.items[part[0]];
        bars.push({
          index: part[0], block: blocks,
          color: it.kind === 'set' ? null : (it.tile && it.tile.color) || null,
          cur: part.includes(f),
        });
      }
      return { id: s.id, title: s.title, cur: m.items[f] && m.items[f].sec === si, bars };
    });
  }

  // The words under the open spine.
  function playedText(lastPlayed, now) {
    if (!lastPlayed) return '';
    const day = (t) => { const d = new Date(t * 1000); return Math.floor((d.getTime() - d.getTimezoneOffset() * 60000) / 86400000); };
    const ago = day(now) - day(lastPlayed);
    if (ago <= 0) return 'Played today';
    if (ago === 1) return 'Played yesterday';
    if (ago < 7) return `Played ${ago} days ago`;
    if (ago < 14) return 'Played last week';
    if (ago < 60) return `Played ${Math.floor(ago / 7)} weeks ago`;
    return `Played ${Math.floor(ago / 30)} months ago`;
  }
  function hoursText(seconds) {
    const h = (seconds || 0) / 3600;
    if (h < 1) return '';
    return h < 10 ? `${Math.round(h * 10) / 10} hours` : `${Math.round(h)} hours`;
  }
  const SOURCES = { steam: 'Steam', epic: 'Epic', gog: 'GOG', xbox: 'Xbox', ea: 'EA app', ubisoft: 'Ubisoft', local: 'On this PC', emulator: 'Emulator' };

  // Returns { title, meta: [parts], running, switch: true | false | null, value }
  function label(it, now) {
    const t = (it && it.tile) || {};
    if (!it) return { title: '', meta: [] };
    if (it.kind === 'set') {
      const sw = typeof t.toggle === 'boolean' ? t.toggle : null;
      return { title: t.name || '', meta: [sw === null ? (t.subtitle || '') : (sw ? 'On' : 'Off')].filter(Boolean), switch: sw };
    }
    if (it.kind === 'app') return { title: t.name || '', meta: ['App'] };
    const meta = [];
    if (it.running) meta.push('Running now');
    else { const p = playedText(t.lastPlayed, now || Date.now() / 1000); if (p) meta.push(p); }
    const h = hoursText(t.playSeconds); if (h) meta.push(h);
    const src = SOURCES[t.provider]; if (src) meta.push(src);
    if (t.favorite) meta.push('Favourite');
    return { title: t.name || '', meta, running: !!it.running };
  }

  // Which buttons work on this item, as [button, words] for the hint row.
  function hints(it) {
    if (!it) return [];
    if (it.kind === 'game') return [['a', it.running ? 'Resume' : 'Play'], ['x', 'Options'], ['y', 'A to Z']];
    if (it.kind === 'set') return [['a', typeof (it.tile || {}).toggle === 'boolean' ? ((it.tile.toggle) ? 'Turn off' : 'Turn on') : 'Open']];
    return [['a', 'Open']];
  }

  // A dark logo or name gets a light glow (relative luminance of a #rrggbb colour).
  function isDark(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
    if (!m) return false;
    const v = parseInt(m[1], 16);
    const r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 < 0.35;
  }

  const api = { RECENT_MAX, BLOCK_OVER, BLOCK_SIZE, GEOMETRY, LETTERS, letterOf, build, start, step, jumpSection,
    letters, stepLetter, letterStart, layout, visible, map, playedText, hoursText, label, hints, isDark };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_SPINES = api;
})(typeof window !== 'undefined' ? window : globalThis);
