// The controller folder tree (Scan folder, Add game > Scan a folder). Pure logic, no DOM, so it
// can be tested in Node. Python lists the folders and numbers them; the page only ever sends
// those numbers back (D-37, D-81).
//
// State: { token, nodes: { id: { id, name, parent, depth, open, loaded, loading, more } },
//          kids: { parentId: [ids] }, roots: [ids], focus }
// Inputs: up, down (move) · lt, rt (page) · right (open, or into the open folder)
//   · left (close, or up to the parent) · a (choose) · y (type a path) · b (back)
// reduce() returns { state, effect }: effect is null, { type: 'load', id }, { type: 'pick', id },
//   { type: 'type' } or { type: 'back' }.
(function (root) {
  const PAGE = 8;

  function withNodes(st, nodes) {
    const all = { ...st.nodes };
    const kids = { ...st.kids };
    for (const n of nodes) {
      const parent = all[n.parent];
      all[n.id] = { id: n.id, name: String(n.name), parent: n.parent, depth: parent ? parent.depth + 1 : 0,
        open: Boolean(n.open), loaded: Boolean(n.loaded), loading: false, more: Boolean(n.more) };
      const key = String(n.parent);
      kids[key] = (kids[key] || []).concat([n.id]);
    }
    return { ...st, nodes: all, kids };
  }

  function create(payload) {
    const p = payload || {};
    let st = { token: p.token || '', nodes: {}, kids: {}, focus: 0 };
    st = withNodes(st, p.nodes || []);
    st.roots = st.kids['-1'] || [];
    st.focus = st.nodes[p.focus] ? p.focus : (st.roots[0] ?? 0);
    return st;
  }

  // Every row on screen, in order. Folder rows can take focus; note rows (opening, empty,
  // more not shown) can't.
  function rows(st) {
    const out = [];
    const walk = (ids) => {
      for (const id of ids) {
        const n = st.nodes[id];
        out.push({ kind: 'folder', id, name: n.name, depth: n.depth, open: n.open, leaf: n.loaded && !(st.kids[id] || []).length });
        if (!n.open) continue;
        if (n.loading) { out.push({ kind: 'loading', depth: n.depth + 1 }); continue; }
        const kids = st.kids[id] || [];
        walk(kids);
        if (n.loaded && !kids.length && !n.more) out.push({ kind: 'empty', depth: n.depth + 1 });
        if (n.more) out.push({ kind: 'more', depth: n.depth + 1 });
      }
    };
    walk(st.roots || []);
    return out;
  }

  const folderIds = (st) => rows(st).filter((r) => r.kind === 'folder').map((r) => r.id);

  function set(st, id, change) {
    return { ...st, nodes: { ...st.nodes, [id]: { ...st.nodes[id], ...change } } };
  }

  function move(st, step) {
    const ids = folderIds(st);
    const at = Math.max(0, ids.indexOf(st.focus));
    return { ...st, focus: ids[Math.max(0, Math.min(ids.length - 1, at + step))] };
  }

  function reduce(st, input) {
    const n = st.nodes[st.focus];
    if (!n) return { state: st, effect: input === 'b' ? { type: 'back' } : null };
    switch (input) {
      case 'up': return { state: move(st, -1), effect: null };
      case 'down': return { state: move(st, 1), effect: null };
      case 'lt': return { state: move(st, -PAGE), effect: null };
      case 'rt': return { state: move(st, PAGE), effect: null };
      case 'right': {
        const kids = st.kids[n.id] || [];
        if (n.open) return { state: kids.length ? { ...st, focus: kids[0] } : st, effect: null };
        if (n.loaded) return { state: kids.length ? set(st, n.id, { open: true }) : st, effect: null };
        if (n.loading) return { state: set(st, n.id, { open: true }), effect: null };
        return { state: set(st, n.id, { open: true, loading: true }), effect: { type: 'load', id: n.id } };
      }
      case 'left':
        if (n.open) return { state: set(st, n.id, { open: false }), effect: null };
        return { state: st.nodes[n.parent] ? { ...st, focus: n.parent } : st, effect: null };
      case 'a': return { state: st, effect: { type: 'pick', id: n.id } };
      case 'y': return { state: st, effect: { type: 'type' } };
      case 'b': return { state: st, effect: { type: 'back' } };
      default: return { state: st, effect: null };
    }
  }

  // Python's answer to a 'load' effect. A folder closed while it was opening stays closed.
  function loaded(st, parent, nodes, more) {
    const n = st.nodes[parent];
    if (!n || n.loaded) return st;
    const next = withNodes(st, (nodes || []).map((c) => ({ ...c, parent })));
    return set(next, parent, { loaded: true, loading: false, more: Boolean(more) });
  }

  function failed(st, id) {
    return st.nodes[id] ? set(st, id, { open: false, loading: false }) : st;
  }

  // Names from the drive down to `id`, for the line above the list.
  function trail(st, id) {
    const names = [];
    for (let n = st.nodes[id]; n; n = st.nodes[n.parent]) names.unshift(n.name);
    return names;
  }

  const api = { PAGE, create, rows, reduce, loaded, failed, trail };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_TREE = api;
})(typeof window !== 'undefined' ? window : globalThis);
