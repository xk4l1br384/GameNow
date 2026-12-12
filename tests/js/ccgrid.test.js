const test = require('node:test');
const assert = require('node:assert/strict');
const cc = require('../../gamenow/web/ccgrid.js');

const media = { id: 'media', label: 'Media', children: [
  { id: 'media', arg: 'playpause', label: 'Play / pause' },
  { id: 'media', arg: 'next', label: 'Next' },
  { id: 'media', arg: 'prev', label: 'Previous' },
] };
const ITEMS = [
  { id: 'home', label: 'Back to GameNow' },
  { id: 'volume', label: 'Volume', slider: true, level: 40 },
  media,
  { id: 'screenshot', label: 'Screenshot' },
  { id: 'switcher', label: 'Switch to', children: [{ id: 'switch', arg: '11', label: 'Spotify' }] },
  { id: 'close', label: 'Close Netflix', confirm: 'Close Netflix?' },
  { id: 'kill', label: 'Force close Netflix', danger: true, confirm: 'End Netflix now?' },
  { id: 'refresh', label: 'Refresh rate', cycle: true, value: '60 Hz' },
  { id: 'connections', label: 'Wi-Fi and Bluetooth', children: [] },
  { id: 'desktop', label: 'Windows desktop' },
  { id: 'power', label: 'Power', children: [] },
  { id: 'dismiss', label: 'Close menu' },
  { id: 'future', label: 'Something new' },
];

const keys = (rows) => rows.map((row) => row.map((c) => c.key));

test('layout: home, volume, media in order, the app row, then tiles in pairs; nothing lost', () => {
  const rows = cc.layout(ITEMS);
  assert.deepEqual(keys(rows), [
    ['home'], ['volume'], ['media:prev', 'media:playpause', 'media:next'], ['switcher', 'close', 'kill'],
    ['screenshot', 'refresh'], ['connections', 'power'], ['desktop', 'future'],
  ]);
  // Every item except Close menu (B does that) has a cell.
  const shown = new Set(rows.flat().map((c) => c.id));
  ITEMS.filter((it) => it.id !== 'dismiss').forEach((it) => assert.ok(shown.has(it.id), it.id));
});

test('layout: no app row when nothing can be closed or switched; empty input is safe', () => {
  const rows = cc.layout(ITEMS.filter((it) => !['switcher', 'close', 'kill', 'home'].includes(it.id)));
  assert.deepEqual(keys(rows)[0], ['volume']);
  assert.deepEqual(cc.layout([]), []);
  assert.deepEqual(cc.move([], { r: 3, c: 3 }, 'down'), { r: 0, c: 0 });
});

test('move: left/right within a row, clamped', () => {
  const rows = cc.layout(ITEMS);
  assert.deepEqual(cc.move(rows, { r: 2, c: 0 }, 'left'), { r: 2, c: 0 });
  assert.deepEqual(cc.move(rows, { r: 2, c: 0 }, 'right'), { r: 2, c: 1 });
  assert.deepEqual(cc.move(rows, { r: 2, c: 2 }, 'right'), { r: 2, c: 2 });
});

test('move: up/down keep the column in proportion', () => {
  const rows = cc.layout(ITEMS);
  assert.deepEqual(cc.move(rows, { r: 1, c: 0 }, 'down'), { r: 2, c: 1 });   // volume -> middle media button
  assert.deepEqual(cc.move(rows, { r: 3, c: 2 }, 'down'), { r: 4, c: 1 });   // Force close -> right tile
  assert.deepEqual(cc.move(rows, { r: 3, c: 0 }, 'down'), { r: 4, c: 0 });
  assert.deepEqual(cc.move(rows, { r: 4, c: 1 }, 'up'), { r: 3, c: 2 });   // right half -> right button
  assert.deepEqual(cc.move(rows, { r: 0, c: 0 }, 'up'), { r: 0, c: 0 });
  assert.deepEqual(cc.move(rows, { r: 6, c: 1 }, 'down'), { r: 6, c: 1 });
});

test('find locates a control by key after a refresh', () => {
  const rows = cc.layout(ITEMS);
  assert.deepEqual(cc.find(rows, 'kill'), { r: 3, c: 2 });
  assert.equal(cc.find(rows, 'gone'), null);
});

test('submenu refresh preserves selected identity instead of a stale index', () => {
  const before = [{ id: 'switch', arg: '11', label: 'Spotify' }, { id: 'switch', arg: '22', label: 'Steam' }];
  assert.equal(cc.submenuIndex(before, 1, [...before].reverse()), 0);
  assert.equal(cc.submenuIndex(before, 1, before.slice(0, 1)), 0);
  assert.equal(cc.submenuIndex(before, 1, []), 0);
  assert.equal(cc.submenuIndex(before, 0, [{ id: 'switch', arg: '11', label: 'Other app' }, before[0]]), 1);
});

