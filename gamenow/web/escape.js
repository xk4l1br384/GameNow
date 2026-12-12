// The Escape key on the launcher page (issue #28): tap and let go to open the Control Centre,
// hold for three seconds to exit GameNow. Pure logic, no DOM or timers, so it can be tested in
// Node. app.js feeds it key presses, releases, focus loss and a clock tick, and acts on what it
// returns: 'menu' (open the Control Centre) or 'exit' (the normal Exit GameNow path).
//
// - A tap acts when the key is let go, never on the press.
// - Keyboard auto-repeat is ignored: only the first press of a hold counts.
// - A hold acts once, as soon as it reaches HOLD_MS; letting go afterwards does nothing.
// - Losing focus (or anything else that interrupts) cancels an unfinished hold silently.
(function (root) {
  const HOLD_MS = 3000;
  // The "keep holding" bar shows only after this, so an ordinary tap doesn't flash it.
  const HINT_MS = 400;

  const initial = () => ({ down: false, since: 0, done: false });

  // A keydown. `repeat` is the browser's auto-repeat flag.
  function press(s, now, repeat) {
    if (repeat || s.down) return { state: s, action: null };
    return { state: { down: true, since: now, done: false }, action: null };
  }

  // Called on a timer while the key is down.
  function tick(s, now) {
    if (!s.down || s.done || now - s.since < HOLD_MS) return { state: s, action: null };
    return { state: { ...s, done: true }, action: 'exit' };
  }

  // A keyup. A release that arrives after the threshold, before the timer saw it, still
  // counts as a completed hold (once).
  function release(s, now) {
    if (!s.down) return { state: s, action: null };
    if (s.done) return { state: initial(), action: null };
    return { state: initial(), action: now - s.since >= HOLD_MS ? 'exit' : 'menu' };
  }

  // Focus loss, a dialog opening, a launch starting: forget the press without acting.
  const cancel = () => initial();

  // 0..1 for the on-screen bar, or null while it should stay hidden.
  function progress(s, now) {
    if (!s.down || s.done) return null;
    const held = now - s.since;
    if (held < HINT_MS) return null;
    return Math.min(1, held / HOLD_MS);
  }

  const api = { HOLD_MS, HINT_MS, initial, press, tick, release, cancel, progress };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_ESCAPE = api;
})(typeof window !== 'undefined' ? window : globalThis);
