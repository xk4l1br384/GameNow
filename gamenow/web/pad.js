// Controller layer for websites opened from GameNow (YouTube Music and other website tiles).
// Injected by Python into the website window; Python then calls window.__gnPad(command, arg).
// Written for pages with strict security policies (YouTube): no eval, no innerHTML and no
// inline <style>, only DOM calls and element.style.
(function () {
  if (window.__gnPad) return;

  const FOCUSABLE = [
    'a[href]', 'button', 'input', 'select', 'textarea', 'summary',
    '[role="button"]', '[role="link"]', '[role="tab"]', '[role="menuitem"]',
    '[role="option"]', '[role="checkbox"]', '[role="slider"]',
    '[tabindex]:not([tabindex="-1"])',
  ].join(',');

  // Site-specific media controls first, then common fallbacks.
  const NEXT = ['ytmusic-player-bar .next-button', '.next-button', '.ytp-next-button',
    '[aria-label="Next"]', '[aria-label="Next song"]', '[aria-label="Next track"]'];
  const PREV = ['ytmusic-player-bar .previous-button', '.previous-button', '.ytp-prev-button',
    '[aria-label="Previous"]', '[aria-label="Previous song"]', '[aria-label="Previous track"]'];
  const PLAY = ['ytmusic-player-bar #play-pause-button', '#play-pause-button', '.ytp-play-button'];

  let current = null;

  // Focus ring: one fixed-position box drawn over the focused element.
  const ring = document.createElement('div');
  Object.assign(ring.style, {
    position: 'fixed', pointerEvents: 'none', zIndex: '2147483647', display: 'none',
    border: '3px solid #5ee7ff', borderRadius: '10px', boxSizing: 'border-box',
    boxShadow: '0 0 0 4px rgba(94, 231, 255, .35), 0 0 24px rgba(94, 231, 255, .45)',
    transition: 'left .08s, top .08s, width .08s, height .08s',
  });

  function attach(el) {
    if (!el.isConnected && document.body) document.body.appendChild(el);
  }

  function draw() {
    if (!current || !current.isConnected) { ring.style.display = 'none'; return; }
    const r = current.getBoundingClientRect();
    attach(ring);
    Object.assign(ring.style, {
      display: 'block', left: (r.left - 4) + 'px', top: (r.top - 4) + 'px',
      width: (r.width + 8) + 'px', height: (r.height + 8) + 'px',
    });
  }
  window.addEventListener('scroll', draw, { passive: true, capture: true });
  window.addEventListener('resize', draw, { passive: true });

  // Collect candidates, including inside open shadow roots (web components).
  function collect(root, out) {
    root.querySelectorAll(FOCUSABLE).forEach((el) => out.push(el));
    root.querySelectorAll('*').forEach((el) => { if (el.shadowRoot) collect(el.shadowRoot, out); });
    return out;
  }

  function usable(el) {
    if (el.disabled || el === ring) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 6 || r.height < 6) return false;
    // Allow one screen beyond the viewport vertically so up/down can scroll to new content.
    if (r.right < 0 || r.left > innerWidth || r.bottom < -innerHeight || r.top > 2 * innerHeight) return false;
    const s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity || '1') > 0.05;
  }

  function candidates() {
    return collect(document, []).filter(usable);
  }

  function focus(el) {
    current = el;
    try { el.focus({ preventScroll: true }); } catch (e) { /* not focusable, ring still shows */ }
    el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    draw();
  }

  function centre(r) { return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }

  function firstOnScreen(list) {
    // Top-left-most element that is actually on screen.
    const onScreen = list.filter((el) => {
      const r = el.getBoundingClientRect();
      return r.top >= 0 && r.bottom <= innerHeight;
    });
    const pool = onScreen.length ? onScreen : list;
    pool.sort((a, b) => {
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
      return (ra.top - rb.top) || (ra.left - rb.left);
    });
    return pool[0];
  }

  function move(dir) {
    const list = candidates();
    if (!list.length) return scroll(dir === 'up' ? -0.6 * innerHeight : dir === 'down' ? 0.6 * innerHeight : 0);
    if (!current || !current.isConnected || !usable(current)) return focus(firstOnScreen(list));

    const a = current.getBoundingClientRect();
    const ca = centre(a);
    let best = null;
    let bestScore = Infinity;
    for (const el of list) {
      if (el === current || el.contains(current) || current.contains(el)) continue;
      const r = el.getBoundingClientRect();
      const c = centre(r);
      const dx = c.x - ca.x;
      const dy = c.y - ca.y;
      let along;
      let across;
      if (dir === 'right') { if (r.left < a.right - 4 && dx <= 8) continue; along = dx; across = dy; }
      else if (dir === 'left') { if (r.right > a.left + 4 && dx >= -8) continue; along = -dx; across = dy; }
      else if (dir === 'down') { if (r.top < a.bottom - 4 && dy <= 8) continue; along = dy; across = dx; }
      else { if (r.bottom > a.top + 4 && dy >= -8) continue; along = -dy; across = dx; }
      const score = along + 2.5 * Math.abs(across);
      if (score < bestScore) { bestScore = score; best = el; }
    }
    if (best) return focus(best);
    // Nothing further that way: scroll the page so more content comes into reach.
    if (dir === 'up' || dir === 'down') scroll((dir === 'up' ? -0.6 : 0.6) * innerHeight);
  }

  function scroll(dy) {
    const el = document.scrollingElement || document.documentElement;
    el.scrollBy({ top: dy, behavior: 'auto' });
    draw();
  }

  function clickFirst(selectors) {
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el) { el.click(); return true; }
    }
    return false;
  }

  function playPause() {
    if (clickFirst(PLAY)) return;
    const media = document.querySelector('video, audio');
    if (media) { if (media.paused) media.play(); else media.pause(); }
  }

  function select() {
    if (!current || !current.isConnected) {
      const list = candidates();
      if (list.length) focus(firstOnScreen(list));
      return;
    }
    const tag = current.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || current.isContentEditable) {
      current.focus();
      return;
    }
    current.click();
    setTimeout(draw, 250);  // layout may change after the click
  }

  // A short help card the first time the layer starts on a page.
  function showHelp() {
    const card = document.createElement('div');
    card.textContent = 'D-pad: move   A: select   B: back   Start: play/pause   LB/RB: previous/next   ' +
      'Left stick: scroll   View: return to GameNow';
    Object.assign(card.style, {
      position: 'fixed', left: '50%', bottom: '4vh', transform: 'translateX(-50%)',
      zIndex: '2147483647', pointerEvents: 'none', padding: '14px 22px', borderRadius: '14px',
      background: 'rgba(8, 10, 18, .88)', color: '#fff', font: '600 18px "Segoe UI", sans-serif',
      boxShadow: '0 10px 30px rgba(0,0,0,.5)', transition: 'opacity .6s', whiteSpace: 'pre',
    });
    attach(card);
    setTimeout(() => { card.style.opacity = '0'; }, 5000);
    setTimeout(() => { card.remove(); }, 5800);
  }

  window.__gnPad = function (command, arg) {
    try {
      if (command === 'up' || command === 'down' || command === 'left' || command === 'right') move(command);
      else if (command === 'select') select();
      else if (command === 'back') { if (history.length > 1) history.back(); }
      else if (command === 'playpause') playPause();
      else if (command === 'next') clickFirst(NEXT);
      else if (command === 'previous') clickFirst(PREV);
      else if (command === 'scroll') scroll(Number(arg) || 0);
      else if (command === 'help') showHelp();
    } catch (e) {
      // Never let a page quirk break the controller layer.
    }
    return true;
  };
})();
