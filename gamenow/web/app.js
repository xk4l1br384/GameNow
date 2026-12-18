// GameNow front end: renders state from the Python backend and turns keys/controller input into actions.
(function () {
  const NAV = window.GN_NAV;
  const OSK = window.GN_OSK;
  const TREE = window.GN_TREE;
  const SEARCH = window.GN_SEARCH;
  const PICK = window.GN_PICK;
  const YOUTUBE = window.GN_YOUTUBE;

  const ICONS = {
    home: '<svg viewBox="0 0 24 24"><path d="M3.5 11 12 4l8.5 7"/><path d="M6 9.5V20h4.5v-5.5h3V20H18V9.5"/></svg>',
    recent: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
    games: '<svg viewBox="0 0 24 24"><rect x="2.5" y="7" width="19" height="10.5" rx="5"/><path d="M7.5 12.2h3M9 10.7v3"/><circle cx="15.6" cy="11" r=".9"/><circle cx="17.6" cy="13.4" r=".9"/></svg>',
    apps: '<svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/></svg>',
    utilities: '<svg viewBox="0 0 24 24"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3.9 16.9a1.9 1.9 0 0 0 2.7 2.7l5.4-5.4a4 4 0 0 0 5.2-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/></svg>',
    settings: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8.5" stroke-dasharray="3 3"/></svg>',
  };

  // Line icons for Utilities and Settings cards (24x24, drawn with currentColor).
  const ACTION_ICONS = {
    import: '<path d="M12 3v11m0 0-4-4m4 4 4-4"/><path d="M4 15v3a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-3"/>',
    add: '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><path d="M12 8v8M8 12h8"/>',
    syncgames: '<path d="M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5"/>',
    restorehidden: '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z"/><circle cx="12" cy="12" r="2.5"/>',
    scanfolder: '<path d="M3 7V5h6l2 2h10v12H3z"/><circle cx="11" cy="12" r="2.5"/><path d="m13 14 3 3"/>',
    'nav:games': '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
    pick: '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><circle cx="8.5" cy="8.5" r="1.3"/><circle cx="15.5" cy="15.5" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="15.5" cy="8.5" r="1.3"/><circle cx="8.5" cy="15.5" r="1.3"/>',
    art: '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5.5-5.5L5 20"/>',
    size: '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="M8 13v3h3M16 11V8h-3M8 16l3.5-3.5M16 8l-3.5 3.5"/>',
    theme: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    startup: '<path d="M12 3v8"/><path d="M6.3 7.2a8 8 0 1 0 11.4 0"/>',
    update: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>',
    sgdb: '<rect x="3" y="3" width="7" height="10" rx="1.5"/><rect x="14" y="3" width="7" height="6" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/>',
    restore: '<path d="M4 12a8 8 0 1 0 2.3-5.7"/><path d="M4 4v5h5"/><path d="M12 8v4l2.5 2"/>',
    sounds: '<path d="M4 9.5h3.5L12 5v14l-4.5-4.5H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
    dim: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    boot: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>',
    intro: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="m3 7 3.5-4 3 3 3.5-4 3 3 3.5-4"/><path d="m10.5 11 4 2.5-4 2.5z"/>',
    menukey: '<rect x="2.5" y="7" width="19" height="10.5" rx="5"/><path d="M7.5 12.2h3M9 10.7v3"/><circle cx="15.6" cy="11" r=".9"/><circle cx="17.6" cy="13.4" r=".9"/><path d="M9 3.5h6"/>',
    edgeweb: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.4 3.9 5.2 3.9 8.5s-1.3 6.1-3.9 8.5c-2.6-2.4-3.9-5.2-3.9-8.5s1.3-6.1 3.9-8.5z"/>',
    shell: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    exit: '<path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4"/><path d="M10 8l-4 4 4 4M6 12h10"/>',
    stats: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    storage: '<ellipse cx="12" cy="6" rx="8" ry="2.8"/><path d="M4 6v12c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8V6M4 12c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8"/>',
    captures: '<path d="M4 8.5A2.5 2.5 0 0 1 6.5 6H8l1.5-2h5L16 6h1.5A2.5 2.5 0 0 1 20 8.5v8a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 16.5z"/><circle cx="12" cy="12.5" r="3.5"/>',
    profiles: '<circle cx="12" cy="8" r="4"/><path d="M4 20.5a8 8 0 0 1 16 0"/>',
    textsize: '<path d="M3 19 8 6l5 13M4.8 14.5h6.4M14 19l3.5-9 3.5 9M15.2 16h4.6"/>',
    contrast: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor"/>',
    motion: '<path d="M3 12h4M3 7h7M3 17h7"/><circle cx="16" cy="12" r="5"/>',
    swapab: '<path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/>',
    plex: '<path d="M9 4h4l6 8-6 8H9l6-8z"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.6 16a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1"/>',
    bluetooth: '<path d="m7 7 10 10-5 4V3l5 4L7 17"/>',
    remote: '<rect x="7" y="2.5" width="10" height="19" rx="3"/><path d="M11 18h2"/><circle cx="12" cy="8" r="2"/>',
    idle: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/><path d="M16 4h3l-3 4h3"/>',
    youtubetv: '<rect x="2.5" y="5" width="19" height="13" rx="3"/><path d="m10 8.5 5 3-5 3z"/><path d="M8 21h8"/>',
    systems: '<rect x="3" y="7" width="18" height="11" rx="2"/><path d="M7 12.5h3M8.5 11v3M15 11.5h.01M17 13.5h.01M8 7V4h8v3"/>',
    mouse: '<rect x="6" y="3" width="12" height="18" rx="6"/><path d="M12 7v4"/>',
    podcast: '<circle cx="12" cy="11" r="2.5"/><path d="M8.5 14.5a5 5 0 1 1 7 0M5.8 17.2a8.8 8.8 0 1 1 12.4 0"/><path d="M12 13.5V21"/>',
    'podcasts-setup': '<path d="M12 3v11m0 0-4-4m4 4 4-4"/><path d="M4 15v3a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-3"/>',
    'podcasts-shows': '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
    'podcasts-refresh': '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>',
    lightres: '<path d="M5 19c0-8 5-14 15-15-1 10-7 15-15 15z"/><path d="M5 19 13 11"/>',
    dynamicbg: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 15c4-4 7-5 10-2s5 2 8-1"/><circle cx="16" cy="9" r="1.5"/>',
  };

  function actionGlyph(it) {
    const svg = ACTION_ICONS[String(it.id).replace(/^action:/, '')];
    return svg ? `<svg class="ico" viewBox="0 0 24 24">${svg}</svg>` : esc(it.glyph || initials(it.name));
  }

  function actionArt(it) {
    const key = String(it.id).replace(/^action:/, '');
    const svg = ACTION_ICONS[key];
    const icon = svg
      ? `<svg class="ico" viewBox="0 0 24 24">${svg}</svg>`
      : `<span class="glyph">${esc(it.glyph || initials(it.name))}</span>`;
    const toggle = typeof it.toggle === 'boolean'
      ? `<span class="switch${it.toggle ? ' on' : ''}"><i></i></span>` : '';
    const badge = it.badge ? `<span class="badge">${esc(it.badge)}</span>` : '';
    const busy = it.busy ? '<span class="busy"></span>' : '';
    return `<div class="art action${it.busy ? ' working' : ''}">${icon}${toggle}${badge}${busy}</div>`;
  }

  const KEY_MAP = {
    ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
    Enter: 'a', Escape: 'b', Backspace: 'b', x: 'x', X: 'x', y: 'y', Y: 'y',
    PageUp: 'lt', PageDown: 'rt', Home: 'view', ContextMenu: 'x',
  };

  let data = null;              // last state from the backend
  let st = NAV.initial();       // navigation state
  let modal = null;             // open modal, or null
  let toastTimer = null;
  let firstLoad = true;         // open on Home the first time the library arrives
  let homeReported = false;     // the first Home render is reported once (issue #22)
  let splashName = null;        // "Launching ..." screen, while an app starts
  let coveredName = null;       // "Playing ..." backdrop, while GameNow sits behind a Steam game
  let lastInput = Date.now();   // for the screen dimmer

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const bridge = () => window.pywebview.api;
  const sectionInfo = (id) => data.sections.find((s) => s.id === id) || { title: id };
  const LIBRARY_SORTS = [['manual', 'My order'], ['name', 'A–Z'], ['recent', 'Recently played'], ['played', 'Most played']];
  let librarySort = 0;
  let appMovePending = false;
  let libraryFavourites = false;
  let libraryOwned = false, ownedGames = [], ownedRequest = 0;
  let libraryGames = [];
  const sectionFocus = new Map();
  const gameColumns = () => window.innerWidth / Math.max(1, window.innerHeight) < 1.5
    ? (data.tileSize === 'small' ? 6 : 5) : (data.tileSize === 'small' ? 9 : 7);
  const utilityColumns = () => window.innerWidth / Math.max(1, window.innerHeight) < 1.35 ? 3 : 5;
  const syncLibrary = () => { libraryGames = NAV.libraryItems(libraryOwned ? ownedGames : data.items.games, LIBRARY_SORTS[librarySort][0], libraryFavourites); };
  const navCtx = () => ({ items: { ...data.items, games: libraryGames }, shelves: data.shelves || [], mediaShelves: data.mediaShelves || [],
    gridCols: gameColumns(), utilityCols: utilityColumns(), gameTools: true, gameReorder: librarySort === 0 && !libraryFavourites && !libraryOwned });
  const currentItems = () => (data ? NAV.itemsFor(st, navCtx()) : []);
  const currentShelves = () => data ? NAV.shelvesFor(st, navCtx()) : [];
  const reducedMotion = () => Boolean(data && data.reduceMotion) || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const scrollBehavior = () => reducedMotion() ? 'auto' : 'smooth';
  function rememberSection() {
    if (st.moving) return;
    const it = currentItems()[st.index];
    const shelf = NAV.isShelfSection(st.section) && currentShelves()[st.shelf || 0];
    sectionFocus.set(st.section, { id: it && it.id, shelfId: shelf && shelf.id, index: st.index });
  }
  function restoreSection() {
    const saved = sectionFocus.get(st.section);
    if (!saved) return;
    if (NAV.isShelfSection(st.section)) {
      const shelves = currentShelves();
      const i = shelves.findIndex(sh => sh.id === saved.shelfId);
      st.shelf = i >= 0 ? i : 0;
    }
    const list = currentItems();
    const i = list.findIndex((it) => it.id === saved.id);
    st.index = i >= 0 ? i : NAV.clamp(saved.index, list.length);
  }
  function focusItem(id) {
    const bare = String(id).replace(/^recent:/, '');
    if (libraryFavourites && data.items.games.some((it) => it.id === bare) && !libraryGames.some((it) => it.id === bare)) {
      libraryFavourites = false;
      syncLibrary();
    }
    return NAV.focusOn(st, navCtx().items, id, data.shelves, data.mediaShelves);
  }

  // --- data ----------------------------------------------------------------------------

  // Several refreshes can arrive at once (startup, update status, icons). Run one request at a
  // time and, if more were asked for meanwhile, exactly one more afterwards.
  let loading = null;
  let loadAgain = false;
  function load() {
    if (loading) { loadAgain = true; return loading; }
    loading = (async () => {
      do { loadAgain = false; await loadOnce(); } while (loadAgain);
    })().finally(() => { loading = null; });
    return loading;
  }

  // Generated icons arrive as "gnicon:<id>:<version>" references: each is fetched once and
  // kept here, so refreshes stay small however big the library is.
  const iconCache = new Map();
  async function resolveIcons(lists) {
    const items = lists.flat().filter((it) => it && typeof it.icon === 'string' && it.icon.startsWith('gnicon:'));
    const missing = [...new Set(items.map((it) => it.icon).filter((ref) => !iconCache.has(ref)))];
    if (missing.length && bridge().icons) {
      try {
        const got = await bridge().icons(missing);
        missing.forEach((ref) => iconCache.set(ref, (got && got[ref]) || null));
      } catch (e) { /* the glyph is shown instead */ }
    }
    items.forEach((it) => { it.icon = iconCache.get(it.icon) || null; });
  }

  // Settings are shown as grouped rows. The list is put in group order here, so the
  // navigation index and what is on screen always agree. Unknown settings go last.
  const SETTING_GROUPS = [
    ['Updates', ['update', 'update-check', 'update-channel']],
    ['Appearance', ['layout', 'theme', 'brand', 'lightres', 'accent', 'glow', 'dynamicbg', 'bgintensity', 'artfit', 'size', 'clock', 'sounds', 'boot', 'intro', 'dim', 'idle']],
    ['Accessibility', ['textsize', 'contrast', 'motion', 'swapab']],
    ['Controller', ['menukey', 'mouse']],
    ['Network and devices', ['wifi', 'bluetooth', 'remote']],
    ['Steam Library', ['steamcatalog', 'steamcatalog-refresh', 'steamcatalog-disconnect']],
    ['Apps and media', ['plex', 'youtubetv', 'edgeweb', 'systems', 'sgdb', 'restore']],
    ['Profile and system', ['profiles', 'startup', 'shell', 'exit']],
  ];
  function groupSettings(list) {
    const key = (it) => String(it.id).replace(/^action:/, '');
    const out = [];
    const used = new Set();
    SETTING_GROUPS.forEach(([title, ids]) => ids.forEach((id) => {
      const it = list.find((x) => key(x) === id);
      if (it) { out.push({ ...it, group: title }); used.add(it.id); }
    }));
    list.filter((it) => !used.has(it.id)).forEach((it) => out.push({ ...it, group: 'More' }));
    return out;
  }

  // Home shelves name library items by id; fill them in from the item lists.
  function expandShelves(d) {
    const byId = new Map();
    Object.values(d.items || {}).forEach((list) => (list || []).forEach((it) => byId.set(it.id, it)));
    return (d.shelves || []).map((sh) => ({ ...sh,
      items: sh.items.map((c) => (typeof c === 'string' ? (byId.has(c) ? { ...byId.get(c), fixed: true } : null) : c))
        .filter(Boolean) }));
  }

  async function loadOnce() {
    try {
      const fresh = await bridge().state();
      await resolveIcons([...Object.values(fresh.items || {}), ...(fresh.shelves || []).map((sh) => sh.items.filter((c) => typeof c !== 'string'))]);
      fresh.shelves = expandShelves(fresh);
      fresh.mediaShelves = NAV.mediaShelves(fresh.shelves, fresh.podcasts, fresh.items?.apps || []);
      // A presentation-only section: keep the Python library contract and search unchanged.
      fresh.sections = NAV.SECTIONS.map(id => fresh.sections.find(s => s.id === id) || { id, title: id === 'media' ? 'Media & Apps' : id });
      if (fresh.items && fresh.items.settings) fresh.items.settings = groupSettings(fresh.items.settings);
      if (fresh.items && fresh.items.utilities) fresh.items.utilities = NAV.utilityItems(fresh.items.utilities);
      const selected = !st.moving && data ? currentItems()[st.index] : null;
      const selectedShelf = data && NAV.isShelfSection(st.section) && currentShelves()[st.shelf || 0];
      const shelfId = selectedShelf && selectedShelf.id;
      data = fresh;
      document.body.dataset.preview = data.preview ? 'yes' : 'no';
      renderBuildStamp(data.build);
      syncLibrary();
      try { if (data.boot) localStorage.setItem('gn.boot', JSON.stringify(data.boot)); } catch (e) { /* optional */ }
      try { if (data.intro) localStorage.setItem('gn.intro', JSON.stringify(data.intro)); } catch (e) { /* optional */ }
      if (firstLoad) {
        firstLoad = false;
        st = { ...st, section: 'home', zone: 'row', index: 0, shelf: 0 };
        bootReady();
        refreshStatus();
      }
      noteShelfLayout([data.tileSize || 'large', data.textSize || 'normal', data.highContrast ? 'high' : 'normal'].join('|'), $('shelves'));
      document.body.dataset.size = data.tileSize || 'large';
      document.body.dataset.bgmode = data.dynamicBg === false ? 'static' : 'dynamic';
      document.body.dataset.accent = data.accent || 'prism';
      document.body.dataset.glow = data.glow || 'balanced';
      document.body.dataset.bgintensity = data.bgIntensity || 'normal';
      document.body.dataset.artfit = data.artFit || 'fill';
      document.body.dataset.text = data.textSize || 'normal';
      document.body.dataset.contrast = data.highContrast ? 'high' : 'normal';
      document.body.dataset.motion = data.reduceMotion ? 'reduce' : 'normal';
      document.body.dataset.clock = window.GN_CLOCK ? window.GN_CLOCK.prefs(data.clock).size : 'normal';
      paintClock($('hudClock'));
      paintClock($('dimClock'));
      if (NAV.isShelfSection(st.section)) {
        const shelves = currentShelves();
        const nextShelf = shelfId ? shelves.findIndex(sh => sh.id === shelfId) : -1;
        st.shelf = nextShelf >= 0 ? nextShelf : NAV.clamp(st.shelf || 0, shelves.length);
      }
      const list = currentItems();
      const selectedIndex = selected ? list.findIndex((it) => it.id === selected.id) : -1;
      st.index = selectedIndex >= 0 ? selectedIndex : NAV.clamp(st.index, list.length);
      if (st.section === 'games' && !list.length && st.zone === 'row') st.zone = 'tools';
      render();
      // A freshly updated build proves its Home screen works before the old build is let go.
      if (!homeReported && st.section === 'home') {
        homeReported = true;
        bridge().activate('action:home-ready');
      }
      // Safe mode (the supervisor saw GameNow crash repeatedly): offer ways out, once.
      if (data.safeMode && !safeShown && !modal) {
        safeShown = true;
        openSafe();
      }
      // The settings file was damaged and recovered (or reset): say so once, by controller.
      else if (data.notice && !modal) {
        bridge().activate('action:notice-seen');
        openConfirm({ title: 'Settings recovered', text: data.notice, yes: 'OK', no: 'Close', choice: 1 });
      }
    } catch (err) {
      // Show the failure on screen instead of a blank shell, so it can be reported.
      bootDataReady = true;   // never hide the error behind the intro
      endBoot();
      $('heroTitle').textContent = 'GameNow could not load its library';
      $('heroSub').textContent = String((err && (err.message || err)) || err);
    }
  }

  // --- input ---------------------------------------------------------------------------

  // Called from Python for controller presses (see gamenow/web_app.py).
  function onInput(name) {
    if (coveredName) return;   // behind a game: nothing on this page may act
    if (typeof cursorGuard !== 'undefined' && cursorGuard) cursorGuard.onControllerInput();
    if (window.ov && window.ov.isOpen()) return window.ov.onInput(name);
    handle(name);
  }

  // Any input wakes a dimmed screen (and does nothing else), and skips the intro.
  function wake() {
    lastInput = Date.now();
    if (skipBoot()) return true;
    if (stopAmbient()) return true;
    if (!$('dim').classList.contains('hidden')) {
      $('dim').classList.add('hidden');
      return true;
    }
    return false;
  }

  function handle(name) {
    if (coveredName) return;
    if (wake() || !data) return;
    if (splashName) return;   // Python handles B while launching
    if (modal) {
      if (name === 'start-hold') return;   // Orbit's own (D-88); nothing in a dialog
      if (name === 'start') return bridge().activate('action:controlcentre');
      sound(name === 'b' ? 'back' : name === 'a' ? 'select' : 'move');
      return handleModal(name);
    }
    // A Home layout other than Classic (D-85) takes input first while it is on screen.
    if (typeof layoutShown !== 'undefined' && layoutShown && layoutShown.onInput(name)) return syncLayoutInput();
    if (name === 'start-hold') return;   // Start held 2 s is only Orbit's dial (D-88)
    if (name === 'start') return bridge().activate('action:controlcentre');
    if (appMovePending && st.moving && (name === 'left' || name === 'right')) return;
    const before = JSON.stringify(st);
    const oldSection = st.section;
    const switching = name === 'lb' || name === 'rb' || (st.zone === 'rail' && (name === 'left' || name === 'right'));
    if (switching) rememberSection();
    const result = NAV.reduce(st, name, navCtx());
    st = result.state;
    if (switching && st.section !== oldSection) restoreSection();
    // With a page layout on Home, Back from another section's tabs goes Home to it.
    if (name === 'b' && oldSection !== 'home' && st.zone === 'rail' && typeof layoutFor === 'function' && layoutFor('home')) {
      rememberSection();
      st = { ...st, section: 'home', zone: 'row', stack: [] };
      restoreSection();
    }
    if (st.section === 'games' && !libraryGames.length && st.zone === 'row') st.zone = 'tools';
    if (name === 'a' && result.effects.length) sound('select');
    else if (name === 'b') sound('back');
    else if (JSON.stringify(st) !== before) sound('move');
    if (JSON.stringify(st) !== before || result.effects.length) render();
    if (name === 'a') pressed();
    result.effects.forEach(runEffect);
  }

  // A short "pressed" state on whatever A was used on, so the press is seen as well as heard.
  function pressed() {
    // Only what is on screen: hidden sections keep their DOM (Home keeps its scroll positions).
    const where = st.zone === 'rail' ? '#rail .tab.focus'
      : st.zone === 'tools' ? '#libraryTools .focus'
      : st.section === 'settings' ? '#settingsView .set-row.focus'
        : NAV.isShelfSection(st.section) ? '#shelves .card.focus' : '#row .card.focus';
    const el = document.querySelector(where);
    if (!el) return;
    el.classList.add('pressed');
    setTimeout(() => el.classList.remove('pressed'), 140);
  }

  // --- sounds ----------------------------------------------------------------------------

  let audio = null;
  const TONES = { move: [660, 0.035, 0.05], select: [880, 0.07, 0.08], back: [440, 0.06, 0.07] };
  function sound(kind) {
    if (!data || !data.sounds) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const [freq, length, level] = TONES[kind] || TONES.move;
      const t = audio.currentTime;
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, t);
      osc.frequency.exponentialRampToValueAtTime(freq * 1.25, t + length);
      gain.gain.setValueAtTime(level, t);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
      osc.connect(gain).connect(audio.destination);
      osc.start(t);
      osc.stop(t + length + 0.02);
    } catch (e) { /* sound is optional */ }
  }

  // --- launch screen, status bar, dimmer --------------------------------------------------

  let splashTimer = null;
  function splash(name) {
    // The backend clears this within 25 seconds; never let a missed message strand the screen.
    clearTimeout(splashTimer);
    if (name) splashTimer = setTimeout(() => splash(null), 35000);
    splashName = name || null;
    $('splashName').textContent = name || '';
    $('splash').classList.toggle('hidden', !splashName);
  }

  // Behind a Steam game: a still "Playing ..." backdrop that ignores every input, so a stray
  // click or key can never start anything. Podcast audio and Prism's podcast controls go on.
  function covered(name) {
    coveredName = name || null;
    if (coveredName) {
      splash(null);
      stopAmbient();
      $('dim').classList.add('hidden');
    } else {
      lastInput = Date.now();   // no screensaver the moment GameNow comes back
    }
    $('playCoverName').textContent = coveredName || '';
    $('playCover').classList.toggle('hidden', !coveredName);
    document.body.classList.toggle('is-covered', Boolean(coveredName));
  }
  for (const type of ['keydown', 'beforeinput', 'pointerdown', 'pointerup', 'mousedown', 'mouseup', 'click', 'dblclick', 'auxclick', 'contextmenu', 'wheel', 'keyup', 'keypress']) {
    document.addEventListener(type, (ev) => {
      if (!coveredName) return;
      ev.preventDefault();
      ev.stopImmediatePropagation();
    }, { capture: true, passive: false });
  }

  // Build number, commit and build time under the logo (issue #32). Information only: never a
  // focus target, so controller movement is unchanged.
  function renderBuildStamp(build) {
    const box = $('buildStamp');
    if (!box) return;
    const text = window.GN_BUILD ? window.GN_BUILD.label(build) : '';
    box.textContent = text;
    box.title = text && window.GN_BUILD ? window.GN_BUILD.detail(build) : '';
    box.hidden = !text;
  }

  // The clock in the top bar, on the dim screen and on the screensaver (D-84). Each element has
  // a .clock-time and a .clock-date child; the date is empty (and hidden) unless it's turned on.
  function paintClock(el) {
    if (!el) return;
    const now = new Date();
    const parts = window.GN_CLOCK ? window.GN_CLOCK.parts(now, data && data.clock)
      : { time: now.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }), date: '' };
    const time = el.querySelector('.clock-time');
    const date = el.querySelector('.clock-date');
    if (time) time.textContent = parts.time; else el.textContent = parts.time;
    if (date) date.textContent = parts.date;
  }

  const BATTERY = { full: 4, medium: 3, low: 2, empty: 1, wired: 0, unknown: 0 };
  // The Couch Co-op shelf shows while two or more controllers are connected: reload when
  // that changes.
  let manyPads = null;

  function renderStatus(status) {
    const pads = (status && status.pads) || [];
    const many = pads.length >= 2;
    if (manyPads !== null && many !== manyPads && !modal) load();
    manyPads = many;
    $('hudPads').innerHTML = pads.map((p) => {
      const bars = BATTERY[p.battery];
      const level = p.battery === 'wired' ? '<i class="plug">\u26A1</i>'
        : bars ? `<i class="bat b${bars}" title="${esc(p.battery)}"></i>` : '';
      return `<span class="ctl${p.battery === 'low' || p.battery === 'empty' ? ' warn' : ''}">` +
        `<svg viewBox="0 0 24 24"><rect x="2.5" y="7" width="19" height="10.5" rx="5"/><path d="M7.5 12.2h3M9 10.7v3"/></svg>` +
        `${pads.length > 1 ? `<sub>${p.slot}</sub>` : ''}${level}</span>`;
    }).join('');
    const net = status && status.network;
    $('hudNet').innerHTML = net === 'wifi'
      ? `<svg viewBox="0 0 24 24" aria-label="Wi-Fi${status.signal ? ` ${status.signal}%` : ''}"><path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.6 16a5 5 0 0 1 6.8 0"/><circle cx="12" cy="19" r="1"/></svg>`
      : net === 'ethernet'
        ? '<svg viewBox="0 0 24 24"><rect x="5" y="4" width="14" height="11" rx="2"/><path d="M9 15v4h6v-4M9 8v3M12 8v3M15 8v3"/></svg>'
        : net === 'offline' ? '<span class="warn">Offline</span>' : '';
  }

  function refreshStatus() {
    paintClock($('hudClock'));
    if (!window.pywebview || !bridge().status) return;
    bridge().status().then(renderStatus).catch(() => {});
  }

  setInterval(() => {
    paintClock($('hudClock'));
    paintClock($('dimClock'));
    const minutes = data && data.dimMinutes;
    if (window.ov && window.ov.isOpen()) return;
    const idle = Date.now() - lastInput;
    if (minutes && !splashName && !coveredName && !modal && idle > minutes * 60000 && $('dim').classList.contains('hidden')) {
      // An hour of screensaver, then the plain dark screen (less power, nothing to burn in).
      const slides = (data.ambient || []);
      if (data.idleScreen === 'screensaver' && slides.length && idle < (minutes + 60) * 60000) startAmbient(slides);
      else { stopAmbient(); $('dim').classList.remove('hidden'); }
    }
  }, 10000);

  // --- screensaver -------------------------------------------------------------------------
  // Two layers crossfade between backdrops; each slowly pans and zooms a different way. The
  // caption (clock, name, a line about it) moves to another corner with every slide.

  const AMBIENT_EVERY = 14000;
  const PANS = ['kb1', 'kb2', 'kb3', 'kb4'];
  const CORNERS = ['bl', 'br', 'tr', 'tl'];
  let ambient = null;   // { slides, i, layer, timer } while it runs

  function startAmbient(slides) {
    if (ambient) return;
    const order = slides.slice().sort(() => Math.random() - 0.5);
    ambient = { slides: order, i: 0, layer: 0, timer: null };
    $('ambient').classList.remove('hidden');
    showSlide();
    ambient.timer = setInterval(showSlide, AMBIENT_EVERY);
  }

  function showSlide() {
    if (!ambient) return;
    const slide = ambient.slides[ambient.i % ambient.slides.length];
    const layers = [$('ambA'), $('ambB')];
    const next = layers[ambient.layer];
    const prev = layers[1 - ambient.layer];
    next.style.backgroundImage = `url("${String(slide.image).replace(/"/g, '%22')}")`;
    next.className = `amb-layer ${PANS[ambient.i % PANS.length]}`;
    void next.offsetWidth;   // restart the pan
    next.classList.add('on');
    prev.classList.remove('on');
    const cap = $('ambCaption');
    cap.classList.remove('show');
    setTimeout(() => {
      if (!ambient) return;
      paintClock($('ambClock'));
      $('ambName').textContent = slide.name || '';
      $('ambLine').textContent = slide.line || '';
      cap.className = `amb-caption ${CORNERS[ambient.i % CORNERS.length]}`;
      void cap.offsetWidth;
      cap.classList.add('show');
    }, 900);
    ambient.i += 1;
    ambient.layer = 1 - ambient.layer;
  }

  function stopAmbient() {
    if (!ambient) return false;
    clearInterval(ambient.timer);
    ambient = null;
    $('ambient').classList.add('hidden');
    $('ambA').classList.remove('on');
    $('ambB').classList.remove('on');
    return true;
  }
  setInterval(refreshStatus, 30000);
  const cursorGuard = window.GN_CURSOR ? window.GN_CURSOR.attach(document) : null;
  document.addEventListener('mousemove', () => { lastInput = Date.now(); }, { passive: true });

  // A deliberate click on the screensaver or the dark screen wakes GameNow and does nothing
  // else (issue #45). Both overlays cover the page, so the waking click never reaches a tile,
  // and a second click straight after it (a double click) is dropped too. Moving the mouse
  // only resets the idle clock, so a nudge on the desk never wakes the screen.
  const WAKE_CLICK_GUARD_MS = 400;
  let clickWokeAt = 0;
  function wakeFromClick(ev) {
    ev.preventDefault();
    ev.stopPropagation();
    if (wake()) clickWokeAt = Date.now();
  }
  $('ambient').addEventListener('click', wakeFromClick);
  $('dim').addEventListener('click', wakeFromClick);
  for (const type of ['click', 'dblclick']) {
    document.addEventListener(type, (ev) => {
      if (!clickWokeAt || Date.now() - clickWokeAt >= WAKE_CLICK_GUARD_MS) return;
      ev.preventDefault();
      ev.stopImmediatePropagation();
    }, { capture: true });
  }

  // --- startup animation ------------------------------------------------------------------
  // The bundled Obsidian intro video (once, or every start: D-92), then the Startup animation:
  // mode 'intro' (built-in logo), 'video' (the user's boot.mp4) or 'off'.

  // The choice comes from the last run (saved in this profile's local storage), because the
  // page must decide before the backend answers. First run: the intro video (bootplan.js).
  function stored(key) {
    try { return localStorage.getItem(key); } catch (e) { return null; }
  }
  const bootPlan = window.GN_BOOTPLAN.plan(stored('gn.boot'), stored('gn.intro'));
  // 'introvideo' (intro.mp4), 'video' (boot.mp4), 'intro' (logo), 'off', or 'skipped' (a
  // video stopped by a button while the library still loads: the logo shows until it is there).
  let bootKind = bootPlan.intro ? 'introvideo' : bootPlan.normal;
  let booting = bootKind !== 'off';
  let bootMinUntil = Date.now() + 1800;
  let bootDataReady = false;
  let introPlayed = false;   // the intro video really started (it counts as seen)
  let introGuard = null;     // ends an intro that never starts, or runs far past its length
  let bootTry = 0;           // a newer video attempt makes callbacks from an older one stale

  function showBootLogo() {
    const video = $('bootVideo');
    video.pause();
    video.removeAttribute('src');
    video.hidden = true;
    $('boot').classList.remove('video');
  }
  function playBootVideo(src, onFail) {
    const attempt = ++bootTry;
    const live = (fn) => (...args) => { if (attempt === bootTry && booting) fn(...args); };
    const video = $('bootVideo');
    $('boot').classList.add('video');
    video.hidden = false;
    video.muted = false;
    video.onended = live(endBoot);
    video.onerror = live(onFail);
    video.src = src;
    bootMinUntil = Infinity;   // a video plays to the end (or until a button is pressed)
    video.play().catch(live(() => { video.muted = true; video.play().catch(live(onFail)); }));
  }
  // The intro could not play: fall back to the normal start screen.
  function introFailed() {
    if (bootKind !== 'introvideo') return;   // reported once (an error can follow a refused play)
    clearTimeout(introGuard);
    bootTry += 1;
    bootKind = bootPlan.normal;
    if (bootKind === 'video') { playBootVideo(bootPlan.video, endBoot); return; }
    showBootLogo();
    bootMinUntil = bootKind === 'intro' ? Date.now() + 1800 : 0;
    if (bootDataReady) setTimeout(endBoot, Math.max(0, bootMinUntil - Date.now()));
  }
  function startBoot() {
    if (!booting) return;
    $('boot').classList.remove('hidden');
    if (bootKind === 'introvideo') {
      const video = $('bootVideo');
      video.onplaying = () => {
        if (bootKind !== 'introvideo' || introPlayed) return;
        introPlayed = true;
        clearTimeout(introGuard);
        const seconds = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : 30;
        introGuard = setTimeout(() => { if (bootKind === 'introvideo') skipBoot(); }, seconds * 1000 + 3000);
      };
      introGuard = setTimeout(() => { if (booting && bootKind === 'introvideo' && !introPlayed) introFailed(); }, 6000);
      playBootVideo(window.GN_BOOTPLAN.INTRO_SRC, introFailed);
    } else if (bootKind === 'video') {
      playBootVideo(bootPlan.video, endBoot);
    }
  }
  function bootReady() {
    bootDataReady = true;
    if (booting && bootMinUntil !== Infinity) setTimeout(endBoot, Math.max(0, bootMinUntil - Date.now()));
  }
  // Python keeps whether the intro has played; the page's copy is updated at once too, so
  // quitting before the next refresh does not play it again.
  function noteIntroPlayed() {
    if (!introPlayed || !data || data.intro !== 'first') return;
    try { localStorage.setItem('gn.intro', JSON.stringify(window.GN_BOOTPLAN.afterPlayed(data.intro))); } catch (e) { /* optional */ }
    data.intro = 'no';
    bridge().activate('action:intro-seen').catch(() => {});
  }
  function endBoot() {
    if (!booting) return;
    if (!bootDataReady) { bootMinUntil = 0; return; }   // the library is not there yet
    booting = false;
    clearTimeout(introGuard);
    const boot = $('boot');
    boot.classList.add('done');
    const video = $('bootVideo');
    if (!video.hidden) video.pause();
    setTimeout(() => boot.classList.add('hidden'), 450);
    noteIntroPlayed();
  }
  function skipBoot() {
    if (!booting) return false;
    bootMinUntil = 0;
    if (bootDataReady) endBoot();
    // Still loading: stop the video and show the logo until the library is there.
    else if (!$('bootVideo').hidden) { bootTry += 1; bootKind = 'skipped'; clearTimeout(introGuard); showBootLogo(); }
    return true;
  }
  startBoot();
  // The built-in intro never outlasts a slow start: the page explains a delay itself.
  setTimeout(() => {
    if (booting && bootKind === 'intro') { bootDataReady = true; endBoot(); }
  }, 12000);

  let steamPollBusy = false;
  function refreshOwnedGames() {
    if (steamPollBusy || !libraryOwned || st.section !== 'games' || document.hidden || coveredName) return Promise.resolve();
    steamPollBusy = true;
    const request = ownedRequest;
    return bridge().steam_catalog_games().then(r => {
      if (request !== ownedRequest || !libraryOwned || st.section !== 'games' || document.hidden || coveredName) return;
      const selected = currentItems()[st.index];
      const id = selected?.id, appid = selected?.steamAppid;
      ownedGames = r.items || [];
      syncLibrary();
      const index = libraryGames.findIndex(it => it.id === id || (appid && it.steamAppid === appid));
      if (index >= 0) st.index = index;
      render();
    }).catch(() => {}).finally(() => { steamPollBusy = false; });
  }
  setInterval(refreshOwnedGames, 3000);

  function activateOwnedSteam(id) {
    const item = ownedGames.find(it => it.id === id);
    if (!item) return;
    const appid = id.slice('owned-steam:'.length);
    if (item.installState === 'installed') {
      return bridge().steam_install_play(appid).then(r => {
        if (r?.splash) splash(r.splash);
        else if (r?.message) toast(r.message);
      });
    }
    if (['queued', 'downloading', 'finishing'].includes(item.installState)) {
      return bridge().steam_downloads_open().then(r => { if (!r?.ok) toast('Could not open Steam downloads.'); });
    }
    if (item.installState === 'sent') return;
    openConfirm({title: `Install ${item.name}?`, text: 'Install on this PC. Steam may ask you to confirm the installation location.', yes: 'Install', no: 'Cancel', choice: 1}, () => {
      bridge().steam_install(appid).then(r => {
        if (!r?.ok) toast(r?.error || 'Could not open Steam.');
        return refreshOwnedGames();
      }).catch(() => toast('Could not open Steam.'));
    });
  }

  let activateInFlight = false;
  function runEffect(e) {
    if (e.type === 'activate') {
      if (String(e.id).startsWith('owned-steam:')) return activateOwnedSteam(e.id);
      // The episode already loaded: A pauses or resumes it here, without asking Python again.
      if (pod && e.id === pod.card) return podToggle();
      if (activateInFlight) return;
      activateInFlight = true;
      bridge().activate(e.id).then((r) => {
        activateInFlight = false;
        if (!r) return;
        if (r.splash) return splash(r.splash);
        if (r.podcast) return podLoad(r.podcast, e.id);
        if (r.open === 'podcasts') return openPodList(r);
        if (r.open === 'podsetup') return openPodSetup(r);
        if (r.failed) return launchFailed(r.failed);
        if (r.youtubeSetup) return openYoutubeSetup(r.youtubeSetup);
        if (r.open === 'youtubeplayer') return openYoutubePlayer(r);
        if (r.open === 'add') return openAdd();
        if (r.open === 'sgdb') return openKey();
        if (r.open === 'steamcatalog') return openSteamCatalog();
        if (r.open === 'steamcatalog-refresh') return steamCatalogAction('steam_catalog_refresh');
        if (r.open === 'steamcatalog-disconnect') return openConfirm({ title: 'Disconnect Steam Library?', text: 'Remove the connection and cached owned games.', yes: 'Disconnect', no: 'Cancel' }, () => steamCatalogAction('steam_catalog_disconnect'));
        if (r.open === 'mouse') return openMouse();
        if (r.open === 'clock') return openClock();
        if (r.open === 'theme') return openTheme(r.themes);
        if (r.open === 'brand') return openBrand(r.brand);
        if (r.open === 'import') return openImport();
        if (r.open === 'scanfolder') return openFolderScan();
        if (r.open === 'plexlink') return openPlexLink(r.code, r.url);
        if (r.open === 'stats') return openStats(r.stats);
        if (r.open === 'storage') return openStorage(r.storage);
        if (r.open === 'wifi') return openWifi();
        if (r.open === 'captures') return openCaptures(r.captures);
        if (r.open === 'profiles') return openProfiles(r.profiles);
        if (r.open === 'bluetooth') return openBluetooth(r.bluetooth);
        if (r.open === 'pick') return openPick();
        if (r.open === 'remote') return openRemote(r);
        if (r.open === 'capture') return openCapture(r.label);
        if (r.confirm) {
          const c = r.confirm;
          return openConfirm({ title: c.title, text: c.text, yes: c.yes, no: c.no, choice: c.choice },
            () => runEffect({ type: 'activate', id: c.then }));
        }
        if (r.message) toast(r.message);
        if (r.refresh !== false) return load();
      }).catch(() => { activateInFlight = false; });
    } else if (e.type === 'remove') {
      openConfirm({ title: 'Remove shortcut', yes: 'Remove',
        text: `Remove "${e.name}" from GameNow? The game itself is not deleted.` },
      () => bridge().remove(e.id).then(r => { if (r && r.message) toast(r.message); return load(); }));
    } else if (e.type === 'move') {
      if (!e.neighborId) return bridge().move(e.id, e.delta).then(load);
      const restoreAfterFailure = (message) => {
        if (st.section === 'media' && currentShelves()[st.shelf || 0]?.id === 'apps') {
          st = focusItem(e.id);
          render();
        }
        toast(message || 'Could not move that app.');
      };
      appMovePending = true;
      return bridge().move(e.id, e.delta, e.neighborId)
        .then(result => { if (!result?.ok) restoreAfterFailure(result?.message); })
        .catch(() => restoreAfterFailure())
        .then(load)
        .finally(() => { appMovePending = false; });
    } else if (e.type === 'options') {
      openOptions(e);
    } else if (e.type === 'search') {
      openSearch();
    } else if (e.type === 'library-tool') {
      activateLibraryTool(e.index);
    } else if (e.type === 'browse') {
      // Home's All Games card: the whole library, even if Favourites only was on (the sort stays).
      rememberSection();
      if (libraryFavourites) { libraryFavourites = false; syncLibrary(); }
      st = NAV.browse(st, e.section);
      if (st.section === 'games' && !libraryGames.length) st = { ...st, zone: 'tools', toolIndex: 0 };
      render();
    }
  }

  // Keyboard: arrows, Enter, Escape, Delete, X, Tab/Shift+Tab for sections.
  document.addEventListener('keydown', (ev) => {
    if (coveredName) { ev.preventDefault(); return; }
    if (wake()) { ev.preventDefault(); return; }
    const typing = ev.target && ev.target.tagName === 'INPUT';
    if (typing) {
      if (ev.key === 'Escape' && modal) { ev.preventDefault(); closeModal(); }
      else if (ev.key === 'Enter' && modal && form() && !modal.tree) { ev.preventDefault(); modal.osk = null; submitForm(); }
      else if (ev.key === 'Enter' && modal) { ev.preventDefault(); handleModal('a'); }
      return;
    }
    // A real keyboard types into the on-screen keyboard's box too.
    if (modal && modal.osk && !ev.ctrlKey && !ev.altKey && (ev.key.length === 1 || ev.key === 'Backspace')) {
      ev.preventDefault();
      const ks = modal.osk.state;
      if (ev.key === 'Backspace') return handleOsk('x');
      modal.osk.state = { ...ks, value: (ks.value + ev.key).slice(0, ks.max), shift: ks.shift === 'once' ? 'off' : ks.shift };
      setFieldValue(modal.osk.field, modal.osk.state.value);
      return renderModal();
    }
    // Escape outside dialogs: tap for the Control Centre, hold to exit (issue #28). In a
    // dialog it still cancels; Backspace stays Back everywhere.
    if (ev.key === 'Escape' && !modal) {
      ev.preventDefault();
      return escapeDown(ev.repeat);
    }
    if (!modal && (ev.key === '/' || (ev.ctrlKey && (ev.key === 'f' || ev.key === 'F')))) {
      ev.preventDefault();
      return openSearch();
    }
    if (ev.key === 'Tab') {
      ev.preventDefault();
      return handle(ev.shiftKey ? 'lb' : 'rb');
    }
    // M opens and closes a layout's dial, like holding Start (D-88); Escape tapped is the Control Centre.
    if (typeof layoutShown !== 'undefined' && layoutShown && !modal && (ev.key === 'm' || ev.key === 'M')) {
      ev.preventDefault();
      return handle('start-hold');
    }
    const name = KEY_MAP[ev.key];
    if (name) {
      ev.preventDefault();
      handle(name);
    }
  });

  // --- Escape: tap for the Control Centre, hold three seconds to exit (issue #28) -------
  // The gesture logic is in escape.js. Only keys that reach this page count: Escape in a game
  // or another app never comes here. While the Control Centre is open, menu.js takes Escape
  // first (Back, or close at the top level).
  const ESC = window.GN_ESCAPE;
  let escState = ESC.initial();
  let escTimer = null;
  let exitRequested = false;
  const escapeReady = () => Boolean(data) && !modal && !splashName && !coveredName && !exitRequested
    && !document.body.classList.contains('prism-open');
  function escapeDown(repeat) {
    if (!escapeReady()) return;
    escState = ESC.press(escState, performance.now(), repeat).state;
    if (escState.down && escTimer === null) escTimer = setInterval(escapeTick, 50);
  }
  function escapeTick() {
    if (!escapeReady()) return escapeCancel();
    const now = performance.now();
    const r = ESC.tick(escState, now);
    escState = r.state;
    showEscapeHold(ESC.progress(escState, now));
    if (r.action) escapeAct(r.action);
  }
  function escapeUp() {
    if (!escState.down) return false;
    const ready = escapeReady();
    const r = ESC.release(escState, performance.now());
    escState = r.state;
    escapeStop();
    if (r.action && ready) escapeAct(r.action);
    return true;
  }
  function escapeStop() {
    if (escTimer !== null) clearInterval(escTimer);
    escTimer = null;
    showEscapeHold(null);
  }
  function escapeCancel() {
    escState = ESC.cancel();
    escapeStop();
  }
  function escapeAct(action) {
    if (action === 'exit') {
      // The same path as Settings > Exit GameNow; asked for once only.
      if (exitRequested) return;
      exitRequested = true;
      escapeStop();
      showEscapeHold(1, 'Exiting GameNow');
      bridge().activate('action:exit').then((r) => {
        if (r && r.message) { exitRequested = false; showEscapeHold(null); toast(r.message); }
      }, () => { exitRequested = false; showEscapeHold(null); });
      return;
    }
    lastInput = Date.now();
    bridge().activate('action:controlcentre').then((r) => { if (r && r.message) toast(r.message); });
  }
  function showEscapeHold(value, text) {
    const box = $('holdExit');
    if (!box) return;
    box.classList.toggle('show', value !== null);
    if (value === null) return;
    $('holdExitText').textContent = text || 'Keep holding Esc to exit GameNow';
    $('holdExitBar').style.transform = `scaleX(${value})`;
  }
  document.addEventListener('keyup', (ev) => {
    if (ev.key === 'Escape' && escapeUp()) ev.preventDefault();
  });
  // Focus loss cancels an unfinished hold: its keyup may never arrive here.
  window.addEventListener('blur', escapeCancel);
  document.addEventListener('visibilitychange', () => { if (document.hidden) escapeCancel(); });

  // --- rendering -----------------------------------------------------------------------

  function render() {
    paintTheme();
    renderRail();
    renderHero();
    renderRow();
    renderHint();
    syncLayout();
    paintBrand();
  }

  // --- Home layouts (D-85, layouts.js) -----------------------------------------------------
  // Classic is this file's own tabs and rows. Another layout draws on #layoutHost while the
  // player is on a section it takes; the sections underneath keep their state.
  let layoutShown = null;
  let layoutInputOn = false;
  const layoutMounted = new Set();
  const LAYOUTS = window.GN_LAYOUTS;
  function layoutFor(section) {
    return LAYOUTS && data ? LAYOUTS.active(data.layout, section, Boolean(coveredName)) : null;
  }
  const layoutApi = {
    data: () => data,
    activate: (id, name) => runEffect({ type: 'activate', id, name }),
    options: (it) => openOptions({ id: it.id, name: it.name, movable: false, removable: Boolean(it.canRemove) }),
    search: () => openSearch(),
    section: (id) => runEffect({ type: 'browse', section: id }),
    controlCentre: () => bridge().activate('action:controlcentre'),
    favourite: (id) => bridge().item_action(id, 'favorite').then((r) => { if (r && r.message) toast(r.message); return load(); }),
    coverSample: (id) => bridge().activate(`action:cover-sample:${id}`).then((r) => (r && r.cover) || null).catch(() => null),
    sound: (kind) => sound(kind),
    toast: (text) => toast(text),
    glyph: (button) => glyph(button),
    badge: (button) => glyph(badgeKey(button)),
    // Plain text for a button, for layouts that draw their own glyph (start is the menu button;
    // ls is the left stick). Follows the controller family and Swap A and B like glyph() does.
    label: (button) => {
      if (button === 'ls') return 'LS';
      const set = GLYPHS[(data && data.padStyle) || 'xbox'] || GLYPHS.xbox;
      const k = button === 'start' ? 'menu' : badgeKey(button);
      return set[k] || String(button).toUpperCase();
    },
    playTime: (seconds) => playTime(seconds),
    setInputMode: () => syncLayoutInput(),
    esc,
  };
  function syncLayout() {
    const def = layoutFor(st.section);
    const host = $('layoutHost');
    if (layoutShown && layoutShown !== def) {
      try { layoutShown.hide(); } catch (e) { /* a layout must never break Classic */ }
    }
    layoutShown = def;
    document.body.dataset.layout = def ? def.id : 'classic';
    if (host) host.classList.toggle('hidden', !def);
    if (def && host) {
      try {
        if (!layoutMounted.has(def.id)) { layoutMounted.add(def.id); def.mount(host, layoutApi); }
        def.show(data);
      } catch (e) {
        console.error(e);
        layoutShown = null;
        host.classList.add('hidden');
        document.body.dataset.layout = 'classic';
      }
    }
    syncLayoutInput();
  }
  // Ask Python for the analog stick and Start only while a layout that wants them is in front.
  function syncLayoutInput() {
    const overlaid = Boolean(modal || splashName || coveredName || (window.ov && window.ov.isOpen && window.ov.isOpen()));
    const want = LAYOUTS ? LAYOUTS.wantsInput(layoutShown, overlaid) : false;
    if (want === layoutInputOn) return;
    layoutInputOn = want;
    try { bridge().activate(`action:layout-input:${want ? 'on' : 'off'}`); } catch (e) { /* bridge not ready */ }
  }
  setInterval(syncLayoutInput, 250);
  function layoutStick(x, y) {
    if (!layoutShown || modal || splashName || coveredName || typeof layoutShown.onStick !== 'function') return;
    layoutShown.onStick(Number(x) || 0, Number(y) || 0);
  }

  // Section tabs across the top, between the LB and RB glyphs that switch them. The current
  // section is underlined; when the tabs themselves have focus it also gets the focus ring.
  function renderRail() {
    const tab = (sec) => {
      const active = sec.id === st.section;
      const focus = st.zone === 'rail' && active;
      return `<button type="button" class="tab${active ? ' active' : ''}${focus ? ' focus' : ''}" data-section="${esc(sec.id)}"` +
        `${active ? ' aria-current="page"' : ''}>${esc(sec.title)}</button>`;
    };
    const railHtml = `${glyph('lb')}${data.sections.map(tab).join('')}${glyph('rb')}`;
    if ($('rail').innerHTML !== railHtml) $('rail').innerHTML = railHtml;
    $('stage').classList.toggle('settings', st.section === 'settings');
    $('stage').classList.toggle('games', st.section === 'games');
    $('stage').classList.toggle('home', NAV.isShelfSection(st.section));
    $('stage').classList.toggle('media', st.section === 'media');
    // Home only (not Media): one main row above the fold, a taller hero and a next-shelf cue.
    $('stage').classList.toggle('front', st.section === 'home');
    document.body.classList.toggle('home-front', st.section === 'home');
  }


  // Replays an entrance animation. Switching between two keyframe names (the `again` class)
  // restarts it without reading layout first; removing and re-adding the class needed a forced
  // reflow, which on a tab switch laid out the old tab's cards once more just to throw them away (#35).
  function restartEntrance(el, on, cls = 'enter') {
    if (!on) { el.classList.remove(cls, 'again'); return; }
    if (el.classList.contains(cls)) el.classList.toggle('again');
    else el.classList.add(cls);
  }

  let heroKey = null;
  const GAMES_BACKDROP_DELAY = 220;
  let backdropTimer = null, bgSettled = null;
  function renderHero() {
    const items = currentItems();
    const cur = st.section === 'settings' ? null : items[st.index];
    const play = $('heroPlay');
    // Replay the entrance only when the selection changes, not on every refresh.
    const key = cur ? cur.id : `empty:${st.section}`;
    if (key !== heroKey) {
      heroKey = key;
      restartEntrance($('hero'), st.section !== 'games' && !reducedMotion());
    }
    renderHeroIcon(cur);
    // Games shows the selected game's artwork behind the grid too, once the selection has
    // rested for a moment, so holding the D-pad across the library doesn't load every picture.
    clearTimeout(backdropTimer);
    if (st.section === 'games' && cur && cur.id !== bgSettled) {
      const id = cur.id;
      backdropTimer = setTimeout(() => { bgSettled = id; setBackdrop(cur); }, GAMES_BACKDROP_DELAY);
    } else {
      bgSettled = st.section === 'games' && cur ? cur.id : null;
      setBackdrop(cur);
    }
    if (!cur) {
      $('kicker').textContent = sectionInfo(st.section).title;
      const filtered = st.section === 'games' && libraryFavourites;
      $('heroTitle').textContent = filtered ? 'No favourites yet' : emptyTitle(st.section);
      $('heroSub').textContent = filtered ? 'Choose All games to return to your library.' : emptySub(st.section);
      play.hidden = true;
      $('heroAlt').innerHTML = '';
      return;
    }
    $('kicker').innerHTML = heroMeta(cur).map(esc).join('<span class="dot">\u00B7</span>');
    $('heroTitle').textContent = cur.name;
    // Stock apps get a line about the service; games and apps show only their facts (the
    // generic "Opens the ... app" descriptions are not repeated here).
    $('heroSub').textContent = cur.kind === 'tile' ? (cur.tagline || '') : (cur.description || '');
    play.hidden = false;
    play.innerHTML = `${buttonGlyph('a')}<span>${esc(primaryLabel(cur))}</span>`;
    $('heroAlt').innerHTML = cur.id === NAV.ALL_GAMES ? '' : `${buttonGlyph('x')}<span>Options</span>`;
  }

  // The word on the main button for an item.
  function primaryLabel(cur) {
    if (!cur) return 'Select';
    if (cur.id === NAV.ALL_GAMES) return 'Browse';
    if (cur.kind === 'tile') return cur.category === 'game' ? 'Play' : 'Launch';
    if (cur.kind === 'plex') return cur.progress > 0 ? 'Resume' : cur.local === false ? 'Open' : 'Play';
    if (cur.kind === 'podcast') {
      if (pod && pod.card === cur.id) return player.paused ? 'Resume' : 'Pause';
      return cur.progress > 0 ? 'Resume' : 'Play';
    }
    if (st.section === 'settings') {
      const on = typeof cur.toggle === 'boolean' ? cur.toggle : cur.subtitle === 'On' ? true : cur.subtitle === 'Off' ? false : null;
      return on === null ? 'Select' : on ? 'Turn off' : 'Turn on';
    }
    return 'Open';
  }

  // Facts we already have about the item: what it is, when it was last played, how long.
  function heroMeta(cur) {
    if (cur.kind !== 'tile') return [cur.kicker, cur.subtitle].filter(Boolean);
    const parts = [];
    const recent = String(cur.id).startsWith('recent:');
    parts.push(recent ? 'Recently played' : (cur.kicker || ''));
    const played = recent ? cur.subtitle : playedLabel(cur.lastPlayed);
    if (played) parts.push(played);
    if (cur.playSeconds >= 60) parts.push(`${playTime(cur.playSeconds)} played`);
    return parts.filter(Boolean);
  }

  function playedLabel(ts) {
    if (!ts) return '';
    const then = new Date(ts * 1000);
    const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const diff = Math.round((day(new Date()) - day(then)) / 86400000);
    if (diff <= 0) return 'Played today';
    if (diff === 1) return 'Played yesterday';
    if (diff < 7) return `Played ${diff} days ago`;
    return `Played ${then.toLocaleDateString([], { day: 'numeric', month: 'short' })}`;
  }

  function buttonGlyph(key) {
    const set = GLYPHS[(data && data.padStyle) || 'xbox'] || GLYPHS.xbox;
    return `<span class="glyph-btn">${esc(set[badgeKey(key)] || key)}</span>`;
  }

  // Background: the selected item's wide artwork (crossfaded between two layers) over a soft
  // glow in its colour. Only artwork already on this PC is used; nothing is downloaded for it.
  let bgKey = null;
  let bgLayer = 0;
  function setBackdrop(cur) {
    const dynamic = data && data.dynamicBg !== false && !data.highContrast;
    const glow = dynamic && cur && cur.color ? cur.color : '#69aeff';
    const glowStyle = $('bgGlow').style;
    if (glowStyle.getPropertyValue('--glow') !== glow) glowStyle.setProperty('--glow', glow);
    const art = dynamic && cur && cur.kind !== 'action' && cur.hero ? cur.hero : '';
    if (art === bgKey) return;
    bgKey = art;
    const layers = [$('bgArtA'), $('bgArtB')];
    const next = layers[bgLayer];
    layers[1 - bgLayer].classList.remove('on');
    if (!art) {
      layers.forEach((layer) => { layer.classList.remove('on'); layer.style.backgroundImage = ''; });
      return;
    }
    next.style.backgroundImage = `url("${String(art).replace(/"/g, '%22')}")`;
    next.classList.add('on');
    bgLayer = 1 - bgLayer;
  }

  // Utilities show their icon large in the hero; games and apps have their artwork behind.
  function renderHeroIcon(cur) {
    const box = $('heroIcon');
    const stockLogo = cur && NAV.isShelfSection(st.section) &&
      ['stock/stock-plex.png', 'stock/stock-youtube.png', 'stock/stock-netflix.png', 'stock/stock-ytmusic.png'].includes(cur.icon);
    box.classList.toggle('stock-brand', Boolean(stockLogo));
    box.classList.toggle('pod-art', Boolean(cur && cur.kind === 'podcast'));
    if (cur && cur.kind === 'podcast') {
      box.hidden = false;
      const html = podArt(cur.icon, cur.show || cur.name);
      if (box.innerHTML !== html) box.innerHTML = html;
      return;
    }
    if (!cur || (!stockLogo && cur.kind !== 'action')) { box.hidden = true; return; }
    box.hidden = false;
    const svg = ACTION_ICONS[String(cur.id).replace(/^action:/, '')];
    const html = stockLogo ? `<img src="${esc(cur.icon)}" alt="" decoding="async">`
      : svg ? `<svg class="ico" viewBox="0 0 24 24">${svg}</svg>`
      : `<span class="glyph">${esc(cur.glyph || initials(cur.name))}</span>`;
    if (box.innerHTML !== html) box.innerHTML = html;
  }

  // Card artwork: wide art fills the tile; app logos sit on a glow in the brand colour;
  // program icons are centred; anything without art shows its initials. Nothing is stretched.
  function artHtml(it, portrait = false) {
    if (it.kind === 'action') return actionArt(it);
    if (it.kind === 'podcast') return podCardArt(it);
    const steamArt = /^owned-steam:([1-9][0-9]*)$/.exec(String(it.id));
    if (steamArt) return `<div class="art" data-steam-art="${steamArt[1]}" data-initials="${esc(it.glyph || initials(it.name))}"><img class="cover" src="https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/${steamArt[1]}/library_600x900_2x.jpg" alt="" loading="lazy" decoding="async"></div>`;
    const progress = (it.favorite ? '<span class="card-favourite" aria-label="Favourite">★</span>' : '') + (it.progress > 0
      ? `<i class="progress"><b style="width:${Math.round(Math.min(1, it.progress) * 100)}%"></b></i>` : '');
    const logo = typeof it.icon === 'string' && it.icon.startsWith('stock/');
    const img = (src, cls) => `<img${cls ? ` class="${cls}"` : ''} src="${esc(src)}" alt="" loading="lazy" decoding="async">`;
    if (logo) return `<div class="art logo">${img(it.icon)}${progress}</div>`;
    if (portrait && it.icon && it.fullArt) return `<div class="art">${img(it.icon, 'cover')}${progress}</div>`;
    if (!portrait && it.wide) return `<div class="art">${img(it.wide, 'cover')}${progress}</div>`;
    if (it.icon && it.fullArt) return `<div class="art">${img(it.icon, 'cover')}${progress}</div>`;
    if (it.hero) return `<div class="art">${img(it.hero, 'cover')}${progress}</div>`;
    if (it.icon) return `<div class="art icon">${img(it.icon)}${progress}</div>`;
    return `<div class="art glyph-art"><span class="glyph">${esc(it.glyph || initials(it.name))}</span>${progress}</div>`;
  }

  function cardHtml(it, i, focus, portrait = false) {
    const cls = ['card', focus ? 'focus' : '', focus && st.moving ? 'moving' : ''].filter(Boolean).join(' ');
    const art = artHtml(it, portrait);
    return `<div class="${cls}" data-i="${i}" style="--c:${esc(it.color || '#69aeff')}">` +
      `${art}<div class="label">${esc(it.name)}</div>` +
      `<div class="sub">${esc(it.subtitle || '')}</div></div>`;
  }

  let rowItems = null, rowKey = null;

  // Each tab keeps the cards it built (#35). Leaving Games or Utilities parks the row's
  // elements here instead of throwing them away, so LB/RB back to the tab puts the same
  // elements back, with their covers already loaded, rather than building, loading and laying
  // out every card again. A parked tab is reused only while its contents key still matches;
  // otherwise it is rebuilt as before. Scroll positions come from the scroll event, because
  // reading scrollTop while the tab is changing would force an extra layout.
  const parkedRows = new Map();
  const rowScroll = { top: 0, left: 0 };
  function parkRow(row) {
    const section = row.dataset.shelf;
    if (section && rowKey && row.firstChild) {
      const nodes = document.createDocumentFragment();
      while (row.firstChild) nodes.appendChild(row.firstChild);
      parkedRows.set(section, { key: rowKey, items: rowItems, nodes, columns: row.dataset.columns || '',
        tail: row.style.getPropertyValue('--library-tail'), top: rowScroll.top, left: rowScroll.left });
    } else if (row.firstChild) {
      row.textContent = '';
    }
    row.style.removeProperty('--library-tail');
    row.dataset.shelf = '';
    rowItems = null;
    rowKey = null;
    rowScroll.top = rowScroll.left = 0;
  }
  // Puts a parked tab back into the row. True when it did.
  function unparkRow(row, section) {
    const parked = parkedRows.get(section);
    if (!parked) return false;
    parkedRows.delete(section);
    row.appendChild(parked.nodes);
    rowItems = parked.items;
    rowKey = parked.key;
    row.dataset.columns = parked.columns;
    if (parked.tail) row.style.setProperty('--library-tail', parked.tail);
    if (parked.top) row.scrollTop = parked.top;
    if (parked.left) row.scrollLeft = parked.left;
    return true;
  }

  function scrollLibraryCard(grid, card) {
    // The Games grid shows whole portrait rows at its leading edge. The
    // browser's nearest-edge scroll can leave the preceding row sliced in
    // half above the newly focused card. Keep the current view if the card
    // already fits; otherwise bring its row to the top gutter.
    const gutter = parseFloat(getComputedStyle(grid).scrollPaddingTop) || 0;
    const top = card.offsetTop;
    if (top < grid.scrollTop + gutter - 1 ||
        top + card.offsetHeight > grid.scrollTop + grid.clientHeight - gutter + 1) {
      const target = Math.max(0, top - gutter);
      const remaining = target - (grid.scrollHeight - grid.clientHeight);
      if (remaining > 1 && grid.scrollHeight > grid.clientHeight) {
        // Allow the last row to align too, without adding space to grids that
        // don't scroll. Reset this when the grid's content or viewport changes.
        const tail = parseFloat(grid.style.getPropertyValue('--library-tail')) || 0;
        grid.style.setProperty('--library-tail', `${tail + Math.ceil(remaining)}px`);
      }
      grid.scrollTop = target;
    }
  }

  function renderLibraryTools() {
    const box = $('libraryTools');
    box.hidden = st.section !== 'games';
    if (box.hidden) return;
    const labels = ['Search', `Sort: ${LIBRARY_SORTS[librarySort][1]}`, libraryOwned ? 'Owned on Steam' : libraryFavourites ? 'Favourites only' : 'All games'];
    const html = labels.map((label, i) => `<button type="button" data-tool="${i}" class="library-tool${st.zone === 'tools' && (st.toolIndex || 0) === i ? ' focus' : ''}">${esc(label)}</button>`).join('');
    if (box.innerHTML !== html) box.innerHTML = html;
  }
  function activateLibraryTool(i) {
    if (i === 0) return openSearch();
    const id = currentItems()[st.index] && currentItems()[st.index].id;
    if (i === 1) librarySort = (librarySort + 1) % LIBRARY_SORTS.length;
    else if (i === 2) {
      if (!libraryFavourites && !libraryOwned) libraryFavourites = true;
      else if (libraryFavourites) {
        libraryFavourites = false; libraryOwned = true;
        const request = ++ownedRequest;
        const refresh = data.steamCatalog?.connected && data.steamCatalog?.stale ? bridge().steam_catalog_refresh(true).catch(() => null) : Promise.resolve();
        refresh.then(() => bridge().steam_catalog_games()).then(r => {
          if (request !== ownedRequest || !libraryOwned) return;
          ownedGames = r.items || []; syncLibrary(); st.index = 0; render();
        }).catch(() => toast('Could not load the Steam catalog.'));
      } else { libraryOwned = false; ownedRequest++; }
    }
    else return;
    syncLibrary();
    const index = libraryGames.findIndex((it) => it.id === id);
    st.index = index >= 0 ? index : 0;
    st.moving = false;
    render();
  }
  function renderRow() {
    const home = NAV.isShelfSection(st.section);
    const settings = st.section === 'settings';
    const panel = document.querySelector('.row-panel');
    renderLibraryTools();
    panel.classList.toggle('home', home);
    panel.classList.toggle('settings', settings);
    $('shelves').classList.toggle('hidden', !home);
    $('settingsView').classList.toggle('hidden', !settings);
    if (home || settings) {
      // The section row is hidden here: park its cards, so no stale focused card is left behind.
      if ($('row').dataset.shelf || $('row').firstChild) parkRow($('row'));
    }
    if (home) return renderShelves();
    if (settings) return renderSettings();
    const items = currentItems();
    const row = $('row');
    const games = st.section === 'games';
    const utilities = st.section === 'utilities';
    const verticalGrid = games || utilities;
    row.classList.toggle('utility-grid', utilities);
    row.classList.toggle('library-grid', games);
    if (verticalGrid) row.style.setProperty('--columns', String(games ? gameColumns() : utilityColumns()));
    $('sectionTitle').textContent = games ? 'Games library' : sectionInfo(st.section).title;
    $('sectionCount').textContent = `${items.length} ${games ? (items.length === 1 ? 'game' : 'games') : (items.length === 1 ? 'item' : 'items')}`;
    let rebuilt = false;
    if (row.dataset.shelf !== st.section) {
      if (row.dataset.shelf || row.firstChild) parkRow(row);
      row.dataset.shelf = st.section;
      restartEntrance(row, !reducedMotion() && !verticalGrid, 'shelf-in');
      // Back on a tab built earlier: its cards are already made. Treat them as new for
      // scrolling, so the focused card is brought into view as on a rebuild.
      rebuilt = unparkRow(row, st.section);
    }
    const utilityLayout = utilities ? NAV.utilityRows(items, utilityColumns()) : null;
    const layoutKey = utilities ? utilityColumns() : 0;
    if (rowItems !== items || (utilities && row.dataset.columns !== String(layoutKey))) {
      rowItems = items;
      row.dataset.columns = String(layoutKey);
      const key = JSON.stringify([st.section, layoutKey, items.map(it => [it.group, NAV.cardKey(it)])]);
      if (key !== rowKey) {
        rowKey = key;
        const scroll = verticalGrid ? rowScroll.top : rowScroll.left;
        row.innerHTML = items.length ? (utilities ? utilityLayout.map((line, i) => {
          const heading = i === 0 || line.group !== utilityLayout[i - 1].group
            ? '<h3 class="utility-heading">' + esc(line.group) + '</h3>' : '';
          return heading + '<div class="utility-line">' + line.indices.map(index => cardHtml(items[index], index, false)).join('') + '</div>';
        }).join('') : items.map((it, i) => cardHtml(it, i, false, games)).join(''))
          : `<div class="empty">${esc(games && libraryFavourites ? 'No favourites yet. Choose All games or mark a game as a favourite in Options.' : emptySub(st.section))}</div>`;
        row.style.removeProperty('--library-tail');
        if (verticalGrid) row.scrollTop = scroll; else row.scrollLeft = scroll;
        rebuilt = true;
      }
    }
    const previous = row.querySelector('.card.focus');
    const focused = st.zone === 'row' && items.length ? (utilities ? row.querySelector('.card[data-i="' + st.index + '"]') : row.children[st.index]) : null;
    if (previous && previous !== focused) previous.classList.remove('focus', 'moving');
    if (focused) {
      focused.classList.add('focus');
      focused.classList.toggle('moving', st.moving);
      if (rebuilt || previous !== focused) {
        if (games) scrollLibraryCard(row, focused);
        else focused.scrollIntoView({ inline: utilities ? 'nearest' : 'center', block: 'nearest', behavior: utilities ? 'auto' : scrollBehavior() });
      }
    }
  }

  // Settings: rows under group headings, and the focused row explained beside them.
  function settingValue(it) {
    const onoff = typeof it.toggle === 'boolean' ? it.toggle
      : it.subtitle === 'On' ? true : it.subtitle === 'Off' ? false : null;
    if (onoff === null) return { html: `<span class="value">${esc(it.subtitle || '')}</span>`, text: it.subtitle || '' };
    return { html: `<span class="value">${onoff ? 'On' : 'Off'}</span><span class="switch${onoff ? ' on' : ''}"><i></i></span>`,
      text: onoff ? 'On' : 'Off' };
  }
  let settingsItems = null, settingsRows = [], settingsFocused = null, settingsDetailKey = null;
  function renderSettings() {
    const items = currentItems();
    const view = $('settingsView');
    const oldList = view.querySelector('.settings-list');
    if (settingsItems !== items || !oldList) {
      const scroll = oldList ? oldList.scrollTop : 0;
      let group = null;
      const rows = items.map((it, i) => {
      const head = it.group !== group ? `<div class="set-group">${esc(it.group)}</div>` : '';
      group = it.group;
      const key = String(it.id).replace(/^action:/, '');
      const svg = ACTION_ICONS[key];
      const icon = svg ? `<svg class="ico" viewBox="0 0 24 24">${svg}</svg>` : '<span class="ico"></span>';
      const badge = it.badge ? `<span class="badge">${esc(it.badge)}</span>` : '';
      return `${head}<div class="set-row${key === 'exit' ? ' danger' : ''}" data-i="${i}">` +
        `${icon}<span class="name">${esc(it.name)}</span>${badge}${settingValue(it).html}</div>`;
      }).join('');
      view.innerHTML = `<div class="settings-col"><h2 class="settings-title">Settings</h2><div class="settings-list">${rows}</div></div><aside class="set-detail" hidden></aside>`;
      view.querySelector('.settings-list').scrollTop = scroll;
      settingsRows = Array.from(view.querySelectorAll('.set-row'));
      settingsItems = items;
      settingsFocused = settingsDetailKey = null;
    }
    const cur = items[Math.min(st.index, items.length - 1)];
    const detailKey = cur ? JSON.stringify([cur.id, cur.name, settingValue(cur).text, cur.description]) : '';
    if (detailKey !== settingsDetailKey) {
      const detail = view.querySelector('.set-detail');
      detail.hidden = !cur;
      detail.innerHTML = cur ? (() => {
      const svg = ACTION_ICONS[String(cur.id).replace(/^action:/, '')];
        return `${svg ? `<svg class="ico" viewBox="0 0 24 24">${svg}</svg>` : ''}` +
          `<h3>${esc(cur.name)}</h3><div class="now">${esc(settingValue(cur).text)}</div><p>${esc(cur.description || '')}</p>`;
      })() : '';
      settingsDetailKey = detailKey;
    }
    const focused = st.zone === 'row' ? settingsRows[st.index] || null : null;
    if (focused !== settingsFocused) {
      if (settingsFocused) settingsFocused.classList.remove('focus');
      if (focused) { focused.classList.add('focus'); focused.scrollIntoView({ block: 'nearest', behavior: 'auto' }); }
      settingsFocused = focused;
    }
  }

  // Home: every shelf stacked vertically. The current shelf is scrolled to the top of the
  // viewport and the next one peeks in underneath. The DOM is rebuilt only when the shelves'
  // contents change, so each row keeps its horizontal scroll and moves animate smoothly.
  let shelvesKey = null, shelfData = null;
  // Tile size, text size and high contrast set how tall a shelf is: Home measures again when one changes.
  let frontShelfLayout = '';
  function noteShelfLayout(layout, box) {
    if (layout === frontShelfLayout) return false;
    frontShelfLayout = layout;
    box.style.removeProperty('--front-shelf-h');
    return true;
  }
  let shelfElements = [], activeShelf = null, focusedShelfCard = null;
  let shelfRail = null, shelfNodes = [], activeShelfNode = null;
  // Home and Media share this box. As with the Games row, leaving one parks its shelves and
  // returning puts them back, instead of rebuilding every shelf and reloading its covers (#35).
  const parkedShelves = new Map();
  function parkShelves(box) {
    const section = box.dataset.section;
    if (section && shelvesKey && box.firstChild) {
      const nodes = document.createDocumentFragment();
      while (box.firstChild) nodes.appendChild(box.firstChild);
      parkedShelves.set(section, { nodes, shelvesKey, shelfData, shelfElements, activeShelf, focusedShelfCard,
        shelfRail, shelfNodes, activeShelfNode });
    } else if (box.firstChild) {
      box.textContent = '';
    }
    box.classList.remove('has-rail');
    box.dataset.section = '';
    shelvesKey = shelfData = null;
    shelfElements = [];
    activeShelf = focusedShelfCard = null;
    shelfRail = activeShelfNode = null;
    shelfNodes = [];
  }
  // Puts a parked Home or Media back. True when it did.
  function unparkShelves(box, section) {
    const parked = parkedShelves.get(section);
    if (!parked) return false;
    parkedShelves.delete(section);
    box.appendChild(parked.nodes);
    ({ shelvesKey, shelfData, shelfElements, activeShelf, focusedShelfCard, shelfRail, shelfNodes, activeShelfNode } = parked);
    box.classList.toggle('has-rail', Boolean(shelfRail));
    return true;
  }
  function renderShelves() {
    const shelves = currentShelves();
    const box = $('shelves');
    // Entering Home or Media from another tab: the view jumps straight to the shelf instead
    // of sliding down from the first one.
    let entered = false;
    if (box.dataset.section !== st.section) {
      if (box.dataset.section || box.firstChild) parkShelves(box);
      box.dataset.section = st.section;
      unparkShelves(box, st.section);
      entered = true;
    }
    const cur = Math.min(st.shelf || 0, Math.max(0, shelves.length - 1));
    if (!shelves.length) {
      shelvesKey = null;
      shelfData = null;
      shelfElements = [];
      activeShelf = focusedShelfCard = null;
      shelfRail = activeShelfNode = null;
      shelfNodes = [];
      box.classList.remove('has-rail');
      box.innerHTML = '';   // the hero above already says what to do
      return;
    }
    const key = shelfData === shelves ? shelvesKey : JSON.stringify([st.section, shelves.map((sh) => [sh.id, sh.title, sh.items.map(NAV.cardKey)])]);
    shelfData = shelves;
    let fresh = false;
    if (key !== shelvesKey) {
      const scrolls = {};
      box.querySelectorAll('.shelf').forEach((el) => { scrolls[el.dataset.id] = el.querySelector('.row').scrollLeft; });
      shelvesKey = key;
      fresh = true;
      const dots = shelves.map((_, k) => `<i data-k="${k}"></i>`).join('');
      box.innerHTML = '<div class="shelf-cue up"></div><div class="shelves-view"><div class="shelf-track">' +
        shelves.map((sh, k) => `<section class="shelf" data-id="${esc(sh.id)}" data-k="${k}">` +
          `<div class="shelf-head"><h3>${esc(sh.title)}</h3>` +
          `<span class="count">${sh.items.length} item${sh.items.length === 1 ? '' : 's'}</span>` +
          '</div>' +
          `<div class="row">${sh.items.map((it, i) => cardHtml(it, i, false)).join('')}</div></section>`).join('') +
        '</div></div><div class="shelf-cue down"></div>' +
        (shelves.length > 1 ? '<div class="shelf-pos" role="group"><span class="pos-text"></span><span class="dots" aria-hidden="true">' + dots + '</span></div>' : '');
      shelfRail = box.querySelector('.shelf-pos');
      shelfNodes = shelfRail ? Array.from(shelfRail.querySelectorAll('.dots i')) : [];
      activeShelfNode = null;
      box.classList.toggle('has-rail', Boolean(shelfRail));
      shelfElements = Array.from(box.querySelectorAll('.shelf'));
      activeShelf = focusedShelfCard = null;
      shelfElements.forEach((el) => {
        if (scrolls[el.dataset.id] != null) el.querySelector('.row').scrollLeft = scrolls[el.dataset.id];
      });
    }
    // Only touch the old and new focused elements, even in very large libraries.
    const active = shelfElements[cur];
    const row = active && active.querySelector('.row');
    const focused = st.zone === 'row' && row ? row.children[st.index] || null : null;
    const changedShelf = active !== activeShelf;
    const changedFocus = focused !== focusedShelfCard;
    if (changedFocus && focusedShelfCard) focusedShelfCard.classList.remove('focus', 'moving');
    if (changedShelf) {
      if (activeShelf) activeShelf.classList.remove('active');
      if (active) {
        active.classList.add('active');
        if (shelfRail) {
          shelfRail.querySelector('.pos-text').textContent = (cur + 1) + '/' + shelves.length;
          shelfRail.setAttribute('aria-label', 'Shelf ' + (cur + 1) + ' of ' + shelves.length + ': ' + shelves[cur].title);
          if (activeShelfNode) activeShelfNode.classList.remove('on');
          activeShelfNode = shelfNodes[cur];
          if (activeShelfNode) activeShelfNode.classList.add('on');
        }
      }
      const up = box.querySelector('.shelf-cue.up');
      const down = box.querySelector('.shelf-cue.down');
      up.classList.toggle('off', cur === 0);
      up.textContent = cur > 0 ? `▲ ${shelves[cur - 1].title}` : '';
      down.classList.toggle('off', cur >= shelves.length - 1);
      down.textContent = cur < shelves.length - 1 ? `▼ Next: ${shelves[cur + 1].title}` : '';
    }
    if (focused) {
      focused.classList.add('focus');
      focused.classList.toggle('moving', st.moving);
    }
    // Home shows one shelf above the fold: its area is sized to the tallest shelf. Measured only
    // when the shelves are rebuilt or the window changed size; a tab switch that puts the parked
    // shelves back keeps the value, so it adds no layout read (#35).
    if (st.section === 'home' && (fresh || !box.style.getPropertyValue('--front-shelf-h'))) {
      const tallest = shelfElements.reduce((h, el) => Math.max(h, el.offsetHeight || 0), 0);
      const value = tallest ? tallest + 'px' : '';
      if (value && box.style.getPropertyValue('--front-shelf-h') !== value) box.style.setProperty('--front-shelf-h', value);
    }
    const track = box.querySelector('.shelf-track');
    track.classList.toggle('instant', reducedMotion() || entered || (fresh && box.dataset.shown !== '1'));
    const transform = `translateY(${-(active ? active.offsetTop : 0)}px)`;
    if (track.style.transform !== transform) track.style.transform = transform;
    box.dataset.shown = '1';
    // A row put back from the parked shelves starts scrolled to its first card again.
    if (focused && (changedFocus || changedShelf || fresh || entered)) {
      const target = focused.offsetLeft - (row.clientWidth - focused.offsetWidth) / 2;
      row.scrollTo({ left: Math.max(0, target), behavior: fresh || entered ? 'auto' : scrollBehavior() });
    }
    activeShelf = active;
    focusedShelfCard = focused;
  }

  // Controller button glyphs. One set per controller family, so PlayStation labels can be
  // shown once the back end reports which controller is in use (data.padStyle); Xbox until then.
  const GLYPHS = {
    xbox: { a: 'A', b: 'B', x: 'X', y: 'Y', lb: 'LB', rb: 'RB', lt: 'LT', rt: 'RT', menu: '\u2261', view: '\u29C9' },
    playstation: { a: '\u2715', b: '\u25CB', x: '\u25A1', y: '\u25B3', lb: 'L1', rb: 'R1', lt: 'L2', rt: 'R2', menu: '\u2261', view: '\u29C9' },
  };
  const FACE = new Set(['a', 'b', 'x', 'y', 'menu', 'view']);
  function glyph(button) {
    const set = GLYPHS[(data && data.padStyle) || 'xbox'] || GLYPHS.xbox;
    return `<span class="pad${FACE.has(button) ? ' face' : ' shoulder'}">${esc(set[button] || button)}</span>`;
  }
  // Swap A and B (accessibility): show the button that actually does it.
  function badgeKey(key) {
    if (!(data && data.swapAB)) return key;
    return key === 'a' ? 'b' : key === 'b' ? 'a' : key;
  }
  function padBadge(key) {
    const k = badgeKey(key);
    if (k === 'updown') return '<span class="pad shoulder">\u25B2\u25BC</span>';
    if (k === 'leftright') return '<span class="pad shoulder">\u25C0\u25B6</span>';
    if (k === 'lbrb') return `${glyph('lb')}${glyph('rb')}`;
    if (k === 'ltrt') return `${glyph('lt')}${glyph('rt')}`;
    return glyph(k);
  }

  // Only the actions that apply where the focus is.
  function hintParts() {
    if (st.moving) return [['leftright', 'Move'], ['a', 'Done']];
    if (st.zone === 'rail') return [['leftright', 'Sections'], ['a', 'Open'], ['menu', 'Control Centre']];
    if (st.zone === 'tools') return [['leftright', 'Choose'], ['a', 'Select'], ['y', 'Search'], ['updown', 'Tabs / games'], ['b', 'Sections'], ['menu', 'Control Centre']];
    const cur = currentItems()[st.index];
    const parts = !cur ? [] : cur.id === NAV.ALL_GAMES ? [['a', primaryLabel(cur)]] : [['a', primaryLabel(cur)], ['x', 'Options']];
    if (st.section === 'settings') {
      parts.push(['updown', 'Choose']);
      parts.push(['b', (st.stack || []).length ? 'Back' : 'Sections']);
      parts.push(['menu', 'Control Centre']);
      return parts;
    }
    parts.push(['y', 'Search']);
    if (NAV.isShelfSection(st.section)) { if (currentShelves().length > 1) parts.push(['updown', 'Shelves']); }
    else if (currentItems().length > 5) parts.push(['ltrt', 'Page']);
    if (st.section === 'games') parts.push(['updown', 'Browse']);
    parts.push(['lbrb', 'Sections']);
    if ((st.stack || []).length) parts.push(['b', 'Back']);
    parts.push(['menu', 'Control Centre']);
    return parts;
  }

  function renderHint() {
    const html = hintParts().map(([key, label]) => `<span class="h">${padBadge(key)}${esc(label)}</span>`).join('');
    if ($('hint').innerHTML !== html) $('hint').innerHTML = html;
  }


  function playTime(seconds) {
    const m = Math.floor(seconds / 60);
    if (m < 60) return `${m} min`;
    return m % 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${Math.floor(m / 60)} h`;
  }

  function initials(name) {
    // First letters of the first two words, skipping symbols ("Signal & Noise" gives "SN").
    return String(name || '').split(/\s+/).filter((w) => /^[\p{L}\p{N}]/u.test(w)).slice(0, 2)
      .map((w) => w[0]).join('').toUpperCase() || '?';
  }

  function emptyTitle(section) {
    return { home: 'Nothing here yet', recent: 'Nothing played yet', games: 'No games yet', media: 'Your entertainment starts here', apps: 'No apps yet' }[section] || sectionInfo(section).title;
  }

  function emptySub(section) {
    return {
      home: 'Import your games or add one from Utilities.',
      recent: 'Games and apps you play show up here.',
      games: 'Import your games or add one from Utilities.',
      media: 'Restore streaming apps in Settings or add an app to your library.',
      apps: 'Add a program (.exe) from Utilities.',
    }[section] || '';
  }

  // --- mouse ---------------------------------------------------------------------------

  $('rail').addEventListener('click', (ev) => {
    const btn = ev.target.closest('.tab');
    if (!btn) return;
    rememberSection();
    st = { ...st, section: btn.dataset.section, zone: 'rail', index: 0, shelf: 0, stack: [], moving: false };
    restoreSection();
    render();
  });

  $('settingsView').addEventListener('click', (ev) => {
    const row = ev.target.closest('.set-row');
    if (!row) return;
    st = { ...st, zone: 'row', index: Number(row.dataset.i), moving: false };
    handle('a');
  });

  $('row').addEventListener('scroll', () => {
    rowScroll.top = $('row').scrollTop;
    rowScroll.left = $('row').scrollLeft;
  }, { passive: true });
  $('row').addEventListener('click', (ev) => {
    const card = ev.target.closest('.card');
    if (!card) return;
    st = { ...st, zone: 'row', index: Number(card.dataset.i), moving: false };
    handle('a');
  });

  $('shelves').addEventListener('click', (ev) => {
    const card = ev.target.closest('.card');
    const shelf = ev.target.closest('.shelf');
    if (!card || !shelf || !NAV.isShelfSection(st.section)) return;
    st = { ...st, zone: 'row', shelf: Number(shelf.dataset.k), index: Number(card.dataset.i), moving: false };
    handle('a');
  });

  $('heroPlay').addEventListener('click', () => {
    st = { ...st, zone: 'row' };
    handle('a');
  });
  $('heroAlt').addEventListener('click', () => {
    if (!currentItems()[st.index]) return;
    st = { ...st, zone: 'row' };
    handle('x');
  });
  $('libraryTools').addEventListener('click', (ev) => {
    const button = ev.target.closest('[data-tool]');
    if (!button || st.section !== 'games') return;
    st = { ...st, zone: 'tools', toolIndex: Number(button.dataset.tool), moving: false };
    handle('a');
  });
  let resizePending = false;
  window.addEventListener('resize', () => {
    if (!data || resizePending) return;
    resizePending = true;
    requestAnimationFrame(() => {
      resizePending = false;
      // Parked tabs were laid out for the old size; let them rebuild when next shown.
      parkedRows.clear();
      parkedShelves.clear();
      $('shelves').style.removeProperty('--front-shelf-h');
      if (NAV.isShelfSection(st.section)) {
        if (focusedShelfCard) focusedShelfCard.classList.remove('focus', 'moving');
        focusedShelfCard = null;
      }
      if (st.section === 'games') $('row').style.removeProperty('--library-tail');
      render();
      if (st.section === 'games' || st.section === 'settings') {
        const view = $(st.section === 'games' ? 'row' : 'settingsView');
        const focused = view.querySelector('.focus');
        if (focused) {
          if (st.section === 'games') scrollLibraryCard(view, focused);
          else focused.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'auto' });
        }
      }
    });
  });

  // --- toast ---------------------------------------------------------------------------

  function toast(message) {
    const t = $('toast');
    t.textContent = message;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 3200);
  }

  // --- modals --------------------------------------------------------------------------

  function openConfirm(opts, onYes) {
    modal = { kind: 'confirm', title: opts.title, text: opts.text, yes: opts.yes || 'OK',
      no: opts.no || 'Cancel', onYes, choice: opts.choice || 0 };
    renderModal();
  }

  // An app did not start: offer to try again. Retry is selected, so A retries and B goes back.
  // launchFailed(null) closes that prompt (a Steam game that started late, issue #33).
  function launchFailed(f) {
    if (!f) {
      if (modal && (modal.launchFailed || modal.kind === 'youtubesetup')) closeModal();
      return;
    }
    splash(null);
    openConfirm({ title: f.title || `${f.name} did not start`, text: f.message, yes: 'Retry', no: 'Back', choice: 1 },
      () => runEffect({ type: 'activate', id: f.id }));
    modal.launchFailed = true;
  }

  function closeYoutubeReturn(origin) {
    closeModal();
    if (origin && data) {
      st = focusItem(origin);
      render();
    }
  }

  function openYoutubeSetup(info) {
    splash(null);
    const origin = (info && info.id) || 'stock-youtube';
    const attempt = info && info.attempt != null ? info.attempt : null;
    modal = { kind: 'youtubesetup', info: info || {}, origin, attempt, choice: 0, busy: false, seq: 0 };
    renderModal();
  }

  function renderYoutubeSetup() {
    const reason = modal.info && modal.info.reason;
    const choices = YOUTUBE.setupChoices();
    const rows = choices.map((c, i) =>
      `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}">` +
      `<span>${esc(c.label)}</span></button>`
    ).join('');
    return `<h3>${esc(YOUTUBE.failureTitle(reason))}</h3><p>${esc(YOUTUBE.failureMessage(reason))}</p>` +
      `<div class="options">${rows}</div>`;
  }

  function handleYoutubeSetup(name) {
    const choices = YOUTUBE.setupChoices();
    if (name === 'up') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'down') modal.choice = Math.min(choices.length - 1, modal.choice + 1);
    else if (name === 'b') return closeYoutubeReturn(modal.origin);
    else if (name === 'a') {
      if (modal.busy) return;
      const picked = choices[modal.choice];
      if (!picked || picked.id === 'back') return closeYoutubeReturn(modal.origin);
      const origin = modal.origin;
      if (picked.id === 'setup') {
        modal.busy = true;
        const cur = modal;
        const seq = ++modal.seq;
        return bridge().activate('action:youtubetv').then((r) => {
          if (modal !== cur || modal.seq !== seq) return;
          cur.dismissed = true;
          if (r && r.open === 'youtubeplayer') return openYoutubePlayer(r, origin);
          closeYoutubeReturn(origin);
        }).catch(() => { if (modal === cur) { modal.busy = false; renderModal(); } });
      }
      if (picked.id === 'browser') {
        modal.busy = true;
        const cur = modal;
        const seq = ++modal.seq;
        const action = cur.attempt != null ? `action:youtube-open-browser:${cur.attempt}` : 'action:youtube-open-browser';
        return bridge().activate(action).then((r) => {
          if (modal !== cur || modal.seq !== seq) return;
          cur.dismissed = true;
          closeModal();
          if (r && r.message) toast(r.message);
        }).catch(() => { if (modal === cur) { modal.busy = false; renderModal(); } });
      }
      return;
    } else return;
    renderModal();
  }

  function openYoutubePlayer(info, returnTo) {
    modal = {
      kind: 'youtubeplayer', info: info || {}, choice: 0, error: (info && info.error) || '',
      returnTo: returnTo || null, busy: false, seq: 0,
    };
    renderModal();
  }

  function renderYoutubePlayer() {
    const entries = YOUTUBE.playerEntries(modal.info);
    const rows = entries.map((en, i) =>
      `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}">` +
      `<span>${esc(en.label)}</span>${en.value ? `<em>${esc(en.value)}</em>` : ''}</button>`
    ).join('');
    const note = modal.error
      ? `<p class="combo-note">${esc(modal.error)}</p>`
      : `<p class="combo-note">${esc(YOUTUBE.playerNote(modal.info))}</p>`;
    return `<h3>YouTube player</h3><p>Choose how YouTube opens from Media &amp; Apps.</p>` +
      `<div class="options">${rows}</div>${note}`;
  }

  function handleYoutubePlayer(name) {
    const entries = YOUTUBE.playerEntries(modal.info);
    if (name === 'up') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'down') modal.choice = Math.min(entries.length - 1, modal.choice + 1);
    else if (name === 'b') {
      const backTo = modal.returnTo;
      return backTo ? closeYoutubeReturn(backTo) : closeModal();
    } else if (name === 'a') {
      if (modal.busy) return;
      const en = entries[modal.choice];
      if (!en || !en.id) {
        const backTo = modal.returnTo;
        return backTo ? closeYoutubeReturn(backTo) : closeModal();
      }
      modal.busy = true;
      const cur = modal;
      const seq = ++modal.seq;
      return bridge().activate(en.id).then((r) => {
        if (modal !== cur || modal.seq !== seq) return;
        modal.busy = false;
        if (r && r.open === 'youtubeplayer') {
          const count = YOUTUBE.playerEntries(r).length;
          modal.info = r;
          modal.choice = Math.min(modal.choice, Math.max(0, count - 1));
          modal.error = r.error || '';
          renderModal();
          if (r.message) toast(r.message);
          load();
        } else {
          const backTo = modal.returnTo;
          if (backTo) closeYoutubeReturn(backTo); else closeModal();
          if (r && r.message) toast(r.message);
          load();
        }
      }).catch(() => { if (modal === cur) { modal.busy = false; renderModal(); } });
    } else return;
    renderModal();
  }

  // Back from an app: reload, then select the tile it was started from.
  function restored(id) {
    if (typeof cursorGuard !== 'undefined' && cursorGuard) cursorGuard.onRestore();
    if (modal && modal.kind === 'youtubesetup') {
      modal = null;
      $('modal').classList.add('hidden');
    }
    return load().then(() => {
      if (!data || modal) return;
      if (typeof layoutShown !== 'undefined' && layoutShown && typeof layoutShown.restored === 'function') {
        try { layoutShown.restored(id); return; } catch (e) { /* fall back to Classic's focus */ }
      }
      st = focusItem(id);
      render();
    });
  }

  function openAdd() {
    modal = { kind: 'add', step: 'type', choice: 0, fields: { appid: '', name: '', path: '', args: '', url: '' }, programs: undefined };
    renderModal();
  }

  // X: options for the focused item. The list is rebuilt from the latest state each time, so
  // values update in place after each change.
  const CATEGORY_LABELS = { game: 'Game', video: 'Movies & TV', music: 'Music', app: 'App', system: 'System' };
  const PAD_LABELS = { off: 'Controller', mouse: 'Mouse', keys: 'Keyboard' };

  function findItem(id) {
    for (const list of Object.values((data && data.items) || {})) {
      const hit = (list || []).find((it) => it.id === id);
      if (hit) return hit;
    }
    return null;
  }

  function optionEntries() {
    const it = findItem(modal.id);
    const entries = [];
    if (it && it.kind === 'tile') {
      entries.push({ act: 'favorite', label: it.favorite ? 'Remove from favourites' : 'Add to favourites' });
      entries.push({ act: 'rename', label: 'Rename' });
      if (it.canPickArt !== false) {
        const customCount = Array.isArray(it.customArt) ? it.customArt.length : 0;
        entries.push({ act: 'artwork', label: 'Change artwork', value: customCount ? 'Custom' : 'SteamGridDB' });
      }
      entries.push({ act: 'category', label: 'Shelf', value: CATEGORY_LABELS[it.category] || 'App' });
      if (!it.padModeLocked) {
        entries.push({ act: 'padmode', label: 'Controller works as', value: PAD_LABELS[it.padMode] || 'Controller' });
      }
      if (it.category === 'game') {
        const coop = it.coopChoice === 'on' ? 'Yes' : it.coopChoice === 'off' ? 'No' : `Auto (${it.coop ? 'Yes' : 'No'})`;
        entries.push({ act: 'coop', label: 'Couch co-op', value: coop });
      }
    }
    if (modal.movable) entries.push({ act: 'move', label: 'Move' });
    if (it && it.kind === 'tile') {
      entries.push({ act: 'hide', label: 'Hide from library' });
      if (it.canRemove === true || (it.canRemove == null && modal.removable)) {
        entries.push({ act: 'remove', label: 'Remove shortcut', danger: true });
      }
    }
    entries.push({ act: 'close', label: 'Close' });
    return entries;
  }

  function openOptions(e) {
    modal = { kind: 'options', id: e.id, name: e.name, movable: e.movable, removable: e.removable, choice: 0 };
    renderModal();
  }

  function optionDetail(it) {
    if (!it || it.kind !== 'tile') return it ? it.description || '' : '';
    const plays = it.playCount ? `Played ${it.playCount} time${it.playCount === 1 ? '' : 's'} from GameNow` : 'Not played from GameNow yet';
    const time = it.playSeconds >= 60 ? playTime(it.playSeconds) + ' in total' : '';
    return [it.kicker, plays, time].filter(Boolean).join(' · ');
  }

  function activateOption() {
    const entry = optionEntries()[modal.choice];
    if (!entry || entry.act === 'close') return closeModal();
    if (entry.act === 'rename') {
      const it = findItem(modal.id);
      if (!it) return closeModal();
      modal = { kind: 'rename', id: it.id, fields: { name: it.name }, originalName: it.originalName || it.name };
      startForm('rename');
      modal.row = 0;
      return renderModal();
    }
    if (entry.act === 'artwork') {
      const it = findItem(modal.id);
      if (!it) return closeModal();
      return openArtPicker(it, st.section === 'games' ? 'grid' : 'wide');
    }
    if (entry.act === 'move') {
      closeModal();
      st = NAV.reduce(st, 'startmove', navCtx()).state;
      return render();
    }
    if (entry.act === 'hide') {
      const id = modal.id;
      const name = modal.name;
      return openConfirm({ title: 'Hide from library?', yes: 'Hide',
        text: `Hide "${name}" from GameNow? It stays installed and you can restore it from Utilities.` },
      () => bridge().item_action(id, 'hide').then(r => { if (r && r.message) toast(r.message); return load(); }));
    }
    if (entry.act === 'remove') {
      const name = modal.name;
      const id = modal.id;
      closeModal();
      return runEffect({ type: 'remove', id, name });
    }
    const id = modal.id;
    return bridge().item_action(id, entry.act).then((r) => {
      if (r && r.message) toast(r.message);
      return load().then(() => {
        if (modal && modal.kind === 'options' && modal.id === id) renderModal();
      });
    });
  }

  // Controller as mouse: rows of settings; A or right moves to the next value, left back.
  function mouseRows() {
    const card = findItem('action:mouse');
    return ((card && card.mouse) || []).concat([{ key: 'close', label: 'Close' }]);
  }

  function openMouse() {
    modal = { kind: 'mouse', choice: 0 };
    renderModal();
  }

  function handleMouse(name) {
    const rows = mouseRows();
    const row = rows[modal.choice];
    if (name === 'up') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'down') modal.choice = Math.min(rows.length - 1, modal.choice + 1);
    else if (name === 'b' || (name === 'a' && row.key === 'close')) return closeModal();
    else if ((name === 'a' || name === 'right' || name === 'left') && row.key !== 'close') {
      const id = `action:mouse-${row.key}${name === 'left' ? ':back' : ''}`;
      return bridge().activate(id).then(() => load()).then(() => { if (modal && modal.kind === 'mouse') renderModal(); });
    } else return;
    renderModal();
  }

  // Clock options (D-84): rows like Controller as mouse; A or right moves to the next value,
  // left back. The page sends only the row's key; Python checks it.
  function clockRows() {
    const card = findItem('action:clock');
    return ((card && card.clock) || []).concat([{ key: 'close', label: 'Close' }]);
  }

  function openClock() {
    modal = { kind: 'clock', choice: 0 };
    renderModal();
  }

  function handleClock(name) {
    const rows = clockRows();
    const row = rows[modal.choice];
    if (name === 'up') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'down') modal.choice = Math.min(rows.length - 1, modal.choice + 1);
    else if (name === 'b' || (name === 'a' && row.key === 'close')) return closeModal();
    else if ((name === 'a' || name === 'right' || name === 'left') && row.key !== 'close') {
      const id = `action:clock-${row.key}${name === 'left' ? ':back' : ''}`;
      return bridge().activate(id).then(() => load()).then(() => { if (modal && modal.kind === 'clock') renderModal(); });
    } else return;
    renderModal();
  }

  function paintTheme() {
    const preview = modal?.kind === 'theme' ? modal.themes[modal.choice]?.id : null;
    document.body.dataset.theme = preview || data?.theme || 'obsidian';
  }

  function paintBrand() {
    if (typeof window === 'undefined' || !window.GN_BRAND) return;
    const preview = modal?.kind === 'brand'
      ? { logo: modal.logos[modal.logoIdx]?.id, icon: modal.icons[modal.iconIdx]?.id }
      : (data && data.brand);
    window.GN_BRAND.apply(preview);
  }

  function openBrand(opts) {
    const B = typeof window !== 'undefined' ? window.GN_BRAND : null;
    const logos = (opts && Array.isArray(opts.logo) && opts.logo.length)
      ? opts.logo : (B ? B.LOGO_IDS.map((id) => ({ id, label: B.LOGO_LABELS[id] })) : []);
    const icons = (opts && Array.isArray(opts.icon) && opts.icon.length)
      ? opts.icon : (B ? B.ICON_IDS.map((id) => ({ id, label: B.ICON_LABELS[id] })) : []);
    if (!logos.length || !icons.length) return;
    const cur = (data && data.brand) || { logo: 'precision', icon: 'ring' };
    modal = {
      kind: 'brand',
      logos,
      icons,
      logoIdx: Math.max(0, logos.findIndex((x) => x.id === cur.logo)),
      iconIdx: Math.max(0, icons.findIndex((x) => x.id === cur.icon)),
      row: 0,
      choice: 1,
      saving: false,
      error: '',
    };
    renderModal();
  }

  function saveBrand() {
    const current = modal;
    if (!current || current.kind !== 'brand' || current.saving) return;
    const logo = current.logos[current.logoIdx]?.id;
    const icon = current.icons[current.iconIdx]?.id;
    if (!logo || !icon) return;
    current.saving = true;
    current.error = '';
    renderModal();
    const failed = (message) => {
      if (modal !== current) return;
      current.saving = false;
      current.error = message || 'Could not save the logo and icon choice. Your previous choice is still selected.';
      renderModal();
    };
    return bridge().activate(`action:brand-apply:${logo}:${icon}`).then((r) => {
      if (modal !== current) return;
      if (!r?.ok) return failed(r?.message);
      data.brand = { logo, icon };
      const brandCard = findItem('action:brand');
      if (brandCard) {
        brandCard.subtitle = `${current.logos[current.logoIdx].label} · ${current.icons[current.iconIdx].label}`;
      }
      current.saving = false;
      closeModal();
      return load();
    }, () => failed());
  }

  function handleBrand(name) {
    const current = modal;
    if (current.saving) return;
    if (name === 'b') return closeModal();
    if (name === 'up') { current.row = Math.max(0, current.row - 1); current.error = ''; return renderModal(); }
    if (name === 'down') { current.row = Math.min(2, current.row + 1); current.error = ''; return renderModal(); }
    if (name === 'left' || name === 'right') {
      const d = name === 'left' ? -1 : 1;
      current.error = '';
      if (current.row === 0) current.logoIdx = (current.logoIdx + d + current.logos.length) % current.logos.length;
      else if (current.row === 1) current.iconIdx = (current.iconIdx + d + current.icons.length) % current.icons.length;
      else current.choice = current.choice === 0 ? 1 : 0;
      return renderModal();
    }
    if (name === 'a') {
      if (current.row === 2 && current.choice === 0) return closeModal();
      return saveBrand();
    }
  }

  function renderBrand() {
    const B = typeof window !== 'undefined' ? window.GN_BRAND : null;
    const cur = (data && data.brand) || { logo: 'precision', icon: 'ring' };
    const selLogo = modal.logos[modal.logoIdx] || modal.logos[0];
    const selIcon = modal.icons[modal.iconIdx] || modal.icons[0];
    const logoBtns = modal.logos.map((item, i) => {
      const focused = modal.row === 0 && modal.logoIdx === i;
      const picked = modal.logoIdx === i;
      const art = B ? B.logoSvg(item.id, { className: 'ob-logo-svg' }) : '';
      return `<button type="button" class="brand-choice${picked ? ' selected' : ''}${focused ? ' focus' : ''}" data-brand-logo="${i}"${modal.saving ? ' disabled' : ''}>` +
        `<span class="brand-choice-art">${art}</span>` +
        `<span class="brand-choice-name">${esc(item.label)}</span>` +
        `<span class="brand-choice-tag">${item.id === cur.logo ? 'Current' : picked ? 'Preview' : ''}</span></button>`;
    }).join('');
    const iconBtns = modal.icons.map((item, i) => {
      const focused = modal.row === 1 && modal.iconIdx === i;
      const picked = modal.iconIdx === i;
      const art = B ? B.iconSvg(item.id, { className: 'ob-icon-svg' }) : '';
      return `<button type="button" class="brand-choice${picked ? ' selected' : ''}${focused ? ' focus' : ''}" data-brand-icon="${i}"${modal.saving ? ' disabled' : ''}>` +
        `<span class="brand-choice-art">${art}</span>` +
        `<span class="brand-choice-name">${esc(item.label)}</span>` +
        `<span class="brand-choice-tag">${item.id === cur.icon ? 'Current' : picked ? 'Preview' : ''}</span></button>`;
    }).join('');
    const savedChoice = modal.choice;
    if (modal.row !== 2) modal.choice = -1;
    const actions = `<div class="modal-actions${modal.row === 2 ? ' active' : ''}">${button('Cancel', 0)}${button('Keep', 1, true)}</div>`;
    modal.choice = savedChoice;
    return `<h3>Logo &amp; Icon</h3>` +
      `<p>Preview the Obsidian logo lockup and icon mark. Press A to keep, or B to cancel.</p>` +
      `<div class="brand-preview">` +
      `<div class="brand-preview-logo">${B ? B.logoSvg(selLogo.id, { className: 'ob-logo-svg' }) : ''}</div>` +
      `<div class="brand-preview-icon">${B ? B.iconSvg(selIcon.id, { className: 'ob-icon-svg' }) : ''}</div>` +
      `</div>` +
      `<div class="brand-section-label">Logo style</div><div class="brand-grid">${logoBtns}</div>` +
      `<div class="brand-section-label">Icon style</div><div class="brand-grid">${iconBtns}</div>` +
      (modal.saving ? '<p role="status">Saving logo and icon…</p>' : modal.error ? `<p role="alert">${esc(modal.error)}</p>` : '') +
      actions;
  }

  function openTheme(themes) {
    if (!Array.isArray(themes) || !themes.length) return;
    modal = { kind: 'theme', themes, choice: Math.max(0, themes.findIndex(t => t.id === data.theme)),
      saving: false, error: '' };
    renderModal();
  }

  function handleTheme(name) {
    const current = modal;
    if (current.saving) return;
    if (name === 'b') return closeModal();
    if (name === 'up' || name === 'down') {
      current.choice = NAV.clamp(current.choice + (name === 'up' ? -1 : 1), current.themes.length);
      current.error = '';
      return renderModal();
    }
    if (name !== 'a') return;
    const id = current.themes[current.choice].id;
    if (id === data.theme) return closeModal();
    current.saving = true;
    current.error = '';
    renderModal();
    const failed = (message) => {
      if (modal !== current) return;
      current.saving = false;
      current.error = message || 'Could not confirm the theme was saved. Please try again.';
      renderModal();
    };
    return bridge().activate('action:theme-apply:' + id).then(r => {
      if (modal !== current) return;
      if (!r?.ok) return failed(r?.message);
      data.theme = id;
      const themeCard = findItem('action:theme');
      if (themeCard) themeCard.subtitle = current.themes[current.choice].label;
      closeModal();
      return load();
    }, () => failed());
  }

  function openSteamCatalog() {
    modal = { kind: 'steamchoice', choice: 0 };
    renderModal();
  }
  function startSteamPhone() {
    const current = modal = { kind: 'steamqr', choice: 0, starting: true };
    renderModal();
    return bridge().steam_setup_start().then(r => {
      if (modal !== current) { if (r.ok) bridge().steam_setup_cancel(r.url); return; }
      current.starting = false;
      if (!r.ok) { current.error = 'Could not start LAN setup. Check your network.'; return renderModal(); }
      current.url = r.url; current.svg = r.svg;
      renderModal();
      const poll = () => bridge().steam_setup_status(current.url).then(status => {
        if (modal !== current) return;
        if (status.state === 'complete') {
          ownedGames = []; libraryOwned = false; ownedRequest++;
          closeModal(); toast('Steam Library connected.'); return load();
        }
        if (status.state === 'waiting' || status.state === 'submitting') {
          current.timer = setTimeout(poll, 1000); return;
        }
        current.error = status.state === 'expired' ? 'Setup expired. Start again.' : 'Setup ended. Start again.';
        renderModal();
      }).catch(() => { if (modal === current) { current.error = 'Could not check setup status.'; renderModal(); } });
      current.timer = setTimeout(poll, 1000);
    }).catch(() => { if (modal === current) { current.starting = false; current.error = 'Could not start LAN setup.'; renderModal(); } });
  }
  function steamCatalogError(code) {
    return ({ secure_storage_unavailable: 'Windows secure storage is unavailable; no key was saved.',
      invalid_account: 'Enter a valid SteamID64.', invalid_key: 'Enter a valid Steam Web API key.',
      unauthorized: 'Steam rejected the connection.', rate_limited: 'Steam is rate limiting requests. Try again later.',
      ambiguous_empty: 'Steam did not return a usable catalog. Check game visibility.', offline: 'Steam could not be reached.',
      not_connected: 'Connect Steam Library first.' })[code] || 'Could not update Steam Library.';
  }
  function steamCatalogAction(action) {
    return bridge()[action]().then(r => { if (r.ok) { ownedGames = []; ownedRequest++; libraryOwned = false; } toast(r.ok ? 'Steam Library updated.' : steamCatalogError(r.error)); return load(); })
      .catch(() => toast('Could not update Steam Library.'));
  }

  function openKey() {
    modal = { kind: 'key', fields: { key: '' } };
    startForm('key');
  }

  // --- Artwork picker: pick Games cover (2:3), Home card (wide), or Hero backdrop from SteamGridDB ---

  const ART_SLOTS = [
    { id: 'grid', label: 'Games cover (2:3)', cols: 5 },
    { id: 'wide', label: 'Home card (Wide)', cols: 3 },
    { id: 'hero', label: 'Hero backdrop', cols: 2 },
  ];
  let artPickerSeq = 0;

  function artSlotMeta(slot) {
    return ART_SLOTS.find((s) => s.id === slot) || ART_SLOTS[0];
  }

  function openArtPicker(it, initialSlot) {
    const slot = ART_SLOTS.some((s) => s.id === initialSlot) ? initialSlot : 'grid';
    modal = {
      kind: 'artpicker', id: it.id, name: it.name, slot,
      loading: true, saving: false, error: '', token: '', custom: false, items: [], index: 0,
    };
    renderModal();
    loadArtSlot(slot);
  }

  function loadArtSlot(slot) {
    if (!modal || modal.kind !== 'artpicker') return;
    const req = ++artPickerSeq;
    modal.slot = slot;
    modal.loading = true;
    modal.saving = false;
    modal.error = '';
    modal.token = '';
    modal.items = [];
    modal.index = 0;
    renderModal();
    bridge().item_action(modal.id, `art:list:${slot}`).then((r) => {
      if (!modal || modal.kind !== 'artpicker' || req !== artPickerSeq) return;
      modal.loading = false;
      if (r && r.open === 'sgdb') {
        toast(r.message || 'Add a SteamGridDB API key first.');
        return openKey();
      }
      if (!r || !r.ok) {
        modal.error = (r && r.message) || 'Could not load artwork from SteamGridDB.';
        return renderModal();
      }
      modal.token = r.token || '';
      modal.custom = Boolean(r.custom);
      modal.items = Array.isArray(r.items) ? r.items : [];
      modal.index = 0;
      renderModal();
    }).catch(() => {
      if (!modal || modal.kind !== 'artpicker' || req !== artPickerSeq) return;
      modal.loading = false;
      modal.error = 'Could not load artwork from SteamGridDB.';
      renderModal();
    });
  }

  function applyArtPick(item) {
    if (!modal || modal.kind !== 'artpicker' || modal.saving || !modal.token || !item) return;
    modal.saving = true;
    renderModal();
    const id = modal.id;
    const slot = modal.slot;
    bridge().item_action(id, `art:pick:${modal.token}:${item.index}`).then((r) => {
      if (modal && modal.kind === 'artpicker') modal.saving = false;
      if (r && r.message) toast(r.message);
      if (r && r.ok) {
        if (modal && modal.kind === 'artpicker' && modal.slot === slot) modal.custom = true;
        return load().then(() => { if (modal && modal.kind === 'artpicker') renderModal(); });
      }
      if (modal && modal.kind === 'artpicker') renderModal();
    }).catch(() => {
      if (modal && modal.kind === 'artpicker') { modal.saving = false; renderModal(); }
      toast('Could not save artwork.');
    });
  }

  function resetArtSlot() {
    if (!modal || modal.kind !== 'artpicker' || modal.saving) return;
    modal.saving = true;
    renderModal();
    const id = modal.id;
    const slot = modal.slot;
    bridge().item_action(id, `art:reset:${slot}`).then((r) => {
      if (modal && modal.kind === 'artpicker') modal.saving = false;
      if (r && r.message) toast(r.message);
      if (r && r.ok) {
        if (modal && modal.kind === 'artpicker' && modal.slot === slot) modal.custom = false;
        return load().then(() => { if (modal && modal.kind === 'artpicker') renderModal(); });
      }
      if (modal && modal.kind === 'artpicker') renderModal();
    }).catch(() => {
      if (modal && modal.kind === 'artpicker') { modal.saving = false; renderModal(); }
      toast('Could not reset artwork.');
    });
  }

  function renderArtPicker() {
    const meta = artSlotMeta(modal.slot);
    const tabs = ART_SLOTS.map((s) =>
      `<button type="button" class="art-slot${modal.slot === s.id ? ' on' : ''}" data-art-slot="${s.id}">${esc(s.label)}</button>`
    ).join('');
    const note = modal.saving ? 'Applying highest-resolution artwork…'
      : modal.custom ? 'Custom artwork active for this slot. Press Y to reset to automatic.'
      : 'Sorted by highest resolution and SteamGridDB score. Press LB / RB to switch artwork type.';
    let content = '';
    if (modal.loading) {
      content = '<p class="combo-note"><span class="spin"></span> Loading artwork from SteamGridDB…</p>';
    } else if (modal.error) {
      content = `<p class="picker-empty">${esc(modal.error)}</p>`;
    } else if (!modal.items.length) {
      content = '<p class="picker-empty">No matching artwork found on SteamGridDB for this slot.</p>';
    } else {
      const cells = modal.items.map((item, i) => {
        const dims = item.width && item.height ? `${item.width}×${item.height}` : '';
        const metaText = [dims, item.score > 0 ? `★ ${item.score}` : ''].filter(Boolean).join(' · ');
        return `<button type="button" class="art-choice picker-item${modal.index === i ? ' focus' : ''}" data-art-idx="${i}">` +
          `<span class="art-thumb slot-${modal.slot}"><img src="${esc(item.thumb)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"></span>` +
          `<span class="art-meta">${esc(metaText || 'SteamGridDB')}</span></button>`;
      }).join('');
      content = `<div class="art-grid slot-${modal.slot}" style="--art-cols:${meta.cols}">${cells}</div>`;
    }
    const resetBtn = modal.custom && !modal.loading
      ? '<button type="button" class="art-reset" data-art-reset="1">Reset slot</button>' : '';
    return `<div class="art-picker-head"><h3>Artwork · ${esc(modal.name)}</h3>${resetBtn}</div>` +
      `<div class="art-slots">${tabs}</div><p class="art-note">${esc(note)}</p>${content}`;
  }

  function handleArtPicker(name) {
    if (name === 'b') return closeModal();
    if (modal.saving) return;
    if (name === 'lb' || name === 'rb') {
      const cur = ART_SLOTS.findIndex((s) => s.id === modal.slot);
      const next = (cur + (name === 'rb' ? 1 : ART_SLOTS.length - 1)) % ART_SLOTS.length;
      return loadArtSlot(ART_SLOTS[next].id);
    }
    if (name === 'y' && !modal.loading) return resetArtSlot();
    if (modal.loading || !modal.items.length) return;
    const cols = artSlotMeta(modal.slot).cols;
    const n = modal.items.length;
    if (name === 'left') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'right') modal.index = Math.min(n - 1, modal.index + 1);
    else if (name === 'up' || name === 'lt') modal.index = Math.max(0, modal.index - cols);
    else if (name === 'down' || name === 'rt') modal.index = Math.min(n - 1, modal.index + cols);
    else if (name === 'a') return applyArtPick(modal.items[modal.index]);
    else return;
    renderModal();
  }

  // Recording quick menu buttons. The controller goes to Python while this is open; the
  // buttons here are for mouse and keyboard.
  function openCapture(current) {
    modal = { kind: 'capture', choice: 0, current, live: '', error: '' };
    renderModal();
  }

  function captured(r) {
    if (!modal || modal.kind !== 'capture') return;
    if (r.live) { modal.live = r.live; modal.error = ''; return renderModal(); }
    if (!r.done) { modal.live = ''; modal.error = r.message || ''; return renderModal(); }
    modal = null;
    $('modal').classList.add('hidden');
    if (r.ok) toast(`Quick menu: ${r.label}`);
    else if (r.message) toast(r.message);
    load();
  }

  function closeModal() {
    if (modal?.kind === 'theme' && modal.saving && modal.themes[modal.choice]?.id !== data?.theme) return;
    if (modal?.kind === 'brand' && modal.saving) return;
    if (modal && modal.kind === 'steamqr') { clearTimeout(modal.timer); if (modal.url) bridge().steam_setup_cancel(modal.url); }
    if (modal && modal.kind === 'capture') bridge().activate('action:menukey-cancel');
    if (modal && modal.kind === 'plexlink') bridge().activate('action:plex-cancel');
    if (modal && modal.kind === 'youtubesetup' && !modal.dismissed) {
      const dismiss = modal.attempt != null
        ? `action:youtube-recovery-dismiss:${modal.attempt}`
        : 'action:youtube-recovery-dismiss';
      bridge().activate(dismiss);
    }
    modal = null;
    $('modal').classList.add('hidden');
    render();
  }

  function button(label, index, primary) {
    return `<button type="button" data-choice="${index}" class="${primary ? 'primary ' : ''}${modal.choice === index ? 'focus' : ''}">${esc(label)}</button>`;
  }

  // --- forms: text boxes filled with the on-screen keyboard ----------------------------
  // Up/down moves between the boxes and the button row; A on a box opens the keyboard.
  const FORMS = {
    rename: {
      title: 'Rename shortcut', submit: 'Save',
      text: () => 'Change the name shown in GameNow. Original: ' + modal.originalName,
      fields: [{ id: 'name', label: 'Display name', placeholder: 'Shown on the tile' }],
    },
    localfolder: {
      title: 'Find a non-Steam game', submit: 'Scan',
      text: 'Choose a local game folder. You will review one executable before adding it.',
      fields: [{ id: 'folder', label: 'Drive or folder', placeholder: 'Press A to choose a folder', folder: true }],
    },
    nonsteam: {
      title: 'Add non-Steam game', submit: 'Add game',
      text: 'This saves the shortcut to Games and Your Games. It does not launch the game.',
      fields: [{ id: 'path', label: 'Executable path', placeholder: 'D:\\Games\\Example\\Game.exe' },
        { id: 'name', label: 'Display name', placeholder: 'Shown on the tile', capitalize: true }],
    },
    scanfolder: {
      title: 'Scan game folder', submit: 'Scan',
      text: 'Choose a local drive or folder. Only the executables you approve will be added. A Games folder is faster than an entire drive.',
      fields: [{ id: 'path', label: 'Drive or folder', placeholder: 'Press A to choose a folder', folder: true }],
    },
    web: {
      title: 'Add website', text: 'Opens full screen inside GameNow. Press Back on your controller to return.', submit: 'Add',
      fields: [{ id: 'url', label: 'Web address', placeholder: 'https://example.com', prefill: 'https://' },
        { id: 'name', label: 'Name', placeholder: 'Shown on the tile', capitalize: true }],
    },
    steam: {
      title: 'Add Steam game', text: 'Use the App ID from the store page, or paste a Steam link.', submit: 'Add',
      fields: [{ id: 'appid', label: 'Steam App ID or link', placeholder: '1245620' },
        { id: 'name', label: 'Name', placeholder: 'Shown on the tile', capitalize: true }],
    },
    steamcatalog: {
      title: 'Connect Steam Library', submit: 'Connect',
      text: 'Read your owned Steam games. Enter your SteamID64 and Steam Web API key.',
      fields: [{ id: 'account', label: 'SteamID64' }, { id: 'key', label: 'Steam Web API key', secret: true }],
    },
    key: {
      title: 'SteamGridDB', submit: 'Save',
      text: 'GameNow downloads tile and banner artwork from SteamGridDB. Get a free API key at steamgriddb.com: ' +
        'sign in, open Preferences, then API. Type or paste it here.',
      fields: [{ id: 'key', label: 'API key', placeholder: 'Your SteamGridDB API key' }],
    },
    profilename: {
      title: 'Add profile', submit: 'Add',
      text: 'A name for the new profile. It starts with the stock tiles; add games from Utilities.',
      fields: [{ id: 'name', label: 'Name', placeholder: 'Shown in Settings', capitalize: true }],
    },
    wifipass: {
      title: 'Wi-Fi password', submit: 'Connect',
      text: () => `Type the password for ${modal.net.ssid}. Windows keeps it, encrypted, for next time.`,
      fields: [{ id: 'password', label: 'Password', placeholder: '8 to 63 characters', secret: true }],
    },
    name: {
      title: 'Name this program', submit: 'Add',
      text: () => modal.fields.path + (modal.fields.args ? ' ' + modal.fields.args : ''),
      fields: [{ id: 'name', label: 'Name', placeholder: 'Shown on the tile', capitalize: true }],
    },
  };

  function form() { return modal && modal.step && FORMS[modal.step]; }

  // Open a form with the first empty box focused (or the button row when all are filled).
  function startForm(step) {
    modal.step = step;
    const fields = FORMS[step].fields;
    const empty = fields.findIndex((f) => !modal.fields[f.id]);
    modal.row = empty < 0 ? fields.length : empty;
    modal.choice = 1;
    renderModal();
  }

  function fieldValue(id) {
    if (id === 'filter') return modal.filter;
    if (id === 'search') return modal.query;
    return modal.fields[id];
  }
  function setFieldValue(id, value) {
    if (id === 'filter') { modal.filter = value; modal.index = 0; }
    else if (id === 'search') { modal.query = value; modal.index = 0; }
    else modal.fields[id] = value;
  }

  function openOsk(id, opts) {
    const o = opts || {};
    const current = fieldValue(id) || '';
    const value = current || o.prefill || '';
    modal.osk = { field: id, original: current, state: OSK.create(value, { capitalize: o.capitalize }) };
    setFieldValue(id, value);
    renderModal();
  }

  function handleOsk(name) {
    const osk = modal.osk;
    // In search, RT (or down from the bottom row) goes to the results.
    if (osk.field === 'search' && (name === 'rt'
        || (name === 'down' && osk.state.row === OSK.rows(osk.state).length - 1))) {
      modal.osk = null;
      modal.index = 0;
      return renderModal();
    }
    const r = OSK.reduce(osk.state, name);
    osk.state = r.state;
    setFieldValue(osk.field, r.state.value);
    if (r.result && osk.field === 'search') {
      // In search, B only puts the keyboard away (the results stay); with nothing typed it
      // closes search and returns to the tile.
      modal.osk = null;
      if (r.result.type === 'cancel' && !modal.query) return closeModal();
    } else if (r.result) {
      modal.osk = null;
      if (r.result.type === 'cancel') setFieldValue(osk.field, osk.original);
      else if (form()) {   // done: on to the next box, or the button row
        modal.row = Math.min(modal.row + 1, form().fields.length);
        modal.choice = 1;
      }
    }
    renderModal();
  }

  function handleForm(name) {
    const count = form().fields.length;
    if (name === 'up') modal.row = Math.max(0, modal.row - 1);
    else if (name === 'down') modal.row = Math.min(count, modal.row + 1);
    else if ((name === 'left' || name === 'right') && modal.row === count) modal.choice = name === 'left' ? 0 : 1;
    else if (name === 'b') return backFromForm();
    else if (name === 'x' && modal.row < count && form().fields[modal.row].folder) {
      return openOsk(form().fields[modal.row].id, form().fields[modal.row]);
    } else if (name === 'a') {
      const field = form().fields[modal.row];
      if (field && field.folder) return openTree(field.id);
      if (field) return openOsk(field.id, field);
      return modal.choice === 0 ? backFromForm() : submitForm();
    } else return;
    renderModal();
  }

  // --- folder tree: pick a folder with the controller instead of typing its path --------
  // Python lists and numbers the folders (services/folderpick.py); the page sends back only
  // those numbers (D-37, D-81). The tree logic is in foldertree.js.

  function treeField(id) { return form().fields.find((f) => f.id === id); }

  function openTree(field) {
    const current = modal;
    if (current.treeOpening) return;
    current.treeOpening = true;
    bridge().activate('action:folders-open').then((r) => {
      if (modal !== current || !form()) return;
      if (!r || !r.folders) { toast((r && r.error) || 'Could not list the drives.'); return; }
      current.tree = { field, st: TREE.create(r.folders), busy: false };
      renderModal();
    }).catch(() => { if (modal === current) toast('Could not list the drives.'); })
      .finally(() => { current.treeOpening = false; });
  }

  function handleTree(name) {
    const tree = modal.tree;
    const r = TREE.reduce(tree.st, name);
    tree.st = r.state;
    const e = r.effect;
    if (e && e.type === 'load') loadTreeFolder(e.id);
    else if (e && e.type === 'pick') return pickTreeFolder(e.id);
    else if (e && e.type === 'type') { modal.tree = null; return openOsk(tree.field, treeField(tree.field)); }
    else if (e && e.type === 'back') modal.tree = null;
    renderModal();
  }

  function loadTreeFolder(id) {
    const current = modal;
    const tree = modal.tree;
    bridge().activate(`action:folders-list:${tree.st.token}:${Number(id)}`).then((r) => {
      if (modal !== current || current.tree !== tree) return;
      if (r && r.folders) tree.st = TREE.loaded(tree.st, id, r.folders.nodes, r.folders.more);
      else {
        tree.st = TREE.failed(tree.st, id);
        toast((r && r.error) || "This folder can't be opened.");
      }
      renderModal();
    }).catch(() => {
      if (modal !== current || current.tree !== tree) return;
      tree.st = TREE.failed(tree.st, id);
      renderModal();
    });
  }

  function pickTreeFolder(id) {
    const current = modal;
    const tree = modal.tree;
    if (tree.busy) return;
    tree.busy = true;
    bridge().activate(`action:folders-pick:${tree.st.token}:${Number(id)}`).then((r) => {
      if (modal !== current || current.tree !== tree) return;
      if (!r || !r.path) { toast((r && r.error) || 'Could not use this folder.'); return; }
      current.fields[tree.field] = r.path;
      current.tree = null;
      current.row = form().fields.length;   // on to the Scan button
      current.choice = 1;
      renderModal();
    }).catch(() => { if (modal === current) toast('Could not use this folder.'); })
      .finally(() => { tree.busy = false; });
  }

  function renderTree() {
    const st = modal.tree.st;
    const notes = { loading: 'Opening…', empty: 'No folders inside', more: 'More folders not shown. Press Y to type the path.' };
    const list = TREE.rows(st).map((row) => {
      const indent = ` style="--depth:${row.depth}"`;
      if (row.kind !== 'folder') return `<div class="tree-note"${indent}>${esc(notes[row.kind])}</div>`;
      const twist = row.leaf ? '' : row.open ? '\u25BE' : '\u25B8';
      return `<button type="button" class="picker-item tree-row${row.id === st.focus ? ' focus' : ''}" data-node="${row.id}"${indent}>` +
        `<span class="tree-twist" aria-hidden="true">${twist}</span><span class="picker-name">${esc(row.name)}</span></button>`;
    }).join('');
    const trail = TREE.trail(st, st.focus).join(' \u203A ');
    return `<h3>Choose a folder</h3><p class="form-text tree-trail">${esc(trail)}</p>` +
      `<div class="picker-list tree">${list}</div>`;
  }

  function backFromForm() {
    if (modal.step === 'nonsteam' || modal.step === 'localfolder'
        || (modal.step === 'name' && modal.programs)) return openPrograms();
    return closeModal();
  }

  function submitForm() {
    const f = modal.fields;
    if (modal.step === 'rename') {
      const current = modal;
      if (current.saving) return;
      current.saving = true;
      return bridge().rename_item(current.id, f.name || '').then((r) => {
        if (modal !== current) return;
        if (r.message) toast(r.message);
        if (r.ok) { closeModal(); return load(); }
        if (r.refresh) return load();
      }).catch(() => { if (modal === current) toast('Could not rename the shortcut. Try again.'); })
        .finally(() => { current.saving = false; });
    }
    if (modal.step === 'localfolder') return scanOneGameFolder(f.folder || '');
    if (modal.step === 'scanfolder') return scanLocalFolder(f.path || '');
    if (modal.step === 'wifipass') return joinWifi(modal.net, f.password || '');
    if (modal.step === 'profilename') {
      return bridge().profile_add(f.name || '').then((r) => {
        toast(r.message);
        if (r.ok) { openProfiles(r.profiles); load(); }
      });
    }
    if (modal.step === 'steamcatalog') {
      const current = modal;
      if (current.saving) return;
      current.saving = true;
      return bridge().steam_catalog_connect(f.account || '', f.key || '').then(r => {
        if (modal !== current) return;
        current.fields.key = '';
        toast(r.ok ? 'Steam Library connected.' : steamCatalogError(r.error));
        if (r.ok) { ownedGames = []; libraryOwned = false; ownedRequest++; closeModal(); return load(); }
        renderModal();
      }).catch(() => { if (modal === current) { current.fields.key = ''; toast('Could not connect Steam Library.'); renderModal(); } })
        .finally(() => { current.saving = false; });
    }
    if (modal.step === 'key') {
      return bridge().set_griddb_key(f.key).then((r) => {
        toast(r.message);
        if (r.ok) { closeModal(); load(); }
      });
    }
    const current = modal;
    if (current.saving) return;
    current.saving = true;
    // A user-edited path must not carry arguments from a different shortcut.
    const submit = current.step === 'nonsteam'
      ? bridge().add_tile('nonsteam', f.path, f.name, f.path === current.pickedPath ? f.args || '' : '')
      : current.step === 'steam' ? bridge().add_tile('steam', f.appid, f.name)
      : current.step === 'web' ? bridge().add_tile('web', f.url, f.name)
        : bridge().add_tile('program', f.path, f.name, f.args || '');
    return submit.then(r => {
      if (modal !== current) return;
      toast(r.message);
      if (r.ok) { closeModal(); return load(); }
    }).catch(() => { if (modal === current) toast('Could not save this shortcut. Try again.'); })
      .finally(() => { current.saving = false; });
  }

  function renderForm() {
    const fm = form();
    const text = typeof fm.text === 'function' ? fm.text() : fm.text;
    const boxes = fm.fields.map((f, i) => {
      const editing = modal.osk && modal.osk.field === f.id;
      return `<div class="field${modal.row === i ? ' focus' : ''}${editing ? ' editing' : ''}" data-row="${i}">` +
        `<label for="f-${f.id}">${esc(f.label)}</label>` +
        `<input id="f-${f.id}" data-field="${f.id}"${f.secret ? ' type="password"' : ''} value="${esc(modal.fields[f.id] || '')}" placeholder="${esc(f.placeholder || '')}" autocomplete="off" spellcheck="false"></div>`;
    }).join('');
    const onActions = modal.row === fm.fields.length;
    const saved = modal.choice;
    if (!onActions) modal.choice = -1;   // no button looks focused while a box is
    const actions = modal.osk ? renderKeyboard()
      : `<div class="modal-actions${onActions ? ' active' : ''}">` +
        `${button('Cancel', 0)}${button(fm.submit, 1, true)}</div>`;
    modal.choice = saved;
    return `<h3>${esc(fm.title)}</h3><p class="form-text">${esc(text)}</p>${boxes}${actions}`;
  }

  function renderKeyboard() {
    const ks = modal.osk.state;
    const rows = OSK.rows(ks).map((row, r) => `<div class="osk-row">` + row.map((key, c) => {
      const on = r === ks.row && c === ks.col;
      const lit = key.k === 'shift' && ks.shift !== 'off';
      return `<button type="button" class="osk-key${on ? ' focus' : ''}${lit ? ' lit' : ''}${key.k === 'done' ? ' primary' : ''}" ` +
        `style="flex-grow:${key.w}" data-key="${r},${c}">${esc(OSK.label(ks, key))}${key.k === 'shift' && ks.shift === 'lock' ? ' ⇪' : ''}</button>`;
    }).join('') + `</div>`).join('');
    return `<div class="osk">${rows}</div>`;
  }

  // --- program picker: Start-menu shortcuts instead of a file dialog -------------------

  function openPrograms() {
    modal.step = 'programs';
    modal.index = modal.index || 0;
    modal.filter = modal.filter || '';
    if (modal.programs === undefined) {
      const current = modal;
      current.programs = null;
      bridge().programs().then(r => {
        current.programs = (r && r.programs) || [];
        if (modal === current && current.step === 'programs') renderModal();
      }).catch(() => {
        current.programs = [];
        if (modal === current && current.step === 'programs') renderModal();
      });
    }
    renderModal();
  }

  // Programs matching the search, then "Browse files" (the old file dialog) last.
  function programEntries() {
    const q = (modal.filter || '').trim().toLowerCase();
    const list = (modal.localResults || modal.programs || []).filter((p) =>
      !q || p.name.toLowerCase().includes(q) || (p.folder || '').toLowerCase().includes(q));
    const browse = { browse: true, name: 'Browse files', folder: 'Pick an .exe with the mouse' };
    if (!modal.nonsteam) return list.concat([browse]);
    return [
      { folderScan: true, name: 'Scan a folder', folder: 'Find game executables' },
      { manual: true, name: 'Enter an .exe path', folder: 'Use the on-screen keyboard' },
      ...list, browse,
    ];
  }

  const PICKER_PAGE = 6;
  function handlePrograms(name) {
    const count = programEntries().length;
    if (name === 'up') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'down') modal.index = Math.min(count - 1, modal.index + 1);
    else if (name === 'lt') modal.index = Math.max(0, modal.index - PICKER_PAGE);
    else if (name === 'rt') modal.index = Math.min(count - 1, modal.index + PICKER_PAGE);
    else if (name === 'y') return openOsk('filter', {});
    else if (name === 'b') {
      if (modal.filter) { modal.filter = ''; modal.index = 0; }
      else if (modal.localResults) {
        modal.localResults = null; modal.scanNote = ''; modal.index = 0;
      } else {
        modal.step = 'type'; modal.choice = modal.nonsteam ? 1 : 2;
      }
    } else if (name === 'a') return choosePrograms(programEntries()[modal.index]);
    else return;
    renderModal();
  }

  function scanOneGameFolder(folder) {
    const current = modal;
    if (current.scanning) return;
    current.scanning = true;
    return bridge().scan_folder(folder).then(r => {
      if (modal !== current || current.step !== 'localfolder') return;
      if (!r || !r.ok) { toast(r && r.message || 'Could not scan this folder.'); return; }
      current.localResults = (r.games || []).map(g => ({
        target: g.source, name: g.name, folder: g.source, added: g.added,
      }));
      current.scanNote = r.partial ? 'Scan reached its limit. Try a smaller folder if a game is missing.' : '';
      if (!current.localResults.length) current.scanNote += ' No game executables found.';
      current.index = current.localResults.length ? 2 : 0;
      current.filter = '';
      openPrograms();
    }).catch(() => { if (modal === current) toast('Folder scan failed.'); })
      .finally(() => { current.scanning = false; });
  }

  function choosePrograms(entry) {
    if (!entry || (modal.programs === null && !modal.nonsteam)) return;
    if (entry.folderScan) {
      if (!modal.fields.folder) modal.fields.folder = data.gameScanFolder || driveRoot();
      return startForm('localfolder');
    }
    if (entry.manual) {
      modal.pickedPath = '';
      Object.assign(modal.fields, { path: '', name: '', args: '' });
      return startForm('nonsteam');
    }
    if (entry.browse) {
      const current = modal;
      return bridge().pick_exe().then((path) => {
        if (!path || modal !== current || current.step !== 'programs') return;
        modal.pickedPath = path;
        modal.fields.path = path;
        modal.fields.args = '';
        modal.fields.name = path.split(/[\\/]/).pop().replace(/\.exe$/i, '');
        startForm(modal.nonsteam ? 'nonsteam' : 'name');
      });
    }
    modal.pickedPath = entry.target;
    modal.fields.path = entry.target;
    modal.fields.args = entry.args || '';
    modal.fields.name = entry.name;
    startForm(modal.nonsteam ? 'nonsteam' : 'name');
  }

  function renderPrograms() {
    const search = `<div class="picker-search${modal.osk ? ' editing' : ''}">` +
      `${glyph('y')}<span>${modal.filter ? esc(modal.filter) : 'Search'}</span></div>`;
    let list;
    if (modal.programs === null && !modal.nonsteam) list = `<p class="picker-empty">Reading the Start menu…</p>`;
    else {
      const entries = programEntries();
      list = `<div class="picker-list">` + entries.map((p, i) =>
        `<button type="button" class="picker-item${i === modal.index ? ' focus' : ''}${p.browse ? ' browse' : ''}" data-index="${i}">` +
        `<span class="picker-name">${esc(p.name)}</span>` +
        `<span class="picker-folder">${esc(p.added ? 'Already added' : (p.folder || ''))}</span></button>`).join('') + `</div>`;
      if (entries.length === 1) list = `<p class="picker-empty">${modal.filter ? 'No programs match.' : 'No programs found in the Start menu.'}</p>` + list;
    }
    return `<h3>${modal.nonsteam ? 'Add non-Steam game' : 'Add program'}</h3>${search}` +
      `${modal.scanNote ? '<p>' + esc(modal.scanNote) + '</p>' : ''}${list}${modal.osk ? renderKeyboard() : ''}`;
  }

  // --- What should I play? ---------------------------------------------------------------
  // A reel of covers spins and lands on the pick. A plays it, X spins again, left/right
  // changes the filter, B closes.

  const REEL = 22;          // covers in the reel; the pick lands at REEL_AT
  const REEL_AT = 17;

  function openPick() {
    const now = Date.now() / 1000;
    const filters = PICK.filters(data.items, now);
    // With two or more controllers connected, start on couch co-op games.
    const coop = manyPads ? filters.findIndex((f) => f.id === 'coop') : -1;
    modal = { kind: 'pick', filters, filter: Math.max(0, coop), chosen: null, reel: [], spin: 0 };
    spinPick();
  }

  function spinPick() {
    const now = Date.now() / 1000;
    const filter = modal.filters[modal.filter].id;
    const list = PICK.candidates(data.items, filter, now);
    const chosen = PICK.pick(list, now, Math.random, modal.chosen && modal.chosen.id);
    modal.chosen = chosen;
    modal.reel = [];
    if (chosen) {
      for (let i = 0; i < REEL; i++) modal.reel.push(i === REEL_AT ? chosen : list[Math.floor(Math.random() * list.length)]);
    }
    modal.spin += 1;
    renderModal();
    const reel = $('modalCard').querySelector('.reel-track');
    if (!reel) return;
    const spin = modal.spin;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (!modal || modal.kind !== 'pick' || modal.spin !== spin) return;
      const item = reel.children[REEL_AT];
      const view = reel.parentElement;
      const target = item.offsetLeft + item.offsetWidth / 2 - view.clientWidth / 2;
      reel.classList.add('spinning');
      reel.style.transform = `translateX(${-target}px)`;
      setTimeout(() => {
        if (modal && modal.kind === 'pick' && modal.spin === spin) {
          item.classList.add('landed');
          $('modalCard').querySelector('.pick-result').classList.add('show');
          sound('select');
        }
      }, 1700);
    }));
  }

  function handlePick(name) {
    if (name === 'b') return closeModal();
    if (name === 'x') return spinPick();
    if ((name === 'left' || name === 'right') && modal.filters.length > 1) {
      const n = modal.filters.length;
      modal.filter = (modal.filter + (name === 'left' ? n - 1 : 1)) % n;
      modal.chosen = null;
      return spinPick();
    }
    if (name === 'a' && modal.chosen) return openResult(modal.chosen);
  }

  function renderPick() {
    const f = modal.filters[modal.filter];
    const chips = `<div class="pick-filter">${modal.filters.length > 1 ? '<span>◀</span>' : ''}<b>${esc(f.label)}</b>` +
      `${modal.filters.length > 1 ? '<span>▶</span>' : ''}</div>`;
    if (!modal.chosen) {
      return `<h3>What should I play?</h3>${chips}<p class="picker-empty">No games match. Try another filter, or import some games.</p>`;
    }
    const covers = modal.reel.map((it) =>
      `<div class="reel-card" style="--c:${esc(it.color || '#1a9fff')}">` +
      (it.icon ? `<img src="${esc(it.icon)}" alt="">` : `<span>${esc(initials(it.name))}</span>`) + `</div>`).join('');
    const c = modal.chosen;
    const now = Date.now() / 1000;
    return `<h3>What should I play?</h3>${chips}<div class="reel"><div class="reel-track">${covers}</div></div>` +
      `<div class="pick-result"><b>${esc(c.name)}</b><span>${esc([c.subtitle, PICK.reason(c, now)].filter(Boolean).join(' · '))}</span></div>`;
  }

  // --- Safe mode ---------------------------------------------------------------------------

  let safeShown = false;
  function safeEntries() {
    const out = [{ act: null, label: 'Continue in safe mode' },
      { act: 'action:safe-restart', label: 'Try GameNow normally again' }];
    if (data && data.safeMode && data.safeMode.rollback) out.push({ act: 'action:safe-rollback', label: 'Go back to the previous version' });
    out.push({ act: 'action:safe-reset', label: 'Start with fresh settings (the old ones are kept)' },
      { act: 'action:safe-desktop', label: 'Open the Windows desktop' });
    return out;
  }

  function openSafe() {
    modal = { kind: 'safe', choice: 0 };
    renderModal();
  }

  function handleSafe(name) {
    const entries = safeEntries();
    if (name === 'up') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'down') modal.choice = Math.min(entries.length - 1, modal.choice + 1);
    else if (name === 'b') return closeModal();
    else if (name === 'a') {
      const entry = entries[modal.choice];
      if (!entry.act) return closeModal();
      return bridge().activate(entry.act).then((r) => { if (r && r.message) toast(r.message); });
    } else return;
    renderModal();
  }

  // --- Phone remote -----------------------------------------------------------------------

  function openRemote(info) {
    const buttons = info.on ? [['Turn off', 'action:remote-off'], ['New code', 'action:remote-newkey'], ['Close', null]]
      : [['Turn on', 'action:remote-on'], ['Close', null]];
    modal = { kind: 'remote', info, buttons, choice: info.on ? buttons.length - 1 : 0 };
    renderModal();
  }

  function renderRemote() {
    const info = modal.info;
    const note = info.message ? `<p class="remote-note">${esc(info.message)}</p>` : '';
    const body = info.on && info.qr
      ? `<div class="remote-pair"><div class="remote-qr">${info.qr}</div><div class="remote-steps">` +
        `<p>Point your phone's camera at the code and open the link. The phone needs to be on the same Wi-Fi as this PC.</p>` +
        `<p>On the phone: a D-pad and buttons, typing into any text box, your library and volume.</p>` +
        `<p class="remote-addr">${esc(info.address || '')}</p></div></div>`
      : info.on ? ''
        : `<p>Use your phone as a remote: buttons, typing into GameNow's text boxes and into apps, your library and volume.</p>` +
          `<p>Turning it on starts a small web server on this PC for phones on your home network. ` +
          `Windows may ask once whether to allow GameNow on private networks: choose Allow.</p>`;
    const row = modal.buttons.map(([label], i) => button(label, i, i === 0 && !modal.info.on)).join('');
    return `<h3>Phone remote</h3>${note}${body}<div class="modal-actions">${row}</div>`;
  }

  function handleRemote(name) {
    if (name === 'b') return closeModal();
    if (name === 'left') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'right') modal.choice = Math.min(modal.buttons.length - 1, modal.choice + 1);
    else if (name === 'a') return activateRemote();
    else return;
    renderModal();
  }

  function activateRemote() {
    const action = modal.buttons[modal.choice][1];
    if (!action) return closeModal();
    return bridge().activate(action).then((r) => { if (r && r.open === 'remote') openRemote(r); load(); });
  }

  // Text typed on the phone: into the box being edited, or a search when nothing is open.
  function remoteText(text) {
    if (!data) return;
    wake();
    if (modal && modal.osk) {
      setFieldValue(modal.osk.field, text);
      modal.osk.state = { ...modal.osk.state, value: text };
      return renderModal();
    }
    if (modal && form() && modal.row < form().fields.length) {
      modal.fields[form().fields[modal.row].id] = text;
      return renderModal();
    }
    if (!modal) {
      openSearch();
      modal.query = text;
      modal.osk = null;
      modal.index = 0;
      renderModal();
    }
  }

  // A game chosen in the phone's library: exactly like choosing its tile here.
  function remoteLaunch(id) {
    if (!data || splashName || (window.ov && window.ov.isOpen())) return;
    wake();
    const it = SEARCH.collect(libraryOwned && st.section === 'games' ? { ...data.items, games: libraryGames } : data.items).find((x) => x.id === id);
    if (!it) return;
    if (modal) closeModal();
    openResult(it);
  }

  // --- Play time ------------------------------------------------------------------------

  function openStats(stats) {
    const show = () => { modal = { kind: 'stats', data: stats || {} }; renderModal(); };
    resolveIcons([(stats && stats.top) || []]).then(show, show);
  }

  function renderStats() {
    const d = modal.data;
    const week = d.week || { seconds: 0, text: '' };
    const days = d.days || [];
    const max = Math.max(1, ...days.map((x) => x.seconds));
    const change = week.previous
      ? `${week.seconds >= week.previous ? '▲' : '▼'} vs ${esc(week.previousText)} last week`
      : 'Nothing last week';
    const tiles = [
      ['This week', week.seconds >= 60 ? week.text : '0 min', change],
      ['Sessions', String(week.sessions || 0), 'this week'],
      ['Streak', `${d.streak || 0} day${d.streak === 1 ? '' : 's'}`, 'in a row'],
    ].map(([k, v, sub]) => `<div class="stat"><span>${esc(k)}</span><b>${esc(v)}</b><em>${sub}</em></div>`).join('');
    const bars = days.map((x) =>
      `<div class="day${x.label === 'Today' ? ' today' : ''}"><em>${esc(x.text)}</em>` +
      `<i style="height:${Math.round((x.seconds / max) * 100)}%"></i><span>${esc(x.label)}</span></div>`).join('');
    const top = d.top || [];
    const topMax = Math.max(1, ...top.map((x) => x.seconds));
    const rows = top.length ? top.map((x) =>
      `<div class="top"><span class="result-art" style="--c:${esc(x.color || '#1a9fff')}">` +
      `${x.icon ? `<img src="${esc(x.icon)}" alt="">` : esc(initials(x.name))}</span>` +
      `<div class="top-main"><div class="top-name"><b>${esc(x.name)}</b><em>${esc(x.text)}</em></div>` +
      `<i><b style="width:${Math.round((x.seconds / topMax) * 100)}%"></b></i></div></div>`).join('')
      : '<p class="picker-empty">Play something from GameNow and it shows up here.</p>';
    const longest = d.longest
      ? `<p class="longest">Longest session lately: <b>${esc(d.longest.name)}</b>, ${esc(d.longest.text)} on ${esc(d.longest.date)}</p>` : '';
    return `<h3>Play time</h3><div class="stats-tiles">${tiles}</div>` +
      `<div class="stats-cols"><div><h4>Last 7 days</h4><div class="week">${bars}</div>${longest}</div>` +
      `<div><h4>Most played</h4><div class="tops">${rows}</div></div></div>`;
  }

  // --- Storage: drives, biggest games, Steam downloads ------------------------------------

  function openStorage(storage) {
    modal = { kind: 'storage', data: storage || {} };
    renderModal();
  }

  function renderStorage() {
    const d = modal.data;
    const bar = (pct, low) => `<i><b class="${low ? 'low' : ''}" style="width:${Math.max(0, Math.min(100, pct))}%"></b></i>`;
    const drives = (d.drives || []).map((x) =>
      `<div class="top"><div class="top-main"><div class="top-name"><b>${esc(x.name)}</b>` +
      `<em${x.low ? ' class="warn"' : ''}>${esc(x.text)}${x.low ? ' · low' : ''}</em></div>${bar(x.percent, x.low)}</div></div>`).join('')
      || '<p class="picker-empty">No drives found.</p>';
    const queue = (d.downloads || []).map((x) =>
      `<div class="top"><div class="top-main"><div class="top-name"><b>${esc(x.name)}</b><em>${esc(x.text)}</em></div>` +
      `${x.percent == null ? '' : bar(x.percent, false)}</div></div>`).join('');
    const games = (d.games || []).map((x) =>
      `<div class="top"><div class="top-main"><div class="top-name"><b>${esc(x.name)}</b><em>${esc(x.text)}</em></div></div></div>`).join('');
    const right = d.steam
      ? `<h4>Steam downloads</h4><div class="tops">${queue || '<p class="picker-empty">Nothing downloading.</p>'}</div>` +
        `<h4>Biggest games</h4><div class="tops">${games || '<p class="picker-empty">No Steam games installed.</p>'}</div>`
      : '<h4>Steam</h4><p class="picker-empty">Steam is not installed.</p>';
    return `<h3>Storage</h3><div class="stats-cols"><div><h4>Drives</h4><div class="tops">${drives}</div></div>` +
      `<div>${right}</div></div>`;
  }

  // --- Wi-Fi: nearby networks, join with a password typed on the on-screen keyboard -------

  function openWifi() {
    modal = { kind: 'wifi', loading: true, nets: [], index: 0, current: null };
    renderModal();
    bridge().wifi_networks().then((r) => {
      if (!modal || modal.kind !== 'wifi') return;
      modal.loading = false;
      modal.available = r.available;
      modal.nets = r.networks || [];
      modal.current = r.current;
      modal.index = Math.min(modal.index, Math.max(0, modal.nets.length - 1));
      renderModal();
    });
  }

  function renderWifi() {
    if (modal.loading) return '<h3>Wi-Fi</h3><p class="combo-note"><span class="spin"></span> Looking for networks…</p>';
    if (!modal.available) return '<h3>Wi-Fi</h3><p>This PC has no Wi-Fi, or Windows\' Wi-Fi service is off.</p>';
    const rows = modal.nets.map((n, i) => {
      const tags = [n.ssid === modal.current ? 'Connected' : n.saved ? 'Saved' : '',
        n.secure ? '\u{1F512}' : 'Open', `${n.signal}%`].filter(Boolean).join(' · ');
      return `<button type="button" data-choice="${i}" class="option${modal.index === i ? ' focus' : ''}${n.joinable ? '' : ' muted'}">` +
        `<span>${esc(n.ssid)}</span><em>${esc(tags)}</em></button>`;
    }).join('') || '<p class="picker-empty">No networks found. Press Y to look again.</p>';
    return `<h3>Wi-Fi</h3><div class="options wifi-list">${rows}</div>`;
  }

  function handleWifi(name) {
    if (name === 'b') return closeModal();
    if (modal.loading) return;
    if (name === 'y') return openWifi();
    const n = modal.nets.length;
    if (name === 'up') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'down') modal.index = Math.min(n - 1, modal.index + 1);
    else if (name === 'a' && n) return chooseWifi(modal.nets[modal.index]);
    else return;
    renderModal();
  }

  function chooseWifi(net) {
    if (net.ssid === modal.current) return toast(`Already connected to ${net.ssid}.`);
    if (!net.joinable) return toast('This network needs a sign-in GameNow cannot do. Use Windows\' Wi-Fi settings.');
    if (net.saved || !net.secure) return joinWifi(net, '');
    modal = { kind: 'wifipass', net, fields: { password: '' } };
    startForm('wifipass');
  }

  function joinWifi(net, password) {
    toast(`Connecting to ${net.ssid}…`);
    return bridge().wifi_connect(net.ssid, net.auth, password).then((r) => {
      toast(r.message);
      if (r.ok) { closeModal(); setTimeout(refreshStatus, 6000); }
    });
  }

  // --- Profiles: one GameNow per person (switching restarts GameNow) ----------------------

  function openProfiles(p) {
    modal = { kind: 'profiles', data: p || { profiles: [] }, index: 0, armed: null };
    renderModal();
  }

  function profileRows() {
    const d = modal.data;
    const rows = d.profiles.map((p) => ({ kind: 'profile', p }));
    if (d.profiles.length < (d.max || 8)) rows.push({ kind: 'add' });
    return rows;
  }

  function renderProfiles() {
    const d = modal.data;
    const rows = profileRows().map((r, i) => {
      const focus = modal.index === i ? ' focus' : '';
      if (r.kind === 'add') return `<button type="button" data-choice="${i}" class="option${focus}"><span>+ Add profile</span></button>`;
      const current = r.p.id === d.current;
      const note = modal.armed === r.p.id ? 'Press X again to remove' : current ? 'Current' : '';
      return `<button type="button" data-choice="${i}" class="option${focus}">` +
        `<span><i class="profile-dot" style="background:${esc(r.p.color)}"></i>${esc(r.p.name)}</span><em>${esc(note)}</em></button>`;
    }).join('');
    return `<h3>Profiles</h3><p>Each profile has its own games, favourites, play time and settings. ` +
      `Switching restarts GameNow.</p><div class="options">${rows}</div>`;
  }

  function handleProfiles(name) {
    const rows = profileRows();
    const row = rows[modal.index];
    if (name === 'b') return closeModal();
    if (name === 'up') { modal.index = Math.max(0, modal.index - 1); modal.armed = null; }
    else if (name === 'down') { modal.index = Math.min(rows.length - 1, modal.index + 1); modal.armed = null; }
    else if (name === 'a' && row) {
      if (row.kind === 'add') {
        modal = { kind: 'profilename', back: modal.data, fields: { name: '' } };
        return startForm('profilename');
      }
      if (row.p.id === modal.data.current) return closeModal();
      toast(`Switching to ${row.p.name}…`);
      return bridge().activate(`action:profile-switch:${row.p.id}`).then((r) => { if (r && r.message) toast(r.message); });
    } else if (name === 'x' && row && row.kind === 'profile') {
      if (modal.armed !== row.p.id) { modal.armed = row.p.id; return renderModal(); }
      return bridge().activate(`action:profile-remove:${row.p.id}`).then((r) => {
        if (r && r.message) toast(r.message);
        if (r && r.profiles) { modal.data = r.profiles; modal.index = 0; }
        modal.armed = null;
        renderModal();
      });
    } else return;
    renderModal();
  }

  // --- Captures: screenshots and Game Bar clips, opened in Windows' viewer ----------------

  function openCaptures(c) {
    modal = { kind: 'captures', items: (c && c.items) || [], index: 0 };
    renderModal();
  }

  function renderCaptures() {
    const rows = modal.items.map((x, i) =>
      `<button type="button" data-choice="${i}" class="option${modal.index === i ? ' focus' : ''}">` +
      `<span>${x.kind === 'video' ? '\u{1F3AC}' : '\u{1F5BC}'} ${esc(x.name)}</span><em>${esc(x.when)} · ${esc(x.size)}</em></button>`).join('')
      || '<p class="picker-empty">No captures yet. Use Screenshot in the quick menu, or Win+PrtScn.</p>';
    return `<h3>Captures</h3><div class="options wifi-list">${rows}</div>`;
  }

  function handleCaptures(name) {
    const n = modal.items.length;
    if (name === 'b') return closeModal();
    if (name === 'up') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'down') modal.index = Math.min(n - 1, modal.index + 1);
    else if (name === 'a' && n) {
      const number = modal.items[modal.index].n;
      closeModal();
      return bridge().activate(`action:capture-open:${number}`).then((r) => { if (r && r.message) toast(r.message); });
    } else return;
    renderModal();
  }

  // --- Bluetooth: paired devices; pairing happens in Windows' own page -------------------

  function openBluetooth(bt) {
    modal = { kind: 'bluetooth', data: bt || {}, choice: bt && bt.available ? 1 : 0 };
    renderModal();
  }

  function renderBluetooth() {
    const d = modal.data;
    if (!d.available) {
      return '<h3>Bluetooth</h3><p>This PC has no Bluetooth, or it is turned off. Turn it on in Windows\' ' +
        'Bluetooth page.</p>' + `<div class="modal-actions active">${button('Open Bluetooth settings', 0, true)}</div>`;
    }
    const rows = (d.devices || []).map((x) =>
      `<div class="bt-row"><span class="bt-icon">${esc(x.icon)}</span><b>${esc(x.name)}</b>` +
      `<em class="${x.connected ? 'on' : ''}">${x.connected ? 'Connected' : 'Not connected'}</em></div>`).join('')
      || '<p class="picker-empty">No Bluetooth devices are paired yet.</p>';
    return `<h3>Bluetooth</h3><div class="bt-list">${rows}</div>` +
      '<p class="form-text">To pair a controller or headset, put it in pairing mode, then choose Pair a new device. ' +
      'Windows\' Bluetooth page opens with the controller as a mouse; close it to come back.</p>' +
      `<div class="modal-actions active">${button('Close', 0)}${button('Pair a new device', 1, true)}</div>`;
  }

  function handleBluetooth(name) {
    const count = modal.data.available ? 2 : 1;
    if (name === 'b') return closeModal();
    if (name === 'left') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === 'right') modal.choice = Math.min(count - 1, modal.choice + 1);
    else if (name === 'a') {
      const pair = !modal.data.available || modal.choice === 1;
      if (!pair) return closeModal();
      closeModal();
      return bridge().activate('action:bt-pair').then((r) => { if (r && r.message) toast(r.message); });
    } else return;
    renderModal();
  }

  // --- Plex: link with a code entered on a phone ------------------------------------------

  function openPlexLink(code, url) {
    modal = { kind: 'plexlink', code, url, choice: 0 };
    renderModal();
  }

  function plexLinked(r) {
    if (modal && modal.kind === 'plexlink') {
      modal = null;
      $('modal').classList.add('hidden');
    }
    if (r && r.message) toast(r.message);
    load();
  }

  // --- Import games: a checklist of installed Steam, Epic and GOG games ------------------
  // Everything new starts ticked. A ticks or unticks, Y ticks all or none, down past the list
  // reaches the buttons.

  // The Game drive setting's root ("G:\\"), so a scan form isn't empty on first use.
  function driveRoot() { return data && data.gameDrive ? data.gameDrive + '\\' : ''; }

  function openFolderScan(path = data.gameScanFolder || driveRoot()) {
    modal = { kind: 'add', fields: { path } };
    startForm('scanfolder');
  }

  function scanLocalFolder(path) {
    const pending = { kind: 'import', local: true, games: null, picked: new Set(), index: 0, onButtons: false, choice: 1 };
    modal = pending;
    renderModal();
    bridge().scan_folder(path).then(r => {
      if (modal !== pending) return;
      if (!r || !r.ok) {
        toast(r && r.message || 'Could not scan this folder.');
        openFolderScan(path);
        return;
      }
      data.gameScanFolder = path;
      pending.token = r.token;
      pending.partial = r.partial;
      pending.games = (r.games || []).filter(g => !g.added).concat((r.games || []).filter(g => g.added));
      pending.onButtons = !pending.games.some(g => !g.added);
      renderModal();
    }).catch(() => { if (modal === pending) { toast('Folder scan failed.'); openFolderScan(path); } });
  }

  function openImport() {
    modal = { kind: 'import', games: null, picked: new Set(), index: 0, onButtons: false, choice: 1 };
    renderModal();
    bridge().scan_games().then((r) => {
      if (!modal || modal.kind !== 'import') return;
      // New games first, then the ones already added (shown for reference).
      const games = (r && r.games) || [];
      modal.games = games.filter((g) => !g.added).concat(games.filter((g) => g.added));
      modal.games.forEach((g) => { if (!g.added) modal.picked.add(g.key); });
      modal.onButtons = !modal.games.some((g) => !g.added);
      renderModal();
    });
  }

  function handleImport(name) {
    const games = modal.games || [];
    const fresh = games.filter((g) => !g.added);
    if (name === 'b') return closeModal();
    if (modal.games === null || modal.busy) return;
    if (modal.onButtons) {
      if (name === 'left' || name === 'right') modal.choice = name === 'left' ? 0 : 1;
      else if (name === 'up' && games.length) { modal.onButtons = false; modal.index = games.length - 1; }
      else if (name === 'a') return modal.choice === 0 || !modal.picked.size ? closeModal() : runImport();
      else if (name === 'y') return toggleAll(fresh);
      else return;
      return renderModal();
    }
    if (name === 'up') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'down') {
      if (modal.index >= games.length - 1) { modal.onButtons = true; modal.choice = 1; } else modal.index += 1;
    } else if (name === 'lt') modal.index = Math.max(0, modal.index - 6);
    else if (name === 'rt') modal.index = Math.min(games.length - 1, modal.index + 6);
    else if (name === 'y') return toggleAll(fresh);
    else if (name === 'a') {
      const g = games[modal.index];
      if (!g || g.added) return;
      if (modal.picked.has(g.key)) modal.picked.delete(g.key); else modal.picked.add(g.key);
    } else return;
    renderModal();
  }

  function toggleAll(fresh) {
    const all = fresh.every((g) => modal.picked.has(g.key));
    modal.picked = new Set(all ? [] : fresh.map((g) => g.key));
    renderModal();
  }

  function runImport() {
    const pending = modal;
    const keys = Array.from(pending.picked);
    pending.busy = true;
    renderModal();
    const result = pending.local ? bridge().import_folder_games(keys, pending.token) : bridge().import_games(keys);
    return result.then(r => {
      if (modal !== pending) return;
      if (r && r.message) toast(r.message);
      if (r && !r.retry) { closeModal(); return load(); }
      if (!r) toast('Could not add these games. Try again.');
    }).catch(() => {
      if (modal === pending) toast('Could not add these games. Try again.');
    }).finally(() => {
      if (modal !== pending) return;
      pending.busy = false;
      renderModal();
    });
  }

  function renderImport() {
    const title = modal.local ? 'Select local games' : 'Import games';
    if (modal.games === null) {
      return `<h3>${title}</h3><p class="picker-empty">${modal.local ? 'Scanning the selected folder…' : 'Looking for installed games…'}</p>`;
    }
    const games = modal.games;
    const fresh = games.filter((g) => !g.added).length;
    const text = modal.local ? (modal.partial ? 'Scan reached a limit or inaccessible folder. Try a smaller folder if a game is missing. ' : '') +
      (games.length ? 'Select the game executables to add. Nothing is selected automatically.' : 'No suitable executables were found.')
      : !games.length ? 'No games from Steam, Epic Games or GOG were found on this PC.'
      : !fresh ? 'Every game installed on this PC is already in GameNow.'
        : `Found ${fresh} new game${fresh === 1 ? '' : 's'}. Untick any you don't want, then add them.`;
    const rows = games.map((g, i) => {
      const on = modal.picked.has(g.key);
      return `<button type="button" class="picker-item check${!modal.onButtons && i === modal.index ? ' focus' : ''}${g.added ? ' added' : ''}" data-game="${i}">` +
        `<span class="tick${on ? ' on' : ''}">${on ? '✓' : ''}</span>` +
        `<span class="picker-name">${esc(g.name)}</span>` +
        `<span class="picker-folder">${esc(g.added ? `${g.source} · Already added` : g.source)}</span></button>`;
    }).join('');
    const count = modal.picked.size;
    const saved = modal.choice;
    if (!modal.onButtons) modal.choice = -1;
    const buttons = `<div class="modal-actions${modal.onButtons ? ' active' : ''}">${button(fresh ? 'Cancel' : 'Close', 0)}` +
      (fresh ? button(modal.busy ? 'Adding…' : `Add ${count} game${count === 1 ? '' : 's'}`, 1, true) : '') + `</div>`;
    modal.choice = saved;
    return `<h3>${title}</h3><p>${esc(text)}</p>` +
      (games.length ? `<div class="picker-list">${rows}</div>` : '') + buttons;
  }

  // --- universal search (Y) -------------------------------------------------------------
  // Opens with the keyboard up; results update as you type. RT (or Done) moves down to the
  // results, Y goes back to typing, A opens the result, B closes and nothing has moved.

  function openSearch() {
    if (!data) return;
    modal = { kind: 'search', query: '', index: 0 };
    openOsk('search', {});
  }

  function searchResults() {
    if (!modal.query.trim()) return SEARCH.suggestions(libraryOwned && st.section === 'games' ? { ...data.items, games: libraryGames } : data.items, 8);
    return SEARCH.search(SEARCH.collect(libraryOwned && st.section === 'games' ? { ...data.items, games: libraryGames } : data.items), modal.query, 30);
  }

  function handleSearch(name) {
    const results = searchResults();
    if (name === 'up') {
      if (modal.index === 0) return openOsk('search', {});
      modal.index -= 1;
    } else if (name === 'down') modal.index = Math.min(results.length - 1, modal.index + 1);
    else if (name === 'lt') modal.index = Math.max(0, modal.index - 5);
    else if (name === 'rt') modal.index = Math.min(results.length - 1, modal.index + 5);
    else if (name === 'y') return openOsk('search', {});
    else if (name === 'b') return closeModal();
    else if (name === 'a') return openResult(results[modal.index]);
    else return;
    renderModal();
  }

  // Focus moves to the item first, so coming back from a game lands on it.
  function openResult(it) {
    if (!it) return;
    closeModal();
    let next = focusItem(it.id);
    // Not on a Home shelf (a setting, say): go to its own section.
    if (next === st && it.section) {
      const section = it.section === 'apps' ? 'media' : it.section;
      next = NAV.focusOn({ ...st, section, stack: [] }, navCtx().items, it.id, data.shelves, data.mediaShelves);
    }
    st = next;
    render();
    sound('select');
    runEffect({ type: 'activate', id: it.id, name: it.name });
  }

  function resultArt(it) {
    if (it.kind === 'action') return `<span class="result-art" style="--c:${esc(it.color || '#1a9fff')}">${actionGlyph(it)}</span>`;
    return `<span class="result-art" style="--c:${esc(it.color || '#1a9fff')}">` +
      (it.icon ? `<img src="${esc(it.icon)}" alt="">` : esc(it.glyph || initials(it.name))) + `</span>`;
  }

  function renderSearch() {
    const results = searchResults();
    const typing = Boolean(modal.osk);
    const box = `<div class="picker-search search-box${typing ? ' editing' : ''}">` +
      `<svg viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/></svg>` +
      `<span>${modal.query ? esc(modal.query) : '<i>Games, apps, settings…</i>'}${typing ? '<b class="caret"></b>' : ''}</span></div>`;
    const heading = modal.query.trim()
      ? `${results.length || 'No'} result${results.length === 1 ? '' : 's'}`
      : (results.length ? 'Recently played and favourites' : 'Type to search');
    const list = results.map((it, i) =>
      `<button type="button" class="picker-item result${!typing && i === modal.index ? ' focus' : ''}" data-result="${i}">` +
      `${resultArt(it)}<span class="picker-name">${esc(it.name)}</span>` +
      `<span class="picker-folder">${esc([SEARCH.SECTION_LABELS[it.section], it.subtitle].filter(Boolean).join(' · '))}</span></button>`).join('');
    return `<h3>Search</h3>${box}<p class="search-count">${esc(heading)}</p>` +
      `<div class="picker-list search-list${typing ? ' short' : ''}">${list}</div>${typing ? renderKeyboard() : ''}`;
  }

  // --- hints inside the dialog ---------------------------------------------------------

  function modalHints() {
    if (modal.osk && modal.kind === 'search') return [['a', 'Type'], ['x', 'Delete'], ['y', 'Space'], ['lt', 'Shift'], ['rt', 'Results'], ['b', modal.query ? 'Hide keyboard' : 'Close']];
    if (modal.osk) return [['a', 'Type'], ['x', 'Delete'], ['y', 'Space'], ['lt', 'Shift'], ['rt', 'Done'], ['b', 'Cancel']];
    if (modal.kind === 'search') return [['updown', 'Choose'], ['a', 'Open'], ['y', 'Edit search'], ['b', 'Close']];
    if (modal.kind === 'import') {
      return modal.games && modal.games.some((g) => !g.added)
        ? [['updown', 'Choose'], ['a', modal.onButtons ? 'Select' : 'Tick'], ['y', 'All / none'], ['b', 'Cancel']]
        : [['b', 'Close']];
    }
    if (modal.step === 'programs') return [['updown', 'Choose'], ['a', 'Select'], ['y', 'Search'], ['ltrt', 'Page'], ['b', 'Back']];
    if (modal.step === 'type') return [['updown', 'Choose'], ['a', 'Select'], ['b', 'Close']];
    if (modal.tree) return [['updown', 'Choose'], ['leftright', 'Close / Open'], ['a', 'Use folder'], ['y', 'Type path'], ['b', 'Back']];
    if (form()) {
      const field = form().fields[modal.row];
      if (field && field.folder) return [['updown', 'Move'], ['a', 'Browse'], ['x', 'Type'], ['b', 'Cancel']];
      return [['updown', 'Move'], ['a', field ? 'Type' : 'Select'], ['b', 'Cancel']];
    }
    if (modal.kind === 'options') return [['updown', 'Choose'], ['a', 'Select'], ['b', 'Close']];
    if (modal.kind === 'artpicker') {
      const parts = [['lbrb', 'Type']];
      if (!modal.loading && modal.items.length) parts.push(['a', 'Apply']);
      if (!modal.loading) parts.push(['y', 'Reset']);
      parts.push(['b', 'Close']);
      return parts;
    }
    if (modal.kind === 'mouse') return [['updown', 'Choose'], ['leftright', 'Change'], ['b', 'Close']];
    if (modal.kind === 'clock') return [['updown', 'Choose'], ['leftright', 'Change'], ['b', 'Close']];
    if (modal.kind === 'steamchoice') return [['updown', 'Choose'], ['a', 'Select'], ['b', 'Cancel']];
    if (modal.kind === 'steamqr') return [['b', 'Cancel']];
    if (modal.kind === 'theme') return modal.saving ? [] : [['updown', 'Preview'], ['a', 'Keep'], ['b', 'Cancel']];
    if (modal.kind === 'brand') return modal.saving ? [] : [['updown', 'Row'], ['leftright', 'Preview'], ['a', 'Keep'], ['b', 'Cancel']];
    if (modal.kind === 'capture') return [];
    if (modal.kind === 'plexlink') return [['b', 'Cancel']];
    if (modal.kind === 'stats' || modal.kind === 'storage') return [['b', 'Close']];
    if (modal.kind === 'profiles') return [['updown', 'Choose'], ['a', 'Switch'], ['x', 'Remove'], ['b', 'Close']];
    if (modal.kind === 'captures') return modal.items.length ? [['updown', 'Choose'], ['a', 'View'], ['b', 'Close']] : [['b', 'Close']];
    if (modal.kind === 'podcasts') {
      const back = modal.view === 'episodes' && modal.shows ? 'Back' : 'Close';
      return modal.items.length ? [['updown', 'Choose'], ['a', modal.view === 'shows' ? 'Episodes' : 'Play'], ['b', back]] : [['b', back]];
    }
    if (modal.kind === 'podsetup') return [['updown', 'Choose'], ['a', 'Select'], ['b', 'Close']];
    if (modal.kind === 'bluetooth') return [['leftright', 'Choose'], ['a', 'Select'], ['b', 'Close']];
    if (modal.kind === 'wifi') return modal.loading ? [['b', 'Close']] : [['updown', 'Choose'], ['a', 'Connect'], ['y', 'Look again'], ['b', 'Close']];
    if (modal.kind === 'safe') return [['updown', 'Choose'], ['a', 'Select'], ['b', 'Continue']];
    if (modal.kind === 'youtubesetup' || modal.kind === 'youtubeplayer') return [['updown', 'Choose'], ['a', 'Select'], ['b', 'Back']];
    if (modal.kind === 'remote') return [['leftright', 'Choose'], ['a', 'Select'], ['b', 'Close']];
    if (modal.kind === 'pick') {
      const parts = modal.chosen ? [['a', 'Play'], ['x', 'Spin again']] : [];
      if (modal.filters.length > 1) parts.push(['leftright', 'Filter']);
      return parts.concat([['b', 'Close']]);
    }
    return [['leftright', 'Choose'], ['a', 'Select'], ['b', 'Cancel']];
  }

  function renderModal() {
    const card = $('modalCard');
    paintTheme();
    paintBrand();
    let body = '';
    if (modal.kind === 'steamchoice') {
      body = '<h3>Connect Steam Library</h3><p>Choose how to enter your Steam details.</p><div class="options">' +
        ['Setup via Phone QR', 'Enter on this device', 'Cancel'].map((label, i) =>
          `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}"><span>${label}</span></button>`).join('') + '</div>';
    } else if (modal.kind === 'steamqr') {
      body = '<h3>Setup via Phone QR</h3><p>Scan with a phone on the same trusted network. Credentials are sent over local HTTP without encryption. Expires after five minutes.</p>' +
        (modal.svg ? `<div style="width: min(220px, 50vw); margin: 1em auto">${modal.svg}</div><p style="overflow-wrap:anywhere">${esc(modal.url)}</p>` : '') +
        (modal.error ? `<p role="alert">${esc(modal.error)}</p>` : modal.starting ? '<p>Starting?</p>' : '<p>Waiting for phone?</p>') +
        `<div class="modal-actions">${button('Cancel', 0)}</div>`;
    } else if (modal.kind === 'options') {
      const it = findItem(modal.id);
      const rows = optionEntries().map((en, i) =>
        `<button type="button" data-choice="${i}" class="option${en.danger ? ' danger' : ''}${modal.choice === i ? ' focus' : ''}">` +
        `<span>${esc(en.label)}</span>${en.value ? `<em>${esc(en.value)}</em>` : ''}</button>`).join('');
      body = `<h3>${esc(it ? it.name : modal.name)}</h3><p>${esc(optionDetail(it))}</p>` +
        `<div class="options">${rows}</div>`;
    } else if (modal.kind === 'mouse') {
      const rows = mouseRows().map((r, i) =>
        `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}">` +
        `<span>${esc(r.label)}</span>${r.value ? `<em>◀ ${esc(r.value)} ▶</em>` : ''}</button>`).join('');
      body = `<h3>Controller as mouse</h3><p>For apps set to Mouse. One stick moves the pointer, the other ` +
        `scrolls. RT or A clicks, LT or X right-clicks, Y opens the on-screen keyboard.</p>` +
        `<div class="options">${rows}</div>`;
    } else if (modal.kind === 'theme') {
      const rows = modal.themes.map((theme, i) =>
        `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}"` +
        `${modal.saving ? ' disabled' : ''}><span class="theme-option-label">` +
        `<span class="theme-swatch" data-palette="${esc(theme.id)}" aria-hidden="true"></span>${esc(theme.label)}</span>` +
        `${theme.id === data.theme ? '<em>Current</em>' : modal.choice === i ? '<em>Preview</em>' : ''}</button>`).join('');
      body = '<h3>Theme</h3><p>Move up or down to preview. Keep the highlighted theme, or go back to cancel.</p>' +
        `<div class="options">${rows}</div>` +
        (modal.saving ? '<p role="status">Saving theme…</p>' : modal.error ? `<p role="alert">${esc(modal.error)}</p>` : '');
    } else if (modal.kind === 'brand') {
      body = renderBrand();
    } else if (modal.kind === 'clock') {
      const rows = clockRows().map((r, i) =>
        `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}">` +
        `<span>${esc(r.label)}</span>${r.value ? `<em>◀ ${esc(r.value)} ▶</em>` : ''}</button>`).join('');
      const now = window.GN_CLOCK ? window.GN_CLOCK.parts(new Date(), data && data.clock) : null;
      const sample = now ? [now.date, now.time].filter(Boolean).join(' · ') : '';
      body = `<h3>Clock</h3><p>The clock at the top of the screen, on the dim screen and on the ` +
        `screensaver.${sample ? ` Now it shows ${esc(sample)}.` : ''}</p>` +
        `<div class="options">${rows}</div>`;
    } else if (modal.kind === 'capture') {
      body = `<h3>Quick menu buttons</h3>` +
        `<p>Hold the controller buttons you want together, then let go. Pick a combination ` +
        `Steam and your games don't use, such as View + Menu or LS + RS. Press B on its own to cancel.</p>` +
        `<div class="combo${modal.live ? ' live' : ''}">${esc(modal.live || modal.current)}</div>` +
        `<p class="combo-note">${esc(modal.error || (modal.live ? 'Let go to save' : 'Now: ' + modal.current))}</p>` +
        `<div class="modal-actions">${button('Reset to View + LB + RB', 1)}${button('Cancel', 0)}</div>`;
    } else if (modal.kind === 'confirm') {
      body = `<h3>${esc(modal.title)}</h3><p>${esc(modal.text)}</p>` +
        `<div class="modal-actions">${button(modal.no, 0)}${button(modal.yes, 1, true)}</div>`;
    } else if (modal.step === 'type') {
      body = `<h3>Add game</h3><p>What do you want to add?</p>` +
        `<div class="options">${['Steam game', 'Non-Steam game', 'Program', 'Website', 'Cancel'].map((label, i) =>
          `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}"><span>${label}</span></button>`
        ).join('')}</div>`;
    } else if (modal.kind === 'search') {
      body = renderSearch();
    } else if (modal.kind === 'import') {
      body = renderImport();
    } else if (modal.kind === 'safe') {
      body = `<h3>Safe mode</h3><p>GameNow stopped working several times in a row, so it started with ` +
        `only the essentials. Choose what to do. Details are in gamenow.log.</p><div class="options">` +
        safeEntries().map((en, i) => `<button type="button" data-choice="${i}" class="option${modal.choice === i ? ' focus' : ''}">` +
          `<span>${esc(en.label)}</span></button>`).join('') + `</div>`;
    } else if (modal.kind === 'youtubesetup') {
      body = renderYoutubeSetup();
    } else if (modal.kind === 'youtubeplayer') {
      body = renderYoutubePlayer();
    } else if (modal.kind === 'stats') {
      body = renderStats();
    } else if (modal.kind === 'storage') {
      body = renderStorage();
    } else if (modal.kind === 'wifi') {
      body = renderWifi();
    } else if (modal.kind === 'bluetooth') {
      body = renderBluetooth();
    } else if (modal.kind === 'captures') {
      body = renderCaptures();
    } else if (modal.kind === 'podcasts') {
      body = renderPodList();
    } else if (modal.kind === 'podsetup') {
      body = renderPodSetup();
    } else if (modal.kind === 'profiles') {
      body = renderProfiles();
    } else if (modal.kind === 'remote') {
      body = renderRemote();
    } else if (modal.kind === 'pick') {
      body = renderPick();
    } else if (modal.kind === 'artpicker') {
      body = renderArtPicker();
    } else if (modal.kind === 'plexlink') {
      body = `<h3>Link Plex</h3><p>On your phone or computer, go to <b>${esc(modal.url)}</b>, ` +
        `sign in and enter this code:</p><div class="combo live plex-code">${esc(modal.code)}</div>` +
        `<p class="combo-note"><span class="spin"></span> Waiting for the code…</p>` +
        `<div class="modal-actions">${button('Cancel', 0)}</div>`;
    } else if (modal.tree && form()) {
      body = renderTree();
    } else if (modal.step === 'programs') {
      body = renderPrograms();
    } else if (form()) {
      body = renderForm();
    }
    const hints = modalHints();
    if (hints.length) {
      body += `<div class="hint modal-hint">` + hints.map(([key, label]) =>
        `<span class="h">${padBadge(key)}${esc(label)}</span>`).join('') + `</div>`;
    }
    card.innerHTML = body;
    card.classList.toggle('wide', Boolean(modal.osk) || Boolean(modal.tree) || modal.step === 'programs' || modal.kind === 'search' || modal.kind === 'import' || modal.kind === 'stats' || modal.kind === 'storage' || modal.kind === 'pick' || modal.kind === 'podcasts' || modal.kind === 'artpicker' || modal.kind === 'brand');
    card.classList.toggle('search', modal.kind === 'search');
    $('modal').classList.remove('hidden');
    card.querySelectorAll('button[data-art-slot]').forEach((btn) => {
      btn.addEventListener('click', () => { if (!modal.saving && btn.dataset.artSlot !== modal.slot) loadArtSlot(btn.dataset.artSlot); });
    });
    card.querySelectorAll('button[data-art-idx]').forEach((btn) => {
      btn.addEventListener('click', () => { modal.index = Number(btn.dataset.artIdx); applyArtPick(modal.items[modal.index]); });
    });
    card.querySelectorAll('button[data-art-reset]').forEach((btn) => {
      btn.addEventListener('click', () => resetArtSlot());
    });
    card.querySelectorAll('button[data-brand-logo]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (modal && modal.kind === 'brand' && !modal.saving) {
          modal.row = 0;
          modal.logoIdx = Number(btn.dataset.brandLogo);
          modal.error = '';
          renderModal();
        }
      });
    });
    card.querySelectorAll('button[data-brand-icon]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (modal && modal.kind === 'brand' && !modal.saving) {
          modal.row = 1;
          modal.iconIdx = Number(btn.dataset.brandIcon);
          modal.error = '';
          renderModal();
        }
      });
    });
    card.querySelectorAll('button[data-game]').forEach((btn) => {
      btn.addEventListener('click', () => { modal.onButtons = false; modal.index = Number(btn.dataset.game); handleImport('a'); });
    });
    card.querySelectorAll('button[data-result]').forEach((btn) => {
      btn.addEventListener('click', () => openResult(searchResults()[Number(btn.dataset.result)]));
    });
    const focused = card.querySelector('.picker-item.focus');
    if (focused) focused.scrollIntoView({ block: 'nearest' });
    // Keep typed values in state so re-rendering does not lose them.
    card.querySelectorAll('input[data-field]').forEach((input) => {
      input.addEventListener('input', () => {
        modal.fields[input.dataset.field] = input.value;
        if (modal.osk && modal.osk.field === input.dataset.field) modal.osk.state = { ...modal.osk.state, value: input.value };
      });
    });
    card.querySelectorAll('.field[data-row]').forEach((box) => {
      box.addEventListener('mousedown', () => { modal.row = Number(box.dataset.row); });
    });
    card.querySelectorAll('button[data-choice]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const next = Number(btn.dataset.choice);
        if (modal.kind === 'steamchoice' || modal.kind === 'steamqr') { modal.choice = next; return handleModal('a'); }
        if (modal.kind === 'theme' && next !== modal.choice) {
          modal.choice = next;
          modal.error = '';
          return renderModal();
        }
        modal.choice = next;
        if (form()) { modal.row = form().fields.length; return handleForm('a'); }
        if (modal.kind === 'import') { modal.onButtons = true; return handleImport('a'); }
        if (modal.kind === 'brand') { modal.row = 2; modal.choice = next; return handleBrand('a'); }
        if (modal.kind === 'remote') return activateRemote();
        if (modal.kind === 'safe') return handleSafe('a');
        if (modal.kind === 'youtubesetup') return handleYoutubeSetup('a');
        if (modal.kind === 'youtubeplayer') return handleYoutubePlayer('a');
        if (modal.kind === 'podcasts' || modal.kind === 'podsetup') {
          modal.index = modal.choice;
          return modal.kind === 'podcasts' ? handlePodList('a') : handlePodSetup('a');
        }
        activateModal();
      });
    });
    card.querySelectorAll('button[data-key]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const [row, col] = btn.dataset.key.split(',').map(Number);
        modal.osk.state = { ...modal.osk.state, row, col };
        handleOsk('a');
      });
    });
    card.querySelectorAll('button[data-node]').forEach((btn) => {
      btn.addEventListener('click', () => {
        modal.tree.st = { ...modal.tree.st, focus: Number(btn.dataset.node) };
        handleTree('a');
      });
    });
    card.querySelectorAll('button[data-index]').forEach((btn) => {
      btn.addEventListener('click', () => {
        modal.index = Number(btn.dataset.index);
        choosePrograms(programEntries()[modal.index]);
      });
    });
  }

  function handleModal(name) {
    if (modal.osk) return handleOsk(name);
    if (modal.tree) return handleTree(name);
    if (modal.kind === 'steamqr') return (name === 'a' || name === 'b') ? closeModal() : undefined;
    if (modal.kind === 'steamchoice') {
      if (name === 'b') return closeModal();
      if (name === 'up') modal.choice = Math.max(0, modal.choice - 1);
      else if (name === 'down') modal.choice = Math.min(2, modal.choice + 1);
      else if (name === 'a') {
        if (modal.choice === 0) return startSteamPhone();
        if (modal.choice === 1) { modal = {kind: 'steamcatalog', fields: {account: '', key: ''}}; return startForm('steamcatalog'); }
        return closeModal();
      } else return;
      return renderModal();
    }
    if (modal.kind === 'search') return handleSearch(name);
    if (modal.kind === 'stats' || modal.kind === 'storage') return (name === 'a' || name === 'b') ? closeModal() : undefined;
    if (modal.kind === 'safe') return handleSafe(name);
    if (modal.kind === 'youtubesetup') return handleYoutubeSetup(name);
    if (modal.kind === 'youtubeplayer') return handleYoutubePlayer(name);
    if (modal.kind === 'wifi') return handleWifi(name);
    if (modal.kind === 'bluetooth') return handleBluetooth(name);
    if (modal.kind === 'captures') return handleCaptures(name);
    if (modal.kind === 'podcasts') return handlePodList(name);
    if (modal.kind === 'podsetup') return handlePodSetup(name);
    if (modal.kind === 'profiles') return handleProfiles(name);
    if (modal.kind === 'pick') return handlePick(name);
    if (modal.kind === 'artpicker') return handleArtPicker(name);
    if (modal.kind === 'remote') return handleRemote(name);
    if (modal.kind === 'import') return handleImport(name);
    if (modal.kind === 'mouse') return handleMouse(name);
    if (modal.kind === 'clock') return handleClock(name);
    if (modal.kind === 'theme') return handleTheme(name);
    if (modal.kind === 'brand') return handleBrand(name);
    if (modal.step === 'programs') return handlePrograms(name);
    if (form()) return handleForm(name);
    const count = modalButtonCount();
    const vertical = modal.kind === 'options' || modal.step === 'type';
    if (name === (vertical ? 'up' : 'left') || name === 'lt') modal.choice = Math.max(0, modal.choice - 1);
    else if (name === (vertical ? 'down' : 'right') || name === 'rt') modal.choice = Math.min(count - 1, modal.choice + 1);
    else if (vertical && name === 'x') return closeModal();   // X again closes the options
    else if (name === 'b') return closeModal();
    else if (name === 'a') return activateModal();
    else return;
    renderModal();
  }

  function modalButtonCount() {
    if (modal.kind === 'confirm') return 2;
    if (modal.kind === 'plexlink') return 1;
    if (modal.kind === 'options') return optionEntries().length;
    if (modal.step === 'type') return 5;
    return 2;
  }

  function activateModal() {
    if (modal.kind === 'options') return activateOption();
    if (modal.kind === 'mouse') return handleMouse('a');
    if (modal.kind === 'clock') return handleClock('a');
    if (modal.kind === 'theme') return handleTheme('a');
    if (modal.kind === 'brand') return handleBrand('a');
    if (modal.kind === 'capture') {
      if (modal.choice === 1) {
        modal = null;
        $('modal').classList.add('hidden');
        return bridge().activate('action:menukey-reset').then((r) => { if (r.message) toast(r.message); load(); });
      }
      return closeModal();
    }
    if (modal.kind === 'plexlink') return closeModal();
    if (modal.kind === 'confirm') {
      const yes = modal.choice === 1 ? modal.onYes : null;
      closeModal();
      if (yes) yes();
      return;
    }
    if (modal.step === 'type') {
      if (modal.choice === 4) return closeModal();
      modal.fields = { appid: '', name: '', path: '', args: '', url: '', folder: '' };
      if (modal.choice === 0) return startForm('steam');
      if (modal.choice === 3) return startForm('web');
      modal.nonsteam = modal.choice === 1;
      modal.localResults = null;
      modal.scanNote = '';
      modal.index = 0;
      modal.filter = '';
      return openPrograms();
    }
  }

  // Every controller gone (shown until one is back; the phone remote and keyboard still work).
  // --- Podcasts: GameNow's own player ----------------------------------------------------
  // The audio plays here, in the launcher page, so it carries on while a game is in front.
  // Python decides what plays: the page names an episode card it was shown and gets back a
  // session id and a loopback address (never the podcast's own address). Every report and
  // every command carries the session id, so nothing for an older episode can act on this one.
  // The volume is the player's own; Windows' volume and media keys are never used.
  const player = new Audio();
  player.preload = 'auto';
  let pod = null;          // { session, card, title, show, art, position, duration }
  let podReportAt = 0;

  function podReport(state) {
    if (!pod || !window.pywebview || !bridge().podcast_status) return;
    podReportAt = Date.now();
    const seekable = player.seekable && player.seekable.length > 0 && Number.isFinite(player.duration);
    bridge().podcast_status({ session: pod.session, state, position: player.currentTime || 0,
      duration: Number.isFinite(player.duration) ? player.duration : (pod.duration || 0), seekable }).catch(() => {});
  }

  function podLoad(info, card) {
    pod = { ...info, card };
    player.src = info.src;
    player.volume = Math.max(0, Math.min(1, (Number(info.volume) || 0) / 100));
    const start = Number(info.position) || 0;
    player.addEventListener('loadedmetadata', () => {
      if (start > 0 && (!Number.isFinite(player.duration) || start < player.duration - 15)) {
        try { player.currentTime = start; } catch (e) { /* not seekable: start from the top */ }
      }
    }, { once: true });
    player.load();
    podStart();
    renderNowPlaying();
    render();
  }

  // play() can be refused when the web view does not count the press as a user action
  // (autoplay policy). That is reported, not worked around: the owner's playtest decides.
  function podStart() {
    const session = pod && pod.session;
    player.play().catch((err) => {
      if (!pod || pod.session !== session) return;
      if (err && err.name === 'NotAllowedError') {
        podReport('blocked');
        toast('Audio could not start from the controller. Press Enter or click to play.');
      } else podFailed();
      renderNowPlaying();
      render();
    });
  }

  function podToggle() {
    if (!pod) return;
    if (player.paused) podStart(); else player.pause();
  }

  function podFailed() {
    if (!pod) return;
    podReport('error');
    toast("That episode can't be played right now. Check the network, or try another one.");
    renderNowPlaying();
  }

  player.addEventListener('play', () => { podReport('playing'); renderNowPlaying(); render(); });
  player.addEventListener('pause', () => {
    if (!player.ended) podReport('paused');   // the end is reported once, as 'ended'
    renderNowPlaying();
    render();
  });
  player.addEventListener('ended', () => { podReport('ended'); renderNowPlaying(); render(); });
  // Whether skipping works is known once the stream has loaded: tell Python (and Prism) then.
  player.addEventListener('canplay', () => podReport(player.paused ? 'paused' : 'playing'));
  player.addEventListener('error', () => { if (pod && player.getAttribute('src')) podFailed(); });
  player.addEventListener('timeupdate', () => {
    if (!player.paused && Date.now() - podReportAt > 15000) podReport('playing');
  });

  // Commands from Python (Prism). Each names its session; anything else is ignored.
  function podCommand(cmd, arg) {
    if (!pod || !arg || arg.session !== pod.session) return false;
    if (cmd === 'toggle') podToggle();
    else if (cmd === 'seek') {
      if (!(player.seekable && player.seekable.length)) return false;
      const end = Number.isFinite(player.duration) ? player.duration : Infinity;
      player.currentTime = Math.max(0, Math.min(end, player.currentTime + (Number(arg.seconds) || 0)));
      podReport(player.paused ? 'paused' : 'playing');
    } else if (cmd === 'volume') player.volume = Math.max(0, Math.min(1, Number(arg.volume) / 100 || 0));
    else if (cmd === 'stop') {
      player.pause();
      player.removeAttribute('src');
      player.load();
      pod = null;
      renderNowPlaying();
      render();
    } else return false;
    return true;
  }

  // Podcast artwork: Python only sends pictures it downloaded and checked. Without one (or if
  // it still fails to load) the same square shows the podcast's initials, so nothing jumps.
  function podArt(src, name) {
    const letters = esc(initials(name));
    return `<span class="pod-square" data-initials="${letters}">` +
      (src ? `<img src="${esc(src)}" alt="" decoding="async">` : `<span class="glyph">${letters}</span>`) + '</span>';
  }

  function podCardArt(it) {
    const playing = pod && pod.card === it.id
      ? `<span class="np-badge">${player.paused ? 'Paused' : '<i></i><i></i><i></i> Playing'}</span>` : '';
    const bar = it.progress > 0
      ? `<i class="progress"><b style="width:${Math.round(Math.min(1, it.progress) * 100)}%"></b></i>` : '';
    const back = it.icon ? `<img class="backdrop" src="${esc(it.icon)}" alt="" decoding="async">` : '';
    return `<div class="art podart">${back}${podArt(it.icon, it.show || it.name)}${playing}${bar}</div>`;
  }

  document.addEventListener('error', (e) => {
    const img = e.target;
    if (!(img instanceof HTMLImageElement)) return;
    const steam = img.closest('.art[data-steam-art]');
    if (steam) {
      const id = steam.dataset.steamArt;
      const step = Number(steam.dataset.artStep || 0);
      steam.dataset.artStep = String(step + 1);
      if (step === 0) img.src = `https://cdn.akamai.steamstatic.com/steam/apps/${id}/library_600x900_2x.jpg`;
      else if (step === 1) img.src = `https://cdn.akamai.steamstatic.com/steam/apps/${id}/header.jpg`;
      else steam.innerHTML = `<span class="glyph">${esc(steam.dataset.initials)}</span>`;
      return;
    }
    const square = img.closest('.pod-square[data-initials]');
    if (square) {
      square.innerHTML = `<span class="glyph">${esc(square.dataset.initials)}</span>`;
      const art = square.closest('.podart');
      if (art) art.querySelectorAll('img.backdrop').forEach((b) => b.remove());
    } else if (img.closest('#hudPod') || img.classList.contains('backdrop')) img.remove();
  }, true);

  // What is playing, in the top bar.
  function renderNowPlaying() {
    const box = $('hudPod');
    if (!box) return;
    if (!pod) { box.innerHTML = ''; box.hidden = true; return; }
    box.hidden = false;
    const state = player.ended ? 'Finished' : player.paused ? 'Paused' : '';
    const html = `${pod.art ? `<img src="${esc(pod.art)}" alt="">` : ''}<span class="np-title">${esc(pod.title)}</span>` +
      (state ? `<span class="np-state">${state}</span>` : '<span class="np-eq" aria-label="Playing"><i></i><i></i><i></i></span>');
    if (box.innerHTML !== html) box.innerHTML = html;
  }

  // All podcasts, then one podcast's episodes (B goes back to the list).
  function openPodList(r) {
    const shows = modal && modal.kind === 'podcasts' && modal.view === 'shows' ? modal : null;
    modal = { kind: 'podcasts', view: r.view, title: r.title, items: r.items || [], index: 0, shows };
    renderModal();
  }

  function renderPodList() {
    const rows = modal.items.map((x, i) =>
      `<button type="button" data-choice="${i}" class="picker-item result${modal.index === i ? ' focus' : ''}">` +
      `<span class="result-art" style="--c:${esc(x.color || '#f43e37')}">${podArt(x.icon, x.show || x.name)}</span>` +
      `<span class="picker-name">${esc(x.name)}</span><span class="picker-folder">${esc(modal.view === 'shows' ? x.subtitle : String(x.subtitle || '').split(' · ').slice(1).join(' · '))}</span></button>`).join('')
      || `<p class="picker-empty">${modal.view === 'shows' ? 'No podcasts yet.' : 'No episodes yet. Try again in a moment.'}</p>`;
    return `<h3>${esc(modal.title)}</h3><div class="picker-list">${rows}</div>`;
  }

  function handlePodList(name) {
    const n = modal.items.length;
    if (name === 'b') {
      if (modal.view === 'episodes' && modal.shows) { modal = modal.shows; return renderModal(); }
      return closeModal();
    }
    if (name === 'up') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'down') modal.index = Math.min(n - 1, modal.index + 1);
    else if (name === 'a' && n) {
      const id = modal.items[modal.index].id;
      if (modal.view === 'episodes') closeModal();
      return runEffect({ type: 'activate', id });
    } else return;
    renderModal();
  }

  // Importing a podcast list (OPML), checking for episodes, removing the list.
  function openPodSetup(r) {
    modal = { kind: 'podsetup', files: r.files || [], feeds: r.feeds || 0, index: 0 };
    renderModal();
  }

  function podSetupEntries() {
    const entries = modal.files.map((f) => ({ id: `action:podcasts-import:${f.n}`, label: f.name, value: [f.folder, f.when].filter(Boolean).join(' · ') }));
    if (modal.feeds) {
      entries.push({ id: 'action:podcasts-refresh', label: 'Check for new episodes' });
      entries.push({ id: 'action:podcasts-clear', label: 'Remove podcast list', danger: true });
    }
    entries.push({ id: '', label: 'Close' });
    return entries;
  }

  function renderPodSetup() {
    const rows = podSetupEntries().map((en, i) =>
      `<button type="button" data-choice="${i}" class="option${en.danger ? ' danger' : ''}${modal.index === i ? ' focus' : ''}">` +
      `<span>${esc(en.label)}</span>${en.value ? `<em>${esc(en.value)}</em>` : ''}</button>`).join('');
    const intro = modal.files.length
      ? 'Choose the podcast list (OPML) to import. Your podcasts are added to this profile; nothing is signed in.'
      : 'No podcast list found. In Pocket Casts, export your podcasts (OPML) and save the file to Downloads, Documents or Desktop on this PC, then open this again.';
    const count = modal.feeds ? ` You follow ${modal.feeds} podcast${modal.feeds === 1 ? '' : 's'}.` : '';
    return `<h3>Podcast list</h3><p>${esc(intro + count)}</p><div class="options">${rows}</div>`;
  }

  function handlePodSetup(name) {
    const entries = podSetupEntries();
    if (name === 'b') return closeModal();
    if (name === 'up') modal.index = Math.max(0, modal.index - 1);
    else if (name === 'down') modal.index = Math.min(entries.length - 1, modal.index + 1);
    else if (name === 'a') {
      const en = entries[modal.index];
      closeModal();
      if (en && en.id) runEffect({ type: 'activate', id: en.id });
      return;
    } else return;
    renderModal();
  }

  function padPresence(lost) {
    $('padLost').classList.toggle('hidden', !lost);
    if (!lost) toast('Controller connected');
  }

  // --- startup -------------------------------------------------------------------------

  window.gn = {
    onInput,
    refresh: () => load(),
    toast: (message) => toast(message),
    splash,
    covered,
    isCovered: () => Boolean(coveredName),
    captured,
    launchFailed,
    youtubeSetup: openYoutubeSetup,
    restored,
    stick: layoutStick,
    plexLinked,
    remoteText,
    remoteLaunch,
    padPresence,
    podcast: (cmd, arg) => podCommand(cmd, arg),
    menuActivity: () => { wake(); if (typeof cursorGuard !== 'undefined' && cursorGuard) cursorGuard.onControllerInput(); },
    // The quick menu's Wi-Fi and Bluetooth shortcuts open those screens here.
    openScreen: (name) => {
      if (!['wifi','bluetooth','captures'].includes(name)) return;
      if (modal) closeModal();
      runEffect({ type: 'activate', id: `action:${name}` });
    },
  };

  // If the library never arrives, say so on screen instead of leaving a blank splash.
  const waitTimer = setTimeout(() => {
    if (!data) {
      $('heroSub').textContent = window.pywebview
        ? 'Still starting. The launcher has not answered yet; see gamenow.log if this stays.'
        : 'Still starting. The launcher bridge is not connected yet; see gamenow.log if this stays.';
    }
  }, 15000);
  const start = () => { clearTimeout(waitTimer); load(); };
  if (window.pywebview && window.pywebview.api) start();
  else window.addEventListener('pywebviewready', start);
})();
