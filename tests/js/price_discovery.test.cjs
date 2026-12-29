const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('timeline or comparables near the viewport start one shared request', () => {
  const source = fs.readFileSync('templates/listing_detail.html', 'utf8');
  const prepare = source.match(/^function prepareListingHistory\(\) \{[\s\S]*?^}/m)[0];
  let callback, requests = 0, targets = 0;
  class Observer {
    constructor(cb) { callback = cb; }
    observe() { targets++; }
    disconnect() {}
  }
  const context = {
    window: {IntersectionObserver: Observer}, IntersectionObserver: Observer,
    document: {querySelectorAll: () => [1, 2, 3]},
    renderHistoryAndComps: () => requests++,
  };
  vm.runInNewContext(prepare + '\nprepareListingHistory()', context);
  callback([{isIntersecting:false}]);
  assert.equal(targets, 3);
  assert.equal(requests, 0);
  callback([{isIntersecting:false}, {isIntersecting:true}]);
  callback([{isIntersecting:true}]);
  assert.equal(requests, 1);
  context.window = {};
  vm.runInNewContext(prepare + '\nprepareListingHistory()', context);
  assert.equal(requests, 2);
});

test('Vietnamese input, direct comparison, clearing stale results and no prices in analytics', () => {
  const handlers = {}, events = [];
  const fields = {
    '[data-size]': {value: '100'},
    '[data-amount]': {value: '2,5', focus() {}},
    output: {},
    '[data-follow-up]': {querySelector: () => ({addEventListener() {}})},
  };
  const form = {
    dataset: {median: '20'}, querySelector: key => fields[key],
    addEventListener: (name, fn) => { handlers[name] = fn; },
  };
  vm.runInNewContext(fs.readFileSync('static/js/asking_check.js', 'utf8'), {
    document: {querySelector: () => form}, window: {gtag: (...params) => events.push(params)},
  });
  const submit = () => handlers.submit({preventDefault() {}});
  submit();
  assert.match(fields.output.textContent, /25 triệu đồng\/m², cao hơn trung vị 25%/);
  assert.deepEqual(events, [['event', 'asking_price_compared']]);
  handlers.input();
  assert.equal(fields.output.textContent, '');
  assert.equal(fields['[data-follow-up]'].hidden, true);
  fields['[data-amount]'].value = '1.5';
  submit();
  assert.match(fields.output.textContent, /thấp hơn trung vị 25%/);
  fields['[data-amount]'].value = '1.000';
  submit();
  assert.equal(fields['[data-follow-up]'].hidden, true);
  assert.equal(events.length, 2);
});
