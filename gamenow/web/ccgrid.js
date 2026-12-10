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

  // Project actual backend controls into the six Prism categories. Secondary controls
  // stay reachable via Running app or More, with no fabricated actions.
  function dockGroups(items) {
    const map = new Map((items || []).map(it => [it.id, it]));
    const used = new Set(['dismiss']);
    const groups = [];
    const cell = (item, kind = 'tile', key = item.id) =>
      ({ key, id: item.id, arg: item.arg || '', kind, item });
    const take = id => {
      const item = map.get(id);
      if (item) used.add(id);
      return item;
    };
    const row = (...ids) => ids.map(take).filter(Boolean).map(it => cell(it));
    const children = id => {
      const item = take(id);
      if (!item) return [];
      if (!Array.isArray(item.children) || !item.children.length) return [cell(item)];
      return item.children.map(ch => cell(ch, 'tile', ch.arg ? ch.id + ':' + ch.arg : ch.id));
    };
    const add = (id, label, icon, rows, primary) => {
      rows = rows.filter(r => r.length);
      if (rows.length) groups.push({ id, label, icon, rows, primary });
    };
    // A podcast loaded: its own group first (back 10 s, play/pause, forward 30 s, its volume).
    const podcast = take('podcast');
    if (podcast) add('podcast', 'Podcast', 'podcast', layout([podcast]), 'podcast:toggle');
    const running = ['home','switcher','close','kill'].map(take).filter(Boolean);
    add('apps','Running app','switcher',layout(running),'home');
    const output = row('output');
    const vol = take('volume');
    add('audio','Audio','volume',[output,vol ? [cell(vol,'slider')] : []],'volume');
    const media = take('media');
    add('media','Media','playpause',media ? layout([media]) : [],'media:playpause');
    add('capture','Capture','screenshot',[row('screenshot','captures')],'screenshot');
    const keep = row('reskeep'), res = row('resolution'), display = row('refresh','hdr');
    add('display','Display','resolution',[keep,res,display],keep.length ? 'reskeep' : 'refresh');
    add('connections','Network','connections',[children('connections')],'open-page:wifi');
    const power = children('power'), lock = power.filter(c => c.id === 'lock');
    const desktop = row('desktop');
    const rest = (items || []).filter(it => !used.has(it.id));
    // Lock and other existing secondary controls live in More, keeping Power a one-row ribbon.
    add('more','More','dot',layout(rest).concat(lock.length ? [lock] : []),null);
    add('power','Power','power',[power.filter(c => c.id !== 'lock').concat(desktop)],'sleep');
    return groups;
  }
  function primaryPosition(group) {
    if (!group || !group.rows.length) return {r:0,c:0};
    return find(group.rows,group.primary) || {r:group.rows.length-1,c:0};
  }
  function anchor(center,width,viewport,margin) {
    const left = Math.max(margin,Math.min(center-width/2,viewport-width-margin));
    return {left,caret:Math.max(16,Math.min(width-16,center-left))};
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

  // Index is not identity: app switcher and notification children can be reordered on refresh.
  function submenuIndex(previous, index, next) {
    const old = (previous || [])[index];
    const list = next || [];
    if (!old) return clamp(index, list.length);
    const match = list.findIndex((it) => it.id === old.id && String(it.arg || '') === String(old.arg || '') && it.label === old.label);
    return match >= 0 ? match : clamp(index, list.length);
  }

  const api = { layout, move, find, submenuIndex, TILE_ORDER, dockGroups, clamp, primaryPosition, anchor };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_CC = api;
})(typeof window !== 'undefined' ? window : globalThis);
