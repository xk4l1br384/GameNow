/* Obsidian Brutalist brand logos and icon marks (D-89).
 * Pure SVG generators so Node tests and the browser share the exact same marks.
 * Four logo lockups (precision, plate, tokyo, compact) and four square icon marks
 * (ring, signal, archival, reticle) built around the 8-segment faceted Obsidian ring.
 */
(function (root) {
  'use strict';

  const LOGO_IDS = ['precision', 'plate', 'tokyo', 'compact'];
  const ICON_IDS = ['ring', 'signal', 'archival', 'reticle'];
  const LOGO_LABELS = {
    precision: 'Precision',
    plate: 'Plate',
    tokyo: 'Tokyo Masthead',
    compact: 'Compact',
  };
  const ICON_LABELS = {
    ring: 'Obsidian Ring',
    signal: 'Signal Plate',
    archival: 'Archival Core',
    reticle: 'Target Reticle',
  };
  const DEFAULTS = { logo: 'precision', icon: 'ring' };

  function normalize(prefs) {
    const p = prefs && typeof prefs === 'object' ? prefs : {};
    return {
      logo: LOGO_IDS.includes(p.logo) ? p.logo : DEFAULTS.logo,
      icon: ICON_IDS.includes(p.icon) ? p.icon : DEFAULTS.icon,
    };
  }

  // Build the signature 8-segment faceted Obsidian ring centered at (cx, cy) with outer radius r.
  // Each shard spans 45 degrees with crisp radial slits on the 4 cardinal and 4 diagonal axes,
  // gently scalloped outer bevels, and an 8-point star void in the center.
  function shardPath(cx, cy, r, k) {
    const gap = 3.2;
    const a0 = (k * 45 + gap) * Math.PI / 180;
    const a1 = ((k + 1) * 45 - gap) * Math.PI / 180;
    const am = ((k + 0.5) * 45) * Math.PI / 180;
    const rOut = r;
    const rMidOut = r * 0.82;
    const rTipIn = r * 0.65;
    const rMidIn = r * 0.49;
    const pt = (ang, rad) => `${(cx + Math.sin(ang) * rad).toFixed(2)},${(cy - Math.cos(ang) * rad).toFixed(2)}`;
    return `M${pt(a0, rOut)} Q${pt(am, rMidOut)} ${pt(a1, rOut)} L${pt(a1, rTipIn)} L${pt(am, rMidIn)} L${pt(a0, rTipIn)}Z`;
  }

  function ringPaths(cx, cy, r, opts) {
    const fill = (opts && opts.fill) || 'var(--ob-red, #E63322)';
    const accentIndex = opts && typeof opts.accentIndex === 'number' ? opts.accentIndex : -1;
    const accentFill = (opts && opts.accentFill) || 'var(--ob-red, #E63322)';
    let out = '';
    for (let k = 0; k < 8; k++) {
      const f = k === accentIndex ? accentFill : fill;
      out += `<path d="${shardPath(cx, cy, r, k)}" fill="${f}"/>`;
    }
    return out;
  }

  // Square app/badge icon (viewBox 0 0 100 100), faithful to the four 4e icon plates.
  function iconSvg(iconId, opts) {
    const id = ICON_IDS.includes(iconId) ? iconId : DEFAULTS.icon;
    const cls = (opts && opts.className) ? ` class="${opts.className}"` : '';
    const red = (opts && opts.raw) ? '#E63322' : 'var(--ob-red, #E63322)';
    const ink = (opts && opts.raw) ? '#121315' : 'var(--ob-dark, #121315)';
    const paper = (opts && opts.raw) ? '#EFECE2' : 'var(--ob-cream, #EFECE2)';
    let inner = '';
    if (id === 'signal') {
      inner = `<rect x="2" y="2" width="96" height="96" fill="${red}"/>` +
        ringPaths(50, 50, 34, { fill: ink });
    } else if (id === 'archival') {
      inner = `<rect x="2" y="2" width="96" height="96" fill="${paper}"/>` +
        ringPaths(50, 50, 34, { fill: ink }) +
        `<polygon points="50,43.5 56.5,50 50,56.5 43.5,50" fill="${red}"/>`;
    } else if (id === 'reticle') {
      inner = `<rect x="2" y="2" width="96" height="96" fill="${ink}"/>` +
        `<path d="M8,22 V8 H22 M78,8 H92 V22 M92,78 V92 H78 M22,92 H8 V78" fill="none" stroke="${paper}" stroke-width="2.6" stroke-linecap="square"/>` +
        `<path d="M13,22 V13 H22 M78,13 H87 V22 M87,78 V87 H78 M22,87 H13 V78" fill="none" stroke="${paper}" stroke-width="1.6" stroke-linecap="square" opacity="0.8"/>` +
        ringPaths(50, 50, 33, { fill: paper, accentIndex: 0, accentFill: red });
    } else {
      inner = `<rect x="2" y="2" width="96" height="96" fill="${ink}" stroke="${paper}" stroke-width="2.4"/>` +
        ringPaths(50, 50, 34, { fill: red });
    }
    return `<svg${cls} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" aria-hidden="true">${inner}</svg>`;
  }

  // Horizontal Obsidian brutalist wordmark lockup (precision, plate, tokyo, compact).
  function logoSvg(logoId, opts) {
    const id = LOGO_IDS.includes(logoId) ? logoId : DEFAULTS.logo;
    const cls = (opts && opts.className) ? ` class="${opts.className}"` : '';
    const red = 'var(--ob-red, #E63322)';
    const ink = 'var(--ob-ink, #EFECE2)';
    const dark = 'var(--ob-dark, #121315)';
    const rule = 'var(--ob-rule, rgba(239,236,226,0.72))';
    const font = 'var(--ob-font, "Bahnschrift", "DIN Condensed", "Arial Narrow", "Segoe UI", sans-serif)';
    if (id === 'plate') {
      return `<svg${cls} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 88" aria-hidden="true">` +
        `<rect x="3" y="3" width="354" height="82" fill="${dark}" stroke="${ink}" stroke-width="4"/>` +
        `<rect x="5" y="5" width="80" height="78" fill="${red}"/>` +
        `<line x1="86" y1="3" x2="86" y2="85" stroke="${ink}" stroke-width="3.2"/>` +
        ringPaths(45, 44, 29, { fill: dark }) +
        `<text x="223" y="61" text-anchor="middle" fill="${ink}" font-family='${font}' font-weight="800" font-size="52" letter-spacing="2.5">OBSIDIAN</text>` +
        `</svg>`;
    }
    if (id === 'tokyo') {
      return `<svg${cls} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 112" aria-hidden="true">` +
        ringPaths(36, 36, 31, { fill: red }) +
        `<text x="74" y="62" fill="${ink}" font-family='${font}' font-weight="900" font-size="72" letter-spacing="1.5">BSIDIAN</text>` +
        `<rect x="5" y="76" width="350" height="31" fill="${red}"/>` +
        `<text x="180" y="99" text-anchor="middle" fill="${dark}" font-family='"Yu Gothic UI", "Meiryo", "Noto Sans JP", sans-serif' font-weight="800" font-size="22" letter-spacing="12">オブシディアン</text>` +
        `</svg>`;
    }
    if (id === 'compact') {
      return `<svg${cls} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 340 76" aria-hidden="true">` +
        ringPaths(36, 38, 30, { fill: red }) +
        `<text x="74" y="62" fill="${ink}" font-family='${font}' font-weight="900" font-size="68" letter-spacing="1.5">BSIDIAN</text>` +
        `</svg>`;
    }
    // precision (4a dark / 4c archival light)
    return `<svg${cls} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 96" aria-hidden="true">` +
      ringPaths(36, 36, 31, { fill: red }) +
      `<text x="74" y="62" fill="${ink}" font-family='${font}' font-weight="900" font-size="72" letter-spacing="1.5">BSIDIAN</text>` +
      `<rect x="5" y="76" width="11" height="11" fill="${red}"/>` +
      `<line x1="23" y1="81.5" x2="354" y2="81.5" stroke="${rule}" stroke-width="2"/>` +
      `<path d="M337,76 V87 M345,76 V87 M353,76 V87" stroke="${rule}" stroke-width="1.8"/>` +
      `</svg>`;
  }

  function faviconUri(iconId) {
    return 'data:image/svg+xml,' + encodeURIComponent(iconSvg(iconId, { raw: true }));
  }

  function apply(prefs, doc) {
    const d = doc || (typeof document !== 'undefined' ? document : null);
    if (!d) return;
    const p = normalize(prefs);
    const body = d.body;
    if (body) {
      body.dataset.brandLogo = p.logo;
      body.dataset.brandIcon = p.icon;
    }
    const lockup = logoSvg(p.logo, { className: 'ob-logo-svg' });
    const icon = iconSvg(p.icon, { className: 'ob-icon-svg' });
    d.querySelectorAll('.brand, .o-brand, .sp-brand').forEach((el) => {
      el.setAttribute('aria-label', 'Obsidian');
      el.dataset.brandStyle = p.logo;
      el.innerHTML = `<span class="ob-lockup ob-lockup-${p.logo}">${lockup}</span>`;
    });
    const boot = d.querySelector('.boot-logo');
    if (boot) {
      boot.setAttribute('aria-label', 'Obsidian');
      boot.innerHTML = `<span class="ob-boot-icon">${icon}</span><span class="ob-boot-lockup ob-lockup-${p.logo}">${lockup}</span>`;
    }
    if (d.head) {
      let link = d.head.querySelector('link[rel="icon"]');
      if (!link) {
        link = d.createElement('link');
        link.rel = 'icon';
        d.head.appendChild(link);
      }
      link.type = 'image/svg+xml';
      link.href = faviconUri(p.icon);
    }
  }

  const api = {
    LOGO_IDS, ICON_IDS, LOGO_LABELS, ICON_LABELS, DEFAULTS,
    normalize, iconSvg, logoSvg, faviconUri, apply,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.GN_BRAND = api;
})(typeof window !== 'undefined' ? window : globalThis);
