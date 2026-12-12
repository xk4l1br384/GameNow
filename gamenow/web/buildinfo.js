// The build stamp under the GameNow logo (issue #32). Pure: no DOM access, so it is tested in
// Node. Input is state().build from Python (gamenow/buildmeta.py): { dev, number, commit, time },
// where a missing or malformed value is null. Nothing is made up here either: a missing part
// is left out, and the build time is shown in local time with the time zone named.
(function (root) {
  function stampTime(iso, locale, timeZone) {
    if (typeof iso !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(iso)) return '';
    const when = new Date(iso);
    if (Number.isNaN(when.getTime())) return '';
    const opts = { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' };
    if (timeZone) opts.timeZone = timeZone;
    try { return new Intl.DateTimeFormat(locale, opts).format(when); } catch (e) { return ''; }
  }

  // One line for under the logo, such as "Build 142 · Dec 12, 2026, 3:40 PM EST". One line keeps the
  // header at its existing height at 720p. Returns '' when there is nothing to show.
  function label(build, locale, timeZone) {
    if (!build || typeof build !== 'object') return '';
    const number = Number.isInteger(build.number) && build.number > 0 ? build.number : null;
    const commit = typeof build.commit === 'string' && /^[0-9a-f]{7}$/.test(build.commit) ? build.commit : null;
    const time = stampTime(build.time, locale, timeZone);
    const name = number ? `Build ${number}`
      : commit ? `Build ${commit}`
      : build.dev ? 'Development build'
      : 'Build details unavailable';
    return time ? `${name} · ${time}` : name;
  }

  // The commit, for the mouse tooltip only ("Commit b2d7d26"), or ''.
  function detail(build) {
    const commit = build && typeof build.commit === 'string' && /^[0-9a-f]{7}$/.test(build.commit) ? build.commit : null;
    return commit ? `Commit ${commit}` : '';
  }

  const api = { label, detail, stampTime };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_BUILD = api;
})(typeof window !== 'undefined' ? window : globalThis);
