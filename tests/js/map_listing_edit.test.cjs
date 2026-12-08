const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('static/js/main/listing_map.js', 'utf8');
function functions(...names) {
  return names.map(name => {
    const start = source.indexOf('  function ' + name + '(');
    assert.ok(start >= 0, 'Missing ' + name);
    return source.slice(start, source.indexOf('\n  function ', start + 1));
  }).join('\n');
}
function node(tag, className, text) {
  return {tag, className, textContent: text, childNodes: [], listeners: {},
    appendChild(child) { this.childNodes.push(child); },
    addEventListener(event, handler) { this.listeners[event] = handler; },
    setAttribute() {}};
}
function find(parent, className) {
  return parent.childNodes.flatMap(child => [child, ...find(child, className)])
    .filter(child => child.className === className);
}
function itemsContext(tier = 'admin', editing = true) {
  const edits = [], opens = [], pages = [];
  const ctx = {root: {USER_TIER: tier}, state: {snapshot: {mode: 'all'}, adminEditMode: editing},
    cancelDirectoryRender() {}, clearElement(el) { el.childNodes = []; }, create: node,
    createSelectedGroupBackButton: () => node('button'), isMobileSheet: () => false,
    appendPanelTabs() {}, precisionCopy: () => ({badge: 'Theo đường', detail: 'Vị trí tham khảo'}),
    validListingId: item => item && item.id, isAdminUser: () => tier === 'admin',
    beginAdminEdit: target => edits.push(target), openPreview: item => opens.push(item.id),
    cardDateText: () => '', safeCount: value => Number(value) || 0,
    selectGroup: (group, page) => pages.push({group, page})};
  vm.createContext(ctx);
  vm.runInContext(functions('adminEditActionModel', 'renderItemsInto'), ctx);
  return {ctx, edits, opens, pages};
}

test('edit mode selects each listing inside road, landmark and ward groups', () => {
  for (const precision of ['road', 'landmark', 'ward', 'exact']) {
    const {ctx, edits, opens} = itemsContext();
    const panel = node('div');
    const group = {precision, label: 'Nhóm', lat: 11, lng: 106.6, listing_count: 2};
    ctx.renderItemsInto(panel, group, {items: [{id: 42}, {id: 43}], page: 1, pages: 1});
    find(panel, 'listing-map-item-card')[1].listeners.click();
    assert.equal(edits.length, 1);
    assert.equal(edits[0].kind, 'listing');
    assert.equal(edits[0].listingId, 43);
    assert.equal(opens.length, 0);
    find(panel, 'listing-map-admin-edit-listing')[0].listeners.click();
    assert.equal(edits[1].listingId, 42);
  }
});

test('ordinary browsing opens the listing and guests receive no edit actions', () => {
  for (const [tier, editing] of [['admin', false], ['guest', true]]) {
    const {ctx, edits, opens} = itemsContext(tier, editing);
    const panel = node('div');
    ctx.renderItemsInto(panel, {precision: 'road'}, {items: [{id: 42}]});
    find(panel, 'listing-map-item-card')[0].listeners.click();
    assert.deepEqual(opens, [42]);
    assert.equal(edits.length, 0);
    if (tier === 'guest') assert.equal(find(panel, 'listing-map-admin-edit-listing').length, 0);
  }
});

test('group pagination reaches listings beyond the first twenty and returns to the previous page', () => {
  const {ctx, pages} = itemsContext();
  const panel = node('div');
  const group = {precision: 'road', listing_count: 42};
  ctx.renderItemsInto(panel, group, {items: [{id: 21}], total: 42, page: 2, pages: 3});
  const buttons = find(panel, 'listing-map-items-page');
  assert.equal(buttons.length, 2);
  buttons[0].listeners.click(); buttons[1].listeners.click();
  assert.deepEqual(pages.map(entry => entry.page), [1, 3]);
});

test('group page requests retain the selected location and cancel the previous request', async () => {
  const urls = [], views = []; let aborted = 0;
  const ctx = {AbortController, itemSequence: 0,
    state: {open: true, listingsVisible: true, snapshot: {mode: 'all'},
      viewSnapshot: {mode: 'all', query: 'price_max=3&scope=viewport'},
      itemController: {abort() { aborted++; }}},
    closePreview() {}, setGroupPanelOpen() {}, isSingleListingGroup: () => false,
    adminEditTargetKind: () => null, setMobileSheetExpanded() {},
    setPanelView: (...args) => views.push(args),
    buildItemsUrl: (...args) => { urls.push(args); return '/api/map-listing-items'; },
    emitTrack() {}, setMapTask() {}, fetchJson: async () => ({items: [{id: 21}], page: 2}),
    groupSelectionOutcome: () => ({kind: 'items'})};
  vm.createContext(ctx); vm.runInContext(functions('selectGroup'), ctx);
  ctx.selectGroup({location_key: 'road:test', listing_count: 42}, 2);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(aborted, 1);
  assert.equal(urls[0][0], ctx.state.viewSnapshot);
  assert.equal(urls[0][1], 'road:test');
  assert.equal(urls[0][2], 2);
  assert.equal(views.at(-1)[0], 'items');
});
