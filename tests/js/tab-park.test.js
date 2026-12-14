// Tab switching keeps each tab's built cards (#35): leaving Games, Utilities, Home or Media parks
// the elements, and coming back puts the very same elements back instead of rebuilding them.
// These run the production functions from app.js against small stand-ins for the DOM.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const app = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
function slice(from, to) {
  const start = app.indexOf(from);
  const end = app.indexOf(to, start);
  assert.ok(start >= 0 && end > start, `${from} not found`);
  return app.slice(start, end);
}

// Just enough of an element: children that move between parents, dataset, style, classes, scroll.
class Node {
  constructor(name) { this.name = name; this.kids = []; this.parent = null; }
  get firstChild() { return this.kids[0] || null; }
  appendChild(node) {
    if (node instanceof Fragment) { [...node.kids].forEach((k) => this.appendChild(k)); return node; }
    if (node.parent) node.parent.kids.splice(node.parent.kids.indexOf(node), 1);
    node.parent = this;
    this.kids.push(node);
    return node;
  }
  set textContent(value) { this.kids.forEach((k) => { k.parent = null; }); this.kids = []; }
}
class Fragment extends Node {}
class Element extends Node {
  constructor(name) {
    super(name);
    this.dataset = {};
    const props = new Map();
    this.style = {
      getPropertyValue: (k) => props.get(k) || '',
      setProperty: (k, v) => props.set(k, v),
      removeProperty: (k) => props.delete(k),
    };
    const classes = new Set();
    this.classList = {
      add: (...c) => c.forEach((x) => classes.add(x)),
      remove: (...c) => c.forEach((x) => classes.delete(x)),
      contains: (c) => classes.has(c),
      toggle: (c, on) => { const want = on === undefined ? !classes.has(c) : Boolean(on); if (want) classes.add(c); else classes.delete(c); return want; },
    };
    this.scrollTop = 0;
    this.scrollLeft = 0;
  }
  // Reading layout here would be the forced reflow these changes remove.
  get offsetWidth() { throw new Error('layout read'); }
}

function context(extra = {}) {
  return vm.createContext({ document: { createDocumentFragment: () => new Fragment('fragment') }, ...extra });
}

test('a parked Games row comes back as the same cards, with its key, layout and scroll', () => {
  const ctx = context();
  vm.runInContext(slice('  let rowItems = null, rowKey = null;', '  function scrollLibraryCard('), ctx);
  const row = new Element('row');
  const cards = [new Element('card0'), new Element('card1'), new Element('card2')];
  cards.forEach((c) => row.appendChild(c));
  const items = [{ id: 'a' }, { id: 'b' }, { id: 'c' }];
  row.dataset.shelf = 'games';
  row.dataset.columns = '0';
  row.style.setProperty('--library-tail', '120px');
  vm.runInContext('rowKey = "games-key"; rowItems = items; rowScroll.top = 640;', Object.assign(ctx, { items }));

  ctx.parkRow(row);
  assert.equal(row.firstChild, null, 'the row is empty while another tab shows');
  assert.equal(row.dataset.shelf, '');
  assert.equal(row.style.getPropertyValue('--library-tail'), '');
  assert.equal(vm.runInContext('rowKey', ctx), null);
  assert.equal(vm.runInContext('rowScroll.top', ctx), 0);

  assert.equal(ctx.unparkRow(row, 'utilities'), false, 'nothing parked for Utilities yet');
  assert.equal(ctx.unparkRow(row, 'games'), true);
  assert.deepEqual(row.kids, cards, 'the very same card elements, in order');
  assert.equal(vm.runInContext('rowKey', ctx), 'games-key');
  assert.equal(vm.runInContext('rowItems', ctx), items);
  assert.equal(row.style.getPropertyValue('--library-tail'), '120px');
  assert.equal(row.scrollTop, 640);
  assert.equal(ctx.unparkRow(row, 'games'), false, 'a parked tab is used once');
});

test('a row that was never built is just emptied, not parked', () => {
  const ctx = context();
  vm.runInContext(slice('  let rowItems = null, rowKey = null;', '  function scrollLibraryCard('), ctx);
  const row = new Element('row');
  row.appendChild(new Element('stale'));
  row.dataset.shelf = 'games';
  ctx.parkRow(row);   // rowKey is null: nothing trustworthy to keep
  assert.equal(row.firstChild, null);
  assert.equal(ctx.unparkRow(row, 'games'), false);
});

