/* Home layouts (D-85). Classic is app.js's own tabs and rows; every other layout is a file
 * that registers itself here and draws on its own full-screen layer while it is showing.
 *
 * Adding a layout (Spines, say):
 *   1. gamenow/layouts.py: add its id to LAYOUTS and a label to LABELS (Settings > Layout).
 *   2. web/<id>.js and web/<id>.css: call GN_LAYOUTS.register({ id, ... }) as below.
 *   3. Load both in index.html and preview.html, before app.js, and add the files to the
 *      self-test list in web_app.py.
 * app.js does the rest: it shows the layout when Settings says so and the player is on one of
 * the sections it takes, routes controller input to it first, and gives it `api` below.
 *
 * A layout is an object:
 *   id          'orbit'
 *   takes       (sectionId) => boolean   which of app.js's sections it stands in for
 *   mount       (host, api)              once, the first time it shows; host is its layer
 *   show        (data)                   it is (still) on screen; data is the latest state
 *   hide        ()                       it is off screen
 *   onInput     (name) => boolean        a controller or keyboard input; true = handled
 *   onStick     (x, y)                   optional: the left stick, -1..1, y down; asking for
 *                                        it (analog: true) stops the stick stepping focus
 *   wantsStart  true                     optional: Start comes to onInput('start') instead of
 *                                        opening the Control Centre
 *   restored    (id)                     optional: back from a game that was started here
 *
 * api (from app.js): data(), activate(id, name), options(item), search(), section(id),
 *   controlCentre(), favourite(id), coverSample(id) => Promise<dataUri|null>, sound(kind),
 *   toast(text), glyph(button) => html, badge(button) => html (A/B swap aware),
 *   label(button) => plain text for a button (start = menu, ls = left stick; A/B swap aware),
 *   playTime(seconds) => text, setInputMode(on), esc(text).
 */
(function (root) {
  'use strict';

  const registry = new Map();

  function register(def) {
    if (!def || typeof def.id !== 'string' || !def.id || def.id === 'classic') {
      throw new Error('a layout needs an id other than "classic"');
    }
    for (const fn of ['takes', 'mount', 'show', 'hide', 'onInput']) {
      if (typeof def[fn] !== 'function') throw new Error(`layout ${def.id}: ${fn} is missing`);
    }
    registry.set(def.id, def);
    return def;
  }

  function get(id) { return registry.get(id) || null; }
  function ids() { return ['classic', ...registry.keys()]; }

  // Which layout (if any) draws the screen now. Pure, so it is tested in node.
  function active(layoutId, section, blocked) {
    if (blocked) return null;
    const def = get(layoutId);
    return def && def.takes(section) ? def : null;
  }

  // Whether the page should have the analog stick and Start: a layout is showing and nothing
  // sits over it (a dialog, the launch screen, the Control Centre).
  function wantsInput(def, overlaid) {
    return Boolean(def && !overlaid && (def.analog || def.wantsStart));
  }

  const api = { register, get, ids, active, wantsInput };
  root.GN_LAYOUTS = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
