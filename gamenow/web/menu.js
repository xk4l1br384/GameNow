// GameNow quick menu: a drawer over whatever is running. Python sends controller input to
// window.ov.onInput(); actions go back through pywebview.api.action().
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = () => window.pywebview.api;

  let items = [];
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
    const net = { wifi: 'Wi-Fi', ethernet: 'Ethernet', offline: 'Offline' }[status.network];
    if (net) parts.push(`<span class="${status.network === 'offline' ? 'warn' : ''}">${net}</span>`);
    $('status').innerHTML = parts.join('');
  }

  function render() {
    $('items').innerHTML = items.map((it, i) => {
      const cls = ['item', i === index ? 'focus' : '', armed === it.id ? 'armed' : ''].filter(Boolean).join(' ');
      const hint = armed === it.id ? `${esc(it.confirm)} Press A again to confirm.` : esc(it.hint || '');
      const right = it.slider ? '<span class="arrows">◀ ▶</span>'
        : it.value ? `<span class="value">${esc(it.value)}</span>` : '';
      return `<li class="${cls}" data-i="${i}"><span class="icon">${esc(it.icon || '')}</span>` +
        `<div class="text"><div class="label">${esc(it.label)}</div>${hint ? `<div class="hint">${hint}</div>` : ''}</div>` +
        `${right}</li>`;
    }).join('');
    const focused = $('items').querySelector('.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
  }

  async function load(keepIndex) {
    const state = await api().state();
    const id = items[index] && items[index].id;
    items = state.items || [];
    index = keepIndex ? Math.max(0, items.findIndex((it) => it.id === id)) : 0;
    renderStatus(state.status || {});
    render();
  }

  function act(id, arg) {
    return api().action(id, arg || '').then((r) => {
      if (r && r.refresh) return load(true);
    });
  }

  function activate() {
    const it = items[index];
    if (!it) return;
    if (it.slider) return act(it.id, 'mute');
    if (it.confirm && armed !== it.id) { armed = it.id; return render(); }
    armed = null;
    act(it.id);
  }

  function onInput(name) {
    const it = items[index];
    if (name === 'up' || name === 'down') {
      index = Math.min(Math.max(index + (name === 'up' ? -1 : 1), 0), items.length - 1);
      armed = null;
      render();
    } else if ((name === 'left' || name === 'right') && it && it.slider) {
      act(it.id, name === 'left' ? 'down' : 'up');
    } else if (name === 'a') {
      activate();
    } else if (name === 'b') {
      if (armed) { armed = null; render(); } else act('dismiss');
    }
  }

  $('items').addEventListener('click', (ev) => {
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

  window.ov = {
    onInput,
    open: () => { armed = null; clock(); load(false); },
  };
  clock();
  setInterval(clock, 10000);
  const start = () => load(false);
  if (window.pywebview && window.pywebview.api) start();
  else window.addEventListener('pywebviewready', start);
})();
