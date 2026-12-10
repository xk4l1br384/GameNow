// Control Centre layout and movement. Pure (no DOM), so it is tested in Node.
//
// layout(items) turns the quick menu's items (from Python's menu_state) into rows of cells:
//   [Back to GameNow] / the podcast playing, if any: [Back 10 s, Play/pause, Forward 30 s] and
//   [Podcast volume] / [Volume] / [Previous, Play/pause, Next] / [Switch, Close, Force close]
//   / then the rest as two-column tiles. Each cell: { key, id, arg, kind, item }.
//   kind: 'button' | 'slider' | 'media' | 'pod' | 'podslider' | 'tile'.
// move(rows, pos, dir) moves the focus: up/down change row (keeping the column in proportion),
// left/right move within a row. pos = { r, c }.
(function (root) {
  // Tile order: time-critical first, then the most used.
  const TILE_ORDER = ['reskeep', 'screenshot', 'refresh', 'resolution', 'connections', 'hdr', 'output',
    'notices', 'mode', 'osk', 'power', 'desktop'];
  const MEDIA_ORDER = ['prev', 'playpause', 'next'];
  const APP_ORDER = ['switcher', 'close', 'kill'];

  function layout(items) {
    const byId = new Map((items || []).map((it) => [it.id, it]));
    const rows = [];
    const cell = (it, kind, arg) => ({ key: arg ? `${it.id}:${arg}` : it.id, id: it.id, arg: arg || '', kind, item: it });
    const used = new Set(['dismiss']);   // B closes; the hint bar says so
    if (byId.has('home')) { rows.push([cell(byId.get('home'), 'button')]); used.add('home'); }
    const podcast = byId.get('podcast');
    if (podcast) {   // the podcast's own controls, separate from Windows' volume and media keys
      rows.push(['back', 'toggle', 'fwd'].map((a) => ({ key: `podcast:${a}`, id: 'podcast', arg: a, kind: 'pod', item: podcast })));
      rows.push([{ key: 'podcast:volume', id: 'podcast', arg: 'volume', kind: 'podslider', item: podcast }]);
      used.add('podcast');
    }
    if (byId.has('volume')) { rows.push([cell(byId.get('volume'), 'slider')]); used.add('volume'); }
    const media = byId.get('media');
    if (media && Array.isArray(media.children)) {
      const kids = MEDIA_ORDER.map((a) => media.children.find((ch) => ch.arg === a)).filter(Boolean);
      if (kids.length) rows.push(kids.map((ch) => ({ key: `media:${ch.arg}`, id: ch.id, arg: ch.arg, kind: 'media', item: ch })));
      used.add('media');
    }
    const app = APP_ORDER.filter((id) => byId.has(id)).map((id) => cell(byId.get(id), 'button'));
    if (app.length) { rows.push(app); APP_ORDER.forEach((id) => used.add(id)); }
    const rest = TILE_ORDER.filter((id) => byId.has(id))
      .concat((items || []).map((it) => it.id).filter((id) => !TILE_ORDER.includes(id) && !used.has(id)));
    for (let i = 0; i < rest.length; i += 2) {
      rows.push(rest.slice(i, i + 2).map((id) => cell(byId.get(id), 'tile')));
    }
    return rows;
  }

  function clamp(i, n) { return Math.min(Math.max(i, 0), Math.max(0, n - 1)); }

  function move(rows, pos, dir) {
    if (!rows.length) return { r: 0, c: 0 };
    const r = clamp(pos.r, rows.length);
    const c = clamp(pos.c, rows[r].length);
    if (dir === 'left') return { r, c: clamp(c - 1, rows[r].length) };
    if (dir === 'right') return { r, c: clamp(c + 1, rows[r].length) };
    if (dir !== 'up' && dir !== 'down') return { r, c };
    const nr = clamp(r + (dir === 'up' ? -1 : 1), rows.length);
    if (nr === r) return { r, c };
    const from = rows[r].length;
    const to = rows[nr].length;
    // Keep the horizontal position: the centre of this cell lands in the nearest cell below/above.
    const centre = (c + 0.5) / from;
    return { r: nr, c: clamp(Math.floor(centre * to), to) };
  }

  // Where a cell is, by key (to keep the focus on the same control after a refresh).
  function find(rows, key) {
    for (let r = 0; r < rows.length; r += 1) {
      const c = rows[r].findIndex((cell) => cell.key === key);
      if (c >= 0) return { r, c };
    }
    return null;
  }

  const api = { layout, move, find, TILE_ORDER };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_CC = api;
})(typeof window !== 'undefined' ? window : globalThis);
