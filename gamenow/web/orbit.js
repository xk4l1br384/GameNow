/* Obsidian Orbit: a Home layout (D-85; docs/design/orbit.md). Every game on one round field:
 * the middle is now, the further out the longer since it was played. The left stick moves a
 * lens and games near it swell; the D-pad steps to the next game; LT and RT change the filter
 * (Most played, A to Z, Favourites, Colour); LB and RB switch the launcher's tabs as in Classic.
 * Start tapped opens the Control Centre; Start held 2 s opens a dial of eight fixed directions
 * (D-88; Python times the hold, orbitcore.route decides what each input does).
 *
 * The rules are in orbitcore.js. This file draws them and talks to app.js through the `api`
 * layouts.js describes, so launching, favourites, options and search are the launcher's own. */
(function () {
  'use strict';
  const CORE = window.GN_ORBIT_CORE;
  const LAYOUTS = window.GN_LAYOUTS;
  if (!CORE || !LAYOUTS) return;
  const { C, ITW, ITH } = CORE;
  const FX = 860, FY = 100;           // the field's top-left on the stage
  const STICK_STALE = 300;            // ms: a stick reading older than this counts as let go
  const ARR_KEY = 'gn.orbit.arr';
  const HUE_KEY = 'gn.orbit.hues';

  const ICONS = {
    play: '<path d="M7 5l12 7-12 7z"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    media: '<path d="M4 5l8 7-8 7z"/><path d="M15 5v14M20 5v14"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.8 16a4.8 4.8 0 0 1 6.4 0"/><path d="M12 19.5h.01"/>',
    bluetooth: '<path d="m7 7 10 10-5 4V3l5 4L7 17"/>',
    power: '<path d="M12 3v8"/><path d="M6.5 6.5a8 8 0 1 0 11 0"/>',
    gear: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="6.5"/><path d="M12 2.8v2.7M12 18.5v2.7M4 7.4l2.3 1.3M17.7 15.3 20 16.6M4 16.6l2.3-1.3M17.7 8.7 20 7.4"/>',
    tools: '<path d="M14.5 5.5a4 4 0 0 0-5 5L4 16l4 4 5.5-5.5a4 4 0 0 0 5-5l-2.5 2.5-2.5-.5-.5-2.5z"/>',
    grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    star: '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"/>',
    rings: '<circle cx="12" cy="12" r="9.5"/><circle cx="12" cy="12" r="5.5" stroke-dasharray="2 3"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/>',
    lens: '<circle cx="12" cy="12" r="8.5"/><path d="M8 10a4.5 4.5 0 0 1 3.5-3"/>',
  };
  const ic = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ''}</svg>`;
  const MARK = '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 2 35 12 31 34 14 38 5 22Z" fill="#2B2D33"/><path d="M20 2 35 12 22 20Z" fill="#6E7180"/><path d="M20 2 22 20 5 22Z" fill="#474A55"/><path d="M22 20 35 12 31 34Z" fill="#3A3D47"/><path d="M5 22 22 20 14 38Z" fill="#1C1D22"/><path d="M22 20 31 34 14 38Z" fill="#24262C"/></svg>';

  let api = null, host = null, root = null, $ = null;
  let data = null, allGames = [], games = [], items = [], byId = new Map(), libKey = '';
  let shown = false, raf = 0, lastT = 0;
  let arr = readArr();
  const st = {
    sel: 0, free: false, force: true, tr: 0, idleAt: 0, hover: 0,
    lens: { x: 0, y: 0 }, lt: { x: 0, y: 0 }, stick: { x: 0, y: 0 }, stickAt: 0,
    dial: null, det: false, running: null,
  };

  function readArr() {
    // Unknown or missing: Most played. Favourites with no favourites is resolved in show().
    try { const a = localStorage.getItem(ARR_KEY); return CORE.ARRANGEMENTS.includes(a) ? a : CORE.DEFAULT_ARRANGEMENT; } catch (e) { return CORE.DEFAULT_ARRANGEMENT; }
  }
  function saveArr() { try { localStorage.setItem(ARR_KEY, arr); } catch (e) { /* optional */ } }
  const reduceMotion = () => Boolean((data && data.reduceMotion) || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches));
  const lite = () => Boolean(data && data.dynamicBg === false);
  const motion = () => !(reduceMotion() || lite());
  const esc = (s) => (api ? api.esc(s) : String(s));
  const G = (button) => `<span class="o-gl">${esc(api.label(button))}</span>`;

  // --- building ----------------------------------------------------------------------------
  function mount(el, layoutApi) {
    api = layoutApi;
    host = el;
    host.insertAdjacentHTML('beforeend', `
      <div class="orbit" id="orbit" aria-label="Orbit">
        <div class="o-stage">
          <div class="o-world">
            <div class="o-amb"><div></div><div></div></div>
            <div class="o-shade"></div>
            <div class="o-top"><div class="o-brand">${MARK}Obsidian</div><div class="o-status"></div></div>
            <div class="o-panel">
              <div class="o-arr"></div>
              <div class="o-info">
                <div class="o-eyebrow"></div><div class="o-logo"></div><div class="o-name"></div>
                <div class="o-meta"></div><div class="o-acts"></div><div class="o-det"></div>
              </div>
              <div class="o-legend">
                <div>${ic('rings')}<span>The middle is now. The further out a game sits, the longer since you played it.</span></div>
                <div>${ic('lens')}<span>Left stick moves the lens. The D-pad steps to the next game.</span></div>
              </div>
              <div class="o-hints"></div>
            </div>
            <div class="o-field">
              <div class="o-table"></div>
              <svg class="o-rings" viewBox="0 0 920 920" aria-hidden="true"></svg>
              <div class="o-rim"></div>
              <div class="o-disc"><b></b><span></span></div>
              <div class="o-lens"></div>
              <div class="o-items"></div>
              <div class="o-sel"></div>
            </div>
            <div class="o-empty hidden"></div>
          </div>
          <div class="o-dial" aria-hidden="true">
            <div class="o-dh"></div>
            <svg class="o-wedges" viewBox="-380 -380 760 760" aria-hidden="true"></svg>
            <div class="o-dlabels"></div>
            <div class="o-dcen"><b></b><span></span></div>
            <div class="o-df"></div>
          </div>
        </div>
      </div>`);
    root = host.querySelector('#orbit');
    $ = (sel) => root.querySelector(sel);
    drawRings();
    window.addEventListener('resize', fit);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && shown) loop(); });
    // A mouse moves the lens and picks games too (desk testing, a wireless mouse on the sofa).
    root.addEventListener('pointermove', onPointerMove);
    root.addEventListener('click', onClick);
    setInterval(clock, 10000);
  }

  function drawRings() {
    const rs = [[CORE.ringR(1.5), 'Today'], [CORE.ringR(7), 'This week'], [CORE.ringR(30), 'This month'], [448, 'Earlier']];
    $('.o-rings').innerHTML = rs.map(([r, t], i) => (i < 3 ? `<circle cx="460" cy="460" r="${r.toFixed(1)}"/>` : '') +
      `<text x="460" y="${(460 + r - 16).toFixed(1)}" text-anchor="middle">${t}</text>`).join('');
  }

  // The library as Orbit uses it: games only (not apps or actions), most recent first when
  // there are more than the field can hold.
  function gamesFrom(d) {
    const now = Date.now(), hues = readHues();
    let list = ((d.items && d.items.games) || []).filter((it) => it && it.kind === 'tile');
    if (list.length > CORE.MAX_GAMES) {
      list = [...list].sort((a, b) => (b.lastPlayed || 0) - (a.lastPlayed || 0)).slice(0, CORE.MAX_GAMES);
    }
    return list.map((it) => {
      const cached = hues[it.id];
      return {
        id: it.id, name: it.name, icon: it.icon || null, hero: it.hero || null, logo: it.logo || null,
        bare: !it.icon || !it.fullArt, favorite: Boolean(it.favorite), canRemove: Boolean(it.canRemove),
        provider: it.kicker || '', playSeconds: it.playSeconds || 0, playCount: it.playCount || 0,
        lastPlayed: it.lastPlayed || 0, days: CORE.daysSince(it.lastPlayed, now), color: it.color,
        hue: cached && cached[0] === it.icon ? cached[1] : CORE.hexHue(it.color), hueKnown: Boolean(cached && cached[0] === it.icon),
      };
    });
  }

  function keyOf(list, running) {
    return JSON.stringify([running, arr, list.map((g) => [g.id, g.icon, g.lastPlayed, g.favorite, g.playSeconds, g.name, g.logo])]);
  }

  function buildField() {
    const { base } = CORE.spacing(games.length);
    st.base = base;
    $('.o-items').innerHTML = games.map((g, i) => {
      const extra = `<span class="st">${ic('star')}</span><span class="run"><i></i>Playing</span>`;
      const look = g.bare ? 'o-gi bare' : 'o-gi';
      const bg = g.bare ? '' : ` style="background-image:url(&quot;${esc(g.icon)}&quot;)"`;
      return `<div class="${look}${g.favorite ? ' fav' : ''}" data-i="${i}"${bg}>${g.bare ? `<b>${esc(g.name)}</b>` : ''}${extra}</div>`;
    }).join('');
    const els = $('.o-items').children;
    const old = new Map(items.map((it) => [it.g.id, it]));
    items = games.map((g, i) => {
      const prev = old.get(g.id);
      const b = prev ? { ...prev.b } : { x: 0, y: 0 };
      return { g, el: els[i], b, from: { r: 0, a: 0 }, to: { x: 0, y: 0 }, toP: { r: 0, a: 0 }, p: { x: 0, y: 0 }, s: base, dly: 0, fresh: !prev };
    });
    byId = new Map(items.map((it, i) => [it.g.id, i]));
    $('.o-empty').classList.toggle('hidden', games.length > 0);
    $('.o-field').classList.toggle('hidden', !games.length);
    if (!games.length) {
      $('.o-empty').innerHTML = '<b>No games yet</b>Press RB to go to the other tabs and choose Utilities to add games, or Games to look through every library.';
    }
  }

  // --- arranging: same games, new places ---------------------------------------------------
  function arrange(anim) {
    if (!items.length) return;
    const P = CORE.layout(games, arr, st.running);
    const go = anim && motion();
    items.forEach((it, i) => {
      if (it.fresh) { it.b = { ...P[i] }; it.fresh = false; }
      it.from = { r: Math.hypot(it.b.x, it.b.y), a: Math.atan2(it.b.x, -it.b.y) };
      it.to = P[i];
      it.toP = { r: Math.hypot(P[i].x, P[i].y), a: Math.atan2(P[i].x, -P[i].y) };
      const ang = (Math.atan2(P[i].x, -P[i].y) + Math.PI * 2) % (Math.PI * 2);
      it.dly = go ? ang / (Math.PI * 2) * 240 : 0;
      if (!go) it.b = { ...P[i] };
      it.el.classList.toggle('running', it.g.id === st.running);
    });
    st.tr = go ? performance.now() : 0;
    st.free = false; st.force = true;
    $('.o-disc').classList.toggle('hide', Boolean(st.running));
    drawRim(); drawArr(); info(true);
  }

  function drawRim() {
    let h = '';
    if (arr === 'colour') h = '<div class="o-hue"></div><span class="o-rl mark" id="oHueMark"></span>';
    else if (arr === 'az') {
      for (let k = 0; k < 26; k++) {
        const p = CORE.polar(500, (k + 0.5) / 26 * 360);
        h += `<span class="o-rl" data-k="${k}" style="left:${C + p.x}px;top:${C + p.y}px">${String.fromCharCode(65 + k)}</span>`;
      }
    } else {
      const a = CORE.polar(502, 0), b = CORE.polar(502, 338);
      h = `<span class="o-rl sm" style="left:${C + a.x + 96}px;top:${C + a.y}px">Most played →</span>` +
        `<span class="o-rl sm" style="left:${C + b.x - 40}px;top:${C + b.y}px">Least</span>`;
    }
    $('.o-rim').innerHTML = h;
  }
  function drawArr() {
    $('.o-arr').innerHTML = G('lt') + CORE.arrangements(allGames).map((a) => `<span class="o-pill${a === arr ? ' cur' : ''}">${CORE.ARR_LABEL[a]}</span>`).join('') + G('rt');
  }

  // --- the lens, one frame at a time -------------------------------------------------------
  function loop() {
    if (raf || !shown) return;
    lastT = 0;
    raf = requestAnimationFrame(frame);
  }
  function frame(now) {
    raf = 0;
    if (!shown || document.hidden) return;
    tick(now);
    raf = requestAnimationFrame(frame);
  }
  const fieldLive = () => shown && !st.dial && items.length > 0;
  function tick(now) {
    const dt = Math.min(0.05, (now - (lastT || now)) / 1000);
    lastT = now;
    let gliding = false;
    if (st.tr) {
      for (const it of items) {
        const t = Math.max(0, Math.min(1, (now - st.tr - it.dly) / 760));
        const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
        if (t < 1) gliding = true;
        let da = it.toP.a - it.from.a;
        da = Math.atan2(Math.sin(da), Math.cos(da));   // glide round the circle, not across it
        const r = it.from.r + (it.toP.r - it.from.r) * e, a = it.from.a + da * e;
        it.b = t >= 1 ? { ...it.to } : { x: r * Math.sin(a), y: -r * Math.cos(a) };
      }
      if (!gliding) st.tr = 0;
    }
    if (performance.now() - st.stickAt > STICK_STALE) st.stick = { x: 0, y: 0 };
    const { x: sx, y: sy } = st.stick, mag = Math.hypot(sx, sy);
    if (mag > 0 && fieldLive()) {
      const sp = CORE.lensSpeed(mag);
      st.lt.x += sx / mag * sp * dt; st.lt.y += sy / mag * sp * dt;
      st.free = true; st.idleAt = now;
    }
    const r = Math.hypot(st.lt.x, st.lt.y);
    if (r > 430) { st.lt.x *= 430 / r; st.lt.y *= 430 / r; }
    const steering = mag > 0 || now - st.hover < 140;
    if (st.free && !steering && now - st.idleAt > 160) st.free = false;   // let go: settle on the game under the lens
    if (!items.length) return;
    if (!st.free) { const b = items[st.sel].b; st.lt.x = b.x; st.lt.y = b.y; }
    const k = motion() ? 1 - Math.exp(-dt * (st.free ? 22 : 11)) : 1;
    const ox = st.lens.x, oy = st.lens.y;
    st.lens.x += (st.lt.x - st.lens.x) * k;
    st.lens.y += (st.lt.y - st.lens.y) * k;
    if (st.free) {
      const best = CORE.pickNearest(items.map((it) => it.b), st.lens, st.sel);
      if (best !== st.sel && best >= 0) select(best, false);
    }
    $('.o-lens').classList.toggle('on', st.free && mag > 0);
    const moved = Math.abs(st.lens.x - ox) + Math.abs(st.lens.y - oy) > 0.05;
    if (!moved && !gliding && !st.force) return;
    st.force = false;
    place();
  }
  function place() {
    const L = st.lens;
    items.forEach((it, i) => {
      const q = CORE.placeOne(it.b, L, st.base);
      it.p = { x: q.x, y: q.y }; it.s = q.s;
      it.el.style.transform = `translate(${(C + q.x - ITW / 2).toFixed(1)}px,${(C + q.y - ITH / 2).toFixed(1)}px) scale(${q.s.toFixed(3)})`;
      it.el.style.zIndex = String(Math.round(q.s * 100) + (i === st.sel ? 120 : 0));
    });
    const it = items[st.sel], w = ITW * it.s, h = ITH * it.s, sel = $('.o-sel').style;
    sel.width = `${w.toFixed(1)}px`; sel.height = `${h.toFixed(1)}px`; sel.borderRadius = `${(14 * it.s).toFixed(1)}px`;
    sel.transform = `translate(${(C + it.p.x - w / 2).toFixed(1)}px,${(C + it.p.y - h / 2).toFixed(1)}px)`;
    $('.o-lens').style.transform = `translate(${(C + L.x).toFixed(1)}px,${(C + L.y).toFixed(1)}px)`;
    // The clock steps back when the lens is near the middle.
    $('.o-disc').style.opacity = st.running ? '' : Math.max(0.12, Math.min(1, (Math.hypot(L.x, L.y) - 110) / 150)).toFixed(2);
  }
  function select(i, manual) {
    if (i < 0 || i >= items.length) return;
    if (manual) st.free = false;
    st.force = true;
    if (i === st.sel) return;
    st.sel = i;
    api.sound('move');
    info();
  }

  // --- the panel: the game under the lens --------------------------------------------------
  let ambI = 0, ambT = 0;
  function roomLight() {
    clearTimeout(ambT);
    ambT = setTimeout(() => {
      const it = items[st.sel], layers = root.querySelectorAll('.o-amb div');
      if (!it || !it.g.hero || lite()) { layers.forEach((x) => x.classList.remove('on')); return; }
      ambI ^= 1;
      layers[ambI].style.backgroundImage = `url("${it.g.hero}")`;
      layers[ambI].classList.add('on');
      layers[ambI ^ 1].classList.remove('on');
    }, 240);
  }
  function info(quiet) {
    const it = items[st.sel];
    if (!it) return;
    const g = it.g, run = g.id === st.running;
    $('.o-eyebrow').innerHTML = run ? '<i></i>Playing now' : esc(CORE.lastText(g.days, false));
    const logo = $('.o-logo');
    if (g.logo) {
      logo.innerHTML = `<img alt="${esc(g.name)}">`;
      const img = logo.querySelector('img');
      img.onerror = () => { logo.innerHTML = `<h1>${esc(g.name)}</h1>`; $('.o-name').textContent = ''; };
      img.src = g.logo;
      $('.o-name').textContent = g.name;
    } else {
      logo.innerHTML = `<h1>${esc(g.name)}</h1>`;
      $('.o-name').textContent = '';
    }
    const hours = g.playSeconds >= 60 ? `${api.playTime(g.playSeconds)} played` : 'No play time yet';
    $('.o-meta').innerHTML = `<b>${esc(hours)}</b>${g.provider ? `<span>${esc(g.provider)}</span>` : ''}${g.favorite ? '<span>Favourite</span>' : ''}`;
    $('.o-acts').innerHTML = `<span>${G('a')}${run ? 'Resume' : 'Play'}</span><span>${G('x')}${st.det ? 'Fewer details' : 'Details'}</span>` +
      `<span>${G('y')}${g.favorite ? 'Unfavourite' : 'Favourite'}</span><span>${G('view')}Options</span>`;
    const det = $('.o-det');
    det.classList.toggle('on', st.det);
    root.classList.toggle('deton', st.det);   // the bottom-left tip never sits under Details
    if (st.det) legendHide();
    det.innerHTML = `<span>Last played</span><b>${run ? 'Now' : esc(CORE.lastText(g.days, false).replace(/^Played /, ''))}</b>` +
      `<span>Play time</span><b>${esc(g.playSeconds >= 60 ? api.playTime(g.playSeconds) : 'None yet')}</b>` +
      `<span>Played from Obsidian</span><b>${g.playCount ? `${g.playCount} time${g.playCount === 1 ? '' : 's'}` : 'Not yet'}</b>` +
      (g.provider ? `<span>Library</span><b>${esc(g.provider)}</b>` : '') +
      `<span>Cover colour</span><b>${CORE.colourName(g.hue)}${g.hueKnown ? '' : ' (tile colour)'}</b>`;
    if (!quiet && motion()) { const inf = $('.o-info'); inf.classList.remove('swap'); void inf.offsetWidth; inf.classList.add('swap'); }
    if (arr === 'colour') {
      const m = root.querySelector('#oHueMark');
      if (m) { const p = CORE.polar(476, g.hue); m.style.left = `${C + p.x}px`; m.style.top = `${C + p.y}px`; }
    } else if (arr === 'az') {
      const n = CORE.letterIndex(g.name);
      root.querySelectorAll('.o-rim .o-rl').forEach((el) => el.classList.toggle('cur', Number(el.dataset.k) === n));
    }
    roomLight();
  }

  function clock() {
    if (!root) return;
    const parts = window.GN_CLOCK && data ? window.GN_CLOCK.parts(new Date(), data.clock)
      : { time: new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }), date: '' };
    const day = new Date().toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' });
    $('.o-disc b').textContent = parts.time;
    $('.o-disc span').textContent = parts.date || day;
    $('.o-hints').innerHTML = `<span class="o-hint">${G('start')}Control Centre</span><span class="o-hint"><span>Hold</span>${G('start')}Menu</span>`;
    $('.o-status').innerHTML = st.running ? `<span>${esc(parts.time)}</span>` : '';
  }

  // --- cover colour --------------------------------------------------------------------------
  // Read from the cover's own pixels. A file:// cover may not be readable by the page (the
  // canvas is "tainted"); then Python sends that tile's cover as a data URI. Results are kept
  // per cover in localStorage, so this happens once per cover.
  function readHues() {
    try { return JSON.parse(localStorage.getItem(HUE_KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function writeHue(id, icon, hue) {
    try {
      const all = readHues();
      all[id] = [icon, hue === null ? null : Math.round(hue * 10) / 10];
      localStorage.setItem(HUE_KEY, JSON.stringify(all));
    } catch (e) { /* optional */ }
  }
  function sampleUrl(url) {
    return new Promise((resolve) => {
      const im = new Image();
      im.onload = () => {
        try {
          const cv = document.createElement('canvas');
          cv.width = 24; cv.height = 36;
          const cx = cv.getContext('2d');
          cx.drawImage(im, 0, 0, 24, 36);
          resolve({ hue: CORE.hueFromPixels(cx.getImageData(0, 0, 24, 36).data) });
        } catch (e) { resolve({ tainted: true }); }
      };
      im.onerror = () => resolve({ hue: null });
      im.src = url;
    });
  }
  let hueBusy = false, hueTimer = 0;
  async function learnHues() {
    if (hueBusy) return;
    hueBusy = true;
    let changed = false;
    try {
      for (const g of games.filter((x) => !x.hueKnown && !x.bare && x.icon)) {
        if (!shown) break;
        let r = await sampleUrl(g.icon);
        if (r.tainted) {
          const uri = await api.coverSample(g.id);
          r = uri ? await sampleUrl(uri) : { hue: null };
          if (r.tainted) r = { hue: null };
        }
        writeHue(g.id, g.icon, r.hue);
        g.hueKnown = true;
        if (r.hue !== null && r.hue !== undefined) { g.hue = r.hue; changed = true; }
      }
    } finally {
      hueBusy = false;
    }
    if (changed && arr === 'colour' && shown) {
      clearTimeout(hueTimer);
      hueTimer = setTimeout(() => arrange(true), 200);
    }
  }

  // --- input ---------------------------------------------------------------------------------
  function onInput(name) {
    if (!shown) return false;
    switch (CORE.route(name, Boolean(st.dial))) {
      case 'close': api.sound('back'); closeDial(); return true;
      case 'dial-input': dialPress(name); return true;
      case 'dial': openDial('main'); return true;
      case 'cc': api.controlCentre(); return true;
      case 'tabs': return false;   // app.js switches tabs, the same path as Classic
      case 'arr-prev': setArrangement(CORE.nextArrangement(arr, -1, allGames)); return true;
      case 'arr-next': setArrangement(CORE.nextArrangement(arr, 1, allGames)); return true;
      default: break;
    }
    if (!items.length) {
      if (name === 'a' || name === 'y') api.section('games');
      return true;
    }
    const it = items[st.sel], g = it.g;
    switch (name) {
      case 'up': case 'down': case 'left': case 'right': {
        const next = CORE.step(items.map((x) => x.b), st.sel, name);
        if (next !== st.sel) select(next, true);
        return true;
      }
      case 'a':
        api.sound('select');
        api.activate(g.id, g.name);
        return true;
      case 'x':
        st.det = !st.det; info(true);
        return true;
      case 'y':
        api.favourite(g.id);
        return true;
      case 'view':
        api.options(g);
        return true;
      case 'b':
        if (st.det) { st.det = false; info(true); return true; }
        api.sound('back');
        select(CORE.centreMost(items.map((x) => x.b)), true);
        return true;
      default:
        return true;   // the rest do nothing here (Classic underneath must not act)
    }
  }
  function setArrangement(next) {
    if (!next || next === arr) return;
    arr = next;
    saveArr();
    if (!useGames(true)) arrange(true);
    api.toast(CORE.ARR_SAY[arr]);
  }
  function onStick(x, y) {
    st.stick = { x, y };
    st.stickAt = performance.now();
    if (st.dial) {
      const k = CORE.dialIndex(x, y);
      if (k >= 0) dialPoint(k);
    }
  }

  // --- the dial ------------------------------------------------------------------------------
  function dialCtx() {
    const i = st.running ? byId.get(st.running) : undefined;
    const hidden = st.running && i === undefined ? allGames.find((g) => g.id === st.running) : null;   // filtered out
    const run = i !== undefined ? items[i].g : (st.running ? hidden || { id: st.running, name: 'Your game' } : null);
    return { running: run };
  }
  function openDial(kind, i) {
    const ctx = dialCtx(), s = CORE.dialSlots(kind, ctx);
    let k = i === undefined ? CORE.dialStart(kind, ctx) : i;
    if (!s[k] || s[k].dis) k = s.findIndex((x) => x && !x.dis);
    st.dial = { kind, i: k };
    root.classList.add('dialon');
    $('.o-dial').classList.add('on');
    $('.o-dial').setAttribute('aria-hidden', 'false');
    api.sound('select');
    renderDial();
  }
  function closeDial() {
    if (!st.dial) return;
    st.dial = null;
    root.classList.remove('dialon');
    $('.o-dial').classList.remove('on');
    $('.o-dial').setAttribute('aria-hidden', 'true');
    st.force = true;
  }
  function dialBack() {
    if (st.dial.kind === 'main') closeDial();
    else openDial('main', CORE.DIAL_PARENT[st.dial.kind]);
  }
  function renderDial() {
    const d = st.dial, s = CORE.dialSlots(d.kind, dialCtx()), cur = s[d.i];
    $('.o-wedges').innerHTML = s.map((it, k) => it
      ? `<path d="${CORE.wedgePath(k)}" data-k="${k}" class="${it.dis ? 'dis' : ''}${k === d.i ? ' on' : ''}"/>`
      : `<path d="${CORE.wedgePath(k)}" class="empty"/>`).join('') +
      `<path class="wfo" d="${CORE.wedgePath(d.i)}"/><path class="wfi" d="${CORE.wedgePath(d.i)}"/>`;
    $('.o-dlabels').innerHTML = s.map((it, k) => {
      if (!it) return '';
      const p = CORE.polar(252, k * 45);
      return `<div class="o-dl${it.dis ? ' dis' : ''}" style="left:${960 + p.x}px;top:${540 + p.y}px">${ic(it.ic)}<span>${esc(it.t)}</span></div>`;
    }).join('');
    $('.o-dcen b').textContent = cur ? cur.t : '';
    $('.o-dcen span').textContent = cur ? cur.n : '';
    const title = CORE.DIAL_TITLE[d.kind];
    $('.o-dh').innerHTML = `Menu${title ? `<span>${esc(title)}</span>` : ''}`;
    $('.o-df').innerHTML = `<span>${G('ls')}Point</span><span>${G('a')}Choose</span><span>${G('b')}${d.kind === 'main' ? 'Close' : 'Back'}</span>`;
  }
  function dialPoint(k) {
    const s = CORE.dialSlots(st.dial.kind, dialCtx());
    if (k !== st.dial.i && s[k]) { st.dial.i = k; api.sound('move'); renderDial(); }
  }
  function dialPress(name) {
    const d = st.dial, s = CORE.dialSlots(d.kind, dialCtx());
    if (['up', 'down', 'left', 'right'].includes(name)) dialPoint(CORE.dialMove(s, d.i, name));
    else if (name === 'a') dialAct(s[d.i]);
    else if (name === 'b') { api.sound('back'); dialBack(); }
    else if (name === 'start') closeDial();
  }
  function dialAct(it) {
    if (!it) return;
    if (it.dis) { api.toast('No game is running'); return; }
    api.sound('select');
    switch (it.k) {
      case 'resume': closeDial(); api.activate(st.running, it.n); break;
      case 'search': closeDial(); api.search(); break;
      case 'section': closeDial(); api.section(it.id); break;
      case 'open': openDial(it.id); break;
      case 'cc': closeDial(); api.controlCentre(); break;
      case 'action': closeDial(); api.activate(it.id, it.t); break;
      default: break;
    }
  }

  // --- the mouse -----------------------------------------------------------------------------
  function toStage(ev) {
    const r = $('.o-stage').getBoundingClientRect(), s = r.width / 1920 || 1;
    return { x: (ev.clientX - r.left) / s, y: (ev.clientY - r.top) / s };
  }
  function onPointerMove(ev) {
    if (ev.pointerType !== 'mouse' || !shown) return;
    const p = toStage(ev);
    if (st.dial) {
      const k = CORE.dialIndex((p.x - 960) / 360, (p.y - 540) / 360, 120 / 360);
      if (k >= 0) dialPoint(k);
      return;
    }
    const fx = p.x - FX - C, fy = p.y - FY - C;
    if (fieldLive() && Math.hypot(fx, fy) < 480) {
      st.lt.x = fx; st.lt.y = fy; st.free = true;
      st.hover = st.idleAt = performance.now();
    }
  }
  function onClick(ev) {
    if (!shown) return;
    if (st.dial) {
      const w = ev.target.closest && ev.target.closest('.o-wedges path[data-k]');
      if (w) {
        const k = Number(w.dataset.k);
        if (k === st.dial.i) dialAct(CORE.dialSlots(st.dial.kind, dialCtx())[k]); else dialPoint(k);
      } else {
        const p = toStage(ev);
        if (Math.hypot(p.x - 960, p.y - 540) > CORE.RO + 20) closeDial();
      }
      return;
    }
    const gi = ev.target.closest && ev.target.closest('.o-gi');
    if (gi) {
      const i = Number(gi.dataset.i);
      if (i === st.sel) onInput('a'); else select(i, true);
    }
  }

  // --- fitting the 1920 x 1080 stage to the screen --------------------------------------------
  function fit() {
    if (!root) return;
    const W = host.clientWidth || window.innerWidth, H = host.clientHeight || window.innerHeight;
    const s = Math.min(W / 1920, H / 1080), x = (W - 1920 * s) / 2, y = (H - 1080 * s) / 2;
    $('.o-stage').style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) scale(${s.toFixed(5)})`;
  }

  // --- what app.js calls -------------------------------------------------------------------
  // Draw the games the current filter shows. False when they are already on the field.
  function useGames(anim) {
    const list = CORE.visibleGames(allGames, arr);
    const key = keyOf(list, st.running);
    if (key === libKey) return false;
    const selId = items[st.sel] ? items[st.sel].g.id : null;
    libKey = key;
    games = list;
    buildField();
    if (items.length) {
      const keep = selId !== null ? byId.get(selId) : undefined;
      st.sel = keep !== undefined ? keep : (st.running && byId.has(st.running) ? byId.get(st.running)
        : items.reduce((m, it, i) => ((it.g.days ?? Infinity) < (items[m].g.days ?? Infinity) ? i : m), 0));
      arrange(anim);
      if (!anim || keep === undefined) { st.lens = { ...items[st.sel].b }; st.lt = { ...items[st.sel].b }; }
      info(true);
      place();
    } else {
      drawArr();
    }
    setTimeout(learnHues, 400);
    return true;
  }

  // The tip at the bottom left: shown when Orbit comes on screen, gone after LEGEND_MS, and
  // straight away when Details opens (Reduce motion: no fade).
  let legendT = 0;
  function legendShow() {
    clearTimeout(legendT);
    root.classList.remove('legend-gone');
    legendT = setTimeout(legendHide, CORE.LEGEND_MS);
  }
  function legendHide() {
    clearTimeout(legendT);
    legendT = 0;
    root.classList.add('legend-gone');
  }

  function show(d) {
    data = d;
    const wasShown = shown;
    shown = true;
    root.classList.toggle('lite', lite());
    fit();
    st.running = d.running || null;
    allGames = gamesFrom(d);
    // A filter that no longer applies (the last favourite was unfavourited) becomes Most played.
    const next = CORE.resolveArrangement(arr, allGames);
    if (next !== arr) { arr = next; saveArr(); }
    if (!useGames(wasShown) && !wasShown) info(true);
    if (!wasShown) legendShow();
    clock();
    loop();
  }
  function hide() {
    shown = false;
    closeDial();
    clearTimeout(legendT);
    st.stick = { x: 0, y: 0 };
    if (raf) { cancelAnimationFrame(raf); raf = 0; }
  }
  function restored(id) {
    const i = byId.get(id);
    if (i !== undefined) select(i, true);
  }

  LAYOUTS.register({
    id: 'orbit',
    analog: true,
    wantsStart: true,
    takes: (section) => section === 'home',
    mount, show, hide, onInput, onStick, restored,
  });
})();
