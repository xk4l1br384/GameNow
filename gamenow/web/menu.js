// GameNow quick menu: a drawer over whatever is running. Python sends controller input to
// window.ov.onInput(); actions go back through pywebview.api.action().
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = () => window.pywebview.api;

  let items = [];       // what is shown: the top level, or a submenu's children
  let top = [];         // the top-level items from Python
  let parent = null;    // id of the open submenu, or null
  let parentIndex = 0;  // where to return to in the top level
  let index = 0;
  let armed = null;   // id of an item waiting for a second A (confirmation)

  function clock() {
    $('clock').textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  }

  const BATTERY_TEXT = { full: 'Full', medium: 'Medium', low: 'Low', empty: 'Empty', wired: 'Wired' };
  function renderStatus(status) {
    const parts = (status.pads || []).map((p) => {
      const text = BATTERY_TEXT[p.battery] || '';
      const warn = p.battery === 'low' || p.battery === 'empty';
      return `<span class="${warn ? 'warn' : ''}">\u{1F3AE}${status.pads.length > 1 ? p.slot : ''} ${esc(text)}</span>`;
    });
    let net = { wifi: 'Wi-Fi', ethernet: 'Ethernet', offline: 'Offline' }[status.network];
    if (status.network === 'wifi' && status.ssid) {
      net = esc(status.ssid) + (status.signal != null ? ` <em>${Number(status.signal)}%</em>` : '');
    }
    if (net) parts.push(`<span class="${status.network === 'offline' ? 'warn' : ''}">${net}</span>`);
    $('status').innerHTML = parts.join('');
    const perf = status.perf || {};
    $('perf').innerHTML = [['CPU', perf.cpu], ['GPU', perf.gpu], ['RAM', perf.ram]]
      .filter(([, v]) => v != null)
      .map(([k, v]) => `<span class="${v >= 90 ? 'hot' : ''}">${k} <b>${Number(v)}%</b></span>`).join('');
  }

  // Volume with an exact level gets a bar and a percentage; without one (no Core Audio)
  // it is just arrows and the media keys move it.
  function slider(it) {
    if (it.level == null) return { right: '<span class="arrows">◀ ▶</span>', below: '' };
    const level = Math.max(0, Math.min(100, Number(it.level)));
    return {
      right: `<span class="value${it.muted ? ' muted' : ''}">${it.muted ? 'Muted' : level + '%'}</span>`,
      below: `<div class="bar${it.muted ? ' muted' : ''}"><i style="width:${level}%"></i></div>`,
    };
  }

  function render() {
    const back = parent ? `<li class="crumb">◀ ${esc((top.find((t) => t.id === parent) || {}).label || '')}</li>` : '';
    $('items').innerHTML = back + items.map((it, i) => {
      const cls = ['item', i === index ? 'focus' : '', armed === it.id ? 'armed' : '', it.danger ? 'danger' : '']
        .filter(Boolean).join(' ');
      const hint = armed === it.id ? `${esc(it.confirm)} Press A again to confirm.` : esc(it.hint || '');
      const sl = it.slider ? slider(it) : null;
      const right = sl ? sl.right
        : it.children ? '<span class="arrows">▶</span>'
          : it.value && !it.cycle ? `<span class="value">${esc(it.value)}</span>` : '';
      return `<li class="${cls}" data-i="${i}"><span class="icon">${esc(it.icon || '')}</span>` +
        `<div class="text"><div class="label">${esc(it.label)}</div>${hint ? `<div class="hint">${hint}</div>` : ''}` +
        `${sl ? sl.below : ''}${it.cycle ? `<div class="choice"><span>◀</span><b>${esc(it.value || '')}</b><span>▶</span></div>` : ''}` +
        `</div>${right}</li>`;
    }).join('');
    $('hint').innerHTML = parent ? 'A select · B back' : 'A select · B close';
    const focused = $('items').querySelector('.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
  }

  async function load(keepIndex) {
    const state = await api().state();
    const id = items[index] && items[index].id;
    top = state.items || [];
    const sub = keepIndex && parent && top.find((it) => it.id === parent);
    if (!sub) parent = null;
    items = sub ? sub.children : top;
    index = keepIndex ? Math.max(0, items.findIndex((it) => it.id === id)) : 0;
    renderStatus(state.status || {});
    render();
  }

  function act(id, arg) {
    return api().action(id, arg || '').then((r) => {
      if (r && r.volume) {   // update the bar in place, no reload
        const it = items.find((x) => x.id === 'volume');
        if (it) { Object.assign(it, r.volume); render(); }
      }
      if (r && r.status) renderStatus(r.status);
      if (r && r.message) flash(r.message);
      if (r && r.refresh) return load(true);
    });
  }

  function activate() {
    const it = items[index];
    if (!it) return;
    if (it.slider) return act(it.id, 'mute');
    if (it.cycle) return act(it.id, 'next');
    if (it.children) { parent = it.id; parentIndex = index; items = it.children; index = 0; armed = null; return render(); }
    if (it.confirm && armed !== it.id) { armed = it.id; return render(); }
    armed = null;
    act(it.id, it.arg);
  }

  function onInput(name) {
    const it = items[index];
    if (name === 'up' || name === 'down') {
      index = Math.min(Math.max(index + (name === 'up' ? -1 : 1), 0), items.length - 1);
      armed = null;
      render();
    } else if ((name === 'left' || name === 'right') && it && it.slider) {
      act(it.id, name === 'left' ? 'down' : 'up');
    } else if ((name === 'left' || name === 'right') && it && it.cycle) {
      act(it.id, name === 'left' ? 'prev' : 'next');
    } else if (name === 'a') {
      activate();
    } else if (name === 'b') {
      if (armed) { armed = null; render(); } else if (parent) closeSub(); else act('dismiss');
    }
  }

  function closeSub() {
    parent = null;
    items = top;
    index = parentIndex;
    render();
  }

  $('items').addEventListener('click', (ev) => {
    if (ev.target.closest('.crumb')) return closeSub();
    const li = ev.target.closest('.item');
    if (!li) return;
    index = Number(li.dataset.i);
    activate();
  });
  document.addEventListener('keydown', (ev) => {
    const name = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
      Enter: 'a', Escape: 'b' }[ev.key];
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
    open: () => { armed = null; parent = null; clock(); load(false); },
    reload: () => load(true),
  };
  clock();
  setInterval(clock, 10000);
  const start = () => load(false);
  if (window.pywebview && window.pywebview.api) start();
  else window.addEventListener('pywebviewready', start);
})();
