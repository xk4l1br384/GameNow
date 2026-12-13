// Universal search: ranks GameNow's items for a typed query. Pure logic, no DOM, so it can be
// tested in Node.
//
// An item matches when every word of the query matches something about it: its name (word
// starts, initials such as "nd" for Neon Drift, or letters in order), its shelf ("music"), where
// it comes from ("steam"), or its subtitle. Name matches rank above the rest; ties go to the
// item played most, then alphabetical order.
(function (root) {
  const CATEGORY_WORDS = {
    game: 'game games', video: 'movies tv video videos films shows', music: 'music songs audio',
    app: 'app apps program programs', system: 'system',
  };
  const SECTION_LABELS = { games: 'Games', apps: 'Media & Apps', utilities: 'Utilities', settings: 'Settings' };
  const SECTIONS = ['games', 'apps', 'utilities', 'settings'];

  function normalize(text) {
    return String(text || '').normalize('NFD').replace(/[̀-ͯ]/g, '')
      .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  }

  function words(text) {
    const n = normalize(text);
    return n ? n.split(' ') : [];
  }

  function inOrder(needle, hay) {
    let i = 0;
    for (const ch of hay) if (ch === needle[i]) i += 1;
    return i === needle.length;
  }

  // How well one query word matches one item (0: not at all).
  function tokenScore(token, it) {
    const name = normalize(it.name);
    const nameWords = name.split(' ');
    if (name === token) return 1000;
    if (name.startsWith(token)) return 800;
    if (nameWords.some((w) => w.startsWith(token))) return 600;
    const initials = nameWords.map((w) => w[0]).join('');
    if (token.length >= 2 && initials.startsWith(token)) return 500;
    if (name.includes(token)) return 400;
    const extra = words([it.category && CATEGORY_WORDS[it.category], it.provider, it.kicker,
      it.section && SECTION_LABELS[it.section]].join(' '));
    if (extra.some((w) => w.startsWith(token))) return 200;
    if (words(it.subtitle).some((w) => w.startsWith(token))) return 150;
    if (token.length >= 3 && inOrder(token, name.replace(/ /g, ''))) return 100;
    return 0;
  }

  function score(it, query) {
    const tokens = words(query);
    if (!tokens.length) return 0;
    // Games and apps come before Utilities and Settings cards on an equal match.
    let total = it.section === 'games' || it.section === 'apps' ? 50 : 0;
    for (const t of tokens) {
      const s = tokenScore(t, it);
      if (!s) return 0;
      total += s;
    }
    return total;
  }

  // Every searchable item once, tagged with its section. Recent shortcuts point at the same
  // items, so they are left out.
  function collect(itemsBySection) {
    const seen = new Set();
    const out = [];
    for (const section of SECTIONS) {
      for (const it of (itemsBySection && itemsBySection[section]) || []) {
        if (!it || !it.id || seen.has(it.id) || String(it.id).startsWith('recent:')) continue;
        seen.add(it.id);
        out.push({ ...it, section });
      }
    }
    return out;
  }

  function search(items, query, limit) {
    const max = limit || 30;
    return items.map((it) => ({ it, s: score(it, query) }))
      .filter((r) => r.s > 0)
      .sort((a, b) => b.s - a.s || (b.it.playCount || 0) - (a.it.playCount || 0)
        || normalize(a.it.name).localeCompare(normalize(b.it.name)))
      .slice(0, max)
      .map((r) => r.it);
  }

  // Shown before anything is typed: recently played first, then favourites.
  function suggestions(itemsBySection, limit) {
    const all = collect(itemsBySection);
    const byId = new Map(all.map((it) => [it.id, it]));
    const out = [];
    for (const r of (itemsBySection && itemsBySection.recent) || []) {
      const it = byId.get(String(r.id).replace(/^recent:/, ''));
      if (it && !out.includes(it)) out.push(it);
    }
    for (const it of all) if (it.favorite && !out.includes(it)) out.push(it);
    return out.slice(0, limit || 8);
  }

  const api = { normalize, score, collect, search, suggestions, SECTION_LABELS };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_SEARCH = api;
})(typeof window !== 'undefined' ? window : globalThis);
