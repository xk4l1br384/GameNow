/* Obsidian Orbit: the field's rules, with no page in them, so they are tested in node (D-85).
 * orbit.js draws with these. Every distance is in reference pixels: the field is drawn for a
 * 1920 x 1080 screen and scaled to the real one in one transform (see docs/design/orbit.md).
 *
 * The field is a circle. The middle is now: the nearer a game sits to the middle, the more
 * recently it was played. Round the circle the games go by hours played, A to Z, or cover
 * colour, or only the favourites show (the filters, D-88). A lens follows the left stick and
 * games near it swell.
 */
(function (root) {
  'use strict';

  const C = 460;          // centre of the 920 x 920 field
  const RMIN = 150;       // innermost ring (played moments ago)
  const RMAX = 420;       // outermost ring
  const ITW = 200, ITH = 300;   // a cover at full size (2:3)
  const BASE = 0.36;      // a cover's scale far from the lens, for up to ~25 games
  const MIN_GAP = 124;    // ideal distance between two covers' centres
  const FISH_D = 520, FISH_M = 2.6;   // the lens's reach and strength
  const NEVER_DAYS = 400; // a game never played sits on the outer ring
  const MAX_GAMES = 240;  // more than this and the field would be a carpet; see orbit.md
  // The filters LT and RT step through, in this order (D-88). Favourites shows only while at
  // least one game is a favourite; Most played is the default.
  const ARRANGEMENTS = ['played', 'az', 'favourites', 'colour'];
  const DEFAULT_ARRANGEMENT = 'played';
  const ARR_LABEL = { played: 'Most played', az: 'A to Z', favourites: 'Favourites', colour: 'Colour' };
  const ARR_SAY = {
    played: 'Round the circle by hours played', az: 'Round the circle from A to Z',
    favourites: 'Your favourites, by hours played', colour: 'Round the circle by cover colour',
  };
  const LEGEND_MS = 7000;   // the tip at the bottom left goes after this long on screen
  const DAY = 86400;
  const SPILL_IN = 110, SPILL_OUT = 450;   // how far a crowded ring may spill from RMIN..RMAX

  const ringR = (days) => RMIN + (RMAX - RMIN) * Math.min(1, Math.log1p(Math.max(0, days)) / Math.log1p(150));
  const polar = (r, deg) => { const a = deg * Math.PI / 180; return { x: r * Math.sin(a), y: -r * Math.cos(a) }; };
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

  // Days since a game was last played (lastPlayed in epoch seconds); null when never.
  function daysSince(lastPlayed, nowMs) {
    if (!lastPlayed || lastPlayed <= 0) return null;
    return Math.max(0, (nowMs / 1000 - lastPlayed) / DAY);
  }

  function lastText(days, running) {
    if (running) return 'Playing now';
    if (days === null || days === undefined) return 'Not played yet';
    const d = Math.floor(days);
    if (d < 1) return 'Played today';
    if (d < 2) return 'Played yesterday';
    if (d < 7) return `Played ${d} days ago`;
    if (d < 14) return 'Played last week';
    if (d < 30) return `Played ${Math.round(d / 7)} weeks ago`;
    if (d < 60) return 'Played last month';
    if (d < 365) return `Played ${Math.round(d / 30)} months ago`;
    return 'Played over a year ago';
  }

  function hexHue(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
    if (!m) return 210;
    const n = parseInt(m[1], 16);
    return rgbHue(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255) ?? 210;
  }
  function rgbHue(r, g, b) {
    const mx = Math.max(r, g, b), d = mx - Math.min(r, g, b);
    if (!d) return null;
    const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return (h * 60 + 360) % 360;
  }

  // The main colour of a cover from its pixels (RGBA bytes): the strongest band of saturated,
  // bright pixels. null when the cover is grey (it then keeps its tile colour).
  function hueFromPixels(px) {
    const bins = new Float64Array(36), sx = new Float64Array(36), sy = new Float64Array(36), rad = Math.PI / 180;
    for (let i = 0; i + 3 < px.length; i += 4) {
      if (px[i + 3] < 128) continue;
      const r = px[i] / 255, g = px[i + 1] / 255, b = px[i + 2] / 255;
      const h = rgbHue(r, g, b);
      if (h === null) continue;
      const mx = Math.max(r, g, b), d = mx - Math.min(r, g, b);
      const w = (d / mx) * mx * mx, k = Math.floor(h / 10) % 36;
      bins[k] += w; sx[k] += Math.cos(h * rad) * w; sy[k] += Math.sin(h * rad) * w;
    }
    let best = 0, bs = -1;
    for (let k = 0; k < 36; k++) {
      const s = bins[(k + 35) % 36] + bins[k] + bins[(k + 1) % 36];
      if (s > bs) { bs = s; best = k; }
    }
    if (bs < 6) return null;
    let X = 0, Y = 0;
    for (const o of [-1, 0, 1]) { const k = (best + o + 36) % 36; X += sx[k]; Y += sy[k]; }
    return (Math.atan2(Y, X) / rad + 360) % 360;
  }

  const COLOUR_NAMES = ['red', 'orange', 'yellow', 'green', 'teal', 'blue', 'purple', 'pink'];
  const colourName = (hue) => COLOUR_NAMES[Math.round(((hue + 15) % 360) / 45) % 8];

  // A to Z: "The " is skipped, digits and symbols come before A.
  function sortKey(name) {
    return String(name || '').toUpperCase().replace(/^THE\s+/, '').replace(/[^A-Z0-9]/g, '');
  }
  function letterIndex(name) {
    const c = sortKey(name).charCodeAt(0) - 65;
    return c >= 0 && c < 26 ? c : 0;
  }

  // Where round the circle each game goes (degrees, 0 = top, clockwise), by arrangement.
  function angles(games, arr) {
    const out = {};
    if (arr === 'az') {
      games.forEach((g) => {
        const n = sortKey(g.name), c0 = letterIndex(g.name), c1 = /[A-Z]/.test(n[1] || '') ? n.charCodeAt(1) - 65 : 0;
        out[g.id] = (c0 + 0.15 + c1 / 26 * 0.7) / 26 * 360;
      });
    } else if (arr === 'played' || arr === 'favourites') {
      [...games].sort((x, y) => (y.playSeconds || 0) - (x.playSeconds || 0) || sortKey(x.name).localeCompare(sortKey(y.name)))
        .forEach((g, i) => { out[g.id] = 6 + (games.length > 1 ? i / games.length : 0) * 336; });
    } else {
      games.forEach((g) => { out[g.id] = g.hue; });
    }
    return out;
  }

  // Spacing and resting size for a library of n games: covers shrink and pack closer as the
  // library grows, so a big library still fits on the table.
  function spacing(n) {
    const min = Math.max(36, Math.min(MIN_GAP, Math.sqrt(386000 / Math.max(1, n))));
    return { min, base: Math.min(BASE, Math.max(0.15, min / 330)) };
  }

  // Places: the ring from how recently each game was played, the angle from the arrangement,
  // then games nudged apart where two would overlap. The running game takes the middle.
  function layout(games, arr, runId, iterations = 200) {
    const ang = angles(games, arr), { min } = spacing(games.length);
    const P = games.map((g) => {
      if (runId && g.id === runId) return { x: 0, y: 0, fix: true, r0: 0 };
      const r0 = ringR(g.days === null || g.days === undefined ? NEVER_DAYS : g.days);
      return { ...polar(r0, ang[g.id]), r0 };
    });
    // Pull towards each game's ring for the first 60% of the passes, then only push apart, so a
    // crowded ring spills a little inwards or outwards instead of piling covers on each other.
    for (let k = 0; k < iterations; k++) {
      const pull = k < iterations * 0.6 ? 0.04 : 0;
      for (let i = 0; i < P.length; i++) {
        for (let j = i + 1; j < P.length; j++) {
          const A = P[i], B = P[j];
          let dx = B.x - A.x, dy = B.y - A.y, d = Math.hypot(dx, dy);
          if (d >= min) continue;
          if (d < 0.01) { dx = Math.cos(i + j); dy = Math.sin(i + j); d = 1; }
          const push = (min - d) / 2, ux = dx / d, uy = dy / d;
          if (!A.fix) { A.x -= ux * push * (B.fix ? 2 : 1); A.y -= uy * push * (B.fix ? 2 : 1); }
          if (!B.fix) { B.x += ux * push * (A.fix ? 2 : 1); B.y += uy * push * (A.fix ? 2 : 1); }
        }
      }
      for (const q of P) {
        if (q.fix) continue;
        const r = Math.hypot(q.x, q.y) || 1, nr = Math.max(SPILL_IN, Math.min(SPILL_OUT, r + (q.r0 - r) * pull));
        q.x *= nr / r; q.y *= nr / r;
      }
    }
    return P.map((q) => ({ x: q.x, y: q.y }));
  }

  // Where a cover is drawn, and how big, with the lens at L: a fisheye that pushes neighbours
  // aside, and a swell near the lens. Kept inside the TV's safe area.
  function placeOne(b, L, base) {
    const vx = b.x - L.x, vy = b.y - L.y, d = Math.hypot(vx, vy);
    let px = b.x, py = b.y;
    if (d > 0.01 && d < FISH_D) {
      const x = d / FISH_D, k = (FISH_M + 1) * x / (FISH_M * x + 1) * FISH_D / d;
      px = L.x + vx * k; py = L.y + vy * k;
    }
    const r = Math.hypot(px, py);
    if (r > 468) { px *= 468 / r; py *= 468 / r; }
    const near = Math.max(0, 1 - d / 300), s = base * (1 + (1 / base - 1) * Math.pow(near, 1.5));
    const hw = ITW * s / 2, hh = ITH * s / 2;
    px = Math.max(-490 + hw, Math.min(540 - hw, px));
    py = Math.max(-450 + hh, Math.min(470 - hh, py));
    return { x: px, y: py, s };
  }

  // The game under the lens; the current one keeps it unless another is clearly nearer.
  function pickNearest(points, lens, sel, hysteresis = 18) {
    if (!points.length) return -1;
    let best = sel >= 0 && sel < points.length ? sel : 0;
    let bd = dist(points[best], lens) - (best === sel ? hysteresis : 0);
    points.forEach((p, i) => { const d = dist(p, lens); if (d < bd) { bd = d; best = i; } });
    return best;
  }

  // D-pad: the nearest game in that direction (within about 70 degrees of it).
  const DIRS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
  function step(points, sel, dir) {
    const v0 = DIRS[dir], from = points[sel];
    if (!v0 || !from) return sel;
    let best = sel, bs = Infinity;
    points.forEach((p, i) => {
      if (i === sel) return;
      const vx = p.x - from.x, vy = p.y - from.y, d = Math.hypot(vx, vy);
      if (d < 1) return;
      const cos = (vx * v0[0] + vy * v0[1]) / d;
      if (cos < 0.34) return;
      const score = d * (1 + 2.2 * (1 - cos));
      if (score < bs) { bs = score; best = i; }
    });
    return best;
  }

  const centreMost = (points) => points.reduce((m, p, i) => (Math.hypot(p.x, p.y) < Math.hypot(points[m].x, points[m].y) ? i : m), 0);

  // Lens speed for a stick vector (px per second), with a curve that gives fine control.
  const lensSpeed = (mag) => 1150 * Math.pow(Math.min(1, mag), 1.6);

  // The filters on offer for these games: Favourites only when one of them is a favourite.
  function arrangements(games) {
    const fav = (games || []).some((g) => g && g.favorite);
    return ARRANGEMENTS.filter((a) => a !== 'favourites' || fav);
  }
  // A saved or current filter that can't apply (unknown, or Favourites with none) becomes Most played.
  function resolveArrangement(arr, games) {
    return arrangements(games).includes(arr) ? arr : DEFAULT_ARRANGEMENT;
  }
  // The games on the field for a filter: Favourites keeps only the favourites.
  function visibleGames(games, arr) {
    const list = games || [];
    return arr === 'favourites' ? list.filter((g) => g && g.favorite) : list;
  }
  // LT (dir -1) and RT (dir +1) go round the filters on offer.
  function nextArrangement(arr, dir, games) {
    const list = games === undefined ? ARRANGEMENTS : arrangements(games);
    const i = list.indexOf(arr);
    if (i < 0) return dir > 0 ? list[0] : list[list.length - 1];
    return list[(i + (dir > 0 ? 1 : list.length - 1)) % list.length];
  }

  // What a controller input does in Orbit (D-88), before the field sees it:
  //   'cc'        Start tapped with the dial closed: the Control Centre
  //   'dial'      Start held 2 s (or M on a keyboard) with the dial closed: open the dial
  //   'close'     Start tapped, or Start held / M, with the dial open: close the dial
  //   'tabs'      LB / RB with the dial closed: not Orbit's; the launcher switches tabs
  //   'arr-prev' / 'arr-next'   LT / RT with the dial closed: the previous / next filter
  //   'dial-input'  anything else while the dial is open
  //   'field'     anything else: the field handles it
  function route(name, dialOpen) {
    if (dialOpen) {
      if (name === 'start' || name === 'start-hold') return 'close';
      return 'dial-input';
    }
    switch (name) {
      case 'start': return 'cc';
      case 'start-hold': return 'dial';
      case 'lb': case 'rb': return 'tabs';
      case 'lt': return 'arr-prev';
      case 'rt': return 'arr-next';
      default: return 'field';
    }
  }

  // --- the dial: eight directions that never move -------------------------------------------
  // Only things the launcher already does safely: sections, search, Wi-Fi and Bluetooth screens,
  // and the Control Centre (power, sound and closing a game keep their own confirmations there).
  function dialSlots(kind, ctx) {
    const s = new Array(8).fill(null), run = ctx && ctx.running;
    if (kind === 'main') {
      s[0] = { k: 'resume', t: 'Back to game', ic: 'play', n: run ? run.name : 'Nothing is running', dis: !run };
      s[1] = { k: 'search', t: 'Search', ic: 'search', n: 'Games, apps and settings' };
      s[2] = { k: 'section', id: 'media', t: 'Media & Apps', ic: 'media', n: 'Apps, videos and podcasts' };
      s[3] = { k: 'open', id: 'net', t: 'Wi-Fi and Bluetooth', ic: 'wifi', n: 'Networks and devices' };
      s[4] = { k: 'cc', t: 'Control Centre', ic: 'power', n: 'Power, sound, close a game' };
      s[5] = { k: 'section', id: 'settings', t: 'Settings', ic: 'gear', n: 'Layout, look and more' };
      s[6] = { k: 'section', id: 'utilities', t: 'Utilities', ic: 'tools', n: 'Add games, captures, storage' };
      s[7] = { k: 'section', id: 'games', t: 'All games', ic: 'grid', n: 'Sort and filter your library' };
    } else if (kind === 'net') {
      s[0] = { k: 'action', id: 'action:wifi', t: 'Wi-Fi', ic: 'wifi', n: 'Join a network' };
      s[4] = { k: 'action', id: 'action:bluetooth', t: 'Bluetooth', ic: 'bluetooth', n: 'Pair a controller or headset' };
    }
    return s;
  }
  const DIAL_PARENT = { net: 3 };
  const DIAL_TITLE = { main: '', net: 'Wi-Fi and Bluetooth' };
  function dialStart(kind, ctx) {
    if (kind !== 'main') return 0;
    return ctx && ctx.running ? 0 : 2;
  }
  // The wedge a stick vector points at (x right, y down), or -1 in the middle.
  function dialIndex(x, y, deadzone = 0.55) {
    if (Math.hypot(x, y) < deadzone) return -1;
    return Math.round(((Math.atan2(x, -y) * 180 / Math.PI) + 360) % 360 / 45) % 8;
  }
  // Left and right go round to the next filled wedge; up and down jump to the top and bottom.
  function dialMove(slots, i, dir) {
    if (dir === 'up') return slots[0] ? 0 : i;
    if (dir === 'down') return slots[4] ? 4 : i;
    if (dir !== 'left' && dir !== 'right') return i;
    let k = i;
    for (let n = 0; n < 8; n++) {
      k = (k + (dir === 'right' ? 1 : 7)) % 8;
      if (slots[k]) return k;
    }
    return i;
  }
  const RI = 142, RO = 360;
  function wedgePath(k) {
    const a0 = (k * 45 - 22.5 + 1.5) * Math.PI / 180, a1 = (k * 45 + 22.5 - 1.5) * Math.PI / 180;
    const P = (r, a) => `${(r * Math.sin(a)).toFixed(1)} ${(-r * Math.cos(a)).toFixed(1)}`;
    return `M${P(RO, a0)} A${RO} ${RO} 0 0 1 ${P(RO, a1)} L${P(RI, a1)} A${RI} ${RI} 0 0 0 ${P(RI, a0)}Z`;
  }

  const api = {
    C, RMIN, RMAX, ITW, ITH, BASE, MIN_GAP, NEVER_DAYS, MAX_GAMES, ARRANGEMENTS, DEFAULT_ARRANGEMENT,
    ARR_LABEL, ARR_SAY, LEGEND_MS, RI, RO,
    ringR, polar, dist, daysSince, lastText, hexHue, rgbHue, hueFromPixels, colourName, sortKey, letterIndex,
    angles, spacing, layout, placeOne, pickNearest, step, centreMost, lensSpeed,
    arrangements, resolveArrangement, visibleGames, nextArrangement, route,
    dialSlots, DIAL_PARENT, DIAL_TITLE, dialStart, dialIndex, dialMove, wedgePath,
  };
  root.GN_ORBIT_CORE = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
