// On-screen keyboard for GameNow's own text boxes. Pure logic, no DOM, so it can be tested in Node.
//
// State: { value, layer: 'letters' | 'symbols', shift: 'off' | 'once' | 'lock', row, col, unit, max }
//   row/col: the focused key; unit: the column position (0-10) kept while moving up and down
//   through wide keys, so going up from Space lands above where you came from.
// Inputs: up, down, left, right (move, wrapping) · a (press the focused key) · x (delete)
//   · y (space) · lt (shift) · rt (jump to Done) · b (cancel)
// reduce() returns { state, result } where result is null, { type: 'done', value } or { type: 'cancel' }.
(function (root) {
  const WIDTH = 10;   // every row is 10 units wide
  const chars = (s) => Array.from(s).map((k) => ({ k, w: 1 }));
  const BOTTOM = [
    { k: 'shift', w: 1 }, { k: 'sym', w: 1 }, { k: 'space', w: 4 },
    { k: '.com', w: 1 }, { k: 'back', w: 1 }, { k: 'done', w: 2 },
  ];
  const LAYOUTS = {
    letters: [chars('1234567890'), chars('qwertyuiop'), chars('asdfghjkl-'), chars('zxcvbnm,./'), BOTTOM],
    symbols: [chars('1234567890'), chars('!@#$%^&*()'), chars('-_=+[]{};:'), chars('\'"?<>\\|~`:'), BOTTOM],
  };
  const LABELS = { shift: 'Shift', space: 'Space', back: 'Delete', done: 'Done' };

  function create(value, opts) {
    const o = opts || {};
    const st = { value: String(value || ''), layer: 'letters', shift: 'off', row: 1, col: 0, unit: 0.5, max: o.max || 200 };
    // Start capitalised for names, lower case for addresses and keys.
    if (o.capitalize && !st.value) st.shift = 'once';
    return st;
  }

  function rows(st) { return LAYOUTS[st.layer]; }

  function keyAt(st, row, col) {
    const r = rows(st)[row];
    return r ? r[col] : null;
  }

  function start(row, col) {
    let u = 0;
    for (let i = 0; i < col; i++) u += row[i].w;
    return u;
  }

  function colForUnit(row, unit) {
    let u = 0;
    for (let i = 0; i < row.length; i++) {
      if (unit < u + row[i].w) return i;
      u += row[i].w;
    }
    return row.length - 1;
  }

  function label(st, key) {
    if (key.k === 'sym') return st.layer === 'letters' ? '&123' : 'abc';
    if (LABELS[key.k]) return LABELS[key.k];
    return key.k.length === 1 && st.shift !== 'off' ? key.k.toUpperCase() : key.k;
  }

  function type(st, text) {
    const value = (st.value + text).slice(0, st.max);
    return { ...st, value, shift: st.shift === 'once' ? 'off' : st.shift };
  }

  function press(st, key) {
    switch (key.k) {
      case 'shift': return { state: { ...st, shift: { off: 'once', once: 'lock', lock: 'off' }[st.shift] }, result: null };
      case 'sym': return { state: { ...st, layer: st.layer === 'letters' ? 'symbols' : 'letters' }, result: null };
      case 'space': return { state: type(st, ' '), result: null };
      case 'back': return { state: { ...st, value: Array.from(st.value).slice(0, -1).join('') }, result: null };
      case 'done': return { state: st, result: { type: 'done', value: st.value } };
      case '.com': return { state: type(st, '.com'), result: null };
      default: return { state: type(st, st.shift !== 'off' ? key.k.toUpperCase() : key.k), result: null };
    }
  }

  function move(st, dRow, dCol) {
    const all = rows(st);
    if (dCol) {
      const row = all[st.row];
      const col = (st.col + dCol + row.length) % row.length;
      return { ...st, col, unit: start(row, col) + row[col].w / 2 };
    }
    const r = (st.row + dRow + all.length) % all.length;
    return { ...st, row: r, col: colForUnit(all[r], st.unit) };
  }

  function focusKey(st, k) {
    const all = rows(st);
    for (let r = 0; r < all.length; r++) {
      const c = all[r].findIndex((key) => key.k === k);
      if (c >= 0) return { ...st, row: r, col: c, unit: start(all[r], c) + all[r][c].w / 2 };
    }
    return st;
  }

  function reduce(st, input) {
    switch (input) {
      case 'up': return { state: move(st, -1, 0), result: null };
      case 'down': return { state: move(st, 1, 0), result: null };
      case 'left': return { state: move(st, 0, -1), result: null };
      case 'right': return { state: move(st, 0, 1), result: null };
      case 'a': return press(st, keyAt(st, st.row, st.col));
      case 'x': return press(st, { k: 'back' });
      case 'y': return press(st, { k: 'space' });
      case 'lt': return press(st, { k: 'shift' });
      case 'rt': return { state: focusKey(st, 'done'), result: null };
      case 'b': return { state: st, result: { type: 'cancel' } };
      default: return { state: st, result: null };
    }
  }

  const api = { WIDTH, LAYOUTS, create, reduce, keyAt, label, rows };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GN_OSK = api;
})(typeof window !== 'undefined' ? window : globalThis);
