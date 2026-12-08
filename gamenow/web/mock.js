// Browser-only stand-in for the Python bridge, so the layout can be previewed outside GameNow.
// It does nothing when running inside pywebview, where window.pywebview already exists.
(function () {
  if (window.pywebview) return;

  const tiles = [
    { id: 't1', kind: 'bigpicture', name: 'Steam Big Picture', target: '' },
    { id: 't2', kind: 'steam', name: 'Neon Drift', target: '1001' },
    { id: 't3', kind: 'steam', name: 'Iron Hollow', target: '1002' },
    { id: 't4', kind: 'program', name: 'Plex', target: 'C:\\Plex\\Plex.exe' },
    { id: 't5', kind: 'steam', name: 'Sky Harbor', target: '1003' },
    { id: 't6', kind: 'steam', name: 'Pixel Quest', target: '1004' },
  ];
  const colors = ['#1a9fff', '#2de2a6', '#ff7a3d', '#e5a50a', '#c77dff', '#ff4d6d'];
  const sectionOf = (t) => (t.kind === 'program' ? 'apps' : 'games');

  function item(t, i) {
    const game = t.kind !== 'program';
    return {
      id: t.id, kind: 'tile', name: t.name,
      subtitle: t.kind === 'bigpicture' ? 'Steam Big Picture' : game ? 'Steam game' : 'Program',
      description: game ? (t.kind === 'bigpicture' ? 'Open Steam Big Picture mode.' : 'Steam App ID ' + t.target) : t.target,
      kicker: game ? 'Steam' : 'Program',
      icon: null, color: colors[i % colors.length], glyph: null,
    };
  }

  function state() {
    const items = { games: [], apps: [], utilities: [], settings: [] };
    tiles.forEach((t, i) => items[sectionOf(t)].push(item(t, i)));
    items.utilities = [
      { id: 'action:import', kind: 'action', name: 'Import Steam games', subtitle: 'Add every installed game', description: 'Reads your Steam libraries and adds games you do not have yet.', kicker: 'Utility', glyph: 'S', color: '#1a9fff' },
      { id: 'action:add', kind: 'action', name: 'Add game', subtitle: 'Steam App ID or .exe', description: 'Add a Steam game by App ID or any program on this PC.', kicker: 'Utility', glyph: '+', color: '#2de2a6' },
    ];
    items.settings = [
      { id: 'action:size', kind: 'action', name: 'Tile size', subtitle: 'Large', description: 'Switch between large and small tiles.', kicker: 'Setting', glyph: 'Aa', color: '#c77dff' },
      { id: 'action:startup', kind: 'action', name: 'Start with Windows', subtitle: 'On', description: 'Launch GameNow when you sign in.', kicker: 'Setting', glyph: 'ON', color: '#ff7a3d' },
      { id: 'action:exit', kind: 'action', name: 'Exit GameNow', subtitle: 'Close the launcher', description: 'Closes GameNow.', kicker: 'Setting', glyph: 'X', color: '#ff4d6d' },
    ];
    return {
      sections: [
        { id: 'games', title: 'Games' }, { id: 'apps', title: 'Apps' },
        { id: 'utilities', title: 'Utilities' }, { id: 'settings', title: 'Settings' },
      ],
      items,
      tileSize: 'large',
      theme: 'dark',
      recall: true,
      recallLabel: 'Ctrl+Alt+G: bring GameNow back',
    };
  }

  const ok = (v) => Promise.resolve(v);
  window.pywebview = {
    api: {
      state: () => ok(state()),
      activate: (id) => ok(id.startsWith('action:') ? { refresh: true } : { message: 'Launching (preview only)', refresh: false }),
      remove: (id) => { const i = tiles.findIndex((t) => t.id === id); if (i >= 0) tiles.splice(i, 1); return ok({ ok: true }); },
      move: (id, delta) => {
        const i = tiles.findIndex((t) => t.id === id);
        const sec = sectionOf(tiles[i]);
        let j = i + delta;
        while (j >= 0 && j < tiles.length && sectionOf(tiles[j]) !== sec) j += delta;
        if (j >= 0 && j < tiles.length) [tiles[i], tiles[j]] = [tiles[j], tiles[i]];
        return ok({ ok: true });
      },
      add_tile: (kind, target, name) => {
        tiles.push({ id: 'n' + tiles.length, kind: kind === 'steam' ? 'steam' : 'program', name: name || 'New game', target });
        return ok({ ok: true, message: 'Added ' + (name || 'New game') + '.' });
      },
      pick_exe: () => ok('C:\\Games\\Example\\Example.exe'),
    },
  };
  setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 0);
})();
