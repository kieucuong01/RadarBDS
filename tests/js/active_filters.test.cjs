const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const areaScope = require('../../static/js/main/area_scope.js');

function setup() {
  const elements = new Map();
  const types = [{checked:false}, {checked:true}, {checked:false}, {checked:false}];
  const date = {value:'1m',checked:true};
  const context = vm.createContext({
    URLSearchParams, Map, Set, console, clearTimeout() {}, filterDebounceTimer:null,
    currentFilters: 'price_max=3&prop_type=nha_dat&date_range=1m&q=Phu+My',
    globalWardsByCity: {'THỦ DẦU MỘT':['Phú Mỹ']},
    window: {USER_TIER:'guest', RadarAreaScope:areaScope},
    document: {addEventListener() {},
      getElementById(id) {if (!elements.has(id)) elements.set(id, {value:'',textContent:''}); return elements.get(id);},
      querySelectorAll(selector) {return selector.includes('prop_type') ? types : [];},
      querySelector(selector) {return selector.includes('date_range') ? date : null;},
    },
  });
  vm.runInContext(fs.readFileSync('static/js/main/filters.js','utf8'),context);
  const calls=[];
  context.clearRangeFilters = kind => calls.push(['range',kind]);
  context.syncKeywordSearchInputs = value => calls.push(['keyword',value]);
  context.applyFilters = () => calls.push(['apply']);
  context.syncCoreFilterVisuals = () => {};
  return {context,calls,types,elements};
}

test('active criteria show budget, type, keyword and time with safe text labels', () => {
  const {context:c} = setup();
  const parts = c.activeFilterParts(c.currentFilters);
  assert.ok(parts.some(p=>p.kind==='price' && p.label.includes('3')));
  assert.ok(parts.some(p=>p.kind==='type' && p.label==='Nhà đất'));
  assert.ok(parts.some(p=>p.kind==='keyword' && p.label.includes('Phu My')));
  assert.ok(parts.some(p=>p.kind==='date' && p.label==='1 tháng'));
});

test('removing type restores all types and applies once without clearing other controls', () => {
  const {context:c,calls,types,elements} = setup();
  elements.set('priceMax',{value:'3'});
  c.clearActiveFilter('type');
  assert.ok(types.every(t=>t.checked));
  assert.equal(elements.get('priceMax').value,'3');
  assert.equal(calls.filter(([kind])=>kind==='apply').length,1);
});

test('clearing all resets optional filters, respects locked MOS and applies once', () => {
  const {context:c,calls,elements} = setup();
  elements.set('mosSlider',{value:'15',min:'15',disabled:true});
  elements.set('priceMax',{value:'3'});
  c.clearActiveFilter('all');
  assert.equal(elements.get('mosSlider').value,'15');
  assert.equal(elements.get('priceMax').value,'');
  assert.equal(calls.filter(([kind])=>kind==='apply').length,1);
});
