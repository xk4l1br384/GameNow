// Obsidian "Spines" layout: drawing and input for the shelf. The model (sections, steps,
// positions, words) is the pure spines.js (GN_SPINES); this file only turns it into elements
// under #spines and buttons into moves. It registers with GN_LAYOUTS (layouts.js, D-85) and
// stands in for Home; app.js gives it `api` and it never calls the bridge itself, so every
// action goes through app.js's runEffect, the same path as Classic (ids only, D-37).
(function (root) {
  const SP = root.GN_SPINES;
  if (!SP || !root.GN_LAYOUTS) return;

  const ICON = {
    game: '<path d="M6 9h4M8 7v4M15 10h.01M18 12h.01"/><rect x="2.5" y="6" width="19" height="12" rx="5"/>',
    tool: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3.9 16.9a1.9 1.9 0 0 0 2.7 2.7l5.4-5.4a4 4 0 0 0 5.2-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/>',
    set: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8.5" stroke-dasharray="3 3"/>',
    app: '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
    mark: '<path d="M20 2 35 12 31 34 14 38 5 22Z" fill="currentColor" opacity=".35"/><path d="M20 2 35 12 22 20Z" fill="currentColor" opacity=".8"/><path d="M20 2 22 20 5 22Z" fill="currentColor" opacity=".55"/><path d="M22 20 35 12 31 34Z" fill="currentColor" opacity=".45"/>',
  };
  const svg = (body, cls, box) => `<svg class="${cls || ''}" viewBox="${box || '0 0 24 24'}" aria-hidden="true">${body}</svg>`;

  // env: the layout api from app.js (layouts.js): esc, badge(button), activate(id, name),
  //      options(item), search(), sound(kind)
  function create(env, parent) {
    const esc = env.esc;
    const badge = (key) => (key === 'leftright' ? '<span class="pad shoulder">\u25C0\u25B6</span>' : env.badge(key));
    let host = null;
    let shown = false;
    let model = { sections: [], items: [] };
    let f = 0;
    let modelKey = '';
    let az = null;            // { list, i } while the letter jump is open
    let viewReturn = null;    // where View came from, to go back with View or B
    let ambKey = null, ambFlip = false;
    let lastData = null;

    const px = () => Math.min(root.innerWidth / 1920, root.innerHeight / 1080);
    const $ = (sel) => host.querySelector(sel);
    const cur = () => model.items[f];

    function ensure() {
      if (host) return;
      host = document.createElement('div');
      host.id = 'spines';
      host.setAttribute('aria-label', 'Library');
      host.innerHTML =
        '<div class="sp-world">' +
          '<div class="sp-room" aria-hidden="true"><div></div><div></div></div>' +
          '<div class="sp-top">' +
            `<div class="sp-brand">${svg(ICON.mark, '', '0 0 40 40')}Obsidian</div>` +
            '<div class="sp-map" role="navigation" aria-label="Sections"></div>' +
          '</div>' +
          '<div class="sp-wall"></div>' +
          '<div class="sp-label"><div class="sp-tx"><h2></h2><div class="sp-meta"></div></div><div class="sp-hints"></div></div>' +
          '<div class="sp-az" role="dialog" aria-label="Jump to a letter"></div>' +
        '</div>';
      parent.appendChild(host);
      host.addEventListener('click', onClick);
      root.addEventListener('resize', () => { if (active()) place(); });
    }

    const active = () => shown;

    // --- building ---------------------------------------------------------------------

    function itemHtml(it, n) {
      const t = it.tile || {};
      const name = esc(t.name || '');
      if (it.kind === 'div') return `<div class="sp-it div" data-n="${n}"><b>${esc(it.letter)}</b><i></i></div>`;
      if (it.kind === 'set') {
        const sw = typeof t.toggle === 'boolean';
        const icon = t.glyph ? `<span class="sp-ico sp-glyph">${esc(t.glyph)}</span>` : svg(it.tool ? ICON.tool : ICON.set, 'sp-ico');
        return `<div class="sp-it set${sw && t.toggle ? ' on' : ''}" data-n="${n}">${icon}` +
          (sw ? '<span class="sp-dot"></span>' : '') +
          `<div class="sp-big"><h3>${name}</h3><p>${esc(t.description || '')}</p>` +
          (sw ? `<div class="sp-switch"><i></i><span>${t.toggle ? 'On' : 'Off'}</span></div>` : '') + '</div></div>';
      }
      if (it.kind === 'app') {
        const ico = t.icon ? `<img class="sp-ico" src="${esc(t.icon)}" alt="" decoding="async">` : svg(ICON.app, 'sp-ico');
        return `<div class="sp-it app" data-n="${n}" style="--c:${esc(t.color || '')}">${ico}<div class="sp-big"><h3>${name}</h3></div></div>`;
      }
      const run = it.running ? '<div class="sp-run"><i></i><span>Running</span></div>' : '';
      const cover = t.icon && t.fullArt ? t.icon : t.hero;
      if (!cover && !t.hero) {
        return `<div class="sp-it bare" data-n="${n}">${svg(ICON.game, 'sp-ico')}${run}` +
          `<div class="sp-big"><h3>${name}</h3><p>No art yet. Obsidian shows the name until art is found.</p></div></div>`;
      }
      const hero = t.hero || cover;
      const dark = SP.isDark(t.color) ? ' dark' : '';
      return `<div class="sp-it game${dark}" data-n="${n}">` +
        `<img class="sp-cover" src="${esc(cover || hero)}" alt="" loading="lazy" decoding="async">` +
        `<img class="sp-hero" src="${esc(hero)}" alt="" loading="lazy" decoding="async">` +
        `<div class="sp-shade"></div>` +
        (t.logo ? `<img class="sp-logo" src="${esc(t.logo)}" alt="${name}" decoding="async">` : `<div class="sp-name">${name}</div>`) +
        `${run}</div>`;
    }

    function build() {
      $('.sp-wall').innerHTML = model.items.map(itemHtml).join('');
    }

    function mapHtml() {
      const groups = SP.map(model, f);
      return `<span class="sp-mk">${badge('lb')}</span>` + groups.map((g) =>
        `<div class="sp-map-group${g.cur ? ' cur' : ''}"><b>${esc(g.title)}</b><div class="sp-ticks">` +
        g.bars.map((b) => `<span class="sp-tick${b.block ? ' block' : ''}${b.cur ? ' cur' : ''}" data-n="${b.index}"` +
          `${b.color ? ` style="--c:${esc(b.color)}"` : ''}></span>`).join('') + '</div></div>').join('') +
        `<span class="sp-mk">${badge('rb')}</span>`;
    }

    // --- drawing ----------------------------------------------------------------------

    function place() {
      const k = px();
      const pos = SP.layout(model, f);
      const els = $('.sp-wall').children;
      pos.forEach((p, n) => {
        const el = els[n];
        if (!el) return;
        el.style.left = `${p.left * k}px`;
        el.style.width = `${p.width * k}px`;
        el.classList.toggle('open', n === f);
        el.classList.toggle('f', n === f && !az);
      });
      if (pos[f]) $('.sp-label').style.left = `${pos[f].left * k}px`;
    }

    function paint() {
      place();
      $('.sp-map').innerHTML = mapHtml();
      const it = cur();
      const lab = SP.label(it, Date.now() / 1000);
      $('.sp-label h2').textContent = lab.title;
      $('.sp-meta').innerHTML = lab.meta.map((m, i) => (i === 0 && (lab.running || lab.switch === true) ? `<b>${esc(m)}</b>` : esc(m))).join(' · ');
      const hints = az ? [['leftright', 'Letter'], ['a', 'Jump'], ['b', 'Close']] : SP.hints(it);
      $('.sp-hints').innerHTML = hints.map(([key, words]) => `<span>${badge(key)}${esc(words)}</span>`).join('');
      room(it);
      paintAz();
    }

    // Room light: a blurred copy of the selected art, cross-faded on two layers.
    function room(it) {
      const t = (it && it.tile) || {};
      const k = it ? it.key : '';
      if (k === ambKey) return;
      ambKey = k;
      ambFlip = !ambFlip;
      const [a, b] = host.querySelectorAll('.sp-room > div');
      const on = ambFlip ? a : b, off = ambFlip ? b : a;
      const art = it && it.kind !== 'set' ? (t.hero || (t.fullArt && t.icon) || '') : '';
      on.style.backgroundImage = art ? `url("${String(art).replace(/["\\]/g, '')}")` : 'none';
      on.style.backgroundColor = art ? '' : (it && it.kind === 'app' && t.color) || 'transparent';
      on.classList.add('on');
      off.classList.remove('on');
    }

    function paintAz() {
      const box = $('.sp-az');
      box.classList.toggle('on', !!az);
      if (!az) return;
      box.innerHTML = '<span class="sp-q">Jump to</span>' + az.list.map((x, i) =>
        `<span class="sp-ltr${x.index < 0 ? ' none' : ''}${i === az.i ? ' f' : ''}" data-l="${i}">${esc(x.letter)}</span>`).join('');
    }

    // --- data -------------------------------------------------------------------------

    function render(data) {
      lastData = data;
      if (!active()) return;
      const items = data.items || {};
      const keepKey = cur() ? cur().key : null;
      const next = SP.build({ playing: data.running, items: {
        games: items.games || [], recent: items.recent || [], apps: items.apps || [],
        utilities: items.utilities || [], settings: items.settings || [] } });
      const key = JSON.stringify(next.items.map((it) => [it.key, it.tile && it.tile.name, it.tile && it.tile.icon,
        it.tile && it.tile.hero, it.tile && it.tile.logo, it.tile && it.tile.toggle, it.tile && it.tile.subtitle]));
      model = next;
      f = SP.start(model, keepKey);
      if (f < 0) f = 0;
      if (key !== modelKey) { modelKey = key; build(); }
      paint();
    }

    // --- input ------------------------------------------------------------------------

    function move(n) {
      if (n === f || n < 0) return false;
      f = n;
      env.sound('move');
      paint();
      return true;
    }

    function handleAz(name) {
      if (name === 'left' || name === 'right') {
        const i = SP.stepLetter(az.list, az.i, name === 'left' ? -1 : 1);
        if (i !== az.i) { az.i = i; env.sound('move'); paintAz(); }
      } else if (name === 'a') {
        const target = az.list[az.i].index;
        az = null;
        if (target >= 0) f = target;
        env.sound('select');
        paint();
      } else if (name === 'b' || name === 'y') {
        az = null;
        env.sound('back');
        paint();
      }
      return true;
    }

    // Returns true when Spines used the button.
    function handle(name) {
      if (!active() || !host || !model.items.length) return false;
      if (az) return handleAz(name);
      const it = cur();
      switch (name) {
        case 'left': case 'right':
          move(SP.step(model, f, name === 'left' ? -1 : 1));
          return true;
        case 'lb': case 'up':
          move(SP.jumpSection(model, f, -1));
          return true;
        case 'rb': case 'down':
          move(SP.jumpSection(model, f, 1));
          return true;
        case 'a':
          if (it) env.activate(it.id, (it.tile || {}).name);
          return true;
        case 'x':
          if (it && it.kind === 'game') env.options({ id: it.id, name: (it.tile || {}).name, canRemove: !it.id.startsWith('recent:') });
          return true;
        case 'y': {
          const list = SP.letters(model);
          const i = SP.letterStart(model, f, list);
          if (i < 0) { env.search(); return true; }
          az = { list, i };
          env.sound('select');
          paint();
          return true;
        }
        case 'view': {
          const set = model.sections.findIndex((s) => s.id === 'settings');
          if (set < 0) return true;
          if (it && it.sec === set && viewReturn !== null) { const back = viewReturn; viewReturn = null; move(back); }
          else if (!it || it.sec !== set) { viewReturn = f; move(SP.jumpSection(model, model.sections[set].start - 1, 1)); }
          return true;
        }
        case 'b': {
          if (viewReturn !== null && it && model.sections[it.sec].id === 'settings') { const back = viewReturn; viewReturn = null; move(back); return true; }
          move(SP.start(model));
          return true;
        }
        default:
          // Everything else stays here too, so Classic's sections underneath keep their place.
          // Start is left to app.js, which opens the Control Centre.
          return name !== 'start';
      }
    }

    // Mouse: a click selects, a click on the open spine opens it, a map bar jumps there.
    function onClick(ev) {
      const ltr = ev.target.closest('.sp-ltr');
      if (ltr && az) { az.i = Number(ltr.dataset.l); return handleAz('a'); }
      const tick = ev.target.closest('.sp-tick');
      if (tick) { az = null; return move(Number(tick.dataset.n)); }
      const el = ev.target.closest('.sp-it');
      if (!el || el.classList.contains('div')) return;
      const n = Number(el.dataset.n);
      if (n === f) return handle('a');
      az = null;
      move(n);
    }

    function show(data) {
      ensure();
      shown = true;
      render(data);
    }

    function hide() {
      shown = false;
      az = null;
    }

    // Back from a game started here: select that game's spine again.
    function restored(id) {
      const n = model.items.findIndex((it) => it.id === id || it.id === `recent:${id}`);
      if (n >= 0 && n !== f) { f = n; paint(); }
    }

    return { show, hide, handle, restored };
  }

  let view = null;
  root.GN_LAYOUTS.register({
    id: 'spines',
    takes: (section) => section === 'home',
    mount: (parent, api) => { view = create(api, parent); },
    show: (data) => view.show(data),
    hide: () => view && view.hide(),
    onInput: (name) => Boolean(view && view.handle(name)),
    restored: (id) => view && view.restored(id),
  });
})(typeof window !== 'undefined' ? window : globalThis);
