// "What should I play?": picks a game at random, leaning towards ones you have not touched in a
// while and ones you have never launched. Pure logic, no DOM, so it can be tested in Node.
//
// Each game is weighed:
//   never played: x3 · days since last played: x(1 + days/15, up to 60 days) · played in the
//   last two days: x0.3 · favourite: x1.5
// Filters: 'any', 'short' (sessions usually under 45 minutes), 'stale' (not played for two
// weeks, or never), 'coop' (couch co-op games, once they are marked).
(function (root) {
  const DAY = 86400;
  const SHORT_SESSION = 45 * 60;
  const FILTERS = [
    { id: 'any', label: 'Anything' },
    { id: 'short', label: 'Something short' },
    { id: 'stale', label: "Haven't played lately" },
    { id: 'coop', label: 'Couch co-op' },
  ];

  function neverPlayed(it) {
    return !it.lastPlayed && !it.playCount && !(it.playSeconds > 0);
  }

  function daysSince(it, now) {
    return it.lastPlayed ? Math.max(0, (now - it.lastPlayed) / DAY) : Infinity;
  }

  function weight(it, now) {
    let w = 1;
    if (neverPlayed(it)) w *= 3;
    else {
      const days = daysSince(it, now);
      w *= 1 + Math.min(days, 60) / 15;
      if (days < 2) w *= 0.3;
    }
    if (it.favorite) w *= 1.5;
    return w;
  }

  function matches(it, filter, now) {
    if (filter === 'short') return it.avgSession > 0 && it.avgSession <= SHORT_SESSION;
    if (filter === 'stale') return daysSince(it, now) >= 14;
    if (filter === 'coop') return Boolean(it.coop);
    return true;
  }

  // Games that can be picked: tiles on the Games shelf (not Steam Big Picture itself).
  function candidates(itemsBySection, filter, now) {
    return ((itemsBySection && itemsBySection.games) || [])
      .filter((it) => it.kind === 'tile' && it.id !== 'bigpicture' && it.category !== 'app')
      .filter((it) => it.installationMissing !== true && matches(it, filter || 'any', now));
  }

  // The filters worth offering: those with at least one game.
  function filters(itemsBySection, now) {
    return FILTERS.filter((f) => f.id === 'any' || candidates(itemsBySection, f.id, now).length > 0);
  }

  // One game, by weight. `random` returns 0 <= x < 1. `avoid` (an id) is skipped when
  // anything else is possible, so "again" never repeats the last pick.
  function pick(list, now, random, avoid) {
    const pool = list.length > 1 ? list.filter((it) => it.id !== avoid) : list;
    if (!pool.length) return null;
    const weights = pool.map((it) => weight(it, now));
    let r = (random || Math.random)() * weights.reduce((a, b) => a + b, 0);
    for (let i = 0; i < pool.length; i++) {
      r -= weights[i];
      if (r < 0) return pool[i];
    }
    return pool[pool.length - 1];
  }

  // Why this one, in a few words, under the result.
  function reason(it, now) {
    if (neverPlayed(it)) return 'You have never played it';
    const days = daysSince(it, now);
    if (days >= 30) return `Last played ${Math.floor(days / 30)} month${days >= 60 ? 's' : ''} ago`;
    if (days >= 2) return `Last played ${Math.floor(days)} days ago`;
    if (it.favorite) return 'One of your favourites';
    return 'Back for more';
  }

  const api = { FILTERS, weight, candidates, filters, pick, reason, SHORT_SESSION };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_PICK = api;
})(typeof window !== 'undefined' ? window : globalThis);
