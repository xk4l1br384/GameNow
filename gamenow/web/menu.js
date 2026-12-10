// GameNow Control Centre: the quick menu over whatever is running. Python sends controller
// input to window.ov.onInput(); actions go back through pywebview.api.action(). The layout and
// movement are in ccgrid.js (tested); this file draws them and carries out the actions.
(function () {
  const CC = window.GN_CC;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = () => window.pywebview.api;

  let top = [];          // the items from Python
  let rows = [];         // the Control Centre layout (ccgrid.js)
  let pos = { r: 0, c: 0 };
  let sub = null;        // an open submenu: { id, label, items, index }
  let armed = null;      // key of a control waiting for a second A (confirmation)
  let look = {};         // theme and accessibility settings from the launcher

  const ICONS = {
    home: '<path d="M3.5 11 12 4l8.5 7"/><path d="M6 9.5V20h4.5v-5.5h3V20H18V9.5"/>',
    volume: '<path d="M4 9.5h3.5L12 5v14l-4.5-4.5H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
    muted: '<path d="M4 9.5h3.5L12 5v14l-4.5-4.5H4z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/>',
    prev: '<path d="M6 5v14"/><path d="M19 5 9 12l10 7z"/>',
    playpause: '<path d="M4 5l8 7-8 7z"/><path d="M15 5v14M20 5v14"/>',
    next: '<path d="M18 5v14"/><path d="M5 5l10 7-10 7z"/>',
    switcher: '<rect x="3" y="4" width="13" height="10" rx="2"/><path d="M8 18h11a2 2 0 0 0 2-2V9"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    kill: '<path d="M12 3 2.5 20h19z"/><path d="M12 10v4.5M12 17.5h.01"/>',
    screenshot: '<path d="M4 8.5A2.5 2.5 0 0 1 6.5 6H8l1.5-2h5L16 6h1.5A2.5 2.5 0 0 1 20 8.5v8a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 16.5z"/><circle cx="12" cy="12.5" r="3.5"/>',
    refresh: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>',
    resolution: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    reskeep: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    connections: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.6 16a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1"/>',
    hdr: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    output: '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
    notices: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    mode: '<rect x="2.5" y="7" width="19" height="10.5" rx="5"/><path d="M7.5 12.2h3M9 10.7v3"/><circle cx="15.6" cy="11" r=".9"/><circle cx="17.6" cy="13.4" r=".9"/>',
    osk: '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    power: '<path d="M12 3v8"/><path d="M6.3 7.2a8 8 0 1 0 11.4 0"/>',
    desktop: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    sleep: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    restart: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>',
    shutdown: '<path d="M12 3v8"/><path d="M6.3 7.2a8 8 0 1 0 11.4 0"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.6 16a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1"/>',
    bluetooth: '<path d="m7 7 10 10-5 4V3l5 4L7 17"/>',
    dot: '<circle cx="12" cy="12" r="3"/>',
    back: '<path d="M4 12a8 8 0 1 0 2.3-5.7"/><path d="M4 4v5h5"/><path d="M10.5 10v5M13.5 10h1.5a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-1.5a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1z"/>',
    fwd: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/><path d="M8.5 10h2l-1 2a1.5 1.5 0 1 1-1.4 2M13.5 10h1.5a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-1.5a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1z"/>',
    play: '<path d="M7 5l12 7-12 7z"/>',
    pause: '<path d="M8 5v14M16 5v14"/>',
    podcast: '<circle cx="12" cy="11" r="2.5"/><path d="M8.5 14.5a5 5 0 1 1 7 0M5.8 17.2a8.8 8.8 0 1 1 12.4 0"/><path d="M12 13.5V21"/>',
  };
  const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.dot}</svg>`;

  // Short words for the tiles; the value (e.g. "60 Hz") is the main text where there is one.
  const TILE_TEXT = {
    screenshot: 'Screenshot', connections: 'Wi-Fi & BT', desktop: 'Desktop', power: 'Power', osk: 'Keyboard',
    reskeep: 'Keep resolution', hdr: 'HDR', home: 'Back to GameNow',
  };

  function clock() {
    $('clock').textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  }

  const BATTERY = { full: 4, medium: 3, low: 2, empty: 1 };
  function renderStatus(status) {
    const pads = status.pads || [];
    const parts = pads.map((p) => {
      const warn = p.battery === 'low' || p.battery === 'empty';
      const level = p.battery === 'wired' ? '⚡' : BATTERY[p.battery] ? `<i class="bat b${BATTERY[p.battery]}"></i>` : '';
      return `<span class="${warn ? 'warn' : ''}" aria-label="Controller ${p.slot}: ${esc(p.battery)}">${icon('mode')}` +
        `${pads.length > 1 ? `<sub>${p.slot}</sub>` : ''}${level}</span>`;
    });
    if (status.network === 'wifi') parts.push(`<span aria-label="Wi-Fi${status.signal != null ? ` ${Number(status.signal)}%` : ''}">${icon('wifi')}</span>`);
    else if (status.network === 'offline') parts.push('<span class="warn">Offline</span>');
    $('status').innerHTML = parts.join('');
    const perf = status.perf || {};
    $('perf').innerHTML = [['CPU', perf.cpu], ['GPU', perf.gpu], ['RAM', perf.ram]]
      .filter(([, v]) => v != null)
      .map(([k, v]) => `<span class="${v >= 90 ? 'hot' : ''}">${k} <b>${Number(v)}%</b></span>`).join('');
  }

  function applyLook() {
    const b = document.body.dataset;
    b.theme = ['obsidian', 'dark', 'light'].includes(look.theme) ? look.theme : 'obsidian';
    b.text = look.textSize || 'normal';
    b.contrast = look.highContrast ? 'high' : 'normal';
    b.motion = look.reduceMotion ? 'reduce' : 'normal';
  }

  // --- drawing ---------------------------------------------------------------------------

  function cellHtml(cell, focus) {
    const it = cell.item;
    const isArmed = armed === cell.key;
    const cls = ['cc-cell', cell.kind, focus ? 'focus' : '', isArmed ? 'armed' : '', it.danger ? 'danger' : '',
      cell.kind === 'slider' && it.muted ? 'muted' : ''].filter(Boolean).join(' ');
    const data = `data-key="${esc(cell.key)}"`;
    if (cell.kind === 'slider') {
      if (it.level == null) {
        return `<div class="${cls}" ${data}>${icon('volume')}<div class="t"><span class="main">Volume</span>` +
          '<span class="cap">Left / right to change</span></div></div>';
      }
      const level = Math.max(0, Math.min(100, Number(it.level)));
      return `<div class="${cls}" ${data} role="slider" aria-valuenow="${level}" aria-label="Volume">` +
        `${icon(it.muted ? 'muted' : 'volume')}<div class="bar"><i style="width:${level}%"></i><b style="left:${level}%"></b></div>` +
        `<span class="pct">${it.muted ? 'Muted' : `${level}%`}</span></div>`;
    }
    if (cell.kind === 'pod') {
      const name = cell.arg === 'toggle' ? (it.playing ? 'pause' : 'play') : cell.arg;
      const label = { back: 'Back 10 seconds', fwd: 'Forward 30 seconds', toggle: it.playing ? 'Pause' : 'Play' }[cell.arg];
      return `<div class="${cls}" ${data} aria-label="${esc(label)}">${icon(name)}</div>`;
    }
    if (cell.kind === 'podslider') {
      const level = Math.max(0, Math.min(100, Number(it.volume) || 0));
      return `<div class="${cls.replace('podslider', 'slider podslider')}${level ? '' : ' muted'}" ${data} role="slider" aria-valuenow="${level}" aria-label="Podcast volume">` +
        `${icon(level ? 'volume' : 'muted')}<div class="bar"><i style="width:${level}%"></i><b style="left:${level}%"></b></div>` +
        `<span class="pct">${level ? `${level}%` : 'Muted'}</span></div>`;
    }
    if (cell.kind === 'media') {
      return `<div class="${cls}" ${data} aria-label="${esc(it.label)}">${icon(cell.arg)}</div>`;
    }
    const id = it.id;
    if (cell.kind === 'button') {
      const word = { home: 'Back to GameNow', switcher: 'Switch', close: 'Close', kill: 'Force close' }[id] || it.label;
      const text = isArmed ? 'Confirm' : word;
      return `<div class="${cls}" ${data}>${icon(id)}<div class="t"><span class="main">${esc(text)}</span></div></div>`;
    }
    // Tiles: the value where there is one ("60 Hz"), with what it is underneath.
    const name = TILE_TEXT[id] || it.label;
    const main = isArmed ? 'Press A again' : it.cycle || (id === 'mode' && it.value) || (id === 'hdr' && it.value) ? it.value || name : name;
    const cap = isArmed ? it.confirm : it.cycle || id === 'mode' || (id === 'hdr' && it.value) ? it.label : id === 'reskeep' ? it.hint : '';
    return `<div class="${cls}" ${data}>${icon(id)}<div class="t"><span class="main">${esc(main)}</span>` +
      `${cap ? `<span class="cap">${esc(cap)}</span>` : ''}</div></div>`;
  }

  function render() {
    if (sub) return renderSub();
    const app = rows.find((row) => row.some((c) => ['switcher', 'close', 'kill'].includes(c.id)));
    const closeItem = top.find((it) => it.id === 'close');
    const appName = closeItem ? closeItem.label.replace(/^Close /, '') : '';
    let firstTile = true;
    $('body').innerHTML = rows.map((row, r) => {
      const cells = row.map((cell, c) => cellHtml(cell, r === pos.r && c === pos.c)).join('');
      const html = `<div class="cc-row n${row.length}">${cells}</div>`;
      if (row[0].kind === 'pod') return podHead(row[0].item) + html;
      if (row[0].kind === 'podslider') return `${html}</section>`;
      if (row[0].kind === 'slider') return `<div class="cc-label">${top.some((it) => it.id === 'podcast') ? 'System volume' : 'Volume'}</div>${html}`;
      if (row === app) {
        const title = appName ? `Running: <b>${esc(appName)}</b>` : 'Apps';
        // The question being confirmed, in full, under the buttons.
        const waiting = row.find((c) => c.key === armed);
        const ask = waiting ? `<p class="cc-confirm" role="alert">${esc(waiting.item.confirm)} Press A again to confirm, B to cancel.</p>` : '';
        return `<section class="cc-app"><h4>${title}</h4>${html}${ask}</section>`;
      }
      if (row[0].kind === 'tile' && firstTile) { firstTile = false; return `<div class="cc-tiles-start"></div>${html}`; }
      return html;
    }).join('');
    const focused = $('body').querySelector('.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
    renderHint();
  }

  // The podcast playing: artwork, what it is, how far along. Its controls follow.
  function clockOf(seconds) {
    const s = Math.max(0, Math.floor(Number(seconds) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = String(s % 60).padStart(2, '0');
    return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`;
  }
  // Podcast artwork that can't be fetched shows the podcast icon instead of a broken image.
  document.addEventListener('error', (e) => {
    const img = e.target;
    if (img instanceof HTMLImageElement && img.closest('.pod-head')) {
      img.outerHTML = `<span class="pod-art">${icon('podcast')}</span>`;
    }
  }, true);
  function podHead(it) {
    const pct = it.duration ? Math.min(100, Math.round((it.position / it.duration) * 100)) : 0;
    return '<section class="cc-pod"><div class="pod-head">' +
      (it.art ? `<img src="${esc(it.art)}" alt="">` : `<span class="pod-art">${icon('podcast')}</span>`) +
      `<div class="t"><span class="cap">${it.playing ? 'Podcast playing' : 'Podcast paused'}</span>` +
      `<span class="main">${esc(it.label)}</span><span class="cap">${esc(it.value || '')}</span>` +
      `<div class="pod-bar"><i style="width:${pct}%"></i></div>` +
      `<span class="cap">${clockOf(it.position)}${it.duration ? ` / ${clockOf(it.duration)}` : ''}</span></div></div>`;
  }

  function renderSub() {
    const head = `<div class="sub-head">◀ ${esc(sub.label)}</div>`;
    $('body').innerHTML = head + sub.items.map((it, i) => {
      const key = `sub:${i}`;
      const isArmed = armed === key;
      const cls = ['cc-cell', 'sub-item', i === sub.index ? 'focus' : '', isArmed ? 'armed' : '', it.danger ? 'danger' : ''].filter(Boolean).join(' ');
      const cap = isArmed ? `${it.confirm} Press A again to confirm.` : it.hint || '';
      const ic = ICONS[it.id] ? it.id : ICONS[it.arg] ? it.arg : 'dot';
      return `<div class="${cls}" data-sub="${i}">${icon(ic)}<div class="t"><span class="main">${esc(it.label)}</span>` +
        `${cap ? `<span class="cap">${esc(cap)}</span>` : ''}</div></div>`;
    }).join('');
    const focused = $('body').querySelector('.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
    renderHint();
  }

  function glyph(key) {
    const swap = look.swapAB && (key === 'A' || key === 'B') ? (key === 'A' ? 'B' : 'A') : key;
    return `<span class="pad">${esc(swap)}</span>`;
  }
  function renderHint() {
    const cell = !sub && rows[pos.r] && rows[pos.r][pos.c];
    const parts = [[glyph('A'), 'Select']];
    if (cell && (cell.kind === 'slider' || cell.kind === 'podslider')) parts.push([glyph('◀▶'), 'Adjust']);
    parts.push([glyph('B'), sub ? 'Back' : 'Close']);
    $('hint').innerHTML = parts.map(([g, label]) => `<span class="h">${g}${esc(label)}</span>`).join('');
  }

  // --- data and actions -------------------------------------------------------------------

  async function load(keep) {
    const state = await api().state();
    const key = keep && rows[pos.r] && rows[pos.r][pos.c] ? rows[pos.r][pos.c].key : null;
    top = state.items || [];
    look = state.look || look;
    applyLook();
    rows = CC.layout(top);
    pos = (key && CC.find(rows, key)) || { r: 0, c: 0 };
    if (sub) {
      const fresh = top.find((it) => it.id === sub.id);
      if (keep && fresh && fresh.children && fresh.children.length) sub = { ...sub, items: fresh.children, index: Math.min(sub.index, fresh.children.length - 1) };
      else sub = null;
    }
    renderStatus(state.status || {});
    render();
  }

  function act(id, arg) {
    return api().action(id, arg || '').then((r) => {
      if (r && r.volume) {   // update the bar in place, no reload
        const it = top.find((x) => x.id === 'volume');
        if (it) { Object.assign(it, r.volume); render(); }
      }
      if (r && r.podcast) {   // the podcast's new state, drawn in place
        const it = top.find((x) => x.id === 'podcast');
        if (it) { Object.assign(it, r.podcast); render(); }
      }
      if (r && r.status) renderStatus(r.status);
      if (r && r.message) flash(r.message);
      if (r && r.refresh) return load(true);
    });
  }

  function pressed() {
    const el = $('body').querySelector('.focus');
    if (!el) return;
    el.classList.add('pressed');
    setTimeout(() => el.classList.remove('pressed'), 130);
  }

  function activateCell(cell) {
    const it = cell.item;
    pressed();
    if (cell.kind === 'slider') return act('volume', 'mute');
    if (cell.kind === 'pod') return act('podcast', cell.arg);
    if (cell.kind === 'podslider') return act('podcast', 'mute');
    if (cell.kind === 'media') return act(cell.id, cell.arg);
    if (it.children) {
      sub = { id: it.id, label: it.label, items: it.children, index: 0 };
      armed = null;
      return render();
    }
    if (it.cycle) return act(it.id, 'next');
    if (it.confirm && armed !== cell.key) { armed = cell.key; return render(); }
    armed = null;
    return act(it.id, cell.arg || it.arg);
  }

  function activateSub() {
    const it = sub.items[sub.index];
    if (!it) return;
    pressed();
    const key = `sub:${sub.index}`;
    if (it.confirm && armed !== key) { armed = key; return render(); }
    armed = null;
    act(it.id, it.arg);
  }

  function onInput(name) {
    if (sub) {
      if (name === 'up' || name === 'down') {
        sub.index = Math.min(Math.max(sub.index + (name === 'up' ? -1 : 1), 0), sub.items.length - 1);
        armed = null;
        render();
      } else if (name === 'a') activateSub();
      else if (name === 'b') { if (armed) { armed = null; render(); } else closeSub(); }
      return;
    }
    const cell = rows[pos.r] && rows[pos.r][pos.c];
    if (cell && cell.kind === 'slider' && (name === 'left' || name === 'right')) {
      return act('volume', name === 'left' ? 'down' : 'up');
    }
    if (cell && cell.kind === 'podslider' && (name === 'left' || name === 'right')) {
      return act('podcast', name === 'left' ? 'vol-down' : 'vol-up');
    }
    if (['up', 'down', 'left', 'right'].includes(name)) {
      const next = CC.move(rows, pos, name);
      if (next.r !== pos.r || next.c !== pos.c) { pos = next; armed = null; render(); }
    } else if (name === 'a') {
      if (cell) activateCell(cell);
    } else if (name === 'b') {
      if (armed) { armed = null; render(); } else act('dismiss');
    }
  }

  function closeSub() {
    const key = sub && sub.id;
    sub = null;
    armed = null;
    pos = (key && CC.find(rows, key)) || pos;
    render();
  }

  // --- mouse and keyboard -------------------------------------------------------------------

  $('body').addEventListener('click', (ev) => {
    if (ev.target.closest('.sub-head')) return closeSub();
    const subEl = ev.target.closest('[data-sub]');
    if (subEl && sub) { sub.index = Number(subEl.dataset.sub); return activateSub(); }
    const el = ev.target.closest('[data-key]');
    if (!el) return;
    const found = CC.find(rows, el.dataset.key);
    if (!found) return;
    pos = found;
    activateCell(rows[pos.r][pos.c]);
  });
  document.addEventListener('keydown', (ev) => {
    const name = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
      Enter: 'a', Escape: 'b', Backspace: 'b' }[ev.key];
    if (name) { ev.preventDefault(); onInput(name); }
  });

  // A short note under the header, e.g. when Windows refused a change.
  let flashTimer = null;
  function flash(text) {
    $('note').textContent = text;
    $('note').classList.add('show');
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => $('note').classList.remove('show'), 4000);
  }

  // CPU / GPU / RAM refresh while the menu is open.
  setInterval(() => {
    if (document.hidden || !window.pywebview || !api()) return;
    api().action('status', '').then((r) => { if (r && r.status) renderStatus(r.status); }).catch(() => {});
  }, 3000);

  window.ov = {
    onInput,
    open: () => { armed = null; sub = null; pos = { r: 0, c: 0 }; clock(); load(false); },
    reload: () => load(true),
  };
  clock();
  setInterval(clock, 10000);
  const start = () => load(false);
  if (window.pywebview && window.pywebview.api) start();
  else window.addEventListener('pywebviewready', start);
})();
