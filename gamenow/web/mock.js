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
  // Clock options (clockprefs.py). ?hours=12|24, ?date=day|date and ?clock=large set them.
  const CLOCK = {
    format: { auto: 'Automatic', 12: '12-hour', 24: '24-hour' },
    date: { off: 'Off', day: 'Day', date: 'Day and date' },
    size: { normal: 'Normal', large: 'Large' },
  };
  const CLOCK_LABELS = { format: 'Time format', date: 'Show the date', size: 'Clock size' };
  // A real code from gamenow/qr.py for a sample address, so the pairing screen looks right.
  const REMOTE_QR = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 41 41" shape-rendering="crispEdges"><rect width="41" height="41" fill="#fff"/><path d="M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM13 4h1v1h-1zM14 4h1v1h-1zM18 4h1v1h-1zM19 4h1v1h-1zM20 4h1v1h-1zM23 4h1v1h-1zM25 4h1v1h-1zM26 4h1v1h-1zM27 4h1v1h-1zM28 4h1v1h-1zM30 4h1v1h-1zM31 4h1v1h-1zM32 4h1v1h-1zM33 4h1v1h-1zM34 4h1v1h-1zM35 4h1v1h-1zM36 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM13 5h1v1h-1zM15 5h1v1h-1zM19 5h1v1h-1zM20 5h1v1h-1zM22 5h1v1h-1zM28 5h1v1h-1zM30 5h1v1h-1zM36 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM14 6h1v1h-1zM16 6h1v1h-1zM18 6h1v1h-1zM19 6h1v1h-1zM20 6h1v1h-1zM24 6h1v1h-1zM25 6h1v1h-1zM27 6h1v1h-1zM30 6h1v1h-1zM32 6h1v1h-1zM33 6h1v1h-1zM34 6h1v1h-1zM36 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM12 7h1v1h-1zM14 7h1v1h-1zM15 7h1v1h-1zM16 7h1v1h-1zM22 7h1v1h-1zM26 7h1v1h-1zM30 7h1v1h-1zM32 7h1v1h-1zM33 7h1v1h-1zM34 7h1v1h-1zM36 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM12 8h1v1h-1zM16 8h1v1h-1zM17 8h1v1h-1zM18 8h1v1h-1zM19 8h1v1h-1zM20 8h1v1h-1zM24 8h1v1h-1zM26 8h1v1h-1zM27 8h1v1h-1zM28 8h1v1h-1zM30 8h1v1h-1zM32 8h1v1h-1zM33 8h1v1h-1zM34 8h1v1h-1zM36 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM12 9h1v1h-1zM13 9h1v1h-1zM14 9h1v1h-1zM15 9h1v1h-1zM17 9h1v1h-1zM21 9h1v1h-1zM23 9h1v1h-1zM25 9h1v1h-1zM30 9h1v1h-1zM36 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM24 10h1v1h-1zM26 10h1v1h-1zM28 10h1v1h-1zM30 10h1v1h-1zM31 10h1v1h-1zM32 10h1v1h-1zM33 10h1v1h-1zM34 10h1v1h-1zM35 10h1v1h-1zM36 10h1v1h-1zM12 11h1v1h-1zM15 11h1v1h-1zM20 11h1v1h-1zM23 11h1v1h-1zM24 11h1v1h-1zM25 11h1v1h-1zM27 11h1v1h-1zM4 12h1v1h-1zM6 12h1v1h-1zM7 12h1v1h-1zM8 12h1v1h-1zM9 12h1v1h-1zM10 12h1v1h-1zM13 12h1v1h-1zM16 12h1v1h-1zM17 12h1v1h-1zM18 12h1v1h-1zM20 12h1v1h-1zM21 12h1v1h-1zM22 12h1v1h-1zM23 12h1v1h-1zM24 12h1v1h-1zM30 12h1v1h-1zM31 12h1v1h-1zM32 12h1v1h-1zM33 12h1v1h-1zM34 12h1v1h-1zM4 13h1v1h-1zM5 13h1v1h-1zM6 13h1v1h-1zM7 13h1v1h-1zM11 13h1v1h-1zM12 13h1v1h-1zM13 13h1v1h-1zM16 13h1v1h-1zM17 13h1v1h-1zM18 13h1v1h-1zM21 13h1v1h-1zM23 13h1v1h-1zM27 13h1v1h-1zM28 13h1v1h-1zM29 13h1v1h-1zM30 13h1v1h-1zM31 13h1v1h-1zM33 13h1v1h-1zM34 13h1v1h-1zM36 13h1v1h-1zM4 14h1v1h-1zM10 14h1v1h-1zM12 14h1v1h-1zM13 14h1v1h-1zM14 14h1v1h-1zM15 14h1v1h-1zM16 14h1v1h-1zM17 14h1v1h-1zM18 14h1v1h-1zM19 14h1v1h-1zM20 14h1v1h-1zM21 14h1v1h-1zM25 14h1v1h-1zM32 14h1v1h-1zM34 14h1v1h-1zM35 14h1v1h-1zM6 15h1v1h-1zM8 15h1v1h-1zM9 15h1v1h-1zM12 15h1v1h-1zM14 15h1v1h-1zM16 15h1v1h-1zM17 15h1v1h-1zM21 15h1v1h-1zM22 15h1v1h-1zM23 15h1v1h-1zM25 15h1v1h-1zM26 15h1v1h-1zM28 15h1v1h-1zM32 15h1v1h-1zM33 15h1v1h-1zM34 15h1v1h-1zM35 15h1v1h-1zM36 15h1v1h-1zM4 16h1v1h-1zM7 16h1v1h-1zM10 16h1v1h-1zM15 16h1v1h-1zM18 16h1v1h-1zM20 16h1v1h-1zM23 16h1v1h-1zM25 16h1v1h-1zM26 16h1v1h-1zM29 16h1v1h-1zM32 16h1v1h-1zM33 16h1v1h-1zM35 16h1v1h-1zM36 16h1v1h-1zM4 17h1v1h-1zM9 17h1v1h-1zM11 17h1v1h-1zM13 17h1v1h-1zM15 17h1v1h-1zM16 17h1v1h-1zM19 17h1v1h-1zM21 17h1v1h-1zM22 17h1v1h-1zM29 17h1v1h-1zM30 17h1v1h-1zM31 17h1v1h-1zM34 17h1v1h-1zM35 17h1v1h-1zM36 17h1v1h-1zM9 18h1v1h-1zM10 18h1v1h-1zM12 18h1v1h-1zM13 18h1v1h-1zM15 18h1v1h-1zM17 18h1v1h-1zM18 18h1v1h-1zM19 18h1v1h-1zM20 18h1v1h-1zM22 18h1v1h-1zM24 18h1v1h-1zM26 18h1v1h-1zM28 18h1v1h-1zM31 18h1v1h-1zM33 18h1v1h-1zM34 18h1v1h-1zM35 18h1v1h-1zM4 19h1v1h-1zM5 19h1v1h-1zM6 19h1v1h-1zM12 19h1v1h-1zM16 19h1v1h-1zM17 19h1v1h-1zM19 19h1v1h-1zM22 19h1v1h-1zM23 19h1v1h-1zM24 19h1v1h-1zM25 19h1v1h-1zM27 19h1v1h-1zM29 19h1v1h-1zM31 19h1v1h-1zM33 19h1v1h-1zM34 19h1v1h-1zM5 20h1v1h-1zM7 20h1v1h-1zM9 20h1v1h-1zM10 20h1v1h-1zM14 20h1v1h-1zM15 20h1v1h-1zM16 20h1v1h-1zM17 20h1v1h-1zM19 20h1v1h-1zM21 20h1v1h-1zM22 20h1v1h-1zM24 20h1v1h-1zM31 20h1v1h-1zM32 20h1v1h-1zM33 20h1v1h-1zM34 20h1v1h-1zM36 20h1v1h-1zM4 21h1v1h-1zM7 21h1v1h-1zM9 21h1v1h-1zM14 21h1v1h-1zM17 21h1v1h-1zM20 21h1v1h-1zM23 21h1v1h-1zM25 21h1v1h-1zM26 21h1v1h-1zM27 21h1v1h-1zM28 21h1v1h-1zM29 21h1v1h-1zM30 21h1v1h-1zM31 21h1v1h-1zM33 21h1v1h-1zM34 21h1v1h-1zM35 21h1v1h-1zM8 22h1v1h-1zM10 22h1v1h-1zM11 22h1v1h-1zM15 22h1v1h-1zM16 22h1v1h-1zM19 22h1v1h-1zM20 22h1v1h-1zM22 22h1v1h-1zM24 22h1v1h-1zM28 22h1v1h-1zM32 22h1v1h-1zM34 22h1v1h-1zM35 22h1v1h-1zM4 23h1v1h-1zM5 23h1v1h-1zM7 23h1v1h-1zM11 23h1v1h-1zM12 23h1v1h-1zM16 23h1v1h-1zM18 23h1v1h-1zM23 23h1v1h-1zM25 23h1v1h-1zM27 23h1v1h-1zM30 23h1v1h-1zM32 23h1v1h-1zM33 23h1v1h-1zM34 23h1v1h-1zM5 24h1v1h-1zM6 24h1v1h-1zM7 24h1v1h-1zM8 24h1v1h-1zM9 24h1v1h-1zM10 24h1v1h-1zM11 24h1v1h-1zM12 24h1v1h-1zM14 24h1v1h-1zM18 24h1v1h-1zM19 24h1v1h-1zM22 24h1v1h-1zM27 24h1v1h-1zM29 24h1v1h-1zM33 24h1v1h-1zM36 24h1v1h-1zM4 25h1v1h-1zM9 25h1v1h-1zM11 25h1v1h-1zM17 25h1v1h-1zM19 25h1v1h-1zM20 25h1v1h-1zM23 25h1v1h-1zM24 25h1v1h-1zM25 25h1v1h-1zM26 25h1v1h-1zM27 25h1v1h-1zM29 25h1v1h-1zM34 25h1v1h-1zM36 25h1v1h-1zM4 26h1v1h-1zM6 26h1v1h-1zM9 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM13 26h1v1h-1zM14 26h1v1h-1zM15 26h1v1h-1zM16 26h1v1h-1zM17 26h1v1h-1zM18 26h1v1h-1zM22 26h1v1h-1zM25 26h1v1h-1zM30 26h1v1h-1zM33 26h1v1h-1zM34 26h1v1h-1zM35 26h1v1h-1zM4 27h1v1h-1zM7 27h1v1h-1zM9 27h1v1h-1zM11 27h1v1h-1zM12 27h1v1h-1zM14 27h1v1h-1zM17 27h1v1h-1zM18 27h1v1h-1zM20 27h1v1h-1zM22 27h1v1h-1zM24 27h1v1h-1zM25 27h1v1h-1zM26 27h1v1h-1zM27 27h1v1h-1zM29 27h1v1h-1zM32 27h1v1h-1zM34 27h1v1h-1zM35 27h1v1h-1zM36 27h1v1h-1zM4 28h1v1h-1zM6 28h1v1h-1zM9 28h1v1h-1zM10 28h1v1h-1zM11 28h1v1h-1zM12 28h1v1h-1zM17 28h1v1h-1zM21 28h1v1h-1zM22 28h1v1h-1zM23 28h1v1h-1zM24 28h1v1h-1zM28 28h1v1h-1zM29 28h1v1h-1zM30 28h1v1h-1zM31 28h1v1h-1zM32 28h1v1h-1zM33 28h1v1h-1zM12 29h1v1h-1zM13 29h1v1h-1zM14 29h1v1h-1zM15 29h1v1h-1zM18 29h1v1h-1zM21 29h1v1h-1zM23 29h1v1h-1zM25 29h1v1h-1zM28 29h1v1h-1zM32 29h1v1h-1zM34 29h1v1h-1zM35 29h1v1h-1zM36 29h1v1h-1zM4 30h1v1h-1zM5 30h1v1h-1zM6 30h1v1h-1zM7 30h1v1h-1zM8 30h1v1h-1zM9 30h1v1h-1zM10 30h1v1h-1zM17 30h1v1h-1zM19 30h1v1h-1zM20 30h1v1h-1zM21 30h1v1h-1zM25 30h1v1h-1zM26 30h1v1h-1zM27 30h1v1h-1zM28 30h1v1h-1zM30 30h1v1h-1zM32 30h1v1h-1zM34 30h1v1h-1zM4 31h1v1h-1zM10 31h1v1h-1zM12 31h1v1h-1zM17 31h1v1h-1zM20 31h1v1h-1zM21 31h1v1h-1zM22 31h1v1h-1zM23 31h1v1h-1zM25 31h1v1h-1zM26 31h1v1h-1zM28 31h1v1h-1zM32 31h1v1h-1zM34 31h1v1h-1zM4 32h1v1h-1zM6 32h1v1h-1zM7 32h1v1h-1zM8 32h1v1h-1zM10 32h1v1h-1zM12 32h1v1h-1zM14 32h1v1h-1zM20 32h1v1h-1zM26 32h1v1h-1zM28 32h1v1h-1zM29 32h1v1h-1zM30 32h1v1h-1zM31 32h1v1h-1zM32 32h1v1h-1zM33 32h1v1h-1zM36 32h1v1h-1zM4 33h1v1h-1zM6 33h1v1h-1zM7 33h1v1h-1zM8 33h1v1h-1zM10 33h1v1h-1zM12 33h1v1h-1zM13 33h1v1h-1zM14 33h1v1h-1zM19 33h1v1h-1zM22 33h1v1h-1zM24 33h1v1h-1zM31 33h1v1h-1zM32 33h1v1h-1zM34 33h1v1h-1zM35 33h1v1h-1zM36 33h1v1h-1zM4 34h1v1h-1zM6 34h1v1h-1zM7 34h1v1h-1zM8 34h1v1h-1zM10 34h1v1h-1zM12 34h1v1h-1zM15 34h1v1h-1zM16 34h1v1h-1zM17 34h1v1h-1zM18 34h1v1h-1zM19 34h1v1h-1zM20 34h1v1h-1zM22 34h1v1h-1zM26 34h1v1h-1zM28 34h1v1h-1zM29 34h1v1h-1zM30 34h1v1h-1zM31 34h1v1h-1zM33 34h1v1h-1zM4 35h1v1h-1zM10 35h1v1h-1zM15 35h1v1h-1zM16 35h1v1h-1zM19 35h1v1h-1zM22 35h1v1h-1zM24 35h1v1h-1zM25 35h1v1h-1zM27 35h1v1h-1zM29 35h1v1h-1zM31 35h1v1h-1zM32 35h1v1h-1zM33 35h1v1h-1zM34 35h1v1h-1zM4 36h1v1h-1zM5 36h1v1h-1zM6 36h1v1h-1zM7 36h1v1h-1zM8 36h1v1h-1zM9 36h1v1h-1zM10 36h1v1h-1zM12 36h1v1h-1zM14 36h1v1h-1zM15 36h1v1h-1zM16 36h1v1h-1zM19 36h1v1h-1zM21 36h1v1h-1zM22 36h1v1h-1zM24 36h1v1h-1zM28 36h1v1h-1zM31 36h1v1h-1zM32 36h1v1h-1zM35 36h1v1h-1z" fill="#000"/></svg>';
  const tiles = [
    { id: 'bigpicture', kind: 'bigpicture', name: 'Steam Big Picture', target: '' },
    { id: 't2', kind: 'steam', name: 'Neon Drift', target: '1001' },
    { id: 't3', kind: 'steam', name: 'Iron Hollow', target: '1002' },
    { id: 't4', kind: 'program', name: 'Plex', target: 'C:\\Plex\\Plex.exe', stockArt: 'stock-plex', color: '#e5a00d', category: 'video' },
    { id: 'stock-youtube', kind: 'program', name: 'YouTube', target: 'https://www.youtube.com/tv', stockArt: 'stock-youtube', color: '#ff0000', category: 'video' },
    { id: 'stock-netflix', kind: 'program', name: 'Netflix', target: 'https://www.netflix.com', stockArt: 'stock-netflix', color: '#e50914', category: 'video' },
    { id: 'stock-ytmusic', kind: 'program', name: 'YouTube Music', target: 'https://music.youtube.com', stockArt: 'stock-ytmusic', color: '#ff0033', category: 'music' },
    { id: 't5', kind: 'steam', name: 'Sky Harbor', target: '1003' },
    { id: 't6', kind: 'steam', name: 'Pixel Quest', target: '1004' },
    { id: 't7', kind: 'program', name: 'Night Radio', target: 'C:\\Radio\\radio.exe', category: 'music' },
    { id: 't8', kind: 'program', name: 'Cinema Box', target: 'C:\\Cinema\\cinema.exe' },
  ];
  // Last played (Unix seconds) per tile, for Home's ordering.
  const played = { t3: 900, t2: 800, t4: 700, t7: 300 };
  const colors = ['#1a9fff', '#2de2a6', '#ff7a3d', '#e5a50a', '#c77dff', '#ff4d6d'];
  const categoryOf = (t) => t.category || (['steam', 'bigpicture', 'uri'].includes(t.kind) || /^(gog|epic|ra|local)-/.test(t.id) ? 'game' : 'app');
  const sectionOf = (t) => categoryOf(t) === 'game' ? 'games' : 'apps';
  const query = new URLSearchParams(location.search);
  const count = query.get('games');
  const limit = count !== null && /^\d+$/.test(count) ? Math.min(1000, Number(count)) : null;
  if (limit !== null) {
    let seen = 0;
    for (let i = 0; i < tiles.length;) {
      if (sectionOf(tiles[i]) === 'games') {
        if (seen >= limit) { tiles.splice(i, 1); continue; }
        seen++;
      }
      i++;
    }
    for (let i = seen; i < limit; i++) tiles.push({ id: 'sample-' + i, kind: 'steam', name: 'Sample game ' + (i + 1), target: String(5000 + i), favorite: i % 9 === 0 });
  }
  const themeLabels = new Map([['obsidian', 'Obsidian'], ['light', 'Light'],
    ['night-shift', 'Night Shift'], ['signal-run', 'Signal Run']]);
  const brandLogoLabels = new Map([['precision', 'Precision'], ['plate', 'Plate'],
    ['tokyo', 'Tokyo Masthead'], ['compact', 'Compact']]);
  const brandIconLabels = new Map([['ring', 'Obsidian Ring'], ['signal', 'Signal Plate'],
    ['archival', 'Archival Core'], ['reticle', 'Target Reticle']]);
  const brand = {
    logo: brandLogoLabels.has(query.get('logo')) ? query.get('logo') : 'precision',
    icon: brandIconLabels.has(query.get('icon')) ? query.get('icon') : 'ring',
  };
  const brandSummary = () => `${brandLogoLabels.get(brand.logo)} · ${brandIconLabels.get(brand.icon)}`;
  const theme = query.get('theme');
  const look = { tileSize: query.get('size') === 'small' ? 'small' : 'large', theme: themeLabels.has(theme) ? theme : 'obsidian',
    accent: 'prism', glow: 'balanced', bgIntensity: 'normal', artFit: 'fill',
    dynamicBg: query.get('art') !== 'off', textSize: ['large', 'larger'].includes(query.get('text')) ? query.get('text') : 'normal',
    highContrast: query.get('contrast') === 'high', reduceMotion: query.get('motion') === 'reduce', swapAB: query.get('swap') === 'on' };
  look.lightRes = false;
  // Home layout (D-85): ?layout=orbit opens the preview on Orbit.
  look.layout = ['classic', 'orbit', 'spines'].includes(query.get('layout')) ? query.get('layout') : 'classic';
  const LAYOUT_LABELS = { classic: 'Classic', orbit: 'Orbit', spines: 'Spines' };
  let lightWas = {};
  const clock = { format: ['12', '24'].includes(query.get('hours')) ? query.get('hours') : 'auto',
    date: ['day', 'date'].includes(query.get('date')) ? query.get('date') : 'off',
    size: query.get('clock') === 'large' ? 'large' : 'normal' };
  const clockSummary = () => [CLOCK.format[clock.format], clock.date !== 'off' ? CLOCK.date[clock.date] : '',
    clock.size !== 'normal' ? CLOCK.size[clock.size] : ''].filter(Boolean).join(' \u00B7 ');
  const cycle = (values, current) => values[(values.indexOf(current) + 1) % values.length];
  const onoff = (value) => value ? 'On' : 'Off';
  const titleCase = (value) => value[0].toUpperCase() + value.slice(1);
  // Small, local, synthetic artwork: distinct portrait (Games 2:3), wide capsule (Home), and hero backdrop.
  const artCache = new Map();
  function sampleArt(id, color, variant, label = '') {
    const key = [id, color, variant, label].join(':');
    if (artCache.has(key)) return artCache.get(key);
    const seed = Array.from(id + ':' + variant).reduce((n, x) => (n * 31 + x.charCodeAt(0)) >>> 0, 0);
    let svg = '';
    if (variant === 'wide') {
      const w = 920, h = 430;
      const accent = colors[(seed + 2) % colors.length];
      const safe = String(label || id).replace(/[<>&"]/g, '');
      svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#141e30"/><stop offset="1" stop-color="${color}"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#g)"/><circle cx="${740 - (seed % 140)}" cy="${130 + (seed % 90)}" r="150" fill="${accent}" opacity=".28"/><path d="M0 ${h}L320 190 610 340 ${w} 140V${h}Z" fill="#0b1220" opacity=".68"/><rect x="422" y="255" width="76" height="8" rx="4" fill="${accent}"/><text x="460" y="330" text-anchor="middle" fill="#f2f5fa" font-family="Segoe UI,sans-serif" font-size="60" font-weight="800">${safe}</text></svg>`;
    } else if (variant === 'portrait' || variant === true) {
      const w = 240, h = 360;
      const sunX = Math.round(w * (.55 + seed % 30 / 100));
      const safe = String(label || id).replace(/[<>&"]/g, '');
      svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}"><defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#0b1020"/><stop offset="1" stop-color="${color}"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#sky)"/><circle cx="${sunX}" cy="${82 + seed % 65}" r="48" fill="${color}" opacity=".85"/><path d="M0 ${h}V${h * .65}L${w * .22} ${h * .37} ${w * .44} ${h * .7} ${w * .72} ${h * .3} ${w} ${h * .72}V${h}Z" fill="#111b2a"/><path d="M0 ${h}V${h * .84}L${w * .42} ${h * .62} ${w * .6} ${h * .81} ${w} ${h * .54}V${h}Z" fill="#080d14"/><text x="16" y="336" fill="#f2f5fa" font-family="Segoe UI,sans-serif" font-size="22" font-weight="800">${safe}</text></svg>`;
    } else {
      const w = 640, h = 360;
      const sunX = Math.round(w * (.55 + seed % 30 / 100));
      svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}"><defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#0b1020"/><stop offset="1" stop-color="${color}"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#sky)"/><circle cx="${sunX}" cy="${82 + seed % 65}" r="55" fill="${color}" opacity=".85"/><path d="M0 ${h}V${h * .65}L${w * .22} ${h * .37} ${w * .44} ${h * .7} ${w * .72} ${h * .3} ${w} ${h * .72}V${h}Z" fill="#111b2a"/><path d="M0 ${h}V${h * .84}L${w * .42} ${h * .62} ${w * .6} ${h * .81} ${w} ${h * .54}V${h}Z" fill="#080d14"/></svg>`;
    }
    const uri = 'data:image/svg+xml,' + encodeURIComponent(svg);
    artCache.set(key, uri);
    return uri;
  }

  const customArtChoices = new Map();
  function mockArtList(t, slot) {
    const dims = slot === 'grid' ? [[600, 900], [600, 900], [600, 900], [342, 482], [600, 900]]
      : slot === 'wide' ? [[920, 430], [920, 430], [920, 430], [460, 215]]
      : [[3840, 1240], [3840, 1240], [1920, 620], [1920, 620]];
    const variant = slot === 'grid' ? 'portrait' : slot === 'wide' ? 'wide' : 'hero';
    return dims.map(([width, height], idx) => {
      const c = colors[(idx + t.name.length) % colors.length];
      return {
        index: idx,
        thumb: sampleArt(`${t.id}-${slot}-${idx}`, c, variant, `${t.name} #${idx + 1}`),
        width, height, score: Math.max(1, 24 - idx * 4), style: idx % 2 ? 'alternate' : 'official',
      };
    });
  }

  function item(t, i) {
    const game = t.kind !== 'program';
    const color = t.color || colors[i % colors.length];
    const missing = query.get('art') === 'missing' || (t.id.startsWith('sample-') && i % 11 === 0);
    const custom = customArtChoices.get(t.id) || {};
    const portraitArt = custom.grid || (game ? sampleArt(t.id, color, 'portrait', t.name) : null);
    const wideArt = custom.wide || (!t.stockArt && game ? sampleArt(t.id, color, 'wide', t.name) : null);
    const heroArt = custom.hero || (!t.stockArt ? sampleArt(t.id, color, 'hero') : null);
    return {
      id: t.id, kind: 'tile', name: t.customName || t.name, originalName: t.name, canRemove: t.kind !== 'steam',
      subtitle: t.kind === 'bigpicture' ? 'Steam Big Picture' : game ? 'Steam game' : 'Program',
      description: game ? (t.kind === 'bigpicture' ? 'Open Steam Big Picture mode.' : 'Steam App ID ' + t.target) : t.target,
      kicker: game ? 'Steam' : 'Program',
      icon: missing ? null : t.stockArt ? 'stock/' + t.stockArt + '.png' : portraitArt,
      wide: missing ? null : wideArt,
      hero: missing ? null : heroArt,
      canPickArt: !t.stockArt && t.kind !== 'bigpicture',
      customArt: Object.keys(custom),
      fullArt: !missing && Boolean(t.stockArt || portraitArt), color, glyph: null,
      // Registry fields (gamenow/items.py), as the Python side sends them.
      category: categoryOf(t), provider: game ? 'steam' : 'custom',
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
    // The lead row first (Option B Home): Jump Back In, or Your Games before anything is played.
    // Your Games is left out once Jump Back In exists, because it only repeated it.
    const games = cards.filter((c) => c[0].category === 'game');
    let lead = null;
    if (items.recent.length) lead = { id: 'jump', title: titles.jump, items: fixed(items.recent) };
    else if (games.length) lead = { id: 'game', title: titles.game, items: ranked(games) };
    // Two controllers are connected in the preview, so the Couch Co-op shelf shows.
    const coop = cards.filter((c) => c[0].coop);
    if (coop.length) out.push({ id: 'coop', title: 'Couch Co-op', items: ranked(coop) });
    if (plexLinked) out.push({ id: 'plex', title: 'Continue Watching', items: fixed(WATCHING) });
    if (plexLinked) out.push({ id: 'watchlist', title: 'Watchlist', items: fixed([
      { id: 'plexw:201', kind: 'plex', name: 'Lighthouse Keepers', subtitle: 'Series · 2024 · In your library', progress: 0, local: true, kicker: 'Watchlist', color: '#e5a00d', category: 'video', provider: 'plex' },
      { id: 'plexw:202', kind: 'plex', name: 'The Quiet Orbit', subtitle: 'Film · 2025', progress: 0, local: false, kicker: 'Watchlist', description: "Not on your server: opens Plex's page for it.", color: '#e5a00d', category: 'video', provider: 'plex' },
    ]) });
    const favs = cards.filter((c) => c[0].favorite);
    if (favs.length) out.push({ id: 'favorites', title: titles.favorites, items: ranked(favs) });
    const cats = ['video', 'music', 'app'].map((cat, rank) => {
      const entries = cards.filter((c) => c[0].category === cat);
      return { cat, rank, entries, latest: Math.max(0, ...entries.map((e) => e[1])) };
    }).filter((c) => c.entries.length).sort((a, b) => b.latest - a.latest || a.rank - b.rank);
    cats.forEach((c) => out.push({ id: c.cat, title: titles[c.cat], items: ranked(c.entries) }));
    if (lead) {
      if (items.games.length >= 2) lead.items = lead.items.concat([{ id: 'action:pick', kind: 'action', name: 'Surprise me', subtitle: 'What should I play?', kicker: 'Utility', glyph: '\u2684', color: '#7e57c2', fixed: true, description: 'Picks one of your games for you.' }]);
      lead.items = lead.items.concat([{ id: 'nav:games', kind: 'action', name: 'All Games', subtitle: 'Browse full library', kicker: 'Games', glyph: '\u25A6', color: '#26a69a', fixed: true, description: 'Every game in your library, on the Games tab.' }]);
      out.unshift(lead);
    }
    return out;
  }

  function state() {
    const items = { home: [], recent: [], games: [], apps: [], utilities: [], settings: [] };
    tiles.forEach((t, i) => { if (!t.hidden) items[sectionOf(t)].push(item(t, i)); });
    items.recent = ['t3', 't2', 't4'].map((id) => tiles.find((t) => t.id === id && !t.hidden)).filter(Boolean).map((t, i) => ({
      ...item(t, i + 1), id: 'recent:' + t.id, fixed: true, kicker: 'Recently played',
      subtitle: ['Played today', 'Played yesterday', 'Played 3 days ago'][i],
    }));
    items.utilities = [
      { id: 'action:syncgames', kind: 'action', name: 'Refresh games', subtitle: 'Steam, Epic, GOG', kicker: 'Utility', glyph: '↻', color: '#1a9fff' },
      { id: 'action:restorehidden', kind: 'action', name: 'Restore hidden items', subtitle: tiles.filter(t => t.hidden).length + ' hidden', kicker: 'Utility', glyph: '↺', color: '#69aeff' },
      { id: 'action:scanfolder', kind: 'action', name: 'Scan folder', subtitle: 'Local drive or folder', kicker: 'Utility', glyph: '+', color: '#2de2a6' },
      { id: 'action:import', kind: 'action', name: 'Import games', subtitle: 'Steam, Epic, GOG, RetroArch', description: 'Finds games installed through Steam, the Epic Games Launcher and GOG, and games in your RetroArch playlists, and lets you pick which to add.', kicker: 'Utility', glyph: 'S', color: '#1a9fff' },
      { id: 'action:pick', kind: 'action', name: 'What should I play?', subtitle: 'Let GameNow choose', description: "Picks one of your games for you, leaning towards ones you haven't played in a while.", kicker: 'Utility', glyph: '\u2684', color: '#7e57c2' },
      { id: 'action:stats', kind: 'action', name: 'Play time', subtitle: '9 h this week', description: 'How long you have played this week, your most-played games and your longest recent session.', kicker: 'Utility', glyph: '\u25F7', color: '#ff7043' },
      { id: 'action:add', kind: 'action', name: 'Add game', subtitle: 'Steam, non-Steam or shortcut', description: 'Add a Steam or non-Steam game, program, or website.', kicker: 'Utility', glyph: '+', color: '#2de2a6' },
      { id: 'action:art', kind: 'action', name: 'Refresh artwork', subtitle: 'From SteamGridDB', kicker: 'Utility', glyph: '▦', color: '#3a7bd5' },
      { id: 'action:captures', kind: 'action', name: 'Captures', subtitle: 'Screenshots and clips', kicker: 'Utility', glyph: '📷', color: '#8e24aa' },
      { id: 'action:storage', kind: 'action', name: 'Storage', subtitle: 'Drives and space', kicker: 'Utility', glyph: '▤', color: '#607d8b' },
    ];
    items.settings = [
      { id: 'action:size', kind: 'action', name: 'Tile size', subtitle: titleCase(look.tileSize), description: 'Switch between large and small tiles.', kicker: 'Setting', glyph: 'Aa', color: '#c77dff' },
      { id: 'action:update', kind: 'action', name: 'Update GameNow', subtitle: 'Update available', badge: 'New', description: 'Checks GitHub for a newer build.', kicker: 'Setting', glyph: 'UP', color: '#4caf50' },
      { id: 'action:sgdb', kind: 'action', name: 'SteamGridDB', subtitle: 'Not set up', badge: 'Set up', description: 'Artwork.', kicker: 'Setting', glyph: 'SG', color: '#3a7bd5' },
      { id: 'action:edgeweb', kind: 'action', name: 'Websites in Edge', subtitle: 'Off', toggle: false, description: 'Opens website tiles in Microsoft Edge, each with its own sign-in.', kicker: 'Setting', glyph: 'e', color: '#0078d4' },
      { id: 'action:youtubetv', kind: 'action', name: 'YouTube', subtitle: ytState.player === 'vacuumtube' ? (ytState.pathOk ? 'VacuumTube' : 'VacuumTube (not set up)') : ytState.player === 'website' ? 'Website' : 'TV interface', description: 'Choose how YouTube opens: TV interface in Microsoft Edge, the regular website inside GameNow, or an optional local VacuumTube install.', kicker: 'Setting', glyph: 'TV', color: '#ff0033' },
      { id: 'action:mouse', kind: 'action', name: 'Controller as mouse', subtitle: mouse.stick === 'right' ? 'Right stick · ' + MOUSE.speed[mouse.speed] : 'Left stick · ' + MOUSE.speed[mouse.speed], description: 'How the controller drives the mouse in apps set to Mouse.', kicker: 'Setting', glyph: '\u2316', color: '#26a69a',
        mouse: Object.keys(MOUSE).map((key) => ({ key, label: MOUSE_LABELS[key], value: MOUSE[key][mouse[key]] })) },
      { id: 'action:clock', kind: 'action', name: 'Clock', subtitle: clockSummary(), description: 'How the clock looks: 12 or 24 hour, the day and date, and a larger size.', kicker: 'Setting', glyph: '\u25D4', color: '#26c6da',
        clock: Object.keys(CLOCK).map((key) => ({ key, label: CLOCK_LABELS[key], value: CLOCK[key][clock[key]] })) },
      { id: 'action:plex', kind: 'action', name: 'Plex', subtitle: plexLinked ? 'Linked · Living Room' : 'Not linked', description: 'Shows your Plex Continue Watching on Home.', kicker: 'Setting', glyph: '\u25B6', color: '#e5a00d' },
      { id: 'action:remote', kind: 'action', name: 'Phone remote', subtitle: 'Off', description: 'Use your phone as a remote.', kicker: 'Setting', glyph: '\u260E', color: '#29b6f6' },
      { id: 'action:menukey', kind: 'action', name: 'Quick menu buttons', subtitle: 'View + LB + RB', description: 'The controller buttons that open the quick menu.', kicker: 'Setting', glyph: 'G', color: '#107c10' },
      { id: 'action:sounds', kind: 'action', name: 'Sounds', subtitle: 'Off', toggle: false, description: 'Clicks.', kicker: 'Setting', glyph: 'S', color: '#f0b400' },
      { id: 'action:startup', kind: 'action', name: 'Start with Windows', subtitle: 'On', toggle: true, description: 'Launch GameNow when you sign in.', kicker: 'Setting', glyph: 'ON', color: '#ff7a3d' },
      { id: 'action:exit', kind: 'action', name: 'Exit GameNow', subtitle: 'Close the launcher', description: 'Closes GameNow.', kicker: 'Setting', glyph: 'X', color: '#ff4d6d' },
    ];
    const lookRows = [
      ['layout', 'Layout', LAYOUT_LABELS[look.layout], 'How Home looks: Classic tabs and rows, Orbit or Spines.'],
      ['lightres', 'Light on resources', onoff(look.lightRes), 'Turns off the heavier effects together.', look.lightRes],
      ['theme', 'Theme', themeLabels.get(look.theme), 'Preview and choose a theme.'],
      ['brand', 'Logo & Icon', brandSummary(), 'Choose the Obsidian logo lockup and icon style.'],
      ['accent', 'Accent colour', titleCase(look.accent), 'Choose the Prism palette.'],
      ['glow', 'Focus glow', titleCase(look.glow), 'Adjust the illuminated edge. The focus outline remains.'],
      ['bgintensity', 'Background intensity', titleCase(look.bgIntensity), 'Adjust the strength of background artwork.'],
      ['artfit', 'Artwork fit', titleCase(look.artFit), 'Fill the tile or show the whole cover without stretching.'],
      ['dynamicbg', 'Dynamic background', onoff(look.dynamicBg), 'Show selected artwork in the background.', look.dynamicBg],
      ['textsize', 'Text size', titleCase(look.textSize), 'Change the size of interface text.'],
      ['contrast', 'High contrast', onoff(look.highContrast), 'Use high contrast surfaces and focus.', look.highContrast],
      ['motion', 'Reduce motion', onoff(look.reduceMotion), 'Disable animated transitions.', look.reduceMotion],
      ['swapab', 'Swap A and B', onoff(look.swapAB), 'Swap the controller select and back labels.', look.swapAB],
    ];
    items.settings.unshift(...lookRows.map(([id, name, subtitle, description, toggle]) => ({ id: 'action:' + id, kind: 'action', name, subtitle, description, kicker: 'Setting', color: '#69aeff', ...(typeof toggle === 'boolean' ? { toggle } : {}) })));
    return {
      shelves: shelves(items),
      podcasts: PODCASTS,
      sections: [
        { id: 'home', title: 'Home' }, { id: 'games', title: 'Games' }, { id: 'apps', title: 'Apps' },
        { id: 'utilities', title: 'Utilities' }, { id: 'settings', title: 'Settings' },
      ],
      items,
      ...look,
      clock: { ...clock },
      brand: { ...brand },
      preview: true,
      running: query.get('running') ? (items.games[0] || {}).id || null : null,
      build: { dev: false, number: 142, commit: 'b2d7d26', time: '2026-12-12T15:40:00Z' },
      recall: true,
      recallLabel: 'Ctrl+Alt+G: bring GameNow back',
      sounds: true,
      dimMinutes: 10,
      intro: 'no',   // the intro video plays once in a new browser profile, then not again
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

  // Inert sample podcasts: drawn artwork, one missing picture (fallback) and one broken
  // picture address (also fallback). Nothing is fetched or played in the preview.
  const podArt = (a, b) => 'data:image/svg+xml,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400">` +
    `<rect width="400" height="400" fill="${b}"/><circle cx="200" cy="170" r="90" fill="${a}"/><rect x="60" y="300" width="280" height="36" rx="18" fill="${a}" opacity=".7"/></svg>`);
  const PODCASTS = { id: 'podcasts', title: 'Podcasts', items: [
    { id: 'pod:e1', kind: 'podcast', name: 'The Long Save Point', show: 'Checkpoint Radio', subtitle: 'Checkpoint Radio · 24 min left', kicker: 'Continue listening', icon: podArt('#ffb347', '#3a1d5c'), fullArt: true, color: '#f43e37', progress: 0.42, fixed: true, description: 'Sample episode for the preview.' },
    { id: 'pod:e2', kind: 'podcast', name: 'Speedrun Science', show: 'Frame Perfect', subtitle: 'Frame Perfect · 48 min', kicker: 'New episode', icon: null, fullArt: false, color: '#f43e37', progress: 0, fixed: true, description: 'Sample episode without artwork: the initials fallback.' },
    { id: 'pod:e3', kind: 'podcast', name: 'Couch Co-op Stories', show: 'Signal & Noise', subtitle: 'Signal & Noise · 1 h 5 min', kicker: 'New episode', icon: 'missing-art.jpg', fullArt: true, color: '#f43e37', progress: 0, fixed: true, description: 'Sample episode whose picture fails to load: the same fallback.' },
    { id: 'action:podcasts-shows', kind: 'action', name: 'All podcasts', subtitle: '3 podcasts', kicker: 'Podcasts', color: '#f43e37', fixed: true, description: 'Browse every podcast you follow.' },
    { id: 'action:podcasts-setup', kind: 'action', name: 'Podcast list', subtitle: 'Import or remove', kicker: 'Podcasts', color: '#f43e37', fixed: true, description: 'Import an OPML export.' },
  ] };

  const ok = (v) => Promise.resolve(v);
  let prismVolume=10, prismMuted=false;
  const ytState = { player: 'edge_tv', pathOk: false, detected: true };
  const ytPayload = (extra) => ({
    open: 'youtubeplayer',
    player: ytState.player,
    pathStatus: ytState.pathOk ? 'ok' : 'unset',
    reason: ytState.pathOk ? 'ok' : 'unset',
    exeName: ytState.pathOk ? 'VacuumTube.exe' : '',
    detected: ytState.detected,
    refresh: false,
    ...(extra || {}),
  });
  // Folder tree sample (services/folderpick.py): every folder holds a few more.
  const mockTree = {
    paths: [],
    add(path, name, parent) { this.paths.push(path); return { id: this.paths.length - 1, name, parent }; },
    open() {
      this.paths = [];
      const roots = ['C:', 'D:', 'G:'].map((d) => this.add(d + '\\', d, -1));
      const kids = this.list(2).nodes;
      roots[2].open = true; roots[2].loaded = true;
      return { token: 'sample', nodes: roots.concat(kids), focus: 2 };
    },
    list(id) {
      const base = this.paths[id] || 'G:\\';
      const names = base.length < 4 ? ['Games', 'Emulators', 'Installers'] : ['Castlevania', 'Hades', 'Hollow Knight', 'Stardew Valley'];
      return { token: 'sample', parent: id, more: false,
        nodes: base.split('\\').length > 3 ? [] : names.map((n) => this.add(base.replace(/\\$/, '') + '\\' + n, n, id)) };
    },
    path(id) { return this.paths[id] || ''; },
  };
  window.pywebview = {
    api: {
      state: () => ok(state()),
      activate: (id) => {
        if (id === 'action:folders-open') return ok({ refresh: false, folders: mockTree.open() });
        if (id.startsWith('action:folders-list:')) return ok({ refresh: false, folders: mockTree.list(Number(id.split(':').pop())) });
        if (id.startsWith('action:folders-pick:')) return ok({ refresh: false, path: mockTree.path(Number(id.split(':').pop())) });
        if (id === 'action:gamedrive') return ok({ message: 'Folder lists open on G:' });
        if (id === 'action:youtubetv') return ok(ytPayload());
        if (id.startsWith('action:youtube-player:')) {
          const mode = id.slice('action:youtube-player:'.length);
          if (['edge_tv', 'website', 'vacuumtube'].includes(mode)) ytState.player = mode;
          return ok(ytPayload({ refresh: true }));
        }
        if (id === 'action:youtube-vacuumtube-browse' || id === 'action:youtube-vacuumtube-detect') {
          ytState.pathOk = true;
          ytState.player = 'vacuumtube';
          return ok(ytPayload({ refresh: true, message: 'VacuumTube saved.' }));
        }
        if (id === 'action:youtube-open-browser' || id.startsWith('action:youtube-open-browser:')) {
          return ok({ message: 'YouTube website preview.', refresh: false });
        }
        if (id === 'action:youtube-recovery-dismiss' || id.startsWith('action:youtube-recovery-dismiss:')) {
          return ok({ refresh: false });
        }
        if (id.startsWith('pod:')) return ok({ message: 'Sample episode: playback is not available in the preview.', refresh: false });
        if (id === 'action:podcasts-shows') return ok({ open: 'podcasts', view: 'shows', title: 'All podcasts', items: [
          { id: 'pods:f1', kind: 'podshow', name: 'Checkpoint Radio', subtitle: '12 episodes', icon: PODCASTS.items[0].icon },
          { id: 'pods:f2', kind: 'podshow', name: 'Frame Perfect', subtitle: '30 episodes', icon: null },
          { id: 'pods:f3', kind: 'podshow', name: 'Signal & Noise', subtitle: "Couldn't load", icon: 'missing-art.jpg' }] });
        if (id.startsWith('pods:')) return ok({ open: 'podcasts', view: 'episodes', title: 'Checkpoint Radio', items: PODCASTS.items.slice(0, 3) });
        if (id === 'action:podcasts-setup') return ok({ open: 'podsetup', feeds: 3, files: [{ n: 0, name: 'podcasts.opml', folder: 'Downloads', when: 'Today' }] });
        if (id === 'action:accent') { look.accent = cycle(["prism","ocean","violet","ember","jade"], look.accent); return ok({ refresh: true }); }
        if (id === 'action:glow') { look.glow = cycle(["balanced","soft","vivid","off"], look.glow); return ok({ refresh: true }); }
        if (id === 'action:bgintensity') { look.bgIntensity = cycle(["normal","subtle","vivid"], look.bgIntensity); return ok({ refresh: true }); }
        if (id === 'action:artfit') { look.artFit = cycle(["fill","fit"], look.artFit); return ok({ refresh: true }); }
        if (id === 'action:layout') { look.layout = cycle(['classic', 'orbit', 'spines'], look.layout); return ok({ message: 'Layout: ' + LAYOUT_LABELS[look.layout] }); }
        if (id.startsWith('action:layout-input:')) return ok({ refresh: false });
        if (id.startsWith('action:cover-sample:')) return ok({ refresh: false, cover: null });   // preview art is already a data URI
        if (id === 'action:controlcentre') { if (window.ov) window.ov.open(); return ok({ refresh: false }); }
        if (id === 'action:theme') return ok({ open: 'theme', refresh: false,
          themes: Array.from(themeLabels, ([id, label]) => ({ id, label })) });
        if (id.startsWith('action:theme-apply:')) {
          const theme = id.slice('action:theme-apply:'.length);
          if (!themeLabels.has(theme)) return ok({ ok: false, message: 'Unknown theme.', refresh: false });
          look.theme = theme;
          return ok({ ok: true, refresh: false });
        }
        if (id === 'action:brand') return ok({
          open: 'brand',
          refresh: false,
          brand: {
            logo: Array.from(brandLogoLabels, ([k, label]) => ({ id: k, label })),
            icon: Array.from(brandIconLabels, ([k, label]) => ({ id: k, label })),
          },
        });
        if (id.startsWith('action:brand-apply:')) {
          const rest = id.slice('action:brand-apply:'.length);
          const sep = rest.indexOf(':');
          const logo = sep >= 0 ? rest.slice(0, sep) : '';
          const icon = sep >= 0 ? rest.slice(sep + 1) : '';
          if (!brandLogoLabels.has(logo) || !brandIconLabels.has(icon)) {
            return ok({ ok: false, message: 'Unknown logo or icon choice.', refresh: false });
          }
          brand.logo = logo;
          brand.icon = icon;
          return ok({ ok: true, brand: { ...brand }, refresh: false });
        }
        if (id === 'action:size') { look.tileSize = cycle(['large', 'small'], look.tileSize); return ok({ refresh: true }); }
        if (id === 'action:textsize') { look.textSize = cycle(['normal', 'large', 'larger'], look.textSize); return ok({ refresh: true }); }
        if (id === 'action:lightres') {
          // Mirrors gamenow/lightres.py for the look settings the preview has.
          const LIGHT = { reduceMotion: true, dynamicBg: false, glow: 'off' };
          if (!look.lightRes) { lightWas = Object.fromEntries(Object.keys(LIGHT).map((k) => [k, look[k]])); Object.assign(look, LIGHT); }
          else Object.keys(LIGHT).forEach((k) => { if (k in lightWas && look[k] === LIGHT[k]) look[k] = lightWas[k]; });
          look.lightRes = !look.lightRes;
          return ok({ refresh: true });
        }
        const toggles = { 'action:dynamicbg': 'dynamicBg', 'action:contrast': 'highContrast', 'action:motion': 'reduceMotion', 'action:swapab': 'swapAB' };
        if (Object.prototype.hasOwnProperty.call(toggles, id)) { const key = toggles[id]; look[key] = !look[key]; return ok({ refresh: true }); }
        if (id === 'action:menukey') {
          setTimeout(() => window.gn.captured({ live: 'View' }), 600);
          setTimeout(() => window.gn.captured({ live: 'View + Menu' }), 900);
          return ok({ open: 'capture', label: 'View + LB + RB', refresh: false });
        }
        if (id === 'action:add') return ok({ open: 'add', refresh: false });
        if (id === 'action:mouse') return ok({ open: 'mouse', refresh: false });
        if (id === 'action:clock') return ok({ open: 'clock', refresh: false });
        if (id === 'action:restorehidden') return ok({ refresh: false, confirm: { title: 'Restore hidden items?', text: 'Show all hidden games and apps again.', yes: 'Restore', then: 'action:restorehidden-confirm' } });
        if (id === 'action:restorehidden-confirm') { tiles.forEach(t => { t.hidden = false; }); return ok({ message: 'Hidden items restored.' }); }
        if (id === 'action:scanfolder') return ok({ open: 'scanfolder', refresh: false });
        if (id === 'action:import') return ok({ open: 'import', refresh: false });
        if (id === 'action:pick') return ok({ open: 'pick', refresh: false });
        if (id === 'action:remote' || id === 'action:remote-on') return ok({ open: 'remote', on: true, refresh: false, address: '192.168.1.23:47800', url: 'http://192.168.1.23:47800/#k=sample', qr: REMOTE_QR });
        if (id === 'action:remote-off') return ok({ open: 'remote', on: false, refresh: false });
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
        if (id.startsWith('action:clock-')) {
          const [key, dir] = id.slice('action:clock-'.length).split(':');
          if (!CLOCK[key]) return ok({ message: 'Unknown setting.', refresh: false });
          const values = Object.keys(CLOCK[key]);
          const i = values.indexOf(String(clock[key]));
          clock[key] = values[(i + (dir === 'back' ? values.length - 1 : 1)) % values.length];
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
      menu_state: () => ok({items:[{id:'output',label:'Sound output',cycle:true,value:'Desktop Speakers (sample)'},{id:'volume',label:'Volume',slider:true,level:prismVolume,muted:prismMuted},{id:'media',label:'Media',children:['prev','playpause','next'].map(arg=>({id:'media',arg,label:arg}))},{id:'screenshot',label:'Screenshot'},{id:'captures',label:'Captures'},{id:'resolution',label:'Resolution',cycle:true,value:'1920 × 1080'},{id:'refresh',label:'Refresh rate',cycle:true,value:'60 Hz'},{id:'hdr',label:'HDR',value:'On'},{id:'connections',label:'Network',children:[{id:'open-page',arg:'wifi',label:'Wi-Fi networks'},{id:'open-page',arg:'bluetooth',label:'Bluetooth'}]},{id:'power',label:'Power',children:['sleep','restart','shutdown','lock'].map(id=>({id,label:id,confirm:'Simulate '+id+'?'}))},{id:'exit',label:'Exit GameNow',confirm:'Exit GameNow and close its windows?'}],status:{network:'ethernet',perf:{cpu:2,gpu:1,ram:46}},look}),
      menu_action: (id,arg) => { if(id==='dismiss'){window.ov.close();return ok({});} if(id==='volume'){if(arg==='mute')prismMuted=!prismMuted;else prismVolume=Math.max(0,Math.min(100,prismVolume+(arg==='up'?5:-5)));return ok({volume:{level:prismVolume,muted:prismMuted}});}return ok(id==='status'?{status:{network:'ethernet',perf:{cpu:2,gpu:1,ram:46}}}:{message:'Simulated: '+id+' '+(arg||'')});},
      status: () => ok({ pads: [{ slot: 1, battery: 'medium' }, { slot: 2, battery: 'wired' }], network: 'wifi', ssid: 'Living Room 5G', signal: 82 }),
      item_action: (id, action) => {
        const t = tiles.find((x) => x.id === id.replace(/^recent:/, ''));
        if (!t) return ok({ ok: false, message: 'That item no longer exists.', refresh: true });
        const cycle = (list, v) => list[(list.indexOf(v) + 1) % list.length];
        if (action === 'hide') { t.hidden = true; return ok({ ok: true, message: t.name + ' hidden.', refresh: true }); }
        if (action.startsWith('art:')) {
          const parts = action.split(':');
          const op = parts[1];
          const labels = { grid: 'Games cover', wide: 'Home card', hero: 'Hero backdrop' };
          if (op === 'list' && parts.length === 3) {
            const slot = parts[2];
            const custom = customArtChoices.get(t.id) || {};
            return ok({ ok: true, tileId: t.id, tileName: t.customName || t.name, slot, token: `mock-${t.id}-${slot}`, custom: Boolean(custom[slot]), items: mockArtList(t, slot) });
          }
          if (op === 'pick' && parts.length === 4) {
            const [, , token, rawIdx] = parts;
            const slot = token.split('-').pop();
            const list = mockArtList(t, slot);
            const chosen = list[Number(rawIdx)];
            if (!chosen) return ok({ ok: false, message: 'Invalid artwork selection.' });
            const custom = { ...(customArtChoices.get(t.id) || {}), [slot]: chosen.thumb };
            customArtChoices.set(t.id, custom);
            return ok({ ok: true, message: `Updated ${labels[slot] || 'Artwork'} for ${t.customName || t.name}.`, refresh: true });
          }
          if (op === 'reset' && parts.length === 3) {
            const slot = parts[2];
            const custom = { ...(customArtChoices.get(t.id) || {}) };
            delete custom[slot];
            customArtChoices.set(t.id, custom);
            return ok({ ok: true, message: `Reset ${labels[slot] || 'Artwork'} for ${t.customName || t.name}.`, refresh: true });
          }
          return ok({ ok: false, message: 'Unknown artwork option.' });
        }
        if (action === 'favorite') t.favorite = !(t.favorite === undefined ? t.id === 't2' : t.favorite);
        if (action === 'coop') t.coopChoice = { '': 'on', on: 'off', off: '' }[t.coopChoice || ''];
        if (action === 'category') t.category = cycle(['game', 'video', 'music', 'app'], categoryOf(t));
        if (action === 'padmode') t.padMode = cycle(['off', 'mouse', 'keys'], t.padMode || 'off');
        return ok({ ok: true, message: action === 'favorite' ? (t.favorite ? 'Added to favourites.' : 'Removed from favourites.') : '', refresh: true });
      },
      rename_item: (id, name) => {
        const t = tiles.find(x => x.id === id.replace(/^recent:/, ''));
        if (!t) return ok({ok:false, message:'That item no longer exists.', refresh:true});
        if (typeof name !== 'string' || !name.trim() || Array.from(name.trim()).length > 120 || /[\x00-\x1f\x7f-\x9f]/.test(name)) return ok({ok:false, message:'Enter a name between 1 and 120 characters, without line breaks.'});
        t.customName = name.trim() === t.name ? '' : name.trim();
        return ok({ok:true, message:'Name updated.', refresh:true});
      },
      remove: (id) => { const i = tiles.findIndex((t) => t.id === id.replace(/^recent:/, '')); if (i >= 0) tiles.splice(i, 1); return ok({ ok: true }); },
      move: (id, delta, neighborId) => {
        const i = tiles.findIndex((t) => t.id === id);
        if (neighborId != null) {
          const apps = tiles.filter(t => sectionOf(t) === 'apps' && !['video', 'music'].includes(categoryOf(t)));
          const at = apps.findIndex(t => t.id === id);
          const neighbor = apps[at + delta];
          if (at < 0 || ![-1, 1].includes(delta) || neighbor?.id !== neighborId) {
            return ok({ ok: false, message: 'App order changed. Try the move again.' });
          }
          const other = tiles.indexOf(neighbor);
          [tiles[i], tiles[other]] = [tiles[other], tiles[i]];
          return ok({ ok: true });
        }
        if (i < 0) return ok({ ok: false, message: 'That item no longer exists.' });
        const sec = sectionOf(tiles[i]);
        let j = i + delta;
        while (j >= 0 && j < tiles.length && sectionOf(tiles[j]) !== sec) j += delta;
        if (j >= 0 && j < tiles.length) [tiles[i], tiles[j]] = [tiles[j], tiles[i]];
        return ok({ ok: true });
      },
      add_tile: (kind, target, name, args) => {
        if (kind === 'nonsteam' && (!/\.exe$/i.test(target) || tiles.some(t => String(t.target || '').toLowerCase() === target.toLowerCase()))) {
          return ok({ ok: false, message: 'Choose an .exe that is not already in GameNow.' });
        }
        tiles.push({ id: 'n' + tiles.length, kind: kind === 'steam' ? 'steam' : 'program', name: name || 'New game', target,
          ...(kind === 'nonsteam' ? { category: 'game' } : {}) });
        return ok({ ok: true, message: 'Added ' + (name || 'New game') + '.' });
      },
      pick_exe: () => ok('C:\\Games\\Example\\Example.exe'),
      scan_folder: () => ok({ok: true, token:'sample', games: [{key:'local-example', name:'Example Game', source:'D:\\Games\\Example\\Game.exe', added: false}]}),
      import_folder_games: keys => { if (keys.includes('local-example') && !tiles.some(t => t.id === 'local-example')) tiles.push({id:'local-example', kind:'program', name:'Example Game', target:'D:\\Games\\Example\\Game.exe', category:'game'}); return ok({ok: true, message:'Local game added.'}); },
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
