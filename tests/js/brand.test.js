const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const BRAND = require('../../gamenow/web/brand.js');
const mockSource = fs.readFileSync(require.resolve('../../gamenow/web/mock.js'), 'utf8');

test('brand: normalize falls back cleanly for missing or unknown ids', () => {
  assert.deepEqual(BRAND.normalize(null), { logo: 'precision', icon: 'ring' });
  assert.deepEqual(BRAND.normalize({ logo: 'tokyo', icon: 'bad' }), { logo: 'tokyo', icon: 'ring' });
  assert.deepEqual(BRAND.normalize({ logo: 'bad', icon: 'reticle' }), { logo: 'precision', icon: 'reticle' });
});

test('brand: all four logo SVGs and all four icon SVGs render distinct 8-segment marks', () => {
  const logos = BRAND.LOGO_IDS.map((id) => BRAND.logoSvg(id));
  assert.equal(new Set(logos).size, 4);
  for (const svg of logos) {
    assert.match(svg, /^<svg\b/);
    assert.equal((svg.match(/<path d="M/g) || []).length >= 8, true, 'each logo contains the 8-segment Obsidian ring');
  }
  assert.match(BRAND.logoSvg('tokyo'), /オブシディアン/);
  assert.match(BRAND.logoSvg('plate'), /OBSIDIAN/);

  const icons = BRAND.ICON_IDS.map((id) => BRAND.iconSvg(id));
  assert.equal(new Set(icons).size, 4);
  for (const svg of icons) {
    assert.match(svg, /^<svg\b/);
    assert.equal((svg.match(/<path d="M/g) || []).length >= 8, true, 'each icon contains the 8-segment Obsidian ring');
  }
  assert.match(BRAND.iconSvg('archival'), /<polygon /);
  assert.match(BRAND.faviconUri('reticle'), /^data:image\/svg\+xml,/);
});

test('brand: apply updates classic, orbit, spines and favicon, and leaves the boot splash image alone', () => {
  const nodes = {
    '.brand': { dataset: {}, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, innerHTML: '' },
    '.o-brand': { dataset: {}, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, innerHTML: '' },
    '.sp-brand': { dataset: {}, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, innerHTML: '' },
    '.boot-logo': { dataset: {}, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, innerHTML: '<img src="boot-logo.jpg" alt="">' },
  };
  let favicon = null;
  const fakeDoc = {
    body: { dataset: {} },
    head: {
      querySelector: () => favicon,
      appendChild: (el) => { favicon = el; },
    },
    createElement: () => ({ rel: '', type: '', href: '' }),
    querySelectorAll: () => [nodes['.brand'], nodes['.o-brand'], nodes['.sp-brand']],
    querySelector: (sel) => nodes[sel] || null,
  };
  BRAND.apply({ logo: 'tokyo', icon: 'signal' }, fakeDoc);
  assert.equal(fakeDoc.body.dataset.brandLogo, 'tokyo');
  assert.equal(fakeDoc.body.dataset.brandIcon, 'signal');
  assert.match(nodes['.brand'].innerHTML, /オブシディアン/);
  assert.match(nodes['.o-brand'].innerHTML, /オブシディアン/);
  assert.match(nodes['.sp-brand'].innerHTML, /オブシディアン/);
  assert.equal(nodes['.boot-logo'].innerHTML, '<img src="boot-logo.jpg" alt="">');
  assert.deepEqual(nodes['.boot-logo'].attrs, {});
  assert.ok(favicon && favicon.href.startsWith('data:image/svg+xml,'));
});

test('brand: preview mock exposes brand state and handles action:brand and action:brand-apply', async () => {
  const win = { location: { search: '?logo=plate&icon=archival' } };
  const ctx = { window: win, location: win.location, URLSearchParams, Promise, setTimeout: () => {}, Event: function (t) { this.type = t; } };
  vm.runInNewContext(mockSource, ctx);
  const api = win.pywebview.api;
  let state = await api.state();
  assert.deepEqual({ ...state.brand }, { logo: 'plate', icon: 'archival' });
  assert.equal(state.items.settings.find((it) => it.id === 'action:brand').subtitle, 'Plate · Archival Core');

  const open = await api.activate('action:brand');
  assert.equal(open.open, 'brand');
  assert.equal(open.brand.logo.length, 4);
  assert.equal(open.brand.icon.length, 4);

  const bad = await api.activate('action:brand-apply:bogus:ring');
  assert.equal(bad.ok, false);

  const applied = await api.activate('action:brand-apply:tokyo:reticle');
  assert.equal(applied.ok, true);
  state = await api.state();
  assert.deepEqual({ ...state.brand }, { logo: 'tokyo', icon: 'reticle' });
});

function brandModalHarness(activate) {
  const source = fs.readFileSync(require.resolve('../../gamenow/web/app.js'), 'utf8');
  const start = source.indexOf('  function openBrand(opts)');
  const end = source.indexOf('  function renderBrand()', start);
  const closeStart = source.indexOf('  function closeModal()');
  const closeEnd = source.indexOf('  function button(label', closeStart);
  assert.ok(start >= 0 && end > start && closeStart >= 0 && closeEnd > closeStart);
  const ctx = {
    window: { GN_BRAND: BRAND }, modal: null,
    data: { brand: { logo: 'precision', icon: 'ring' } },
    bridge: () => ({ activate }), renderModal: () => {}, render: () => {},
    findItem: () => null, load: () => { ctx.loads++; }, loads: 0,
    $: () => ({ classList: { add: () => { ctx.hidden = true; } } }),
  };
  vm.runInNewContext(source.slice(start, end) + source.slice(closeStart, closeEnd) +
    '\nthis.api = { openBrand, handleBrand, closeModal, getModal: () => modal };', ctx);
  ctx.api.openBrand();
  return ctx;
}

test('brand: successful selection closes the modal after saving', async () => {
  let resolve;
  const actions = [];
  const ctx = brandModalHarness((action) => { actions.push(action); return new Promise((r) => { resolve = r; }); });
  ctx.api.handleBrand('down');
  ctx.api.handleBrand('right');
  const saving = ctx.api.handleBrand('a');
  ctx.api.closeModal();
  assert.ok(ctx.api.getModal(), 'cannot dismiss while the save is pending');
  resolve({ ok: true });
  await saving;
  assert.deepEqual(actions, ['action:brand-apply:precision:signal']);
  assert.equal(ctx.api.getModal(), null);
  assert.equal(ctx.hidden, true);
  assert.equal(ctx.loads, 1);
  assert.equal(ctx.data.brand.icon, 'signal');
});

test('brand: failed save keeps the modal open and allows retry', async () => {
  const ctx = brandModalHarness(() => Promise.resolve({ ok: false, message: 'Save failed' }));
  await ctx.api.handleBrand('a');
  assert.equal(ctx.api.getModal().saving, false);
  assert.equal(ctx.api.getModal().error, 'Save failed');
  assert.equal(ctx.loads, 0);
  ctx.api.closeModal();
  assert.equal(ctx.api.getModal(), null);
});

test('boot splash: index.html and preview.html show the 4A Precision image, which ships with the page', () => {
  const path = require('node:path');
  const web = path.join(__dirname, '../../gamenow/web');
  for (const page of ['index.html', 'preview.html']) {
    const html = fs.readFileSync(path.join(web, page), 'utf8');
    const boot = html.match(/<div class="boot hidden" id="boot">([\s\S]*?)<\/div>\s*<div class="modal/);
    assert.ok(boot, `${page} has the boot splash`);
    assert.match(boot[1], /<div class="boot-logo ob-boot-art"[^>]*><img src="boot-logo\.jpg" alt=""[^>]*><\/div>/, page);
    assert.match(boot[1], /<video id="bootVideo"/, `${page} keeps the custom boot video`);
    assert.doesNotMatch(boot[1], /GameNow<\/div>/, `${page} drops the old drawn mark`);
  }
  const jpg = fs.readFileSync(path.join(web, 'boot-logo.jpg'));
  assert.equal(jpg[0], 0xff);
  assert.equal(jpg[1], 0xd8, 'boot-logo.jpg is a JPEG');
  const css = fs.readFileSync(path.join(web, 'brand.css'), 'utf8');
  assert.match(css, /\.ob-boot-art img \{[^}]*object-fit: contain;/, 'the whole picture shows on any screen shape');
  assert.match(css, /\.boot:not\(\.video\) \{[^}]*var\(--ob-boot-bg\)/, 'a boot video keeps its black background');
});