test('dock groups preserve every available action, including unknown future actions', () => {
  const groups = cc.dockGroups(ITEMS);
  assert.deepEqual(groups.map(g => g.id), ['apps','audio','media','capture','display','connections','more','power']);
  const actual = groups.flatMap(g => g.rows.flat().map(c => c.key)).sort();
  const old = cc.layout(ITEMS).flat().map(c => c.key).sort();
  assert.deepEqual(actual, old);
  assert.equal(new Set(actual).size, actual.length);
});
test('dock groups omit missing controls and do not fabricate blocked preview actions', () => {
  assert.deepEqual(cc.dockGroups([]), []);
  const groups = cc.dockGroups(ITEMS.filter(it => ['volume','media','dismiss'].includes(it.id)));
  assert.deepEqual(groups.map(g => g.id), ['audio','media']);
  assert.deepEqual(groups[0].rows[0].map(c => c.key), ['volume']);
  assert.equal(cc.clamp(9, 2), 1);
  assert.equal(cc.clamp(-1, 2), 0);
});

test('Prism prioritizes bottom-row primary controls',()=>{
 const groups=cc.dockGroups([...ITEMS,{id:'output',cycle:true},{id:'resolution',cycle:true},{id:'hdr',value:'On'},{id:'captures'}]);
 const get=id=>groups.find(g=>g.id===id);
 assert.deepEqual(keys(get('audio').rows),[['output'],['volume']]);
 assert.deepEqual(cc.primaryPosition(get('audio')),{r:1,c:0});
 assert.deepEqual(cc.primaryPosition(get('media')),{r:0,c:1});
 assert.deepEqual(keys(get('display').rows),[['resolution'],['refresh','hdr']]);
 assert.deepEqual(cc.primaryPosition(get('display')),{r:1,c:0});
 assert.deepEqual(keys(get('capture').rows),[['screenshot','captures']]);
});
test('Prism preserves real child actions, lock and confirmations',()=>{
 const groups=cc.dockGroups([{id:'power',children:[{id:'sleep'},{id:'shutdown',confirm:'Are you sure?'},{id:'lock'}]},{id:'desktop'},{id:'connections',children:[{id:'open-page',arg:'wifi'}]}]);
 assert.deepEqual(keys(groups.find(g=>g.id==='power').rows),[['sleep','shutdown','desktop']]);
 assert.equal(groups.find(g=>g.id==='power').rows[0][1].item.confirm,'Are you sure?');
 assert.deepEqual(keys(groups.find(g=>g.id==='more').rows),[['lock']]);
 assert.deepEqual(keys(groups.find(g=>g.id==='connections').rows),[['open-page:wifi']]);
 assert.deepEqual(cc.dockGroups([{id:'dismiss'}]),[]);
});
test('Prism caret clamps to safe margins',()=>{
 assert.deepEqual(cc.anchor(20,400,1000,20),{left:20,caret:16});
 assert.deepEqual(cc.anchor(980,400,1000,20),{left:580,caret:384});
 assert.deepEqual(cc.anchor(500,400,1000,20),{left:300,caret:200});
});

test('independent Power panel offers confirmed Exit GameNow, not Desktop', () => {
  const exit = {id:'exit', label:'Exit GameNow', confirm:'Exit GameNow?'};
  const groups = cc.dockGroups([{id:'power', children:[{id:'sleep'}, {id:'restart'}, {id:'shutdown'}, {id:'lock'}]}, exit]);
  const power = groups.find(g => g.id === 'power');
  assert.deepEqual(keys(power.rows), [['sleep','restart','shutdown','exit']]);
  assert.equal(power.rows[0][3].item.confirm, 'Exit GameNow?');
  assert.ok(!groups.some(g => cc.find(g.rows, 'desktop')));
  assert.deepEqual(cc.move(power.rows, {r:0,c:2}, 'right'), {r:0,c:3});
});

test('podcast: its own group with skip, play/pause, volume and stop; no media keys', () => {
  const podcast = { id: 'podcast', label: 'Episode', value: 'Show', playing: true, seekable: true, volume: 80 };
  const groups = cc.dockGroups([...ITEMS, podcast]);
  const group = groups.find(g => g.id === 'podcast');
  assert.ok(group);
  assert.equal(groups.findIndex(g => g.id === 'podcast'), groups.findIndex(g => g.id === 'apps') + 1);
  assert.deepEqual(group.rows.map(r => r.map(c => c.key)), [['podcast:back', 'podcast:toggle', 'podcast:fwd'], ['podcast:volume'], ['podcast:stop']]);
  assert.ok(group.rows.flat().every(c => c.id === 'podcast'));
  assert.deepEqual(cc.primaryPosition(group), { r: 0, c: 1 });
  const media = groups.find(g => g.id === 'media');
  assert.ok(media.rows.flat().every(c => c.id === 'media'));   // the Windows media keys stay separate
  const noSeek = cc.dockGroups([{ ...podcast, seekable: false }]).find(g => g.id === 'podcast');
  assert.deepEqual(noSeek.rows[0].map(c => c.key), ['podcast:toggle']);
  assert.equal(cc.dockGroups(ITEMS).some(g => g.id === 'podcast'), false);
});
