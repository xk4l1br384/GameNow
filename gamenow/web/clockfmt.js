// The clock's words (D-84): the top bar, the dim screen and the screensaver all use this. Pure,
// no DOM, so it can be tested in Node. `prefs` is the "clock" setting from Python
// (clockprefs.py): { format: 'auto' | '12' | '24', date: 'off' | 'day' | 'date',
// size: 'normal' | 'large' }. Anything missing or unknown falls back to the default, which is
// the clock GameNow always had: the display language's hour style and no date.
(function (root) {
  const CHOICES = { format: ['auto', '12', '24'], date: ['off', 'day', 'date'], size: ['normal', 'large'] };
  const DEFAULTS = { format: 'auto', date: 'off', size: 'normal' };

  function prefs(p) {
    const out = { ...DEFAULTS };
    if (p && typeof p === 'object') {
      Object.keys(CHOICES).forEach((key) => { if (CHOICES[key].includes(p[key])) out[key] = p[key]; });
    }
    return out;
  }

  // locale is for tests; the page passes nothing and gets the display language.
  function timeText(now, p, locale) {
    const opts = { hour: 'numeric', minute: '2-digit' };
    const fmt = prefs(p).format;
    if (fmt === '12') opts.hour12 = true;
    else if (fmt === '24') { opts.hour = '2-digit'; opts.hourCycle = 'h23'; }
    return now.toLocaleTimeString(locale || [], opts);
  }

  function dateText(now, p, locale) {
    const date = prefs(p).date;
    if (date === 'day') return now.toLocaleDateString(locale || [], { weekday: 'short' });
    if (date === 'date') return now.toLocaleDateString(locale || [], { weekday: 'short', day: 'numeric', month: 'short' });
    return '';
  }

  function parts(now, p, locale) {
    return { time: timeText(now, p, locale), date: dateText(now, p, locale) };
  }

  const api = { CHOICES, DEFAULTS, prefs, timeText, dateText, parts };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_CLOCK = api;
})(typeof window !== 'undefined' ? window : globalThis);
