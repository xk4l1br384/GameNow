// Browser-only stand-in for the Python bridge, so the layout can be previewed outside GameNow.
// It does nothing when running inside pywebview, where window.pywebview already exists.
(function () {
  if (window.pywebview) return;

  const MOUSE = {
    stick: { left: 'Left stick', right: 'Right stick' },
    speed: { slow: 'Slow', normal: 'Normal', fast: 'Fast' },
    deadzone: { small: 'Small', normal: 'Normal', large: 'Large' },
    curve: { linear: 'Linear', balanced: 'Balanced', precise: 'Precise' },
  };
  const MOUSE_LABELS = { stick: 'Cursor stick', speed: 'Cursor speed', deadzone: 'Dead zone', curve: 'Response' };
  const mouse = { stick: 'left', speed: 'normal', deadzone: 'normal', curve: 'balanced' };
  const tiles = [
    { id: 'bigpicture', kind: 'bigpicture', name: 'Steam Big Picture', target: '' },
    { id: 't2', kind: 'steam', name: 'Neon Drift', target: '1001' },
    { id: 't3', kind: 'steam', name: 'Iron Hollow', target: '1002' },
    { id: 't4', kind: 'program', name: 'Plex', target: 'C:\\Plex\\Plex.exe' },
    { id: 't5', kind: 'steam', name: 'Sky Harbor', target: '1003' },
    { id: 't6', kind: 'steam', name: 'Pixel Quest', target: '1004' },
    { id: 't7', kind: 'program', name: 'Night Radio', target: 'C:\\Radio\\radio.exe', category: 'music' },
    { id: 't8', kind: 'program', name: 'Cinema Box', target: 'C:\\Cinema\\cinema.exe' },
  ];
  // Last played (Unix seconds) per tile, for Home's ordering.
  const played = { t3: 900, t2: 800, t4: 700, t7: 300 };
  const colors = ['#1a9fff', '#2de2a6', '#ff7a3d', '#e5a50a', '#c77dff', '#ff4d6d'];
  const sectionOf = (t) => (t.kind === 'program' && !/^(gog|epic)-/.test(t.id) ? 'apps' : 'games');

  function item(t, i) {
    const game = t.kind !== 'program';
    return {
      id: t.id, kind: 'tile', name: t.name,
      subtitle: t.kind === 'bigpicture' ? 'Steam Big Picture' : game ? 'Steam game' : 'Program',
      description: game ? (t.kind === 'bigpicture' ? 'Open Steam Big Picture mode.' : 'Steam App ID ' + t.target) : t.target,
      kicker: game ? 'Steam' : 'Program',
      icon: null, color: colors[i % colors.length], glyph: null,
      // Registry fields (gamenow/items.py), as the Python side sends them.
      category: t.category || (game ? 'game' : 'video'), provider: game ? 'steam' : 'custom',
      launchMethod: t.kind === 'program' ? 'exe' : 'uri', controllerSupport: 'native',
      favorite: t.favorite === undefined ? t.id === 't2' : t.favorite, playCount: [0, 4, 2, 7, 0, 1][i % 6],
      padMode: t.padMode || 'off',
      // Play history: days ago -> Unix seconds; average session in seconds.
      lastPlayed: [0, 1, 3, 40, 0, 9][i % 6] ? Math.floor(Date.now() / 1000) - [0, 1, 3, 40, 0, 9][i % 6] * 86400 : 0,
      playSeconds: [0, 151200, 99000, 46800, 0, 12600][i % 6], avgSession: [0, 5400, 1500, 3600, 0, 1200][i % 6],
      coop: t.coopChoice ? t.coopChoice === 'on' : ['t3', 't5'].includes(t.id), coopChoice: t.coopChoice || '',
    };
  }

  // Same rules as sections.home_shelves in Python.
  // Continue Watching once Plex is "linked" (Settings > Plex links after a few seconds here).
  let plexLinked = true;
  const WATCHING = [
    { id: 'plex:101', kind: 'plex', name: 'Harbor Lights', subtitle: 'S2 E5 · 31 min left', progress: 0.42, kicker: 'Continue Watching', description: 'The Long Tide', color: '#e5a00d', category: 'video', provider: 'plex' },
    { id: 'plex:102', kind: 'plex', name: 'The Glass Orchard', subtitle: '2021 · 1 h 12 min left', progress: 0.18, kicker: 'Continue Watching', color: '#e5a00d', category: 'video', provider: 'plex' },
    { id: 'plex:103', kind: 'plex', name: 'Northbound', subtitle: 'S1 E2 · Crossing', progress: 0, kicker: 'Continue Watching', color: '#e5a00d', category: 'video', provider: 'plex' },
  ];
  function shelves(items) {
    const titles = { jump: 'Jump Back In', favorites: 'Favorites', game: 'Your Games', video: 'Movies & TV', music: 'Music', app: 'Apps' };
    const cards = tiles.map((t, i) => [item(t, i), played[t.id] || 0]);
    const fixed = (list) => list.map((c) => ({ ...c, fixed: true }));
    const ranked = (entries) => fixed(entries.map((e, i) => [e, i]).sort((a, b) => b[0][1] - a[0][1] || a[1] - b[1]).map((e) => e[0][0]));
    const out = [];
    // Two controllers are connected in the preview, so the Couch Co-op shelf shows.
    const coop = cards.filter((c) => c[0].coop);
    if (coop.length) out.push({ id: 'coop', title: 'Couch Co-op', items: ranked(coop) });
    if (items.recent.length) out.push({ id: 'jump', title: titles.jump, items: fixed(items.recent) });
    if (plexLinked) out.push({ id: 'plex', title: 'Continue Watching', items: fixed(WATCHING) });
    const favs = cards.filter((c) => c[0].favorite);
    if (favs.length) out.push({ id: 'favorites', title: titles.favorites, items: ranked(favs) });
    const cats = ['game', 'video', 'music', 'app'].map((cat, rank) => {
      const entries = cards.filter((c) => c[0].category === cat);
      return { cat, rank, entries, latest: Math.max(0, ...entries.map((e) => e[1])) };
    }).filter((c) => c.entries.length).sort((a, b) => b.latest - a.latest || a.rank - b.rank);
    cats.forEach((c) => out.push({ id: c.cat, title: titles[c.cat], items: ranked(c.entries) }));
    if (out.length) out[0].items = out[0].items.concat([{ id: 'action:pick', kind: 'action', name: 'Surprise me', subtitle: 'What should I play?', kicker: 'Utility', glyph: '\u2684', color: '#7e57c2', fixed: true, description: 'Picks one of your games for you.' }]);
    return out;
  }

  function state() {
    const items = { home: [], recent: [], games: [], apps: [], utilities: [], settings: [] };
    tiles.forEach((t, i) => items[sectionOf(t)].push(item(t, i)));
    items.recent = [tiles[2], tiles[1], tiles[3]].filter(Boolean).map((t, i) => ({
      ...item(t, i + 1), id: 'recent:' + t.id, fixed: true, kicker: 'Recently played',
      subtitle: ['Played today', 'Played yesterday', 'Played 3 days ago'][i],
    }));
    items.utilities = [
      { id: 'action:import', kind: 'action', name: 'Import games', subtitle: 'Steam, Epic, GOG, RetroArch', description: 'Finds games installed through Steam, the Epic Games Launcher and GOG, and games in your RetroArch playlists, and lets you pick which to add.', kicker: 'Utility', glyph: 'S', color: '#1a9fff' },
      { id: 'action:pick', kind: 'action', name: 'What should I play?', subtitle: 'Let GameNow choose', description: "Picks one of your games for you, leaning towards ones you haven't played in a while.", kicker: 'Utility', glyph: '\u2684', color: '#7e57c2' },
      { id: 'action:stats', kind: 'action', name: 'Play time', subtitle: '9 h this week', description: 'How long you have played this week, your most-played games and your longest recent session.', kicker: 'Utility', glyph: '\u25F7', color: '#ff7043' },
      { id: 'action:add', kind: 'action', name: 'Add game', subtitle: 'Steam App ID or .exe', description: 'Add a Steam game by App ID or any program on this PC.', kicker: 'Utility', glyph: '+', color: '#2de2a6' },
    ];
    items.settings = [
      { id: 'action:size', kind: 'action', name: 'Tile size', subtitle: 'Large', description: 'Switch between large and small tiles.', kicker: 'Setting', glyph: 'Aa', color: '#c77dff' },
      { id: 'action:update', kind: 'action', name: 'Update GameNow', subtitle: 'Update available', badge: 'New', description: 'Checks GitHub for a newer build.', kicker: 'Setting', glyph: 'UP', color: '#4caf50' },
      { id: 'action:sgdb', kind: 'action', name: 'SteamGridDB', subtitle: 'Not set up', badge: 'Set up', description: 'Artwork.', kicker: 'Setting', glyph: 'SG', color: '#3a7bd5' },
      { id: 'action:edgeweb', kind: 'action', name: 'Websites in Edge', subtitle: 'Off', toggle: false, description: 'Opens website tiles in Microsoft Edge, each with its own sign-in.', kicker: 'Setting', glyph: 'e', color: '#0078d4' },
      { id: 'action:mouse', kind: 'action', name: 'Controller as mouse', subtitle: mouse.stick === 'right' ? 'Right stick · ' + MOUSE.speed[mouse.speed] : 'Left stick · ' + MOUSE.speed[mouse.speed], description: 'How the controller drives the mouse in apps set to Mouse.', kicker: 'Setting', glyph: '\u2316', color: '#26a69a',
        mouse: Object.keys(MOUSE).map((key) => ({ key, label: MOUSE_LABELS[key], value: MOUSE[key][mouse[key]] })) },
      { id: 'action:plex', kind: 'action', name: 'Plex', subtitle: plexLinked ? 'Linked · Living Room' : 'Not linked', description: 'Shows your Plex Continue Watching on Home.', kicker: 'Setting', glyph: '\u25B6', color: '#e5a00d' },
      { id: 'action:menukey', kind: 'action', name: 'Quick menu buttons', subtitle: 'View + LB + RB', description: 'The controller buttons that open the quick menu.', kicker: 'Setting', glyph: 'G', color: '#107c10' },
      { id: 'action:sounds', kind: 'action', name: 'Sounds', subtitle: 'Off', toggle: false, description: 'Clicks.', kicker: 'Setting', glyph: 'S', color: '#f0b400' },
      { id: 'action:startup', kind: 'action', name: 'Start with Windows', subtitle: 'On', toggle: true, description: 'Launch GameNow when you sign in.', kicker: 'Setting', glyph: 'ON', color: '#ff7a3d' },
      { id: 'action:exit', kind: 'action', name: 'Exit GameNow', subtitle: 'Close the launcher', description: 'Closes GameNow.', kicker: 'Setting', glyph: 'X', color: '#ff4d6d' },
    ];
    return {
      shelves: shelves(items),
      sections: [
        { id: 'home', title: 'Home' }, { id: 'games', title: 'Games' }, { id: 'apps', title: 'Apps' },
        { id: 'utilities', title: 'Utilities' }, { id: 'settings', title: 'Settings' },
      ],
      items,
      tileSize: 'large',
      theme: 'dark',
      recall: true,
      recallLabel: 'Ctrl+Alt+G: bring GameNow back',
      sounds: true,
      dimMinutes: 10,
      idleScreen: 'screensaver',
      // Sample backdrops (drawn here, since the preview has no real artwork).
      ambient: [['Neon Drift', 'Played yesterday', '#2de2a6', '#0b3d5c'], ['Iron Hollow', 'Played today', '#ff7a3d', '#3a0d24'],
        ['Sky Harbor', '13 h played', '#c77dff', '#14203f'], ['Harbor Lights', 'Continue Watching · S2 E5 · 31 min left', '#e5a00d', '#241505']]
        .map(([name, line, a, b]) => ({ name, line, image: 'data:image/svg+xml,' + encodeURIComponent(
          `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080"><defs><radialGradient id="g" cx="30%" cy="35%" r="90%">` +
          `<stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></radialGradient></defs>` +
          `<rect width="1920" height="1080" fill="url(#g)"/><circle cx="1400" cy="700" r="380" fill="#fff" opacity=".08"/>` +
          `<circle cx="500" cy="300" r="220" fill="#fff" opacity=".06"/></svg>`) })),
      menuLabel: 'View + LB + RB: quick menu',
    };
  }

  const ok = (v) => Promise.resolve(v);
  window.pywebview = {
    api: {
      state: () => ok(state()),
      activate: (id) => {
        if (id === 'action:menukey') {
          setTimeout(() => window.gn.captured({ live: 'View' }), 600);
          setTimeout(() => window.gn.captured({ live: 'View + Menu' }), 900);
          return ok({ open: 'capture', label: 'View + LB + RB', refresh: false });
        }
        if (id === 'action:add') return ok({ open: 'add', refresh: false });
        if (id === 'action:mouse') return ok({ open: 'mouse', refresh: false });
        if (id === 'action:import') return ok({ open: 'import', refresh: false });
        if (id === 'action:pick') return ok({ open: 'pick', refresh: false });
        if (id === 'action:stats') {
          const days = ['Thu', 'Fri', 'Sat', 'Sun', 'Mon', 'Tue', 'Today'];
          const secs = [3600, 0, 9000, 12600, 1800, 0, 5400];
          return ok({ open: 'stats', refresh: false, stats: {
            week: { seconds: 32400, text: '9 h', previous: 25200, previousText: '7 h', sessions: 7 },
            days: days.map((label, i) => ({ label, seconds: secs[i], text: secs[i] ? (secs[i] >= 3600 ? Math.floor(secs[i] / 3600) + ' h' + (secs[i] % 3600 ? ' ' + (secs[i] % 3600) / 60 + ' min' : '') : secs[i] / 60 + ' min') : '' })),
            top: [
              { id: 't2', name: 'Neon Drift', seconds: 151200, text: '42 h', color: '#2de2a6' },
              { id: 't3', name: 'Iron Hollow', seconds: 99000, text: '27 h 30 min', color: '#e86a2c' },
              { id: 't4', name: 'Sky Harbor', seconds: 46800, text: '13 h', color: '#9c27b0' },
              { id: 't6', name: 'Pixel Quest', seconds: 12600, text: '3 h 30 min', color: '#e91e63' },
            ],
            longest: { id: 't3', name: 'Iron Hollow', seconds: 11400, text: '3 h 10 min', date: 'Sat 05 Dec' },
            streak: 3,
          } });
        }
        if (id === 'action:plex') {
          if (plexLinked) return ok({ refresh: false, confirm: { title: 'Unlink Plex?', text: 'Continue Watching disappears from Home.', yes: 'Unlink', then: 'action:plex-unlink' } });
          setTimeout(() => { plexLinked = true; window.gn.plexLinked({ ok: true, message: 'Plex linked to Living Room.' }); }, 3000);
          return ok({ open: 'plexlink', code: 'K7QD', url: 'plex.tv/link', refresh: false });
        }
        if (id === 'action:plex-unlink') { plexLinked = false; return ok({ message: 'Plex unlinked.' }); }
        if (id.startsWith('plex:')) { setTimeout(() => window.gn.restored(id), 1500); return ok({ refresh: false }); }
        if (id.startsWith('action:mouse-')) {
          const [key, dir] = id.slice('action:mouse-'.length).split(':');
          const values = Object.keys(MOUSE[key]);
          const i = values.indexOf(mouse[key]);
          mouse[key] = values[(i + (dir === 'back' ? values.length - 1 : 1)) % values.length];
          return ok({});
        }
        if (id === 'action:sgdb') return ok({ open: 'sgdb', refresh: false });
        if (id.startsWith('action:')) return ok({ refresh: true });
        const t = tiles.find((x) => x.id === id.replace(/^recent:/, ''));
        // "Pixel Quest" never starts, to preview the Retry / Back prompt.
        if (t && t.id === 't6') {
          setTimeout(() => window.gn.launchFailed({ id, name: t.name,
            message: 'It did not start within the time limit. Check that it is installed, then try again.' }), 2500);
          return ok({ splash: t.name, refresh: false });
        }
        // Everything else "runs" briefly, then GameNow comes back to the same tile.
        setTimeout(() => { window.gn.splash(null); window.gn.restored(id); }, 2500);
        return ok({ splash: t ? t.name : 'Game', refresh: false });
      },
      status: () => ok({ pads: [{ slot: 1, battery: 'medium' }, { slot: 2, battery: 'wired' }], network: 'wifi', ssid: 'Living Room 5G', signal: 82 }),
      item_action: (id, action) => {
        const t = tiles.find((x) => x.id === id.replace(/^recent:/, ''));
        if (!t) return ok({ ok: false, message: 'That item no longer exists.', refresh: true });
        const cycle = (list, v) => list[(list.indexOf(v) + 1) % list.length];
        if (action === 'favorite') t.favorite = !(t.favorite === undefined ? t.id === 't2' : t.favorite);
        if (action === 'coop') t.coopChoice = { '': 'on', on: 'off', off: '' }[t.coopChoice || ''];
        if (action === 'category') t.category = cycle(['game', 'video', 'music', 'app'], t.category || (t.kind === 'program' ? 'video' : 'game'));
        if (action === 'padmode') t.padMode = cycle(['off', 'mouse', 'keys'], t.padMode || 'off');
        return ok({ ok: true, message: action === 'favorite' ? (t.favorite ? 'Added to favourites.' : 'Removed from favourites.') : '', refresh: true });
      },
      remove: (id) => { const i = tiles.findIndex((t) => t.id === id); if (i >= 0) tiles.splice(i, 1); return ok({ ok: true }); },
      move: (id, delta) => {
        const i = tiles.findIndex((t) => t.id === id);
        const sec = sectionOf(tiles[i]);
        let j = i + delta;
        while (j >= 0 && j < tiles.length && sectionOf(tiles[j]) !== sec) j += delta;
        if (j >= 0 && j < tiles.length) [tiles[i], tiles[j]] = [tiles[j], tiles[i]];
        return ok({ ok: true });
      },
      add_tile: (kind, target, name, args) => {
        tiles.push({ id: 'n' + tiles.length, kind: kind === 'steam' ? 'steam' : 'program', name: name || 'New game', target });
        return ok({ ok: true, message: 'Added ' + (name || 'New game') + '.' });
      },
      pick_exe: () => ok('C:\\Games\\Example\\Example.exe'),
      scan_games: () => new Promise((resolve) => setTimeout(() => resolve({ games: [
        { key: 'steam-1001', name: 'Neon Drift', source: 'Steam', added: true },
        { key: 'steam-2040', name: 'Starfall Tactics', source: 'Steam', added: false },
        { key: 'epic-Fennel', name: 'Rocket Rally', source: 'Epic Games', added: false },
        { key: 'epic-Sugar', name: 'Hollow Pines', source: 'Epic Games', added: false },
        { key: 'gog-1207658924', name: 'Lantern Keep', source: 'GOG', added: false },
        { key: 'ra-snes-0a1b2c3d4e', name: 'Comet Quest', source: 'RetroArch', added: false },
        { key: 'ra-snes-1b2c3d4e5f', name: 'Sky Knights', source: 'RetroArch', added: false },
      ] }), 300)),
      import_games: (keys) => {
        const names = { 'steam-2040': 'Starfall Tactics', 'epic-Fennel': 'Rocket Rally', 'epic-Sugar': 'Hollow Pines', 'gog-1207658924': 'Lantern Keep' };
        keys.forEach((k) => tiles.push({ id: k, kind: k.startsWith('steam') ? 'steam' : 'program', name: names[k] || k, target: k }));
        return ok({ ok: true, count: keys.length, message: 'Added ' + keys.length + ' game' + (keys.length === 1 ? '' : 's') + '.' });
      },
      programs: () => new Promise((resolve) => setTimeout(() => resolve({ programs: [
        { name: 'Discord', target: 'C:\\Users\\me\\AppData\\Local\\Discord\\Update.exe', args: '--processStart Discord.exe', folder: 'Discord Inc' },
        { name: 'Kodi', target: 'C:\\Program Files\\Kodi\\kodi.exe', args: '', folder: 'Kodi' },
        { name: 'Notepad', target: 'C:\\Windows\\System32\\notepad.exe', args: '', folder: 'Accessories' },
        { name: 'OBS Studio', target: 'C:\\Program Files\\obs-studio\\bin\\64bit\\obs64.exe', args: '', folder: 'OBS Studio' },
        { name: 'Playnite', target: 'C:\\Users\\me\\AppData\\Local\\Playnite\\Playnite.DesktopApp.exe', args: '', folder: '' },
        { name: 'Plex HTPC', target: 'C:\\Program Files\\Plex\\Plex HTPC\\Plex HTPC.exe', args: '', folder: '', added: true },
        { name: 'RetroArch', target: 'C:\\RetroArch-Win64\\retroarch.exe', args: '', folder: 'RetroArch' },
        { name: 'Spotify', target: 'C:\\Users\\me\\AppData\\Roaming\\Spotify\\Spotify.exe', args: '', folder: '' },
        { name: 'VLC media player', target: 'C:\\Program Files\\VideoLAN\\VLC\\vlc.exe', args: '', folder: 'VideoLAN' },
      ] }), 200)),
    },
  };
  setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 0);
})();
