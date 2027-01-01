const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../../static/js/acquisition.js'), 'utf8');

function run(storage = new Map(), privacy = false) {
  const events = [];
  const window = {gtag:(...v)=>events.push(v)};
  const document = {querySelector:()=>null,addEventListener:()=>{}};
  const ctx = {window, document, location:{pathname:'/listing/17'},navigator:{globalPrivacyControl:privacy},
    localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}};
  vm.runInNewContext(code,ctx);
  vm.runInNewContext(code,ctx);
  return {events,lead:window.RadarAcquisition.lead};
}

test('one confirmed contact sends a single safe event even with duplicate script includes',()=>{
  const {events,lead} = run();
  lead({ok:false,lead_id:2},'guest_form');
  lead({},'guest_form');
  lead({ok:true},'seo_form');
  lead({ok:true,lead_id:2},'untrusted');
  lead({ok:true,lead_id:2,contact:'SECRET'},'guest_form');
  lead({ok:true,lead_id:2},'guest_form');
  assert.deepEqual(events.map(x=>x[1]),['listing_detail_view','generate_lead']);
  assert.equal(JSON.stringify(events[1][2]),'{"ui_location":"guest_form"}');
});
test('return counted once on a later Vietnam date and no event in privacy mode',()=>{
  const store = new Map([['radar_visit_v1','19000']]);
  assert.equal(run(store).events.filter(e=>e[1]==='radar_return').length,1);
  assert.equal(run(store).events.filter(e=>e[1]==='radar_return').length,0);
  const result = run(store,true);
  result.lead({ok:true,lead_id:1},'seo_form');
  assert.equal(result.events.length,0);
});
