// What the start screen shows, decided before Python answers (D-92). Pure: no DOM access, so it
// is tested in Node. The page keeps two answers from its last run in local storage:
//   gn.boot   state().boot:  { mode: 'intro' | 'video' | 'off', video?: file URL of boot.mp4 }
//   gn.intro  state().intro: 'first' | 'always' | 'no'
// The bundled Obsidian intro (intro.mp4) plays unless the last run said 'no'. Nothing stored
// means a first start, or a build from before the intro, and both play it once. When the intro
// does not play, or cannot, the Startup animation decides as before ("normal").
(function (root) {
  const INTRO_SRC = 'intro.mp4';
  const MODES = ['intro', 'video', 'off'];

  function parse(raw) {
    if (raw === null || raw === undefined || raw === '') return null;
    try { return JSON.parse(raw); } catch (e) { return undefined; }   // undefined: present but damaged
  }

  // rawBoot, rawIntro: the stored strings (localStorage.getItem), or null.
  // Returns { intro: bool, normal: 'intro' | 'video' | 'off', video: '' or the boot.mp4 URL }.
  function plan(rawBoot, rawIntro) {
    const boot = parse(rawBoot);
    const mode = boot && MODES.includes(boot.mode) ? boot.mode : 'intro';
    const video = mode === 'video' && boot && typeof boot.video === 'string' ? boot.video : '';
    const normal = mode === 'video' && !video ? 'off' : mode;
    const intro = parse(rawIntro);
    const playIntro = intro === null || intro === 'first' || intro === 'always';
    return { intro: playIntro, normal, video };
  }

  // What to store after the intro has played, so a quick quit before the next refresh does not
  // play it again. 'always' stays; anything else becomes 'no'.
  function afterPlayed(current) {
    return current === 'always' ? 'always' : 'no';
  }

  const api = { plan, afterPlayed, INTRO_SRC };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_BOOTPLAN = api;
})(typeof window !== 'undefined' ? window : globalThis);
