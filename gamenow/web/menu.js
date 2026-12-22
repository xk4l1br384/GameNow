// GameNow Control Centre: the quick menu over whatever is running. Python sends controller
// input to window.ov.onInput(); actions go back through pywebview.api.action(). The layout and
// movement are in ccgrid.js (tested); this file draws them and carries out the actions.
(function () {
  const CC = window.GN_CC;
  const host = document.getElementById('prism-hud');
  if (!host) return;
  const inline = host.dataset.inline === 'yes';
  const cursorGuard = !inline && window.GN_CURSOR ? window.GN_CURSOR.attach(document) : null;
  const $ = id => host.querySelector('[data-part="' + id + '"]');
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = () => {
    const bridge = window.pywebview && window.pywebview.api;
    if (!bridge) return null;
    return inline ? {state:()=>bridge.menu_state(),action:(id,arg)=>bridge.menu_action(id,arg)} : bridge;
  };
  let active = false, poll = null, frame = null, status = {}, previousFocus = null;

  let top = [];          // the items from Python
  let rows = [];         // the active group's layout (ccgrid.js)
  let groups = [];
  let groupIndex = 0;
  let inPanel = false;
  let pos = { r: 0, c: 0 };
  let sub = null;        // an open submenu: { id, label, items, index }
  let armed = null;      // key of a control waiting for a second A (confirmation)
  let look = {};         // theme and accessibility settings from the launcher
  let loadSequence = 0;  // ignore older asynchronous snapshots
  let opening = false;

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
    exit: '<path d="M10 4H4v16h6M10 12h10m-4-4 4 4-4 4"/>',
    sleep: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    restart: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>',
    shutdown: '<path d="M12 3v8"/><path d="M6.3 7.2a8 8 0 1 0 11.4 0"/>',
    lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.6 16a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1"/>',
    bluetooth: '<path d="m7 7 10 10-5 4V3l5 4L7 17"/>',
    dot: '<circle cx="12" cy="12" r="3"/>',
    podcast: '<circle cx="12" cy="11" r="2.5"/><path d="M8.5 14.5a5 5 0 1 1 7 0M5.8 17.2a8.8 8.8 0 1 1 12.4 0"/><path d="M12 13.5V21"/>',
    back: '<path d="M4 12a8 8 0 1 0 2.3-5.7"/><path d="M4 4v5h5"/><path d="M10.5 10v5M13.5 10h1.5a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-1.5a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1z"/>',
    fwd: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/><path d="M8.5 10h2l-1 2a1.5 1.5 0 1 1-1.4 2M13.5 10h1.5a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-1.5a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1z"/>',
    play: '<path d="M7 5l12 7-12 7z"/>',
    pause: '<path d="M8 5v14M16 5v14"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  };
  const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.dot}</svg>`;

  // Short words for the tiles; the value (e.g. "60 Hz") is the main text where there is one.
  const TILE_TEXT = {
    screenshot: 'Screenshot', connections: 'Wi-Fi & BT', desktop: 'Desktop', exit: 'Exit GameNow', power: 'Power', osk: 'Keyboard',
    reskeep: 'Keep resolution', hdr: 'HDR', home: 'Back to GameNow',
  };

  function renderStatus(next) {
    status = next || {};
    const perf = status.perf || {};
    const html = [['CPU',perf.cpu],['GPU',perf.gpu],['RAM',perf.ram]]
      .filter(([,v]) => v != null && Number.isFinite(Number(v)))
      .map(([k,v]) => '<span class="' + k.toLowerCase() + '">' + k + ' <b>' + Number(v) + '%</b></span>').join('');
    if ($('perf').innerHTML !== html) $('perf').innerHTML = html;
    const network = host.querySelector('.network-readout');
    if (network) network.textContent = networkText();
    scheduleAnchor();
  }
  function networkText() {
    return status.network === 'ethernet' ? 'Ethernet · Connected' : status.network === 'wifi' ? 'Wi-Fi · ' + (status.ssid || 'Connected') : status.network === 'offline' ? 'Offline' : 'Network status unavailable';
  }
  function scheduleAnchor() {
    if (!active || frame !== null) return;
    frame = requestAnimationFrame(() => {
      frame = null;
      const box = host.getBoundingClientRect(), dock = $('dock'), panel = $('panel');
      const selected = dock.children[groupIndex];
      if (!selected || !box.width) return;
      const d = dock.getBoundingClientRect(), b = selected.getBoundingClientRect();
      const center = b.left+b.width/2-box.left;
      const margin = Math.max(12,box.width*.015);
      const a = CC.anchor(center,panel.getBoundingClientRect().width,box.width,margin);
      panel.style.marginLeft = a.left+'px';
      panel.style.setProperty('--caret-x',a.caret+'px');
      const perf = $('perf');
      schedulePreview();
      $('strip').classList.toggle('stacked',perf.children.length>0 && perf.getBoundingClientRect().width+14>d.left-box.left-margin);
    });
  }

  function applyLook() {
    const b = host.dataset;
    b.theme = ['obsidian', 'light', 'night-shift', 'signal-run'].includes(look.theme) ? look.theme : 'obsidian';
    b.text = look.textSize || 'normal';
    b.contrast = look.highContrast ? 'high' : 'normal';
    b.motion = look.reduceMotion ? 'reduce' : 'normal';
    b.accent = look.accent || 'prism';
    b.glow = look.glow || 'balanced';
    scheduleAnchor();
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
    if (cell.kind === 'podslider') {
      const level = Math.max(0, Math.min(100, Number(it.volume) || 0));
      return `<div class="${cls} slider" ${data} role="slider" aria-valuenow="${level}" aria-label="Podcast volume">` +
        `${icon(level ? 'volume' : 'muted')}<div class="bar"><i style="width:${level}%"></i><b style="left:${level}%"></b></div>` +
        `<span class="pct">${level ? `${level}%` : 'Muted'}</span></div>`;
    }
    if (cell.kind === 'pod') {
      const name = cell.arg === 'toggle' ? (it.playing ? 'pause' : 'play') : cell.arg;
      const label = { back: 'Back 10 seconds', fwd: 'Forward 30 seconds', stop: 'Stop podcast',
        toggle: it.playing ? 'Pause' : 'Play' }[cell.arg] || cell.arg;
      if (cell.arg === 'stop') {
        return `<div class="${cls}" ${data}>${icon('stop')}<div class="t"><span class="main">Stop podcast</span></div></div>`;
      }
      return `<div class="${cls} media" ${data} aria-label="${esc(label)}">${icon(name)}</div>`;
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
    const main = isArmed ? `Press ${physicalKey('A')} again` : it.cycle || (id === 'mode' && it.value) || (id === 'hdr' && it.value) ? it.value || name : name;
    const cap = isArmed ? it.confirm + ' · ' + physicalKey('A') + ' again / ' + physicalKey('B') + ' cancel' : it.cycle || id === 'mode' || (id === 'hdr' && it.value) ? it.label : id === 'screenshot' ? 'Save now' : id === 'captures' ? 'Open gallery' : id === 'open-page' ? (it.arg === 'wifi' ? 'Scan & connect' : 'Manage devices') : id === 'reskeep' ? it.hint : '';
    const glyphName = id === 'open-page' ? it.arg : id === 'captures' ? 'screenshot' : id;
    return `<div class="${cls}" ${data}>${icon(glyphName)}<div class="t"><span class="main">${esc(main)}</span>` +
      `${cap ? `<span class="cap">${esc(cap)}</span>` : ''}</div>${it.cycle ? '<span class="step-arrows" aria-hidden="true">‹ ›</span>' : ''}</div>`;
  }

  function renderDock() {
    const dock = $('dock');
    const html = groups.map((group, i) =>
      '<button type="button" tabindex="-1" data-group="' + i + '" class="dock-item' +
      (i === groupIndex ? ' active' : '') + (i === groupIndex && !inPanel ? ' focus' : '') + (group.id === 'power' ? ' power' : '') + '" aria-pressed="' + (i === groupIndex) + '">' +
      icon(group.icon) + '<span>' + esc(group.label) + '</span></button>').join('');
    if (dock.innerHTML !== html) dock.innerHTML = html;
    const selected = dock.children[groupIndex];
    if (selected) selected.scrollIntoView({ inline: 'nearest', block: 'nearest', behavior: 'auto' });
    host.dataset.category = groups[groupIndex] ? groups[groupIndex].id : '';
    scheduleAnchor();
  }

  function selectGroup(index, enter = false) {
    groupIndex = CC.clamp(index, groups.length);
    rows = groups[groupIndex] ? groups[groupIndex].rows : [];
    pos = CC.primaryPosition(groups[groupIndex]);
    sub = null;
    armed = null;
    inPanel = enter && rows.length > 0;
    render();
  }

  // Only the focused row gets a native surface. Keep the icon underneath for
  // unsupported windows. Coordinates are fractions of the active host viewport.
  let previewSeq = 0, previewToken = '', previewFrame = null, lastPreview = '';
  function sendPreview(token, id, box) {
    const bridge = api();
    if (!bridge) return;
    const payload = JSON.stringify({token, seq: ++previewSeq, id, box});
    bridge.action('switch-preview', payload).catch(() => {});
  }
  function clearPreview() {
    if (previewFrame !== null) cancelAnimationFrame(previewFrame);
    previewFrame = null;
    if (previewToken) sendPreview(previewToken, '', null);
    previewToken = lastPreview = '';
  }
  function schedulePreview() {
    const item = active && sub && sub.id === 'switcher' && sub.items[sub.index];
    if (!item || !item.previewToken) return clearPreview();
    if (previewFrame !== null) return;
    previewFrame = requestAnimationFrame(() => {
      previewFrame = null;
      const selected = sub && sub.items[sub.index];
      const slot = $('body').querySelector('.focus .switch-preview');
      if (!slot || !selected || !selected.previewToken) return clearPreview();
      const r = slot.getBoundingClientRect(), body = $('body').getBoundingClientRect();
      if (!r.width || !r.height || r.top < Math.max(0,body.top) || r.left < Math.max(0,body.left)
          || r.right > Math.min(innerWidth,body.right) || r.bottom > Math.min(innerHeight,body.bottom))
        return clearPreview();
      const box = [r.left/innerWidth, r.top/innerHeight, r.right/innerWidth, r.bottom/innerHeight];
      const key = JSON.stringify([selected.previewToken,selected.arg,box]);
      if (key === lastPreview) return;
      lastPreview = key;
      previewToken = selected.previewToken;
      sendPreview(previewToken, selected.arg, box);
    });
  }
  $('body').addEventListener('scroll', schedulePreview, {passive:true});

  function render() {
    if (!sub || sub.id !== 'switcher') clearPreview();
    renderDock();
    if (sub) return renderSub();
    if (!rows.length) {
      $('body').textContent = 'No controls available. Press Back to close.';
      renderHint();
      return;
    }
    const app = rows.find((row) => row.some((c) => ['switcher', 'close', 'kill'].includes(c.id)));
    const closeItem = top.find((it) => it.id === 'close');
    const appName = closeItem ? closeItem.label.replace(/^Close /, '') : '';
    const category = groups[groupIndex] && groups[groupIndex].id;
    const pod = top.find((it) => it.id === 'podcast');
    const info = category === 'podcast' && pod ? podReadout(pod) : category === 'media' ? '<div class="readout">' + icon('playpause') + '<div><b>Media controls</b><small>Track information not connected</small></div></div>' : category === 'connections' ? '<div class="readout">' + icon('connections') + '<b class="network-readout">' + esc(networkText()) + '</b></div>' : '';
    $('body').innerHTML = info + rows.map((row, r) => {
      const cells = row.map((cell, c) => cellHtml(cell, inPanel && r === pos.r && c === pos.c)).join('');
      const html = `<div class="cc-row n${row.length}">${cells}</div>`;
      if (row[0].kind === 'slider' || row[0].kind === 'media' || row[0].kind === 'pod' || row[0].kind === 'podslider') return html;
      if (row === app) {
        const title = appName ? `Running: <b>${esc(appName)}</b>` : 'Apps';
        // The question being confirmed, in full, under the buttons.
        const waiting = row.find((c) => c.key === armed);
        const ask = waiting ? `<p class="cc-confirm" role="alert">${esc(waiting.item.confirm)} Press ${physicalKey('A')} again to confirm, ${physicalKey('B')} to cancel.</p>` : '';
        return `<section class="cc-app"><h4>${title}</h4>${html}${ask}</section>`;
      }
      return html;
    }).join('');
    const focused = $('body').querySelector('.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
    renderHint();
  }

  // The episode playing: artwork (or the podcast icon), title, podcast and time.
  function clock(s) {
    s = Math.max(0, Math.floor(Number(s) || 0));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, '0');
    return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`;
  }
  function podReadout(it) {
    const art = it.art ? `<img src="${esc(it.art)}" alt="">` : `<span class="pod-icon">${icon('podcast')}</span>`;
    const state = it.state === 'error' ? 'Unavailable' : it.state === 'blocked' ? 'Waiting to start' : it.playing ? 'Playing' : it.state === 'ended' ? 'Finished' : 'Paused';
    const time = it.duration ? `${clock(it.position)} / ${clock(it.duration)}` : clock(it.position);
    return `<div class="readout pod-readout">${art}<div><b>${esc(it.label)}</b><small>${esc(it.value)} · ${esc(state)} · ${esc(time)}</small>` +
      `<small>${esc(it.hint || '')}</small></div></div>`;
  }
  document.addEventListener('error', (e) => {
    const img = e.target;
    if (img instanceof HTMLImageElement && img.closest('.pod-readout')) img.outerHTML = `<span class="pod-icon">${icon('podcast')}</span>`;
  }, true);

  function renderSub() {
    const head = `<div class="sub-head">◀ ${esc(sub.label)}</div>`;
    $('body').innerHTML = head + sub.items.map((it, i) => {
      const key = `sub:${i}`;
      const isArmed = armed === key;
      const cls = ['cc-cell', 'sub-item', i === sub.index ? 'focus' : '', isArmed ? 'armed' : '', it.danger ? 'danger' : ''].filter(Boolean).join(' ');
      const cap = isArmed ? `${it.confirm} Press ${physicalKey('A')} again to confirm, ${physicalKey('B')} to cancel.` : it.hint || '';
      const ic = ICONS[it.id] ? it.id : ICONS[it.arg] ? it.arg : 'dot';
      const symbol = it.previewToken ? `<span class="switch-preview">${icon('switcher')}</span>` : icon(ic);
      return `<div class="${cls}" data-sub="${i}">${symbol}<div class="t"><span class="main">${esc(it.label)}</span>` +
        `${cap ? `<span class="cap">${esc(cap)}</span>` : ''}</div></div>`;
    }).join('');
    const focused = $('body').querySelector('.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
    renderHint();
  }

  // Pure focus movement does not rebuild the controls or reset their scroll positions.
  function updateFocus() {
    const body = $('body');
    const old = body.querySelector('.focus');
    const cell = !sub && rows[pos.r] && rows[pos.r][pos.c];
    const next = Array.from(body.querySelectorAll(sub ? '[data-sub]' : '[data-key]')).find((el) =>
      sub ? Number(el.dataset.sub) === sub.index : cell && el.dataset.key === cell.key);
    if (old && old !== next) old.classList.remove('focus');
    schedulePreview();
    if (next) { next.classList.add('focus'); next.scrollIntoView({ block: 'nearest', behavior: 'auto' }); }
    renderHint();
  }

  function physicalKey(key) {
    return look.swapAB && (key === 'A' || key === 'B') ? (key === 'A' ? 'B' : 'A') : key;
  }
  function glyph(key) { return `<span class="pad">${esc(physicalKey(key))}</span>`; }
  function renderHint() {
    const cell = !sub && rows[pos.r] && rows[pos.r][pos.c];
    const parts = [[glyph('A'), armed ? 'Confirm' : 'Select']];
    if (inPanel && cell && (cell.kind === 'slider' || cell.kind === 'podslider' || cell.item.cycle)) parts.push([glyph('◀▶'), 'Adjust']);
    parts.push([glyph('B'), armed ? 'Cancel' : inPanel ? 'Back' : 'Close']);
    if (inPanel && cell && (cell.kind === 'slider' || cell.kind === 'podslider')) parts.push([glyph('Y'), 'Mute']);
    if (!inPanel) {
      parts.length = 0;
      parts.push([glyph('◀▶'), 'Choose category'], [glyph('A'), 'Open'], [glyph('B'), 'Close']);
    }
    const html = parts.map(([g, label]) => `<span class="h">${g}${esc(label)}</span>`).join('');
    if ($('hint').innerHTML !== html) $('hint').innerHTML = html;
  }

  // --- data and actions -------------------------------------------------------------------

  async function load(keep) {
    const sequence = ++loadSequence;
    let state;
    try { state = await api().state(); } catch (err) {
      if (active && sequence === loadSequence) { opening = false; flash('Could not load controls. Close and reopen the menu.'); }
      return;
    }
    if (!active || sequence !== loadSequence) return;
    lastPreview = '';
    opening = false;
    armed = null;  // a confirmation belongs only to the snapshot the user saw
    const key = keep && rows[pos.r] && rows[pos.r][pos.c] ? rows[pos.r][pos.c].key : null;
    const groupId = keep && groups[groupIndex] ? groups[groupIndex].id
      : (state.items || []).some((it) => it.id === 'podcast') ? 'podcast' : 'audio';
    top = state.items || [];
    look = state.look || look;
    applyLook();
    groups = CC.dockGroups(top);
    const nextGroup = groups.findIndex(g => g.id === groupId);
    groupIndex = nextGroup >= 0 ? nextGroup : 0;
    rows = groups[groupIndex] ? groups[groupIndex].rows : [];
    if (!keep || nextGroup < 0 || !rows.length) inPanel = false;
    pos = (key && CC.find(rows, key)) || CC.primaryPosition(groups[groupIndex]);
    if (sub) {
      const fresh = top.find((it) => it.id === sub.id);
      if (keep && fresh && fresh.children && fresh.children.length) sub = { ...sub, items: fresh.children, index: CC.submenuIndex(sub.items, sub.index, fresh.children) };
      else sub = null;
    }
    renderStatus(state.status || {});
    render();
  }

  function act(id, arg) {
    if (!active || !api()) return Promise.resolve();
    const generation = loadSequence;
    return api().action(id, arg || '').then((r) => {
      if (!active || generation !== loadSequence) return;
      if (r && r.volume) {   // update the bar in place, no reload
        const it = top.find((x) => x.id === 'volume');
        if (it) { Object.assign(it, r.volume); render(); }
      }
      if (r && r.podcast) {   // the podcast's new state, in place
        const i = top.findIndex((x) => x.id === 'podcast');
        if (i >= 0) { top[i] = r.podcast; groups.forEach((g) => g.rows.forEach((row) => row.forEach((c) => { if (c.id === 'podcast') c.item = r.podcast; }))); render(); }
      }
      if (r && r.status) renderStatus(r.status);
      if (r && r.message) flash(r.message);
      if (r && r.refresh) return load(true);
    }).catch(() => { if (active && generation === loadSequence) flash('Control unavailable. Please try again.'); });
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
    if (cell.kind === 'podslider') return act('podcast', 'mute');
    if (cell.kind === 'pod') return act('podcast', cell.arg);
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
    if (!active) return;
    if (cursorGuard) cursorGuard.onControllerInput();
    if (inline && window.gn && window.gn.menuActivity) window.gn.menuActivity();
    if (name === 'menu') return act('dismiss');
    if (opening) { if (name === 'b') act('dismiss'); return; }
    if (!inPanel) {
      if (name === 'left' || name === 'right') {
        const next = groups.length ? (groupIndex + (name === 'left' ? -1 : 1) + groups.length) % groups.length : 0;
        if (next !== groupIndex) selectGroup(next);
      } else if ((name === 'up' || name === 'a') && rows.length) {
        inPanel = true; pos = CC.primaryPosition(groups[groupIndex]); render();
      } else if (name === 'b') act('dismiss');
      return;
    }
    if (sub) {
      if (name === 'up' || name === 'down') {
        sub.index = Math.min(Math.max(sub.index + (name === 'up' ? -1 : 1), 0), sub.items.length - 1);
        const wasArmed = armed !== null;
        armed = null;
        if (wasArmed) render(); else updateFocus();
      } else if (name === 'a') activateSub();
      else if (name === 'b') { if (armed) { armed = null; render(); } else closeSub(); }
      return;
    }
    const cell = rows[pos.r] && rows[pos.r][pos.c];
    if (cell && cell.kind === 'slider' && name === 'y') return act('volume', 'mute');
    if (cell && cell.kind === 'podslider' && name === 'y') return act('podcast', 'mute');
    if (cell && cell.kind === 'podslider' && (name === 'left' || name === 'right')) {
      return act('podcast', name === 'left' ? 'vol-down' : 'vol-up');
    }
    if (cell && cell.item.cycle && (name === 'left' || name === 'right')) return act(cell.id, name === 'left' ? 'prev' : 'next');
    if (cell && cell.kind === 'slider' && (name === 'left' || name === 'right')) {
      return act('volume', name === 'left' ? 'down' : 'up');
    }
    if (['up', 'down', 'left', 'right'].includes(name)) {
      if (name === 'down' && pos.r === rows.length - 1) {
        inPanel = false; armed = null; render(); return;
      }
      const next = CC.move(rows, pos, name);
      if (next.r !== pos.r || next.c !== pos.c) {
        pos = next;
        const wasArmed = armed !== null;
        armed = null;
        if (wasArmed) render(); else updateFocus();
      }
    } else if (name === 'a') {
      if (cell) activateCell(cell);
    } else if (name === 'b') {
      if (armed) { armed = null; render(); } else { inPanel = false; render(); }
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
    if (opening) return;
    if (!inPanel) { const el = ev.target.closest('[data-key]'); if (!el) return; const found = CC.find(rows, el.dataset.key); if (!found) return; inPanel = true; pos = found; render(); return; }
    if (ev.target.closest('.sub-head')) return closeSub();
    const subEl = ev.target.closest('[data-sub]');
    if (subEl && sub) {
      const index = Number(subEl.dataset.sub);
      if (index !== sub.index) {
        const wasArmed = armed !== null;
        armed = null;
        sub.index = index;
        if (wasArmed) render(); else updateFocus();
      }
      return activateSub();
    }
    const el = ev.target.closest('[data-key]');
    if (!el) return;
    const found = CC.find(rows, el.dataset.key);
    if (!found) return;
    if (found.r !== pos.r || found.c !== pos.c) {
      const wasArmed = armed !== null;
      armed = null;
      pos = found;
      if (wasArmed) render(); else updateFocus();
    }
    activateCell(rows[pos.r][pos.c]);
  });
  $('dock').addEventListener('click', (ev) => {
    if (opening) return;
    const el = ev.target.closest('[data-group]');
    if (el) selectGroup(Number(el.dataset.group), true);
  });
  document.addEventListener('keydown', (ev) => {
    if (!active) return;
    const name = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
      Enter: 'a', Escape: 'b', Backspace: 'b', y: 'y', Y: 'y' }[ev.key];
    ev.preventDefault(); ev.stopImmediatePropagation();
    if (name && !(ev.repeat && ['a','b','y'].includes(name))) onInput(name);
  }, true);
  window.addEventListener('resize', scheduleAnchor);

  // A short note under the header, e.g. when Windows refused a change.
  let flashTimer = null;
  function flash(text) {
    $('note').textContent = text;
    $('note').classList.add('show');
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => $('note').classList.remove('show'), 4000);
    scheduleAnchor();
  }

  function close() {
    clearPreview();
    const wasActive = active;
    active=false; opening=false; loadSequence++;
    clearInterval(poll); poll=null; clearTimeout(flashTimer);
    if (frame !== null) cancelAnimationFrame(frame);
    frame=null; host.hidden=true; host.dataset.category='';
    if (inline) {
      document.body.classList.remove('prism-open');
      if (wasActive && previousFocus && previousFocus.isConnected) previousFocus.focus({preventScroll:true});
      previousFocus=null;
      if (window.gn && window.gn.menuActivity) window.gn.menuActivity();
    }
  }
  function open() {
    if (active) return;
    if (cursorGuard) cursorGuard.onRestore();
    previousFocus=inline ? document.activeElement : null;
    active=true; host.hidden=false;
    host.tabIndex=-1; host.focus({preventScroll:true});
    if (inline) {
      document.body.classList.add('prism-open');
      if (window.gn && window.gn.menuActivity) window.gn.menuActivity();
    }
    armed=null; sub=null; top=[]; rows=[]; groups=[]; groupIndex=0;
    pos={r:0,c:0}; inPanel=false; opening=true;
    $('dock').innerHTML=''; $('perf').innerHTML=''; $('note').classList.remove('show');
    $('body').textContent='Loading controls…'; renderHint();
    clearInterval(poll);
    poll=setInterval(()=>{
      if (!active || !api()) return;
      const generation=loadSequence;
      api().action('status','').then(r=>{if(active && generation===loadSequence && r && r.status)renderStatus(r.status);}).catch(()=>{});
    },3000);
    load(false);
  }
  window.ov={onInput,open,close,isOpen:()=>active,reload:()=>{if(active)load(true);}};
  if (!inline && host.dataset.demo==='yes') open();
})();
