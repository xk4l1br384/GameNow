// Auto-hide the mouse cursor in GameNow's UI until deliberate pointer activity,
// then hide it again after inactivity or immediately on controller input.
(function (root) {
  'use strict';

  const IDLE_MS = 2000;
  const MOVE_THRESHOLD = 4;

  function createCursorGuard(opts) {
    const cfg = opts || {};
    const idleMs = typeof cfg.idleMs === 'number' && cfg.idleMs > 0 ? cfg.idleMs : IDLE_MS;
    const threshold = typeof cfg.moveThreshold === 'number' && cfg.moveThreshold >= 0
      ? cfg.moveThreshold : MOVE_THRESHOLD;
    const setHidden = typeof cfg.setHidden === 'function' ? cfg.setHidden : () => {};
    const schedule = typeof cfg.setTimeout === 'function' ? cfg.setTimeout : setTimeout;
    const cancel = typeof cfg.clearTimeout === 'function' ? cfg.clearTimeout : clearTimeout;

    let hidden = cfg.startHidden !== false;
    let timer = null;
    let lastX = null;
    let lastY = null;

    setHidden(hidden);

    function clearTimer() {
      if (timer !== null) {
        cancel(timer);
        timer = null;
      }
    }

    function hide() {
      clearTimer();
      if (!hidden) {
        hidden = true;
        setHidden(true);
      }
    }

    function reveal() {
      clearTimer();
      if (hidden) {
        hidden = false;
        setHidden(false);
      }
      timer = schedule(() => {
        timer = null;
        if (!hidden) {
          hidden = true;
          setHidden(true);
        }
      }, idleMs);
    }

    function onPointerMove(x, y) {
      if (typeof x !== 'number' || typeof y !== 'number' || !Number.isFinite(x) || !Number.isFinite(y)) {
        return false;
      }
      // First coordinate establishes the baseline so initial/synthetic hover on load
      // or window restore never flashes a parked cursor.
      if (lastX === null || lastY === null) {
        lastX = x;
        lastY = y;
        return false;
      }
      if (Math.hypot(x - lastX, y - lastY) < threshold) {
        return false;
      }
      lastX = x;
      lastY = y;
      reveal();
      return true;
    }

    function onPointerDown(x, y) {
      if (typeof x === 'number' && typeof y === 'number' && Number.isFinite(x) && Number.isFinite(y)) {
        lastX = x;
        lastY = y;
      }
      reveal();
    }

    function onWheel() {
      reveal();
    }

    function onControllerInput() {
      hide();
    }

    function onRestore() {
      hide();
    }

    function destroy() {
      clearTimer();
    }

    return {
      hide,
      reveal,
      onPointerMove,
      onPointerDown,
      onWheel,
      onControllerInput,
      onRestore,
      isHidden: () => hidden,
      destroy,
    };
  }

  function attach(doc, opts) {
    const target = doc || (typeof document !== 'undefined' ? document : null);
    const guard = createCursorGuard({
      ...(opts || {}),
      setHidden: (isHidden) => {
        if (target && target.documentElement && target.documentElement.classList) {
          target.documentElement.classList.toggle('cursor-hidden', isHidden);
        }
      },
    });
    if (target && typeof target.addEventListener === 'function') {
      target.addEventListener('mousemove', (ev) => guard.onPointerMove(ev.clientX, ev.clientY), { passive: true });
      target.addEventListener('mousedown', (ev) => guard.onPointerDown(ev.clientX, ev.clientY), { passive: true });
      target.addEventListener('wheel', () => guard.onWheel(), { passive: true });
    }
    return guard;
  }

  const api = { IDLE_MS, MOVE_THRESHOLD, createCursorGuard, attach };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_CURSOR = api;
})(typeof window !== 'undefined' ? window : globalThis);