test('Home and Media park their shelves and focus state separately', () => {
  const ctx = context();
  vm.runInContext(slice('  let shelvesKey = null, shelfData = null;', '  function renderShelves() {'), ctx);
  const box = new Element('shelves');
  const homeShelf = new Element('home-shelf');
  const rail = new Element('rail');
  const homeCard = new Element('home-card');
  box.appendChild(homeShelf);
  box.appendChild(rail);
  box.dataset.section = 'home';
  box.classList.add('has-rail');
  const homeData = [{ id: 'jump-back-in' }];
  Object.assign(ctx, { homeShelf, rail, homeCard, homeData });
  vm.runInContext(`shelvesKey = 'home-key'; shelfData = homeData; shelfElements = [homeShelf];
    activeShelf = homeShelf; focusedShelfCard = homeCard; shelfRail = rail; shelfNodes = [];`, ctx);

  ctx.parkShelves(box);
  assert.equal(box.firstChild, null);
  assert.equal(box.classList.contains('has-rail'), false);
  assert.equal(vm.runInContext('shelvesKey', ctx), null);
  assert.equal(vm.runInContext('focusedShelfCard', ctx), null);

  // Media is built fresh, then parked in turn.
  box.dataset.section = 'media';
  const mediaShelf = new Element('media-shelf');
  box.appendChild(mediaShelf);
  ctx.mediaShelf = mediaShelf;
  vm.runInContext("shelvesKey = 'media-key'; shelfElements = [mediaShelf]; activeShelf = mediaShelf;", ctx);
  ctx.parkShelves(box);

  assert.equal(ctx.unparkShelves(box, 'home'), true);
  assert.deepEqual(box.kids, [homeShelf, rail], 'Home gets its own elements back');
  assert.equal(box.classList.contains('has-rail'), true);
  assert.equal(vm.runInContext('shelvesKey', ctx), 'home-key');
  assert.equal(vm.runInContext('shelfData', ctx), homeData);
  assert.equal(vm.runInContext('activeShelf', ctx), homeShelf);
  assert.equal(vm.runInContext('focusedShelfCard', ctx), homeCard);
  assert.equal(vm.runInContext('parkedShelves.has("media")', ctx), true, 'Media stays parked');
});

test('entrance animations replay without reading layout', () => {
  const ctx = context();
  vm.runInContext(slice('  function restartEntrance(', '  let heroKey = null;'), ctx);
  const hero = new Element('hero');
  ctx.restartEntrance(hero, true);           // would throw on an offsetWidth read
  assert.equal(hero.classList.contains('enter'), true);
  assert.equal(hero.classList.contains('again'), false);
  ctx.restartEntrance(hero, true);           // second switch: other keyframe name, so it replays
  assert.equal(hero.classList.contains('again'), true);
  ctx.restartEntrance(hero, true);
  assert.equal(hero.classList.contains('again'), false);
  ctx.restartEntrance(hero, false);          // Games, or reduced motion
  assert.equal(hero.classList.contains('enter'), false);
  assert.equal(hero.classList.contains('again'), false);
});

test('the tab-switch render path has no forced reflow before the new tab is built', () => {
  const hero = slice('  function renderHero() {', '  // The word on the main button');
  const row = slice('  function renderRow() {', '  // Settings: rows under group headings');
  assert.doesNotMatch(hero, /offsetWidth/);
  assert.doesNotMatch(row, /offsetWidth/);
  // Both keyframe names exist, so switching between them replays the animation.
  const css = fs.readFileSync(require.resolve('../../gamenow/web/style.css'), 'utf8');
  for (const name of ['heroTextIn', 'heroTextIn2', 'shelfIn', 'shelfIn2']) {
    assert.match(css, new RegExp(`@keyframes ${name} `));
  }
});

test('Home sizes its one shelf above the fold from the tallest shelf, without re-measuring on a tab switch', () => {
  const block = slice('    // Home shows one shelf above the fold', '    const track = box.querySelector');
  const run = vm.runInContext(`(function (st, fresh, box, shelfElements) {\n${block}\n})`, context());
  const tall = (h) => ({ get offsetHeight() { reads += 1; return h; } });
  let reads = 0;
  const box = new Element('shelves');
  run({ section: 'home' }, true, box, [tall(280), tall(312)]);
  assert.equal(box.style.getPropertyValue('--front-shelf-h'), '312px');
  reads = 0;
  run({ section: 'home' }, false, box, [tall(280), tall(312)]);
  assert.equal(reads, 0, 'parked shelves put back: no layout read');
  box.style.removeProperty('--front-shelf-h');   // the window changed size
  run({ section: 'home' }, false, box, [tall(300)]);
  assert.equal(box.style.getPropertyValue('--front-shelf-h'), '300px');
  const media = new Element('shelves');
  run({ section: 'media' }, true, media, [tall(280)]);
  assert.equal(media.style.getPropertyValue('--front-shelf-h'), '', 'Media keeps its own layout');
});

test('changing tile size, text size or high contrast makes Home measure its shelf again', () => {
  const ctx = context();
  vm.runInContext(slice('  let shelvesKey = null, shelfData = null;', '  function renderShelves() {'), ctx);
  const box = new Element('shelves');
  assert.equal(ctx.noteShelfLayout('large|normal|normal', box), true, 'first load');
  box.style.setProperty('--front-shelf-h', '249px');
  assert.equal(ctx.noteShelfLayout('large|normal|normal', box), false, 'same settings keep the value');
  assert.equal(box.style.getPropertyValue('--front-shelf-h'), '249px');
  for (const layout of ['small|normal|normal', 'small|larger|normal', 'small|larger|high']) {
    box.style.setProperty('--front-shelf-h', '249px');
    assert.equal(ctx.noteShelfLayout(layout, box), true, layout);
    assert.equal(box.style.getPropertyValue('--front-shelf-h'), '', `${layout} clears the measured height`);
  }
});
